from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from app.models import (
    CaregiverRelationshipStatus,
    PatientCaregiver,
    User,
    UserRole,
)

from app.services.audit_service import record_audit_event

from app.services.caregiver_service import (
    CaregiverNotFoundError,
    CaregiverAlreadyLinkedError,
)


class InvalidPatientError(Exception):
    pass


class CaregiverInvitationAlreadyExistsError(Exception):
    pass


def invite_caregiver(
    db: Session,
    patient_id: UUID,
    caregiver_email: str,
    relationship_type: str | None = None,
) -> PatientCaregiver:
    """Create a pending caregiver invitation."""

    email = caregiver_email.strip().lower()

    try:
        patient = db.scalar(
            select(User).where(
                User.id == patient_id,
                User.role == UserRole.PATIENT,
                User.is_active.is_(True),
            )
        )

        if patient is None:
            raise InvalidPatientError()

        caregiver = db.scalar(
            select(User).where(
                User.email == email,
                User.role == UserRole.CAREGIVER,
                User.is_active.is_(True),
            )
        )

        if caregiver is None:
            raise CaregiverNotFoundError()

        caregiver_id = caregiver.id

        existing = db.scalar(
            select(PatientCaregiver)
            .where(
                PatientCaregiver.patient_id == patient_id,
                PatientCaregiver.caregiver_id == caregiver_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        previous_invitation_id = None

        if existing is not None:

            if existing.is_active:
                raise CaregiverAlreadyLinkedError()

            if existing.status not in (
                CaregiverRelationshipStatus.DECLINED,
                CaregiverRelationshipStatus.REVOKED,
            ):
                raise CaregiverInvitationAlreadyExistsError()

            previous_invitation_id = str(existing.id)

            existing.id = uuid4()

            existing.relationship_type = relationship_type

            existing.status = (
                CaregiverRelationshipStatus.PENDING
            )

            existing.is_active = False
            existing.responded_at = None

            existing.created_at = datetime.now(
                timezone.utc
            )

            invitation = existing

        else:
            invitation = PatientCaregiver(
                patient_id=patient_id,
                caregiver_id=caregiver_id,
                relationship_type=relationship_type,
                status=CaregiverRelationshipStatus.PENDING,
                is_active=False,
                responded_at=None,
            )

            db.add(invitation)

        db.flush()

        record_audit_event(
            db=db,
            actor_user_id=patient_id,
            action=(
                "caregiver.reinvited"
                if previous_invitation_id is not None
                else "caregiver.invited"
            ),
            entity_type="patient_caregiver",
            entity_id=invitation.id,
            details={
                "caregiver_id": str(caregiver_id),
                "status": "pending",
                "previous_invitation_id": (
                    previous_invitation_id
                ),
            },
        )

        db.commit()

    except IntegrityError as exc:
        db.rollback()

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )

        if constraint_name == (
            "uq_patient_caregivers_patient_caregiver"
        ):
            raise (
                CaregiverInvitationAlreadyExistsError()
            ) from exc

        raise

    except Exception:
        db.rollback()
        raise

    db.refresh(invitation)

    return invitation

class CaregiverInvitationNotFoundError(Exception):
    pass


class InvalidInvitationStateError(Exception):
    pass


def respond_to_invitation(
    db: Session,
    caregiver_id: UUID,
    invitation_id: UUID,
    accept: bool,
) -> PatientCaregiver:
    """Accept or decline a pending caregiver invitation."""

    try:
        caregiver = db.scalar(
            select(User).where(
                User.id == caregiver_id,
                User.role == UserRole.CAREGIVER,
                User.is_active.is_(True),
            )
        )

        if caregiver is None:
            raise CaregiverNotFoundError()

        invitation = db.scalar(
            select(PatientCaregiver)
            .where(
                PatientCaregiver.id == invitation_id,
                PatientCaregiver.caregiver_id == caregiver_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if invitation is None:
            raise CaregiverInvitationNotFoundError()

        if (
            invitation.status
            != CaregiverRelationshipStatus.PENDING
            or invitation.is_active
        ):
            raise InvalidInvitationStateError()

        patient = db.scalar(
            select(User).where(
                User.id == invitation.patient_id,
                User.role == UserRole.PATIENT,
                User.is_active.is_(True),
            )
        )

        if patient is None:
            raise InvalidPatientError()

        if accept:
            invitation.status = (
                CaregiverRelationshipStatus.ACCEPTED
            )
            invitation.is_active = True
            action = "caregiver.invitation_accepted"

        else:
            invitation.status = (
                CaregiverRelationshipStatus.DECLINED
            )
            invitation.is_active = False
            action = "caregiver.invitation_declined"

        invitation.responded_at = datetime.now(
            timezone.utc
        )

        record_audit_event(
            db=db,
            actor_user_id=caregiver_id,
            action=action,
            entity_type="patient_caregiver",
            entity_id=invitation.id,
            details={
                "patient_id": str(invitation.patient_id),
                "status": invitation.status.value,
            },
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    db.refresh(invitation)

    return invitation


def list_caregiver_invitations(
    db: Session,
    caregiver_id: UUID,
) -> list[PatientCaregiver]:
    """List pending invitations belonging to a caregiver."""

    caregiver = db.scalar(
        select(User).where(
            User.id == caregiver_id,
            User.role == UserRole.CAREGIVER,
            User.is_active.is_(True),
        )
    )

    if caregiver is None:
        raise CaregiverNotFoundError()

    return list(
        db.scalars(
            select(PatientCaregiver)
            .where(
                PatientCaregiver.caregiver_id == caregiver_id,
                PatientCaregiver.status
                == CaregiverRelationshipStatus.PENDING,
                PatientCaregiver.is_active.is_(False),
            )
            .order_by(
                PatientCaregiver.created_at.desc(),
                PatientCaregiver.id,
            )
        ).all()
    )

def revoke_caregiver_consent(
    db: Session,
    patient_id: UUID,
    caregiver_id: UUID,
) -> PatientCaregiver:
    """Revoke accepted consent or cancel a pending invitation."""

    try:
        patient = db.scalar(
            select(User).where(
                User.id == patient_id,
                User.role == UserRole.PATIENT,
                User.is_active.is_(True),
            )
        )

        if patient is None:
            raise InvalidPatientError()

        relationship = db.scalar(
            select(PatientCaregiver)
            .where(
                PatientCaregiver.patient_id == patient_id,
                PatientCaregiver.caregiver_id == caregiver_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if relationship is None:
            raise CaregiverInvitationNotFoundError()

        if relationship.status not in (
            CaregiverRelationshipStatus.PENDING,
            CaregiverRelationshipStatus.ACCEPTED,
        ):
            raise InvalidInvitationStateError()

        previous_status = relationship.status.value

        relationship.status = (
            CaregiverRelationshipStatus.REVOKED
        )

        relationship.is_active = False

        action = (
            "caregiver.invitation_cancelled"
            if previous_status == "pending"
            else "caregiver.consent_revoked"
        )

        record_audit_event(
            db=db,
            actor_user_id=patient_id,
            action=action,
            entity_type="patient_caregiver",
            entity_id=relationship.id,
            details={
                "caregiver_id": str(caregiver_id),
                "previous_status": previous_status,
                "status": "revoked",
            },
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    db.refresh(relationship)

    return relationship

def list_patient_relationships(
    db: Session,
    patient_id: UUID,
) -> list[PatientCaregiver]:
    """List all caregiver relationships belonging to a patient."""

    patient = db.scalar(
        select(User).where(
            User.id == patient_id,
            User.role == UserRole.PATIENT,
            User.is_active.is_(True),
        )
    )

    if patient is None:
        raise InvalidPatientError()

    return list(
        db.scalars(
            select(PatientCaregiver)
            .where(
                PatientCaregiver.patient_id == patient_id,
            )
            .order_by(
                PatientCaregiver.created_at.desc(),
                PatientCaregiver.id,
            )
        ).all()
    )