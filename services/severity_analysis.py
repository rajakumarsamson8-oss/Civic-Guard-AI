"""Combined rule-based and Gemini AI civic issue severity classification.

Produces advisory severity (LOW, MEDIUM, HIGH, CRITICAL) that administrators may override.
"""

import json
import os
import re
import requests

SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}

CRITICAL_TERMS = {
    "live wire", "electrocution", "sparking", "open manhole", "sinkhole",
    "collapse", "collapsed", "major flood", "hospital", "school gate",
    "ambulance", "gas leak", "sewage overflow", "burst main", "accident",
}
HIGH_TERMS = {
    "deep pothole", "flooded", "waterlogging", "dark street", "no light",
    "broken streetlight", "blocked drain", "contaminated", "overflowing",
    "traffic jam", "highway", "main road",
}
LOW_TERMS = {
    "minor", "small", "faded paint", "bench", "cosmetic", "litter",
}

PRIORITY_MAP = {
    "LOW": ("P4 - Routine", "Schedule within 7-14 working days during routine ward maintenance."),
    "MEDIUM": ("P3 - Standard", "Assign to municipal field crew for resolution within 72 hours."),
    "HIGH": ("P2 - Urgent", "Dispatch inspection & repair team within 24 hours with safety barricades."),
    "CRITICAL": ("P1 - Immediate Advisory", "Escalate immediately to emergency municipal response & hazard cordon."),
}


def _rule_based_severity(category, description):
    text = f"{category or ''} {description or ''}".lower()
    matched_critical = [t for t in CRITICAL_TERMS if t in text]
    if matched_critical:
        return "CRITICAL", f"Rule trigger matched high-hazard indicator(s): {', '.join(matched_critical[:3])}."

    matched_high = [t for t in HIGH_TERMS if t in text]
    if matched_high or (category in ("Water leakage", "Drainage problems", "Broken streetlights") and len(text) > 25):
        reason = (
            f"Rule trigger matched significant disruption indicator(s): {', '.join(matched_high[:3])}."
            if matched_high
            else f"Category '{category}' impacts public safety or essential utilities."
        )
        return "HIGH", reason

    matched_low = [t for t in LOW_TERMS if t in text]
    if matched_low:
        return "LOW", f"Rule trigger matched minor impact indicator(s): {', '.join(matched_low[:3])}."

    return "MEDIUM", "Standard civic maintenance priority based on reported issue category and description."


def analyze_severity(category, description, image_analysis=None, language="en"):
    """Combine deterministic safety rules and Gemini analysis (if available)."""
    rule_sev, rule_reason = _rule_based_severity(category, description)
    final_sev = rule_sev
    reasons = [rule_reason]
    ai_used = False

    if image_analysis and image_analysis.get("analyzed") and image_analysis.get("severity_hint") in SEVERITY_RANK:
        img_sev = image_analysis["severity_hint"]
        if SEVERITY_RANK[img_sev] > SEVERITY_RANK[final_sev]:
            final_sev = img_sev
        if image_analysis.get("severity_reason"):
            reasons.append(f"Vision analysis: {image_analysis['severity_reason']}")
        ai_used = True

    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if api_key and (description or "").strip() and not ai_used:
        model_name = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        prompt = (
            "Assess civic complaint severity as one of LOW, MEDIUM, HIGH, CRITICAL. "
            f"Category: {category}. Description: {description}. "
            "Return JSON with keys: severity, reason."
        )
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent",
                params={"key": api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
                },
                timeout=15,
            )
            if resp.status_code == 200:
                candidates = resp.json().get("candidates") or []
                if candidates:
                    raw = "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))
                    match = re.search(r"(\{.*\})", raw, re.DOTALL)
                    if match:
                        parsed = json.loads(match.group(1))
                        ai_sev = str(parsed.get("severity") or "").upper()
                        if ai_sev in SEVERITY_RANK:
                            if SEVERITY_RANK[ai_sev] > SEVERITY_RANK[final_sev]:
                                final_sev = ai_sev
                            if parsed.get("reason"):
                                reasons.append(f"AI text assessment: {parsed['reason']}")
                            ai_used = True
        except (requests.RequestException, ValueError, TypeError):
            pass

    priority, response_action = PRIORITY_MAP[final_sev]
    return {
        "severity": final_sev,
        "reason": " ".join(reasons),
        "suggested_priority": priority,
        "recommended_response": response_action,
        "advisory_only": True,
        "ai_assisted": ai_used,
    }
