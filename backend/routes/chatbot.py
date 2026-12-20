"""Context-aware bilingual (Tamil & English) Civic AI Chatbot API."""

import re
import uuid
from flask import Blueprint, jsonify, request, session
from database import db
from models import ChatHistory, Complaint, Department
from routes.helpers import get_current_user
from services.intelligence_engine import build_public_intelligence_overview
from services.ollama_client import get_ollama_config, ollama_chat
from translations import SUPPORTED_CATEGORIES

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/api/chatbot")

REF_RE = re.compile(r"\bCG-\d{4}-\d{4}\b", re.IGNORECASE)
MAX_MESSAGE_CHARS = 1000
MAX_HISTORY_TURNS = 6


def _get_session_key():
    if "chat_session_key" not in session:
        session["chat_session_key"] = uuid.uuid4().hex
    return session["chat_session_key"]


def _build_complaint_context(user, text: str) -> tuple[str, dict]:
    """Build strictly authorized, PII-free complaint & public intelligence context."""
    lines = []
    auth_notes = {"unauthorized_ref": False, "matched_own_refs": []}

    refs = REF_RE.findall(text or "")
    for ref in refs[:3]:
        ref_up = ref.upper()
        c = Complaint.query.filter_by(reference_id=ref_up).first()
        if not user:
            auth_notes["unauthorized_ref"] = True
            lines.append(f"Reference {ref_up}: Caller is not signed in. Require sign-in before checking specific complaint status.")
        elif not c:
            lines.append(f"Reference {ref_up}: No matching complaint found.")
        elif user.role != "admin" and c.user_id != user.id:
            auth_notes["unauthorized_ref"] = True
            lines.append(f"Reference {ref_up}: Belongs to another citizen. Do NOT disclose any details.")
        else:
            dept_name = c.department.name if c.department else "Unassigned"
            lines.append(
                f"Authorized Reference {c.reference_id}: Title={c.title}, Category={c.category}, "
                f"Status={c.status}, Severity={c.effective_severity}, Department={dept_name}."
            )
            auth_notes["matched_own_refs"].append(
                f"{c.reference_id}: {c.status} ({c.effective_severity}, {dept_name})"
            )

    if user:
        mine = Complaint.query.filter_by(user_id=user.id).order_by(Complaint.created_at.desc()).limit(5).all()
        if mine:
            lines.append("Signed-in user's own recent complaints:")
            for c in mine:
                lines.append(f"- {c.reference_id} ({c.title}): Status={c.status}, Severity={c.effective_severity}")

    all_complaints = Complaint.query.all()
    departments = Department.query.all()
    overview = build_public_intelligence_overview(all_complaints, departments)
    cp = overview["city_progress"]
    lines.append(
        f"Public City Stats: Total={cp['total_complaints']}, Active={cp['active_complaints']}, "
        f"Resolved={cp['resolved_complaints']} ({cp['resolution_rate_pct']}%), "
        f"Approx Hotspots={len(overview['hotspots'])}, Safety Advisories={len(overview['public_safety_advisories'])}."
    )
    auth_notes["city_progress"] = cp
    auth_notes["hotspot_count"] = len(overview["hotspots"])
    return "\n".join(lines), auth_notes


def _load_recent_history(user, skey: str) -> list[dict]:
    """Load bounded recent conversation turns strictly scoped to caller."""
    q = ChatHistory.query
    if user:
        q = q.filter(ChatHistory.user_id == user.id)
    else:
        q = q.filter(ChatHistory.user_id.is_(None), ChatHistory.session_key == skey)
    rows = q.order_by(ChatHistory.created_at.desc()).limit(MAX_HISTORY_TURNS).all()
    rows.reverse()
    return [
        {"role": "assistant" if r.sender == "bot" else "user", "content": (r.content or "")[:400]}
        for r in rows
    ]


