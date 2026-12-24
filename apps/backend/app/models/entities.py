import uuid

from datetime import date, datetime, time, timezone
from enum import Enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    false,
    Index,
    JSON,
    String,
    Time,
    UniqueConstraint,
    BigInteger,
    Integer,
)
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.models.base import Base


def utc_now():
    return datetime.now(timezone.utc)


class UserRole(str, Enum):
    PATIENT = "patient"
    CAREGIVER = "caregiver"
    COORDINATOR = "coordinator"
    ADMIN = "admin"

class CaregiverRelationshipStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    REVOKED = "revoked"

class AdherenceStatus(str, Enum):
    TAKEN = "taken"
    MISSED = "missed"
    SKIPPED = "skipped"
    UNKNOWN = "unknown"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    condition: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="",
        server_default="",
    )

    clinic_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="",
        server_default="",
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SQLAlchemyEnum(
            UserRole,
            values_callable=lambda enum: [item.value for item in enum],
            native_enum=False,
            length=30,
        ),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "condition IN ('', 'hypertension', 'diabetes', 'both')",
            name="profile_condition",
        ),
    )

    patient_links: Mapped[list["PatientCaregiver"]] = relationship(
        back_populates="patient",
        foreign_keys="PatientCaregiver.patient_id",
    )
    caregiver_links: Mapped[list["PatientCaregiver"]] = relationship(
        back_populates="caregiver",
        foreign_keys="PatientCaregiver.caregiver_id",
    )
    medications: Mapped[list["Medication"]] = relationship(
        back_populates="patient"
    )


class PatientCaregiver(Base):
    __tablename__ = "patient_caregivers"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    status: Mapped[CaregiverRelationshipStatus] = mapped_column(
        SQLAlchemyEnum(
            CaregiverRelationshipStatus,
            values_callable=lambda enum: [
                item.value for item in enum
            ],
            native_enum=False,
            length=20,
            create_constraint=True,
            name="ck_caregiver_relationship_status",
        ),
        nullable=False,
    )

    initiated_by: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="patient",
        server_default="patient",
    )

    responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    patient: Mapped["User"] = relationship(
        back_populates="patient_links",
        foreign_keys=[patient_id],
    )
    caregiver: Mapped["User"] = relationship(
        back_populates="caregiver_links",
        foreign_keys=[caregiver_id],
    )


    __table_args__ = (
        UniqueConstraint(
            "patient_id",
            "caregiver_id",
            name="uq_patient_caregivers_patient_caregiver",
        ),
        CheckConstraint(
            """
            (
                status = 'accepted'
                AND is_active IS TRUE
            )
            OR
            (
                status IN (
                    'pending',
                    'declined',
                    'revoked'
                )
                AND is_active IS FALSE
            )
            """,
            name="ck_caregiver_consent_active",
        ),
        CheckConstraint(
            """
            (
                status = 'pending'
                AND responded_at IS NULL
            )
            OR
            (
                status IN ('accepted', 'declined')
                AND responded_at IS NOT NULL
            )
            OR
            (
                status = 'revoked'
            )
            """,
            name="ck_caregiver_consent_response",
        ),
        CheckConstraint(
            "initiated_by IN ('patient', 'caregiver')",
            name="initiated_by",
        ),
    )


class Medication(Base):
    __tablename__ = "medications"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    dosage: Mapped[str] = mapped_column(String(300), nullable=False)

    is_grouped_schedule: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )

    is_important: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )

    group_version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
    )
    condition: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    instructions: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(
    DateTime(timezone=True),
    nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    patient: Mapped["User"] = relationship(back_populates="medications")
    schedules: Mapped[list["MedicationSchedule"]] = relationship(
        back_populates="medication",
        cascade="all, delete-orphan",
    )


class MedicationSchedule(Base):
    __tablename__ = "medication_schedules"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    medication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medications.id", ondelete="CASCADE"), nullable=False
    )
    scheduled_time: Mapped[time] = mapped_column(Time, nullable=False)
    timezone_name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="UTC",
        server_default="UTC",
    )
    days_of_week: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(
    DateTime(timezone=True),
    nullable=True,
    )

    medication: Mapped["Medication"] = relationship(
        back_populates="schedules"
    )
    adherence_events: Mapped[list["AdherenceEvent"]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "timezone_name IN ('UTC', 'Asia/Karachi')",
            name="timezone_name",
        ),
    )


