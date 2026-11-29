from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from . import models  # noqa: F401  —— 令 SQLAlchemy 認得所有 model
from .config import settings
from .database import Base, engine
from .routers import admin, auth, favorites, health, orders, products, settings as settings_router

# 輕量 migration：現有 SQLite DB 補返新加嘅欄，唔使 reset、保住資料。
# （Prod Postgres 由 create_all 起齊；呢個只喺 SQLite 行、失敗都唔阻啟動。）
_NEW_COLUMNS = {
    "orders": [
        ("shipping_mode", "VARCHAR(12)"),
        ("order_no", "VARCHAR(20)"),
        ("return_status", "VARCHAR(20)"),
        ("return_no", "VARCHAR(24)"),
        ("return_reason", "TEXT"),
        ("return_note", "TEXT"),
    ],
    "products": [
        ("variants", "JSON"),  # 顏色等選項
        ("sizes", "JSON"),  # 尺碼選項
    ],
    "site_settings": [
        ("free_shipping_min", "NUMERIC(10, 2)"),
        # 滿額贈品（有 DEFAULT，現有嗰行即刻有值，唔會 NULL）
        ("gift_enabled", "BOOLEAN DEFAULT FALSE"),
        ("gift_min", "NUMERIC(10, 2) DEFAULT 100"),
        ("gift_name", "VARCHAR(120) DEFAULT 'Woven Bag'"),
        ("gift_img", "VARCHAR(300) DEFAULT ''"),
        ("gift_popup_text", "TEXT DEFAULT ''"),
        ("gift_remaining", "INTEGER DEFAULT 0"),
    ],
    "users": [
        ("reset_code", "VARCHAR(6)"),
        ("reset_expires", "DATETIME"),
        ("phone", "VARCHAR(40)"),   # 個人資料（地址簿）
        ("address", "TEXT"),
        ("reset_attempts", "INTEGER"),
        ("token_version", "INTEGER DEFAULT 0"),
        # 唔設 DEFAULT：現有帳戶會係 NULL，下面統一當「已驗證」
        ("email_verified", "BOOLEAN"),
        ("verify_code", "VARCHAR(6)"),
        ("verify_expires", "DATETIME"),
        ("verify_attempts", "INTEGER"),
    ],
}


def _auto_migrate() -> None:
    """現有表補新欄。SQLite 用 PRAGMA 檢查；Postgres（Neon）用 ADD COLUMN IF NOT EXISTS，重複行都安全。"""
    is_sqlite = engine.url.get_backend_name().startswith("sqlite")
    try:
        with engine.begin() as conn:
            for table, cols in _NEW_COLUMNS.items():
                if is_sqlite:
                    existing = {
                        r[1] for r in conn.execute(text(f"PRAGMA table_info({table})"))
                    }
                    for name, ddl in cols:
                        if name not in existing:
                            conn.execute(
                                text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                            )
                else:
                    for name, ddl in cols:
                        pg_ddl = "TIMESTAMP" if ddl.upper() == "DATETIME" else ddl
                        conn.execute(
                            text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {pg_ddl}")
                        )
            # 新加嘅 JSON list 欄：舊行係 NULL，補返 []（唔係 API 會 validation error）
            conn.execute(text("UPDATE products SET variants = '[]' WHERE variants IS NULL"))
            conn.execute(text("UPDATE products SET sizes = '[]' WHERE sizes IS NULL"))
            conn.execute(
                text("UPDATE site_settings SET free_shipping_min = 200 WHERE free_shipping_min IS NULL")
            )
            conn.execute(text("UPDATE users SET token_version = 0 WHERE token_version IS NULL"))
            # 加 email 驗證之前已經註冊嘅帳戶：當已驗證，唔影響舊客人
            conn.execute(text("UPDATE users SET email_verified = TRUE WHERE email_verified IS NULL"))
    except Exception as e:  # noqa: BLE001
        print(f"[migrate] 略過 auto-migrate：{e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)  # 新表
    _auto_migrate()  # 現有表補新欄
    yield


# 正式環境唔公開 API 說明頁（/docs、/redoc、/openapi.json）
_docs = not settings.is_production
app = FastAPI(
    title="AURA_Sonica API",
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(products.router)
app.include_router(favorites.router)
app.include_router(orders.router)
app.include_router(settings_router.router)
app.include_router(admin.router)


@app.get("/")
def root():
    return {"name": "AURA_Sonica API"}
