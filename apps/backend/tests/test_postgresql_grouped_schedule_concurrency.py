from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.models import (
    AdherenceEvent,
    AuditLog,
    Medication,
    MedicationSchedule,
    User,
    UserRole,
)
from app.schemas.adherence import AdherenceEventCreate
from app.schemas.grouped_schedule import GroupedScheduleCreate
from app.services.adherence_service import (
    create_adherence_event,
    get_owned_schedule,
    InactiveScheduleError,
)
from app.services.grouped_schedule_service import (
    create_grouped_schedule,
    delete_grouped_schedule,
    get_owned_group_for_update,
    GroupedScheduleHistoryError,
)

from tests.test_postgresql_integration import pg_engine


@pytest.mark.postgresql
def test_concurrent_dose_recording_and_group_deletion(
    pg_engine,
):
    patient_id = uuid4()
    today = datetime.now(timezone.utc).date()

    try:
        with Session(pg_engine) as db:
            db.add(
                User(
                    id=patient_id,
                    full_name="Synthetic Patient",
                    email=f"{patient_id}@example.com",
                    password_hash="synthetic-test-hash",
                    role=UserRole.PATIENT,
                )
            )

            db.commit()

            group = create_grouped_schedule(
                db,
                patient_id,
                GroupedScheduleCreate(
                    name="Synthetic Medication",
                    instructions="Synthetic instructions",
                    times=["00:00"],
                    start=today,
                    timezone="UTC",
                ),
            )

            group_id = group.id

            schedule_id = db.scalar(
                select(MedicationSchedule.id).where(
                    MedicationSchedule.medication_id
                    == group_id
                )
            )

        barrier = Barrier(2)

        def record():
            with Session(pg_engine) as db:
                db.execute(
                    text("SET LOCAL statement_timeout = '15s'")
                )

                schedule = get_owned_schedule(
                    db,
                    patient_id,
                    group_id,
                    schedule_id,
                )

                assert schedule is not None

                barrier.wait(timeout=15)

                try:
                    create_adherence_event(
                        db,
                        schedule,
                        patient_id,
                        AdherenceEventCreate(
                            scheduled_for=(
                                f"{today}T00:00:00Z"
                            ),
                            status="taken",
                        ),
                    )

                    return "recorded"

                except InactiveScheduleError:
                    return "recording_blocked"

        def remove():
            with Session(pg_engine) as db:
                db.execute(
                    text("SET LOCAL statement_timeout = '15s'")
                )

                barrier.wait(timeout=15)

                medication = get_owned_group_for_update(
                    db,
                    patient_id,
                    group_id,
                )

                assert medication is not None

                try:
                    delete_grouped_schedule(
                        db,
                        medication,
                    )

                    return "deleted"

                except GroupedScheduleHistoryError:
                    return "deletion_blocked"

        with ThreadPoolExecutor(max_workers=2) as executor:
            recording = executor.submit(record)
            deletion = executor.submit(remove)

            results = (
                recording.result(timeout=40),
                deletion.result(timeout=40),
            )

        assert results in {
            ("recorded", "deletion_blocked"),
            ("recording_blocked", "deleted"),
        }

        with Session(pg_engine) as db:
            medication = db.get(
                Medication,
                group_id,
            )

            events = db.scalars(
                select(AdherenceEvent).where(
                    AdherenceEvent.schedule_id
                    == schedule_id
                )
            ).all()

            if results[0] == "recorded":
                assert medication is not None
                assert len(events) == 1

            else:
                assert medication is None
                assert events == []

    finally:
        with Session(pg_engine) as db:
            db.execute(
                delete(AuditLog).where(
                    AuditLog.actor_user_id == patient_id
                )
            )

            db.execute(
                delete(Medication).where(
                    Medication.patient_id == patient_id
                )
            )

            db.execute(
                delete(User).where(
                    User.id == patient_id
                )
            )

            db.commit()