"""Phase 7 Stage 1 tests for Civic Intelligence Engine (pure service layer)."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from werkzeug.security import generate_password_hash  # noqa: E402
from app import create_app  # noqa: E402
from database import db  # noqa: E402
from models import CivicPoint, Complaint, ComplaintStatusHistory, Department, User  # noqa: E402
from services.intelligence_engine import (  # noqa: E402
    build_public_intelligence_overview,
    compute_department_analytics,
    compute_smart_priorities,
    detect_civic_hotspots,
    generate_admin_brief,
    generate_predictive_maintenance,
    score_complaint_priority,
)


class IntelligenceEngineStage1TestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "intel_stage1.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)

        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path.as_posix()}",
            "UPLOAD_FOLDER": str(self.upload_dir),
            "SECRET_KEY": "stage1-intel-test-secret-key-32-chars",
        })
        self.ctx = self.app.app_context()
        self.ctx.push()

        self.u1 = User(
            full_name="Citizen Alpha",
            email="alpha.secret@example.com",
            phone="9876500001",
            password_hash=generate_password_hash("Password123!"),
            role="citizen",
        )
        self.u2 = User(
            full_name="Citizen Beta",
            email="beta.secret@example.com",
            phone="9876500002",
            password_hash=generate_password_hash("Password123!"),
            role="citizen",
        )
        db.session.add_all([self.u1, self.u2])
        db.session.flush()
        db.session.add_all([
            CivicPoint(user_id=self.u1.id, total_points=0, monthly_points=0),
            CivicPoint(user_id=self.u2.id, total_points=0, monthly_points=0),
        ])
        db.session.commit()

        self.depts = Department.query.all()
        self.roads_dept = next(d for d in self.depts if "Roads" in d.name)
        self.elec_dept = next(d for d in self.depts if "Electrical" in d.name)

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.ctx.pop()
        self.tmp_dir.cleanup()

    def test_smart_priority_explainable_and_anti_duplicate_inflation(self):
        now = datetime.now(timezone.utc)
        # Critical sparking wire near school (80h old, Reopened)
        c_crit = Complaint(
            reference_id="CG-2026-1001",
            user_id=self.u1.id,
            department_id=self.elec_dept.id,
            title="Live wire sparking near school gate",
            category="Broken streetlights",
            description="Exposed live wire sparking dangerously.",
            latitude=13.0827,
            longitude=80.2707,
            address="12 Private Residential Street, Chennai",
            status="Reopened",
            ai_severity="CRITICAL",
            created_at=now - timedelta(hours=80),
        )
        # Low pothole by u1
        c_low = Complaint(
            reference_id="CG-2026-1002",
            user_id=self.u1.id,
            department_id=self.roads_dept.id,
            title="Small pothole",
            category="Potholes and damaged roads",
            description="Minor surface crack.",
            latitude=13.0900,
            longitude=80.2800,
            status="Submitted",
            ai_severity="LOW",
            created_at=now - timedelta(hours=2),
        )
        # Repeated spam/duplicate reports by same user or marked duplicate MUST NOT inflate c_low
        dup_same_user = Complaint(
            reference_id="CG-2026-1003",
            user_id=self.u1.id,
            department_id=self.roads_dept.id,
            title="Same small pothole again",
            category="Potholes and damaged roads",
            description="Same minor crack.",
            latitude=13.0901,
            longitude=80.2801,
            status="Submitted",
            ai_severity="LOW",
            is_duplicate=True,
            possible_duplicate_of="CG-2026-1002",
            created_at=now - timedelta(hours=1),
        )
        # Independent unique citizen report nearby DOES add modest recurrence boost
        c_unique_u2 = Complaint(
            reference_id="CG-2026-1004",
            user_id=self.u2.id,
            department_id=self.roads_dept.id,
            title="Road crack on adjacent corner",
            category="Potholes and damaged roads",
            description="Visible crack affecting bikes.",
            latitude=13.0902,
            longitude=80.2802,
            status="Submitted",
            ai_severity="LOW",
            created_at=now - timedelta(hours=1),
        )
        db.session.add_all([c_crit, c_low, dup_same_user, c_unique_u2])
        db.session.commit()

        all_c = Complaint.query.all()
        s_crit = score_complaint_priority(c_crit, all_c, now_utc=now)
        self.assertGreaterEqual(s_crit["score"], 90)
        self.assertEqual(s_crit["priority_tier"], "P1 - Critical Advisory")
        self.assertTrue(s_crit["advisory_only"])
        self.assertTrue(any("CRITICAL" in f for f in s_crit["explainable_factors"]))
        self.assertTrue(any("Reopened" in f for f in s_crit["explainable_factors"]))

        s_dup = score_complaint_priority(dup_same_user, all_c, now_utc=now)
        self.assertLessEqual(s_dup["score"], 40)
        self.assertTrue(any("Duplicate" in f for f in s_dup["explainable_factors"]))

        # Verify c_low only gets +4 pts for 1 distinct citizen (u2), not from dup_same_user
        s_low = score_complaint_priority(c_low, all_c, now_utc=now)
        self.assertEqual(s_low["score"], 19)  # 15 (LOW) + 4 (1 distinct citizen)

        ranked = compute_smart_priorities(all_c)
        self.assertEqual(ranked[0]["reference_id"], "CG-2026-1001")

    def test_hotspot_threshold_and_public_privacy(self):
        # 2 clustered complaints + 1 isolated complaint
        c1 = Complaint(
            reference_id="CG-2026-2001",
            user_id=self.u1.id,
            title="Drain overflow 1",
            category="Drainage problems",
            description="Blocked stormwater drain.",
            latitude=13.08271,
            longitude=80.27071,
            address="House 42, Private Lane",
            status="Submitted",
            ai_severity="HIGH",
        )
        c2 = Complaint(
            reference_id="CG-2026-2002",
            user_id=self.u2.id,
            title="Drain overflow 2",
            category="Drainage problems",
            description="Waterlogging near junction.",
            latitude=13.08311,
            longitude=80.27111,
            address="House 45, Private Lane",
            status="In Progress",
            ai_severity="CRITICAL",
        )
        c_isolated = Complaint(
            reference_id="CG-2026-2003",
            user_id=self.u1.id,
            title="Single bench broken",
            category="Damaged public infrastructure",
            description="Park bench damaged.",
            latitude=13.20000,
            longitude=80.40000,
            status="Submitted",
            ai_severity="LOW",
        )
        db.session.add_all([c1, c2, c_isolated])
        db.session.commit()
        all_c = Complaint.query.all()

        # Min threshold=2 forms 1 cluster, excludes isolated complaint
        admin_hs = detect_civic_hotspots(all_c, min_complaints=2, include_private=True)
        self.assertEqual(len(admin_hs), 1)
        self.assertEqual(admin_hs[0]["complaint_count"], 2)
        self.assertIn("CG-2026-2001", admin_hs[0]["reference_ids"])

        # Min threshold=3 emits 0 hotspots
        self.assertEqual(len(detect_civic_hotspots(all_c, min_complaints=3)), 0)

        # Public overview strips PII, addresses, exact coords, and user IDs
        overview = build_public_intelligence_overview(all_c, self.depts)
        serialized = json.dumps(overview)
        for pii in ["alpha.secret@example.com", "beta.secret@example.com", "9876500001", "House 42, Private Lane", "13.08271", "CG-2026-2001"]:
            self.assertNotIn(pii, serialized)
        self.assertEqual(overview["hotspots"][0]["approx_latitude"], 13.08)

    def test_department_analytics_timestamps_and_predictive_advisories(self):
        now = datetime.now(timezone.utc)
        c_res = Complaint(
            reference_id="CG-2026-3001",
            user_id=self.u1.id,
            department_id=self.roads_dept.id,
            title="Resolved road patch",
            category="Potholes and damaged roads",
            description="Asphalt repaired cleanly.",
            latitude=13.05,
            longitude=80.25,
            status="Resolved",
            ai_severity="MEDIUM",
            created_at=now - timedelta(hours=30),
            resolved_at=now - timedelta(hours=6),
        )
        c_missing_ts = Complaint(
            reference_id="CG-2026-3002",
            user_id=self.u2.id,
            department_id=self.elec_dept.id,
            title="Dark streetlight",
            category="Broken streetlights",
            description="Lamp out for 4 days.",
            latitude=13.06,
            longitude=80.26,
            status="Submitted",
            ai_severity="HIGH",
            created_at=now - timedelta(hours=96),
        )
        db.session.add_all([c_res, c_missing_ts])
        db.session.flush()
        db.session.add(ComplaintStatusHistory(
            complaint_id=c_res.id,
            old_status="Submitted",
            new_status="Assigned",
            created_at=now - timedelta(hours=26),
        ))
        db.session.commit()

        dept_rows = compute_department_analytics(self.depts, Complaint.query.all())
        roads = next(d for d in dept_rows if d["department_id"] == self.roads_dept.id)
        self.assertEqual(roads["avg_assignment_hours"], 4.0)
        self.assertEqual(roads["avg_resolution_hours"], 24.0)
        self.assertEqual(roads["timing_data_status"], "available")

        # Electrical has NO assignment/resolution timestamps -> MUST be None, NOT 0.0
        elec = next(d for d in dept_rows if d["department_id"] == self.elec_dept.id)
        self.assertIsNone(elec["avg_assignment_hours"])
        self.assertIsNone(elec["avg_resolution_hours"])
        self.assertEqual(elec["timing_data_status"], "insufficient_timestamp_data")
        self.assertEqual(elec["backlog_over_72h"], 1)

        pred = generate_predictive_maintenance(Complaint.query.all(), [])
        self.assertEqual(pred["estimate_type"], "trend_based_advisory")
        self.assertTrue(pred["advisory_only"])

    def test_admin_brief_privacy_bilingual_and_offline_fallback(self):
        c1 = Complaint(
            reference_id="CG-2026-4001",
            user_id=self.u1.id,
            department_id=self.roads_dept.id,
            title="Pothole near hospital",
            category="Potholes and damaged roads",
            description="Deep pothole.",
            latitude=13.07,
            longitude=80.24,
            address="Secret Home 99",
            status="Submitted",
            ai_severity="CRITICAL",
        )
        db.session.add(c1)
        db.session.commit()

        # Verify Ollama receives ZERO PII when called
        with patch("services.intelligence_engine.ollama_chat", return_value=(True, "Advisory brief ready.", None)) as mock_chat:
            res_ok = generate_admin_brief(Complaint.query.all(), self.depts, language="en")
            self.assertTrue(res_ok["ai_powered"])
            self.assertTrue(res_ok["advisory_only"])
            sent_prompt = json.dumps(mock_chat.call_args.kwargs["messages"])
            for pii in ["Citizen Alpha", "alpha.secret@example.com", "9876500001", "Secret Home 99", "CG-2026-4001"]:
                self.assertNotIn(pii, sent_prompt)

        # Verify English and Tamil deterministic fallback when Ollama is offline
        with patch("services.intelligence_engine.ollama_chat", return_value=(False, "Offline", "ollama_connection_error")):
            brief_en = generate_admin_brief(Complaint.query.all(), self.depts, language="en")
            self.assertFalse(brief_en["ai_powered"])
            self.assertTrue(brief_en["advisory_only"])
            self.assertIn("1 total complaints", brief_en["summary"])

            brief_ta = generate_admin_brief(Complaint.query.all(), self.depts, language="ta")
            self.assertFalse(brief_ta["ai_powered"])
            self.assertIn("மொத்த புகார்கள்: 1", brief_ta["summary"])


class IntelligenceApiStage2TestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "intel_stage2.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)

        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path.as_posix()}",
            "UPLOAD_FOLDER": str(self.upload_dir),
            "SECRET_KEY": "stage2-intel-test-secret-key-32-chars",
        })
        self.client = self.app.test_client()

        with self.app.app_context():
            self.admin = User(
                full_name="Chief Admin",
                email="admin@smartcity.gov",
                password_hash=generate_password_hash("AdminPass123!"),
                role="admin",
                is_active=True,
            )
            db.session.add(self.admin)
            db.session.flush()
            db.session.add(CivicPoint(user_id=self.admin.id, total_points=0, monthly_points=0))
            db.session.commit()

        # Register citizen & create two clustered critical/high complaints with private details
        reg = self.client.post("/api/auth/register", json={
            "full_name": "Kavya Secret",
            "email": "kavya.private@example.com",
            "phone": "9988776655",
            "password": "Password123!",
        })
        self.citizen_token = reg.get_json()["token"]
        self.client.post("/api/auth/logout")

        for idx, lat in enumerate([13.08274, 13.08302], start=1):
            res = self.client.post(
                "/api/complaints",
                headers={"Authorization": f"Bearer {self.citizen_token}"},
                data={
                    "title": f"Sparking live wire #{idx}",
                    "category": "Broken streetlights",
                    "description": "Exposed sparking wire near school entrance.",
                    "latitude": str(lat),
                    "longitude": "80.27079",
                    "address": "Private House 77, Secret Colony",
                    "force_submit": "true",
                },
            )
            self.assertEqual(res.status_code, 201)

        adm = self.client.post("/api/auth/admin/login", json={
            "email": "admin@smartcity.gov",
            "password": "AdminPass123!",
        })
        self.admin_token = adm.get_json()["token"]

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.tmp_dir.cleanup()

    def test_intelligence_api_rbac_privacy_and_bilingual_brief(self):
        # 1. Anonymous admin requests -> 401
        self.client.post("/api/auth/logout")
        self.assertEqual(self.client.get("/api/intelligence/admin").status_code, 401)
        self.assertEqual(self.client.post("/api/intelligence/admin-brief", json={"language": "en"}).status_code, 401)

        # 2. Citizen admin requests -> 403
        cit_headers = {"Authorization": f"Bearer {self.citizen_token}"}
        self.assertEqual(self.client.get("/api/intelligence/admin", headers=cit_headers).status_code, 403)
        self.assertEqual(self.client.post("/api/intelligence/admin-brief", headers=cit_headers, json={"language": "en"}).status_code, 403)

        # 3. Public overview -> 200 and strictly PII-free
        pub = self.client.get("/api/intelligence/overview?lang=ta")
        self.assertEqual(pub.status_code, 200)
        pub_json = pub.get_json()
        self.assertTrue(pub_json["advisory_only"])
        self.assertEqual(pub_json["language"], "ta")
        self.assertEqual(pub_json["city_progress"]["total_complaints"], 2)
        pub_raw = json.dumps(pub_json)
        for pii in [
            "Kavya Secret",
            "kavya.private@example.com",
            "9988776655",
            "Private House 77, Secret Colony",
            "13.08274",
            "80.27079",
            "CG-2026-0001",
            '"user_id"',
        ]:
            self.assertNotIn(pii, pub_raw)

        # 4. Admin intelligence endpoint -> 200 with full operational data
        adm_headers = {"Authorization": f"Bearer {self.admin_token}"}
        adm_resp = self.client.get("/api/intelligence/admin", headers=adm_headers)
        self.assertEqual(adm_resp.status_code, 200)
        adm_json = adm_resp.get_json()
        self.assertTrue(adm_json["advisory_only"])
        self.assertEqual(adm_json["summary"]["total_complaints"], 2)
        self.assertGreaterEqual(len(adm_json["emergency_alerts"]), 1)
        self.assertEqual(len(adm_json["hotspots"]), 1)

        # 5. Admin brief offline fallback in English and Tamil -> 200
        with patch("services.intelligence_engine.ollama_chat", return_value=(False, "Offline", "ollama_connection_error")):
            b_en = self.client.post("/api/intelligence/admin-brief", headers=adm_headers, json={"language": "en"})
            self.assertEqual(b_en.status_code, 200)
            b_en_json = b_en.get_json()
            self.assertFalse(b_en_json["ai_powered"])
            self.assertTrue(b_en_json["advisory_only"])
            self.assertEqual(b_en_json["language"], "en")
            self.assertIn("2 total complaints", b_en_json["summary"])

            b_ta = self.client.post("/api/intelligence/admin-brief", headers=adm_headers, json={"language": "ta"})
            self.assertEqual(b_ta.status_code, 200)
            b_ta_json = b_ta.get_json()
            self.assertFalse(b_ta_json["ai_powered"])
            self.assertEqual(b_ta_json["language"], "ta")
            self.assertIn("மொத்த புகார்கள்: 2", b_ta_json["summary"])

        # 6. Admin brief when Ollama IS available -> ai_powered=True, advisory_only=True
        with patch("services.intelligence_engine.ollama_chat", return_value=(True, "1. Prioritize school zone hazards.", None)):
            b_ai = self.client.post("/api/intelligence/admin-brief", headers=adm_headers, json={"language": "en"})
            self.assertEqual(b_ai.status_code, 200)
            b_ai_json = b_ai.get_json()
            self.assertTrue(b_ai_json["ai_powered"])
            self.assertTrue(b_ai_json["advisory_only"])

    def test_empty_database_overview_returns_clean_empty_collections(self):
        with self.app.app_context():
            Complaint.query.delete()
            db.session.commit()
        res = self.client.get("/api/intelligence/overview?lang=en")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["city_progress"]["total_complaints"], 0)
        self.assertEqual(body["city_progress"]["resolution_rate_pct"], 0.0)
        self.assertEqual(body["priority_summary"], [])
        self.assertEqual(body["hotspots"], [])
        self.assertEqual(body["public_safety_advisories"], [])


if __name__ == "__main__":
    unittest.main()
