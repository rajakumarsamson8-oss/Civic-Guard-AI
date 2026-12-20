"""Database initialization, safe additive migrations, and seeding for CIVIC GUARD AI."""

import os
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash

db = SQLAlchemy()

DEFAULT_DEPARTMENTS = [
    (
        "Roads & Highways",
        "Potholes, road cave-ins, pavement and footpath repairs",
        "roads@smartcity.gov",
    ),
    (
        "Solid Waste Management",
        "Garbage collection, illegal dumping, street sanitation",
        "sanitation@smartcity.gov",
    ),
    (
        "Water Supply & Metro Water",
        "Potable water pipe leaks, burst mains, contamination",
        "water@smartcity.gov",
    ),
    (
        "Stormwater & Drainage",
        "Blocked drains, sewage overflow, waterlogging",
        "drainage@smartcity.gov",
    ),
    (
        "Electrical & Streetlights",
        "Faulty streetlamps, exposed wiring, dark zones",
        "lighting@smartcity.gov",
    ),
    (
        "Public Works & Infrastructure",
        "Bus shelters, parks, signage, railings, civic buildings",
        "pwd@smartcity.gov",
    ),
]


def _add_column_if_missing(table_name: str, column_name: str, ddl_type: str):
    """Safely add a column to an existing table without dropping or altering existing rows."""
    inspector = inspect(db.engine)
    if table_name not in inspector.get_table_names():
        return
    existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
    if column_name not in existing_cols:
        db.session.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {ddl_type}"))


def run_safe_migrations():
    """Apply additive schema migrations for existing SQLite / PostgreSQL databases."""
    _add_column_if_missing("users", "is_active", "BOOLEAN NOT NULL DEFAULT TRUE")
    _add_column_if_missing("users", "created_by_admin_id", "INTEGER")
    _add_column_if_missing("complaints", "rejected_reason", "TEXT")
    _add_column_if_missing("complaint_verifications", "ai_repair_status", "VARCHAR(30)")
    _add_column_if_missing("complaint_verifications", "ai_repair_confidence", "FLOAT")
    _add_column_if_missing("complaint_verifications", "ai_repair_summary", "TEXT")
    _add_column_if_missing("complaint_verifications", "admin_approved", "BOOLEAN NOT NULL DEFAULT FALSE")
    _add_column_if_missing("complaint_verifications", "admin_approver_id", "INTEGER")
    _add_column_if_missing("complaint_verifications", "admin_approved_at", "TIMESTAMP")
    db.session.commit()


def backfill_status_history():
    """Ensure every existing complaint has at least an initial timeline entry."""
    from models import Complaint, ComplaintStatusHistory

    existing_ids = {
        row[0]
        for row in db.session.query(ComplaintStatusHistory.complaint_id).distinct().all()
    }
    complaints = Complaint.query.all()
    added = 0
    for c in complaints:
        if c.id not in existing_ids:
            db.session.add(
                ComplaintStatusHistory(
                    complaint_id=c.id,
                    old_status=None,
                    new_status=c.status,
                    changed_by=c.user_id,
                    actor_role="citizen",
                    notes="Initial complaint record migrated.",
                    created_at=c.created_at,
                )
            )
            added += 1
    if added:
        db.session.commit()


def init_db(app):
    """Create tables, run additive migrations safely, and seed defaults."""
    with app.app_context():
        import models  # noqa: F401

        db.create_all()
        run_safe_migrations()
        seed_departments()
        backfill_status_history()
        ensure_bootstrap_admin()


def seed_departments():
    """Insert default departments if they do not exist."""
    from models import Department

    for name, description, email in DEFAULT_DEPARTMENTS:
        existing = Department.query.filter_by(name=name).first()
        if not existing:
            db.session.add(
                Department(
                    name=name,
                    description=description,
                    contact_email=email,
                )
            )
    db.session.commit()


def ensure_bootstrap_admin():
    """Create or promote the configured administrator account from environment variables."""
    from models import CivicPoint, User

    admin_email = (os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
    admin_password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or ""

    if not admin_email or not admin_password:
        return

    admin = User.query.filter_by(email=admin_email).first()
    if admin:
        admin.role = "admin"
        admin.is_active = True
    else:
        admin = User(
            full_name=os.environ.get("BOOTSTRAP_ADMIN_NAME", "Municipal Administrator"),
            email=admin_email,
            password_hash=generate_password_hash(admin_password),
            role="admin",
            preferred_language="en",
            preferred_theme="dark",
            is_active=True,
        )
        db.session.add(admin)
        db.session.flush()

    if not admin.civic_point_summary:
        db.session.add(CivicPoint(user_id=admin.id, total_points=0, monthly_points=0))

    db.session.commit()
