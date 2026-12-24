from uuid import UUID

from sqlalchemy import (
    String,
    cast,
    delete,
    func,
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.models import (
    AdherenceEvent,
    AuditLog,
    AuthSession,
    CaregiverAlert,
    CaregiverRelationshipStatus,
    DoseReportRevision,
    Medication,
    MedicationSchedule,
    PatientCaregiver,
    User,
    UserRole,
)

from app.schemas.account import (
    AccountDeletionSummary,
    AccountDeletionResponse,
)

from app.services.profile_service import (
    lock_active_account,
    ProfilePermissionError,
)

from app.services.session_service import (
    get_active_session,
)


def account_connection_filter(user_id: UUID):
    return or_(
        PatientCaregiver.patient_id == user_id,
        PatientCaregiver.caregiver_id == user_id,
    )


def require_self_service_account(user: User) -> None:
    if user.role not in (
        UserRole.PATIENT,
        UserRole.CAREGIVER,
    ):
        raise ProfilePermissionError()


def get_account_deletion_summary(
    db: Session,
    user: User,
) -> AccountDeletionSummary:

    require_self_service_account(user)

    connections = db.scalar(
        select(func.count())
        .select_from(PatientCaregiver)
        .where(
            account_connection_filter(user.id),
            PatientCaregiver.status.in_(
                (
                    CaregiverRelationshipStatus.PENDING,
                    CaregiverRelationshipStatus.ACCEPTED,
                )
            ),
        )
    ) or 0

    medicines = db.scalar(
        select(func.count())
        .select_from(Medication)
        .where(
            Medication.patient_id == user.id
        )
    ) or 0

    reports = db.scalar(
        select(func.count())
        .select_from(AdherenceEvent)
        .join(
            MedicationSchedule,
            MedicationSchedule.id
            == AdherenceEvent.schedule_id,
        )
        .join(
            Medication,
            Medication.id
            == MedicationSchedule.medication_id,
        )
        .where(
            Medication.patient_id == user.id
        )
    ) or 0

    return AccountDeletionSummary(
        role=user.role,
        connections=connections,
        medicines=medicines,
        reports=reports,
        readings=0,
        notes_written=0,
    )


def normalized_identifier(column):
    """
    Compare UUID identifiers consistently across
    PostgreSQL and SQLite.
    """

    return func.lower(
        func.replace(
            cast(column, String),
            "-",
            "",
        )
    )


def remove_account_audit_records(
    db: Session,
    user_id: UUID,
) -> None:
    """
    Remove audit records associated with the account
    and resources that will be permanently deleted.
    """

    medication_ids = select(
        Medication.id
    ).where(
        Medication.patient_id == user_id
    )

    schedule_ids = select(
        MedicationSchedule.id
    ).where(
        MedicationSchedule.medication_id.in_(
            medication_ids
        )
    )

    event_ids = select(
        AdherenceEvent.id
    ).where(
        AdherenceEvent.schedule_id.in_(
            schedule_ids
        )
    )

    resources = (
        select(
            normalized_identifier(Medication.id)
        ).where(
            Medication.patient_id == user_id
        ),

        select(
            normalized_identifier(MedicationSchedule.id)
        ).where(
            MedicationSchedule.medication_id.in_(
                medication_ids
            )
        ),

        select(
            normalized_identifier(AdherenceEvent.id)
        ).where(
            AdherenceEvent.schedule_id.in_(
                schedule_ids
            )
        ),

        select(
            normalized_identifier(DoseReportRevision.id)
        ).where(
            or_(
                DoseReportRevision.patient_id == user_id,
                DoseReportRevision.event_id.in_(
                    event_ids
                ),
            )
        ),

        select(
            normalized_identifier(PatientCaregiver.id)
        ).where(
            account_connection_filter(user_id)
        ),

        select(
            normalized_identifier(CaregiverAlert.id)
        ).where(
            or_(
                CaregiverAlert.patient_id == user_id,
                CaregiverAlert.caregiver_id == user_id,
            )
        ),

        select(
            normalized_identifier(AuthSession.id)
        ).where(
            AuthSession.user_id == user_id
        ),
    )

    entity_identifier = normalized_identifier(
        AuditLog.entity_id
    )

    conditions = [
        AuditLog.actor_user_id == user_id,
        entity_identifier == user_id.hex,
        AuditLog.details["patient_id"].as_string()
        == str(user_id),
        AuditLog.details["caregiver_id"].as_string()
        == str(user_id),
    ]

    conditions.extend(
        entity_identifier.in_(resource)
        for resource in resources
    )

    db.execute(
        delete(AuditLog)
        .where(or_(*conditions))
        .execution_options(
            synchronize_session=False
        )
    )


def delete_account(
    db: Session,
    user_id: UUID,
    session_id: UUID,
) -> AccountDeletionResponse:
    """
    Permanently delete an authenticated account.

    Database cascades remove account-owned records.
    Other patients' records remain available.
    """

    try:
        user = lock_active_account(
            db,
            user_id,
        )

        require_self_service_account(user)

        # Revalidate the session after acquiring
        # the account lock.

        get_active_session(
            db,
            session_id=session_id,
            user_id=user_id,
        )

        remove_account_audit_records(
            db,
            user_id,
        )

        # Use database-level cascades rather than
        # ORM relationship deletion.

        db.execute(
            delete(User)
            .where(User.id == user_id)
            .execution_options(
                synchronize_session=False
            )
        )

        db.commit()

        return AccountDeletionResponse()

    except Exception:
        db.rollback()
        raise