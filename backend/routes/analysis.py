"""AI Vision (Qwen2.5-VL 3B via Ollama), Severity Analysis, and OSM Reverse Geocoding routes."""

from collections import deque
import math
import os
import threading
import time
from flask import Blueprint, jsonify, request
from routes.helpers import get_current_user, validate_image_upload
from services.duplicate_detection import find_possible_duplicates
from services.image_detection import analyze_civic_image
from services.location_service import reverse_geocode
from services.ollama_client import check_ollama_status
from services.severity_analysis import analyze_severity
from translations import normalize_submitted_category

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api")


class InMemoryRateLimiter:
    """Sliding-window rate limiter (per backend worker process; not distributed)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str, limit_per_minute: int) -> tuple[bool, int]:
        if limit_per_minute <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit_per_minute:
                retry_after = max(1, int(math.ceil(60.0 - (now - q[0]))))
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self):
        with self._lock:
            self._hits.clear()


ai_rate_limiter = InMemoryRateLimiter()


@analysis_bp.get("/analysis/status")
def ai_status():
    """Check configurable Ollama + Qwen2.5-VL 3B readiness without exposing secrets/URLs."""
    return jsonify(check_ollama_status())


@analysis_bp.post("/analysis/inspect")
def inspect_issue():
    user = get_current_user()
    rl_key = f"user:{user.id}" if user else f"ip:{request.remote_addr or 'unknown'}"
    limit = int(os.environ.get("AI_RATE_LIMIT_PER_MINUTE", "15"))
    allowed, retry_after = ai_rate_limiter.allow(rl_key, limit)
    if not allowed:
        return jsonify({
            "error": f"AI analysis rate limit exceeded. Try again in {retry_after}s.",
            "retry_after_seconds": retry_after,
        }), 429

    language = (request.form.get("language") or "en").strip()
    description = (request.form.get("description") or "").strip()
    raw_cat = (request.form.get("category") or "Other civic issues").strip()
    category = normalize_submitted_category(raw_cat) or "Other civic issues"
    photo = request.files.get("photo")

    # Validate optional GPS coordinates BEFORE any DB query
    raw_lat = (request.form.get("latitude") or "").strip()
    raw_lng = (request.form.get("longitude") or "").strip()
    coords = None
    if raw_lat or raw_lng:
        if not (raw_lat and raw_lng):
            return jsonify({"error": "Both latitude and longitude must be provided together."}), 400
        try:
            lat = float(raw_lat)
            lng = float(raw_lng)
        except ValueError:
            return jsonify({"error": "Invalid numeric latitude or longitude."}), 400
        if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
            return jsonify({"error": "Coordinates out of valid geographic bounds."}), 400
        coords = (lat, lng)

    image_result = {
        "analyzed": False,
        "advisory_only": True,
        "message": "No image provided for vision analysis.",
    }

    if photo and photo.filename:
        try:
            _, raw_bytes = validate_image_upload(photo)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        mime = photo.mimetype or "image/jpeg"
        image_result = analyze_civic_image(
            raw_bytes,
            mime_type=mime,
            language=language,
        )
        if image_result.get("analyzed") and image_result.get("suggested_category"):
            category = image_result["suggested_category"]

    combined_desc = description or image_result.get("description", "")
    severity_result = analyze_severity(
        category=category,
        description=combined_desc,
        image_analysis=image_result,
        language=language,
    )

    duplicate_check = None
    if coords is not None:
        dup_query = f"{image_result.get('detected_issue') or ''} {combined_desc}".strip()
        dup_res = find_possible_duplicates(category, dup_query, coords[0], coords[1])
        duplicate_check = {
            "advisory_only": True,
            "duplicates": dup_res["duplicates"],
            "warning_message": dup_res["warning_message"],
        }

    return jsonify({
        "image_analysis": image_result,
        "severity_analysis": severity_result,
        "duplicate_check": duplicate_check,
    })


@analysis_bp.get("/location/reverse-geocode")
def lookup_address():
    try:
        lat = float(request.args.get("lat", ""))
        lng = float(request.args.get("lng", ""))
    except ValueError:
        return jsonify({
            "error": "Valid numeric lat and lng query parameters are required."
        }), 400

    if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
        return jsonify({
            "error": "Coordinates out of valid geographic bounds."
        }), 400

    lang = request.args.get("lang", "en")
    return jsonify(reverse_geocode(lat, lng, language=lang))
