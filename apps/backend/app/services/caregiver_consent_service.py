from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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
        )

        if existing is not None:

            if existing.is_active:
                raise CaregiverAlreadyLinkedError()

            raise CaregiverInvitationAlreadyExistsError()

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
            action="caregiver.invited",
            entity_type="patient_caregiver",
            entity_id=invitation.id,
            details={
                "caregiver_id": str(caregiver_id),
                "status": "pending",
            },
        )

        db.commit()

    except IntegrityError:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise

    db.refresh(invitation)

    return invitation