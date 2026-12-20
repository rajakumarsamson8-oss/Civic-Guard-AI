"""Civic Points, Reward History, Contribution Stats, and Leaderboard API routes."""

from flask import Blueprint, jsonify
from models import CivicPoint, Complaint, ComplaintVerification, PointTransaction, User
from routes.helpers import get_current_user
from services.points_service import POINTS_RULES, compute_user_badges

leaderboard_bp = Blueprint("leaderboard", __name__, url_prefix="/api/leaderboard")

BADGE_MILESTONES = [
    ("Civic Champion", 50),
    ("Smart City Hero", 150),
]


@leaderboard_bp.get("/data")
def leaderboard_data():
    user = get_current_user()
    ranked_rows = (
        CivicPoint.query
        .join(User, CivicPoint.user_id == User.id)
        .filter(User.role == "citizen", User.is_active.is_(True))
        .order_by(CivicPoint.monthly_points.desc(), CivicPoint.total_points.desc(), CivicPoint.user_id.asc())
        .all()
    )

    leaderboard = []
    my_rank = None
    for idx, cp in enumerate(ranked_rows, start=1):
        if user and cp.user_id == user.id:
            my_rank = idx
        if idx <= 20:
            valid_reports = Complaint.query.filter(
                Complaint.user_id == cp.user_id,
                Complaint.is_duplicate.is_(False),
                Complaint.status != "Rejected",
            ).count()
            # Public leaderboard omits emails, phones, addresses, and raw user IDs
            leaderboard.append({
                "rank": idx,
                "full_name": cp.user.full_name,
                "monthly_points": cp.monthly_points,
                "total_points": cp.total_points,
                "valid_reports": valid_reports,
                "badges": compute_user_badges(cp.user_id, cp.total_points),
            })

    my_points = user.civic_points if user else 0
    my_badges = compute_user_badges(user.id, my_points) if user else []
    transactions = []
    my_contributions = None
    if user:
        txs = (
            PointTransaction.query
            .filter_by(user_id=user.id)
            .order_by(PointTransaction.created_at.desc())
            .limit(25)
            .all()
        )
        transactions = [t.to_dict() for t in txs]
        my_contributions = {
            "total_complaints": Complaint.query.filter_by(user_id=user.id).count(),
            "valid_reports": Complaint.query.filter(
                Complaint.user_id == user.id,
                Complaint.is_duplicate.is_(False),
                Complaint.status != "Rejected",
            ).count(),
            "resolved_complaints": Complaint.query.filter_by(user_id=user.id, status="Resolved").count(),
            "verifications_submitted": ComplaintVerification.query.filter_by(verifier_id=user.id).count(),
        }

    next_milestone = None
    for badge_name, target_pts in BADGE_MILESTONES:
        if my_points < target_pts:
            next_milestone = {
                "badge": badge_name,
                "target_points": target_pts,
                "points_remaining": target_pts - my_points,
            }
            break

    return jsonify({
        "my_points": my_points,
        "my_rank": my_rank,
        "my_badges": my_badges,
        "my_contributions": my_contributions,
        "next_milestone": next_milestone,
        "points_rules": [
            {"action_type": k, "points": v[0], "description": v[1]}
            for k, v in POINTS_RULES.items()
        ],
        "leaderboard": leaderboard,
        "transactions": transactions,
    })
