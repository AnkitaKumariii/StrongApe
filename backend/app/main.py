import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Fix UnicodeEncodeError on Windows for emojis in terminal logs
if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr.encoding.lower() != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8')

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import Base, engine
from app.core.errors import register_error_handlers
from app.routes.api import api_router
from app.routes.ws_chats import ws_router
import app.models  # noqa: F401 — register all ORM models before create_all
from app.services import presence as presence_store


logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    description="Backend API for StrongApe - the gamified fitness social network",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Set CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routes
app.include_router(api_router, prefix="/api")
app.include_router(ws_router)  # WebSocket routes — no /api prefix

# Mount static directory for uploads
from fastapi.staticfiles import StaticFiles
import os
uploads_dir = os.path.join(settings.STATIC_DIR, "uploads")
os.makedirs(uploads_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=settings.STATIC_DIR), name="static")

# Register global error handlers
register_error_handlers(app)

@app.on_event("startup")
async def on_startup():
    # Redis degrades gracefully in local dev, but is mandatory in production (DEBUG=False)
    try:
        await presence_store.init_redis()
    except Exception as exc:
        logger.error(
            "Redis initialization failed. Check REDIS_URL in backend/.env — "
            "start Redis with `docker-compose up -d` if needed. Real-time presence disabled. Error: %s",
            exc
        )
        if not settings.DEBUG:
            raise exc

    # Database is required; crash startup if it fails
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as exc:
        logger.error(
            "Database connection failed (%s). Check DATABASE_URL in backend/.env — "
            "use SQLite for local dev or start PostgreSQL with `docker-compose up -d`.",
            settings.DATABASE_URL,
        )
        raise exc


@app.on_event("shutdown")
async def on_shutdown():
    await presence_store.close_redis()

@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "status": "healthy",
        "docs": "/docs"
    }
