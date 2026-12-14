"""Civic Points and Monthly Leaderboard API routes."""

from flask import Blueprint, jsonify
from models import CivicPoint, PointTransaction, User
from routes.helpers import get_current_user
from services.points_service import compute_user_badges

leaderboard_bp = Blueprint("leaderboard", __name__, url_prefix="/api/leaderboard")


@leaderboard_bp.get("/data")
def leaderboard_data():
    user = get_current_user()
    top_rows = (
        CivicPoint.query
        .join(User, CivicPoint.user_id == User.id)
        .filter(User.role == "citizen")
        .order_by(CivicPoint.monthly_points.desc(), CivicPoint.total_points.desc())
        .limit(20)
        .all()
    )

    leaderboard = []
    for cp in top_rows:
        leaderboard.append({
            "user_id": cp.user_id,
            "full_name": cp.user.full_name,
            "monthly_points": cp.monthly_points,
            "total_points": cp.total_points,
            "badges": compute_user_badges(cp.user_id, cp.total_points),
        })

    my_points = user.civic_points if user else 0
    my_badges = compute_user_badges(user.id, my_points) if user else []
    transactions = []
    if user:
        txs = (
            PointTransaction.query
            .filter_by(user_id=user.id)
            .order_by(PointTransaction.created_at.desc())
            .limit(25)
            .all()
        )
        transactions = [t.to_dict() for t in txs]

    return jsonify({
        "my_points": my_points,
        "my_badges": my_badges,
        "leaderboard": leaderboard,
        "transactions": transactions,
    })