class AdherenceEvent(Base):
    __tablename__ = "adherence_events"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    schedule_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medication_schedules.id", ondelete="CASCADE"),
        nullable=False,
    )
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    scheduled_for: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    status: Mapped[AdherenceStatus] = mapped_column(
        SQLAlchemyEnum(
            AdherenceStatus,
            values_callable=lambda enum: [item.value for item in enum],
            native_enum=False,
            length=30,
        ),
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    schedule: Mapped["MedicationSchedule"] = relationship(
        back_populates="adherence_events"
    )

    __table_args__ = (
        UniqueConstraint(
            "schedule_id",
            "scheduled_for",
            name="uq_adherence_schedule_occurrence",
        ),
        Index("ix_adherence_scheduled_for", "scheduled_for"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[dict] = mapped_column(
        JSON, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

class DoseReportRevision(Base):
    __tablename__ = "dose_report_revisions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "adherence_events.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    request_id: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )

    request_digest: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    response: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "patient_id",
            "request_id",
            name="uq_dose_report_patient_request",
        ),
        UniqueConstraint(
            "event_id",
            "version",
            name="uq_dose_report_event_version",
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
        CheckConstraint(
            """
            (request_id IS NULL AND request_digest IS NULL)
            OR
            (
                request_id IS NOT NULL
                AND request_digest IS NOT NULL
                AND length(request_digest) = 64
            )
            """,
            name="request_metadata",
        ),
    )

class CaregiverAlert(Base):
    __tablename__ = "caregiver_alerts"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    risk_score: Mapped[int | None] = mapped_column(
        nullable=True,
    )

    assessment_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    is_acknowledged: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "caregiver_id",
            "patient_id",
            "assessment_fingerprint",
            name="uq_caregiver_alert_assessment",
        ),
    )

class AuthSession(Base):
    """Server-side authentication session."""

    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint(
            "expires_at > created_at",
            name="ck_auth_session_expiration",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_auth_session_revocation",
        ),
    )


class SocialIdentity(Base):
    """Verified external identity associated with a user."""

    __tablename__ = "social_identities"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    provider: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    provider_subject: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "provider_subject",
            name="uq_social_identity_provider_subject",
        ),
        CheckConstraint(
            "provider IN ('google', 'facebook')",
            name="ck_social_identity_provider",
        ),
        CheckConstraint(
            "length(trim(provider_subject)) > 0",
            name="ck_social_identity_subject",
        ),
    )

class AuthRefreshToken(Base):
    """Hashed, single-use refresh token belonging to an authentication session."""

    __tablename__ = "auth_refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("auth_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )

    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "token_hash",
            name="uq_auth_refresh_token_hash",
        ),
        CheckConstraint(
            "length(token_hash) = 64",
            name="ck_auth_refresh_token_hash_length",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_auth_refresh_token_expiration",
        ),
        CheckConstraint(
            "consumed_at IS NULL OR consumed_at >= created_at",
            name="ck_auth_refresh_token_consumption",
        ),
    )


class SocialFlow(Base):
    __tablename__ = "social_flows"

    __table_args__ = (
        CheckConstraint(
            "provider IN ('google', 'facebook')",
            name="ck_social_flows_provider",
        ),
        CheckConstraint(
            "status IN "
            "('pending', 'processing', 'ready', "
            "'consumed', 'failed')",
            name="ck_social_flows_status",
        ),
        CheckConstraint(
            "length(state_digest) = 64",
            name="ck_social_flows_state_digest",
        ),
        CheckConstraint(
            "length(code_challenge) = 43",
            name="ck_social_flows_challenge",
        ),
        CheckConstraint(
            "handoff_digest IS NULL OR "
            "length(handoff_digest) = 64",
            name="ck_social_flows_handoff_digest",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_social_flows_expiry",
        ),
        CheckConstraint(
            "("
            "status IN ('pending', 'processing') "
            "AND nonce IS NOT NULL "
            "AND provider_verifier IS NOT NULL "
            "AND handoff_digest IS NULL "
            "AND user_id IS NULL"
            ") OR ("
            "status = 'ready' "
            "AND nonce IS NULL "
            "AND provider_verifier IS NULL "
            "AND handoff_digest IS NOT NULL "
            "AND user_id IS NOT NULL"
            ") OR ("
            "status IN ('consumed', 'failed') "
            "AND nonce IS NULL "
            "AND provider_verifier IS NULL "
            "AND handoff_digest IS NULL"
            ")",
            name="ck_social_flows_state_consistency",
        ),
    )

    state_digest: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
    )

    provider: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    code_challenge: Mapped[str] = mapped_column(
        String(43),
        nullable=False,
    )

    nonce: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    provider_verifier: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="pending",
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=True,
        index=True,
    )

    handoff_digest: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )

class AuthRateLimitBucket(Base):
    __tablename__ = "auth_rate_limit_buckets"

    operation: Mapped[str] = mapped_column(
        String(32),
        primary_key=True,
    )

    client_key: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
    )

    window_start: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    expires_at: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        index=True,
    )

    request_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "operation IN ("
            "'login', "
            "'register', "
            "'refresh', "
            "'social_start', "
            "'social_callback', "
            "'social_exchange', "
            "'social_native', "
            "'providers', "
            "'connection_request'"
            ")",
            name="operation",
        ),
        CheckConstraint(
            "length(client_key) = 64",
            name="client_key",
        ),
        CheckConstraint(
            "window_start >= 0",
            name="window_start",
        ),
        CheckConstraint(
            "expires_at > window_start",
            name="expiry",
        ),
        CheckConstraint(
            "request_count >= 1",
            name="request_count",
        ),
    )