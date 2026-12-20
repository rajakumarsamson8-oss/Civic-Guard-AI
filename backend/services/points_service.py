"""Civic Points gamification service with strict anti-fraud duplicate-award prevention."""

from sqlalchemy.exc import IntegrityError
from database import db
from models import CivicPoint, Complaint, ComplaintVerification, PointTransaction

POINTS_RULES = {
    "valid_complaint": (10, "Valid civic complaint submitted"),
    "verified_issue": (20, "Reported civic issue verified as resolved"),
    "citizen_verification": (5, "Helpful before-and-after repair verification"),
}


def award_points(user_id, action_type, complaint_id, custom_reason=None, commit=True):
    """Award civic points idempotently within a DB transaction; prevents duplicate awards and spam rewards."""
    if action_type not in POINTS_RULES:
        return 0

    if complaint_id is not None:
        complaint = db.session.get(Complaint, complaint_id)
        if not complaint or complaint.is_duplicate or complaint.status == "Rejected":
            return 0
        if action_type in ("valid_complaint", "verified_issue") and complaint.user_id != user_id:
            return 0

    existing = PointTransaction.query.filter_by(
        user_id=user_id, action_type=action_type, complaint_id=complaint_id
    ).first()
    if existing:
        return 0

    pts, default_reason = POINTS_RULES[action_type]
    tx = PointTransaction(
        user_id=user_id,
        complaint_id=complaint_id,
        action_type=action_type,
        points=pts,
        reason=custom_reason or default_reason,
    )

    try:
        with db.session.begin_nested():
            db.session.add(tx)
            summary = CivicPoint.query.filter_by(user_id=user_id).first()
            if not summary:
                summary = CivicPoint(user_id=user_id, total_points=0, monthly_points=0)
                db.session.add(summary)
            summary.total_points += pts
            summary.monthly_points += pts
            db.session.flush()
        if commit:
            db.session.commit()
        return pts
    except IntegrityError:
        if commit:
            db.session.rollback()
        return 0


def compute_user_badges(user_id, total_points):
    """Derive achievement badges from verified participation metrics."""
    badges = []
    valid_reports = Complaint.query.filter(
        Complaint.user_id == user_id,
        Complaint.is_duplicate.is_(False),
        Complaint.status != "Rejected",
    ).count()
    verifications = ComplaintVerification.query.filter_by(verifier_id=user_id).count()

    if valid_reports >= 1:
        badges.append("First Reporter")
    if valid_reports >= 5:
        badges.append("Neighborhood Watcher")
    if verifications >= 1:
        badges.append("Eagle-Eyed Verifier")
    if total_points >= 50:
        badges.append("Civic Champion")
    if total_points >= 150:
        badges.append("Smart City Hero")
    if not badges:
        badges.append("New Citizen")
    return badges
