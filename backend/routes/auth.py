"""Two-way authentication (Citizen & Administrator) and admin user management API routes."""

import re
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from database import db
from models import AdminAction, CivicPoint, User
from routes.helpers import admin_required, create_access_token, get_current_user, login_required
from translations import msg

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@auth_bp.post("/register")
def register():
    """Public citizen registration only. Never allows role='admin'."""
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
        is_active=True,
    )
    db.session.add(user)
    db.session.flush()
    db.session.add(CivicPoint(user_id=user.id, total_points=0, monthly_points=0))
    db.session.commit()

    session["user_id"] = user.id
    session["lang"] = user.preferred_language
    token = create_access_token(user)
    return jsonify({"user": user.to_dict(), "token": token}), 201


def _authenticate_user(expected_role: str | None = None):
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    lang = session.get("lang", "en")

    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, password):
        return None, (jsonify({"error": msg("invalid_credentials", lang)}), 401)
    if user.is_active is False:
        return None, (jsonify({"error": msg("account_disabled", lang)}), 403)
    if expected_role and user.role != expected_role:
        if expected_role == "admin":
            return None, (jsonify({"error": "This portal is restricted to authorized municipal administrators."}), 403)
        return None, (jsonify({"error": "Administrators must sign in through the Administrator Portal."}), 403)

    session["user_id"] = user.id
    session["lang"] = user.preferred_language
    token = create_access_token(user)
    return {"user": user.to_dict(), "token": token}, None


@auth_bp.post("/login")
def login():
    """Citizen sign-in (also accepts legacy login unless portal='citizen' enforced)."""
    data = request.get_json(silent=True) or {}
    portal = (data.get("portal") or "").strip().lower()
    expected = "citizen" if portal == "citizen" else ("admin" if portal == "admin" else None)
    payload, err = _authenticate_user(expected_role=expected)
    if err:
        return err
    return jsonify(payload)


@auth_bp.post("/admin/login")
def admin_login():
    """Dedicated administrator authentication endpoint."""
    payload, err = _authenticate_user(expected_role="admin")
    if err:
        return err
    return jsonify(payload)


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


@auth_bp.get("/admin/users")
@admin_required
def list_users():
    """Authorized administrator endpoint to inspect user accounts."""
    users = User.query.order_by(User.created_at.desc()).all()
    return jsonify({"users": [u.to_dict() for u in users]})


@auth_bp.post("/admin/users")
@admin_required
def create_authorized_user():
    """Only an existing administrator may create or approve another administrator account."""
    actor = get_current_user()
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip() or None
    password = data.get("password") or ""
    role = (data.get("role") or "admin").strip().lower()

    if role not in ("admin", "citizen"):
        return jsonify({"error": "Role must be 'admin' or 'citizen'."}), 400
    if len(full_name) < 2 or len(full_name) > 120:
        return jsonify({"error": "Full name must be between 2 and 120 characters."}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters long."}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "An account with this email already exists."}), 409

    user = User(
        full_name=full_name,
        email=email,
        phone=phone,
        password_hash=generate_password_hash(password),
        role=role,
        preferred_language="en",
        preferred_theme="dark",
        is_active=True,
        created_by_admin_id=actor.id,
    )
    db.session.add(user)
    db.session.flush()
    db.session.add(CivicPoint(user_id=user.id, total_points=0, monthly_points=0))
    db.session.add(
        AdminAction(
            admin_id=actor.id,
            target_user_id=user.id,
            action_type="create_user",
            details=f"Created {role} account for {email}",
        )
    )
    db.session.commit()
    return jsonify({"user": user.to_dict()}), 201


@auth_bp.patch("/admin/users/<int:user_id>")
@admin_required
def update_user_role_or_status(user_id):
    """Promote/demote or activate/deactivate users safely."""
    actor = get_current_user()
    target = db.session.get(User, user_id)
    if not target:
        return jsonify({"error": "User not found."}), 404

    data = request.get_json(silent=True) or {}
    if target.id == actor.id and (data.get("is_active") is False or data.get("role") == "citizen"):
        return jsonify({"error": "You cannot deactivate or demote your own active admin account."}), 400

    changes = []
    if data.get("role") in ("admin", "citizen") and data["role"] != target.role:
        changes.append(f"role {target.role}->{data['role']}")
        target.role = data["role"]
    if isinstance(data.get("is_active"), bool) and data["is_active"] != target.is_active:
        changes.append(f"is_active {target.is_active}->{data['is_active']}")
        target.is_active = data["is_active"]

    if changes:
        db.session.add(
            AdminAction(
                admin_id=actor.id,
                target_user_id=target.id,
                action_type="update_user",
                details=", ".join(changes),
            )
        )
    db.session.commit()
    return jsonify({"user": target.to_dict()})
