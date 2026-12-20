"""Configurable local or Cloudflare-tunneled Ollama client (zero paid APIs)."""

import base64
import json
import os
import re
from urllib.parse import urlparse
import requests


def _is_loopback_url(url: str) -> bool:
    if not url:
        return False
    host = (urlparse(url).hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1")


def get_ollama_config() -> dict:
    return {
        "provider_mode": (os.environ.get("AI_PROVIDER_MODE") or "auto").strip().lower(),
        "flask_env": (os.environ.get("FLASK_ENV") or "development").strip().lower(),
        "allow_local_in_prod": os.environ.get("ALLOW_LOCAL_OLLAMA_IN_PROD", "false").lower() == "true",
        "base_url": (os.environ.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip().rstrip("/"),
        "gateway_url": (os.environ.get("OLLAMA_GATEWAY_URL") or "").strip().rstrip("/"),
        "vision_model": (os.environ.get("OLLAMA_VISION_MODEL") or "qwen2.5vl:3b").strip(),
        "chat_model": (os.environ.get("OLLAMA_CHAT_MODEL") or "qwen2.5:3b").strip(),
        "gateway_token": (os.environ.get("OLLAMA_GATEWAY_TOKEN") or "").strip(),
        "cf_access_client_id": (os.environ.get("CF_ACCESS_CLIENT_ID") or "").strip(),
        "cf_access_client_secret": (os.environ.get("CF_ACCESS_CLIENT_SECRET") or "").strip(),
        "timeout": int(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "120")),
    }


def resolve_ai_provider(cfg: dict | None = None) -> dict:
    """Resolve active AI provider safely without leaking production requests to localhost."""
    cfg = cfg or get_ollama_config()
    mode = cfg["provider_mode"]
    is_prod = cfg["flask_env"] == "production"
    gateway_url = cfg["gateway_url"]
    local_url = cfg["base_url"]

    if mode == "disabled":
        return {
            "active": False,
            "provider_mode": "disabled",
            "resolved_provider": "disabled",
            "target_url": "",
            "error_code": "ai_disabled",
            "message": "AI analysis is disabled by server configuration.",
        }

    if mode == "gateway":
        if not gateway_url:
            return {
                "active": False,
                "provider_mode": "gateway",
                "resolved_provider": "gateway",
                "target_url": "",
                "error_code": "gateway_not_configured",
                "message": "AI gateway mode is enabled, but OLLAMA_GATEWAY_URL is not configured.",
            }
        return {
            "active": True,
            "provider_mode": "gateway",
            "resolved_provider": "gateway",
            "target_url": gateway_url,
            "error_code": None,
            "message": "Using configured remote AI gateway.",
        }

    if mode == "local":
        if is_prod and not cfg["allow_local_in_prod"] and _is_loopback_url(local_url):
            return {
                "active": False,
                "provider_mode": "local",
                "resolved_provider": "none",
                "target_url": "",
                "error_code": "local_blocked_in_production",
                "message": "Localhost Ollama is disabled in production unless ALLOW_LOCAL_OLLAMA_IN_PROD=true.",
            }
        return {
            "active": True,
            "provider_mode": "local",
            "resolved_provider": "local",
            "target_url": local_url,
            "error_code": None,
            "message": "Using local Ollama provider.",
        }

    # Auto mode: prefer explicit gateway URL; otherwise use local only when safe for environment
    if gateway_url:
        return {
            "active": True,
            "provider_mode": "auto",
            "resolved_provider": "gateway",
            "target_url": gateway_url,
            "error_code": None,
            "message": "Auto mode selected configured remote AI gateway.",
        }

    if is_prod and not cfg["allow_local_in_prod"] and _is_loopback_url(local_url):
        return {
            "active": False,
            "provider_mode": "auto",
            "resolved_provider": "none",
            "target_url": "",
            "error_code": "ai_not_configured_for_production",
            "message": "No remote AI gateway is configured for production.",
        }

    resolved_kind = "gateway" if not _is_loopback_url(local_url) else "local"
    return {
        "active": True,
        "provider_mode": "auto",
        "resolved_provider": resolved_kind,
        "target_url": local_url,
        "error_code": None,
        "message": f"Auto mode selected {resolved_kind} Ollama provider.",
    }


def _headers(cfg: dict, resolved_provider: str) -> dict:
    headers = {"Content-Type": "application/json"}
    if resolved_provider == "gateway":
        if cfg["gateway_token"]:
            headers["Authorization"] = f"Bearer {cfg['gateway_token']}"
        if cfg["cf_access_client_id"] and cfg["cf_access_client_secret"]:
            headers["CF-Access-Client-Id"] = cfg["cf_access_client_id"]
            headers["CF-Access-Client-Secret"] = cfg["cf_access_client_secret"]
    return headers


def _is_model_available(target_model: str, installed_names: list[str]) -> bool:
    if not target_model or not installed_names:
        return False
    base_target = target_model.split(":")[0]
    return any(
        n == target_model or n.startswith(f"{target_model}:") or n.split(":")[0] == base_target
        for n in installed_names
    )


def check_ollama_status(model_name: str | None = None) -> dict:
    """Return sanitized AI availability status (never exposes tunnel URLs or secrets)."""
    cfg = get_ollama_config()
    target_model = model_name or cfg["vision_model"]
    chat_model = cfg["chat_model"]
    provider = resolve_ai_provider(cfg)

    if not provider["active"]:
        return {
            "configured": False,
            "reachable": False,
            "provider_mode": provider["provider_mode"],
            "resolved_provider": provider["resolved_provider"],
            "model": target_model,
            "model_available": False,
            "chat_model": chat_model,
            "chat_model_available": False,
            "available_models": [],
            "advisory_only": True,
            "error_code": provider["error_code"],
            "message": provider["message"],
        }

    try:
        resp = requests.get(
            f"{provider['target_url']}/api/tags",
            headers=_headers(cfg, provider["resolved_provider"]),
            timeout=5,
        )
        resp.raise_for_status()
        tags = resp.json().get("models") or []
        names = [m.get("name", "") for m in tags if isinstance(m, dict)]
        model_available = _is_model_available(target_model, names)
        chat_model_available = _is_model_available(chat_model, names)
        return {
            "configured": True,
            "reachable": True,
            "provider_mode": provider["provider_mode"],
            "resolved_provider": provider["resolved_provider"],
            "model": target_model,
            "model_available": model_available,
            "chat_model": chat_model,
            "chat_model_available": chat_model_available,
            "available_models": names,
            "advisory_only": True,
            "error_code": None if model_available else "model_not_installed",
            "message": (
                f"Model '{target_model}' is ready."
                if model_available
                else f"Connected, but '{target_model}' is not installed yet."
            ),
        }
    except requests.RequestException:
        return {
            "configured": True,
            "reachable": False,
            "provider_mode": provider["provider_mode"],
            "resolved_provider": provider["resolved_provider"],
            "model": target_model,
            "model_available": False,
            "chat_model": chat_model,
            "chat_model_available": False,
            "available_models": [],
            "advisory_only": True,
            "error_code": "ollama_connection_error",
            "message": "AI provider is currently unreachable.",
        }


def extract_json_object(text: str) -> dict:
    raw = str(text or "").strip()
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError("AI response did not contain valid JSON.")
    parsed = json.loads(match.group())
    if not isinstance(parsed, dict):
        raise ValueError("AI JSON payload must be an object.")
    return parsed


def ollama_chat(messages: list[dict], model: str | None = None, images_bytes: list[bytes] | None = None,
                json_mode: bool = False, temperature: float = 0.2, num_predict: int | None = None) -> tuple[bool, str, str | None]:
    """Send a chat request to resolved Ollama provider. Returns (ok, content_or_error, error_code)."""
    cfg = get_ollama_config()
    provider = resolve_ai_provider(cfg)
    if not provider["active"]:
        return False, provider["message"], provider["error_code"]

    chosen_model = model or cfg["chat_model"]
    req_headers = _headers(cfg, provider["resolved_provider"])
    target_url = provider["target_url"]

    try:
        requests.get(f"{target_url}/api/tags", headers=req_headers, timeout=5).raise_for_status()
    except requests.ConnectionError:
        return False, "Cannot connect to Ollama AI service. Ensure Ollama is running.", "ollama_connection_error"
    except requests.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else 502
        return False, f"AI gateway returned HTTP {status_code}.", "ollama_gateway_error"
    except requests.RequestException:
        return False, "AI service health check failed.", "ollama_network_error"

    prepared_messages = [dict(m) for m in messages]
    if images_bytes and prepared_messages:
        prepared_messages[-1]["images"] = [
            base64.b64encode(b).decode("utf-8") for b in images_bytes if b
        ]

    options = {"temperature": temperature}
    if num_predict is not None and num_predict > 0:
        options["num_predict"] = int(num_predict)

    payload = {
        "model": chosen_model,
        "messages": prepared_messages,
        "stream": False,
        "options": options,
    }
    if json_mode:
        payload["format"] = "json"

    try:
        resp = requests.post(
            f"{target_url}/api/chat",
            headers=req_headers,
            json=payload,
            timeout=cfg["timeout"],
        )
        if resp.status_code == 404:
            return False, f"Ollama model '{chosen_model}' is not installed yet. Pull/install it in Ollama to enable this feature.", "model_not_installed"
        resp.raise_for_status()
        body = resp.json()
        if isinstance(body, dict) and body.get("error"):
            err_text = str(body["error"])
            code = "model_not_installed" if "not found" in err_text.lower() else "ollama_api_error"
            return False, err_text, code
        content = (body.get("message") or {}).get("content", "").strip()
        if not content:
            return False, "Ollama returned an empty response.", "ollama_empty_response"
        return True, content, None
    except requests.Timeout:
        return False, "Ollama inference timed out. Please try again.", "ollama_timeout"
    except requests.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else 502
        return False, f"Ollama API returned HTTP {status_code}.", "ollama_api_error"
    except (requests.RequestException, ValueError):
        return False, "Ollama request failed.", "ollama_network_error"
