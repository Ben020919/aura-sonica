from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

HKT = timezone(timedelta(hours=8))  # 香港時間，用嚟計訂單編號日期

from .. import models, schemas
from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..ratelimit import limit_key
from .settings import get_or_create as get_site_settings
from ..notifications import (
    format_customer_confirmation,
    format_order_email,
    format_return_customer,
    format_return_received_admin,
    send_email,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])

# 每個帳戶最多同時有幾多張「未付款」訂單（防止有人落假單霸晒庫存）
MAX_OPEN_UNPAID_ORDERS = 3

# 套裝價（要同前端 src/lib/pricing.js 一致）；而家冇，日後有就加返
BUNDLE_PRICES = {}


def bundle_line_total(slug: str, unit_price: float, qty: int) -> float:
    """套裝價計法：夠一套用套裝價，唔夠一套嘅零頭照單價計。"""
    bundle = BUNDLE_PRICES.get(slug)
    if not bundle:
        return float(unit_price) * qty
    per_set, set_price = bundle
    sets, rem = divmod(qty, per_set)
    return sets * set_price + rem * float(unit_price)


# 滿額贈品喺訂單入面係一行 $0 嘅 item，用呢個 slug 認
GIFT_SLUG = "gift"


def claim_gift(db: Session) -> bool:
    """攞一份贈品（剩餘數量 -1）。一句 UPDATE 做晒，兩張單同時落都唔會送多咗。"""
    S = models.SiteSetting
    taken = (
        db.query(S)
        .filter(S.id == 1, S.gift_enabled.is_(True), S.gift_remaining > 0)
        .update({S.gift_remaining: S.gift_remaining - 1}, synchronize_session=False)
    )
    return taken == 1


def release_gift(db: Session, order: models.Order) -> None:
    """訂單取消／刪除／退款 → 有送贈品就將嗰份加返落剩餘數量（同回補庫存一齊用）。"""
    if any(it.product_slug == GIFT_SLUG for it in order.items):
        S = models.SiteSetting
        db.query(S).filter(S.id == 1).update(
            {S.gift_remaining: S.gift_remaining + 1}, synchronize_session=False
        )


@router.post("", response_model=schemas.OrderOut, status_code=201)
def create_order(
    payload: schemas.OrderCreate,
    background: BackgroundTasks,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not user.email_verified:
        raise HTTPException(status_code=403, detail="請先驗證你嘅 email，先可以落單")
    limit_key(f"order:{user.id}", max_hits=10, window=3600)
    open_unpaid = (
        db.query(models.Order)
        .filter(
            models.Order.user_id == user.id,
            models.Order.status == "new",
            models.Order.payment_status == "unpaid",
        )
        .count()
    )
    if open_unpaid >= MAX_OPEN_UNPAID_ORDERS:
        raise HTTPException(
            status_code=400,
            detail=f"你已經有 {open_unpaid} 張未付款訂單，請先完成付款或取消舊單，再落新單",
        )

    # 訂單編號 = 香港日期 + 當日序號，例如 2026070901
    date_str = datetime.now(HKT).strftime("%Y%m%d")
    seq_today = (
        db.query(models.Order)
        .filter(models.Order.order_no.like(f"{date_str}%"))
        .count()
    )
    order = models.Order(
        order_no=f"{date_str}{seq_today + 1:02d}",
        user_id=user.id,
        status="new",
        payment_status="unpaid",
        payment_method="manual",  # 而家人手收錢；Phase 4 接 Stripe
        currency="HKD",
        contact_name=payload.contact_name.strip(),
        contact_phone=payload.contact_phone.strip(),
        contact_email=payload.contact_email or user.email,
        shipping_address=payload.shipping_address.strip(),
        note=(payload.note.strip() if payload.note else None),
    )

    # 價錢一律以 DB 為準，唔信前端傳嘅價
    subtotal = 0.0
    for line in payload.items:
        product = (
            db.query(models.Product)
            .filter(
                models.Product.slug == line.product_slug,
                models.Product.is_active.is_(True),
            )
            .first()
        )
        if not product:
            raise HTTPException(
                status_code=400,
                detail=f"商品唔存在或已下架：{line.product_slug}",
            )
        if product.stock < line.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"「{product.name}」庫存不足（剩 {product.stock} 件）",
            )
        product.stock -= line.quantity  # 落單即扣庫存，唔會賣超
        if line.variant and product.variants and line.variant not in product.variants:
            raise HTTPException(
                status_code=400, detail=f"「{product.name}」冇「{line.variant}」呢個選項"
            )
        if line.size and product.sizes and line.size not in product.sizes:
            raise HTTPException(
                status_code=400, detail=f"「{product.name}」冇「{line.size}」呢個尺碼"
            )
        opts = " / ".join(o for o in (line.variant, line.size) if o)
        line_total = bundle_line_total(product.slug, product.price, line.quantity)
        subtotal += line_total
        order.items.append(
            models.OrderItem(
                product_id=product.id,
                product_slug=product.slug,
                # 有揀顏色／尺碼就寫埋入名（後台 / email / 收據 / WhatsApp 都會顯示）
                product_name=f"{product.name} ({opts})" if opts else product.name,
                unit_price=product.price,
                quantity=line.quantity,
                line_total=line_total,
            )
        )

    # 運費：商品合計夠門檻就免運費，唔夠就到付（客人收貨時畀速遞，唔計入訂單金額）
    site = get_site_settings(db)
    order.subtotal = subtotal
    order.shipping_fee = 0
    order.shipping_mode = "free" if subtotal >= site.free_shipping_min else "collect"
    order.total = subtotal

    # 滿額贈品：夠錢就每張單送一份（$0），後台 / email / 收據 / WhatsApp 都會見到
    if subtotal >= float(site.gift_min) and claim_gift(db):
        order.items.append(
            models.OrderItem(
                product_slug=GIFT_SLUG,
                product_name=f"🎁 贈品：{site.gift_name}",
                unit_price=0,
                quantity=1,
                line_total=0,
            )
        )

    db.add(order)
    db.commit()
    db.refresh(order)

    # 背景寄通知（唔阻住回應；寄唔到都唔影響落單）
    subject, text, html = format_order_email(order)
    background.add_task(send_email, settings.notify_email, subject, text, html)

    # 客人確認信：只寄去帳戶本身嘅 email（唔寄去表格填嘅任意地址，防止被人用嚟寄垃圾信畀第三者）
    c_subject, c_text, c_html = format_customer_confirmation(order)
    background.add_task(send_email, user.email, c_subject, c_text, c_html)

    return order


