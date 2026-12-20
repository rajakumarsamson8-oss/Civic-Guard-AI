"""AI Vision, Severity Analysis, and Location Reverse Geocoding routes."""

from flask import Blueprint, jsonify, request
from routes.helpers import ALLOWED_EXTENSIONS
from services.image_detection import analyze_civic_image
from services.location_service import reverse_geocode
from services.severity_analysis import analyze_severity

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api")


@analysis_bp.post("/analysis/inspect")
def inspect_issue():
    language = (request.form.get("language") or "en").strip()
    description = (request.form.get("description") or "").strip()
    category = (request.form.get("category") or "Other civic issues").strip()
    photo = request.files.get("photo")

    image_result = {
        "analyzed": False,
        "message": "No image provided for vision analysis."
    }

    if photo and photo.filename:
        ext = photo.filename.rsplit(".", 1)[-1].lower() if "." in photo.filename else ""

        if ext not in ALLOWED_EXTENSIONS:
            return jsonify({"error": "Unsupported file type. Use JPG, PNG, or WEBP."}), 400

        raw_bytes = photo.read()

        if len(raw_bytes) > 8 * 1024 * 1024:
            return jsonify({"error": "Image exceeds 8 MB limit."}), 400

        mime = photo.mimetype or "image/jpeg"
        image_result = analyze_civic_image(
            raw_bytes,
            mime_type=mime,
            language=language
        )

        if image_result.get("analyzed") and image_result.get("suggested_category"):
            category = image_result["suggested_category"]

    severity_result = analyze_severity(
        category=category,
        description=description or image_result.get("description", ""),
        image_analysis=image_result,
        language=language,
    )

    return jsonify({
        "image_analysis": image_result,
        "severity_analysis": severity_result,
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

    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return jsonify({
            "error": "Coordinates out of valid geographic bounds."
        }), 400

    lang = request.args.get("lang", "en")
    return jsonify(reverse_geocode(lat, lng, language=lang))