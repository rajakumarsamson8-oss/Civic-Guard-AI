"""Protected Administrator Dashboard, Complaint Management, AI Repair Verification & Reports."""

import csv
from datetime import datetime, timezone
import io
import os
from flask import Blueprint, Response, current_app, jsonify, request
from database import db
from models import (
    AdminAction,
    Complaint,
    ComplaintImage,
    ComplaintStatusHistory,
    ComplaintVerification,
    Department,
    Notification,
)
from routes.helpers import admin_required, get_current_user, save_uploaded_image
from services.image_detection import compare_repair_images
from services.media_storage import load_image_bytes
from services.points_service import award_points

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

VALID_SEVERITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
ADMIN_ALLOWED_STATUSES = {
    "Pending",
    "Submitted",
    "Under Review",
    "Assigned",
    "In Progress",
    "Pending Verification",
    "Rejected",
    "Reopened",
}


@admin_bp.get("/dashboard")
@admin_required
def dashboard_data():
    complaints = Complaint.query.order_by(Complaint.created_at.desc()).all()
    departments = Department.query.order_by(Department.name.asc()).all()
    recent_actions = AdminAction.query.order_by(AdminAction.created_at.desc()).limit(25).all()

    cat_counts = {}
    dept_stats = {d.name: {"department_id": d.id, "total": 0, "pending": 0, "resolved": 0} for d in departments}
    dept_stats["Unassigned"] = {"department_id": None, "total": 0, "pending": 0, "resolved": 0}

    critical_count = 0
    critical_high = 0
    possible_dups = 0
    pending_count = 0
    pending_ver = 0
    resolved = 0
    reopened = 0
    rejected = 0

    for c in complaints:
        cat_counts[c.category] = cat_counts.get(c.category, 0) + 1
        if c.effective_severity == "CRITICAL":
            critical_count += 1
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
        elif c.status == "Rejected":
            rejected += 1
        else:
            pending_count += 1

        d_name = c.department.name if c.department else "Unassigned"
        if d_name not in dept_stats:
            dept_stats[d_name] = {"department_id": c.department_id, "total": 0, "pending": 0, "resolved": 0}
        dept_stats[d_name]["total"] += 1
        if c.status == "Resolved":
            dept_stats[d_name]["resolved"] += 1
        elif c.status != "Rejected":
            dept_stats[d_name]["pending"] += 1

    return jsonify({
        "stats": {
            "total": len(complaints),
            "pending": pending_count,
            "critical": critical_count,
            "critical_high": critical_high,
            "possible_duplicates": possible_dups,
            "pending_verification": pending_ver,
            "resolved": resolved,
            "reopened": reopened,
            "rejected": rejected,
        },
        "category_counts": cat_counts,
        "department_stats": dept_stats,
        "departments": [d.to_dict() for d in departments],
        "complaints": [c.to_dict(include_timeline=True) for c in complaints],
        "recent_actions": [a.to_dict() for a in recent_actions],
    })


