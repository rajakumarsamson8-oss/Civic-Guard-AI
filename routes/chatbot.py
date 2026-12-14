"""Bilingual (Tamil & English) Civic AI Chatbot API powered by Gemini."""

import os
import re
import uuid
import requests
from flask import Blueprint, jsonify, request, session
from database import db
from models import ChatHistory, Complaint
from routes.helpers import get_current_user
from translations import SUPPORTED_CATEGORIES, msg

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/api/chatbot")

REF_RE = re.compile(r"\bCG-\d{4}-\d{4}\b", re.IGNORECASE)


def _get_session_key():
    if "chat_session_key" not in session:
        session["chat_session_key"] = uuid.uuid4().hex
    return session["chat_session_key"]


def _build_complaint_context(user, text):
    lines = []
    refs = REF_RE.findall(text or "")
    for ref in refs[:3]:
        c = Complaint.query.filter_by(reference_id=ref.upper()).first()
        if c:
            lines.append(
                f"Reference {c.reference_id}: Category={c.category}, Status={c.status}, "
                f"Severity={c.effective_severity}, Department={c.department.name if c.department else 'Unassigned'}."
            )
    if user:
        mine = Complaint.query.filter_by(user_id=user.id).order_by(Complaint.created_at.desc()).limit(5).all()
        if mine:
            lines.append("Signed-in user's recent complaints:")
            for c in mine:
                lines.append(f"- {c.reference_id} ({c.title}): Status={c.status}, Severity={c.effective_severity}")
    return "\n".join(lines)


@chatbot_bp.get("/history")
def history():
    user = get_current_user()
    skey = _get_session_key()
    q = ChatHistory.query
    if user:
        q = q.filter((ChatHistory.user_id == user.id) | (ChatHistory.session_key == skey))
    else:
        q = q.filter(ChatHistory.session_key == skey)
    rows = q.order_by(ChatHistory.created_at.asc()).limit(40).all()
    return jsonify({"messages": [r.to_dict() for r in rows]})


@chatbot_bp.post("/message")
def send_message():
    data = request.get_json(silent=True) or {}
    user_msg = (data.get("message") or "").strip()
    lang = (data.get("language") or session.get("lang", "en")).strip()
    if not user_msg:
        return jsonify({"error": "Message cannot be empty."}), 400

    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return jsonify({"error": msg("gemini_missing", lang)}), 503

    user = get_current_user()
    skey = _get_session_key()
    db_context = _build_complaint_context(user, user_msg)

    system_prompt = (
        "You are CIVIC GUARD AI, an official helpful bilingual smart-city civic assistant. "
        "You understand and respond fluently in Tamil (தமிழ்) and English. "
        "Match the user's language (if the user writes in Tamil or selects Tamil, respond in clear Tamil; if English, respond in clear English). "
        "Help citizens with: (1) how to report civic issues with photo & GPS, (2) choosing the right category from "
        f"{', '.join(SUPPORTED_CATEGORIES)}, (3) checking complaint status using reference IDs, (4) explaining the 7-step workflow "
        "and before-and-after verification, and (5) explaining Civic Points (+10 valid report, +20 verified resolved issue, +5 helpful verification). "
        "Do not invent fake complaint statuses. Use ONLY the verified database context provided below when reporting status.\n"
        f"Verified DB Context:\n{db_context or 'No specific complaint matched in this query.'}"
    )

    model_name = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    try:
        resp = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent",
            params={"key": api_key},
            json={
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_msg}]}],
                "generationConfig": {"temperature": 0.4, "maxOutputTokens": 600},
            },
            timeout=25,
        )
        if resp.status_code != 200:
            return jsonify({"error": f"Gemini Chatbot API returned HTTP {resp.status_code}."}), 502

        candidates = resp.json().get("candidates") or []
        if not candidates:
            return jsonify({"error": "Gemini Chatbot returned an empty response."}), 502
        reply = "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", [])).strip()
        if not reply:
            return jsonify({"error": "Gemini Chatbot did not produce text."}), 502

        db.session.add(ChatHistory(user_id=user.id if user else None, session_key=skey, sender="user", language=lang, content=user_msg))
        db.session.add(ChatHistory(user_id=user.id if user else None, session_key=skey, sender="bot", language=lang, content=reply))
        db.session.commit()

        return jsonify({"reply": reply})
    except requests.RequestException as exc:
        return jsonify({"error": f"Failed to reach Gemini Chatbot service: {exc}"}), 502