def _rule_based_fallback(user_msg: str, auth_notes: dict, lang: str) -> str:
    """Deterministic bilingual fallback grounded in authorized DB facts when Ollama is offline."""
    low = user_msg.lower()
    cp = auth_notes.get("city_progress") or {}

    if auth_notes.get("matched_own_refs"):
        joined = "\n• ".join(auth_notes["matched_own_refs"])
        if lang == "ta":
            return f"சரிபார்க்கப்பட்ட உங்கள் புகார் நிலை:\n• {joined}\n\n(குறிப்பு: Ollama AI ஆஃப்லைனில் உள்ளது; நேரடி தரவுத்தள தகவல் காட்டப்படுகிறது.)"
        return f"Verified complaint status:\n• {joined}\n\n(Note: AI chat is offline; showing verified database status directly.)"

    if auth_notes.get("unauthorized_ref"):
        if lang == "ta":
            return "தனிப்பட்ட புகார் நிலையைப் பார்க்க உங்கள் சொந்தக் கணக்கில் உள்நுழையவும். மற்ற குடிமக்களின் புகார் விவரங்கள் பாதுகாக்கப்பட்டுள்ளன."
        return "Please sign in with your own account to view your complaint status. Other citizens' complaint details are private."

    if any(k in low or k in user_msg for k in ("wire", "spark", "electric", "flood", "manhole", "மின்", "வெள்ளம்", "மேன்ஹோல்")):
        if lang == "ta":
            return (
                "பாதுகாப்பு எச்சரிக்கை (ஆஃப்லைன் வழிகாட்டி):\n"
                "• மின்கம்பி அல்லது தீப்பொறி அருகே செல்லாதீர்கள்; குறைந்தது 10 மீட்டர் தள்ளி இருங்கள்.\n"
                "• வெள்ள நீர் அல்லது திறந்த மேன்ஹோல் பகுதியில் வாகனங்களை இயக்காதீர்கள்.\n"
                "• பாதுகாப்பான இடத்திலிருந்து புகைப்படம் & GPS உடன் 'புகார் பதிவு' பக்கத்தில் பதிவிடுங்கள்."
            )
        return (
            "Hazard Safety Guidance (Offline Fallback):\n"
            "• Keep at least 10 meters away from sparking/downed wires and do not touch wet poles.\n"
            "• Avoid walking or driving through flooded drains or open manholes.\n"
            "• From a safe distance, submit a report with GPS & photo so administrators see the CRITICAL advisory."
        )

    if any(k in low or k in user_msg for k in ("stat", "city", "total", "hotspot", "புள்ளி", "நகர", "மொத்த")):
        if lang == "ta":
            return (
                f"நேரடி நகர நிலை (ஆஃப்லைன் தரவு):\n"
                f"• மொத்த புகார்கள்: {cp.get('total_complaints', 0)} | செயலில்: {cp.get('active_complaints', 0)} | "
                f"தீர்க்கப்பட்டவை: {cp.get('resolved_complaints', 0)} ({cp.get('resolution_rate_pct', 0)}%).\n"
                f"• தோராய ஹாட்ஸ்பாட்கள்: {auth_notes.get('hotspot_count', 0)}."
            )
        return (
            f"Live City Statistics (Offline Fallback):\n"
            f"• Total complaints: {cp.get('total_complaints', 0)} | Active: {cp.get('active_complaints', 0)} | "
            f"Resolved: {cp.get('resolved_complaints', 0)} ({cp.get('resolution_rate_pct', 0)}%).\n"
            f"• Detected hotspot zones: {auth_notes.get('hotspot_count', 0)}."
        )

    if lang == "ta":
        return (
            "வணக்கம்! தற்போது Ollama AI ஆஃப்லைனில் உள்ளது. நேரடி வழிகாட்டல்:\n"
            "• புகார் பதிவு: தலைப்பு, வகை, புகைப்படம் & GPS சேர்த்து 'புகார் பதிவு' பக்கத்தில் சமர்ப்பிக்கவும்.\n"
            "• வகைகள்: சாலை குழிகள், குப்பை, குடிநீர் கசிவு, வடிகால், தெருவிளக்கு, பொது உட்கட்டமைப்பு.\n"
            "• குடிமைப் புள்ளிகள்: புதிய புகார் +10, தீர்வு உறுதி +20, சரிபார்ப்பு +5."
        )
    return (
        "Ollama AI chat is currently offline, so here is verified platform guidance:\n"
        "• Report an issue: Open Report Complaint, attach a photo & GPS (or map pin), choose a category, and submit.\n"
        f"• Categories: {', '.join(SUPPORTED_CATEGORIES)}.\n"
        "• Track your own status: Sign in and share your CG-YYYY-NNNN reference ID or open My Reports.\n"
        "• Civic Points: +10 valid report, +20 verified resolved issue, +5 helpful verification."
    )


