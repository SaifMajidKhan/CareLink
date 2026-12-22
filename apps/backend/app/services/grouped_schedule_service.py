from datetime import datetime, time, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import (
    Session,
    joinedload,
    selectinload,
)

from app.core.schedule_time import schedule_zone
from app.models import (
    AdherenceEvent,
    Medication,
    MedicationSchedule,
)
from app.schemas.grouped_schedule import (
    GroupedScheduleCreate,
    GroupedScheduleRead,
    StopGroupedSchedule,
)
from app.services.audit_service import record_audit_event


class InvalidGroupedScheduleDatesError(Exception):
    pass


class GroupedScheduleExtensionError(Exception):
    pass


class GroupedScheduleHistoryError(Exception):
    pass


def serialize_grouped_schedule(
    medication: Medication,
) -> GroupedScheduleRead:

    received_at = medication.created_at

    if received_at.tzinfo is None:
        received_at = received_at.replace(
            tzinfo=timezone.utc
        )

    schedules = medication.schedules

    return GroupedScheduleRead(
        id=medication.id,
        version=medication.group_version,
        received_at=received_at,
        name=medication.name,
        instructions=medication.instructions,
        times=sorted(
            schedule.scheduled_time.strftime("%H:%M")
            for schedule in schedules
        ),
        start=medication.start_date,
        end=medication.end_date,
        timezone=schedules[0].timezone_name,
        important=medication.is_important,
    )


def create_grouped_schedule(
    db: Session,
    patient_id: UUID,
    data: GroupedScheduleCreate,
) -> GroupedScheduleRead:

    today = datetime.now(
        schedule_zone(data.timezone)
    ).date()

    if data.start < today:
        raise InvalidGroupedScheduleDatesError()

    medication = Medication(
        patient_id=patient_id,
        name=data.name,
        dosage=data.instructions,
        instructions=data.instructions,
        start_date=data.start,
        end_date=data.end,
        is_grouped_schedule=True,
        is_important=data.important,
        group_version=1,
    )

    medication.schedules = [
        MedicationSchedule(
            scheduled_time=time.fromisoformat(clock),
            timezone_name=data.timezone,
            days_of_week=[],
            start_date=data.start,
            end_date=data.end,
        )
        for clock in data.times
    ]

    db.add(medication)
    db.flush()

    record_audit_event(
        db=db,
        actor_user_id=patient_id,
        action="schedule.group_created",
        entity_type="medication",
        entity_id=medication.id,
    )

    result = serialize_grouped_schedule(medication)

    db.commit()

    return result


def list_grouped_schedules(
    db: Session,
    patient_id: UUID,
) -> list[GroupedScheduleRead]:

    statement = (
        select(Medication)
        .options(joinedload(Medication.schedules))
        .where(
            Medication.patient_id == patient_id,
            Medication.is_grouped_schedule.is_(True),
        )
        .order_by(
            Medication.created_at.desc(),
            Medication.id,
        )
    )

    medications = db.execute(
        statement
    ).unique().scalars().all()

    return [
        serialize_grouped_schedule(medication)
        for medication in medications
    ]


def get_owned_group_for_update(
    db: Session,
    patient_id: UUID,
    group_id: UUID,
) -> Medication | None:

    return db.scalar(
        select(Medication)
        .options(selectinload(Medication.schedules))
        .where(
            Medication.id == group_id,
            Medication.patient_id == patient_id,
            Medication.is_grouped_schedule.is_(True),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def stop_grouped_schedule(
    db: Session,
    medication: Medication,
    data: StopGroupedSchedule,
) -> GroupedScheduleRead:

    zone = medication.schedules[0].timezone_name

    today = datetime.now(
        schedule_zone(zone)
    ).date()

    if (
        data.end < today
        or data.end < medication.start_date
    ):
        raise InvalidGroupedScheduleDatesError()

    if (
        medication.end_date is not None
        and data.end > medication.end_date
    ):
        raise GroupedScheduleExtensionError()

    if medication.end_date != data.end:
        medication.end_date = data.end

        for schedule in medication.schedules:
            schedule.end_date = data.end

        medication.group_version += 1

        record_audit_event(
            db=db,
            actor_user_id=medication.patient_id,
            action="schedule.group_stopped",
            entity_type="medication",
            entity_id=medication.id,
        )

    result = serialize_grouped_schedule(medication)

    db.commit()

    return result


def set_grouped_schedule_importance(
    db: Session,
    medication: Medication,
    important: bool,
) -> GroupedScheduleRead:

    if medication.is_important != important:
        medication.is_important = important
        medication.group_version += 1

        record_audit_event(
            db=db,
            actor_user_id=medication.patient_id,
            action="schedule.importance_changed",
            entity_type="medication",
            entity_id=medication.id,
            details={"important": important},
        )

    result = serialize_grouped_schedule(medication)

    db.commit()

    return result


def delete_grouped_schedule(
    db: Session,
    medication: Medication,
) -> UUID:

    existing_event = db.scalar(
        select(AdherenceEvent.id)
        .join(
            MedicationSchedule,
            MedicationSchedule.id
            == AdherenceEvent.schedule_id,
        )
        .where(
            MedicationSchedule.medication_id
            == medication.id
        )
        .limit(1)
    )

    if existing_event is not None:
        raise GroupedScheduleHistoryError()

    group_id = medication.id

    record_audit_event(
        db=db,
        actor_user_id=medication.patient_id,
        action="schedule.group_deleted",
        entity_type="medication",
        entity_id=group_id,
    )

    db.delete(medication)
    db.commit()

    return group_id