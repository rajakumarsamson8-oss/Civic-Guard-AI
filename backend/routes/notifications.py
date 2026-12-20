"""Citizen and Administrator Notifications API routes."""

from flask import Blueprint, jsonify
from database import db
from models import Notification
from routes.helpers import get_current_user, login_required

notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@notifications_bp.get("")
@login_required
def list_notifications():
    user = get_current_user()
    rows = (
        Notification.query
        .filter_by(user_id=user.id)
        .order_by(Notification.created_at.desc())
        .limit(30)
        .all()
    )
    unread_count = Notification.query.filter_by(user_id=user.id, is_read=False).count()
    return jsonify({
        "unread_count": unread_count,
        "notifications": [n.to_dict() for n in rows],
    })


@notifications_bp.post("/<int:notif_id>/read")
@login_required
def mark_read(notif_id):
    user = get_current_user()
    notif = db.session.get(Notification, notif_id)
    if not notif or notif.user_id != user.id:
        return jsonify({"error": "Notification not found."}), 404
    notif.is_read = True
    db.session.commit()
    return jsonify({"notification": notif.to_dict()})


@notifications_bp.post("/read-all")
@login_required
def mark_all_read():
    user = get_current_user()
    Notification.query.filter_by(user_id=user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return jsonify({"ok": True})
