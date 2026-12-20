"""Phase 9 Stage 2 tests: Persistent Cloudinary media storage, local fallback, and migration readiness."""

import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from PIL import Image  # noqa: E402
import requests  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402
from app import create_app  # noqa: E402
from database import db  # noqa: E402
from migrations.sqlite_to_postgres import run_migration  # noqa: E402
from models import CivicPoint, ComplaintImage, User  # noqa: E402
from services.media_storage import get_media_storage_status, resolve_image_url  # noqa: E402


def _make_png_bytes(color=(34, 211, 238)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (32, 32), color=color)
    img.save(buf, format="PNG")
    return buf.getvalue()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


class Stage2MediaAndMigrationTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "stage2_media.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path.as_posix()}",
            "UPLOAD_FOLDER": str(self.upload_dir),
            "SECRET_KEY": "phase9-stage2-test-secret-key-32-chars",
            "AI_PROVIDER_MODE": "disabled",
        })
        self.client = self.app.test_client()

        with self.app.app_context():
            adm = User(
                full_name="Stage2 Admin",
                email="admin.s2@smartcity.gov",
                password_hash=generate_password_hash("AdminPass123!"),
                role="admin",
                is_active=True,
            )
            db.session.add(adm)
            db.session.flush()
            db.session.add(CivicPoint(user_id=adm.id, total_points=0, monthly_points=0))
            db.session.commit()

        cit_reg = self.client.post("/api/auth/register", json={
            "full_name": "Stage2 Citizen",
            "email": "citizen.s2@example.com",
            "password": "Password123!",
        })
        self.cit_tok = cit_reg.get_json()["token"]
        adm_login = self.client.post("/api/auth/login", json={
            "email": "admin.s2@smartcity.gov",
            "password": "AdminPass123!",
            "expected_role": "admin",
        })
        self.adm_tok = adm_login.get_json()["token"]

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.tmp_dir.cleanup()

    def test_local_upload_default_and_serving(self):
        with patch.dict(os.environ, {"MEDIA_STORAGE_MODE": "local", "CLOUDINARY_URL": ""}, clear=False):
            status = get_media_storage_status()
            self.assertEqual(status["resolved_backend"], "local")

            png_bytes = _make_png_bytes()
            resp = self.client.post(
                "/api/complaints",
                headers={"Authorization": f"Bearer {self.cit_tok}"},
                data={
                    "title": "Local Pothole Upload",
                    "description": "Testing local fallback storage in Stage 2.",
                    "category": "Potholes and damaged roads",
                    "latitude": "13.0827",
                    "longitude": "80.2707",
                    "photo": (io.BytesIO(png_bytes), "pothole.png"),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(resp.status_code, 201, resp.get_json())
            comp = resp.get_json()["complaint"]
            self.assertTrue(comp["before_image_url"].startswith("/uploads/before_"))

            fname = comp["before_image_url"].split("/uploads/", 1)[1]
            self.assertTrue((self.upload_dir / fname).exists())
            served = self.client.get(comp["before_image_url"])
            self.assertEqual(served.status_code, 200)
            self.assertEqual(served.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(served.data, png_bytes)

    def test_cloudinary_persistent_upload_and_repair_comparison(self):
        before_png = _make_png_bytes((220, 40, 40))
        after_png = _make_png_bytes((20, 184, 166))
        cloud_before = "https://res.cloudinary.com/demo-cloud/image/upload/v1/civic-guard-ai/before_123.png"
        cloud_after = "https://res.cloudinary.com/demo-cloud/image/upload/v1/civic-guard-ai/after_456.png"

        env_vars = {
            "MEDIA_STORAGE_MODE": "auto",
            "CLOUDINARY_URL": "cloudinary://123456:topsecret_never_logged@demo-cloud",
            "CLOUDINARY_CLOUD_NAME": "",
            "CLOUDINARY_API_KEY": "",
            "CLOUDINARY_API_SECRET": "",
            "CLOUDINARY_UPLOAD_FOLDER": "civic-guard-ai",
        }
        with patch.dict(os.environ, env_vars, clear=False):
            status = get_media_storage_status()
            self.assertEqual(status["resolved_backend"], "cloudinary")
            self.assertTrue(status["cloudinary_configured"])

            # /api/health reports backend name without leaking CLOUDINARY_URL or secret
            health = self.client.get("/api/health").get_json()
            self.assertEqual(health["media_storage"], "cloudinary")
            self.assertNotIn("topsecret_never_logged", json.dumps(health))

            # Citizen uploads before photo -> stored as Cloudinary HTTPS URL
            mock_post_resp = MagicMock(status_code=200)
            mock_post_resp.json.return_value = {"secure_url": cloud_before}
            with patch("services.media_storage.requests.post", return_value=mock_post_resp) as post_spy:
                c_resp = self.client.post(
                    "/api/complaints",
                    headers={"Authorization": f"Bearer {self.cit_tok}"},
                    data={
                        "title": "Cloud Stored Pothole",
                        "description": "Testing Cloudinary signed upload storage.",
                        "category": "Potholes and damaged roads",
                        "latitude": "13.0900",
                        "longitude": "80.2800",
                        "photo": (io.BytesIO(before_png), "before.png"),
                    },
                    content_type="multipart/form-data",
                )
            self.assertEqual(c_resp.status_code, 201, c_resp.get_json())
            comp = c_resp.get_json()["complaint"]
            self.assertEqual(comp["before_image_url"], cloud_before)
            self.assertEqual(resolve_image_url(cloud_before), cloud_before)
            self.assertIn("signature", post_spy.call_args.kwargs["data"])
            self.assertEqual(post_spy.call_args.kwargs["data"]["api_key"], "123456")

            # Admin uploads after-repair photo -> stored as Cloudinary URL & loads remote before_bytes cleanly
            mock_after_post = MagicMock(status_code=200)
            mock_after_post.json.return_value = {"secure_url": cloud_after}
            mock_get_before = MagicMock(status_code=200, content=before_png)
            with patch("services.media_storage.requests.post", return_value=mock_after_post), \
                 patch("services.media_storage.requests.get", return_value=mock_get_before) as get_spy:
                a_resp = self.client.post(
                    f"/api/admin/complaints/{comp['id']}",
                    headers={"Authorization": f"Bearer {self.adm_tok}"},
                    data={
                        "admin_notes": "Repaired road patch",
                        "after_photo": (io.BytesIO(after_png), "after.png"),
                    },
                    content_type="multipart/form-data",
                )
            self.assertEqual(a_resp.status_code, 200, a_resp.get_json())
            updated = a_resp.get_json()["complaint"]
            self.assertEqual(updated["after_image_url"], cloud_after)
            self.assertEqual(updated["status"], "Pending Verification")
            get_spy.assert_any_call(cloud_before, timeout=10)

    def test_cloudinary_failure_falls_back_gracefully_to_local_storage(self):
        png_bytes = _make_png_bytes((245, 158, 11))
        env_vars = {
            "MEDIA_STORAGE_MODE": "cloudinary",
            "CLOUDINARY_CLOUD_NAME": "demo-cloud",
            "CLOUDINARY_API_KEY": "999",
            "CLOUDINARY_API_SECRET": "secret_value",
        }
        with patch.dict(os.environ, env_vars, clear=False):
            with patch("services.media_storage.requests.post", side_effect=requests.Timeout("network down")):
                resp = self.client.post(
                    "/api/complaints",
                    headers={"Authorization": f"Bearer {self.cit_tok}"},
                    data={
                        "title": "Fallback Water Leak",
                        "description": "Cloudinary timeout must not fail complaint creation.",
                        "category": "Water leakage",
                        "latitude": "13.0600",
                        "longitude": "80.2400",
                        "photo": (io.BytesIO(png_bytes), "leak.png"),
                    },
                    content_type="multipart/form-data",
                )
        self.assertEqual(resp.status_code, 201, resp.get_json())
        comp = resp.get_json()["complaint"]
        self.assertTrue(comp["before_image_url"].startswith("/uploads/before_"))
        local_name = comp["before_image_url"].split("/uploads/", 1)[1]
        self.assertTrue((self.upload_dir / local_name).exists())

        # Invalid image file still rejected cleanly with 400
        bad_resp = self.client.post(
            "/api/complaints",
            headers={"Authorization": f"Bearer {self.cit_tok}"},
            data={
                "title": "Bad Upload",
                "description": "Invalid non-image payload check.",
                "category": "Water leakage",
                "latitude": "13.2201",
                "longitude": "80.1201",
                "force_submit": "true",
                "photo": (io.BytesIO(b"not-an-image"), "bad.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_resp.status_code, 400)

    def test_migration_preserves_cloudinary_and_local_images_and_original_db(self):
        # 1. Seed mixed local + Cloudinary images in self.db_path
        cloud_url = "https://res.cloudinary.com/demo/image/upload/v1/civic-guard-ai/cloud_img.png"
        with patch.dict(os.environ, {"MEDIA_STORAGE_MODE": "local"}, clear=False):
            c_resp = self.client.post(
                "/api/complaints",
                headers={"Authorization": f"Bearer {self.cit_tok}"},
                data={
                    "title": "Migration Media Test",
                    "description": "Verifying both local and Cloudinary image URLs migrate.",
                    "category": "Drainage problems",
                    "latitude": "13.0500",
                    "longitude": "80.2200",
                    "photo": (io.BytesIO(_make_png_bytes()), "drain.png"),
                },
                content_type="multipart/form-data",
            )
            cid = c_resp.get_json()["complaint"]["id"]
        with self.app.app_context():
            adm = User.query.filter_by(role="admin").first()
            db.session.add(ComplaintImage(
                complaint_id=cid,
                image_type="after",
                filename=cloud_url,
                uploaded_by=adm.id,
            ))
            db.session.commit()

        target_db = Path(self.tmp_dir.name) / "target_pg_sim.db"
        target_url = f"sqlite:///{target_db.as_posix()}"

        # Dry-run on isolated source -> zero writes
        dry = run_migration(source_path=self.db_path, target_url=target_url, execute=False)
        self.assertEqual(dry["mode"], "DRY-RUN")
        self.assertEqual(dry["tables"]["complaint_images"]["source_count"], 2)
        self.assertEqual(dry["tables"]["complaint_images"]["target_after"], 0)

        # Execute + verify idempotency
        res = run_migration(source_path=self.db_path, target_url=target_url, execute=True)
        self.assertTrue(res["integrity"]["passed"], res["integrity"])
        self.assertEqual(sum(res["failed"].values()), 0)
        self.assertEqual(res["tables"]["complaint_images"]["inserted"], 2)
        self.assertEqual(res["tables"]["complaint_images"]["target_after"], 2)

        res2 = run_migration(source_path=self.db_path, target_url=target_url, execute=True)
        self.assertEqual(res2["tables"]["complaint_images"]["inserted"], 0)
        self.assertEqual(res2["tables"]["complaint_images"]["skipped"], 2)

        # 2. Dry-run readiness check against real civic_guard.db without modifying a single byte
        real_db = PROJECT_ROOT / "civic_guard.db"
        before_hash = _sha256(real_db)
        real_dry_target = Path(self.tmp_dir.name) / "real_dry_only.db"
        real_dry = run_migration(source_path=real_db, target_url=f"sqlite:///{real_dry_target.as_posix()}", execute=False)
        self.assertEqual(real_dry["mode"], "DRY-RUN")
        self.assertEqual(sum(real_dry["failed"].values()), 0)
        self.assertEqual(_sha256(real_db), before_hash)


if __name__ == "__main__":
    unittest.main()
