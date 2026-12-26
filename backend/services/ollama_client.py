"""Configurable AI provider client: Ollama (local/gateway) and Cloudflare Workers AI (zero paid APIs)."""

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
        "cf_account_id": (os.environ.get("CLOUDFLARE_ACCOUNT_ID") or "").strip(),
        "cf_api_token": (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip(),
        "cf_chat_model": (os.environ.get("CF_AI_CHAT_MODEL") or "@cf/google/gemma-4-26b-a4b-it").strip(),
        "cf_vision_model": (os.environ.get("CF_AI_VISION_MODEL") or "@cf/google/gemma-4-26b-a4b-it").strip(),
        "cf_timeout": max(1, int(os.environ.get("CF_AI_TIMEOUT_SECONDS", "45"))),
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

    if mode == "cloudflare":
        if not cfg["cf_account_id"] or not cfg["cf_api_token"]:
            return {
                "active": False,
                "provider_mode": "cloudflare",
                "resolved_provider": "cloudflare",
                "target_url": "",
                "error_code": "cloudflare_not_configured",
                "message": "Cloudflare Workers AI is selected, but credentials are not configured.",
            }
        return {
            "active": True,
            "provider_mode": "cloudflare",
            "resolved_provider": "cloudflare",
            "target_url": f"https://api.cloudflare.com/client/v4/accounts/{cfg['cf_account_id']}/ai",
            "error_code": None,
            "message": "Using configured Cloudflare Workers AI provider.",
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


def get_active_models(cfg: dict | None = None, provider: dict | None = None) -> tuple[str, str]:
    """Return (vision_model, chat_model) for the active resolved AI provider."""
    cfg = cfg or get_ollama_config()
    provider = provider or resolve_ai_provider(cfg)
    if provider.get("resolved_provider") == "cloudflare":
        return cfg["cf_vision_model"], cfg["cf_chat_model"]
    return cfg["vision_model"], cfg["chat_model"]


def _headers(cfg: dict, resolved_provider: str) -> dict:
    headers = {"Content-Type": "application/json"}
    if resolved_provider == "cloudflare":
        if cfg["cf_api_token"]:
            headers["Authorization"] = f"Bearer {cfg['cf_api_token']}"
        return headers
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


def _is_cf_model_available(target_model: str, catalog_items: list[dict]) -> bool:
    if not target_model or not catalog_items:
        return False
    for item in catalog_items:
        if not isinstance(item, dict):
            continue
        if item.get("id") == target_model or item.get("name") == target_model:
            return True
    return False


def _detect_image_mime(raw_bytes: bytes) -> str:
    if len(raw_bytes) >= 8 and raw_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _format_cloudflare_messages(messages: list[dict], images_bytes: list[bytes] | None) -> list[dict]:
    prepared = [{"role": str(m.get("role") or "user"), "content": m.get("content", "")} for m in messages]
    valid_images = [b for b in (images_bytes or []) if b]
    if not valid_images or not prepared:
        return prepared

    target_idx = len(prepared) - 1
    for i in range(len(prepared) - 1, -1, -1):
        if prepared[i]["role"] == "user":
            target_idx = i
            break

    text_val = prepared[target_idx].get("content")
    parts: list[dict] = [{"type": "text", "text": "" if text_val is None else str(text_val)}]
    for img_bytes in valid_images:
        mime = _detect_image_mime(img_bytes)
        b64 = base64.b64encode(img_bytes).decode("utf-8")
        parts.append({
            "type": "image_url",
            "image_url": {"url": f"data:{mime};base64,{b64}"},
        })
    prepared[target_idx]["content"] = parts
    return prepared


def _cf_error_text(body: dict | None) -> str:
    if not isinstance(body, dict):
        return ""
    parts = []
    errors = body.get("errors")
    if isinstance(errors, list):
        for err in errors:
            if isinstance(err, dict):
                parts.append(str(err.get("message") or ""))
            elif err is not None:
                parts.append(str(err))
    top_err = body.get("error")
    if isinstance(top_err, dict):
        parts.append(str(top_err.get("message") or ""))
    elif top_err:
        parts.append(str(top_err))
    return " ".join(p for p in parts if p).lower()


def _is_quota_exhausted(status_code: int, body: dict | None) -> bool:
    if status_code == 429:
        return True
    err_text = _cf_error_text(body)
    return any(tok in err_text for tok in ("quota", "neuron", "daily limit", "allocation", "rate limit", "limit exceeded", "exhausted"))


def _extract_cloudflare_text(body: dict) -> str:
    if not isinstance(body, dict):
        return ""

    choices = body.get("choices")
    if not isinstance(choices, list) and isinstance(body.get("result"), dict):
        result = body["result"]
        choices = result.get("choices")
        if not isinstance(choices, list) and isinstance(result.get("response"), str):
            return result["response"].strip()

    if isinstance(choices, list) and choices:
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message") if isinstance(first.get("message"), dict) else {}
        content = message.get("content")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            texts = [
                str(part.get("text") or "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            ]
            return "".join(texts).strip()
        if isinstance(first.get("text"), str):
            return first["text"].strip()
    return ""


def _check_cloudflare_status(cfg: dict, provider: dict, target_model: str, chat_model: str) -> dict:
    headers = _headers(cfg, "cloudflare")
    params = (
        {"search": target_model.split("/")[-1]}
        if chat_model == target_model and "/" in target_model
        else {"per_page": 100}
    )
    try:
        resp = requests.get(
            f"{provider['target_url']}/models/search",
            headers=headers,
            params=params,
            timeout=min(10, cfg["cf_timeout"]),
        )
        body = None
        try:
            body = resp.json()
        except ValueError:
            body = None

        if resp.status_code == 401:
            return {
                "configured": True,
                "reachable": False,
                "provider_mode": provider["provider_mode"],
                "resolved_provider": "cloudflare",
                "model": target_model,
                "model_available": False,
                "chat_model": chat_model,
                "chat_model_available": False,
                "available_models": [],
                "advisory_only": True,
                "error_code": "cloudflare_auth_error",
                "message": "Cloudflare Workers AI authentication failed.",
            }
        if resp.status_code == 403:
            return {
                "configured": True,
                "reachable": False,
                "provider_mode": provider["provider_mode"],
                "resolved_provider": "cloudflare",
                "model": target_model,
                "model_available": False,
                "chat_model": chat_model,
                "chat_model_available": False,
                "available_models": [],
                "advisory_only": True,
                "error_code": "cloudflare_forbidden",
                "message": "Cloudflare Workers AI access denied.",
            }
        if _is_quota_exhausted(resp.status_code, body):
            return {
                "configured": True,
                "reachable": True,
                "provider_mode": provider["provider_mode"],
                "resolved_provider": "cloudflare",
                "model": target_model,
                "model_available": False,
                "chat_model": chat_model,
                "chat_model_available": False,
                "available_models": [],
                "advisory_only": True,
                "error_code": "cloudflare_quota_exceeded",
                "message": "Cloudflare Workers AI rate limit or daily free quota exceeded.",
            }
        if resp.status_code >= 400 or not isinstance(body, dict) or body.get("success") is False:
            return {
                "configured": True,
                "reachable": False,
                "provider_mode": provider["provider_mode"],
                "resolved_provider": "cloudflare",
                "model": target_model,
                "model_available": False,
                "chat_model": chat_model,
                "chat_model_available": False,
                "available_models": [],
                "advisory_only": True,
                "error_code": "cloudflare_api_error",
                "message": f"Cloudflare Workers AI status check returned HTTP {resp.status_code}.",
            }

        items = body.get("result") if isinstance(body.get("result"), list) else []
        names = [
            str(m.get("id") or m.get("name") or "")
            for m in items
            if isinstance(m, dict) and (m.get("id") or m.get("name"))
        ]
        model_available = _is_cf_model_available(target_model, items)
        chat_model_available = _is_cf_model_available(chat_model, items)
        return {
            "configured": True,
            "reachable": True,
            "provider_mode": provider["provider_mode"],
            "resolved_provider": "cloudflare",
            "model": target_model,
            "model_available": model_available,
            "chat_model": chat_model,
            "chat_model_available": chat_model_available,
            "available_models": names,
            "advisory_only": True,
            "error_code": None if model_available else "model_not_found",
            "message": (
                f"Cloudflare model '{target_model}' is ready."
                if model_available
                else f"Connected to Cloudflare Workers AI, but '{target_model}' was not found in catalog."
            ),
        }
    except requests.RequestException:
        return {
            "configured": True,
            "reachable": False,
            "provider_mode": provider["provider_mode"],
            "resolved_provider": "cloudflare",
            "model": target_model,
            "model_available": False,
            "chat_model": chat_model,
            "chat_model_available": False,
            "available_models": [],
            "advisory_only": True,
            "error_code": "cloudflare_connection_error",
            "message": "Cloudflare Workers AI is currently unreachable.",
        }


def check_ollama_status(model_name: str | None = None) -> dict:
    """Return sanitized AI availability status (never exposes account IDs, tunnel URLs, or secrets)."""
    cfg = get_ollama_config()
    provider = resolve_ai_provider(cfg)
    default_vision, chat_model = get_active_models(cfg, provider)
    target_model = model_name or default_vision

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

    if provider["resolved_provider"] == "cloudflare":
        return _check_cloudflare_status(cfg, provider, target_model, chat_model)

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


def _cloudflare_chat(
    cfg: dict,
    provider: dict,
    messages: list[dict],
    model: str | None = None,
    images_bytes: list[bytes] | None = None,
    json_mode: bool = False,
    temperature: float = 0.2,
    num_predict: int | None = None,
) -> tuple[bool, str, str | None]:
    cf_default = cfg["cf_vision_model"] if images_bytes else cfg["cf_chat_model"]
    chosen_model = model if (model and str(model).startswith("@cf/")) else cf_default
    prepared_messages = _format_cloudflare_messages(messages, images_bytes)

    payload: dict = {
        "model": chosen_model,
        "messages": prepared_messages,
        "stream": False,
        "temperature": temperature,
    }
    if num_predict is not None and num_predict > 0:
        payload["max_tokens"] = int(num_predict)
    if "gemma-4" in chosen_model.lower():
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        resp = requests.post(
            f"{provider['target_url']}/v1/chat/completions",
            headers=_headers(cfg, "cloudflare"),
            json=payload,
            timeout=cfg["cf_timeout"],
        )
    except requests.Timeout:
        return False, "Cloudflare Workers AI inference timed out. Please try again.", "cloudflare_timeout"
    except requests.ConnectionError:
        return False, "Cannot connect to Cloudflare Workers AI service.", "cloudflare_connection_error"
    except requests.RequestException:
        return False, "Cloudflare Workers AI request failed.", "cloudflare_network_error"

    try:
        body = resp.json()
    except ValueError:
        body = None

    if _is_quota_exhausted(resp.status_code, body):
        return False, "Cloudflare Workers AI rate limit or daily free quota exceeded.", "cloudflare_quota_exceeded"
    if resp.status_code == 401:
        return False, "Cloudflare Workers AI authentication failed.", "cloudflare_auth_error"
    if resp.status_code == 403:
        return False, "Cloudflare Workers AI access denied.", "cloudflare_forbidden"
    if resp.status_code == 404:
        return False, f"Cloudflare AI model '{chosen_model}' was not found.", "model_not_found"
    if resp.status_code >= 400:
        return False, f"Cloudflare Workers AI returned HTTP {resp.status_code}.", "cloudflare_api_error"
    if not isinstance(body, dict):
        return False, "Cloudflare Workers AI returned a malformed response.", "cloudflare_invalid_response"
    if body.get("success") is False or (body.get("errors") and not _extract_cloudflare_text(body)):
        return False, "Cloudflare Workers AI returned an error response.", "cloudflare_api_error"

    content = _extract_cloudflare_text(body)
    if not content:
        return False, "Cloudflare Workers AI returned an empty response.", "cloudflare_empty_response"
    return True, content, None


def ollama_chat(messages: list[dict], model: str | None = None, images_bytes: list[bytes] | None = None,
                json_mode: bool = False, temperature: float = 0.2, num_predict: int | None = None) -> tuple[bool, str, str | None]:
    """Send a chat/vision request to resolved AI provider (Ollama or Cloudflare Workers AI).

    Returns (ok, content_or_error, error_code).
    """
    cfg = get_ollama_config()
    provider = resolve_ai_provider(cfg)
    if not provider["active"]:
        return False, provider["message"], provider["error_code"]

    if provider["resolved_provider"] == "cloudflare":
        return _cloudflare_chat(
            cfg=cfg,
            provider=provider,
            messages=messages,
            model=model,
            images_bytes=images_bytes,
            json_mode=json_mode,
            temperature=temperature,
            num_predict=num_predict,
        )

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
