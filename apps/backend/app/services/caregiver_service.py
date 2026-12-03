
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CaregiverRelationshipStatus,
    PatientCaregiver,
    User,
    UserRole,
)


class CaregiverNotFoundError(Exception):
    pass


class CaregiverAlreadyLinkedError(Exception):
    pass


def caregiver_has_access(
    db: Session,
    caregiver_id: UUID,
    patient_id: UUID,
) -> bool:
    """
    Check whether an active caregiver has explicit,
    accepted consent to access a patient.

    Legacy or inconsistent relationships are denied.
    """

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
            PatientCaregiver.status
            == CaregiverRelationshipStatus.ACCEPTED,
            User.role == UserRole.CAREGIVER,
            User.is_active.is_(True),
        )
    )

    return relationship is not None
