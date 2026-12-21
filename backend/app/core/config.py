import logging
import os
import secrets
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, model_validator

logger = logging.getLogger(__name__)

# Values that must never be accepted as a real JWT signing key.
_PLACEHOLDER_SECRETS = {
    "",
    "super_secret_development_key",
    "replace_me_with_a_secure_random_hex_string",
    "changeme",
    "secret",
}
_MIN_SECRET_LENGTH = 32

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_DEFAULT_SQLITE_PATH = os.path.join(_BACKEND_DIR, "strongape.db").replace("\\", "/")
_DEFAULT_DATABASE_URL = f"sqlite+aiosqlite:///{_DEFAULT_SQLITE_PATH}"
_DEFAULT_STATIC_DIR = os.path.join(_BACKEND_DIR, "app", "static").replace("\\", "/")

class Settings(BaseSettings):
    APP_NAME: str = "StrongApe API"
    # "production" (default) or "development". Production refuses insecure settings.
    ENVIRONMENT: str = Field(default="production")
    DEBUG: bool = False
    # Log every SQL statement. Off by default: it writes password hashes and chat text to logs.
    DB_ECHO: bool = False

    # Security Config
    # No default: must be set to a long random value (openssl rand -hex 32).
    JWT_SECRET_KEY: str = Field(default="")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

    # Comma-separated list of browser origins allowed to call the API and open WebSockets.
    CORS_ORIGINS: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173"
    )

    # Add example gyms, athletes, communities, challenges and posts on start-up so the
    # site doesn't look empty. Safe to leave on; set to false once real users arrive.
    SEED_DEMO_DATA: bool = True

    # Rate limiting (requests per window, per client)
    RATE_LIMIT_ENABLED: bool = True
    # How many proxies in front of the app append to X-Forwarded-For. The client
    # address is taken that many entries from the right, because entries further
    # left are written by the client and can be faked. 0 ignores the header.
    TRUSTED_PROXY_HOPS: int = Field(default=1, ge=0, le=5)
    
    # DB URL — SQLite by default for local dev; use PostgreSQL in production via .env
    DATABASE_URL: str = Field(default=_DEFAULT_DATABASE_URL)
    REDIS_URL: str | None = Field(default=None)
    STATIC_DIR: str = Field(default=_DEFAULT_STATIC_DIR)
    
    # Google Sign-In
    GOOGLE_CLIENT_ID: str = Field(default="")

    # Google Gemini (Food Scanner & Workout Routines)
    GEMINI_API_KEY: str = Field(default="")
    # gemini-2.5-flash and gemini-2.5-flash-lite were retired in December 2026; the API
    # names gemini-3.5-flash-lite as the replacement. Unknown names are skipped at runtime.
    GEMINI_MODEL: str = Field(default="gemini-3.5-flash-lite")
    GEMINI_FALLBACK_MODELS: str = Field(default="gemini-3.5-flash")

    # Supabase Storage configuration for sharing media
    SUPABASE_URL: str = Field(default="")
    SUPABASE_KEY: str = Field(default="")

    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() not in ("development", "dev", "local", "test")

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @model_validator(mode="after")
    def _check_security_settings(self) -> "Settings":
        weak = (
            self.JWT_SECRET_KEY.strip() in _PLACEHOLDER_SECRETS
            or len(self.JWT_SECRET_KEY) < _MIN_SECRET_LENGTH
        )
        if weak:
            if self.is_production:
                raise ValueError(
                    "JWT_SECRET_KEY is missing, a placeholder, or shorter than "
                    f"{_MIN_SECRET_LENGTH} characters. Set it to a random value "
                    "(openssl rand -hex 32) in backend/.env."
                )
            # Development only: use a throwaway key so nothing is ever signed with a
            # publicly known secret. Tokens stop working when the server restarts.
            logger.warning(
                "JWT_SECRET_KEY not set; using a random per-process key (ENVIRONMENT=%s).",
                self.ENVIRONMENT,
            )
            self.JWT_SECRET_KEY = secrets.token_hex(32)
        if self.JWT_ALGORITHM not in ("HS256", "HS384", "HS512"):
            raise ValueError("JWT_ALGORITHM must be one of HS256, HS384, HS512")
        if self.is_production:
            if "*" in self.cors_origins_list:
                raise ValueError("CORS_ORIGINS must list explicit origins in production, not '*'")
            if "CORS_ORIGINS" not in self.model_fields_set:
                # The default only allows localhost, so the deployed frontend would be
                # blocked by CORS and the backend would look unreachable.
                raise ValueError(
                    "CORS_ORIGINS must be set in production to your frontend address(es), "
                    "for example https://your-app.vercel.app (comma-separated)."
                )
            if "DATABASE_URL" not in self.model_fields_set:
                # The SQLite default lives on the server's disk, which many hosts wipe on
                # every deploy, so all data would be lost.
                raise ValueError(
                    "DATABASE_URL must be set in production (a PostgreSQL connection URL)."
                )
        return self

settings = Settings()
