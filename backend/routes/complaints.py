"""Citizen complaint reporting, timeline, duplicate checks, map telemetry, and verification."""

from datetime import datetime, timezone
import json
from flask import Blueprint, jsonify, request
from database import db
from models import (
    AIAnalysisResult,
    Complaint,
    ComplaintImage,
    ComplaintStatusHistory,
    ComplaintVerification,
    Department,
    Notification,
)
from routes.helpers import get_current_user, login_required, save_uploaded_image
from services.duplicate_detection import find_possible_duplicates
from services.image_detection import recommend_department
from services.location_service import haversine_meters
from services.points_service import award_points
from services.severity_analysis import analyze_severity
from translations import msg, normalize_submitted_category

complaints_bp = Blueprint("complaints", __name__, url_prefix="/api/complaints")


def _generate_reference_id():
    year = datetime.now(timezone.utc).year
    count = Complaint.query.count() + 1
    while True:
        ref = f"CG-{year}-{count:04d}"
        if not Complaint.query.filter_by(reference_id=ref).first():
            return ref
        count += 1


@complaints_bp.get("/summary")
def summary():
    user = get_current_user()
    total = Complaint.query.count()
    pending = Complaint.query.filter(Complaint.status.in_(["Pending", "Submitted", "Under Review"])).count()
    in_progress = Complaint.query.filter(Complaint.status.in_(["Assigned", "In Progress", "Reopened", "Pending Verification"])).count()
    resolved = Complaint.query.filter_by(status="Resolved").count()
    recent = Complaint.query.order_by(Complaint.created_at.desc()).limit(6).all()

    my_stats = None
    if user:
        my_rows = Complaint.query.filter_by(user_id=user.id).all()
        my_stats = {
            "total": len(my_rows),
            "pending": sum(1 for c in my_rows if c.status in ("Pending", "Submitted", "Under Review", "Assigned", "In Progress", "Pending Verification", "Reopened")),
            "resolved": sum(1 for c in my_rows if c.status == "Resolved"),
            "civic_points": user.civic_points,
        }

    return jsonify({
        "stats": {
            "total": total,
            "pending": pending,
            "in_progress": in_progress,
            "resolved": resolved,
        },
        "my_stats": my_stats,
        "user_points": user.civic_points if user else 0,
        "recent": [c.to_dict(include_citizen=False) for c in recent],
    })


@complaints_bp.get("/map-data")
def map_data():
    category = (request.args.get("category") or "").strip()
    status = (request.args.get("status") or "").strip()
    severity = (request.args.get("severity") or "").strip().upper()
    query_text = (request.args.get("q") or "").strip().lower()

    q = Complaint.query
    if category:
        norm = normalize_submitted_category(category) or category
        q = q.filter(Complaint.category == norm)
    if status:
        q = q.filter(Complaint.status == status)

    items = q.order_by(Complaint.created_at.desc()).all()
    if severity:
        items = [c for c in items if c.effective_severity == severity]
    if query_text:
        items = [
            c for c in items
            if query_text in f"{c.reference_id} {c.title} {c.address or ''} {c.category}".lower()
        ]

    near_lat = request.args.get("near_lat")
    near_lng = request.args.get("near_lng")
    serialized = []
    for c in items:
        d = c.to_dict(include_citizen=False)
        if near_lat and near_lng:
            try:
                d["distance_meters"] = round(
                    haversine_meters(float(near_lat), float(near_lng), c.latitude, c.longitude), 1
                )
            except ValueError:
                pass
        serialized.append(d)

    if near_lat and near_lng:
        serialized.sort(key=lambda x: x.get("distance_meters", 1e12))

    return jsonify({"complaints": serialized})


