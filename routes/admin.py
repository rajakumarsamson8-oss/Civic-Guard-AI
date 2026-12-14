"""Protected Administrator Dashboard & Complaint Management routes."""

from datetime import datetime, timezone
from flask import Blueprint, jsonify, request
from database import db
from models import Complaint, ComplaintImage, Department
from routes.helpers import admin_required, get_current_user, save_uploaded_image

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

VALID_SEVERITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
ADMIN_ALLOWED_STATUSES = {"Pending", "In Progress", "Pending Verification", "Reopened"}


@admin_bp.get("/dashboard")
@admin_required
def dashboard_data():
    complaints = Complaint.query.order_by(Complaint.created_at.desc()).all()
    departments = Department.query.order_by(Department.name.asc()).all()

    cat_counts = {}
    critical_high = 0
    possible_dups = 0
    pending_ver = 0
    resolved = 0
    reopened = 0

    for c in complaints:
        cat_counts[c.category] = cat_counts.get(c.category, 0) + 1
        if c.effective_severity in ("CRITICAL", "HIGH"):
            critical_high += 1
        if c.possible_duplicate_of or c.is_duplicate:
            possible_dups += 1
        if c.status == "Pending Verification":
            pending_ver += 1
        elif c.status == "Resolved":
            resolved += 1
        elif c.status == "Reopened":
            reopened += 1

    return jsonify({
        "stats": {
            "total": len(complaints),
            "critical_high": critical_high,
            "possible_duplicates": possible_dups,
            "pending_verification": pending_ver,
            "resolved": resolved,
            "reopened": reopened,
        },
        "category_counts": cat_counts,
        "departments": [d.to_dict() for d in departments],
        "complaints": [c.to_dict() for c in complaints],
    })


@admin_bp.post("/complaints/<int:complaint_id>")
@admin_required
def update_complaint(complaint_id):
    admin = get_current_user()
    complaint = db.session.get(Complaint, complaint_id)
    if not complaint:
        return jsonify({"error": "Complaint not found."}), 404

    dept_id = request.form.get("department_id")
    if dept_id is not None:
        if dept_id == "":
            complaint.department_id = None
        else:
            dept = db.session.get(Department, int(dept_id))
            if not dept:
                return jsonify({"error": "Invalid department selected."}), 400
            complaint.department_id = dept.id

    sev_override = (request.form.get("severity_override") or "").strip().upper()
    override_reason = (request.form.get("override_reason") or "").strip() or None
    if sev_override:
        if sev_override not in VALID_SEVERITIES:
            return jsonify({"error": "Invalid severity override value."}), 400
        complaint.admin_severity_override = sev_override
        complaint.severity_override_reason = override_reason
        complaint.severity_overridden_by = admin.id
    elif request.form.get("severity_override") == "":
        complaint.admin_severity_override = None
        complaint.severity_override_reason = None

    if "is_duplicate" in request.form:
        complaint.is_duplicate = request.form.get("is_duplicate", "false").lower() == "true"

    if "admin_notes" in request.form:
        complaint.admin_notes = (request.form.get("admin_notes") or "").strip() or None

    complaint.assigned_admin_id = admin.id

    after_photo = request.files.get("after_photo")
    uploaded_after = False
    if after_photo and after_photo.filename:
        try:
            saved_name, _ = save_uploaded_image(after_photo, prefix="after")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        # Replace previous after photo if re-repaired
        for old in list(complaint.images):
            if old.image_type == "after":
                db.session.delete(old)
        db.session.add(ComplaintImage(
            complaint_id=complaint.id,
            image_type="after",
            filename=saved_name,
            uploaded_by=admin.id,
        ))
        complaint.repair_uploaded_at = datetime.now(timezone.utc)
        # Critical rule: uploading after-repair photo moves to Pending Verification, NOT Resolved!
        complaint.status = "Pending Verification"
        uploaded_after = True

    requested_status = (request.form.get("status") or "").strip()
    if requested_status and not uploaded_after:
        if requested_status not in ADMIN_ALLOWED_STATUSES:
            return jsonify({
                "error": "Administrators cannot mark complaints Resolved directly; citizen verification is required after repair photo upload."
            }), 400
        if requested_status == "Pending Verification":
            has_after = any(i.image_type == "after" for i in complaint.images)
            if not has_after:
                return jsonify({"error": "Upload an after-repair photograph before moving to Pending Verification."}), 400
        complaint.status = requested_status

    db.session.commit()
    return jsonify({"complaint": complaint.to_dict()})
