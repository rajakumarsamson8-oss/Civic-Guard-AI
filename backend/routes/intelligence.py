"""Civic Intelligence Engine REST API routes (public insights & protected admin analytics)."""

from flask import Blueprint, jsonify, request
from models import Complaint, Department
from routes.helpers import admin_required
from services.intelligence_engine import (
    analyze_recurring_intelligence,
    build_public_intelligence_overview,
    compute_department_analytics,
    compute_smart_priorities,
    detect_civic_hotspots,
    generate_admin_brief,
    generate_predictive_maintenance,
    get_emergency_alerts,
)

intelligence_bp = Blueprint("intelligence", __name__, url_prefix="/api/intelligence")


@intelligence_bp.get("/overview")
def public_overview():
    """Public, strictly PII-free civic intelligence overview for citizens."""
    complaints = Complaint.query.order_by(Complaint.created_at.desc()).all()
    departments = Department.query.order_by(Department.name.asc()).all()
    payload = build_public_intelligence_overview(complaints, departments)
    lang = (request.args.get("lang") or "en").strip().lower()
    payload["language"] = "ta" if lang == "ta" else "en"
    return jsonify(payload)


@intelligence_bp.get("/admin")
@admin_required
def admin_intelligence():
    """Protected municipal intelligence endpoint with full operational analytics."""
    complaints = Complaint.query.order_by(Complaint.created_at.desc()).all()
    departments = Department.query.order_by(Department.name.asc()).all()

    priorities = compute_smart_priorities(complaints, include_closed=False)
    hotspots = detect_civic_hotspots(complaints, include_private=True)
    recurring = analyze_recurring_intelligence(complaints)
    dept_analytics = compute_department_analytics(departments, complaints)
    maintenance = generate_predictive_maintenance(complaints, hotspots)
    alerts = get_emergency_alerts(complaints, include_private=True)

    return jsonify({
        "advisory_only": True,
        "summary": {
            "total_complaints": len(complaints),
            "active_complaints": len(priorities),
            "emergency_alerts": len(alerts),
            "hotspot_clusters": len(hotspots),
            "bottleneck_departments": sum(1 for d in dept_analytics if d["bottleneck_flag"]),
        },
        "emergency_alerts": alerts,
        "smart_priorities": priorities,
        "hotspots": hotspots,
        "recurring_intelligence": recurring,
        "department_analytics": dept_analytics,
        "predictive_maintenance": maintenance,
    })


@intelligence_bp.post("/admin-brief")
@admin_required
def admin_brief():
    """Generate advisory English or Tamil executive brief from aggregated non-PII stats."""
    data = request.get_json(silent=True) or {}
    lang = (data.get("language") or "en").strip().lower()
    chosen_lang = "ta" if lang == "ta" else "en"

    complaints = Complaint.query.order_by(Complaint.created_at.desc()).all()
    departments = Department.query.order_by(Department.name.asc()).all()
    brief = generate_admin_brief(complaints, departments, language=chosen_lang)
    brief["language"] = chosen_lang
    return jsonify(brief)
