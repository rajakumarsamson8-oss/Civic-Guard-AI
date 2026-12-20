"""Civic Intelligence Engine for CIVIC GUARD AI (pure-Python + optional Ollama brief).

All AI and heuristic insights are strictly advisory (`advisory_only: True`) and
never replace human administrator decisions or automatically reject complaints.
Public outputs strictly exclude PII (names, emails, phones, user IDs, and
precise residential coordinates).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from models import Complaint, Department
from services.location_service import haversine_meters
from services.ollama_client import get_ollama_config, ollama_chat

SEVERITY_BASE_WEIGHT = {
    "LOW": 15,
    "MEDIUM": 35,
    "HIGH": 60,
    "CRITICAL": 80,
}

PUBLIC_IMPACT_TERMS = {
    "live wire", "electrocution", "sparking", "open manhole", "sinkhole",
    "collapse", "collapsed", "major flood", "hospital", "school",
    "ambulance", "gas leak", "sewage overflow", "burst main", "highway",
}

ACTIVE_STATUSES = {
    "Submitted", "Pending", "Under Review", "Assigned",
    "In Progress", "Pending Verification", "Reopened",
}


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _hours_between(start_dt: datetime | None, end_dt: datetime | None) -> float | None:
    s = _to_utc(start_dt)
    e = _to_utc(end_dt)
    if s is None or e is None:
        return None
    diff_hours = (e - s).total_seconds() / 3600.0
    if diff_hours < 0:
        return None
    return round(diff_hours, 2)


def _priority_tier(score: int) -> str:
    if score >= 80:
        return "P1 - Critical Advisory"
    if score >= 60:
        return "P2 - Urgent Advisory"
    if score >= 35:
        return "P3 - Standard Advisory"
    return "P4 - Routine Advisory"


def score_complaint_priority(
    complaint: Complaint,
    all_complaints: list[Complaint],
    now_utc: datetime | None = None,
    recurrence_radius_m: float = 350.0,
) -> dict:
    """Compute an explainable 0-100 advisory priority score for a complaint.

    Anti-inflation rule: confirmed duplicates (`is_duplicate=True`), linked duplicate
    reports (`possible_duplicate_of`), and repeated reports by the same citizen do NOT
    inflate recurrence points.
    """
    now = now_utc or datetime.now(timezone.utc)
    sev = complaint.effective_severity
    base_pts = SEVERITY_BASE_WEIGHT.get(sev, 35)
    factors = [f"Base severity ({sev}): +{base_pts} pts"]

    # Resolved/Rejected/Duplicate reports remain capped at informational baseline
    if complaint.status in ("Resolved", "Rejected") or complaint.is_duplicate:
        note = "Duplicate report (non-inflating)" if complaint.is_duplicate else f"Status is {complaint.status}"
        factors.append(f"{note}: recurrence and age escalation omitted")
        score = min(base_pts, 40) if complaint.is_duplicate else min(base_pts, 25)
        return {
            "complaint_id": complaint.id,
            "reference_id": complaint.reference_id,
            "score": score,
            "priority_tier": _priority_tier(score),
            "severity": sev,
            "explainable_factors": factors,
            "advisory_only": True,
        }

    score = base_pts

    # 1. Public safety / critical infrastructure impact keywords
    text = f"{complaint.title or ''} {complaint.description or ''}".lower()
    matched_impact = sorted(t for t in PUBLIC_IMPACT_TERMS if t in text)
    if matched_impact:
        impact_pts = min(10, 5 * len(matched_impact))
        score += impact_pts
        factors.append(f"Public safety/impact indicator(s) ({', '.join(matched_impact[:3])}): +{impact_pts} pts")

    # 2. Age / pending duration factor from valid created_at timestamp
    age_hours = _hours_between(complaint.created_at, now)
    if age_hours is not None:
        if age_hours >= 72:
            score += 8
            factors.append(f"Open for {int(age_hours)}h (>= 72h): +8 pts")
        elif age_hours >= 24:
            score += 4
            factors.append(f"Open for {int(age_hours)}h (>= 24h): +4 pts")

    # 3. Reopened repair failure factor
    if complaint.status == "Reopened":
        score += 8
        factors.append("Reopened after incomplete repair: +8 pts")

    # 4. Unique nearby recurrence (distinct reporters, excluding duplicate-marked items)
    unique_nearby_reporters = set()
    for other in all_complaints:
        if other.id == complaint.id:
            continue
        if other.category != complaint.category:
            continue
        if other.is_duplicate or other.possible_duplicate_of:
            continue
        if other.status == "Rejected":
            continue
        if other.user_id == complaint.user_id:
            continue
        dist = haversine_meters(complaint.latitude, complaint.longitude, other.latitude, other.longitude)
        if dist <= recurrence_radius_m:
            unique_nearby_reporters.add(other.user_id)

    if unique_nearby_reporters:
        rec_pts = min(8, len(unique_nearby_reporters) * 4)
        score += rec_pts
        factors.append(
            f"Independent nearby recurrence ({len(unique_nearby_reporters)} distinct citizen report(s) within {int(recurrence_radius_m)}m): +{rec_pts} pts"
        )

    final_score = max(0, min(100, int(score)))
    return {
        "complaint_id": complaint.id,
        "reference_id": complaint.reference_id,
        "title": complaint.title,
        "category": complaint.category,
        "status": complaint.status,
        "severity": sev,
        "department_name": complaint.department.name if complaint.department else None,
        "score": final_score,
        "priority_tier": _priority_tier(final_score),
        "explainable_factors": factors,
        "age_hours": age_hours,
        "advisory_only": True,
    }


def compute_smart_priorities(complaints: list[Complaint], include_closed: bool = False) -> list[dict]:
    now = datetime.now(timezone.utc)
    items = []
    for c in complaints:
        if not include_closed and c.status in ("Resolved", "Rejected"):
            continue
        items.append(score_complaint_priority(c, complaints, now_utc=now))
    items.sort(key=lambda x: (-x["score"], -(x.get("age_hours") or 0)))
    return items


def detect_civic_hotspots(
    complaints: list[Complaint],
    radius_meters: float = 350.0,
    min_complaints: int = 2,
    include_private: bool = False,
) -> list[dict]:
    """Cluster real complaint coordinates via Haversine connected components.

    Public mode (`include_private=False`) rounds centroid coordinates (~1.1km grid)
    and strips reference IDs and street addresses to protect citizen privacy.
    """
    eligible = [
        c for c in complaints
        if c.status != "Rejected"
        and c.latitude is not None
        and c.longitude is not None
    ]
    n = len(eligible)
    if n < min_complaints:
        return []

    visited = [False] * n
    clusters: list[list[Complaint]] = []

    for i in range(n):
        if visited[i]:
            continue
        queue = [i]
        visited[i] = True
        group = []
        while queue:
            idx = queue.pop(0)
            c1 = eligible[idx]
            group.append(c1)
            for j in range(n):
                if visited[j]:
                    continue
                c2 = eligible[j]
                if haversine_meters(c1.latitude, c1.longitude, c2.latitude, c2.longitude) <= radius_meters:
                    visited[j] = True
                    queue.append(j)
        if len(group) >= min_complaints:
            clusters.append(group)

    hotspots = []
    for idx, group in enumerate(clusters, start=1):
        center_lat = sum(c.latitude for c in group) / len(group)
        center_lng = sum(c.longitude for c in group) / len(group)

        cat_counts: dict[str, int] = {}
        unresolved = 0
        crit_high = 0
        for c in group:
            cat_counts[c.category] = cat_counts.get(c.category, 0) + 1
            if c.status in ACTIVE_STATUSES:
                unresolved += 1
            if c.effective_severity in ("CRITICAL", "HIGH"):
                crit_high += 1

        dominant_cat = max(cat_counts.items(), key=lambda kv: kv[1])[0]
        risk_level = "CRITICAL" if crit_high >= 2 or (unresolved >= 3 and crit_high >= 1) else ("HIGH" if unresolved >= 2 else "MODERATE")

        entry = {
            "hotspot_id": f"HS-{idx:02d}",
            "complaint_count": len(group),
            "unresolved_count": unresolved,
            "critical_high_count": crit_high,
            "dominant_category": dominant_cat,
            "category_breakdown": cat_counts,
            "risk_level": risk_level,
            "radius_meters": radius_meters,
            "advisory_only": True,
        }
        if include_private:
            entry["center_latitude"] = round(center_lat, 5)
            entry["center_longitude"] = round(center_lng, 5)
            entry["reference_ids"] = [c.reference_id for c in group]
            entry["sample_area"] = next((c.address for c in group if c.address), None)
        else:
            # Approximate coordinates (~1.1 km) to protect individual residential privacy
            entry["approx_latitude"] = round(center_lat, 2)
            entry["approx_longitude"] = round(center_lng, 2)
        hotspots.append(entry)

    hotspots.sort(key=lambda h: (-h["unresolved_count"], -h["complaint_count"]))
    return hotspots


def analyze_recurring_intelligence(complaints: list[Complaint]) -> dict:
    """Summarize duplicate chains, reopened repairs, and recurring categories."""
    confirmed_duplicates = sum(1 for c in complaints if c.is_duplicate)
    suspected_duplicates = sum(1 for c in complaints if c.possible_duplicate_of and not c.is_duplicate)
    reopened_count = sum(1 for c in complaints if c.status == "Reopened")

    linked_groups: dict[str, int] = {}
    for c in complaints:
        if c.possible_duplicate_of:
            linked_groups[c.possible_duplicate_of] = linked_groups.get(c.possible_duplicate_of, 0) + 1

    cat_recurrence: dict[str, dict] = {}
    for c in complaints:
        slot = cat_recurrence.setdefault(c.category, {"total": 0, "duplicates": 0, "reopened": 0})
        slot["total"] += 1
        if c.is_duplicate or c.possible_duplicate_of:
            slot["duplicates"] += 1
        if c.status == "Reopened":
            slot["reopened"] += 1

    top_recurring_categories = sorted(
        [
            {"category": cat, **vals}
            for cat, vals in cat_recurrence.items()
            if vals["total"] > 0
        ],
        key=lambda x: (-(x["duplicates"] + x["reopened"]), -x["total"]),
    )

    return {
        "total_analyzed": len(complaints),
        "confirmed_duplicates": confirmed_duplicates,
        "suspected_duplicates": suspected_duplicates,
        "reopened_count": reopened_count,
        "duplicate_clusters_count": len(linked_groups),
        "recurring_categories": top_recurring_categories,
    }


def compute_department_analytics(departments: list[Department], complaints: list[Complaint]) -> list[dict]:
    """Compute department workload and timing metrics strictly from valid DB timestamps.

    Missing timestamps return None (never fabricated or treated as 0 hours).
    """
    now = datetime.now(timezone.utc)
    dept_map = {d.id: d for d in departments}
    buckets: dict[str, dict] = {
        d.name: {
            "department_id": d.id,
            "department_name": d.name,
            "complaints": [],
        }
        for d in departments
    }
    buckets["Unassigned"] = {
        "department_id": None,
        "department_name": "Unassigned",
        "complaints": [],
    }

    for c in complaints:
        d_name = dept_map[c.department_id].name if c.department_id in dept_map else "Unassigned"
        buckets.setdefault(
            d_name,
            {"department_id": c.department_id, "department_name": d_name, "complaints": []},
        )["complaints"].append(c)

    analytics = []
    for d_name, info in buckets.items():
        items: list[Complaint] = info["complaints"]
        total = len(items)
        resolved = sum(1 for c in items if c.status == "Resolved")
        rejected = sum(1 for c in items if c.status == "Rejected")
        reopened = sum(1 for c in items if c.status == "Reopened")
        active = sum(1 for c in items if c.status in ACTIVE_STATUSES)
        backlog_over_72h = sum(
            1 for c in items
            if c.status in ACTIVE_STATUSES and (_hours_between(c.created_at, now) or 0) >= 72
        )

        assign_hours = []
        resolution_hours = []
        for c in items:
            # First assignment timestamp from status history
            assigned_evt = next(
                (h for h in (c.status_history or []) if h.new_status == "Assigned" and h.created_at is not None),
                None,
            )
            if assigned_evt:
                ah = _hours_between(c.created_at, assigned_evt.created_at)
                if ah is not None:
                    assign_hours.append(ah)

            if c.status == "Resolved" and c.resolved_at is not None:
                rh = _hours_between(c.created_at, c.resolved_at)
                if rh is not None:
                    resolution_hours.append(rh)

        eligible_total = total - rejected
        resolution_rate_pct = round((resolved / eligible_total) * 100, 1) if eligible_total > 0 else None

        analytics.append({
            "department_id": info["department_id"],
            "department_name": d_name,
            "total_complaints": total,
            "active_workload": active,
            "resolved_count": resolved,
            "reopened_count": reopened,
            "backlog_over_72h": backlog_over_72h,
            "resolution_rate_pct": resolution_rate_pct,
            "avg_assignment_hours": round(sum(assign_hours) / len(assign_hours), 2) if assign_hours else None,
            "assignment_sample_size": len(assign_hours),
            "avg_resolution_hours": round(sum(resolution_hours) / len(resolution_hours), 2) if resolution_hours else None,
            "resolution_sample_size": len(resolution_hours),
            "timing_data_status": "available" if (assign_hours or resolution_hours) else "insufficient_timestamp_data",
            "bottleneck_flag": bool(backlog_over_72h >= 2 or reopened >= 2 or (active >= 5 and resolved == 0)),
        })

    analytics.sort(key=lambda x: (-x["active_workload"], -x["total_complaints"], x["department_name"]))
    return analytics


def generate_predictive_maintenance(
    complaints: list[Complaint],
    hotspots: list[dict],
    now_utc: datetime | None = None,
) -> dict:
    """Generate trend-based heuristic maintenance advisories (never guaranteed predictions)."""
    now = now_utc or datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(days=14)
    prior_cutoff = now - timedelta(days=28)

    recent_counts: dict[str, int] = {}
    prior_counts: dict[str, int] = {}
    reopen_by_cat: dict[str, int] = {}

    for c in complaints:
        if c.status == "Rejected":
            continue
        cdt = _to_utc(c.created_at)
        if cdt is not None:
            if cdt >= recent_cutoff:
                recent_counts[c.category] = recent_counts.get(c.category, 0) + 1
            elif cdt >= prior_cutoff:
                prior_counts[c.category] = prior_counts.get(c.category, 0) + 1
        if c.status == "Reopened":
            reopen_by_cat[c.category] = reopen_by_cat.get(c.category, 0) + 1

    advisories = []
    all_cats = set(recent_counts) | set(prior_counts) | set(reopen_by_cat)
    for cat in sorted(all_cats):
        rec = recent_counts.get(cat, 0)
        pri = prior_counts.get(cat, 0)
        reop = reopen_by_cat.get(cat, 0)
        if rec > pri and rec >= 2:
            advisories.append({
                "category": cat,
                "signal": "upward_volume_trend",
                "estimate_type": "trend_based_advisory",
                "recent_14d_count": rec,
                "prior_14d_count": pri,
                "recommendation": f"Recent 14-day '{cat}' reports ({rec}) exceed prior 14-day period ({pri}); consider proactive ward inspection.",
                "advisory_only": True,
            })
        elif reop >= 1:
            advisories.append({
                "category": cat,
                "signal": "repair_quality_recurrence",
                "estimate_type": "trend_based_advisory",
                "reopened_count": reop,
                "recommendation": f"'{cat}' has {reop} reopened repair(s); review field repair durability.",
                "advisory_only": True,
            })

    for hs in hotspots:
        if hs["unresolved_count"] >= 2:
            advisories.append({
                "category": hs["dominant_category"],
                "signal": "spatial_hotspot_recurrence",
                "estimate_type": "trend_based_advisory",
                "hotspot_id": hs["hotspot_id"],
                "complaint_count": hs["complaint_count"],
                "recommendation": (
                    f"Zone {hs['hotspot_id']} shows {hs['complaint_count']} clustered reports "
                    f"(dominant: {hs['dominant_category']}); schedule preventive maintenance check."
                ),
                "advisory_only": True,
            })

    return {
        "estimate_type": "trend_based_advisory",
        "advisory_only": True,
        "disclaimer": "Outputs are trend-based heuristic estimates derived from historical complaint data, not guaranteed predictions.",
        "advisories": advisories,
    }


def get_emergency_alerts(complaints: list[Complaint], include_private: bool = False) -> list[dict]:
    """Identify active CRITICAL or high-impact public safety complaints."""
    priorities = compute_smart_priorities(complaints, include_closed=False)
    alerts = []
    comp_map = {c.id: c for c in complaints}

    for p in priorities:
        if p["severity"] == "CRITICAL" or p["score"] >= 80:
            c = comp_map.get(p["complaint_id"])
            if not c:
                continue
            item = {
                "priority_score": p["score"],
                "priority_tier": p["priority_tier"],
                "severity": p["severity"],
                "category": c.category,
                "status": c.status,
                "explainable_factors": p["explainable_factors"],
                "advisory_only": True,
            }
            if include_private:
                item["complaint_id"] = c.id
                item["reference_id"] = c.reference_id
                item["title"] = c.title
                item["address"] = c.address
                item["latitude"] = c.latitude
                item["longitude"] = c.longitude
            else:
                item["approx_latitude"] = round(c.latitude, 2) if c.latitude is not None else None
                item["approx_longitude"] = round(c.longitude, 2) if c.longitude is not None else None
            alerts.append(item)
    return alerts


def generate_admin_brief(
    complaints: list[Complaint],
    departments: list[Department],
    language: str = "en",
) -> dict:
    """Generate an advisory administrative summary using ONLY aggregated non-PII metrics.

    Never sends citizen names, emails, phones, user IDs, passwords, or JWTs to Ollama.
    """
    priorities = compute_smart_priorities(complaints, include_closed=False)
    hotspots = detect_civic_hotspots(complaints, include_private=True)
    recurring = analyze_recurring_intelligence(complaints)
    dept_analytics = compute_department_analytics(departments, complaints)
    maintenance = generate_predictive_maintenance(complaints, hotspots)
    alerts = get_emergency_alerts(complaints, include_private=True)

    # Strictly non-personal aggregated statistics payload
    aggregated_stats = {
        "total_complaints": len(complaints),
        "active_complaints": len(priorities),
        "resolved_complaints": sum(1 for c in complaints if c.status == "Resolved"),
        "emergency_alert_count": len(alerts),
        "hotspot_count": len(hotspots),
        "confirmed_or_suspected_duplicates": recurring["confirmed_duplicates"] + recurring["suspected_duplicates"],
        "reopened_count": recurring["reopened_count"],
        "top_categories": recurring["recurring_categories"][:5],
        "department_backlog_summary": [
            {
                "department": d["department_name"],
                "active": d["active_workload"],
                "resolved": d["resolved_count"],
                "backlog_over_72h": d["backlog_over_72h"],
                "bottleneck": d["bottleneck_flag"],
            }
            for d in dept_analytics
        ],
        "predictive_signals_count": len(maintenance["advisories"]),
    }

    lang_instr = "Respond clearly in Tamil (தமிழ்)." if language == "ta" else "Respond clearly in English."
    prompt = (
        "You are an advisory municipal operations analyst for CIVIC GUARD AI. "
        f"{lang_instr} "
        "Based ONLY on these aggregated non-personal statistics, write a concise executive summary "
        "(3-5 bullet recommendations) for city administrators. Treat all suggestions as advisory.\n"
        f"Aggregated Metrics:\n{json.dumps(aggregated_stats, ensure_ascii=False)}"
    )

    cfg = get_ollama_config()
    ok, content, err_code = ollama_chat(
        messages=[{"role": "user", "content": prompt}],
        model=cfg["chat_model"],
        temperature=0.25,
    )

    if ok:
        return {
            "summary": content,
            "ai_powered": True,
            "model": cfg["chat_model"],
            "advisory_only": True,
            "aggregated_metrics": aggregated_stats,
        }

    # Deterministic fallback (accurate, zero fabricated numbers, EN & TA)
    bottlenecks = [d["department"] for d in aggregated_stats["department_backlog_summary"] if d["bottleneck"]]
    if language == "ta":
        fallback = (
            f"நகராட்சி சுருக்கம் (AI ஆஃப்லைன் — நேரடி தரவு பகுப்பாய்வு):\n"
            f"• மொத்த புகார்கள்: {aggregated_stats['total_complaints']} | நிலுவையில்: {aggregated_stats['active_complaints']} | தீர்க்கப்பட்டவை: {aggregated_stats['resolved_complaints']}.\n"
            f"• அவசர எச்சரிக்கைகள்: {aggregated_stats['emergency_alert_count']} | கண்டறியப்பட்ட ஹாட்ஸ்பாட்கள்: {aggregated_stats['hotspot_count']}.\n"
            f"• மீண்டும் திறக்கப்பட்டவை: {aggregated_stats['reopened_count']} | நகல் புகார்கள்: {aggregated_stats['confirmed_or_suspected_duplicates']}.\n"
            f"• முன்னுரிமை ஆலோசனை: {'பின்தங்கிய துறைகள்: ' + ', '.join(bottlenecks) if bottlenecks else 'அவசர P1/P2 புகார்களுக்கு முதலில் குழுக்களை ஒதுக்கவும்.'}"
        )
    else:
        fallback = (
            f"Municipal Operations Brief (Deterministic Fallback — Ollama offline):\n"
            f"• Volume: {aggregated_stats['total_complaints']} total complaints, {aggregated_stats['active_complaints']} active, {aggregated_stats['resolved_complaints']} resolved.\n"
            f"• Safety & Hotspots: {aggregated_stats['emergency_alert_count']} emergency alert(s), {aggregated_stats['hotspot_count']} geographic hotspot cluster(s).\n"
            f"• Quality & Duplicates: {aggregated_stats['reopened_count']} reopened complaint(s), {aggregated_stats['confirmed_or_suspected_duplicates']} duplicate-flagged report(s).\n"
            f"• Advisory Focus: {'Review backlog in ' + ', '.join(bottlenecks) + '.' if bottlenecks else 'Prioritize highest-scoring P1/P2 active complaints and verify open hotspots.'}"
        )

    return {
        "summary": fallback,
        "ai_powered": False,
        "model": "deterministic-fallback",
        "ai_error": err_code,
        "advisory_only": True,
        "aggregated_metrics": aggregated_stats,
    }


def build_public_intelligence_overview(complaints: list[Complaint], departments: list[Department]) -> dict:
    """Build strictly PII-free civic insights and progress metrics for citizens."""
    hotspots = detect_civic_hotspots(complaints, include_private=False)
    recurring = analyze_recurring_intelligence(complaints)
    dept_analytics = compute_department_analytics(departments, complaints)
    maintenance = generate_predictive_maintenance(complaints, hotspots)
    alerts = get_emergency_alerts(complaints, include_private=False)

    # Public priority summary strips complaint_id, reference_id, and exact title/address
    public_priorities = [
        {
            "category": p["category"],
            "status": p["status"],
            "severity": p["severity"],
            "score": p["score"],
            "priority_tier": p["priority_tier"],
            "explainable_factors": p["explainable_factors"],
            "advisory_only": True,
        }
        for p in compute_smart_priorities(complaints, include_closed=False)[:10]
    ]

    total = len(complaints)
    resolved = sum(1 for c in complaints if c.status == "Resolved")
    active = sum(1 for c in complaints if c.status in ACTIVE_STATUSES)

    return {
        "advisory_only": True,
        "city_progress": {
            "total_complaints": total,
            "active_complaints": active,
            "resolved_complaints": resolved,
            "resolution_rate_pct": round((resolved / total) * 100, 1) if total > 0 else 0.0,
        },
        "priority_summary": public_priorities,
        "hotspots": hotspots,
        "recurring_intelligence": recurring,
        "department_performance": dept_analytics,
        "predictive_maintenance": maintenance,
        "public_safety_advisories": alerts,
    }
