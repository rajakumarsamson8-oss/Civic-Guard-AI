"""Configurable Qwen2.5-VL 3B (via Ollama) civic image detection and repair verification."""

import io
import json
import os
from PIL import Image, ImageOps
from services.ollama_client import extract_json_object, get_ollama_config, ollama_chat
from translations import SUPPORTED_CATEGORIES


def prepare_image_for_vision(raw_bytes: bytes, max_dim: int | None = None) -> bytes:
    """Normalize EXIF orientation, flatten transparency, and resize oversized images in memory.

    Never mutates original uploaded complaint files on disk.
    """
    if not raw_bytes:
        raise ValueError("Empty image payload.")
    limit = max_dim if max_dim is not None else int(os.environ.get("AI_MAX_IMAGE_DIM", "1280"))
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")

            if limit > 0 and max(img.size) > limit:
                img.thumbnail((limit, limit), Image.Resampling.LANCZOS)

            out = io.BytesIO()
            img.save(out, format="JPEG", quality=88, optimize=True)
            return out.getvalue()
    except Exception as exc:
        raise ValueError(f"Unable to process image for AI vision: {exc}") from exc

CATEGORY_TO_DEPARTMENT = {
    "Potholes and damaged roads": "Roads & Highways",
    "Garbage accumulation": "Solid Waste Management",
    "Water leakage": "Water Supply & Metro Water",
    "Drainage problems": "Stormwater & Drainage",
    "Broken streetlights": "Electrical & Streetlights",
    "Damaged public infrastructure": "Public Works & Infrastructure",
    "Other civic issues": "Public Works & Infrastructure",
}


def normalize_category(raw) -> str:
    if not raw:
        return "Other civic issues"
    low = str(raw).strip().lower()
    for category in SUPPORTED_CATEGORIES:
        if low == category.lower() or low in category.lower():
            return category

    keyword_map = {
        "pothole": "Potholes and damaged roads",
        "road": "Potholes and damaged roads",
        "asphalt": "Potholes and damaged roads",
        "garbage": "Garbage accumulation",
        "trash": "Garbage accumulation",
        "waste": "Garbage accumulation",
        "litter": "Garbage accumulation",
        "water": "Water leakage",
        "leak": "Water leakage",
        "pipe": "Water leakage",
        "drain": "Drainage problems",
        "sewage": "Drainage problems",
        "flood": "Drainage problems",
        "streetlight": "Broken streetlights",
        "lamp": "Broken streetlights",
        "light": "Broken streetlights",
        "sanitation": "Damaged public infrastructure",
        "bench": "Damaged public infrastructure",
        "sidewalk": "Damaged public infrastructure",
    }
    for keyword, category in keyword_map.items():
        if keyword in low:
            return category
    return "Other civic issues"


def recommend_department(category: str, raw_dept: str | None = None) -> str:
    if raw_dept and str(raw_dept).strip() in CATEGORY_TO_DEPARTMENT.values():
        return str(raw_dept).strip()
    return CATEGORY_TO_DEPARTMENT.get(category, "Public Works & Infrastructure")