@router.get("", response_model=list[schemas.OrderOut])
def my_orders(
    user: models.User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return (
        db.query(models.Order)
        .filter(models.Order.user_id == user.id)
        .order_by(models.Order.created_at.desc())
        .all()
    )


@router.get("/{order_id}", response_model=schemas.OrderOut)
def get_order(
    order_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order or (order.user_id != user.id and not user.is_admin):
        raise HTTPException(status_code=404, detail="搵唔到訂單")
    return order


@router.post("/{order_id}/return", response_model=schemas.OrderOut)
def request_return(
    order_id: int,
    payload: schemas.ReturnCreate,
    background: BackgroundTasks,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """客人申請退貨。"""
    limit_key(f"return:{user.id}", max_hits=10, window=3600)
    order = (
        db.query(models.Order)
        .filter(models.Order.id == order_id, models.Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="搵唔到訂單")
    if order.status == "cancelled":
        raise HTTPException(status_code=400, detail="已取消嘅訂單唔可以申請退貨")
    if order.return_status in ("requested", "approved", "refunded"):
        raise HTTPException(status_code=400, detail="呢張訂單已經有退貨申請")
    order.return_status = "requested"
    order.return_no = f"R{order.order_no}"
    order.return_reason = payload.reason.strip()
    db.commit()
    db.refresh(order)
    # 通知 Venus + 覆客人
    s, st, sh = format_return_received_admin(order)
    background.add_task(send_email, settings.notify_email, s, st, sh)
    cs, ct, ch = format_return_customer(order)
    background.add_task(send_email, user.email, cs, ct, ch)
    return order


@router.post("/{order_id}/cancel", response_model=schemas.OrderOut)
def cancel_order(
    order_id: int,
    background: BackgroundTasks,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """客人自行取消訂單（只限未處理／未出貨嘅新訂單）。"""
    limit_key(f"cancel:{user.id}", max_hits=20, window=3600)
    order = (
        db.query(models.Order)
        .filter(models.Order.id == order_id, models.Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="搵唔到訂單")
    if order.status != "new":
        raise HTTPException(
            status_code=400, detail="訂單已處理中，唔可以自行取消，請聯絡我哋"
        )
    order.status = "cancelled"
    # 回補庫存
    for it in order.items:
        if it.product_id:
            p = (
                db.query(models.Product)
                .filter(models.Product.id == it.product_id)
                .first()
            )
            if p:
                p.stock += it.quantity
    release_gift(db, order)
    db.commit()
    db.refresh(order)
    background.add_task(
        send_email,
        settings.notify_email,
        f"【AURA_Sonica】訂單 {order.order_no} 已被客人取消",
        f"{order.contact_name} 取消咗訂單 {order.order_no}（HKD {order.total}）。",
    )
    return order