@admin_bp.post("/complaints/<int:complaint_id>")
@admin_required
def update_complaint(complaint_id):
    admin = get_current_user()
    complaint = db.session.get(Complaint, complaint_id)
    if not complaint:
        return jsonify({"error": "Complaint not found."}), 404

    action_notes = []
    old_status = complaint.status

    dept_id = request.form.get("department_id")
    if dept_id is not None:
        if dept_id == "":
            complaint.department_id = None
            action_notes.append("Unassigned department")
        else:
            try:
                dept = db.session.get(Department, int(dept_id))
            except ValueError:
                return jsonify({"error": "Invalid department ID."}), 400
            if not dept:
                return jsonify({"error": "Invalid department selected."}), 400
            if complaint.department_id != dept.id:
                complaint.department_id = dept.id
                action_notes.append(f"Assigned to {dept.name}")
                if complaint.status in ("Submitted", "Pending", "Under Review"):
                    complaint.status = "Assigned"

    sev_override = (request.form.get("severity_override") or "").strip().upper()
    override_reason = (request.form.get("override_reason") or "").strip() or None
    if sev_override:
        if sev_override not in VALID_SEVERITIES:
            return jsonify({"error": "Invalid severity override value."}), 400
        complaint.admin_severity_override = sev_override
        complaint.severity_override_reason = override_reason
        complaint.severity_overridden_by = admin.id
        action_notes.append(f"Severity overridden to {sev_override}")
    elif request.form.get("severity_override") == "":
        complaint.admin_severity_override = None
        complaint.severity_override_reason = None

    if "is_duplicate" in request.form:
        complaint.is_duplicate = request.form.get("is_duplicate", "false").lower() == "true"

    if "admin_notes" in request.form:
        complaint.admin_notes = (request.form.get("admin_notes") or "").strip() or None

    if "rejected_reason" in request.form:
        complaint.rejected_reason = (request.form.get("rejected_reason") or "").strip() or None

    complaint.assigned_admin_id = admin.id

    after_photo = request.files.get("after_photo")
    uploaded_after = False
    ai_repair_result = None
    if after_photo and after_photo.filename:
        try:
            saved_name, after_bytes = save_uploaded_image(after_photo, prefix="after")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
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
        complaint.status = "Pending Verification"
        uploaded_after = True
        action_notes.append("Uploaded after-repair image")

        # Run advisory AI repair comparison if before image exists
        before_img = next((i for i in complaint.images if i.image_type == "before"), None)
        before_bytes = (
            load_image_bytes(before_img.filename, upload_dir=current_app.config["UPLOAD_FOLDER"])
            if before_img
            else None
        )
        ai_repair_result = compare_repair_images(
            before_bytes=before_bytes,
            after_bytes=after_bytes,
            category=complaint.category,
            title=complaint.title,
        )
        db.session.add(ComplaintVerification(
            complaint_id=complaint.id,
            verifier_id=admin.id,
            decision="ai_checked",
            notes="Automated advisory before/after AI comparison on repair upload.",
            ai_repair_status=ai_repair_result.get("repair_status"),
            ai_repair_confidence=ai_repair_result.get("confidence"),
            ai_repair_summary=ai_repair_result.get("summary"),
            admin_approved=False,
        ))

    requested_status = (request.form.get("status") or "").strip()
    if requested_status and not uploaded_after:
        if requested_status not in ADMIN_ALLOWED_STATUSES:
            return jsonify({
                "error": "Administrators cannot mark complaints Resolved directly; repair verification approval is required."
            }), 400
        if requested_status == "Pending Verification":
            has_after = any(i.image_type == "after" for i in complaint.images)
            if not has_after:
                return jsonify({"error": "Upload an after-repair photograph before moving to Pending Verification."}), 400
        if requested_status == "Rejected" and not (complaint.rejected_reason or complaint.admin_notes):
            return jsonify({"error": "Provide a rejection reason or admin note when rejecting a complaint."}), 400
        complaint.status = requested_status

    if complaint.status != old_status:
        db.session.add(ComplaintStatusHistory(
            complaint_id=complaint.id,
            old_status=old_status,
            new_status=complaint.status,
            changed_by=admin.id,
            actor_role="admin",
            notes=complaint.admin_notes or ", ".join(action_notes) or f"Status updated to {complaint.status}.",
        ))
        db.session.add(Notification(
            user_id=complaint.user_id,
            complaint_id=complaint.id,
            title=f"Status Update: {complaint.reference_id}",
            message=f"Your complaint '{complaint.title}' moved from {old_status} to {complaint.status}.",
            notification_type="status_update",
        ))

    db.session.add(AdminAction(
        admin_id=admin.id,
        complaint_id=complaint.id,
        action_type="update_complaint",
        details="; ".join(action_notes) or f"Updated complaint status={complaint.status}",
    ))
    db.session.commit()

    resp = {"complaint": complaint.to_dict(include_timeline=True)}
    if ai_repair_result:
        resp["ai_repair_comparison"] = ai_repair_result
    return jsonify(resp)


