
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PatientCaregiver, User, UserRole


class CaregiverNotFoundError(Exception):
    pass


class CaregiverAlreadyLinkedError(Exception):
    pass


def caregiver_has_access(
    db: Session,
    caregiver_id: UUID,
    patient_id: UUID,
) -> bool:
    """Check whether an active caregiver can access a patient."""

    relationship = db.scalar(
        select(PatientCaregiver)
        .join(
            User,
            PatientCaregiver.caregiver_id == User.id,
        )
        .where(
            PatientCaregiver.patient_id == patient_id,
            PatientCaregiver.caregiver_id == caregiver_id,
            PatientCaregiver.is_active.is_(True),
            User.role == UserRole.CAREGIVER,
            User.is_active.is_(True),
        )
    )

    return relationship is not None
