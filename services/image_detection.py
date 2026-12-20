0
"""Civic Guard AI - Local Ollama LLaVA image detection."""

import base64
import json
import os
import re
import requests

from translations import SUPPORTED_CATEGORIES


def normalize_category(raw):
    if not raw:
        return "Other civic issues"

    low = str(raw).strip().lower()

    for category in SUPPORTED_CATEGORIES:
        if low == category.lower() or low in category.lower():
            return category

    keyword_map = {
        "pothole": "Potholes and damaged roads",
        "road": "Potholes and damaged roads",
        "garbage": "Garbage accumulation",
        "trash": "Garbage accumulation",
        "waste": "Garbage accumulation",
        "litter": "Garbage accumulation",
        "water": "Water leakage",
        "leak": "Water leakage",
        "drain": "Drainage problems",
        "sewage": "Drainage problems",
        "flood": "Drainage problems",
        "streetlight": "Broken streetlights",
        "lamp": "Broken streetlights",
        "light": "Broken streetlights",
    }

    for keyword, category in keyword_map.items():
        if keyword in low:
            return category

    return "Other civic issues"


def extract_json(text):
    text = str(text or "").strip()

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("AI did not return valid JSON.")

    result = json.loads(match.group())
    if not isinstance(result, dict):
        raise ValueError("Invalid AI response format.")

    return result


def analyze_civic_image(image_bytes, mime_type="image/jpeg", language="en"):
    """Analyze a civic issue photograph using local LLaVA."""

    base_url = (
        os.environ.get("OLLAMA_BASE_URL")
        or "http://127.0.0.1:11434"
    ).strip().rstrip("/")

    model = (
        os.environ.get("OLLAMA_VISION_MODEL")
        or "llava:7b"
    ).strip()

    if not image_bytes:
        return {
            "analyzed": False,
            "message": "No image was provided."
        }

    if language == "ta":
        language_instruction = (
            "Write the description and recommendations in Tamil. "
            "Keep suggested_category in English."
        )
    else:
        language_instruction = "Write all fields in English."

    prompt = f"""
You are Civic Guard AI, an expert civic issue detector.

Carefully inspect the attached photograph.
Identify visible civic problems such as:
- Potholes and damaged roads
- Garbage accumulation
- Water leakage
- Drainage problems
- Broken streetlights
- Damaged public infrastructure

Do not invent problems that are not visible.

Choose one category from this list:
{json.dumps(SUPPORTED_CATEGORIES, ensure_ascii=False)}

{language_instruction}

Return ONLY a JSON object with these fields:
{{
  "detected_issue": "detected issue",
  "suggested_category": "one category",
  "description": "what is visible",
  "recommended_action": "what should be done",
  "severity_hint": "LOW, MEDIUM, HIGH or CRITICAL",
  "severity_reason": "reason for severity",
  "confidence": 0.85
}}
"""

    try:
        # Check whether Ollama is running.
        requests.get(f"{base_url}/api/tags", timeout=5)

        image_data = base64.b64encode(image_bytes).decode("utf-8")

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [image_data]
                }
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.2
            }
        }

        response = requests.post(
            f"{base_url}/api/chat",
            json=payload,
            timeout=240
        )

        response.raise_for_status()

        result = response.json()
        answer = result.get("message", {}).get("content", "")

        data = extract_json(answer)

        confidence = data.get("confidence")
        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not 0 <= confidence <= 1
        ):
            confidence = None

        severity = str(
            data.get("severity_hint", "MEDIUM")
        ).upper().strip()

        if severity not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
            severity = "MEDIUM"

        return {
            "analyzed": True,
            "detected_issue": str(data.get("detected_issue", "")),
            "suggested_category": normalize_category(
                data.get("suggested_category")
            ),
            "description": str(data.get("description", "")),
            "recommended_action": str(
                data.get("recommended_action", "")
            ),
            "severity_hint": severity,
            "severity_reason": str(
                data.get("severity_reason", "")
            ),
            "confidence": (
                round(float(confidence), 3)
                if confidence is not None else None
            )
        }

    except requests.ConnectionError:
        return {
            "analyzed": False,
            "error_code": "ollama_connection_error",
            "message": (
                "Cannot connect to Ollama. "
                "Make sure Ollama is running on port 11434."
            )
        }

    except requests.Timeout:
        return {
            "analyzed": False,
            "error_code": "ollama_timeout",
            "message": "LLaVA took too long. Please try again."
        }

    except requests.HTTPError as exc:
        return {
            "analyzed": False,
            "error_code": "ollama_api_error",
            "message": f"Ollama API error: {exc}"
        }

    except (ValueError, KeyError, TypeError) as exc:
        return {
            "analyzed": False,
            "error_code": "analysis_error",
            "message": f"Image analysis failed: {exc}"
        }

    except requests.RequestException as exc:
        return {
            "analyzed": False,
            "error_code": "ollama_network_error",
            "message": f"Ollama connection failed: {exc}"
        }