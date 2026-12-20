"""Authenticated Local AI Gateway for optional Cloudflare Tunnel deployments.

Security guarantees:
- Binds strictly to 127.0.0.1 (never 0.0.0.0) so Ollama port 11434 is never exposed directly.
- Enforces Bearer token authentication using constant-time hmac.compare_digest.
- Enforces an explicit endpoint allowlist (GET /api/tags and POST /api/chat only).
- Enforces request body size limit and upstream timeout.
- Never logs Authorization tokens, citizen credentials, or image payloads.
"""

import hmac
import logging
import os
from urllib.parse import urlparse
from flask import Flask, Response, jsonify, request
import requests

ALLOWED_UPSTREAM_ENDPOINTS = {
    ("GET", "/api/tags"),
    ("POST", "/api/chat"),
}


def _validate_loopback_upstream(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Gateway upstream must point to local loopback Ollama (127.0.0.1 / localhost).")
    return url.rstrip("/")


def create_gateway_app(gateway_token: str | None = None, upstream_url: str | None = None) -> Flask:
    app = Flask("civic_guard_ai_gateway")
    max_mb = int(os.environ.get("MAX_GATEWAY_BODY_MB", "10"))
    app.config["MAX_CONTENT_LENGTH"] = max_mb * 1024 * 1024

    token = (gateway_token if gateway_token is not None else os.environ.get("OLLAMA_GATEWAY_TOKEN", "")).strip()
    upstream = _validate_loopback_upstream(
        upstream_url or os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    )
    timeout_sec = int(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "120"))

    # Suppress noisy Flask/Werkzeug header/body logs
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    @app.before_request
    def _enforce_security():
        if request.path == "/health" and request.method == "GET":
            return None

        if not token:
            return jsonify({"error": "Gateway token is not configured on server."}), 503

        auth_header = request.headers.get("Authorization") or ""
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Unauthorized: Bearer token required."}), 401

        supplied = auth_header[7:].strip()
        if not hmac.compare_digest(supplied, token):
            return jsonify({"error": "Unauthorized: Invalid gateway token."}), 401

        if (request.method, request.path) not in ALLOWED_UPSTREAM_ENDPOINTS:
            return jsonify({"error": "Forbidden: Endpoint not allowlisted on AI gateway."}), 403
        return None

    @app.get("/health")
    def gateway_health():
        return jsonify({"status": "ok", "gateway": "civic-guard-ai-local-gateway", "configured": bool(token)})

    @app.route("/<path:subpath>", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    def proxy_allowlisted(subpath):
        target = f"{upstream}/{subpath}"
        try:
            if request.method == "GET":
                upstream_resp = requests.get(target, timeout=10)
            else:
                upstream_resp = requests.post(
                    target,
                    data=request.get_data(),
                    headers={"Content-Type": request.content_type or "application/json"},
                    timeout=timeout_sec,
                )
            return Response(
                upstream_resp.content,
                status=upstream_resp.status_code,
                content_type=upstream_resp.headers.get("Content-Type", "application/json"),
            )
        except requests.Timeout:
            return jsonify({"error": "Upstream Ollama inference timed out."}), 504
        except requests.RequestException:
            return jsonify({"error": "Upstream local Ollama service is unreachable."}), 502

    return app


if __name__ == "__main__":
    configured_token = (os.environ.get("OLLAMA_GATEWAY_TOKEN") or "").strip()
    if not configured_token:
        raise SystemExit("Refusing to start AI gateway without OLLAMA_GATEWAY_TOKEN set.")
    gateway_port = int(os.environ.get("AI_GATEWAY_PORT", "11435"))
    application = create_gateway_app(gateway_token=configured_token)
    # Strictly bind to loopback 127.0.0.1 only
    application.run(host="127.0.0.1", port=gateway_port, debug=False)
