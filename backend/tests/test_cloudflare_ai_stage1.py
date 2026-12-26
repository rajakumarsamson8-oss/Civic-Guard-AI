"""Stage 1 tests: Optional Cloudflare Workers AI provider (@cf/google/gemma-4-26b-a4b-it)."""

import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import requests

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from PIL import Image  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402
from app import create_app  # noqa: E402
from database import db  # noqa: E402
from models import User  # noqa: E402
from routes.analysis import ai_rate_limiter  # noqa: E402
from routes.helpers import create_access_token  # noqa: E402
from services.image_detection import compare_repair_images  # noqa: E402
from services.ollama_client import (  # noqa: E402
    check_ollama_status,
    get_active_models,
    ollama_chat,
    resolve_ai_provider,
)


def _sample_jpeg_bytes(color=(45, 160, 220)) -> bytes:
    img = Image.new("RGB", (64, 64), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class _MockResponse:
    def __init__(self, status_code=200, json_body=None, json_error=False):
        self.status_code = status_code
        self._json_body = json_body
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("Invalid JSON")
        return self._json_body


class CloudflareWorkersAITestCase(unittest.TestCase):
    FAKE_ACCOUNT_ID = "cf-acct-secret-id-99887766"
    FAKE_API_TOKEN = "cf-api-secret-token-super-private"

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "cf_stage1.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        ai_rate_limiter.reset()

        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path.as_posix()}",
            "UPLOAD_FOLDER": str(self.upload_dir),
            "SECRET_KEY": "cf-stage1-test-secret-key-32-chars",
        })
        self.client = self.app.test_client()

        with self.app.app_context():
            citizen = User(
                full_name="Citizen Tester",
                email="citizen@test.local",
                password_hash=generate_password_hash("CitizenPass123!"),
                role="citizen",
            )
            admin = User(
                full_name="Admin Tester",
                email="admin@test.local",
                password_hash=generate_password_hash("AdminPass123!"),
                role="admin",
            )
            db.session.add_all([citizen, admin])
            db.session.commit()
            self.citizen_token = create_access_token(citizen)
            self.admin_token = create_access_token(admin)

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        ai_rate_limiter.reset()
        self.tmp_dir.cleanup()

    def _cf_env(self, extra=None):
        env = {
            "AI_PROVIDER_MODE": "cloudflare",
            "FLASK_ENV": "production",
            "CLOUDFLARE_ACCOUNT_ID": self.FAKE_ACCOUNT_ID,
            "CLOUDFLARE_API_TOKEN": self.FAKE_API_TOKEN,
            "CF_AI_CHAT_MODEL": "@cf/google/gemma-4-26b-a4b-it",
            "CF_AI_VISION_MODEL": "@cf/google/gemma-4-26b-a4b-it",
            "CF_AI_TIMEOUT_SECONDS": "30",
        }
        if extra:
            env.update(extra)
        return env

    def _assert_no_secrets_in(self, obj):
        serialized = json.dumps(obj, ensure_ascii=False)
        self.assertNotIn(self.FAKE_ACCOUNT_ID, serialized)
        self.assertNotIn(self.FAKE_API_TOKEN, serialized)

    def test_provider_selection_preserves_local_dev_and_guards_production(self):
        # 1. Local dev default stays on Ollama even if Cloudflare credentials exist
        with patch.dict(os.environ, {
            "AI_PROVIDER_MODE": "auto",
            "FLASK_ENV": "development",
            "OLLAMA_GATEWAY_URL": "",
            "CLOUDFLARE_ACCOUNT_ID": self.FAKE_ACCOUNT_ID,
            "CLOUDFLARE_API_TOKEN": self.FAKE_API_TOKEN,
        }, clear=False):
            p = resolve_ai_provider()
            vision, chat = get_active_models(provider=p)
            self.assertTrue(p["active"])
            self.assertEqual(p["resolved_provider"], "local")
            self.assertEqual(vision, "qwen2.5vl:3b")
            self.assertEqual(chat, "qwen2.5:3b")

        # 2. Cloudflare mode stays inactive if credentials are missing
        with patch.dict(os.environ, {
            "AI_PROVIDER_MODE": "cloudflare",
            "FLASK_ENV": "production",
            "CLOUDFLARE_ACCOUNT_ID": "",
            "CLOUDFLARE_API_TOKEN": "",
        }, clear=False):
            p = resolve_ai_provider()
            self.assertFalse(p["active"])
            self.assertEqual(p["error_code"], "cloudflare_not_configured")

        # 3. Auto mode in production does not activate Cloudflare silently
        with patch.dict(os.environ, {
            "AI_PROVIDER_MODE": "auto",
            "FLASK_ENV": "production",
            "OLLAMA_GATEWAY_URL": "",
            "ALLOW_LOCAL_OLLAMA_IN_PROD": "false",
            "CLOUDFLARE_ACCOUNT_ID": self.FAKE_ACCOUNT_ID,
            "CLOUDFLARE_API_TOKEN": self.FAKE_API_TOKEN,
        }, clear=False):
            p = resolve_ai_provider()
            self.assertFalse(p["active"])
            self.assertEqual(p["error_code"], "ai_not_configured_for_production")

        # 4. Explicit cloudflare mode with credentials activates Cloudflare + Gemma 4 26B
        with patch.dict(os.environ, self._cf_env(), clear=False):
            p = resolve_ai_provider()
            vision, chat = get_active_models(provider=p)
            self.assertTrue(p["active"])
            self.assertEqual(p["resolved_provider"], "cloudflare")
            self.assertEqual(vision, "@cf/google/gemma-4-26b-a4b-it")
            self.assertEqual(chat, "@cf/google/gemma-4-26b-a4b-it")

    def test_status_and_health_reporting_without_secret_leaks(self):
        catalog_ok = _MockResponse(200, {
            "success": True,
            "result": [
                {"id": "@cf/google/gemma-4-26b-a4b-it", "name": "Gemma 4 26B A4B IT"},
            ],
        })
        with patch.dict(os.environ, self._cf_env(), clear=False):
            with patch("services.ollama_client.requests.get", return_value=catalog_ok) as mock_get:
                resp = self.client.get("/api/analysis/status")
                self.assertEqual(resp.status_code, 200)
                body = resp.get_json()
                self.assertTrue(body["configured"])
                self.assertTrue(body["reachable"])
                self.assertEqual(body["resolved_provider"], "cloudflare")
                self.assertEqual(body["model"], "@cf/google/gemma-4-26b-a4b-it")
                self.assertEqual(body["chat_model"], "@cf/google/gemma-4-26b-a4b-it")
                self.assertTrue(body["model_available"])
                self.assertTrue(body["chat_model_available"])
                self.assertTrue(body["advisory_only"])
                self._assert_no_secrets_in(body)
                self.assertIn(f"/accounts/{self.FAKE_ACCOUNT_ID}/ai/models/search", mock_get.call_args.args[0])
                self.assertEqual(
                    mock_get.call_args.kwargs["headers"]["Authorization"],
                    f"Bearer {self.FAKE_API_TOKEN}",
                )

            health = self.client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            hjson = health.get_json()
            self.assertEqual(hjson["ai_provider_mode"], "cloudflare")
            self.assertEqual(hjson["ai_provider"], "cloudflare")
            self.assertEqual(hjson["vision_model"], "@cf/google/gemma-4-26b-a4b-it")
            self.assertEqual(hjson["chat_model"], "@cf/google/gemma-4-26b-a4b-it")
            self._assert_no_secrets_in(hjson)

            # Auth error in status probe never leaks token/account ID
            with patch("services.ollama_client.requests.get", return_value=_MockResponse(401, {"success": False})):
                st = check_ollama_status()
                self.assertFalse(st["reachable"])
                self.assertEqual(st["error_code"], "cloudflare_auth_error")
                self._assert_no_secrets_in(st)

    def test_text_chatbot_and_admin_brief_with_cloudflare_provider(self):
        cf_reply = _MockResponse(200, {
            "choices": [{"message": {"role": "assistant", "content": "Report potholes with GPS and a clear photo."}}],
        })
        with patch.dict(os.environ, self._cf_env(), clear=False):
            with patch("services.ollama_client.requests.post", return_value=cf_reply) as mock_post:
                res = self.client.post(
                    "/api/chatbot/message",
                    headers={"Authorization": f"Bearer {self.citizen_token}"},
                    json={"message": "How do I report a pothole?", "language": "en"},
                )
                self.assertEqual(res.status_code, 200)
                data = res.get_json()
                self.assertTrue(data["ai_powered"])
                self.assertEqual(data["model"], "@cf/google/gemma-4-26b-a4b-it")
                self.assertIn("GPS", data["reply"])
                self._assert_no_secrets_in(data)

                sent = mock_post.call_args.kwargs["json"]
                self.assertEqual(sent["model"], "@cf/google/gemma-4-26b-a4b-it")
                self.assertEqual(sent["chat_template_kwargs"], {"enable_thinking": False})
                self.assertFalse(sent["stream"])

            # Admin brief uses aggregated non-PII stats + Gemma 4 26B
            brief_reply = _MockResponse(200, {
                "choices": [{"message": {"role": "assistant", "content": "• Prioritize open road hazards."}}],
            })
            with patch("services.ollama_client.requests.post", return_value=brief_reply):
                b = self.client.post(
                    "/api/intelligence/admin-brief",
                    headers={"Authorization": f"Bearer {self.admin_token}"},
                    json={"language": "en"},
                )
                self.assertEqual(b.status_code, 200)
                bjson = b.get_json()
                self.assertTrue(bjson["ai_powered"])
                self.assertTrue(bjson["advisory_only"])
                self.assertEqual(bjson["model"], "@cf/google/gemma-4-26b-a4b-it")
                self._assert_no_secrets_in(bjson)

    def test_single_image_and_two_image_repair_payloads(self):
        img_json = json.dumps({
            "detected_issue": "Deep pothole near curb",
            "suggested_category": "Potholes and damaged roads",
            "recommended_department": "Roads & Highways",
            "description": "Large pothole obstructing traffic lane.",
            "recommended_action": "Patch asphalt and place warning cones.",
            "severity_hint": "HIGH",
            "severity_reason": "Two-wheeler hazard.",
            "confidence": 0.91,
        })
        single_resp = _MockResponse(200, {
            "choices": [{"message": {"role": "assistant", "content": img_json}}],
        })
        jpg = _sample_jpeg_bytes()

        with patch.dict(os.environ, self._cf_env(), clear=False):
            with patch("services.ollama_client.requests.post", return_value=single_resp) as mock_post:
                resp = self.client.post(
                    "/api/analysis/inspect",
                    data={
                        "photo": (io.BytesIO(jpg), "pothole.jpg"),
                        "description": "Road damage near junction",
                        "language": "en",
                    },
                    content_type="multipart/form-data",
                )
                self.assertEqual(resp.status_code, 200)
                body = resp.get_json()
                ia = body["image_analysis"]
                self.assertTrue(ia["analyzed"])
                self.assertTrue(ia["advisory_only"])
                self.assertEqual(ia["model"], "@cf/google/gemma-4-26b-a4b-it")
                self.assertEqual(ia["suggested_category"], "Potholes and damaged roads")
                self._assert_no_secrets_in(body)

                sent_payload = mock_post.call_args.kwargs["json"]
                self.assertEqual(sent_payload["response_format"], {"type": "json_object"})
                parts = sent_payload["messages"][-1]["content"]
                self.assertIsInstance(parts, list)
                self.assertEqual(parts[0]["type"], "text")
                self.assertEqual(parts[1]["type"], "image_url")
                self.assertTrue(parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
                self.assertEqual(len(parts), 2)

            # Two-image before/after repair verification
            repair_json = json.dumps({
                "repair_status": "improved",
                "confidence": 0.88,
                "summary": "Pothole surface appears newly filled and leveled.",
            })
            repair_resp = _MockResponse(200, {
                "result": {"choices": [{"message": {"role": "assistant", "content": repair_json}}]},
                "success": True,
            })
            before_jpg = _sample_jpeg_bytes((150, 40, 40))
            after_jpg = _sample_jpeg_bytes((80, 180, 90))
            with patch("services.ollama_client.requests.post", return_value=repair_resp) as mock_post:
                cmp_res = compare_repair_images(
                    before_bytes=before_jpg,
                    after_bytes=after_jpg,
                    category="Potholes and damaged roads",
                    title="Main road pothole",
                )
                self.assertTrue(cmp_res["analyzed"])
                self.assertTrue(cmp_res["advisory_only"])
                self.assertEqual(cmp_res["repair_status"], "improved")
                self.assertEqual(cmp_res["model"], "@cf/google/gemma-4-26b-a4b-it")
                parts = mock_post.call_args.kwargs["json"]["messages"][-1]["content"]
                self.assertEqual(len(parts), 3)
                self.assertEqual(parts[0]["type"], "text")
                self.assertEqual(parts[1]["type"], "image_url")
                self.assertEqual(parts[2]["type"], "image_url")

    def test_error_handling_quota_exhaustion_and_deterministic_fallbacks(self):
        error_cases = [
            (_MockResponse(401, {"success": False}), "cloudflare_auth_error"),
            (_MockResponse(403, {"success": False}), "cloudflare_forbidden"),
            (_MockResponse(429, {"success": False, "errors": [{"message": "Rate limit exceeded"}]}), "cloudflare_quota_exceeded"),
            (_MockResponse(400, {"success": False, "errors": [{"message": "Daily 10000 neuron allocation quota exhausted"}]}), "cloudflare_quota_exceeded"),
            (_MockResponse(500, {"success": False}), "cloudflare_api_error"),
            (_MockResponse(200, None, json_error=True), "cloudflare_invalid_response"),
            (_MockResponse(200, {"choices": [{"message": {"content": "   "}}]}), "cloudflare_empty_response"),
        ]

        with patch.dict(os.environ, self._cf_env(), clear=False):
            for mock_resp, expected_code in error_cases:
                with patch("services.ollama_client.requests.post", return_value=mock_resp):
                    ok, msg, code = ollama_chat([{"role": "user", "content": "Hello"}])
                    self.assertFalse(ok)
                    self.assertEqual(code, expected_code)
                    self._assert_no_secrets_in({"msg": msg, "code": code})

            # Timeout triggers safe fallback in chatbot, vision inspection, and admin brief
            with patch("services.ollama_client.requests.post", side_effect=requests.Timeout("timed out")):
                chat_res = self.client.post(
                    "/api/chatbot/message",
                    headers={"Authorization": f"Bearer {self.citizen_token}"},
                    json={"message": "Give safety advice for sparking wire", "language": "en"},
                )
                self.assertEqual(chat_res.status_code, 200)
                cjson = chat_res.get_json()
                self.assertFalse(cjson["ai_powered"])
                self.assertEqual(cjson["model"], "rule-fallback")
                self.assertEqual(cjson["ai_error"], "cloudflare_timeout")
                self.assertIn("10 meters", cjson["reply"])
                self._assert_no_secrets_in(cjson)

                inspect_res = self.client.post(
                    "/api/analysis/inspect",
                    data={
                        "photo": (io.BytesIO(_sample_jpeg_bytes()), "drain.jpg"),
                        "description": "Open drain flooding street",
                        "language": "en",
                    },
                    content_type="multipart/form-data",
                )
                self.assertEqual(inspect_res.status_code, 200)
                ij = inspect_res.get_json()
                self.assertFalse(ij["image_analysis"]["analyzed"])
                self.assertEqual(ij["image_analysis"]["error_code"], "cloudflare_timeout")
                self.assertIn("severity", ij["severity_analysis"])
                self._assert_no_secrets_in(ij)

                brief_res = self.client.post(
                    "/api/intelligence/admin-brief",
                    headers={"Authorization": f"Bearer {self.admin_token}"},
                    json={"language": "ta"},
                )
                self.assertEqual(brief_res.status_code, 200)
                bj = brief_res.get_json()
                self.assertFalse(bj["ai_powered"])
                self.assertTrue(bj["advisory_only"])
                self.assertEqual(bj["ai_error"], "cloudflare_timeout")
                self.assertIn("நகராட்சி சுருக்கம்", bj["summary"])
                self._assert_no_secrets_in(bj)


if __name__ == "__main__":
    unittest.main()