@complaints_bp.post("/check-duplicates")
def check_duplicates():
    data = request.get_json(silent=True) or {}
    raw_cat = (data.get("category") or "").strip()
    category = normalize_submitted_category(raw_cat) or raw_cat
    description = (data.get("description") or "").strip()
    try:
        lat = float(data.get("latitude"))
        lng = float(data.get("longitude"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid latitude and longitude are required."}), 400

    res = find_possible_duplicates(category, description, lat, lng)
    return jsonify(res)


@complaints_bp.post("")
@login_required
def create_complaint():
    user = get_current_user()
    title = (request.form.get("title") or "").strip()
    raw_cat = (request.form.get("category") or "").strip()
    category = normalize_submitted_category(raw_cat)
    description = (request.form.get("description") or "").strip()
    address = (request.form.get("address") or "").strip() or None
    force_submit = (request.form.get("force_submit") or "false").lower() == "true"

    if len(title) < 4 or len(title) > 180:
        return jsonify({"error": "Issue title must be between 4 and 180 characters."}), 400
    if not category:
        return jsonify({"error": "Please select a valid civic issue category."}), 400
    if len(description) < 10:
        return jsonify({"error": "Please provide at least 10 characters describing the civic issue."}), 400

    try:
        lat = float(request.form.get("latitude", ""))
        lng = float(request.form.get("longitude", ""))
    except ValueError:
        return jsonify({"error": "Valid GPS or manual latitude/longitude is required."}), 400
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return jsonify({"error": "Coordinates out of valid range."}), 400

    dup_check = find_possible_duplicates(category, f"{title} {description}", lat, lng)
    possible_dup_ref = dup_check["duplicates"][0]["reference_id"] if dup_check["duplicates"] else None
    if dup_check["duplicates"] and not force_submit:
        return jsonify({
            "possible_duplicates": dup_check["duplicates"],
            "warning_message": dup_check["warning_message"],
        }), 409

    photo_file = request.files.get("photo")
    saved_filename = None
    if photo_file and photo_file.filename:
        try:
            saved_filename, _ = save_uploaded_image(photo_file, prefix="before")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    ai_payload = {}
    raw_ai = request.form.get("ai_analysis_json") or ""
    if raw_ai:
        try:
            ai_payload = json.loads(raw_ai)
        except ValueError:
            ai_payload = {}

    img_ai = ai_payload.get("image_analysis") or (ai_payload if "analyzed" in ai_payload else {})
    sev_ai = analyze_severity(
        category=category,
        description=description,
        image_analysis=img_ai,
        language=user.preferred_language,
    )

    # Suggest initial department automatically without locking admin override
    rec_dept_name = recommend_department(category, img_ai.get("recommended_department"))
    rec_dept = Department.query.filter_by(name=rec_dept_name).first()

    complaint = Complaint(
        reference_id=_generate_reference_id(),
        user_id=user.id,
        department_id=rec_dept.id if rec_dept else None,
        title=title,
        category=category,
        description=description,
        latitude=lat,
        longitude=lng,
        address=address,
        status="Submitted",
        ai_severity=sev_ai["severity"],
        possible_duplicate_of=possible_dup_ref,
        is_duplicate=False,
    )
    db.session.add(complaint)
    db.session.flush()

    if saved_filename:
        db.session.add(ComplaintImage(
            complaint_id=complaint.id,
            image_type="before",
            filename=saved_filename,
            uploaded_by=user.id,
        ))

    db.session.add(AIAnalysisResult(
        complaint_id=complaint.id,
        analyzed=bool(img_ai.get("analyzed")),
        detected_issue=img_ai.get("detected_issue"),
        ai_description=img_ai.get("description"),
        confidence=img_ai.get("confidence") if isinstance(img_ai.get("confidence"), (int, float)) else None,
        recommended_action=img_ai.get("recommended_action"),
        suggested_category=img_ai.get("suggested_category"),
        severity=sev_ai["severity"],
        severity_reason=sev_ai["reason"],
        suggested_priority=sev_ai["suggested_priority"],
        recommended_response=sev_ai["recommended_response"],
    ))

    db.session.add(ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status=None,
        new_status="Submitted",
        changed_by=user.id,
        actor_role=user.role,
        notes=f"Complaint registered by citizen ({complaint.reference_id}).",
    ))

    db.session.add(Notification(
        user_id=user.id,
        complaint_id=complaint.id,
        title=f"Complaint Submitted: {complaint.reference_id}",
        message=f"Your report '{complaint.title}' was registered with advisory severity {sev_ai['severity']}.",
        notification_type="status_update",
    ))
    db.session.commit()

    pts = award_points(
        user_id=user.id,
        action_type="valid_complaint",
        complaint_id=complaint.id,
        custom_reason=f"Valid complaint submitted ({complaint.reference_id})",
    )

    return jsonify({
        "message": msg("complaint_submitted", user.preferred_language),
        "complaint": complaint.to_dict(include_timeline=True),
        "points_awarded": pts,
    }), 201


@complaints_bp.get("/mine")
@login_required
def my_complaints():
    user = get_current_user()
    rows = Complaint.query.filter_by(user_id=user.id).order_by(Complaint.created_at.desc()).all()
    return jsonify({"complaints": [c.to_dict(include_timeline=True) for c in rows]})


@complaints_bp.get("/<int:complaint_id>")
@login_required
def complaint_detail(complaint_id):
    """Return full complaint details only to the reporting citizen or an administrator."""
    user = get_current_user()
    c = db.session.get(Complaint, complaint_id)
    if not c:
        return jsonify({"error": "Complaint not found."}), 404
    if user.role != "admin" and c.user_id != user.id:
        return jsonify({"error": "You are only authorized to inspect your own complaint details."}), 403
    return jsonify({"complaint": c.to_dict(include_citizen=True, include_timeline=True)})


@complaints_bp.get("/<int:complaint_id>/timeline")
@login_required
def complaint_timeline(complaint_id):
    user = get_current_user()
    c = db.session.get(Complaint, complaint_id)
    if not c:
        return jsonify({"error": "Complaint not found."}), 404
    if user.role != "admin" and c.user_id != user.id:
        return jsonify({"error": "You can only view the full private timeline of your own complaints."}), 403
    return jsonify({"complaint": c.to_dict(include_timeline=True)})


@complaints_bp.get("/verification-queue")
def verification_queue():
    user = get_current_user()
    rows = (
        Complaint.query
        .filter(Complaint.status.in_(["Pending Verification", "Resolved", "Reopened"]))
        .order_by(Complaint.updated_at.desc())
        .all()
    )
    out = []
    for c in rows:
        d = c.to_dict(include_citizen=False)
        d["can_verify"] = bool(
            user
            and c.status == "Pending Verification"
            and d["after_image_url"]
            and (c.user_id == user.id or user.role == "citizen")
        )
        out.append(d)
    return jsonify({"complaints": out})


@complaints_bp.post("/<int:complaint_id>/verify")
@login_required
def verify_complaint(complaint_id):
    user = get_current_user()
    complaint = db.session.get(Complaint, complaint_id)
    if not complaint:
        return jsonify({"error": "Complaint not found."}), 404

    after_img = next((i for i in complaint.images if i.image_type == "after"), None)
    if not after_img:
        return jsonify({"error": "An after-repair photograph must be uploaded before citizen verification."}), 400
    if complaint.status != "Pending Verification":
        return jsonify({"error": "This complaint is not currently awaiting verification."}), 400

    data = request.get_json(silent=True) or {}
    decision = (data.get("decision") or "").strip().lower()
    notes = (data.get("notes") or "").strip() or None
    if decision not in ("resolved", "not_resolved"):
        return jsonify({"error": "Decision must be 'resolved' or 'not_resolved'."}), 400

    old_status = complaint.status
    db.session.add(ComplaintVerification(
        complaint_id=complaint.id,
        verifier_id=user.id,
        decision=decision,
        notes=notes,
    ))

    if decision == "resolved":
        complaint.status = "Resolved"
        complaint.resolved_at = datetime.now(timezone.utc)
        db.session.add(ComplaintStatusHistory(
            complaint_id=complaint.id,
            old_status=old_status,
            new_status="Resolved",
            changed_by=user.id,
            actor_role=user.role,
            notes=notes or "Citizen confirmed repair is resolved.",
        ))
        db.session.add(Notification(
            user_id=complaint.user_id,
            complaint_id=complaint.id,
            title=f"Issue Verified Resolved: {complaint.reference_id}",
            message=f"'{complaint.title}' has been verified as resolved.",
            notification_type="resolved",
        ))
        db.session.commit()
        award_points(
            user_id=complaint.user_id,
            action_type="verified_issue",
            complaint_id=complaint.id,
            custom_reason=f"Reported issue verified resolved ({complaint.reference_id})",
        )
        award_points(
            user_id=user.id,
            action_type="citizen_verification",
            complaint_id=complaint.id,
            custom_reason=f"Helpful verification on {complaint.reference_id}",
        )
        return jsonify({"message": msg("verification_saved_resolved", user.preferred_language), "complaint": complaint.to_dict(include_timeline=True)})

    complaint.status = "Reopened"
    db.session.add(ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status=old_status,
        new_status="Reopened",
        changed_by=user.id,
        actor_role=user.role,
        notes=notes or "Citizen reported repair is incomplete; reopened.",
    ))
    db.session.add(Notification(
        user_id=complaint.user_id,
        complaint_id=complaint.id,
        title=f"Complaint Reopened: {complaint.reference_id}",
        message=f"'{complaint.title}' was reopened for follow-up repair.",
        notification_type="status_update",
    ))
    db.session.commit()
    award_points(
        user_id=user.id,
        action_type="citizen_verification",
        complaint_id=complaint.id,
        custom_reason=f"Helpful repair verification on {complaint.reference_id}",
    )
    return jsonify({"message": msg("verification_saved_reopened", user.preferred_language), "complaint": complaint.to_dict(include_timeline=True)})
