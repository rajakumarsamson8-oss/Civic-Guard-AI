"""CIVIC GUARD AI — Main Flask Application Entry Point."""

import json
import os
from dotenv import load_dotenv
from flask import Flask, abort, redirect, render_template, send_from_directory, session, url_for
from database import db, init_db
from routes.admin import admin_bp
from routes.analysis import analysis_bp
from routes.auth import auth_bp
from routes.chatbot import chatbot_bp
from routes.complaints import complaints_bp
from routes.helpers import get_current_user
from routes.leaderboard import leaderboard_bp

load_dotenv()

def create_app(test_config=None):
    app = Flask(__name__, template_folder="templates", static_folder="static")

    base_dir = os.path.abspath(os.path.dirname(__file__))
    # Vercel's project directory is read-only. Use /tmp for temporary runtime files.
    runtime_dir = "/tmp/civic-guard-ai" if os.environ.get("VERCEL") == "1" else base_dir
    upload_dir = os.path.join(runtime_dir, "uploads")
    os.makedirs(upload_dir, exist_ok=True)

    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or os.urandom(32).hex()
    default_db_path = os.path.join(runtime_dir, "civic_guard.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL") or f"sqlite:///{default_db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["UPLOAD_FOLDER"] = upload_dir
    app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("MAX_UPLOAD_MB", "8")) * 1024 * 1024
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    init_db(app)

    # Register API blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(complaints_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(chatbot_bp)
    app.register_blueprint(leaderboard_bp)
    app.register_blueprint(admin_bp)

    @app.context_processor
    def inject_globals():
        user = get_current_user()
        user_payload = {
            "authenticated": bool(user),
            "id": user.id if user else None,
            "role": user.role if user else None,
            "full_name": user.full_name if user else None,
        }
        return {
            "current_user": user,
            "current_user_json": json.dumps(user_payload),
            "initial_lang": user.preferred_language if user else session.get("lang", "en"),
            "initial_theme": user.preferred_theme if user else "dark",
            "google_maps_api_key": (os.environ.get("GOOGLE_MAPS_API_KEY") or "").strip(),
        }

    # Securely serve uploaded complaint photos
    @app.get("/uploads/<path:filename>")
    def serve_upload(filename):
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

    # Page Routes (10 Core Pages + Auth)
    @app.get("/")
    def page_home():
        return render_template("index.html", active_page="home")

    @app.get("/login")
    def page_login():
        return render_template("login.html", active_page="login")

    @app.get("/register")
    def page_register():
        return render_template("register.html", active_page="register")

    @app.get("/report")
    def page_report():
        return render_template("report.html", active_page="report")

    @app.get("/ai-detection")
    def page_ai_detection():
        return render_template("ai_detection.html", active_page="ai_detection")

    @app.get("/map")
    def page_map():
        return render_template("map.html", active_page="map")

    @app.get("/chatbot")
    def page_chatbot():
        return render_template("chatbot.html", active_page="chatbot")

    @app.get("/reports")
    def page_reports():
        return render_template("reports.html", active_page="reports")

    @app.get("/verification")
    def page_verification():
        return render_template("verification.html", active_page="verification")

    @app.get("/leaderboard")
    def page_leaderboard():
        return render_template("leaderboard.html", active_page="leaderboard")

    @app.get("/profile")
    def page_profile():
        return render_template("profile.html", active_page="profile")

    @app.get("/admin")
    def page_admin():
        user = get_current_user()
        if not user:
            return redirect(url_for("page_login"))
        if user.role != "admin":
            abort(403)
        return render_template("admin.html", active_page="admin")

    return app


# Vercel requires a top-level Flask application instance.
app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
