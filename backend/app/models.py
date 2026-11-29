from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    LargeBinary,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(120))
    # 個人資料（地址簿）：落單時自動填好，唔使次次再打
    phone = Column(String(40))
    address = Column(Text)
    is_admin = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    # 忘記密碼：重設驗證碼 + 到期時間
    reset_code = Column(String(6))
    reset_expires = Column(DateTime)
    reset_attempts = Column(Integer, default=0)  # 驗證碼試錯次數，夠 5 次即作廢
    # 改密碼 / 重設密碼時 +1，令所有舊 token 即時失效
    token_version = Column(Integer, default=0, nullable=False)

    # Email 驗證：註冊後寄 6 位碼，驗證咗先可以落單
    email_verified = Column(Boolean, default=False, nullable=False)
    verify_code = Column(String(6))
    verify_expires = Column(DateTime)
    verify_attempts = Column(Integer, default=0)

    orders = relationship("Order", back_populates="user")
    favorites = relationship(
        "Favorite", back_populates="user", cascade="all, delete-orphan"
    )


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    slug = Column(String(40), unique=True, index=True, nullable=False)  # bag | grip
    name = Column(String(80), nullable=False)
    name_en = Column(String(80))
    tagline = Column(String(200))
    cover = Column(String(300))
    sort_order = Column(Integer, default=0, nullable=False)


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    slug = Column(String(80), unique=True, index=True, nullable=False)  # e.g. bag-cloud
    name = Column(String(200), nullable=False)
    name_en = Column(String(200))
    category = Column(String(40), index=True, nullable=False)  # bag | grip
    price = Column(Numeric(10, 2), nullable=False)  # HKD
    currency = Column(String(8), default="HKD", nullable=False)
    img = Column(String(300))
    gallery = Column(JSON, default=list)  # list[str] 圖片路徑
    tags = Column(JSON, default=list)  # list[str]
    variants = Column(JSON, default=list)  # list[str] 顏色等選項（例：["Blue", "White"]），落單時揀
    sizes = Column(JSON, default=list)  # list[str] 尺碼選項（例：["S", "M", "L", "XL"]），落單時揀
    note = Column(Text)
    stock = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    sort_order = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)


class SiteSetting(Base):
    """網站設定：永遠得一行（id=1）。而家淨係放頂部公告橫幅嘅嘢。"""

    __tablename__ = "site_settings"

    id = Column(Integer, primary_key=True)
    announce_enabled = Column(Boolean, default=True, nullable=False)
    announce_text = Column(Text, default="", nullable=False)
    announce_font_size = Column(Integer, default=12, nullable=False)  # px
    announce_speed = Column(Integer, default=18, nullable=False)  # 行一個螢幕闊度要幾多秒
    announce_bg = Column(String(20), default="#e9f1fa", nullable=False)
    announce_color = Column(String(20), default="#2f4d73", nullable=False)
    # 免運門檻：商品合計去到呢個數就免運費，唔夠就運費到付
    free_shipping_min = Column(Numeric(10, 2), default=200, nullable=False)
    # 滿額贈品：商品合計去到 gift_min 就每張單送一份；送晒（gift_remaining = 0）就自動停
    gift_enabled = Column(Boolean, default=False, nullable=False)
    gift_min = Column(Numeric(10, 2), default=100, nullable=False)
    gift_name = Column(String(120), default="Woven Bag", nullable=False)
    gift_img = Column(String(300), default="", nullable=False)  # 後台上載；未有就用 🎁 代替
    gift_popup_text = Column(Text, default="", nullable=False)  # 開網站彈窗文字
    gift_remaining = Column(Integer, default=0, nullable=False)  # 仲剩幾多份可以送
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    @property
    def gift_active(self) -> bool:
        return bool(self.gift_enabled) and (self.gift_remaining or 0) > 0


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True)
    order_no = Column(String(20), unique=True, index=True)  # 例如 2026070901（日期+當日序號）
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String(20), default="new", nullable=False)
    # new | paid | shipped | done | cancelled

    # —— 付款相關：預留畀將來 Stripe，而家人手收錢 ——
    payment_status = Column(String(20), default="unpaid", nullable=False)
    # unpaid | paid | refunded
    payment_method = Column(String(20))  # manual | stripe
    stripe_session_id = Column(String(200))

    subtotal = Column(Numeric(10, 2), default=0, nullable=False)
    shipping_fee = Column(Numeric(10, 2), default=0, nullable=False)
    # "free" = 免運費（夠門檻）｜"collect" = 運費到付（唔夠）
    # 舊訂單係 NULL（嗰陣未有呢個規則），前台唔會顯示運費行
    shipping_mode = Column(String(12))
    total = Column(Numeric(10, 2), default=0, nullable=False)
    currency = Column(String(8), default="HKD", nullable=False)

    # 收貨/聯絡資料
    contact_name = Column(String(120), nullable=False)
    contact_phone = Column(String(40), nullable=False)
    contact_email = Column(String(255))
    shipping_address = Column(Text, nullable=False)
    note = Column(Text)

    # 退貨（客人申請 → 後台審批 → 退款）
    return_status = Column(String(20))  # None｜requested｜approved｜rejected｜refunded
    return_no = Column(String(24), index=True)  # 退貨編號，例如 R2026070901
    return_reason = Column(Text)  # 客人填嘅退貨原因
    return_note = Column(Text)  # 後台備註：退貨編號/寄件方式，或拒絕原因

    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    user = relationship("User", back_populates="orders")
    items = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"))  # 可為空（商品日後刪咗）
    # 落單一刻嘅快照，避免日後改價/改名影響歷史訂單
    product_slug = Column(String(80))
    product_name = Column(String(200), nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)
    quantity = Column(Integer, default=1, nullable=False)
    line_total = Column(Numeric(10, 2), nullable=False)

    order = relationship("Order", back_populates="items")


class Favorite(Base):
    __tablename__ = "favorites"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    user = relationship("User", back_populates="favorites")


class Image(Base):
    """後台上載嘅商品圖，存喺 DB（Render 重新部署都唔會唔見，唔使外部儲存）。"""

    __tablename__ = "images"

    id = Column(Integer, primary_key=True)
    data = Column(LargeBinary, nullable=False)
    content_type = Column(String(50), default="image/jpeg", nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class Note(Base):
    """首頁「留言」—— 客人留低嘅說話，除咗 email 畀 Venus，亦存低畀後台睇返。"""

    __tablename__ = "notes"

    id = Column(Integer, primary_key=True)
    nickname = Column(String(120))  # 客人簡稱，可為空
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class PageView(Base):
    """瀏覽紀錄：客人每開一頁記一行，畀後台「流量」睇瀏覽次數 / 訪客數。
    visitor 係瀏覽器隨機產生嘅匿名 ID（唔係 IP、唔連帳戶），只用嚟數「幾多個人」。"""

    __tablename__ = "page_views"

    id = Column(Integer, primary_key=True)
    path = Column(String(200), nullable=False)  # 例：/、/shop、/product/tote-suede
    visitor = Column(String(40), nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False, index=True)
