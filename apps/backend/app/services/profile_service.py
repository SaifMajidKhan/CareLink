from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.models import (
    User,
    UserRole,
    PatientCaregiver,
    CaregiverRelationshipStatus,
)
from app.schemas.profile import (
    ProfileUpdate,
    CaregiverProfileUpdate,
    CaregiverProfileRead,
    SharedPatientProfileRead,
)
from app.services.caregiver_service import caregiver_has_access
from app.schemas.user import UnifiedUserRead
from app.services.audit_service import record_audit_event


class ProfilePermissionError(Exception):
    pass


class ProfileAccountUnavailableError(Exception):
    pass


def lock_active_account(
    db: Session,
    user_id: UUID,
) -> User:

    user = db.scalar(
        select(User)
        .where(
            User.id == user_id,
            User.is_active.is_(True),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    if user is None:
        raise ProfileAccountUnavailableError()

    return user


def update_profile(
    db: Session,
    user_id: UUID,
    data: ProfileUpdate,
) -> UnifiedUserRead:

    try:
        user = lock_active_account(db, user_id)

        if user.role not in (
            UserRole.PATIENT,
            UserRole.CAREGIVER,
        ):
            raise ProfilePermissionError()

        if (
            user.role != UserRole.PATIENT
            and data.condition
        ):
            raise ProfilePermissionError()

        changes = []

        if user.full_name != data.name:
            user.full_name = data.name
            changes.append("name")

        if (
            user.role == UserRole.PATIENT
            and "condition" in data.model_fields_set
            and user.condition != data.condition
        ):
            user.condition = data.condition
            changes.append("condition")

        if changes:
            record_audit_event(
                db=db,
                actor_user_id=user.id,
                action="profile.update",
                entity_type="user",
                entity_id=user.id,
                details={
                    "changed_fields": changes,
                },
            )

        result = UnifiedUserRead.model_validate(user)

        db.commit()

        return result

    except Exception:
        db.rollback()
        raise


def update_caregiver_profile(
    db: Session,
    user_id: UUID,
    data: CaregiverProfileUpdate,
) -> CaregiverProfileRead:

    try:
        user = lock_active_account(db, user_id)

        if user.role != UserRole.CAREGIVER:
            raise ProfilePermissionError()

        if user.clinic_name != data.clinic_name:
            user.clinic_name = data.clinic_name

            record_audit_event(
                db=db,
                actor_user_id=user.id,
                action="caregiver_profile.update",
                entity_type="user",
                entity_id=user.id,
                details={
                    "changed_fields": ["clinic_name"],
                },
            )

        result = CaregiverProfileRead(
            clinic_name=user.clinic_name,
        )

        db.commit()

        return result

    except Exception:
        db.rollback()
        raise


def get_shared_patient_profile(
    db: Session,
    actor: User,
    patient_id: UUID,
) -> SharedPatientProfileRead | None:

    own_account = (
        actor.role == UserRole.PATIENT
        and actor.id == patient_id
    )

    query = select(User).where(
        User.id == patient_id,
        User.role == UserRole.PATIENT,
        User.is_active.is_(True),
    )

    try:
        if not own_account:
            if actor.role != UserRole.CAREGIVER:
                return None

            if not caregiver_has_access(
                db,
                actor.id,
                patient_id,
            ):
                return None

        patient = db.scalar(
            query.execution_options(
                populate_existing=True
            )
        )

        if patient is None:
            return None

        result = SharedPatientProfileRead(
            id=patient.id,
            name=patient.full_name,
            condition=patient.condition,
        )

        if not own_account:
            record_audit_event(
                db=db,
                actor_user_id=actor.id,
                action="caregiver.profile_viewed",
                entity_type="patient",
                entity_id=patient.id,
            )

            db.commit()

        return result

    except Exception:
        db.rollback()
        raise