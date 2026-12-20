"""SQLAlchemy ORM models for CIVIC GUARD AI (compatible with existing civic_guard.db)."""

from datetime import datetime, timezone
from database import db
from services.media_storage import resolve_image_url


def utcnow():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(32), nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="citizen")  # 'citizen' or 'admin'
    preferred_language = db.Column(db.String(10), nullable=False, default="en")
    preferred_theme = db.Column(db.String(10), nullable=False, default="dark")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_by_admin_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    complaints = db.relationship("Complaint", foreign_keys="Complaint.user_id", back_populates="citizen", lazy="dynamic")
    civic_point_summary = db.relationship("CivicPoint", back_populates="user", uselist=False, cascade="all, delete-orphan")
    point_transactions = db.relationship("PointTransaction", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    verifications = db.relationship("ComplaintVerification", foreign_keys="ComplaintVerification.verifier_id", back_populates="verifier", lazy="dynamic")
    chat_messages = db.relationship("ChatHistory", back_populates="user", lazy="dynamic")
    notifications = db.relationship("Notification", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")

    @property
    def civic_points(self):
        return self.civic_point_summary.total_points if self.civic_point_summary else 0

    def to_dict(self):
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "phone": self.phone,
            "role": self.role,
            "preferred_language": self.preferred_language,
            "preferred_theme": self.preferred_theme,
            "is_active": bool(self.is_active if self.is_active is not None else True),
            "civic_points": self.civic_points,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    contact_email = db.Column(db.String(160), nullable=True)

    complaints = db.relationship("Complaint", back_populates="department", lazy="dynamic")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "contact_email": self.contact_email,
        }


class Complaint(db.Model):
    __tablename__ = "complaints"

    id = db.Column(db.Integer, primary_key=True)
    reference_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=True)

    title = db.Column(db.String(180), nullable=False)
    category = db.Column(db.String(80), nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)

    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    address = db.Column(db.String(255), nullable=True)

    status = db.Column(db.String(40), nullable=False, default="Submitted", index=True)
    ai_severity = db.Column(db.String(20), nullable=True)
    admin_severity_override = db.Column(db.String(20), nullable=True)
    severity_override_reason = db.Column(db.Text, nullable=True)
    severity_overridden_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    possible_duplicate_of = db.Column(db.String(32), nullable=True)
    is_duplicate = db.Column(db.Boolean, default=False, nullable=False)

    admin_notes = db.Column(db.Text, nullable=True)
    rejected_reason = db.Column(db.Text, nullable=True)
    assigned_admin_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    repair_uploaded_at = db.Column(db.DateTime, nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    citizen = db.relationship("User", foreign_keys=[user_id], back_populates="complaints")
    assigned_admin = db.relationship("User", foreign_keys=[assigned_admin_id])
    department = db.relationship("Department", back_populates="complaints")
    images = db.relationship("ComplaintImage", back_populates="complaint", cascade="all, delete-orphan")
    ai_analysis = db.relationship("AIAnalysisResult", back_populates="complaint", uselist=False, cascade="all, delete-orphan")
    verifications = db.relationship("ComplaintVerification", back_populates="complaint", cascade="all, delete-orphan")
    status_history = db.relationship("ComplaintStatusHistory", back_populates="complaint", cascade="all, delete-orphan", order_by="ComplaintStatusHistory.created_at.asc()")

    @property
    def effective_severity(self):
        return (self.admin_severity_override or self.ai_severity or "MEDIUM").upper()

    def to_dict(self, include_citizen=True, include_timeline=False):
        before_img = next((img for img in self.images if img.image_type == "before"), None)
        after_img = next((img for img in self.images if img.image_type == "after"), None)
        latest_ver = self.verifications[-1] if self.verifications else None

        payload = {
            "id": self.id,
            "reference_id": self.reference_id,
            "user_id": self.user_id,
            "citizen_name": self.citizen.full_name if include_citizen and self.citizen else None,
            "citizen_email": self.citizen.email if include_citizen and self.citizen else None,
            "department_id": self.department_id,
            "department_name": self.department.name if self.department else None,
            "title": self.title,
            "category": self.category,
            "description": self.description,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "address": self.address,
            "status": self.status,
            "ai_severity": self.ai_severity,
            "admin_severity_override": self.admin_severity_override,
            "effective_severity": self.effective_severity,
            "severity_override_reason": self.severity_override_reason,
            "ai_severity_reason": self.ai_analysis.severity_reason if self.ai_analysis else None,
            "ai_detected_issue": self.ai_analysis.detected_issue if self.ai_analysis else None,
            "ai_analysis": self.ai_analysis.to_dict() if self.ai_analysis else None,
            "possible_duplicate_of": self.possible_duplicate_of,
            "is_duplicate": self.is_duplicate,
            "admin_notes": self.admin_notes,
            "rejected_reason": self.rejected_reason,
            "admin_handler_name": self.assigned_admin.full_name if self.assigned_admin else None,
            "before_image_url": resolve_image_url(before_img.filename) if before_img else None,
            "after_image_url": resolve_image_url(after_img.filename) if after_img else None,
            "repair_uploaded_at": self.repair_uploaded_at.isoformat() if self.repair_uploaded_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "verification_status": latest_ver.decision if latest_ver else ("Awaiting Review" if self.status == "Pending Verification" else None),
            "latest_verification": latest_ver.to_dict() if latest_ver else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_timeline:
            payload["timeline"] = [h.to_dict() for h in self.status_history]
        return payload


class ComplaintImage(db.Model):
    __tablename__ = "complaint_images"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id"), nullable=False, index=True)
    image_type = db.Column(db.String(20), nullable=False)  # 'before' or 'after'
    filename = db.Column(db.String(255), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    complaint = db.relationship("Complaint", back_populates="images")


class AIAnalysisResult(db.Model):
    __tablename__ = "ai_analysis_results"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id"), unique=True, nullable=False)
    analyzed = db.Column(db.Boolean, default=False, nullable=False)
    detected_issue = db.Column(db.String(160), nullable=True)
    ai_description = db.Column(db.Text, nullable=True)
    confidence = db.Column(db.Float, nullable=True)
    recommended_action = db.Column(db.Text, nullable=True)
    suggested_category = db.Column(db.String(80), nullable=True)
    severity = db.Column(db.String(20), nullable=True)
    severity_reason = db.Column(db.Text, nullable=True)
    suggested_priority = db.Column(db.String(40), nullable=True)
    recommended_response = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    complaint = db.relationship("Complaint", back_populates="ai_analysis")

    def to_dict(self):
        return {
            "analyzed": self.analyzed,
            "detected_issue": self.detected_issue,
            "ai_description": self.ai_description,
            "confidence": self.confidence,
            "recommended_action": self.recommended_action,
            "suggested_category": self.suggested_category,
            "severity": self.severity,
            "severity_reason": self.severity_reason,
            "suggested_priority": self.suggested_priority,
            "recommended_response": self.recommended_response,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ComplaintVerification(db.Model):
    __tablename__ = "complaint_verifications"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id"), nullable=False, index=True)
    verifier_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    decision = db.Column(db.String(30), nullable=False)  # 'resolved', 'not_resolved', 'ai_checked'
    notes = db.Column(db.Text, nullable=True)
    ai_repair_status = db.Column(db.String(30), nullable=True)  # 'improved', 'uncertain', 'not_improved', 'unavailable'
    ai_repair_confidence = db.Column(db.Float, nullable=True)
    ai_repair_summary = db.Column(db.Text, nullable=True)
    admin_approved = db.Column(db.Boolean, default=False, nullable=False)
    admin_approver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    admin_approved_at = db.Column(db.DateTime, nullable=True)
    verified_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    complaint = db.relationship("Complaint", back_populates="verifications")
    verifier = db.relationship("User", foreign_keys=[verifier_id], back_populates="verifications")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "verifier_id": self.verifier_id,
            "decision": self.decision,
            "notes": self.notes,
            "ai_repair_status": self.ai_repair_status,
            "ai_repair_confidence": self.ai_repair_confidence,
            "ai_repair_summary": self.ai_repair_summary,
            "admin_approved": bool(self.admin_approved),
            "admin_approved_at": self.admin_approved_at.isoformat() if self.admin_approved_at else None,
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
        }


class ComplaintStatusHistory(db.Model):
    __tablename__ = "complaint_status_history"

    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id"), nullable=False, index=True)
    old_status = db.Column(db.String(40), nullable=True)
    new_status = db.Column(db.String(40), nullable=False)
    changed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    actor_role = db.Column(db.String(20), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    complaint = db.relationship("Complaint", back_populates="status_history")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "old_status": self.old_status,
            "new_status": self.new_status,
            "changed_by": self.changed_by,
            "actor_role": self.actor_role,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id"), nullable=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(30), nullable=False, default="status_update")
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="notifications")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "title": self.title,
            "message": self.message,
            "notification_type": self.notification_type,
            "is_read": bool(self.is_read),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AdminAction(db.Model):
    __tablename__ = "admin_actions"

    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id"), nullable=True)
    target_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action_type = db.Column(db.String(60), nullable=False)
    details = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    admin = db.relationship("User", foreign_keys=[admin_id])

    def to_dict(self):
        return {
            "id": self.id,
            "admin_id": self.admin_id,
            "admin_name": self.admin.full_name if self.admin else None,
            "complaint_id": self.complaint_id,
            "target_user_id": self.target_user_id,
            "action_type": self.action_type,
            "details": self.details,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CivicPoint(db.Model):
    __tablename__ = "civic_points"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    total_points = db.Column(db.Integer, default=0, nullable=False)
    monthly_points = db.Column(db.Integer, default=0, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="civic_point_summary")


class PointTransaction(db.Model):
    __tablename__ = "point_transactions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey("complaints.id"), nullable=True)
    action_type = db.Column(db.String(40), nullable=False)
    points = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("user_id", "action_type", "complaint_id", name="uq_unique_point_award"),
    )

    user = db.relationship("User", back_populates="point_transactions")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "action_type": self.action_type,
            "points": self.points,
            "reason": self.reason,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ChatHistory(db.Model):
    __tablename__ = "chat_history"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    session_key = db.Column(db.String(80), nullable=False, index=True)
    sender = db.Column(db.String(16), nullable=False)  # 'user' or 'bot'
    language = db.Column(db.String(10), nullable=False, default="en")
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="chat_messages")

    def to_dict(self):
        return {
            "id": self.id,
            "sender": self.sender,
            "language": self.language,
            "content": self.content,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
