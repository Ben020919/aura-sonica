from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ── 分類 / 商品 ──────────────────────────────
class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    name_en: str | None = None
    tagline: str | None = None
    cover: str | None = None


class NoteIn(BaseModel):
    nickname: str | None = Field(default=None, max_length=40)
    message: str = Field(min_length=1, max_length=2000)


class PageViewIn(BaseModel):
    path: str = Field(min_length=1, max_length=200)
    visitor: str = Field(min_length=8, max_length=40)


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nickname: str | None = None
    message: str
    created_at: datetime


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    name_en: str | None = None
    category: str
    price: float
    currency: str
    img: str | None = None
    gallery: list[str] = []
    tags: list[str] = []
    variants: list[str] = []
    sizes: list[str] = []
    note: str | None = None
    stock: int
    is_active: bool


# ── 認證 ────────────────────────────────────
class UserCreate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    name: str | None = None
    phone: str | None = None
    address: str | None = None
    is_admin: bool
    email_verified: bool = False


class ProfileUpdate(BaseModel):
    """個人資料（地址簿）"""
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=500)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ForgotRequest(BaseModel):
    email: EmailStr


class VerifyEmailRequest(BaseModel):
    code: str = Field(max_length=10)


class ResetRequest(BaseModel):
    email: EmailStr
    code: str = Field(max_length=10)
    password: str = Field(min_length=8, max_length=128)


# ── 網站設定（頂部公告橫幅）──────────────────
class SiteSettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    announce_enabled: bool
    announce_text: str
    announce_font_size: int
    announce_speed: int
    announce_bg: str
    announce_color: str
    free_shipping_min: float
    gift_enabled: bool
    gift_min: float
    gift_name: str
    gift_img: str
    gift_popup_text: str
    gift_remaining: int
    gift_active: bool  # 開咗 + 仲有剩 → 前台先顯示彈窗 / 購物車提示


class SiteSettingUpdate(BaseModel):
    announce_enabled: bool | None = None
    announce_text: str | None = None
    announce_font_size: int | None = Field(default=None, ge=8, le=32)
    announce_speed: int | None = Field(default=None, ge=5, le=120)
    announce_bg: str | None = None
    announce_color: str | None = None
    free_shipping_min: float | None = Field(default=None, ge=0)
    gift_enabled: bool | None = None
    gift_min: float | None = Field(default=None, ge=0)
    gift_name: str | None = Field(default=None, min_length=1, max_length=120)
    gift_img: str | None = Field(default=None, max_length=300)
    gift_popup_text: str | None = Field(default=None, max_length=300)
    gift_remaining: int | None = Field(default=None, ge=0, le=100_000)


# ── 訂單 ────────────────────────────────────
class OrderItemIn(BaseModel):
    product_slug: str = Field(max_length=120)
    quantity: int = Field(ge=1, le=99)
    variant: str | None = Field(default=None, max_length=60)  # 顏色等選項（例：Blue）
    size: str | None = Field(default=None, max_length=30)  # 尺碼（例：M）


class OrderCreate(BaseModel):
    items: list[OrderItemIn] = Field(min_length=1, max_length=30)
    contact_name: str = Field(min_length=1, max_length=120)
    contact_phone: str = Field(min_length=1, max_length=40)
    contact_email: EmailStr | None = None
    shipping_address: str = Field(min_length=1, max_length=500)
    note: str | None = Field(default=None, max_length=1000)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_slug: str | None = None
    product_name: str
    unit_price: float
    quantity: int
    line_total: float


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_no: str | None = None
    status: str
    payment_status: str
    payment_method: str | None = None
    subtotal: float
    shipping_fee: float
    shipping_mode: str | None = None
    total: float
    currency: str
    contact_name: str
    contact_phone: str
    contact_email: str | None = None
    shipping_address: str
    note: str | None = None
    return_status: str | None = None
    return_no: str | None = None
    return_reason: str | None = None
    return_note: str | None = None
    created_at: datetime
    items: list[OrderItemOut] = []


class ReturnCreate(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


# ── 後台（管理員）──────────────────────────
class OrderAdminUpdate(BaseModel):
    status: str | None = None
    payment_status: str | None = None
    return_status: str | None = None
    return_note: str | None = None


class ProductCreate(BaseModel):
    slug: str = Field(min_length=1)
    name: str = Field(min_length=1)
    name_en: str | None = None
    category: str = Field(min_length=1)
    price: float = Field(ge=0)
    img: str | None = None
    gallery: list[str] = []
    tags: list[str] = []
    variants: list[str] = []
    sizes: list[str] = []
    note: str | None = None
    stock: int = Field(default=0, ge=0)
    is_active: bool = True
    sort_order: int = 0
    # 擺喺邊：某件商品嘅 slug（排喺佢之後）、"" = 最前、None = 唔改
    after_slug: str | None = None


class ProductUpdate(BaseModel):
    name: str | None = None
    name_en: str | None = None
    category: str | None = None
    price: float | None = Field(default=None, ge=0)
    img: str | None = None
    gallery: list[str] | None = None
    tags: list[str] | None = None
    variants: list[str] | None = None
    sizes: list[str] | None = None
    note: str | None = None
    stock: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    sort_order: int | None = None
    after_slug: str | None = None  # 擺喺邊（同 ProductCreate）


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1)
    name_en: str | None = None
    tagline: str | None = None
    cover: str | None = None
    slug: str | None = None  # 唔畀就後端自動生成
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: str | None = None
    name_en: str | None = None
    tagline: str | None = None
    cover: str | None = None
    sort_order: int | None = None
