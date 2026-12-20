"""Shared auth decorators (JWT + session cookie), RBAC guards, and secure image upload validation."""

from datetime import datetime, timedelta, timezone
from functools import wraps
import io
import os
import jwt
from flask import current_app, jsonify, request, session
from database import db
from models import User
from services.media_storage import store_image_bytes
from translations import msg

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    hours = int(current_app.config.get("JWT_EXPIRES_HOURS", 24))
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(hours=hours),
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def get_current_user():
    # 1. Check Bearer token header (used by decoupled React SPA across origins)
    auth_header = request.headers.get("Authorization") or ""
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        payload = decode_access_token(token)
        if payload and payload.get("sub"):
            try:
                user = db.session.get(User, int(payload["sub"]))
                if user and (user.is_active is None or user.is_active):
                    return user
            except (TypeError, ValueError):
                return None
        return None

    # 2. Fallback to HttpOnly session cookie (same-origin / Vite proxy / tests)
    uid = session.get("user_id")
    if not uid:
        return None
    user = db.session.get(User, uid)
    if user and user.is_active is False:
        return None
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": msg("auth_required", session.get("lang", "en"))}), 401
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": msg("auth_required", session.get("lang", "en"))}), 401
        if user.role != "admin":
            return jsonify({"error": msg("admin_required", session.get("lang", "en"))}), 403
        return fn(*args, **kwargs)
    return wrapper


def validate_image_upload(file_storage) -> tuple[str, bytes]:
    """Validate uploaded image extension, size, magic bytes, and Pillow integrity."""
    if not file_storage or not file_storage.filename:
        raise ValueError("No image file provided.")

    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(msg("invalid_file", session.get("lang", "en")))

    raw_bytes = file_storage.read()
    max_mb = int(os.environ.get("MAX_UPLOAD_MB", "8"))
    if len(raw_bytes) > max_mb * 1024 * 1024:
        raise ValueError(f"Image exceeds maximum allowed size of {max_mb} MB.")

    if not _is_valid_image_bytes(raw_bytes):
        raise ValueError("Uploaded file is not a valid JPEG, PNG, or WEBP image.")

    return ext, raw_bytes


def _is_valid_image_bytes(raw_bytes: bytes) -> bool:
    if len(raw_bytes) < 12:
        return False
    is_jpeg = raw_bytes[:3] == b"\xff\xd8\xff"
    is_png = raw_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    is_webp = raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP"
    if not (is_jpeg or is_png or is_webp):
        return False
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(raw_bytes))
        img.verify()
    except ImportError:
        pass
    except Exception:
        return False
    return True


def save_uploaded_image(file_storage, prefix="issue"):
    """Validate and save uploaded image to configured media storage (Cloudinary or local UPLOAD_FOLDER)."""
    if not file_storage or not file_storage.filename:
        return None, None
    ext, raw_bytes = validate_image_upload(file_storage)
    stored_ref, _backend_used, _fallback_note = store_image_bytes(
        raw_bytes=raw_bytes,
        ext=ext,
        prefix=prefix,
        upload_dir=current_app.config["UPLOAD_FOLDER"],
    )
    return stored_ref, raw_bytes
