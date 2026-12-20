"""Rule-based and optional local Ollama advisory civic issue severity classification."""

import json
from services.ollama_client import extract_json_object, get_ollama_config, ollama_chat

SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}

CRITICAL_TERMS = {
    "live wire", "electrocution", "sparking", "open manhole", "sinkhole",
    "collapse", "collapsed", "major flood", "hospital", "school gate",
    "ambulance", "gas leak", "sewage overflow", "burst main", "accident",
    "electric shock", "transformer", "short circuit",
}
HIGH_TERMS = {
    "deep pothole", "flooded", "waterlogging", "dark street", "no light",
    "broken streetlight", "blocked drain", "contaminated", "overflowing",
    "traffic jam", "highway", "main road", "stagnant", "garbage heap",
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


def _rule_based_severity(category: str, description: str) -> tuple[str, str]:
    text = f"{category or ''} {description or ''}".lower()
    matched_critical = [t for t in CRITICAL_TERMS if t in text]
    if matched_critical:
        return "CRITICAL", f"Safety rule triggered on critical hazard indicator(s): {', '.join(matched_critical[:3])}."

    matched_high = [t for t in HIGH_TERMS if t in text]
    if matched_high or (category in ("Water leakage", "Drainage problems", "Broken streetlights") and len(text) > 25):
        reason = (
            f"Safety rule triggered on high-disruption indicator(s): {', '.join(matched_high[:3])}."
            if matched_high
            else f"Category '{category}' affects public safety or essential utilities."
        )
        return "HIGH", reason

    matched_low = [t for t in LOW_TERMS if t in text]
    if matched_low:
        return "LOW", f"Rule matched minor maintenance indicator(s): {', '.join(matched_low[:3])}."

    return "MEDIUM", "Standard civic maintenance priority based on reported category and details."


def analyze_severity(category: str, description: str, image_analysis: dict | None = None,
                     language: str = "en", use_llm: bool = False) -> dict:
    """Combine deterministic safety rules, vision hints, and optional local Ollama text classification."""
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

    if use_llm and (description or "").strip() and not ai_used:
        cfg = get_ollama_config()
        prompt = (
            "Classify civic complaint severity as LOW, MEDIUM, HIGH, or CRITICAL. "
            f"Category: {category}. Description: {description}. "
            'Return ONLY JSON: {"severity":"LOW|MEDIUM|HIGH|CRITICAL","reason":"short reason"}.'
        )
        ok, content, _ = ollama_chat(
            messages=[{"role": "user", "content": prompt}],
            model=cfg["chat_model"],
            json_mode=True,
            temperature=0.1,
        )
        if ok:
            try:
                parsed = extract_json_object(content)
                ai_sev = str(parsed.get("severity") or "").upper()
                if ai_sev in SEVERITY_RANK:
                    if SEVERITY_RANK[ai_sev] > SEVERITY_RANK[final_sev]:
                        final_sev = ai_sev
                    if parsed.get("reason"):
                        reasons.append(f"AI text assessment: {parsed['reason']}")
                    ai_used = True
            except (ValueError, json.JSONDecodeError):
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
