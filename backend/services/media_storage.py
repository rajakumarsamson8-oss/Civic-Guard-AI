"""Persistent media storage service (optional Cloudinary with local disk fallback).

Preserves local UPLOAD_FOLDER storage as default while allowing persistent
HTTPS image hosting on free-tier deployments via Cloudinary REST API.
Never raises on remote storage errors during complaint/repair upload — falls
back automatically to local storage so civic workflows remain operational.
"""

from __future__ import annotations

import hashlib
import logging
import os
import time
from urllib.parse import urlparse
import uuid
import requests

logger = logging.getLogger(__name__)

MAX_STORED_REF_LEN = 255


def parse_cloudinary_config() -> dict:
    """Resolve Cloudinary settings strictly from environment variables (never hardcoded)."""
    cloud_name = (os.environ.get("CLOUDINARY_CLOUD_NAME") or "").strip()
    api_key = (os.environ.get("CLOUDINARY_API_KEY") or "").strip()
    api_secret = (os.environ.get("CLOUDINARY_API_SECRET") or "").strip()
    upload_preset = (os.environ.get("CLOUDINARY_UPLOAD_PRESET") or "").strip()
    folder = (os.environ.get("CLOUDINARY_UPLOAD_FOLDER") or "civic-guard-ai").strip().strip("/")

    raw_url = (os.environ.get("CLOUDINARY_URL") or "").strip()
    if raw_url.startswith("cloudinary://") and not (cloud_name and api_key and api_secret):
        parsed = urlparse(raw_url)
        cloud_name = cloud_name or (parsed.hostname or "").strip()
        api_key = api_key or (parsed.username or "").strip()
        api_secret = api_secret or (parsed.password or "").strip()

    signed_ready = bool(cloud_name and api_key and api_secret)
    unsigned_ready = bool(cloud_name and upload_preset)
    return {
        "configured": signed_ready or unsigned_ready,
        "signed": signed_ready,
        "cloud_name": cloud_name,
        "api_key": api_key,
        "api_secret": api_secret,
        "upload_preset": upload_preset,
        "folder": folder or "civic-guard-ai",
    }


def get_media_storage_status() -> dict:
    """Return non-sensitive diagnostic info about active media storage backend."""
    mode = (os.environ.get("MEDIA_STORAGE_MODE") or "auto").strip().lower()
    if mode not in ("auto", "local", "cloudinary"):
        mode = "auto"
    cfg = parse_cloudinary_config()
    use_cloudinary = mode == "cloudinary" and cfg["configured"]
    if mode == "auto" and cfg["configured"]:
        use_cloudinary = True
    return {
        "mode": mode,
        "cloudinary_configured": cfg["configured"],
        "resolved_backend": "cloudinary" if use_cloudinary else "local",
    }


def resolve_image_url(stored_ref: str | None) -> str | None:
    """Convert a stored filename or remote HTTPS URL into a frontend-consumable URL."""
    if not stored_ref:
        return None
    ref = str(stored_ref).strip()
    if ref.startswith("https://") or ref.startswith("http://"):
        return ref
    return f"/uploads/{ref}"


def _build_cloudinary_signature(params: dict[str, str], api_secret: str) -> str:
    signing_str = "&".join(f"{k}={params[k]}" for k in sorted(params) if params[k] != "")
    return hashlib.sha1(f"{signing_str}{api_secret}".encode("utf-8")).hexdigest()


def _upload_to_cloudinary(raw_bytes: bytes, ext: str, public_id: str, cfg: dict) -> str:
    endpoint = f"https://api.cloudinary.com/v1_1/{cfg['cloud_name']}/image/upload"
    folder = cfg["folder"]
    data: dict[str, str] = {"folder": folder, "public_id": public_id}

    if cfg["signed"]:
        ts = str(int(time.time()))
        sign_params = {"folder": folder, "public_id": public_id, "timestamp": ts}
        data["timestamp"] = ts
        data["api_key"] = cfg["api_key"]
        data["signature"] = _build_cloudinary_signature(sign_params, cfg["api_secret"])
    else:
        data["upload_preset"] = cfg["upload_preset"]

    resp = requests.post(
        endpoint,
        data=data,
        files={"file": (f"{public_id}.{ext}", raw_bytes)},
        timeout=12,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Cloudinary upload returned HTTP {resp.status_code}")

    payload = resp.json()
    secure_url = (payload.get("secure_url") or "").strip()
    if not secure_url.startswith("https://") or len(secure_url) > MAX_STORED_REF_LEN:
        raise RuntimeError("Cloudinary response did not return a valid compact secure_url.")
    return secure_url


def store_image_bytes(raw_bytes: bytes, ext: str, prefix: str, upload_dir: str) -> tuple[str, str, str | None]:
    """Store validated image bytes persistently when Cloudinary is configured, else local disk.

    Returns (stored_reference, backend_used, fallback_reason).
    """
    unique_id = uuid.uuid4().hex
    public_id = f"{prefix}_{unique_id}"
    safe_name = f"{public_id}.{ext}"

    status = get_media_storage_status()
    mode = status["mode"]
    cfg = parse_cloudinary_config()

    should_try_cloudinary = (mode == "cloudinary" or (mode == "auto" and cfg["configured"]))
    if should_try_cloudinary:
        if not cfg["configured"]:
            logger.warning("MEDIA_STORAGE_MODE=cloudinary requested without credentials; falling back to local storage.")
        else:
            try:
                secure_url = _upload_to_cloudinary(raw_bytes, ext, public_id, cfg)
                return secure_url, "cloudinary", None
            except Exception as exc:
                logger.warning("Cloudinary upload failed (%s); falling back to local storage.", type(exc).__name__)
                fallback_msg = f"Cloudinary unavailable ({type(exc).__name__}); stored locally."
                _write_local(upload_dir, safe_name, raw_bytes)
                return safe_name, "local", fallback_msg

    _write_local(upload_dir, safe_name, raw_bytes)
    return safe_name, "local", None


def _write_local(upload_dir: str, safe_name: str, raw_bytes: bytes) -> None:
    os.makedirs(upload_dir, exist_ok=True)
    target_path = os.path.join(upload_dir, safe_name)
    with open(target_path, "wb") as fp:
        fp.write(raw_bytes)


def load_image_bytes(stored_ref: str | None, upload_dir: str) -> bytes | None:
    """Load bytes from local UPLOAD_FOLDER or remote HTTPS image URL for advisory AI comparison."""
    if not stored_ref:
        return None
    ref = str(stored_ref).strip()
    if ref.startswith("https://") or ref.startswith("http://"):
        parsed = urlparse(ref)
        if parsed.scheme != "https":
            return None
        try:
            resp = requests.get(ref, timeout=10)
            if resp.status_code == 200 and len(resp.content) <= 10 * 1024 * 1024:
                return resp.content
        except requests.RequestException:
            return None
        return None

    local_path = os.path.join(upload_dir, ref)
    if os.path.exists(local_path):
        with open(local_path, "rb") as fp:
            return fp.read()
    return None
