import io
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    UploadFile,
)
from PIL import Image as PILImage
from sqlalchemy.orm import Session

from .. import models, schemas
from ..config import settings
from ..database import get_db
from ..deps import get_current_admin
from ..notifications import (
    format_return_customer,
    format_status_update,
    send_email,
)
from .settings import get_or_create as get_site_settings
from .orders import release_gift

# 成個 router 都要管理員權限
router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(get_current_admin)],
)

ORDER_STATUSES = {"new", "paid", "shipped", "done", "cancelled"}
PAYMENT_STATUSES = {"unpaid", "paid", "refunded"}
RETURN_STATUSES = {"requested", "approved", "rejected", "refunded"}


# ── 訂單 ────────────────────────────────────
@router.get("/orders", response_model=list[schemas.OrderOut])
def all_orders(status: str | None = None, db: Session = Depends(get_db)):
    q = db.query(models.Order)
    if status:
        q = q.filter(models.Order.status == status)
    return q.order_by(models.Order.created_at.desc()).all()


@router.patch("/orders/{order_id}", response_model=schemas.OrderOut)
def update_order(
    order_id: int,
    payload: schemas.OrderAdminUpdate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="搵唔到訂單")
    status_changed = False
    if payload.status is not None:
        if payload.status not in ORDER_STATUSES:
            raise HTTPException(status_code=400, detail=f"唔啱嘅訂單狀態：{payload.status}")
        # 客人取消咗（庫存已回補）→ 唔畀再改狀態，避免庫存/流程亂
        if order.status == "cancelled" and payload.status != "cancelled":
            raise HTTPException(status_code=400, detail="已取消嘅訂單唔可以再改狀態")
        status_changed = payload.status != order.status
        order.status = payload.status
        if payload.status == "paid":
            order.payment_status = "paid"  # 訂單標「已付款」＝收咗錢
    if payload.payment_status is not None:
        if payload.payment_status not in PAYMENT_STATUSES:
            raise HTTPException(
                status_code=400, detail=f"唔啱嘅付款狀態：{payload.payment_status}"
            )
        order.payment_status = payload.payment_status
        # Venus 淨係改「已付」→ 訂單自動跳去「已付款・準備中」，客人帳戶會見到、亦會收到 email
        if payload.payment_status == "paid" and order.status == "new":
            order.status = "paid"
            status_changed = True

    return_changed = False
    if payload.return_status is not None:
        if payload.return_status not in RETURN_STATUSES:
            raise HTTPException(
                status_code=400, detail=f"唔啱嘅退貨狀態：{payload.return_status}"
            )
        return_changed = payload.return_status != order.return_status
        order.return_status = payload.return_status
        if payload.return_status == "refunded":
            order.payment_status = "refunded"
            for it in order.items:  # 退款＝貨返，回補庫存
                if it.product_id:
                    p = (
                        db.query(models.Product)
                        .filter(models.Product.id == it.product_id)
                        .first()
                    )
                    if p:
                        p.stock += it.quantity
            release_gift(db, order)
    if payload.return_note is not None:
        order.return_note = payload.return_note

    db.commit()
    db.refresh(order)
    # 訂單狀態變 → 通知；退貨狀態變 → 通知。寄去客人帳戶 email（唔用表格填嘅任意地址）
    to = order.user.email if order.user else None
    if status_changed and to:
        subject, text, html = format_status_update(order)
        background.add_task(send_email, to, subject, text, html)
    if return_changed and to:
        subject, text, html = format_return_customer(order)
        background.add_task(send_email, to, subject, text, html)
    return order


@router.delete("/orders/{order_id}")
def delete_order(order_id: int, db: Session = Depends(get_db)):
    """刪除訂單（例如測試單）。未出貨（new / paid）嘅單刪走＝貨返，回補庫存；
    取消／已退款嗰啲之前已經回補過，唔再加。"""
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="搵唔到訂單")
    if order.status in ("new", "paid"):
        for it in order.items:
            if it.product_id:
                p = db.query(models.Product).filter(models.Product.id == it.product_id).first()
                if p:
                    p.stock += it.quantity
        release_gift(db, order)
    db.delete(order)  # order_items 會一齊刪（cascade）
    db.commit()
    return {"ok": True}


# ── 網站設定（頂部公告橫幅）──────────────────
@router.get("/settings", response_model=schemas.SiteSettingOut)
def read_site_settings(db: Session = Depends(get_db)):
    return get_site_settings(db)


