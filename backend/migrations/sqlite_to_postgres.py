"""Idempotent, dry-run-first database migration tool for CIVIC GUARD AI.

Migrates records from the local SQLite database (civic_guard.db) to a target
PostgreSQL (e.g. Neon) or SQLite database without modifying the source SQLite file.

Safety guarantees:
- Opens source SQLite in strict read-only URI mode (?mode=ro).
- Defaults to DRY-RUN mode (zero writes to target database).
- Requires explicit --execute + confirmation (--confirm-write or interactive 'YES').
- Idempotent across partial or repeated runs via natural-key lookups & FK mapping.
- Never silently drops failures: every failed record is captured and reported.
- Resets PostgreSQL SERIAL sequences after migration.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import sqlite3
import sys

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import db  # noqa: E402
from models import (  # noqa: E402
    AIAnalysisResult,
    AdminAction,
    ChatHistory,
    CivicPoint,
    Complaint,
    ComplaintImage,
    ComplaintStatusHistory,
    ComplaintVerification,
    Department,
    Notification,
    PointTransaction,
    User,
)

MIGRATION_TABLES = [
    "users",
    "departments",
    "complaints",
    "complaint_images",
    "ai_analysis_results",
    "complaint_verifications",
    "complaint_status_history",
    "civic_points",
    "point_transactions",
    "notifications",
    "admin_actions",
    "chat_history",
]


def normalize_target_url(raw_url: str) -> str:
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    if raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        return raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw_url


def _parse_dt(val):
    if val is None or isinstance(val, datetime):
        return val
    s = str(val).strip()
    if not s:
        return None
    # Handle SQLite 'YYYY-MM-DD HH:MM:SS.ffffff' or ISO format
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_bool(val, default=False):
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    return str(val).strip().lower() in ("1", "true", "t", "yes")


def open_source_readonly(source_path: str | Path) -> sqlite3.Connection:
    resolved = Path(source_path).resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {resolved}")
    conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _fetch_source_rows(conn: sqlite3.Connection, table_name: str) -> list[dict]:
    cur = conn.cursor()
    exists = cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    if not exists:
        return []
    rows = cur.execute(f"SELECT * FROM {table_name}").fetchall()
    return [dict(r) for r in rows]


def reset_postgres_sequences(target_engine, tables: list[str] | None = None) -> list[dict]:
    """Reset PostgreSQL SERIAL/IDENTITY sequences so future inserts never collide."""
    if target_engine.dialect.name != "postgresql":
        return []
    results = []
    allowed = set(MIGRATION_TABLES)
    with target_engine.begin() as conn:
        for tbl in (tables or MIGRATION_TABLES):
            if tbl not in allowed:
                continue
            seq_sql = text(
                f"SELECT setval(pg_get_serial_sequence(:tbl, 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {tbl}), 1), "
                f"(SELECT COUNT(*) > 0 FROM {tbl}))"
            )
            row = conn.execute(seq_sql, {"tbl": tbl}).fetchone()
            results.append({"table": tbl, "sequence_value": row[0] if row else None})
    return results


def _safe_target_count(session: Session, model_cls, target_tables: set[str]) -> int:
    if model_cls.__tablename__ not in target_tables:
        return 0
    return session.query(model_cls).count()


def run_migration(
    source_path: str | Path,
    target_url: str,
    execute: bool = False,
) -> dict:
    """Inspect or execute an idempotent migration from SQLite to target_url.

    When execute=False (default), runs strictly in DRY-RUN mode with zero writes.
    """
    src_conn = open_source_readonly(source_path)
    norm_target = normalize_target_url(target_url)
    target_engine = create_engine(norm_target)

    report = {
        "mode": "EXECUTE" if execute else "DRY-RUN",
        "source_path": str(Path(source_path).resolve()),
        "target_dialect": target_engine.dialect.name,
        "tables": {},
        "skipped": {},
        "failed": {},
        "errors": [],
        "sequences_reset": [],
        "integrity": None,
    }

    try:
        if execute:
            db.Model.metadata.create_all(target_engine)

        target_tables = set(inspect(target_engine).get_table_names())
        source_data = {tbl: _fetch_source_rows(src_conn, tbl) for tbl in MIGRATION_TABLES}

        for tbl in MIGRATION_TABLES:
            report["tables"][tbl] = {
                "source_count": len(source_data[tbl]),
                "target_before": 0,
                "inserted": 0,
                "skipped": 0,
                "failed": 0,
                "target_after": 0,
            }
            report["skipped"][tbl] = 0
            report["failed"][tbl] = 0

        with Session(target_engine) as session:
            model_by_table = {
                "users": User,
                "departments": Department,
                "complaints": Complaint,
                "complaint_images": ComplaintImage,
                "ai_analysis_results": AIAnalysisResult,
                "complaint_verifications": ComplaintVerification,
                "complaint_status_history": ComplaintStatusHistory,
                "civic_points": CivicPoint,
                "point_transactions": PointTransaction,
                "notifications": Notification,
                "admin_actions": AdminAction,
                "chat_history": ChatHistory,
            }
            for tbl, cls in model_by_table.items():
                report["tables"][tbl]["target_before"] = _safe_target_count(session, cls, target_tables)

            user_map: dict[int, int] = {}
            dept_map: dict[int, int] = {}
            complaint_map: dict[int, int] = {}

            def record_insert(tbl: str, src_id, build_fn):
                try:
                    if execute:
                        with session.begin_nested():
                            obj = build_fn()
                            session.add(obj)
                            session.flush()
                        report["tables"][tbl]["inserted"] += 1
                        return obj
                    else:
                        # Validate payload construction in dry-run without writing
                        build_fn()
                        report["tables"][tbl]["inserted"] += 1
                        return None
                except Exception as exc:
                    report["tables"][tbl]["failed"] += 1
                    report["failed"][tbl] += 1
                    report["errors"].append({
                        "table": tbl,
                        "source_id": src_id,
                        "error": str(exc),
                    })
                    return None

            def record_skip(tbl: str):
                report["tables"][tbl]["skipped"] += 1
                report["skipped"][tbl] += 1

            # 1. Users
            existing_users = (
                {u.email.lower(): u for u in session.query(User).all()}
                if "users" in target_tables
                else {}
            )
            dry_users_by_src = {}
            for idx, r in enumerate(source_data["users"], start=1):
                email = (r.get("email") or "").strip().lower()
                if email in existing_users:
                    user_map[r["id"]] = existing_users[email].id
                    record_skip("users")
                    continue
                if not email or not r.get("password_hash") or not r.get("full_name"):
                    record_insert("users", r.get("id"), lambda: (_ for _ in ()).throw(ValueError("Missing required user fields (email/full_name/password_hash)")))
                    continue

                def _build_user(row=r, em=email):
                    return User(
                        full_name=row["full_name"],
                        email=em,
                        phone=row.get("phone"),
                        password_hash=row["password_hash"],
                        role=row.get("role") or "citizen",
                        preferred_language=row.get("preferred_language") or "en",
                        preferred_theme=row.get("preferred_theme") or "dark",
                        is_active=_parse_bool(row.get("is_active"), True),
                        created_at=_parse_dt(row.get("created_at")),
                    )

                obj = record_insert("users", r.get("id"), _build_user)
                if execute and obj is not None:
                    user_map[r["id"]] = obj.id
                    existing_users[email] = obj
                elif not execute:
                    # Synthetic dry-run mapping so downstream FK checks work in dry-run
                    user_map[r["id"]] = -idx
                    dry_users_by_src[email] = -idx

            # Second pass for created_by_admin_id on users
            if execute:
                for r in source_data["users"]:
                    creator_src = r.get("created_by_admin_id")
                    if creator_src and r["id"] in user_map and creator_src in user_map:
                        u_obj = session.get(User, user_map[r["id"]])
                        if u_obj and u_obj.created_by_admin_id is None:
                            u_obj.created_by_admin_id = user_map[creator_src]

            # 2. Departments
            existing_depts = (
                {d.name: d for d in session.query(Department).all()}
                if "departments" in target_tables
                else {}
            )
            for idx, r in enumerate(source_data["departments"], start=1):
                name = (r.get("name") or "").strip()
                if name in existing_depts:
                    dept_map[r["id"]] = existing_depts[name].id
                    record_skip("departments")
                    continue
                if not name:
                    record_insert("departments", r.get("id"), lambda: (_ for _ in ()).throw(ValueError("Missing department name")))
                    continue

                def _build_dept(row=r, dname=name):
                    return Department(
                        name=dname,
                        description=row.get("description"),
                        contact_email=row.get("contact_email"),
                    )

                obj = record_insert("departments", r.get("id"), _build_dept)
                if execute and obj is not None:
                    dept_map[r["id"]] = obj.id
                    existing_depts[name] = obj
                elif not execute:
                    dept_map[r["id"]] = -idx

            # 3. Complaints
            existing_complaints = (
                {c.reference_id: c for c in session.query(Complaint).all()}
                if "complaints" in target_tables
                else {}
            )
            for idx, r in enumerate(source_data["complaints"], start=1):
                ref = (r.get("reference_id") or "").strip()
                if ref in existing_complaints:
                    complaint_map[r["id"]] = existing_complaints[ref].id
                    record_skip("complaints")
                    continue

                def _build_complaint(row=r, ref_id=ref):
                    if not ref_id:
                        raise ValueError("Missing complaint reference_id")
                    mapped_uid = user_map.get(row["user_id"])
                    if mapped_uid is None:
                        raise ValueError(f"Unmapped complaint user_id={row.get('user_id')}")
                    mapped_dept = dept_map.get(row["department_id"]) if row.get("department_id") is not None else None
                    if row.get("department_id") is not None and mapped_dept is None:
                        raise ValueError(f"Unmapped complaint department_id={row.get('department_id')}")
                    mapped_ovr_by = user_map.get(row["severity_overridden_by"]) if row.get("severity_overridden_by") is not None else None
                    mapped_adm = user_map.get(row["assigned_admin_id"]) if row.get("assigned_admin_id") is not None else None
                    return Complaint(
                        reference_id=ref_id,
                        user_id=mapped_uid,
                        department_id=mapped_dept,
                        title=row["title"],
                        category=row["category"],
                        description=row["description"],
                        latitude=float(row["latitude"]),
                        longitude=float(row["longitude"]),
                        address=row.get("address"),
                        status=row.get("status") or "Submitted",
                        ai_severity=row.get("ai_severity"),
                        admin_severity_override=row.get("admin_severity_override"),
                        severity_override_reason=row.get("severity_override_reason"),
                        severity_overridden_by=mapped_ovr_by,
                        possible_duplicate_of=row.get("possible_duplicate_of"),
                        is_duplicate=_parse_bool(row.get("is_duplicate"), False),
                        admin_notes=row.get("admin_notes"),
                        rejected_reason=row.get("rejected_reason"),
                        assigned_admin_id=mapped_adm,
                        repair_uploaded_at=_parse_dt(row.get("repair_uploaded_at")),
                        resolved_at=_parse_dt(row.get("resolved_at")),
                        created_at=_parse_dt(row.get("created_at")),
                        updated_at=_parse_dt(row.get("updated_at")),
                    )

                obj = record_insert("complaints", r.get("id"), _build_complaint)
                if execute and obj is not None:
                    complaint_map[r["id"]] = obj.id
                    existing_complaints[ref] = obj
                elif not execute:
                    complaint_map[r["id"]] = -idx

            # 4. Complaint Images
            existing_imgs = (
                {(img.complaint_id, img.image_type, img.filename) for img in session.query(ComplaintImage).all()}
                if "complaint_images" in target_tables
                else set()
            )
            for r in source_data["complaint_images"]:
                mapped_cid = complaint_map.get(r["complaint_id"])
                key = (mapped_cid, r.get("image_type"), r.get("filename"))
                if mapped_cid is not None and key in existing_imgs:
                    record_skip("complaint_images")
                    continue

                def _build_img(row=r):
                    cid = complaint_map.get(row["complaint_id"])
                    uid = user_map.get(row["uploaded_by"])
                    if cid is None or uid is None:
                        raise ValueError(f"Unmapped FK in complaint_images (complaint_id={row.get('complaint_id')}, uploaded_by={row.get('uploaded_by')})")
                    return ComplaintImage(
                        complaint_id=cid,
                        image_type=row["image_type"],
                        filename=row["filename"],
                        uploaded_by=uid,
                        uploaded_at=_parse_dt(row.get("uploaded_at")),
                    )

                obj = record_insert("complaint_images", r.get("id"), _build_img)
                if execute and obj is not None:
                    existing_imgs.add((obj.complaint_id, obj.image_type, obj.filename))

            # 5. AI Analysis Results
            existing_ai = (
                {a.complaint_id for a in session.query(AIAnalysisResult).all()}
                if "ai_analysis_results" in target_tables
                else set()
            )
            for r in source_data["ai_analysis_results"]:
                mapped_cid = complaint_map.get(r["complaint_id"])
                if mapped_cid is not None and mapped_cid in existing_ai:
                    record_skip("ai_analysis_results")
                    continue

                def _build_ai(row=r):
                    cid = complaint_map.get(row["complaint_id"])
                    if cid is None:
                        raise ValueError(f"Unmapped complaint_id={row.get('complaint_id')} in ai_analysis_results")
                    return AIAnalysisResult(
                        complaint_id=cid,
                        analyzed=_parse_bool(row.get("analyzed"), False),
                        detected_issue=row.get("detected_issue"),
                        ai_description=row.get("ai_description"),
                        confidence=row.get("confidence"),
                        recommended_action=row.get("recommended_action"),
                        suggested_category=row.get("suggested_category"),
                        severity=row.get("severity"),
                        severity_reason=row.get("severity_reason"),
                        suggested_priority=row.get("suggested_priority"),
                        recommended_response=row.get("recommended_response"),
                        created_at=_parse_dt(row.get("created_at")),
                    )

                obj = record_insert("ai_analysis_results", r.get("id"), _build_ai)
                if execute and obj is not None:
                    existing_ai.add(obj.complaint_id)

            # 6. Complaint Verifications
            existing_vers = (
                {(v.complaint_id, v.verifier_id, v.decision, str(v.verified_at)) for v in session.query(ComplaintVerification).all()}
                if "complaint_verifications" in target_tables
                else set()
            )
            for r in source_data["complaint_verifications"]:
                mapped_cid = complaint_map.get(r["complaint_id"])
                mapped_vid = user_map.get(r["verifier_id"])
                v_dt = _parse_dt(r.get("verified_at"))
                key = (mapped_cid, mapped_vid, r.get("decision"), str(v_dt))
                if mapped_cid is not None and key in existing_vers:
                    record_skip("complaint_verifications")
                    continue

                def _build_ver(row=r, dt=v_dt):
                    cid = complaint_map.get(row["complaint_id"])
                    vid = user_map.get(row["verifier_id"])
                    if cid is None or vid is None:
                        raise ValueError(f"Unmapped FK in complaint_verifications (complaint_id={row.get('complaint_id')}, verifier_id={row.get('verifier_id')})")
                    approver_id = user_map.get(row["admin_approver_id"]) if row.get("admin_approver_id") is not None else None
                    return ComplaintVerification(
                        complaint_id=cid,
                        verifier_id=vid,
                        decision=row["decision"],
                        notes=row.get("notes"),
                        ai_repair_status=row.get("ai_repair_status"),
                        ai_repair_confidence=row.get("ai_repair_confidence"),
                        ai_repair_summary=row.get("ai_repair_summary"),
                        admin_approved=_parse_bool(row.get("admin_approved"), False),
                        admin_approver_id=approver_id,
                        admin_approved_at=_parse_dt(row.get("admin_approved_at")),
                        verified_at=dt,
                    )

                obj = record_insert("complaint_verifications", r.get("id"), _build_ver)
                if execute and obj is not None:
                    existing_vers.add((obj.complaint_id, obj.verifier_id, obj.decision, str(obj.verified_at)))

            # 7. Complaint Status History
            existing_hist = (
                {(h.complaint_id, h.new_status, str(h.created_at)) for h in session.query(ComplaintStatusHistory).all()}
                if "complaint_status_history" in target_tables
                else set()
            )
            for r in source_data["complaint_status_history"]:
                mapped_cid = complaint_map.get(r["complaint_id"])
                c_dt = _parse_dt(r.get("created_at"))
                key = (mapped_cid, r.get("new_status"), str(c_dt))
                if mapped_cid is not None and key in existing_hist:
                    record_skip("complaint_status_history")
                    continue

                def _build_hist(row=r, dt=c_dt):
                    cid = complaint_map.get(row["complaint_id"])
                    if cid is None:
                        raise ValueError(f"Unmapped complaint_id={row.get('complaint_id')} in complaint_status_history")
                    cb = user_map.get(row["changed_by"]) if row.get("changed_by") is not None else None
                    return ComplaintStatusHistory(
                        complaint_id=cid,
                        old_status=row.get("old_status"),
                        new_status=row["new_status"],
                        changed_by=cb,
                        actor_role=row.get("actor_role"),
                        notes=row.get("notes"),
                        created_at=dt,
                    )

                obj = record_insert("complaint_status_history", r.get("id"), _build_hist)
                if execute and obj is not None:
                    existing_hist.add((obj.complaint_id, obj.new_status, str(obj.created_at)))

            # 8. Civic Points (never double-add)
            existing_cp = (
                {cp.user_id for cp in session.query(CivicPoint).all()}
                if "civic_points" in target_tables
                else set()
            )
            for r in source_data["civic_points"]:
                mapped_uid = user_map.get(r["user_id"])
                if mapped_uid is not None and mapped_uid in existing_cp:
                    record_skip("civic_points")
                    continue

                def _build_cp(row=r):
                    uid = user_map.get(row["user_id"])
                    if uid is None:
                        raise ValueError(f"Unmapped user_id={row.get('user_id')} in civic_points")
                    return CivicPoint(
                        user_id=uid,
                        total_points=int(row["total_points"]),
                        monthly_points=int(row["monthly_points"]),
                        updated_at=_parse_dt(row.get("updated_at")),
                    )

                obj = record_insert("civic_points", r.get("id"), _build_cp)
                if execute and obj is not None:
                    existing_cp.add(obj.user_id)

            # 9. Point Transactions (enforces unique (user_id, action_type, complaint_id))
            existing_ptx = (
                {(t.user_id, t.action_type, t.complaint_id) for t in session.query(PointTransaction).all()}
                if "point_transactions" in target_tables
                else set()
            )
            for r in source_data["point_transactions"]:
                mapped_uid = user_map.get(r["user_id"])
                mapped_cid = complaint_map.get(r["complaint_id"]) if r.get("complaint_id") is not None else None
                key = (mapped_uid, r.get("action_type"), mapped_cid)
                if mapped_uid is not None and key in existing_ptx:
                    record_skip("point_transactions")
                    continue

                def _build_ptx(row=r):
                    uid = user_map.get(row["user_id"])
                    if uid is None:
                        raise ValueError(f"Unmapped user_id={row.get('user_id')} in point_transactions")
                    cid = complaint_map.get(row["complaint_id"]) if row.get("complaint_id") is not None else None
                    if row.get("complaint_id") is not None and cid is None:
                        raise ValueError(f"Unmapped complaint_id={row.get('complaint_id')} in point_transactions")
                    return PointTransaction(
                        user_id=uid,
                        complaint_id=cid,
                        action_type=row["action_type"],
                        points=int(row["points"]),
                        reason=row["reason"],
                        created_at=_parse_dt(row.get("created_at")),
                    )

                obj = record_insert("point_transactions", r.get("id"), _build_ptx)
                if execute and obj is not None:
                    existing_ptx.add((obj.user_id, obj.action_type, obj.complaint_id))

            # 10. Notifications
            existing_notifs = (
                {(n.user_id, n.complaint_id, n.title, str(n.created_at)) for n in session.query(Notification).all()}
                if "notifications" in target_tables
                else set()
            )
            for r in source_data["notifications"]:
                mapped_uid = user_map.get(r["user_id"])
                mapped_cid = complaint_map.get(r["complaint_id"]) if r.get("complaint_id") is not None else None
                c_dt = _parse_dt(r.get("created_at"))
                key = (mapped_uid, mapped_cid, r.get("title"), str(c_dt))
                if mapped_uid is not None and key in existing_notifs:
                    record_skip("notifications")
                    continue

                def _build_notif(row=r, dt=c_dt):
                    uid = user_map.get(row["user_id"])
                    if uid is None:
                        raise ValueError(f"Unmapped user_id={row.get('user_id')} in notifications")
                    cid = complaint_map.get(row["complaint_id"]) if row.get("complaint_id") is not None else None
                    return Notification(
                        user_id=uid,
                        complaint_id=cid,
                        title=row["title"],
                        message=row["message"],
                        notification_type=row.get("notification_type") or "status_update",
                        is_read=_parse_bool(row.get("is_read"), False),
                        created_at=dt,
                    )

                obj = record_insert("notifications", r.get("id"), _build_notif)
                if execute and obj is not None:
                    existing_notifs.add((obj.user_id, obj.complaint_id, obj.title, str(obj.created_at)))

            # 11. Admin Actions
            existing_actions = (
                {(a.admin_id, a.action_type, a.complaint_id, a.target_user_id, str(a.created_at)) for a in session.query(AdminAction).all()}
                if "admin_actions" in target_tables
                else set()
            )
            for r in source_data["admin_actions"]:
                mapped_aid = user_map.get(r["admin_id"])
                mapped_cid = complaint_map.get(r["complaint_id"]) if r.get("complaint_id") is not None else None
                mapped_tuid = user_map.get(r["target_user_id"]) if r.get("target_user_id") is not None else None
                c_dt = _parse_dt(r.get("created_at"))
                key = (mapped_aid, r.get("action_type"), mapped_cid, mapped_tuid, str(c_dt))
                if mapped_aid is not None and key in existing_actions:
                    record_skip("admin_actions")
                    continue

                def _build_act(row=r, dt=c_dt):
                    aid = user_map.get(row["admin_id"])
                    if aid is None:
                        raise ValueError(f"Unmapped admin_id={row.get('admin_id')} in admin_actions")
                    cid = complaint_map.get(row["complaint_id"]) if row.get("complaint_id") is not None else None
                    tuid = user_map.get(row["target_user_id"]) if row.get("target_user_id") is not None else None
                    return AdminAction(
                        admin_id=aid,
                        complaint_id=cid,
                        target_user_id=tuid,
                        action_type=row["action_type"],
                        details=row.get("details"),
                        created_at=dt,
                    )

                obj = record_insert("admin_actions", r.get("id"), _build_act)
                if execute and obj is not None:
                    existing_actions.add((obj.admin_id, obj.action_type, obj.complaint_id, obj.target_user_id, str(obj.created_at)))

            # 12. Chat History
            existing_chats = (
                {(ch.session_key, ch.sender, str(ch.created_at), ch.content) for ch in session.query(ChatHistory).all()}
                if "chat_history" in target_tables
                else set()
            )
            for r in source_data["chat_history"]:
                c_dt = _parse_dt(r.get("created_at"))
                key = (r.get("session_key"), r.get("sender"), str(c_dt), r.get("content"))
                if key in existing_chats:
                    record_skip("chat_history")
                    continue

                def _build_chat(row=r, dt=c_dt):
                    uid = user_map.get(row["user_id"]) if row.get("user_id") is not None else None
                    return ChatHistory(
                        user_id=uid,
                        session_key=row["session_key"],
                        sender=row["sender"],
                        language=row.get("language") or "en",
                        content=row["content"],
                        created_at=dt,
                    )

                obj = record_insert("chat_history", r.get("id"), _build_chat)
                if execute and obj is not None:
                    existing_chats.add((obj.session_key, obj.sender, str(obj.created_at), obj.content))

            if execute:
                session.commit()
                report["sequences_reset"] = reset_postgres_sequences(target_engine)
                for tbl, cls in model_by_table.items():
                    report["tables"][tbl]["target_after"] = _safe_target_count(session, cls, target_tables)
                report["integrity"] = verify_integrity(source_data, session)
            else:
                session.rollback()
                for tbl, cls in model_by_table.items():
                    report["tables"][tbl]["target_after"] = report["tables"][tbl]["target_before"]

        return report
    finally:
        src_conn.close()
        target_engine.dispose()


def verify_integrity(source_data: dict, session: Session) -> dict:
    """Verify counts, password hashes, images, status history, Civic Points, and FK integrity."""
    checks = {
        "counts_match": True,
        "password_hashes_preserved": True,
        "images_preserved": True,
        "status_history_preserved": True,
        "civic_points_preserved": True,
        "fk_integrity_ok": True,
        "mismatches": [],
    }

    model_by_table = {
        "users": User,
        "departments": Department,
        "complaints": Complaint,
        "complaint_images": ComplaintImage,
        "ai_analysis_results": AIAnalysisResult,
        "complaint_verifications": ComplaintVerification,
        "complaint_status_history": ComplaintStatusHistory,
        "civic_points": CivicPoint,
        "point_transactions": PointTransaction,
        "notifications": Notification,
        "admin_actions": AdminAction,
        "chat_history": ChatHistory,
    }
    for tbl, cls in model_by_table.items():
        tgt_cnt = session.query(cls).count()
        src_cnt = len(source_data[tbl])
        if tgt_cnt < src_cnt:
            checks["counts_match"] = False
            checks["mismatches"].append(f"Table {tbl} count mismatch: source={src_cnt}, target={tgt_cnt}")

    target_users = {u.email.lower(): u for u in session.query(User).all()}
    for r in source_data["users"]:
        tu = target_users.get((r.get("email") or "").strip().lower())
        if not tu or tu.password_hash != r.get("password_hash"):
            checks["password_hashes_preserved"] = False
            checks["mismatches"].append(f"User password hash mismatch for {r.get('email')}")

    target_imgs = {(i.image_type, i.filename) for i in session.query(ComplaintImage).all()}
    for r in source_data["complaint_images"]:
        if (r.get("image_type"), r.get("filename")) not in target_imgs:
            checks["images_preserved"] = False
            checks["mismatches"].append(f"Missing complaint image {r.get('filename')}")

    src_total_pts = sum(int(r.get("total_points") or 0) for r in source_data["civic_points"])
    tgt_total_pts = sum(int(cp.total_points or 0) for cp in session.query(CivicPoint).all())
    if src_total_pts != tgt_total_pts:
        checks["civic_points_preserved"] = False
        checks["mismatches"].append(f"Total civic points mismatch: source={src_total_pts}, target={tgt_total_pts}")

    if session.query(ComplaintStatusHistory).count() < len(source_data["complaint_status_history"]):
        checks["status_history_preserved"] = False
        checks["mismatches"].append("Status history count lower than source")

    # FK integrity checks in target
    user_ids = {u.id for u in session.query(User).all()}
    complaint_ids = {c.id for c in session.query(Complaint).all()}
    for c in session.query(Complaint).all():
        if c.user_id not in user_ids:
            checks["fk_integrity_ok"] = False
            checks["mismatches"].append(f"Orphan complaint {c.reference_id} missing user_id={c.user_id}")
    for img in session.query(ComplaintImage).all():
        if img.complaint_id not in complaint_ids:
            checks["fk_integrity_ok"] = False
            checks["mismatches"].append(f"Orphan complaint image {img.filename}")
    for ptx in session.query(PointTransaction).all():
        if ptx.user_id not in user_ids:
            checks["fk_integrity_ok"] = False
            checks["mismatches"].append(f"Orphan point transaction id={ptx.id}")

    checks["passed"] = (
        checks["counts_match"]
        and checks["password_hashes_preserved"]
        and checks["images_preserved"]
        and checks["status_history_preserved"]
        and checks["civic_points_preserved"]
        and checks["fk_integrity_ok"]
    )
    return checks


def format_report(report: dict) -> str:
    lines = [
        f"=== CIVIC GUARD AI Migration Report ({report['mode']}) ===",
        f"Source: {report['source_path']}",
        f"Target Dialect: {report['target_dialect']}",
        "",
        f"{'Table':<28} {'Src':>5} {'Before':>7} {'Insert':>7} {'Skip':>6} {'Fail':>6} {'After':>7}",
        "-" * 72,
    ]
    for tbl in MIGRATION_TABLES:
        t = report["tables"][tbl]
        lines.append(
            f"{tbl:<28} {t['source_count']:>5} {t['target_before']:>7} "
            f"{t['inserted']:>7} {t['skipped']:>6} {t['failed']:>6} {t['target_after']:>7}"
        )
    if report["errors"]:
        lines.append("\nFailures:")
        for err in report["errors"]:
            lines.append(f"  - [{err['table']} id={err['source_id']}]: {err['error']}")
    if report["integrity"]:
        lines.append(f"\nIntegrity Check Passed: {report['integrity']['passed']}")
        if report["integrity"]["mismatches"]:
            for m in report["integrity"]["mismatches"]:
                lines.append(f"  ! {m}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="CIVIC GUARD AI safe idempotent database migration tool.")
    parser.add_argument(
        "--source",
        default=str(PROJECT_ROOT / "civic_guard.db"),
        help="Path to source SQLite database (opened read-only).",
    )
    parser.add_argument(
        "--target",
        default=os.environ.get("TARGET_DATABASE_URL") or os.environ.get("DATABASE_URL") or "",
        help="Target SQLAlchemy database URL (e.g. postgresql+psycopg://... or sqlite:///...).",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Write changes to target database. Omit for DRY-RUN mode.",
    )
    parser.add_argument(
        "--confirm-write",
        action="store_true",
        help="Non-interactive explicit confirmation required with --execute.",
    )
    args = parser.parse_args(argv)

    if not args.target:
        print("Error: --target (or TARGET_DATABASE_URL / DATABASE_URL) is required.", file=sys.stderr)
        return 2

    if args.execute and not args.confirm_write:
        answer = input(f"Confirm writing migrated records to target '{args.target}'? Type YES to proceed: ").strip()
        if answer != "YES":
            print("Migration aborted: explicit YES confirmation was not provided.")
            return 1

    report = run_migration(source_path=args.source, target_url=args.target, execute=args.execute)
    print(format_report(report))
    if any(v > 0 for v in report["failed"].values()):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
