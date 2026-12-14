"""Shared auth decorators and secure image upload validation helpers."""

from functools import wraps
import io
import os
import uuid
from flask import current_app, jsonify, session
from database import db
from models import User
from translations import msg

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}


def get_current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return db.session.get(User, uid)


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


def _is_valid_image_bytes(raw_bytes):
    if len(raw_bytes) < 12:
        return False
    # Check magic bytes first (JPEG, PNG, WEBP)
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
    """Validate file extension, size, and image integrity, then write safely to uploads/."""
    if not file_storage or not file_storage.filename:
        return None, None

    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(msg("invalid_file", session.get("lang", "en")))

    raw_bytes = file_storage.read()
    max_mb = int(os.environ.get("MAX_UPLOAD_MB", "8"))
    if len(raw_bytes) > max_mb * 1024 * 1024:
        raise ValueError(f"Image exceeds maximum allowed size of {max_mb} MB.")

    if not _is_valid_image_bytes(raw_bytes):
        raise ValueError("Uploaded file is not a valid JPEG, PNG, or WEBP image.")

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    safe_name = f"{prefix}_{uuid.uuid4().hex}.{ext}"
    target_path = os.path.join(upload_dir, safe_name)
    with open(target_path, "wb") as fp:
        fp.write(raw_bytes)

    return safe_name, raw_bytes