@router.patch("/settings", response_model=schemas.SiteSettingOut)
def update_site_settings(
    payload: schemas.SiteSettingUpdate, db: Session = Depends(get_db)
):
    row = get_site_settings(db)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return row


# ── 商品 ────────────────────────────────────
@router.get("/products", response_model=list[schemas.ProductOut])
def all_products(db: Session = Depends(get_db)):
    return (
        db.query(models.Product)
        .order_by(models.Product.sort_order, models.Product.id)
        .all()
    )


def _place_after(db: Session, product: models.Product, after_slug: str) -> None:
    """將 product 排喺 after_slug 嗰件之後（"" = 最前），然後全部重新編號 1..n。"""
    others = [
        p for p in db.query(models.Product)
        .order_by(models.Product.sort_order, models.Product.id)
        .all()
        if p.id != product.id
    ]
    if after_slug == "":
        idx = 0
    else:
        idx = next((i + 1 for i, p in enumerate(others) if p.slug == after_slug), len(others))
    others.insert(idx, product)
    for n, p in enumerate(others, start=1):
        p.sort_order = n


@router.post("/products", response_model=schemas.ProductOut, status_code=201)
def create_product(payload: schemas.ProductCreate, db: Session = Depends(get_db)):
    if db.query(models.Product).filter(models.Product.slug == payload.slug).first():
        raise HTTPException(status_code=409, detail=f"slug 已存在：{payload.slug}")
    data = payload.model_dump(exclude={"after_slug"})
    product = models.Product(**data)
    db.add(product)
    db.flush()
    if payload.after_slug is not None:
        _place_after(db, product, payload.after_slug)
    db.commit()
    db.refresh(product)
    return product


@router.patch("/products/{product_id}", response_model=schemas.ProductOut)
def update_product(
    product_id: int,
    payload: schemas.ProductUpdate,
    db: Session = Depends(get_db),
):
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="搵唔到商品")
    data = payload.model_dump(exclude_unset=True)
    after_slug = data.pop("after_slug", None)
    for key, value in data.items():
        setattr(product, key, value)
    if after_slug is not None:
        _place_after(db, product, after_slug)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/products/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="搵唔到商品")
    # 保留歷史訂單快照：將引用咗呢件商品嘅 order_item.product_id 設為 NULL
    db.query(models.OrderItem).filter(
        models.OrderItem.product_id == product_id
    ).update({models.OrderItem.product_id: None})
    db.delete(product)
    db.commit()
    return {"ok": True}


# ── 圖片上載 ────────────────────────────────
MAX_UPLOAD = 10 * 1024 * 1024  # 10MB


@router.post("/upload")
async def upload_image(
    file: UploadFile = File(...), db: Session = Depends(get_db)
):
    """後台上載商品圖 → 壓縮縮細 → 存入 DB → 回傳完整 URL。"""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="冇收到檔案")
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(status_code=413, detail="圖片太大（上限 10MB）")
    try:
        im = PILImage.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="唔係有效嘅圖片檔")
    im.thumbnail((1200, 1200))  # 縮到最長邊 1200px，慳空間
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=85)
    record = models.Image(data=buf.getvalue(), content_type="image/jpeg")
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"url": f"{settings.public_base_url}/api/images/{record.id}"}


# ── 分類 ────────────────────────────────────
def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


@router.get("/categories", response_model=list[schemas.CategoryOut])
def admin_categories(db: Session = Depends(get_db)):
    return (
        db.query(models.Category)
        .order_by(models.Category.sort_order, models.Category.id)
        .all()
    )


@router.post("/categories", response_model=schemas.CategoryOut, status_code=201)
def create_category(payload: schemas.CategoryCreate, db: Session = Depends(get_db)):
    slug = (payload.slug or _slugify(payload.name_en or payload.name)).strip()
    if not slug:  # 中文名冇英文 → 用流水號
        slug = f"cat-{db.query(models.Category).count() + 1}"
    base, n = slug, 2
    while db.query(models.Category).filter(models.Category.slug == slug).first():
        slug, n = f"{base}-{n}", n + 1
    cat = models.Category(
        slug=slug,
        name=payload.name,
        name_en=payload.name_en,
        tagline=payload.tagline,
        cover=payload.cover,
        sort_order=payload.sort_order,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.patch("/categories/{cat_id}", response_model=schemas.CategoryOut)
def update_category(
    cat_id: int, payload: schemas.CategoryUpdate, db: Session = Depends(get_db)
):
    cat = db.query(models.Category).filter(models.Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="搵唔到分類")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cat, k, v)
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/categories/{cat_id}")
def delete_category(cat_id: int, db: Session = Depends(get_db)):
    cat = db.query(models.Category).filter(models.Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="搵唔到分類")
    if (
        db.query(models.Product)
        .filter(models.Product.category == cat.slug)
        .count()
    ):
        raise HTTPException(status_code=400, detail="呢個分類仲有商品，唔可以刪")
    db.delete(cat)
    db.commit()
    return {"ok": True}


