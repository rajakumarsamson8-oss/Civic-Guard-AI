"""Environment-based configuration for CIVIC GUARD AI backend."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env", override=False)


def _normalize_database_url(raw_url: str | None) -> str:
    if not raw_url:
        return f"sqlite:///{(PROJECT_ROOT / 'civic_guard.db').as_posix()}"
    # Render / Neon often provide postgres:// which SQLAlchemy 2.x requires as postgresql+psycopg://
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    if raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        return raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw_url


DEV_FALLBACK_SECRET = "dev-civic-guard-change-me-in-production"
KNOWN_WEAK_SECRETS = {
    DEV_FALLBACK_SECRET,
    "replace-with-a-strong-random-64-char-secret-key",
    "changeme",
    "secret",
}


def validate_production_config(config_map: dict) -> None:
    """Enforce mandatory security invariants when running in production mode."""
    env = (config_map.get("FLASK_ENV") or os.environ.get("FLASK_ENV", "development")).strip().lower()
    if env != "production" or config_map.get("TESTING"):
        return

    secret = str(config_map.get("SECRET_KEY") or "").strip()
    if not secret or secret in KNOWN_WEAK_SECRETS or len(secret) < 32:
        raise RuntimeError(
            "Production startup blocked: SECRET_KEY must be a strong random string of at least 32 characters."
        )

    cors_origins = config_map.get("CORS_ORIGINS") or []
    if not cors_origins or any(o == "*" for o in cors_origins):
        raise RuntimeError(
            "Production startup blocked: CORS_ORIGINS must specify explicit trusted origin(s), never '*'."
        )

    boot_email = (os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or "").strip()
    boot_pw = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or ""
    if boot_email and len(boot_pw) < 8:
        raise RuntimeError(
            "Production startup blocked: BOOTSTRAP_ADMIN_PASSWORD must be at least 8 characters when BOOTSTRAP_ADMIN_EMAIL is set."
        )


def _default_cookie_secure(flask_env: str) -> bool:
    raw = os.environ.get("SESSION_COOKIE_SECURE")
    if raw is not None and raw.strip() != "":
        return raw.strip().lower() == "true"
    return flask_env.strip().lower() == "production"


def _default_cookie_samesite(flask_env: str, cookie_secure: bool) -> str:
    raw = os.environ.get("SESSION_COOKIE_SAMESITE")
    if raw is not None and raw.strip() != "":
        return raw.strip()
    if flask_env.strip().lower() == "production" and cookie_secure:
        return "None"
    return "Lax"


class Config:
    FLASK_ENV = (os.environ.get("FLASK_ENV", "development") or "development").strip().lower()
    # Persistent dev fallback key so sessions/JWTs survive dev reloads when SECRET_KEY isn't set
    SECRET_KEY = os.environ.get("SECRET_KEY") or DEV_FALLBACK_SECRET
    JWT_EXPIRES_HOURS = int(os.environ.get("JWT_EXPIRES_HOURS", "24"))

    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.environ.get("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or str(PROJECT_ROOT / "uploads")
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_MB", "8")) * 1024 * 1024

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = _default_cookie_secure(FLASK_ENV)
    SESSION_COOKIE_SAMESITE = _default_cookie_samesite(FLASK_ENV, SESSION_COOKIE_SECURE)
    ENABLE_PROXY_FIX = os.environ.get("ENABLE_PROXY_FIX", "").strip().lower() == "true" or FLASK_ENV == "production"

    CORS_ORIGINS = [
        o.strip()
        for o in (
            os.environ.get("CORS_ORIGINS")
            or "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
        ).split(",")
        if o.strip()
    ]

    # Local or Cloudflare-Tunneled Ollama Configuration (No paid APIs)
    AI_PROVIDER_MODE = (os.environ.get("AI_PROVIDER_MODE") or "auto").strip().lower()
    ALLOW_LOCAL_OLLAMA_IN_PROD = os.environ.get("ALLOW_LOCAL_OLLAMA_IN_PROD", "false").lower() == "true"
    OLLAMA_BASE_URL = (os.environ.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip().rstrip("/")
    OLLAMA_GATEWAY_URL = (os.environ.get("OLLAMA_GATEWAY_URL") or "").strip().rstrip("/")
    OLLAMA_VISION_MODEL = (os.environ.get("OLLAMA_VISION_MODEL") or "qwen2.5vl:3b").strip()
    OLLAMA_CHAT_MODEL = (os.environ.get("OLLAMA_CHAT_MODEL") or "qwen2.5:3b").strip()
    OLLAMA_GATEWAY_TOKEN = (os.environ.get("OLLAMA_GATEWAY_TOKEN") or "").strip()
    CF_ACCESS_CLIENT_ID = (os.environ.get("CF_ACCESS_CLIENT_ID") or "").strip()
    CF_ACCESS_CLIENT_SECRET = (os.environ.get("CF_ACCESS_CLIENT_SECRET") or "").strip()
    OLLAMA_TIMEOUT_SECONDS = int(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "120"))
    AI_MAX_IMAGE_DIM = int(os.environ.get("AI_MAX_IMAGE_DIM", "1280"))
    AI_RATE_LIMIT_PER_MINUTE = int(os.environ.get("AI_RATE_LIMIT_PER_MINUTE", "15"))

    # Optional Cloudflare Workers AI Configuration (Free-tier compatible; production opt-in)
    CLOUDFLARE_ACCOUNT_ID = (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or "").strip()
    CLOUDFLARE_API_TOKEN = (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip()
    CF_AI_CHAT_MODEL = (os.environ.get("CF_AI_CHAT_MODEL") or "@cf/google/gemma-4-26b-a4b-it").strip()
    CF_AI_VISION_MODEL = (os.environ.get("CF_AI_VISION_MODEL") or "@cf/google/gemma-4-26b-a4b-it").strip()
    CF_AI_TIMEOUT_SECONDS = max(1, int(os.environ.get("CF_AI_TIMEOUT_SECONDS", "45")))

    # Duplicate Detection Settings
    DUPLICATE_RADIUS_METERS = float(os.environ.get("DUPLICATE_RADIUS_METERS", "250"))
    DUPLICATE_WINDOW_DAYS = int(os.environ.get("DUPLICATE_WINDOW_DAYS", "14"))
    DUPLICATE_SIMILARITY_THRESHOLD = float(os.environ.get("DUPLICATE_SIMILARITY_THRESHOLD", "0.45"))
