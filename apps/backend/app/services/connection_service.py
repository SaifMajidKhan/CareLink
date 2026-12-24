from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, aliased

from app.models import (
    CaregiverRelationshipStatus,
    PatientCaregiver,
    User,
    UserRole,
)
from app.schemas.connection import ConnectionRead
from app.services.audit_service import record_audit_event
from app.services.caregiver_consent_service import (
    CaregiverInvitationNotFoundError,
    InvalidInvitationStateError,
)


class ConnectionPermissionError(Exception):
    pass


STATE_MAP = {
    CaregiverRelationshipStatus.PENDING: "pending",
    CaregiverRelationshipStatus.ACCEPTED: "active",
    CaregiverRelationshipStatus.DECLINED: "declined",
    CaregiverRelationshipStatus.REVOKED: "removed",
}


def list_connections(
    db: Session,
    actor: User,
) -> list[ConnectionRead]:
    patient = aliased(User)
    caregiver = aliased(User)

    rows = db.execute(
        select(
            PatientCaregiver,
            patient.full_name,
            caregiver.full_name,
            patient.is_active,
            caregiver.clinic_name,
            caregiver.is_active,
        )
        .join(
            patient,
            PatientCaregiver.patient_id == patient.id,
        )
        .join(
            caregiver,
            PatientCaregiver.caregiver_id == caregiver.id,
        )
        .where(
            or_(
                PatientCaregiver.patient_id == actor.id,
                PatientCaregiver.caregiver_id == actor.id,
            ),
            patient.role == UserRole.PATIENT,
            caregiver.role == UserRole.CAREGIVER,
        )
        .order_by(
            PatientCaregiver.created_at.desc(),
            PatientCaregiver.id,
        )
    ).all()

    result = []

    for (
        relation,
        patient_name,
        caregiver_name,
        patient_active,
        clinic_name,
        caregiver_active,
    ) in rows:
        can_view_patient_name = (
            actor.id == relation.patient_id
            or (
                relation.status == CaregiverRelationshipStatus.ACCEPTED
                and relation.is_active
                and patient_active
                and relation.responded_at is not None
            )
        )

        result.append(
            ConnectionRead(
                id=relation.id,
                patient=relation.patient_id,
                caregiver=relation.caregiver_id,
                state=STATE_MAP[relation.status],
                patient_name=(
                    patient_name
                    if can_view_patient_name
                    else "Patient"
                ),
                caregiver_name=caregiver_name,
                caregiver_role="caregiver",
                caregiver_clinic_name=(
                    clinic_name or None
                    if (
                        patient_active
                        and caregiver_active
                        and relation.status in (
                            CaregiverRelationshipStatus.PENDING,
                            CaregiverRelationshipStatus.ACCEPTED,
                        )
                    )
                    else None
                ),
                initiated_by=relation.initiated_by,
            )
        )

    return result


def decide_connection(
    db: Session,
    actor: User,
    connection_id: UUID,
    action: str,
) -> str:
    """Apply a consent transition under a database row lock."""

    if actor.role not in (
        UserRole.PATIENT,
        UserRole.CAREGIVER,
    ):
        raise ConnectionPermissionError()

    try:
        relation = db.scalar(
            select(PatientCaregiver)
            .where(
                PatientCaregiver.id == connection_id,
                or_(
                    PatientCaregiver.patient_id == actor.id,
                    PatientCaregiver.caregiver_id == actor.id,
                ),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if relation is None:
            raise CaregiverInvitationNotFoundError()

        actor_is_patient = (
            actor.role == UserRole.PATIENT
            and actor.id == relation.patient_id
        )

        actor_is_caregiver = (
            actor.role == UserRole.CAREGIVER
            and actor.id == relation.caregiver_id
        )

        if not (
            actor_is_patient or actor_is_caregiver
        ):
            raise ConnectionPermissionError()

        previous_status = relation.status

        if action in ("accept", "decline"):
            correct_recipient = (
                (
                    actor_is_patient
                    and relation.initiated_by == "caregiver"
                )
                or (
                    actor_is_caregiver
                    and relation.initiated_by == "patient"
                )
            )

            if not correct_recipient:
                raise ConnectionPermissionError()

            if (
                relation.status != CaregiverRelationshipStatus.PENDING
                or relation.is_active
            ):
                raise InvalidInvitationStateError()

            if action == "accept":
                patient = db.scalar(
                    select(User).where(
                        User.id == relation.patient_id,
                        User.role == UserRole.PATIENT,
                        User.is_active.is_(True),
                    )
                )

                caregiver = db.scalar(
                    select(User).where(
                        User.id == relation.caregiver_id,
                        User.role == UserRole.CAREGIVER,
                        User.is_active.is_(True),
                    )
                )

                if patient is None or caregiver is None:
                    raise InvalidInvitationStateError()

                relation.status = (
                    CaregiverRelationshipStatus.ACCEPTED
                )
                relation.is_active = True

            else:
                relation.status = (
                    CaregiverRelationshipStatus.DECLINED
                )
                relation.is_active = False

            relation.responded_at = datetime.now(timezone.utc)

        elif action in ("remove", "leave"):
            if action == "remove" and not actor_is_patient:
                raise ConnectionPermissionError()

            if action == "leave" and not actor_is_caregiver:
                raise ConnectionPermissionError()

            if relation.status == CaregiverRelationshipStatus.PENDING:
                requester = (
                    (
                        actor_is_patient
                        and relation.initiated_by == "patient"
                    )
                    or (
                        actor_is_caregiver
                        and relation.initiated_by == "caregiver"
                    )
                )

                if not requester:
                    raise InvalidInvitationStateError()

            elif relation.status != CaregiverRelationshipStatus.ACCEPTED:
                raise InvalidInvitationStateError()

            relation.status = CaregiverRelationshipStatus.REVOKED
            relation.is_active = False

        else:
            raise InvalidInvitationStateError()

        result = STATE_MAP[relation.status]

        record_audit_event(
            db=db,
            actor_user_id=actor.id,
            action=f"connection.{action}",
            entity_type="patient_caregiver",
            entity_id=relation.id,
            details={
                "previous_status": previous_status.value,
                "status": relation.status.value,
                "initiated_by": relation.initiated_by,
            },
        )

        db.commit()

        return result

    except Exception:
        db.rollback()
        raise