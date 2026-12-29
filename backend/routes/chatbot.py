"""Context-aware bilingual (Tamil & English) Civic AI Chatbot API."""

import re
import uuid
from flask import Blueprint, jsonify, request, session
from database import db
from models import ChatHistory, Complaint, Department
from routes.helpers import get_current_user
from services.intelligence_engine import build_public_intelligence_overview
from services.ollama_client import get_active_models, ollama_chat
from translations import SUPPORTED_CATEGORIES

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/api/chatbot")

REF_RE = re.compile(r"\bCG-\d{4}-\d{4}\b", re.IGNORECASE)
TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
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
    """Deterministic bilingual fallback grounded in authorized DB facts when AI is offline."""
    low = user_msg.lower()
    cp = auth_notes.get("city_progress") or {}

    if auth_notes.get("matched_own_refs"):
        joined = "\n• ".join(auth_notes["matched_own_refs"])
        if lang == "ta":
            return f"சரிபார்க்கப்பட்ட உங்கள் புகார் நிலை:\n• {joined}\n\n(குறிப்பு: நேரடி வழிகாட்டி மூலம் சரிபார்க்கப்பட்ட தரவுத்தள நிலை காட்டப்படுகிறது.)"
        return f"Verified complaint status:\n• {joined}\n\n(Note: Showing verified database status directly via offline guide.)"

    if auth_notes.get("unauthorized_ref"):
        if lang == "ta":
            return "தனிப்பட்ட புகார் நிலையைப் பார்க்க உங்கள் சொந்தக் கணக்கில் உள்நுழையவும். மற்ற குடிமக்களின் புகார் விவரங்கள் பாதுகாக்கப்பட்டுள்ளன."
        return "Please sign in with your own account to view your complaint status. Other citizens' complaint details are private."

    if any(k in low or k in user_msg for k in ("wire", "spark", "electric", "flood", "manhole", "மின்", "வெள்ளம்", "மேன்ஹோல்")):
        if lang == "ta":
            return (
                "பாதுகாப்பு எச்சரிக்கை (நேரடி வழிகாட்டி):\n"
                "• மின்கம்பி அல்லது தீப்பொறி அருகே செல்லாதீர்கள்; குறைந்தது 10 மீட்டர் தள்ளி இருங்கள்.\n"
                "• வெள்ள நீர் அல்லது திறந்த மேன்ஹோல் பகுதியில் வாகனங்களை இயக்காதீர்கள்.\n"
                "• பாதுகாப்பான இடத்திலிருந்து புகைப்படம் & GPS உடன் 'புகார் பதிவு' பக்கத்தில் பதிவிடுங்கள்."
            )
        return (
            "Hazard Safety Guidance (Offline Guide):\n"
            "• Keep at least 10 meters away from sparking/downed wires and do not touch wet poles.\n"
            "• Avoid walking or driving through flooded drains or open manholes.\n"
            "• From a safe distance, submit a report with GPS & photo so administrators see the CRITICAL advisory."
        )

    if any(k in low or k in user_msg for k in ("severity", "priority", "critical", "urgent", "தீவிரம்", "முன்னுரிமை", "அவசரம்")):
        if lang == "ta":
            return (
                "புகார் தீவிர நிலைகள் (நேரடி வழிகாட்டி):\n"
                "• CRITICAL (அவசரம்): மின்கம்பி அபாயம், திறந்த மேன்ஹோல், பெரும் வெள்ளம் — உடனடி நடவடிக்கை.\n"
                "• HIGH (அதிகம்): ஆழமான சாலை குழி, பெரிய குப்பைக் குவியல், குடிநீர் குழாய் உடைப்பு (24 மணி நேரத்திற்குள்).\n"
                "• MEDIUM / LOW: சாதாரண பராமரிப்பு மற்றும் சிறிய பழுதுகள்."
            )
        return (
            "Complaint Severity Levels (Offline Guide):\n"
            "• CRITICAL: Live wires, open manholes, major flooding — immediate hazard response.\n"
            "• HIGH: Deep potholes, large garbage dumps, broken streetlights, major leaks — urgent 24h target.\n"
            "• MEDIUM / LOW: Standard civic repair and routine ward maintenance."
        )

    if any(k in low or k in user_msg for k in ("stat", "city", "total", "hotspot", "புள்ளி", "நகர", "மொத்த")):
        if lang == "ta":
            return (
                f"நேரடி நகர நிலை (தரவுத்தளத் தகவல்):\n"
                f"• மொத்த புகார்கள்: {cp.get('total_complaints', 0)} | செயலில்: {cp.get('active_complaints', 0)} | "
                f"தீர்க்கப்பட்டவை: {cp.get('resolved_complaints', 0)} ({cp.get('resolution_rate_pct', 0)}%).\n"
                f"• தோராய ஹாட்ஸ்பாட்கள்: {auth_notes.get('hotspot_count', 0)}."
            )
        return (
            f"Live City Statistics (Offline Guide):\n"
            f"• Total complaints: {cp.get('total_complaints', 0)} | Active: {cp.get('active_complaints', 0)} | "
            f"Resolved: {cp.get('resolved_complaints', 0)} ({cp.get('resolution_rate_pct', 0)}%).\n"
            f"• Detected hotspot zones: {auth_notes.get('hotspot_count', 0)}."
        )

    if lang == "ta":
        return (
            "வணக்கம்! சிவிக் AI நேரடி வழிகாட்டல்:\n"
            "• புகார் பதிவு படிகள்: (1) புகைப்படம் இணைக்கவும், (2) வகை & விளக்கம் (அல்லது குரல் உள்ளீடு) சேர்க்கவும், (3) GPS / வரைபடத்தில் இடம் குறிக்கவும், (4) சமர்ப்பிக்கவும்.\n"
            "• வகைகள்: சாலை குழிகள், குப்பை, குடிநீர் கசிவு, வடிகால், தெருவிளக்கு, பொது உட்கட்டமைப்பு.\n"
            "• குடிமைப் புள்ளிகள்: புதிய புகார் +10, தீர்வு உறுதி +20, சரிபார்ப்பு +5."
        )
    return (
        "Civic AI Offline Guide — verified platform help:\n"
        "• How to report: (1) Upload a photo, (2) Pick category & describe (or dictate by voice), (3) Detect GPS or pin the map, (4) Submit.\n"
        f"• Categories: {', '.join(SUPPORTED_CATEGORIES)}.\n"
        "• Track your status: Sign in and share your CG-YYYY-NNNN reference ID or open My Reports.\n"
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
    requested_lang = "ta" if (data.get("language") or session.get("lang", "en")).strip().lower() == "ta" else "en"
    # Never convert Tamil-script questions into English replies even if UI toggle stayed on EN.
    reply_lang = "ta" if (requested_lang == "ta" or TAMIL_CHAR_RE.search(user_msg)) else "en"
    if not user_msg:
        return jsonify({"error": "Message cannot be empty."}), 400
    if len(user_msg) > MAX_MESSAGE_CHARS:
        return jsonify({"error": f"Message cannot exceed {MAX_MESSAGE_CHARS} characters."}), 400

    user = get_current_user()
    skey = _get_session_key()
    db_context, auth_notes = _build_complaint_context(user, user_msg)
    prior_turns = _load_recent_history(user, skey)

    lang_rule = (
        "Reply STRICTLY in natural Tamil (தமிழ்) script only. Do NOT translate the reply into English or reply in English "
        "(only retain complaint reference IDs like CG-2026-0001, numbers, or short severity labels if needed)."
        if reply_lang == "ta"
        else "Reply STRICTLY in clear, friendly English."
    )

    system_prompt = (
        "You are CIVIC GUARD AI, an official helpful bilingual smart-city civic assistant. "
        f"{lang_rule} "
        "Keep answers clear, concise (2-4 sentences), and practical for citizens: "
        "(1) explain reporting steps (upload photo, pick category & description/voice, set GPS/map pin, submit), "
        f"(2) categories ({', '.join(SUPPORTED_CATEGORIES)}) and severity levels (LOW, MEDIUM, HIGH, CRITICAL), "
        "(3) summarize ONLY the signed-in user's authorized complaints from Verified Context — NEVER invent complaint IDs, statuses, dates, or department names, "
        "(4) give hazard safety steps (live wires, flooding, open manholes), and "
        "(5) explain Civic Points (+10 valid submission, +20 verified resolved issue, +5 helpful verification). "
        "NEVER disclose another citizen's private complaint details, names, emails, phones, or addresses.\n"
        f"Verified Context:\n{db_context}"
    )

    messages = [{"role": "system", "content": system_prompt}, *prior_turns, {"role": "user", "content": user_msg}]

    _, chat_model = get_active_models()
    ok, reply, err_code = ollama_chat(
        messages=messages,
        model=chat_model,
        temperature=0.35,
        num_predict=260,
    )

    ai_powered = ok
    if not ok:
        reply = _rule_based_fallback(user_msg, auth_notes, reply_lang)

    db.session.add(ChatHistory(user_id=user.id if user else None, session_key=skey, sender="user", language=reply_lang, content=user_msg))
    db.session.add(ChatHistory(user_id=user.id if user else None, session_key=skey, sender="bot", language=reply_lang, content=reply))
    db.session.commit()

    return jsonify({
        "reply": reply,
        "language": reply_lang,
        "ai_powered": ai_powered,
        "model": chat_model if ai_powered else "rule-fallback",
        "ai_error": None if ai_powered else err_code,
    })
