"""Phase 8 Stage 3 tests: Context-aware Chatbot, Privacy/RBAC, Bilingual Fallback, and Leaderboard."""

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
from models import CivicPoint, User  # noqa: E402


class Phase8Stage3TestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "phase8_s3.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)

        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path.as_posix()}",
            "UPLOAD_FOLDER": str(self.upload_dir),
            "SECRET_KEY": "phase8-stage3-secret-key-32-chars",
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
            db.session.add(CivicPoint(user_id=admin.id, total_points=999, monthly_points=999))
            db.session.commit()

        # Citizen A
        r1 = self.client.post("/api/auth/register", json={
            "full_name": "Selvi K",
            "email": "selvi.private@example.com",
            "phone": "9111122222",
            "password": "Password123!",
        })
        self.tok_a = r1.get_json()["token"]
        self.client.post("/api/auth/logout")

        # Citizen B
        r2 = self.client.post("/api/auth/register", json={
            "full_name": "Bala M",
            "email": "bala.private@example.com",
            "phone": "9333344444",
            "password": "Password123!",
        })
        self.tok_b = r2.get_json()["token"]
        self.client.post("/api/auth/logout")

        # Citizen A submits a complaint
        c_res = self.client.post(
            "/api/complaints",
            headers={"Authorization": f"Bearer {self.tok_a}"},
            data={
                "title": "Sparking transformer pole",
                "category": "Broken streetlights",
                "description": "Live wire sparking dangerously near bus stand.",
                "latitude": "13.0827",
                "longitude": "80.2707",
                "address": "House 55, Private Street",
            },
        )
        self.assertEqual(c_res.status_code, 201)
        self.ref_a = c_res.get_json()["complaint"]["reference_id"]

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.tmp_dir.cleanup()

    def test_chatbot_multiturn_grounding_privacy_and_bilingual_fallback(self):
        # Input validation
        self.assertEqual(self.client.post("/api/chatbot/message", json={"message": "   "}).status_code, 400)
        self.assertEqual(self.client.post("/api/chatbot/message", json={"message": "x" * 1005}).status_code, 400)

        # Anonymous user asking about Citizen A's ref ID must NOT get status
        with patch("routes.chatbot.ollama_chat", return_value=(False, "Offline", "ollama_connection_error")):
            anon_res = self.client.post("/api/chatbot/message", json={"message": f"Status of {self.ref_a}?", "language": "en"})
            self.assertEqual(anon_res.status_code, 200)
            anon_json = anon_res.get_json()
            self.assertFalse(anon_json["ai_powered"])
            self.assertEqual(anon_json["model"], "rule-fallback")
            self.assertIn("sign in", anon_json["reply"].lower())
            self.assertNotIn("Sparking transformer pole", anon_json["reply"])

        # Citizen B asking about Citizen A's ref ID must NOT see private details
        with patch("routes.chatbot.ollama_chat", return_value=(False, "Offline", "ollama_connection_error")):
            b_res = self.client.post(
                "/api/chatbot/message",
                headers={"Authorization": f"Bearer {self.tok_b}"},
                json={"message": f"What is {self.ref_a}?", "language": "ta"},
            )
            self.assertEqual(b_res.status_code, 200)
            b_json = b_res.get_json()
            self.assertFalse(b_json["ai_powered"])
            self.assertNotIn("Sparking transformer pole", b_json["reply"])
            self.assertIn("உள்நுழையவும்", b_json["reply"])

        # Citizen A asking about own complaint offline sees verified status
        with patch("routes.chatbot.ollama_chat", return_value=(False, "Offline", "ollama_connection_error")):
            a_own = self.client.post(
                "/api/chatbot/message",
                headers={"Authorization": f"Bearer {self.tok_a}"},
                json={"message": f"Check {self.ref_a}", "language": "en"},
            )
            self.assertEqual(a_own.status_code, 200)
            self.assertIn(self.ref_a, a_own.get_json()["reply"])
            self.assertIn("CRITICAL", a_own.get_json()["reply"])

            # Tamil city statistics & safety fallback
            ta_stat = self.client.post(
                "/api/chatbot/message",
                headers={"Authorization": f"Bearer {self.tok_a}"},
                json={"message": "நகர புகார் புள்ளிவிவரங்கள்", "language": "ta"},
            )
            self.assertEqual(ta_stat.status_code, 200)
            self.assertIn("மொத்த புகார்கள்: 1", ta_stat.get_json()["reply"])

            # Tamil script input must stay Tamil even if UI toggle passed language='en'
            ta_auto = self.client.post(
                "/api/chatbot/message",
                headers={"Authorization": f"Bearer {self.tok_a}"},
                json={"message": "சாலை குழி புகார் தீவிரம் என்ன?", "language": "en"},
            )
            self.assertEqual(ta_auto.status_code, 200)
            self.assertEqual(ta_auto.get_json()["language"], "ta")
            self.assertIn("CRITICAL", ta_auto.get_json()["reply"])
            self.assertIn("தீவிர", ta_auto.get_json()["reply"])

        # Multi-turn context passed to Ollama on Citizen A's subsequent turn
        with patch("routes.chatbot.ollama_chat", return_value=(True, "Follow-up answered.", None)) as mock_chat:
            turn2 = self.client.post(
                "/api/chatbot/message",
                headers={"Authorization": f"Bearer {self.tok_a}"},
                json={"message": "How do I earn points for it?", "language": "en"},
            )
            self.assertEqual(turn2.status_code, 200)
            t2_json = turn2.get_json()
            self.assertTrue(t2_json["ai_powered"])
            sent_messages = mock_chat.call_args.kwargs["messages"]
            # Must contain system prompt (grounded in Public City Stats) + prior user/bot turns + new user turn
            self.assertEqual(sent_messages[0]["role"], "system")
            self.assertIn("Public City Stats: Total=1", sent_messages[0]["content"])
            self.assertGreaterEqual(len(sent_messages), 4)
            self.assertEqual(sent_messages[-1]["content"], "How do I earn points for it?")

    def test_leaderboard_ranks_contributions_and_privacy(self):
        # Public leaderboard must exclude admins and omit PII (email, phone, user_id)
        pub_lb = self.client.get("/api/leaderboard/data").get_json()
        self.assertEqual(len(pub_lb["leaderboard"]), 2)
        self.assertEqual(pub_lb["leaderboard"][0]["rank"], 1)
        self.assertEqual(pub_lb["leaderboard"][0]["full_name"], "Selvi K")
        self.assertEqual(pub_lb["leaderboard"][0]["total_points"], 10)
        self.assertEqual(pub_lb["leaderboard"][0]["valid_reports"], 1)
        raw_lb = json.dumps(pub_lb["leaderboard"])
        for forbidden in ["Chief Admin", "selvi.private@example.com", "9111122222", '"user_id"']:
            self.assertNotIn(forbidden, raw_lb)

        # Signed-in Citizen A sees own rank, contributions, next milestone, and rules
        a_lb = self.client.get(
            "/api/leaderboard/data",
            headers={"Authorization": f"Bearer {self.tok_a}"},
        ).get_json()
        self.assertEqual(a_lb["my_points"], 10)
        self.assertEqual(a_lb["my_rank"], 1)
        self.assertEqual(a_lb["my_contributions"]["valid_reports"], 1)
        self.assertEqual(a_lb["next_milestone"]["badge"], "Civic Champion")
        self.assertEqual(a_lb["next_milestone"]["points_remaining"], 40)
        self.assertEqual(len(a_lb["points_rules"]), 3)


if __name__ == "__main__":
    unittest.main()
