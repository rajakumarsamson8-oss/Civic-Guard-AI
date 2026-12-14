"""Authentication and user preferences API routes."""

import re
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from database import db
from models import CivicPoint, User
from routes.helpers import get_current_user, login_required
from translations import msg

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip() or None
    password = data.get("password") or ""
    lang = data.get("preferred_language") or session.get("lang", "en")

    if len(full_name) < 2 or len(full_name) > 120:
        return jsonify({"error": "Full name must be between 2 and 120 characters."}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters long."}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": msg("email_exists", lang)}), 409

    user = User(
        full_name=full_name,
        email=email,
        phone=phone,
        password_hash=generate_password_hash(password),
        role="citizen",
        preferred_language=lang if lang in ("en", "ta") else "en",
        preferred_theme="dark",
    )
    db.session.add(user)
    db.session.flush()
    db.session.add(CivicPoint(user_id=user.id, total_points=0, monthly_points=0))
    db.session.commit()

    session["user_id"] = user.id
    session["lang"] = user.preferred_language
    return jsonify({"user": user.to_dict()}), 201


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    lang = session.get("lang", "en")

    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({"error": msg("invalid_credentials", lang)}), 401

    session["user_id"] = user.id
    session["lang"] = user.preferred_language
    return jsonify({"user": user.to_dict()})


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@auth_bp.get("/me")
def me():
    user = get_current_user()
    if not user:
        return jsonify({"authenticated": False, "user": None})
    return jsonify({"authenticated": True, "user": user.to_dict()})


@auth_bp.post("/preferences")
@login_required
def update_preferences():
    user = get_current_user()
    data = request.get_json(silent=True) or {}

    if "full_name" in data and len((data["full_name"] or "").strip()) >= 2:
        user.full_name = data["full_name"].strip()[:120]
    if "phone" in data:
        user.phone = (data["phone"] or "").strip()[:32] or None
    if data.get("preferred_language") in ("en", "ta"):
        user.preferred_language = data["preferred_language"]
        session["lang"] = user.preferred_language
    if data.get("preferred_theme") in ("dark", "light"):
        user.preferred_theme = data["preferred_theme"]

    db.session.commit()
    return jsonify({"user": user.to_dict()})
