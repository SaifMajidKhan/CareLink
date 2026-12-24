
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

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
    Require active patient and caregiver accounts,
    correct account roles, and explicit accepted consent.

    Legacy or inconsistent relationships are denied.
    """
    # Serialize authorized patient access with
    # account deletion using deterministic lock ordering.

    locked_accounts = db.scalars(
        select(User.id)
        .where(
            User.id.in_(
                [caregiver_id, patient_id]
            ),
            User.is_active.is_(True),
        )
        .order_by(User.id)
        .with_for_update()
    ).all()

    if len(locked_accounts) != 2:
        return False

    caregiver_user = aliased(User)
    patient_user = aliased(User)

    relationship = db.scalar(
        select(PatientCaregiver)
        .join(
            caregiver_user,
            PatientCaregiver.caregiver_id
            == caregiver_user.id,
        )
        .join(
            patient_user,
            PatientCaregiver.patient_id
            == patient_user.id,
        )
        .where(
            PatientCaregiver.patient_id == patient_id,
            PatientCaregiver.caregiver_id == caregiver_id,
            PatientCaregiver.is_active.is_(True),
            PatientCaregiver.status
            == CaregiverRelationshipStatus.ACCEPTED,
            PatientCaregiver.responded_at.is_not(None),
            caregiver_user.role == UserRole.CAREGIVER,
            caregiver_user.is_active.is_(True),
            patient_user.role == UserRole.PATIENT,
            patient_user.is_active.is_(True),
        )
    )

    return relationship is not None
