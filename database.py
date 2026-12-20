"""Database initialization and seeding for CIVIC GUARD AI."""

import os

from flask_sqlalchemy import SQLAlchemy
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


def init_db(app):
    """Create tables and initialize default data."""
    with app.app_context():
        import models  # noqa: F401

        db.create_all()
        seed_departments()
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
    """Create or promote the configured administrator account."""
    from models import User, CivicPoint

    admin_email = (
        os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or ""
    ).strip().lower()

    admin_password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or ""

    if not admin_email or not admin_password:
        print("Admin setup skipped: credentials missing in .env")
        return

    admin = User.query.filter_by(email=admin_email).first()

    if admin:
        admin.role = "admin"
        print("Existing account promoted to administrator:", admin_email)
    else:
        admin = User(
            full_name=os.environ.get(
                "BOOTSTRAP_ADMIN_NAME",
                "Municipal Administrator",
            ),
            email=admin_email,
            password_hash=generate_password_hash(admin_password),
            role="admin",
            preferred_language="en",
            preferred_theme="dark",
        )

        db.session.add(admin)
        db.session.flush()

        print("New administrator account created:", admin_email)

    if not admin.civic_point_summary:
        db.session.add(
            CivicPoint(
                user_id=admin.id,
                total_points=0,
                monthly_points=0,
            )
        )

    db.session.commit()