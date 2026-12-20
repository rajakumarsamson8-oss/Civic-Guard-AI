"""Phase 9 Stage 1 tests: Production config validation, WSGI entry point, health check, and deployment manifests."""

import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402
import config as config_mod  # noqa: E402
from app import create_app  # noqa: E402
from database import db  # noqa: E402


class DeploymentPhase9Stage1TestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "phase9_stage1.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.created_apps = []

    def tearDown(self):
        for app in self.created_apps:
            with app.app_context():
                db.session.remove()
                db.engine.dispose()
        self.tmp_dir.cleanup()

    def test_production_config_validation_blocks_insecure_defaults(self):
        # 1. Development allows default dev secret
        config_mod.validate_production_config({
            "FLASK_ENV": "development",
            "SECRET_KEY": config_mod.DEV_FALLBACK_SECRET,
            "CORS_ORIGINS": ["http://localhost:5173"],
        })

        # 2. Production blocks default or short SECRET_KEY
        with self.assertRaises(RuntimeError):
            config_mod.validate_production_config({
                "FLASK_ENV": "production",
                "SECRET_KEY": config_mod.DEV_FALLBACK_SECRET,
                "CORS_ORIGINS": ["https://civicguard.vercel.app"],
            })

        with self.assertRaises(RuntimeError):
            config_mod.validate_production_config({
                "FLASK_ENV": "production",
                "SECRET_KEY": "too-short-key",
                "CORS_ORIGINS": ["https://civicguard.vercel.app"],
            })

        # 3. Production blocks wildcard '*' or empty CORS_ORIGINS
        strong_key = "a-very-strong-production-secret-key-at-least-32-chars"
        with self.assertRaises(RuntimeError):
            config_mod.validate_production_config({
                "FLASK_ENV": "production",
                "SECRET_KEY": strong_key,
                "CORS_ORIGINS": ["*"],
            })

        # 4. Production blocks weak bootstrap admin password when email is set
        with patch.dict(
            os.environ,
            {"BOOTSTRAP_ADMIN_EMAIL": "admin@example.com", "BOOTSTRAP_ADMIN_PASSWORD": "123"},
            clear=False,
        ):
            with self.assertRaises(RuntimeError):
                config_mod.validate_production_config({
                    "FLASK_ENV": "production",
                    "SECRET_KEY": strong_key,
                    "CORS_ORIGINS": ["https://civicguard.vercel.app"],
                })

        # 5. Valid production configuration passes
        config_mod.validate_production_config({
            "FLASK_ENV": "production",
            "SECRET_KEY": strong_key,
            "CORS_ORIGINS": ["https://civicguard.vercel.app"],
        })

    def test_production_cookie_defaults_and_proxy_fix(self):
        strong_key = "prod-strong-secret-key-verified-phase9-stage1-001"
        with patch.dict(
            os.environ,
            {
                "FLASK_ENV": "production",
                "SECRET_KEY": strong_key,
                "SESSION_COOKIE_SECURE": "",
                "SESSION_COOKIE_SAMESITE": "",
            },
            clear=False,
        ):
            reloaded = importlib.reload(config_mod)
            try:
                self.assertTrue(reloaded.Config.SESSION_COOKIE_SECURE)
                self.assertEqual(reloaded.Config.SESSION_COOKIE_SAMESITE, "None")
                self.assertTrue(reloaded.Config.ENABLE_PROXY_FIX)
            finally:
                # Restore dev defaults after check
                os.environ["FLASK_ENV"] = "development"
                os.environ.pop("SECRET_KEY", None)
                importlib.reload(config_mod)

        # Verify create_app applies ProxyFix and enforces fail-closed startup in production
        with self.assertRaises(RuntimeError):
            create_app({
                "FLASK_ENV": "production",
                "TESTING": False,
                "SECRET_KEY": config_mod.DEV_FALLBACK_SECRET,
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path.as_posix()}",
                "UPLOAD_FOLDER": str(self.upload_dir),
                "CORS_ORIGINS": ["https://civicguard.vercel.app"],
            })

        prod_app = create_app({
            "FLASK_ENV": "production",
            "TESTING": False,
            "ENABLE_PROXY_FIX": True,
            "SECRET_KEY": strong_key,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{self.db_path.as_posix()}",
            "UPLOAD_FOLDER": str(self.upload_dir),
            "CORS_ORIGINS": ["https://civicguard.vercel.app"],
            "AI_PROVIDER_MODE": "disabled",
        })
        self.created_apps.append(prod_app)
        self.assertIsInstance(prod_app.wsgi_app, ProxyFix)

        client = prod_app.test_client()
        health = client.get("/api/health", headers={"Origin": "https://civicguard.vercel.app"})
        self.assertEqual(health.status_code, 200)
        payload = health.get_json()
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["db_ready"])
        self.assertEqual(payload["environment"], "production")
        self.assertEqual(payload["ai_provider_mode"], "disabled")
        self.assertNotIn("DATABASE_URL", json.dumps(payload))
        self.assertEqual(health.headers.get("Access-Control-Allow-Origin"), "https://civicguard.vercel.app")

    def test_wsgi_module_boots_application_cleanly(self):
        with patch.dict(
            os.environ,
            {
                "FLASK_ENV": "development",
                "DATABASE_URL": f"sqlite:///{self.db_path.as_posix()}",
                "UPLOAD_FOLDER": str(self.upload_dir),
                "AI_PROVIDER_MODE": "disabled",
            },
            clear=False,
        ):
            import app as app_mod
            importlib.reload(config_mod)
            importlib.reload(app_mod)
            if "wsgi" in sys.modules:
                wsgi_mod = importlib.reload(sys.modules["wsgi"])
            else:
                import wsgi as wsgi_mod
            self.created_apps.append(wsgi_mod.app)
            self.assertIn(self.db_path.name, wsgi_mod.app.config["SQLALCHEMY_DATABASE_URI"])
            self.assertIs(wsgi_mod.application, wsgi_mod.app)
            resp = wsgi_mod.app.test_client().get("/api/health")
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(resp.get_json()["db_ready"])

    def test_deployment_manifests_exist_and_contain_no_secrets(self):
        vercel_path = PROJECT_ROOT / "frontend" / "vercel.json"
        self.assertTrue(vercel_path.exists())
        vercel_cfg = json.loads(vercel_path.read_text(encoding="utf-8"))
        self.assertEqual(vercel_cfg["outputDirectory"], "dist")
        self.assertTrue(
            any(r.get("destination") == "/index.html" for r in vercel_cfg.get("rewrites", []))
        )

        fe_env = (PROJECT_ROOT / "frontend" / ".env.example").read_text(encoding="utf-8")
        self.assertIn("VITE_API_URL=", fe_env)

        procfile = (PROJECT_ROOT / "backend" / "Procfile").read_text(encoding="utf-8")
        self.assertIn("gunicorn wsgi:app", procfile)

        render_yaml = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
        self.assertIn("plan: free", render_yaml)
        self.assertIn("healthCheckPath: /api/health", render_yaml)
        self.assertIn("wsgi:app", render_yaml)
        self.assertNotIn("postgresql+psycopg://", render_yaml)


if __name__ == "__main__":
    unittest.main()
