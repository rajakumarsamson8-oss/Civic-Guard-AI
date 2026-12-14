"""Local Ollama LLaVA civic issue detection service."""

import base64
import json
import os
import re
import requests

from translations import SUPPORTED_CATEGORIES


def _normalize_category(raw):
    if not raw:
        return "Other civic issues"

    low = str(raw).strip().lower()

    for category in SUPPORTED_CATEGORIES:
        if category.lower() == low or low in category.lower() or category.lower() in low:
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
        "infrastructure": "Damaged public infrastructure",
        "bench": "Damaged public infrastructure",
        "sidewalk": "Damaged public infrastructure",
    }

    for keyword, category in keyword_map.items():
        if keyword in low:
            return category

    return "Other civic issues"


def _extract_json_block(text):
    cleaned = text.strip()

    fence = re.search(
        r"```(?:json)?\s*(\{.*?\})\s*```",
        cleaned,
        re.DOTALL | re.IGNORECASE,
    )

    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace:
            cleaned = brace.group(0)

    return json.loads(cleaned)


def analyze_civic_image(image_bytes, mime_type="image/jpeg", language="en"):
    """Analyze a civic issue image using local Ollama LLaVA."""

    model_name = os.environ.get("OLLAMA_MODEL", "llava:7b").strip()
    ollama_url = os.environ.get(
        "OLLAMA_URL",
        "http://localhost:11434/api/generate"
    ).strip()

    if language == "ta":
        language_instruction = (
            "Write detected_issue, description, recommended_action and "
            "severity_reason in Tamil. Keep suggested_category in English."
        )
    else:
        language_instruction = "Write all fields in clear English."

    prompt = (
        "You are CIVIC GUARD AI, a smart-city civic issue image inspector. "
        "Carefully inspect the photograph. Report only problems that are "
        "actually visible. Never invent an issue. If no civic issue is visible, "
        "say so honestly. "
        f"Choose exactly one suggested_category from this list: "
        f"{json.dumps(SUPPORTED_CATEGORIES, ensure_ascii=False)}. "
        f"{language_instruction} "
        "Return ONLY valid JSON with these keys: "
        "detected_issue, suggested_category, description, "
        "recommended_action, severity_hint, severity_reason, confidence. "
        "severity_hint must be LOW, MEDIUM, HIGH or CRITICAL. "
        "confidence must be a number from 0 to 1 only if genuinely estimated; "
        "otherwise use null. Do not include Markdown."
    )

    try:
        image_base64 = base64.b64encode(image_bytes).decode("ascii")

        payload = {
            "model": model_name,
            "prompt": prompt,
            "images": [image_base64],
            "stream": False,
            "options": {
                "temperature": 0.2
            }
        }

        response = requests.post(
            ollama_url,
            json=payload,
            timeout=180
        )

        if response.status_code != 200:
            return {
                "analyzed": False,
                "error_code": "ollama_api_error",
                "message": (
                    f"Ollama returned HTTP {response.status_code}. "
                    "Check Ollama and the installed model."
                )
            }

        body = response.json()
        raw_text = body.get("response", "").strip()

        if not raw_text:
            return {
                "analyzed": False,
                "error_code": "empty_ai_response",
                "message": "Ollama returned an empty image analysis."
            }

        parsed = _extract_json_block(raw_text)

        confidence = parsed.get("confidence")

        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not 0 <= confidence <= 1
        ):
            confidence = None

        severity = str(parsed.get("severity_hint") or "").upper().strip()

        if severity not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
            severity = None

        return {
            "analyzed": True,
            "detected_issue": str(
                parsed.get("detected_issue") or "Civic issue not clearly identified"
            ).strip(),
            "suggested_category": _normalize_category(
                parsed.get("suggested_category")
            ),
            "description": str(parsed.get("description") or "").strip(),
            "recommended_action": str(
                parsed.get("recommended_action") or ""
            ).strip(),
            "severity_hint": severity,
            "severity_reason": str(
                parsed.get("severity_reason") or ""
            ).strip(),
            "confidence": (
                round(float(confidence), 3)
                if confidence is not None else None
            )
        }

    except requests.ConnectionError:
        return {
            "analyzed": False,
            "error_code": "ollama_not_running",
            "message": "Cannot connect to Ollama. Make sure Ollama is running."
        }

    except requests.Timeout:
        return {
            "analyzed": False,
            "error_code": "ollama_timeout",
            "message": "Image analysis took too long. Please try again."
        }

    except requests.RequestException as exc:
        return {
            "analyzed": False,
            "error_code": "network_error",
            "message": f"Could not reach Ollama: {exc}"
        }

    except (ValueError, KeyError, TypeError) as exc:
        return {
            "analyzed": False,
            "error_code": "parse_error",
            "message": f"Unable to parse Ollama Vision output: {exc}"
        }