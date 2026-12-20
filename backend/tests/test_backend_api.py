"""Phase 2 verification tests for the decoupled CIVIC GUARD AI Flask REST API."""

import io
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from werkzeug.security import generate_password_hash
from app import create_app
from database import db
from models import CivicPoint, User
from services.image_detection import analyze_civic_image
from services.points_service import award_points
from services.severity_analysis import analyze_severity

VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


class DecoupledBackendTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_backend.db")
        self.upload_dir = os.path.join(self.tmp_dir.name, "uploads")
        os.makedirs(self.upload_dir, exist_ok=True)

        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path}",
            "UPLOAD_FOLDER": self.upload_dir,
            "SECRET_KEY": "test-secret-key-for-jwt-and-sessions-32b",
        })
        self.client = self.app.test_client()

        with self.app.app_context():
            admin = User(
                full_name="Chief Admin",
                email="admin@smartcity.gov",
                password_hash=generate_password_hash("AdminPass123!"),
                role="admin",
                is_active=True,
            )
            db.session.add(admin)
            db.session.flush()
            db.session.add(CivicPoint(user_id=admin.id, total_points=0, monthly_points=0))
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.tmp_dir.cleanup()

    def test_health_endpoint(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["vision_model"], "qwen2.5vl:3b")

    def test_two_way_auth_and_rbac_with_jwt(self):
        # Citizen registration always creates citizen role even if role='admin' sent
        reg = self.client.post("/api/auth/register", json={
            "full_name": "Ananya K",
            "email": "ananya@example.com",
            "password": "Password123!",
            "role": "admin",
        })
        self.assertEqual(reg.status_code, 201)
        reg_json = reg.get_json()
        self.assertEqual(reg_json["user"]["role"], "citizen")
        citizen_token = reg_json["token"]

        # Citizen cannot log into admin portal
        bad_portal = self.client.post("/api/auth/admin/login", json={
            "email": "ananya@example.com",
            "password": "Password123!",
        })
        self.assertEqual(bad_portal.status_code, 403)

        # Citizen cannot access admin endpoints with Bearer token
        adm_deny = self.client.get(
            "/api/admin/dashboard",
            headers={"Authorization": f"Bearer {citizen_token}"},
        )
        self.assertEqual(adm_deny.status_code, 403)

        # Admin logs into admin portal and gets JWT
        adm_login = self.client.post("/api/auth/admin/login", json={
            "email": "admin@smartcity.gov",
            "password": "AdminPass123!",
        })
        self.assertEqual(adm_login.status_code, 200)
        adm_token = adm_login.get_json()["token"]

        adm_ok = self.client.get(
            "/api/admin/dashboard",
            headers={"Authorization": f"Bearer {adm_token}"},
        )
        self.assertEqual(adm_ok.status_code, 200)

    def test_qwen_vision_graceful_fallback_and_mocked_success(self):
        # When Ollama is unreachable, never fake detection
        with patch("services.ollama_client.requests.get", side_effect=OSError("offline")):
            with patch("services.image_detection.ollama_chat", return_value=(False, "Cannot connect to Ollama", "ollama_connection_error")):
                res = analyze_civic_image(VALID_PNG, mime_type="image/png", language="en")
                self.assertFalse(res["analyzed"])
                self.assertEqual(res["error_code"], "ollama_connection_error")

        # Mocked Qwen2.5-VL 3B structured JSON output
        mock_json = (
            '{"detected_issue":"Deep road pothole","suggested_category":"Potholes and damaged roads",'
            '"recommended_department":"Roads & Highways","description":"Large crater in asphalt",'
            '"recommended_action":"Fill and compact hot-mix asphalt","severity_hint":"HIGH",'
            '"severity_reason":"Traffic and two-wheeler hazard","confidence":0.91}'
        )
        with patch("services.image_detection.ollama_chat", return_value=(True, mock_json, None)):
            res = analyze_civic_image(VALID_PNG, mime_type="image/png", language="en")
            self.assertTrue(res["analyzed"])
            self.assertEqual(res["suggested_category"], "Potholes and damaged roads")
            self.assertEqual(res["recommended_department"], "Roads & Highways")
            self.assertEqual(res["confidence"], 0.91)

    def test_complaint_lifecycle_and_points(self):
        reg = self.client.post("/api/auth/register", json={
            "full_name": "Karthik S",
            "email": "karthik@example.com",
            "password": "Password123!",
        })
        token = reg.get_json()["token"]
        self.client.post("/api/auth/logout")

        # Submit complaint with JWT
        res = self.client.post(
            "/api/complaints",
            headers={"Authorization": f"Bearer {token}"},
            data={
                "title": "Exposed live wire near bus shelter",
                "category": "Streetlight failures",
                "description": "Sparking live wire hanging low near school gate bus stop.",
                "latitude": "13.0827",
                "longitude": "80.2707",
                "address": "Anna Salai, Chennai",
                "photo": (io.BytesIO(VALID_PNG), "wire.png"),
            },
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertEqual(data["points_awarded"], 10)
        self.assertEqual(data["complaint"]["effective_severity"], "CRITICAL")
        self.assertEqual(data["complaint"]["category"], "Broken streetlights")
        self.assertGreaterEqual(len(data["complaint"]["timeline"]), 1)

        cid = data["complaint"]["id"]
        with self.app.app_context():
            self.assertEqual(award_points(data["complaint"]["user_id"], "valid_complaint", cid), 0)

        sev = analyze_severity("Water leakage", "Burst main flooding road")
        self.assertEqual(sev["severity"], "CRITICAL")

    def test_admin_operations_repair_approval_exports_and_user_management(self):
        # Register citizen & submit complaint
        reg = self.client.post("/api/auth/register", json={
            "full_name": "Meera N",
            "email": "meera@example.com",
            "password": "Password123!",
        })
        cit_token = reg.get_json()["token"]
        self.client.post("/api/auth/logout")

        c_res = self.client.post(
            "/api/complaints",
            headers={"Authorization": f"Bearer {cit_token}"},
            data={
                "title": "Broken storm drain cover",
                "category": "Drainage problems",
                "description": "Missing drain cover near school road causing waterlogging.",
                "latitude": "13.0650",
                "longitude": "80.2400",
                "photo": (io.BytesIO(VALID_PNG), "drain.png"),
            },
        )
        self.assertEqual(c_res.status_code, 201)
        cid = c_res.get_json()["complaint"]["id"]

        # Citizen cannot export admin reports or create admin users
        self.assertEqual(
            self.client.get("/api/admin/reports/export?format=csv", headers={"Authorization": f"Bearer {cit_token}"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/auth/admin/users",
                headers={"Authorization": f"Bearer {cit_token}"},
                json={"full_name": "Evil", "email": "evil@x.com", "password": "Password123!", "role": "admin"},
            ).status_code,
            403,
        )

        # Admin logs in
        adm_login = self.client.post("/api/auth/admin/login", json={
            "email": "admin@smartcity.gov",
            "password": "AdminPass123!",
        })
        adm_token = adm_login.get_json()["token"]
        adm_headers = {"Authorization": f"Bearer {adm_token}"}

        # Admin creates another authorized admin account
        new_adm = self.client.post(
            "/api/auth/admin/users",
            headers=adm_headers,
            json={
                "full_name": "Ward Supervisor",
                "email": "ward.admin@smartcity.gov",
                "password": "WardPassword123!",
                "role": "admin",
            },
        )
        self.assertEqual(new_adm.status_code, 201)
        self.assertEqual(new_adm.get_json()["user"]["role"], "admin")

        # Admin uploads after-repair image (mocking AI comparison) -> moves to Pending Verification
        mock_cmp = {
            "analyzed": True,
            "repair_status": "improved",
            "confidence": 0.88,
            "summary": "Drain cover replaced cleanly.",
            "advisory_only": True,
        }
        with patch("routes.admin.compare_repair_images", return_value=mock_cmp):
            upd = self.client.post(
                f"/api/admin/complaints/{cid}",
                headers=adm_headers,
                data={
                    "severity_override": "HIGH",
                    "override_reason": "School route hazard",
                    "admin_notes": "Replaced concrete slab",
                    "after_photo": (io.BytesIO(VALID_PNG), "after.png"),
                },
            )
        self.assertEqual(upd.status_code, 200)
        upd_body = upd.get_json()
        self.assertEqual(upd_body["complaint"]["status"], "Pending Verification")
        self.assertEqual(upd_body["ai_repair_comparison"]["repair_status"], "improved")

        # Admin human approval gate marks complaint Resolved and awards +20 verified_issue points once
        appr = self.client.post(
            f"/api/admin/complaints/{cid}/approve-repair",
            headers=adm_headers,
            json={"decision": "approved", "notes": "Field supervisor verified"},
        )
        self.assertEqual(appr.status_code, 200)
        self.assertEqual(appr.get_json()["complaint"]["status"], "Resolved")
        self.assertEqual(appr.get_json()["points_awarded"], 20)

        # Second approval call MUST NOT award duplicate points
        appr2 = self.client.post(
            f"/api/admin/complaints/{cid}/approve-repair",
            headers=adm_headers,
            json={"decision": "approved", "notes": "Double check"},
        )
        self.assertEqual(appr2.status_code, 200)
        self.assertEqual(appr2.get_json()["points_awarded"], 0)

        # Citizen received notifications for submission & repair resolution and can mark read
        notifs = self.client.get("/api/notifications", headers={"Authorization": f"Bearer {cit_token}"})
        self.assertEqual(notifs.status_code, 200)
        n_body = notifs.get_json()
        self.assertGreaterEqual(len(n_body["notifications"]), 2)
        first_nid = n_body["notifications"][0]["id"]
        mark_res = self.client.post(
            f"/api/notifications/{first_nid}/read",
            headers={"Authorization": f"Bearer {cit_token}"},
        )
        self.assertEqual(mark_res.status_code, 200)
        self.assertTrue(mark_res.get_json()["notification"]["is_read"])

        # Admin exports CSV & JSON reports
        csv_resp = self.client.get("/api/admin/reports/export?format=csv", headers=adm_headers)
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("Broken storm drain cover", csv_resp.get_data(as_text=True))
        json_resp = self.client.get("/api/admin/reports/export?format=json", headers=adm_headers)
        self.assertEqual(json_resp.status_code, 200)
        self.assertEqual(json_resp.get_json()["count"], 1)

    def test_complaint_detail_rbac_and_public_privacy(self):
        reg1 = self.client.post("/api/auth/register", json={
            "full_name": "Priya V",
            "email": "priya@example.com",
            "phone": "9999911111",
            "password": "Password123!",
        })
        tok1 = reg1.get_json()["token"]
        self.client.post("/api/auth/logout")

        reg2 = self.client.post("/api/auth/register", json={
            "full_name": "Vikram M",
            "email": "vikram@example.com",
            "password": "Password123!",
        })
        tok2 = reg2.get_json()["token"]
        self.client.post("/api/auth/logout")

        c_res = self.client.post(
            "/api/complaints",
            headers={"Authorization": f"Bearer {tok1}"},
            data={
                "title": "Water pipe leak near park",
                "category": "Water leakage",
                "description": "Clean water leaking steadily from main valve.",
                "latitude": "13.0710",
                "longitude": "80.2510",
            },
        )
        self.assertEqual(c_res.status_code, 201)
        cid = c_res.get_json()["complaint"]["id"]

        # Anonymous access to private complaint detail must be 401
        self.assertEqual(self.client.get(f"/api/complaints/{cid}").status_code, 401)
        # Other citizen cannot view private complaint detail (403)
        self.assertEqual(
            self.client.get(f"/api/complaints/{cid}", headers={"Authorization": f"Bearer {tok2}"}).status_code,
            403,
        )
        # Owner and admin can view complaint detail
        own = self.client.get(f"/api/complaints/{cid}", headers={"Authorization": f"Bearer {tok1}"})
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.get_json()["complaint"]["citizen_email"], "priya@example.com")

        # Public summary and map-data must NOT expose citizen_name or citizen_email
        for pub_url in ["/api/complaints/summary", "/api/complaints/map-data"]:
            pub_data = self.client.get(pub_url).get_json()
            items = pub_data.get("recent") or pub_data.get("complaints") or []
            self.assertGreaterEqual(len(items), 1)
            for item in items:
                self.assertIsNone(item.get("citizen_name"))
                self.assertIsNone(item.get("citizen_email"))
                self.assertNotIn("phone", item)


if __name__ == "__main__":
    unittest.main()
