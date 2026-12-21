import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Fix UnicodeEncodeError on Windows for emojis in terminal logs
if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr.encoding.lower() != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8')

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.body_limit import BodySizeLimitMiddleware
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.migrations import run_migrations
from app.services.challenge import ChallengeService
from app.services.demo_seed import seed_demo_data
from app.core.errors import register_error_handlers
from app.routes.api import api_router
from app.routes.ws_chats import ws_router
import app.models  # noqa: F401 — register all ORM models
from app.services import presence as presence_store


logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Redis is optional: presence and rate limits fall back to in-process memory.
    try:
        await presence_store.init_redis()
    except Exception as exc:
        logger.warning(
            "Redis unavailable (%s). Online status and rate limits are kept in memory. "
            "Check REDIS_URL if you expected Redis.",
            type(exc).__name__,
        )

    # Database is required; crash startup if it fails
    try:
        await run_migrations()
        async with AsyncSessionLocal() as db:
            await ChallengeService.ensure_default_challenges(db)
            if settings.SEED_DEMO_DATA:
                await seed_demo_data(db)
    except Exception as exc:
        # Don't log DATABASE_URL: it contains the database password.
        logger.error(
            "Database connection failed (%s). Check DATABASE_URL in backend/.env — "
            "use SQLite for local dev or start PostgreSQL with `docker-compose up -d`.",
            type(exc).__name__,
        )
        raise

    yield

    await presence_store.close_redis()


app = FastAPI(
    title=settings.APP_NAME,
    description="Backend API for StrongApe - the gamified fitness social network",
    version="1.0.0",
    # Interactive API docs only in development
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    lifespan=lifespan,
)

# Reject oversized bodies (and uploads without a valid token) before they are read.
# Added before CORS so CORS wraps it and its error replies still carry CORS headers.
app.add_middleware(BodySizeLimitMiddleware)

# CORS: explicit origin allowlist. Auth uses a bearer header, not cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/static/"):
        # Uploaded files are images only; never let a browser run them as a page.
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; sandbox")
    return response

# Register routes
app.include_router(api_router, prefix="/api")
app.include_router(ws_router)  # WebSocket routes — no /api prefix

# Mount static directory for uploads
from fastapi.staticfiles import StaticFiles
import os
uploads_dir = os.path.join(settings.STATIC_DIR, "uploads")
os.makedirs(uploads_dir, exist_ok=True)
# Only user uploads are public, not everything under STATIC_DIR.
app.mount("/static/uploads", StaticFiles(directory=uploads_dir), name="static")

# Register global error handlers
register_error_handlers(app)

@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "status": "healthy",
    }