@admin_bp.post("/complaints/<int:complaint_id>/approve-repair")
@admin_required
def approve_repair(complaint_id):
    """Human administrator approval gate after reviewing before/after images & AI repair comparison."""
    admin = get_current_user()
    complaint = db.session.get(Complaint, complaint_id)
    if not complaint:
        return jsonify({"error": "Complaint not found."}), 404

    after_img = next((i for i in complaint.images if i.image_type == "after"), None)
    if not after_img:
        return jsonify({"error": "Upload an after-repair image before verifying repair."}), 400

    data = request.get_json(silent=True) or {}
    decision = (data.get("decision") or "approved").strip().lower()
    notes = (data.get("notes") or "").strip() or None

    latest_ver = complaint.verifications[-1] if complaint.verifications else None
    old_status = complaint.status

    if decision == "approved":
        if latest_ver:
            latest_ver.admin_approved = True
            latest_ver.admin_approver_id = admin.id
            latest_ver.admin_approved_at = datetime.now(timezone.utc)
            if notes:
                latest_ver.notes = notes
        else:
            db.session.add(ComplaintVerification(
                complaint_id=complaint.id,
                verifier_id=admin.id,
                decision="resolved",
                notes=notes or "Administrator verified repair completion.",
                admin_approved=True,
                admin_approver_id=admin.id,
                admin_approved_at=datetime.now(timezone.utc),
            ))
        complaint.status = "Resolved"
        complaint.resolved_at = datetime.now(timezone.utc)
        msg_text = f"Repair verified and approved by administrator ({notes or 'quality confirmed'})."
    else:
        complaint.status = "Reopened"
        msg_text = f"Repair flagged incomplete by administrator ({notes or 'rework required'})."

    db.session.add(ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status=old_status,
        new_status=complaint.status,
        changed_by=admin.id,
        actor_role="admin",
        notes=msg_text,
    ))
    db.session.add(Notification(
        user_id=complaint.user_id,
        complaint_id=complaint.id,
        title=f"Repair Verification Update: {complaint.reference_id}",
        message=msg_text,
        notification_type="resolved" if decision == "approved" else "status_update",
    ))
    db.session.add(AdminAction(
        admin_id=admin.id,
        complaint_id=complaint.id,
        action_type="approve_repair" if decision == "approved" else "reject_repair",
        details=msg_text,
    ))

    points_awarded = 0
    if decision == "approved":
        points_awarded = award_points(
            user_id=complaint.user_id,
            action_type="verified_issue",
            complaint_id=complaint.id,
            custom_reason=f"Reported issue verified resolved ({complaint.reference_id})",
            commit=False,
        )

    db.session.commit()
    return jsonify({
        "complaint": complaint.to_dict(include_timeline=True),
        "points_awarded": points_awarded,
    })


@admin_bp.get("/reports/export")
@admin_required
def export_reports():
    """Downloadable CSV or JSON report of municipal complaints."""
    fmt = (request.args.get("format") or "csv").strip().lower()
    complaints = Complaint.query.order_by(Complaint.created_at.desc()).all()

    if fmt == "json":
        return jsonify({
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "count": len(complaints),
            "complaints": [c.to_dict(include_timeline=True) for c in complaints],
        })

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Reference ID", "Title", "Category", "Status", "Effective Severity",
        "AI Severity", "Department", "Citizen", "Address", "Latitude", "Longitude",
        "Created At", "Resolved At",
    ])
    for c in complaints:
        writer.writerow([
            c.reference_id,
            c.title,
            c.category,
            c.status,
            c.effective_severity,
            c.ai_severity or "",
            c.department.name if c.department else "Unassigned",
            c.citizen.full_name if c.citizen else "",
            c.address or "",
            c.latitude,
            c.longitude,
            c.created_at.isoformat() if c.created_at else "",
            c.resolved_at.isoformat() if c.resolved_at else "",
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=civic_guard_report.csv"},
    )