@chatbot_bp.get("/history")
def history():
    user = get_current_user()
    skey = _get_session_key()
    q = ChatHistory.query
    if user:
        q = q.filter(ChatHistory.user_id == user.id)
    else:
        q = q.filter(ChatHistory.user_id.is_(None), ChatHistory.session_key == skey)
    rows = q.order_by(ChatHistory.created_at.asc()).limit(40).all()
    return jsonify({"messages": [r.to_dict() for r in rows]})


@chatbot_bp.post("/message")
def send_message():
    data = request.get_json(silent=True) or {}
    user_msg = (data.get("message") or "").strip()
    lang = "ta" if (data.get("language") or session.get("lang", "en")).strip().lower() == "ta" else "en"
    if not user_msg:
        return jsonify({"error": "Message cannot be empty."}), 400
    if len(user_msg) > MAX_MESSAGE_CHARS:
        return jsonify({"error": f"Message cannot exceed {MAX_MESSAGE_CHARS} characters."}), 400

    user = get_current_user()
    skey = _get_session_key()
    db_context, auth_notes = _build_complaint_context(user, user_msg)
    prior_turns = _load_recent_history(user, skey)

    system_prompt = (
        "You are CIVIC GUARD AI, an official helpful bilingual smart-city civic assistant. "
        "You understand and respond fluently in Tamil (தமிழ்) and English. "
        f"Respond in {'clear Tamil (தமிழ்)' if lang == 'ta' else 'clear English'} unless the user explicitly writes in the other language. "
        "Help citizens concisely (2-4 short sentences) with: (1) reporting civic issues with photo & GPS/voice, "
        "(2) selecting categories from "
        f"{', '.join(SUPPORTED_CATEGORIES)}, (3) tracking ONLY their own authorized complaint statuses, "
        "(4) hazard safety advice (live wires, flooding, open manholes), and (5) Civic Points "
        "(+10 valid submission, +20 after verified resolution, +5 helpful verification). "
        "NEVER disclose another citizen's private complaint details, names, emails, phones, or addresses.\n"
        f"Verified Context:\n{db_context}"
    )

    messages = [{"role": "system", "content": system_prompt}, *prior_turns, {"role": "user", "content": user_msg}]

    cfg = get_ollama_config()
    ok, reply, err_code = ollama_chat(
        messages=messages,
        model=cfg["chat_model"],
        temperature=0.35,
        num_predict=240,
    )

    ai_powered = ok
    if not ok:
        reply = _rule_based_fallback(user_msg, auth_notes, lang)

    db.session.add(ChatHistory(user_id=user.id if user else None, session_key=skey, sender="user", language=lang, content=user_msg))
    db.session.add(ChatHistory(user_id=user.id if user else None, session_key=skey, sender="bot", language=lang, content=reply))
    db.session.commit()

    return jsonify({
        "reply": reply,
        "ai_powered": ai_powered,
        "model": cfg["chat_model"] if ai_powered else "rule-fallback",
        "ai_error": None if ai_powered else err_code,
    })
