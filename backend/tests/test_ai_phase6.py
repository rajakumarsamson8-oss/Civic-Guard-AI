"""Phase 6 tests: Configurable AI providers, gateway security, image normalization, rate limits, and duplicate hints."""

import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from PIL import Image  # noqa: E402
from ai_gateway import _validate_loopback_upstream, create_gateway_app  # noqa: E402
from app import create_app  # noqa: E402
from routes.analysis import ai_rate_limiter  # noqa: E402
from services.image_detection import prepare_image_for_vision  # noqa: E402
from services.ollama_client import check_ollama_status, resolve_ai_provider  # noqa: E402


def _make_png_bytes(width=100, height=80, mode="RGBA"):
    img = Image.new(mode, (width, height), (34, 211, 238, 128) if mode == "RGBA" else (34, 211, 238))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_exif_rotated_jpeg(width=2400, height=1200):
    img = Image.new("RGB", (width, height), (120, 80, 200))
    exif = Image.Exif()
    exif[274] = 6  # Orientation: Rotate 90 CW
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


class Phase6AITestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "phase6.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        ai_rate_limiter.reset()

        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path.as_posix()}",
            "UPLOAD_FOLDER": str(self.upload_dir),
            "SECRET_KEY": "phase6-test-secret-key-32-characters",
        })
        self.client = self.app.test_client()

    def tearDown(self):
        from database import db
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        ai_rate_limiter.reset()
        self.tmp_dir.cleanup()

    def test_provider_modes_and_production_localhost_safeguard(self):
        # 1. Disabled mode skips inference completely
        with patch.dict(os.environ, {"AI_PROVIDER_MODE": "disabled", "FLASK_ENV": "development"}, clear=False):
            p = resolve_ai_provider()
            self.assertFalse(p["active"])
            self.assertEqual(p["error_code"], "ai_disabled")
            with patch("services.ollama_client.requests.get") as mock_get:
                st = check_ollama_status()
                mock_get.assert_not_called()
                self.assertFalse(st["reachable"])
                self.assertEqual(st["provider_mode"], "disabled")

        # 2. Local mode uses local Ollama in dev, blocked in production unless explicitly allowed
        with patch.dict(os.environ, {"AI_PROVIDER_MODE": "local", "FLASK_ENV": "development", "OLLAMA_BASE_URL": "http://127.0.0.1:11434"}, clear=False):
            p = resolve_ai_provider()
            self.assertTrue(p["active"])
            self.assertEqual(p["resolved_provider"], "local")

        with patch.dict(os.environ, {"AI_PROVIDER_MODE": "local", "FLASK_ENV": "production", "ALLOW_LOCAL_OLLAMA_IN_PROD": "false", "OLLAMA_BASE_URL": "http://127.0.0.1:11434"}, clear=False):
            p = resolve_ai_provider()
            self.assertFalse(p["active"])
            self.assertEqual(p["error_code"], "local_blocked_in_production")

        # 3. Gateway mode requires OLLAMA_GATEWAY_URL and never leaks URL/token in /api/analysis/status
        with patch.dict(os.environ, {"AI_PROVIDER_MODE": "gateway", "OLLAMA_GATEWAY_URL": ""}, clear=False):
            p = resolve_ai_provider()
            self.assertFalse(p["active"])
            self.assertEqual(p["error_code"], "gateway_not_configured")

        with patch.dict(os.environ, {
            "AI_PROVIDER_MODE": "gateway",
            "OLLAMA_GATEWAY_URL": "https://private-tunnel.example.com",
            "OLLAMA_GATEWAY_TOKEN": "super-secret-token",
            "CF_ACCESS_CLIENT_ID": "cf-id",
            "CF_ACCESS_CLIENT_SECRET": "cf-secret",
        }, clear=False):
            class FakeTags:
                status_code = 200
                def raise_for_status(self): pass
                def json(self): return {"models": [{"name": "qwen2.5vl:3b"}]}

            with patch("services.ollama_client.requests.get", return_value=FakeTags()) as mget:
                resp = self.client.get("/api/analysis/status")
                self.assertEqual(resp.status_code, 200)
                body = resp.get_json()
                self.assertTrue(body["reachable"])
                self.assertTrue(body["model_available"])
                self.assertEqual(body["resolved_provider"], "gateway")
                # Must never leak tunnel URL or secrets
                serialized = json.dumps(body)
                self.assertNotIn("private-tunnel.example.com", serialized)
                self.assertNotIn("super-secret-token", serialized)
                self.assertNotIn("cf-secret", serialized)
                sent_headers = mget.call_args.kwargs["headers"]
                self.assertEqual(sent_headers["Authorization"], "Bearer super-secret-token")
                self.assertEqual(sent_headers["CF-Access-Client-Id"], "cf-id")

        # 4. Auto mode prefers gateway when set, and blocks localhost silently in production
        with patch.dict(os.environ, {"AI_PROVIDER_MODE": "auto", "FLASK_ENV": "production", "OLLAMA_GATEWAY_URL": "", "OLLAMA_BASE_URL": "http://127.0.0.1:11434", "ALLOW_LOCAL_OLLAMA_IN_PROD": "false"}, clear=False):
            p = resolve_ai_provider()
            self.assertFalse(p["active"])
            self.assertEqual(p["error_code"], "ai_not_configured_for_production")

    def test_gateway_security_auth_allowlist_and_body_limit(self):
        with self.assertRaises(ValueError):
            _validate_loopback_upstream("http://0.0.0.0:11434")
        with self.assertRaises(ValueError):
            _validate_loopback_upstream("https://public.example.com:11434")

        with patch.dict(os.environ, {"MAX_GATEWAY_BODY_MB": "1"}, clear=False):
            gw = create_gateway_app(gateway_token="gw-secret-123", upstream_url="http://127.0.0.1:11434")
            gw_client = gw.test_client()

            # Missing or wrong token -> 401
            self.assertEqual(gw_client.get("/api/tags").status_code, 401)
            self.assertEqual(gw_client.get("/api/tags", headers={"Authorization": "Bearer wrong"}).status_code, 401)

            # Disallowed Ollama paths -> 403 even with valid token
            auth = {"Authorization": "Bearer gw-secret-123"}
            for blocked_path, method in [("/api/pull", "POST"), ("/api/delete", "DELETE"), ("/api/create", "POST"), ("/api/generate", "POST")]:
                r = gw_client.open(blocked_path, method=method, headers=auth, json={"name": "evil"})
                self.assertEqual(r.status_code, 403, f"Expected 403 for {method} {blocked_path}")

            # Allowed endpoints -> forwarded to local loopback Ollama
            class FakeUpstream:
                status_code = 200
                content = b'{"models":[{"name":"qwen2.5vl:3b"}]}'
                headers = {"Content-Type": "application/json"}

            with patch("ai_gateway.requests.get", return_value=FakeUpstream()):
                ok = gw_client.get("/api/tags", headers=auth)
                self.assertEqual(ok.status_code, 200)

            # Oversized body -> 413
            big_payload = b"x" * (1024 * 1024 + 512)
            over = gw_client.post("/api/chat", headers=auth, data=big_payload, content_type="application/json")
            self.assertEqual(over.status_code, 413)

    def test_image_exif_transparency_resize_and_invalid_handling(self):
        # RGBA PNG transparency flattens cleanly
        rgba_bytes = _make_png_bytes(400, 300, mode="RGBA")
        out_png = prepare_image_for_vision(rgba_bytes, max_dim=1280)
        with Image.open(io.BytesIO(out_png)) as im:
            self.assertEqual(im.mode, "RGB")
            self.assertEqual(im.size, (400, 300))

        # Oversized EXIF-rotated JPEG is transposed & resized cleanly in memory
        big_jpeg = _make_exif_rotated_jpeg(2400, 1200)
        out_jpg = prepare_image_for_vision(big_jpeg, max_dim=1280)
        with Image.open(io.BytesIO(out_jpg)) as im:
            # Orientation 6 swaps 2400x1200 -> 1200x2400, then thumbnail caps max side at 1280
            self.assertEqual(max(im.size), 1280)
            self.assertEqual(im.size, (640, 1280))

        # Invalid image rejected with 400 on /api/analysis/inspect
        bad = self.client.post("/api/analysis/inspect", data={"photo": (io.BytesIO(b"not-an-image"), "bad.jpg")})
        self.assertEqual(bad.status_code, 400)

    def test_offline_fallback_duplicate_hints_and_rate_limit(self):
        # Register citizen & create an existing pothole complaint
        reg = self.client.post("/api/auth/register", json={
            "full_name": "Arjun K",
            "email": "arjun@example.com",
            "password": "Password123!",
        })
        token = reg.get_json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        raw_upload = _make_png_bytes(1600, 900, mode="RGBA")
        sub = self.client.post(
            "/api/complaints",
            headers=headers,
            data={
                "title": "Deep pothole at Anna Salai",
                "category": "Potholes and damaged roads",
                "description": "Large crater near Anna Salai bus stop.",
                "latitude": "13.0827",
                "longitude": "80.2707",
                "photo": (io.BytesIO(raw_upload), "orig.png"),
            },
        )
        self.assertEqual(sub.status_code, 201)
        # Original uploaded file on disk must preserve exact uploaded size/bytes
        saved_url = sub.get_json()["complaint"]["before_image_url"]
        saved_name = saved_url.rsplit("/", 1)[-1]
        self.assertEqual((self.upload_dir / saved_name).read_bytes(), raw_upload)

        # Invalid GPS on /api/analysis/inspect returns 400 before DB query
        bad_gps = self.client.post(
            "/api/analysis/inspect",
            headers=headers,
            data={"description": "Pothole", "latitude": "999", "longitude": "80.27"},
        )
        self.assertEqual(bad_gps.status_code, 400)

        # Offline AI + valid GPS returns analyzed=False + advisory severity + advisory duplicate hint
        with patch.dict(os.environ, {"AI_PROVIDER_MODE": "disabled"}, clear=False):
            insp = self.client.post(
                "/api/analysis/inspect",
                headers=headers,
                data={
                    "category": "Potholes and damaged roads",
                    "description": "Deep pothole near Anna Salai bus stop",
                    "latitude": "13.0828",
                    "longitude": "80.2707",
                    "photo": (io.BytesIO(raw_upload), "check.png"),
                },
            )
        self.assertEqual(insp.status_code, 200)
        ibody = insp.get_json()
        self.assertFalse(ibody["image_analysis"]["analyzed"])
        self.assertTrue(ibody["image_analysis"]["advisory_only"])
        self.assertTrue(ibody["severity_analysis"]["advisory_only"])
        self.assertIsNotNone(ibody["duplicate_check"])
        self.assertEqual(len(ibody["duplicate_check"]["duplicates"]), 1)

        # Rate limiter triggers 429 when limit exceeded
        ai_rate_limiter.reset()
        with patch.dict(os.environ, {"AI_RATE_LIMIT_PER_MINUTE": "2", "AI_PROVIDER_MODE": "disabled"}, clear=False):
            self.assertEqual(self.client.post("/api/analysis/inspect", headers=headers, data={"description": "test 1"}).status_code, 200)
            self.assertEqual(self.client.post("/api/analysis/inspect", headers=headers, data={"description": "test 2"}).status_code, 200)
            r3 = self.client.post("/api/analysis/inspect", headers=headers, data={"description": "test 3"})
            self.assertEqual(r3.status_code, 429)
            self.assertIn("retry_after_seconds", r3.get_json())


if __name__ == "__main__":
    unittest.main()