def analyze_civic_image(image_bytes: bytes, mime_type: str = "image/jpeg", language: str = "en") -> dict:
    """Analyze a civic issue photograph using configurable Ollama Vision model (default: qwen2.5vl:3b)."""
    if not image_bytes:
        return {"analyzed": False, "advisory_only": True, "error_code": "missing_image", "message": "No image was provided."}

    try:
        processed_bytes = prepare_image_for_vision(image_bytes)
    except ValueError as exc:
        return {"analyzed": False, "advisory_only": True, "error_code": "invalid_image", "message": str(exc)}

    cfg = get_ollama_config()
    vision_model = cfg["vision_model"]

    lang_instruction = (
        "Write detected_issue, description, recommended_action, and severity_reason in Tamil (தமிழ்). "
        "Keep suggested_category and recommended_department in English."
        if language == "ta"
        else "Write all fields in English."
    )

    prompt = f"""
You are Civic Guard AI, a smart-city civic issue vision analyst.
Inspect the attached photograph carefully. Only report problems clearly visible in the image.

Choose suggested_category strictly from:
{json.dumps(SUPPORTED_CATEGORIES, ensure_ascii=False)}

Choose recommended_department strictly from:
{json.dumps(sorted(set(CATEGORY_TO_DEPARTMENT.values())), ensure_ascii=False)}

{lang_instruction}

Return ONLY a valid JSON object with these exact keys:
{{
  "detected_issue": "concise issue title",
  "suggested_category": "one category from the list",
  "recommended_department": "one department from the list",
  "description": "detailed visual explanation of the civic problem",
  "recommended_action": "practical municipal repair step",
  "severity_hint": "LOW, MEDIUM, HIGH, or CRITICAL",
  "severity_reason": "safety and urgency justification",
  "confidence": 0.85
}}
""".strip()

    ok, content, err_code = ollama_chat(
        messages=[{"role": "user", "content": prompt}],
        model=vision_model,
        images_bytes=[processed_bytes],
        json_mode=True,
        temperature=0.15,
        num_predict=260,
    )
    if not ok:
        return {
            "analyzed": False,
            "advisory_only": True,
            "model": vision_model,
            "error_code": err_code or "ollama_unavailable",
            "message": content,
        }

    try:
        data = extract_json_object(content)
    except (ValueError, json.JSONDecodeError) as exc:
        return {
            "analyzed": False,
            "advisory_only": True,
            "model": vision_model,
            "error_code": "invalid_ai_json",
            "message": f"AI returned unparseable output: {exc}",
        }

    confidence = data.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not (0 <= float(confidence) <= 1):
        confidence = None

    severity = str(data.get("severity_hint", "MEDIUM")).upper().strip()
    if severity not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
        severity = "MEDIUM"

    category = normalize_category(data.get("suggested_category"))
    dept = recommend_department(category, data.get("recommended_department"))

    return {
        "analyzed": True,
        "advisory_only": True,
        "model": vision_model,
        "detected_issue": str(data.get("detected_issue") or "Civic issue detected"),
        "suggested_category": category,
        "recommended_department": dept,
        "description": str(data.get("description") or ""),
        "recommended_action": str(data.get("recommended_action") or ""),
        "severity_hint": severity,
        "severity_reason": str(data.get("severity_reason") or ""),
        "confidence": round(float(confidence), 3) if confidence is not None else None,
    }


def compare_repair_images(before_bytes: bytes | None, after_bytes: bytes | None, category: str = "", title: str = "") -> dict:
    """Compare original and after-repair images using Ollama Vision (advisory only; admin approval required)."""
    if not after_bytes:
        return {
            "analyzed": False,
            "repair_status": "unavailable",
            "confidence": None,
            "summary": "After-repair image is required for AI comparison.",
            "advisory_only": True,
        }
    if not before_bytes:
        return {
            "analyzed": False,
            "repair_status": "uncertain",
            "confidence": None,
            "summary": "Original before-repair photograph is missing; manual administrator inspection is required.",
            "advisory_only": True,
        }

    try:
        proc_before = prepare_image_for_vision(before_bytes)
        proc_after = prepare_image_for_vision(after_bytes)
    except ValueError as exc:
        return {
            "analyzed": False,
            "repair_status": "uncertain",
            "confidence": None,
            "summary": f"Image normalization failed ({exc}); manual administrator inspection is required.",
            "advisory_only": True,
        }

    cfg = get_ollama_config()
    vision_model = cfg["vision_model"]
    prompt = f"""
You are a municipal repair verification assistant.
Image 1 is the BEFORE photograph of a reported civic issue ({category}: {title}).
Image 2 is the AFTER-REPAIR photograph uploaded by the municipal team.
Compare both images carefully and assess whether the civic issue appears improved/fixed.
Be conservative: if lighting/angle differs or work looks incomplete, mark status as "uncertain".

Return ONLY a JSON object:
{{
  "repair_status": "improved | uncertain | not_improved",
  "confidence": 0.80,
  "summary": "concise comparison explanation for the human administrator"
}}
""".strip()

    ok, content, err_code = ollama_chat(
        messages=[{"role": "user", "content": prompt}],
        model=vision_model,
        images_bytes=[proc_before, proc_after],
        json_mode=True,
        temperature=0.1,
    )
    if not ok:
        return {
            "analyzed": False,
            "repair_status": "unavailable",
            "confidence": None,
            "error_code": err_code,
            "summary": f"AI repair comparison unavailable ({content}). Administrator must inspect images manually.",
            "advisory_only": True,
        }

    try:
        data = extract_json_object(content)
        status = str(data.get("repair_status") or "uncertain").strip().lower()
        if status not in ("improved", "uncertain", "not_improved"):
            status = "uncertain"
        conf = data.get("confidence")
        if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not (0 <= float(conf) <= 1):
            conf = None
        return {
            "analyzed": True,
            "repair_status": status,
            "confidence": round(float(conf), 3) if conf is not None else None,
            "summary": str(data.get("summary") or "Comparison completed."),
            "model": vision_model,
            "advisory_only": True,
        }
    except (ValueError, json.JSONDecodeError):
        return {
            "analyzed": False,
            "repair_status": "uncertain",
            "confidence": None,
            "summary": "AI comparison output could not be parsed; administrator inspection required.",
            "advisory_only": True,
        }