# ── 留言 ────────────────────────────────────
@router.get("/notes", response_model=list[schemas.NoteOut])
def all_notes(db: Session = Depends(get_db)):
    """後台睇客人留言（最新喺上）。"""
    return db.query(models.Note).order_by(models.Note.created_at.desc()).all()


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db)):
    """刪除留言（測試／垃圾留言）。"""
    note = db.query(models.Note).filter(models.Note.id == note_id).first()
    if not note:
        raise HTTPException(status_code=404, detail="搵唔到留言")
    db.delete(note)
    db.commit()
    return {"ok": True}


# ── 流量（瀏覽次數）────────────────────────────
HK_TZ = timezone(timedelta(hours=8))
KEEP_VIEWS_DAYS = 400  # 瀏覽紀錄保留大約一年多，舊嘅自動刪，唔好食爆 Neon 免費 0.5 GB

PAGE_LABELS = {
    "/": "主頁（忘聲海）",
    "/about": "About",
    "/aura": "Aura",
    "/story": "Story 故事",
    "/gallery": "Gallery",
    "/shop": "Store 商店",
    "/orders": "我的訂單",
    "/policy": "條款與政策",
    "/faq": "常見問題",
}


def _hk_date(dt: datetime) -> date:
    if dt.tzinfo is None:  # DB 存嘅係 UTC（冇時區）
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(HK_TZ).date()


@router.get("/stats")
def traffic_stats(days: int = 30, db: Session = Depends(get_db)):
    """後台「流量」：最近 N 日每日瀏覽次數 / 訪客數 + 最多人睇嘅頁面（香港時間計）。"""
    days = max(7, min(days, 90))
    now = datetime.now(timezone.utc)
    db.query(models.PageView).filter(
        models.PageView.created_at < now - timedelta(days=KEEP_VIEWS_DAYS)
    ).delete(synchronize_session=False)
    db.commit()

    today = now.astimezone(HK_TZ).date()
    first_day = today - timedelta(days=days - 1)
    since = datetime.combine(first_day, datetime.min.time(), HK_TZ).astimezone(timezone.utc)
    rows = (
        db.query(models.PageView.path, models.PageView.visitor, models.PageView.created_at)
        .filter(models.PageView.created_at >= since.replace(tzinfo=None))
        .all()
    )

    daily_views: Counter = Counter()
    daily_visitors: dict[date, set] = defaultdict(set)
    page_views: Counter = Counter()
    page_visitors: dict[str, set] = defaultdict(set)
    for path, visitor, created_at in rows:
        d = _hk_date(created_at)
        if d < first_day:
            continue
        daily_views[d] += 1
        daily_visitors[d].add(visitor)
        page_views[path] += 1
        page_visitors[path].add(visitor)

    def summary(start: date) -> dict:
        views = sum(n for d, n in daily_views.items() if d >= start)
        visitors = set().union(*(v for d, v in daily_visitors.items() if d >= start))
        return {"views": views, "visitors": len(visitors)}

    names = dict(db.query(models.Product.slug, models.Product.name).all())

    def label(path: str) -> str:
        if path.startswith("/product/"):
            slug = path.removeprefix("/product/")
            return f"產品：{names.get(slug, slug)}"
        return PAGE_LABELS.get(path, path)

    return {
        "days": days,
        "today": summary(today),
        "last7": summary(today - timedelta(days=6)),
        "period": summary(first_day),
        "daily": [
            {
                "date": (d := first_day + timedelta(days=i)).isoformat(),
                "views": daily_views[d],
                "visitors": len(daily_visitors[d]),
            }
            for i in range(days)
        ],
        "pages": [
            {"path": p, "label": label(p), "views": n, "visitors": len(page_visitors[p])}
            for p, n in page_views.most_common(20)
        ],
    }
