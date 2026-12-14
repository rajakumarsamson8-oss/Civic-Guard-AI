"""Ollama LLaVA civic issue image detection service."""

import base64
import json
import os
import re
import subprocess
import time

import requests

from translations import SUPPORTED_CATEGORIES


def _normalize_category(raw):
    if not raw:
        return "Other civic issues"

    low = str(raw).strip().lower()

    for category in SUPPORTED_CATEGORIES:
        category_low = category.lower()
        if category_low == low or low in category_low or category_low in low:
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
    cleaned = str(text or "").strip()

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

    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("The AI response was not a JSON object.")
    return parsed


def _ensure_local_ollama(ollama_base_url):
    """On Windows, start the local Ollama server if it is installed but stopped."""
    from urllib.parse import urlparse

    parsed = urlparse(ollama_base_url)
    if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        return

    try:
        requests.get(f"{ollama_base_url}/api/tags", timeout=2)
        return
    except requests.RequestException:
        pass

    if os.name == "nt":
        try:
            subprocess.Popen(
                ["ollama", "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, FileNotFoundError):
            return

        # Give Ollama a few seconds to start listening.
        for _ in range(10):
            time.sleep(1)
            try:
                requests.get(f"{ollama_base_url}/api/tags", timeout=2)
                return
            except requests.RequestException:
                continue


def analyze_civic_image(image_bytes, mime_type="image/jpeg", language="en"):
    """Analyze a civic issue image using an Ollama-hosted LLaVA model."""

    ollama_base_url = (
        os.environ.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434"
    ).strip().rstrip("/")
    # Use the exact 7B tag installed on the user's computer by default.
    model_name = (os.environ.get("OLLAMA_VISION_MODEL") or "llava:7b").strip()

    if not image_bytes:
        return {
            "analyzed": False,
            "error_code": "image_missing",
            "message": "No image was provided for analysis.",
        }

    if language == "ta":
        language_instruction = (
            "Write detected_issue, description, recommended_action and "
            "severity_reason in Tamil. Keep suggested_category in English."
        )
    else:
        language_instruction = "Write all fields in clear English."

    prompt = (
        "You are CIVIC GUARD AI, a careful civic issue image inspector. "
        "Inspect the attached photograph itself. Report only problems that "
        "are clearly visible. Never invent an issue. If no civic issue is "
        "visible, say that clearly. "
        f"Choose exactly one suggested_category from this list: "
        f"{json.dumps(SUPPORTED_CATEGORIES, ensure_ascii=False)}. "
        f"{language_instruction} "
        "Return only a valid JSON object with these keys: detected_issue, "
        "suggested_category, description, recommended_action, severity_hint, "
        "severity_reason, confidence. severity_hint must be LOW, MEDIUM, "
        "HIGH or CRITICAL. confidence must be a number from 0 to 1 only "
        "if genuinely estimated; otherwise use null. Do not use Markdown."
    )

    try:
        _ensure_local_ollama(ollama_base_url)
        image_base64 = base64.b64encode(image_bytes).decode("ascii")
        payload = {
            "model": model_name,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [image_base64],
                }
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.2,
            },
        }

        response = requests.post(
            f"{ollama_base_url}/api/chat",
            json=payload,
            timeout=(10, 180),
        )

        if response.status_code != 200:
            return {
                "analyzed": False,
                "error_code": "ollama_api_error",
                "message": (
                    f"Ollama returned HTTP {response.status_code}: "
                    f"{response.text[:800]}"
                ),
            }

        body = response.json()
        raw_text = ((body.get("message") or {}).get("content") or "").strip()

        if not raw_text:
            return {
                "analyzed": False,
                "error_code": "empty_ai_response",
                "message": "Ollama returned an empty image analysis.",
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
                parsed.get("detected_issue")
                or "Civic issue not clearly identified"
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
                if confidence is not None
                else None
            ),
        }

    except requests.Timeout:
        return {
            "analyzed": False,
            "error_code": "ollama_timeout",
            "message": "LLaVA took too long to analyze the image. Please try again.",
        }
    except requests.ConnectionError:
        return {
            "analyzed": False,
            "error_code": "ollama_connection_error",
            "message": (
                "Could not connect to Ollama. Make sure Ollama is running "
                "and OLLAMA_BASE_URL points to the Ollama server."
            ),
        }
    except requests.RequestException as exc:
        return {
            "analyzed": False,
            "error_code": "ollama_network_error",
            "message": f"Could not connect to Ollama: {exc}",
        }
    except (ValueError, KeyError, TypeError) as exc:
        return {
            "analyzed": False,
            "error_code": "parse_error",
            "message": f"Unable to parse LLaVA output: {exc}",
        }
