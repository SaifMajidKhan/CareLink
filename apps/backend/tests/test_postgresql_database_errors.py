
from datetime import date, datetime, time, timezone
from uuid import uuid4

import pytest

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database_errors import (
    is_unique_constraint_violation,
)

from app.models import (
    User,
    UserRole,
    Medication,
    MedicationSchedule,
    AdherenceEvent,
    AdherenceStatus,
)

from tests.test_postgresql_integration import pg_engine


def make_user(email, user_id=None):
    return User(
        id=user_id or uuid4(),
        full_name="Synthetic PostgreSQL User",
        email=email,
        password_hash="test-only",
        role=UserRole.PATIENT,
        is_active=True,
    )


@pytest.mark.postgresql
def test_real_postgresql_duplicate_email_classification(
    pg_engine,
):
    email = f"{uuid4().hex}@example.com"

    with Session(pg_engine) as db:
        try:
            db.add(make_user(email))
            db.flush()

            db.add(make_user(email))

            with pytest.raises(IntegrityError) as captured:
                db.flush()

            assert is_unique_constraint_violation(
                captured.value,
                constraint_name="ix_users_email",
                sqlite_columns=("users.email",),
            )

        finally:
            db.rollback()


@pytest.mark.postgresql
def test_real_postgresql_unrelated_unique_constraint(
    pg_engine,
):
    user_id = uuid4()

    with Session(pg_engine) as db:
        try:
            db.add(
                make_user(
                    f"{uuid4().hex}@example.com",
                    user_id,
                )
            )

            db.flush()

            db.add(
                make_user(
                    f"{uuid4().hex}@example.com",
                    user_id,
                )
            )

            with pytest.raises(IntegrityError) as captured:
                db.flush()

            assert (
                captured.value.orig.sqlstate
                == "23505"
            )

            assert not is_unique_constraint_violation(
                captured.value,
                constraint_name="ix_users_email",
                sqlite_columns=("users.email",),
            )

        finally:
            db.rollback()


@pytest.fixture
def pg_adherence_context(pg_engine):
    with Session(pg_engine) as db:
        try:
            patient = make_user(
                f"{uuid4().hex}@example.com"
            )

            db.add(patient)
            db.flush()

            medication = Medication(
                patient_id=patient.id,
                name="Synthetic Test Medication",
                dosage="10 mg",
                start_date=date(2025, 1, 1),
                is_active=True,
            )

            db.add(medication)
            db.flush()

            schedule = MedicationSchedule(
                medication_id=medication.id,
                scheduled_time=time(8, 0),
                days_of_week=[],
                start_date=date(2025, 1, 1),
                is_active=True,
            )

            db.add(schedule)
            db.flush()

            yield db, patient.id, schedule.id

        finally:
            db.rollback()


def make_event(schedule_id, patient_id):
    return AdherenceEvent(
        schedule_id=schedule_id,
        recorded_by_user_id=patient_id,
        scheduled_for=datetime(
            2025, 1, 2, 8, 0,
            tzinfo=timezone.utc,
        ),
        status=AdherenceStatus.TAKEN,
    )


@pytest.mark.postgresql
def test_real_postgresql_duplicate_dose_classification(
    pg_adherence_context,
):
    db, patient_id, schedule_id = (
        pg_adherence_context
    )

    db.add(
        make_event(schedule_id, patient_id)
    )

    db.flush()

    db.add(
        make_event(schedule_id, patient_id)
    )

    with pytest.raises(IntegrityError) as captured:
        db.flush()

    assert is_unique_constraint_violation(
        captured.value,
        constraint_name=(
            "uq_adherence_schedule_occurrence"
        ),
        sqlite_columns=(
            "adherence_events.schedule_id",
            "adherence_events.scheduled_for",
        ),
    )


@pytest.mark.postgresql
def test_real_postgresql_foreign_key_not_duplicate_dose(
    pg_adherence_context,
):
    db, patient_id, _ = pg_adherence_context

    db.add(
        make_event(uuid4(), patient_id)
    )

    with pytest.raises(IntegrityError) as captured:
        db.flush()

    assert (
        captured.value.orig.sqlstate
        == "23503"
    )

    assert not is_unique_constraint_violation(
        captured.value,
        constraint_name=(
            "uq_adherence_schedule_occurrence"
        ),
        sqlite_columns=(
            "adherence_events.schedule_id",
            "adherence_events.scheduled_for",
        ),
    )
