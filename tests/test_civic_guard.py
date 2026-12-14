"""End-to-end test suite for CIVIC GUARD AI."""

import io
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from werkzeug.security import generate_password_hash
from app import create_app
from database import db
from models import CivicPoint, Complaint, User
from services.image_detection import analyze_civic_image
from services.points_service import award_points
from services.severity_analysis import analyze_severity

VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


class CivicGuardTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test.db")
        self.upload_dir = os.path.join(self.tmp_dir.name, "uploads")
        os.makedirs(self.upload_dir, exist_ok=True)
        os.environ.pop("GEMINI_API_KEY", None)

        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path}",
            "UPLOAD_FOLDER": self.upload_dir,
            "SECRET_KEY": "test-secret-key",
        })
        self.client = self.app.test_client()

        with self.app.app_context():
            admin = User(
                full_name="Chief Admin",
                email="admin@smartcity.gov",
                password_hash=generate_password_hash("AdminPass123!"),
                role="admin",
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

    def _register_and_login_citizen(self, email="rithika@example.com"):
        res = self.client.post("/api/auth/register", json={
            "full_name": "Rithika R",
            "email": email,
            "password": "Password123!",
        })
        self.assertEqual(res.status_code, 201)

    def test_public_pages_render(self):
        for route in ["/", "/login", "/register", "/report", "/ai-detection", "/map", "/chatbot", "/reports", "/verification", "/leaderboard", "/profile"]:
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200, f"Failed route {route}")

    def test_admin_rbac_protection(self):
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 401)
        self._register_and_login_citizen()
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 403)
        self.assertEqual(self.client.get("/admin").status_code, 403)

    def test_ai_never_fakes_detection_when_unconfigured(self):
        res = analyze_civic_image(VALID_PNG, mime_type="image/png", language="en")
        self.assertFalse(res["analyzed"])
        self.assertEqual(res["error_code"], "gemini_not_configured")

    def test_ai_confidence_omitted_when_not_supplied(self):
        class FakeResp:
            status_code = 200
            def json(self):
                return {
                    "candidates": [{
                        "content": {
                            "parts": [{
                                "text": '{"detected_issue":"Road pothole","suggested_category":"Potholes and damaged roads","description":"Deep pothole","recommended_action":"Patch road","severity_hint":"HIGH","severity_reason":"Traffic hazard","confidence":null}'
                            }]
                        }
                    }]
                }

        os.environ["GEMINI_API_KEY"] = "fake-test-key"
        try:
            with patch("services.image_detection.requests.post", return_value=FakeResp()):
                res = analyze_civic_image(VALID_PNG, mime_type="image/png")
            self.assertTrue(res["analyzed"])
            self.assertIsNone(res["confidence"])
        finally:
            os.environ.pop("GEMINI_API_KEY", None)

    def test_severity_rules(self):
        sev = analyze_severity("Broken streetlights", "Exposed live wire sparking near school gate")
        self.assertEqual(sev["severity"], "CRITICAL")
        self.assertTrue(sev["advisory_only"])

    def test_complaint_duplicate_verification_and_points_flow(self):
        self._register_and_login_citizen("citizen1@example.com")

        # Invalid image upload rejected
        bad_res = self.client.post("/api/complaints", data={
            "title": "Bad file test",
            "category": "Potholes and damaged roads",
            "description": "Testing invalid upload rejection on server.",
            "latitude": "13.0827",
            "longitude": "80.2707",
            "photo": (io.BytesIO(b"not-an-image"), "evil.exe"),
        })
        self.assertEqual(bad_res.status_code, 400)

        # Submit valid complaint with PNG
        ok_res = self.client.post("/api/complaints", data={
            "title": "Deep pothole near bus stop",
            "category": "Potholes and damaged roads",
            "description": "Large deep pothole on Anna Salai blocking morning traffic.",
            "latitude": "13.0827",
            "longitude": "80.2707",
            "address": "Anna Salai, Chennai",
            "photo": (io.BytesIO(VALID_PNG), "pothole.png"),
        })
        self.assertEqual(ok_res.status_code, 201)
        payload = ok_res.get_json()
        self.assertEqual(payload["points_awarded"], 10)
        cid = payload["complaint"]["id"]

        # Duplicate check triggers 409 unless force_submit=true
        dup_res = self.client.post("/api/complaints", data={
            "title": "Deep pothole near bus stop",
            "category": "Potholes and damaged roads",
            "description": "Large deep pothole on Anna Salai blocking morning traffic.",
            "latitude": "13.0828",
            "longitude": "80.2707",
        })
        self.assertEqual(dup_res.status_code, 409)
        self.assertIn("warning_message", dup_res.get_json())

        # Prevent duplicate point awards
        with self.app.app_context():
            u = User.query.filter_by(email="citizen1@example.com").first()
            self.assertEqual(award_points(u.id, "valid_complaint", cid), 0)

        # Admin logs in, overrides severity, uploads after-repair photo -> MUST NOT auto-resolve!
        self.client.post("/api/auth/logout")
        self.client.post("/api/auth/login", json={"email": "admin@smartcity.gov", "password": "AdminPass123!"})
        adm_upd = self.client.post(f"/api/admin/complaints/{cid}", data={
            "severity_override": "CRITICAL",
            "override_reason": "School zone arterial road",
            "after_photo": (io.BytesIO(VALID_PNG), "repaired.png"),
        })
        self.assertEqual(adm_upd.status_code, 200)
        upd_c = adm_upd.get_json()["complaint"]
        self.assertEqual(upd_c["status"], "Pending Verification")
        self.assertEqual(upd_c["effective_severity"], "CRITICAL")

        # Citizen verifies as Not Resolved -> Reopened
        self.client.post("/api/auth/logout")
        self.client.post("/api/auth/login", json={"email": "citizen1@example.com", "password": "Password123!"})
        ver_no = self.client.post(f"/api/complaints/{cid}/verify", json={"decision": "not_resolved", "notes": "Patch still uneven"})
        self.assertEqual(ver_no.status_code, 200)
        self.assertEqual(ver_no.get_json()["complaint"]["status"], "Reopened")

        # Admin re-uploads repair -> Pending Verification -> Citizen verifies Resolved
        self.client.post("/api/auth/logout")
        self.client.post("/api/auth/login", json={"email": "admin@smartcity.gov", "password": "AdminPass123!"})
        self.client.post(f"/api/admin/complaints/{cid}", data={
            "after_photo": (io.BytesIO(VALID_PNG), "repaired2.png"),
        })
        self.client.post("/api/auth/logout")
        self.client.post("/api/auth/login", json={"email": "citizen1@example.com", "password": "Password123!"})
        ver_yes = self.client.post(f"/api/complaints/{cid}/verify", json={"decision": "resolved", "notes": "Clean asphalt repair"})
        self.assertEqual(ver_yes.status_code, 200)
        self.assertEqual(ver_yes.get_json()["complaint"]["status"], "Resolved")

        # Verify total points: 10 (valid complaint) + 5 (verification) + 20 (verified resolved) = 35
        with self.app.app_context():
            u = User.query.filter_by(email="citizen1@example.com").first()
            self.assertEqual(u.civic_points, 35)

    def test_admin_cannot_mark_resolved_directly_and_map_filters(self):
        self._register_and_login_citizen("citizen2@example.com")
        c_res = self.client.post("/api/complaints", data={
            "title": "Garbage pile near market",
            "category": "Garbage accumulation",
            "description": "Overflowing waste bin near Koyambedu vegetable market entrance.",
            "latitude": "13.0694",
            "longitude": "80.1948",
            "address": "Koyambedu, Chennai",
        })
        self.assertEqual(c_res.status_code, 201)
        cid = c_res.get_json()["complaint"]["id"]
        ref_id = c_res.get_json()["complaint"]["reference_id"]

        # Map filters return real DB coordinates
        m_res = self.client.get("/api/complaints/map-data?category=Garbage%20accumulation&near_lat=13.07&near_lng=80.195")
        self.assertEqual(m_res.status_code, 200)
        items = m_res.get_json()["complaints"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["reference_id"], ref_id)
        self.assertIn("distance_meters", items[0])

        # Admin login & attempt to bypass verification by setting status='Resolved' directly
        self.client.post("/api/auth/logout")
        self.client.post("/api/auth/login", json={"email": "admin@smartcity.gov", "password": "AdminPass123!"})
        bad_status = self.client.post(f"/api/admin/complaints/{cid}", data={"status": "Resolved"})
        self.assertEqual(bad_status.status_code, 400)

        # Chatbot missing key returns 503 clearly (never fake answers)
        chat_res = self.client.post("/api/chatbot/message", json={"message": f"Status of {ref_id}?", "language": "ta"})
        self.assertEqual(chat_res.status_code, 503)

        # Leaderboard & user preferences
        lb_res = self.client.get("/api/leaderboard/data")
        self.assertEqual(lb_res.status_code, 200)
        self.assertEqual(len(lb_res.get_json()["leaderboard"]), 1)

        pref_res = self.client.post("/api/auth/preferences", json={"preferred_language": "ta", "preferred_theme": "light"})
        self.assertEqual(pref_res.status_code, 200)
        self.assertEqual(pref_res.get_json()["user"]["preferred_language"], "ta")
        self.assertEqual(pref_res.get_json()["user"]["preferred_theme"], "light")

    def test_redesign_ui_shell_and_static_assets(self):
        home_html = self.client.get("/").get_data(as_text=True)
        self.assertIn('data-theme="dark"', home_html)
        self.assertIn('id="cgCursorDot"', home_html)
        self.assertIn('id="cgCursorRing"', home_html)
        self.assertIn('id="particlesCanvas"', home_html)
        self.assertIn('id="sidebarCollapseBtn"', home_html)

        for asset in ["/static/css/style.css", "/static/js/script.js", "/static/js/language.js", "/static/js/map.js"]:
            resp = self.client.get(asset)
            self.assertEqual(resp.status_code, 200, f"Missing asset {asset}")
            resp.close()


if __name__ == "__main__":
    unittest.main()
