from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AdherenceEvent, Medication, MedicationSchedule
from app.core.schedule_time import occurrence_utc, schedule_zone
from app.schemas.adherence import AdherenceEventCreate
from app.core.database_errors import (
    is_unique_constraint_violation,
)

class InvalidDoseOccurrenceError(Exception):
    pass


class DuplicateDoseEventError(Exception):
    pass


class InactiveScheduleError(Exception):
    pass


def get_owned_schedule(
    db: Session,
    patient_id: UUID,
    medication_id: UUID,
    schedule_id: UUID,
) -> MedicationSchedule | None:
    from app.models import Medication

    return db.scalar(
        select(MedicationSchedule)
        .join(Medication)
        .where(
            MedicationSchedule.id == schedule_id,
            MedicationSchedule.medication_id == medication_id,
            Medication.patient_id == patient_id,
        )
    )


def create_adherence_event(
    db: Session,
    schedule: MedicationSchedule,
    patient_id: UUID,
    data: AdherenceEventCreate,
) -> AdherenceEvent:
    schedule_id = schedule.id
    medication_id = schedule.medication_id

    medication = db.scalar(
        select(Medication)
        .where(
            Medication.id == medication_id,
            Medication.patient_id == patient_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    if medication is None:
        raise InactiveScheduleError()

    schedule = db.scalar(
        select(MedicationSchedule)
        .where(
            MedicationSchedule.id == schedule_id,
            MedicationSchedule.medication_id == medication_id,
        )
        .execution_options(populate_existing=True)
    )

    if (
        schedule is None
        or not schedule.is_active
        or not medication.is_active
    ):
        raise InactiveScheduleError()

    occurrence = data.scheduled_for.astimezone(timezone.utc)

    if occurrence > datetime.now(timezone.utc):
        raise InvalidDoseOccurrenceError()

    local_day = occurrence.astimezone(
        schedule_zone(schedule.timezone_name)
    ).date()

    if (
        local_day < schedule.start_date
        or (
            schedule.end_date is not None
            and local_day > schedule.end_date
        )
    ):
        raise InvalidDoseOccurrenceError()

    expected = occurrence_utc(
        local_day,
        schedule.scheduled_time,
        schedule.timezone_name,
    )

    if occurrence != expected:
        raise InvalidDoseOccurrenceError()

    if (
        schedule.days_of_week
        and local_day.weekday() not in schedule.days_of_week
    ):
        raise InvalidDoseOccurrenceError()

    event = AdherenceEvent(
        schedule_id=schedule.id,
        recorded_by_user_id=patient_id,
        scheduled_for=occurrence,
        status=data.status,
        notes=data.notes,
    )

    db.add(event)

    try:
        db.commit()

    except IntegrityError as exc:
        db.rollback()

        if is_unique_constraint_violation(
            exc,
            constraint_name=(
                "uq_adherence_schedule_occurrence"
            ),
            sqlite_columns=(
                "adherence_events.schedule_id",
                "adherence_events.scheduled_for",
            ),
        ):
            raise DuplicateDoseEventError() from None

        raise


    db.refresh(event)
    return event


def list_adherence_events(
    db: Session,
    schedule_id: UUID,
) -> list[AdherenceEvent]:
    return list(
        db.scalars(
            select(AdherenceEvent)
            .where(AdherenceEvent.schedule_id == schedule_id)
            .order_by(
                AdherenceEvent.scheduled_for.desc(),
                AdherenceEvent.id,
            )
        ).all()
    )