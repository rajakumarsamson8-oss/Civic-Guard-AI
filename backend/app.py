"""CIVIC GUARD AI — Decoupled Python Flask REST API Entry Point."""

import os
import sys

# Ensure backend directory is importable regardless of working directory
BACKEND_DIR = os.path.abspath(os.path.dirname(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config, validate_production_config
from database import db, init_db
from routes.admin import admin_bp
from routes.analysis import analysis_bp
from routes.auth import auth_bp
from routes.chatbot import chatbot_bp
from routes.complaints import complaints_bp
from routes.intelligence import intelligence_bp
from routes.leaderboard import leaderboard_bp
from routes.notifications import notifications_bp
from services.media_storage import get_media_storage_status
from services.ollama_client import get_active_models, get_ollama_config, resolve_ai_provider


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)
        app.config["_EXPLICIT_TEST_OVERRIDES"] = set(test_config.keys())

    validate_production_config(app.config)

    if app.config.get("ENABLE_PROXY_FIX"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    cors_origins = app.config.get("CORS_ORIGINS", ["*"])
    CORS(
        app,
        resources={
            r"/api/*": {"origins": cors_origins},
            r"/uploads/*": {"origins": cors_origins},
        },
        supports_credentials=True,
    )

    db.init_app(app)
    init_db(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(complaints_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(chatbot_bp)
    app.register_blueprint(leaderboard_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(intelligence_bp)

    @app.get("/api/health")
    def health():
        db_ready = True
        try:
            db.session.execute(text("SELECT 1"))
        except Exception:
            db_ready = False

        cfg = get_ollama_config()
        explicit = app.config.get("_EXPLICIT_TEST_OVERRIDES", set())
        if "AI_PROVIDER_MODE" in explicit:
            cfg["provider_mode"] = str(app.config["AI_PROVIDER_MODE"]).strip().lower()
        if "FLASK_ENV" in explicit:
            cfg["flask_env"] = str(app.config["FLASK_ENV"]).strip().lower()
        provider_info = resolve_ai_provider(cfg)
        vision_model, chat_model = get_active_models(cfg, provider_info)

        status_code = 200 if db_ready else 503
        return jsonify({
            "status": "ok" if db_ready else "degraded",
            "service": "civic-guard-ai-api",
            "environment": app.config.get("FLASK_ENV", "development"),
            "db_ready": db_ready,
            "media_storage": get_media_storage_status()["resolved_backend"],
            "ai_provider_mode": cfg["provider_mode"],
            "ai_provider": provider_info.get("resolved_provider"),
            "vision_model": vision_model,
            "chat_model": chat_model,
        }), status_code

    @app.get("/uploads/<path:filename>")
    def serve_upload(filename):
        resp = send_from_directory(app.config["UPLOAD_FOLDER"], filename)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    return app


if __name__ == "__main__":
    application = create_app()
    port = int(os.environ.get("PORT", "5000"))
    application.run(
        host=os.environ.get("FLASK_HOST", "127.0.0.1"),
        port=port,
        debug=os.environ.get("FLASK_ENV", "development") == "development",
    )
