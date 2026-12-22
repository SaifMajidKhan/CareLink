
import sqlite3

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from sqlalchemy.exc import IntegrityError

from app.core.database_errors import (
    is_unique_constraint_violation,
)
from app.models import UserRole
from app.schemas.user import UserCreate
from app.services.user_service import (
    EmailAlreadyRegisteredError,
    register_user,
)

from datetime import datetime, date, time, timezone
from uuid import uuid4

from app.schemas.adherence import AdherenceEventCreate

from app.services.adherence_service import (
    DuplicateDoseEventError,
    create_adherence_event,
)


def wrap_error(original):
    return IntegrityError(
        "Synthetic SQL statement",
        {},
        original,
    )


def postgres_error(sqlstate, constraint_name):
    original = Exception("Synthetic database error")

    original.sqlstate = sqlstate

    original.diag = SimpleNamespace(
        constraint_name=constraint_name,
    )

    return wrap_error(original)


@pytest.mark.parametrize(
    "sqlstate, constraint_name, expected",
    [
        ("23505", "ix_users_email", True),
        ("23505", "users_pkey", False),
        ("23505", None, False),
        ("23503", "ix_users_email", False),
        ("23502", "ix_users_email", False),
        ("23514", "ix_users_email", False),
        ("22001", "ix_users_email", False),
    ],
)
def test_postgresql_email_constraint_classification(
    sqlstate,
    constraint_name,
    expected,
):
    error = postgres_error(
        sqlstate,
        constraint_name,
    )

    result = is_unique_constraint_violation(
        error,
        constraint_name="ix_users_email",
        sqlite_columns=("users.email",),
    )

    assert result is expected


@pytest.mark.parametrize(
    "sqlstate, constraint_name, expected",
    [
        (
            "23505",
            "uq_adherence_schedule_occurrence",
            True,
        ),
        (
            "23505",
            "adherence_events_pkey",
            False,
        ),
        (
            "23503",
            "uq_adherence_schedule_occurrence",
            False,
        ),
    ],
)
def test_postgresql_adherence_constraint_classification(
    sqlstate,
    constraint_name,
    expected,
):
    error = postgres_error(
        sqlstate,
        constraint_name,
    )

    result = is_unique_constraint_violation(
        error,
        constraint_name=(
            "uq_adherence_schedule_occurrence"
        ),
        sqlite_columns=(
            "adherence_events.schedule_id",
            "adherence_events.scheduled_for",
        ),
    )

    assert result is expected


@pytest.fixture
def sqlite_connection():
    connection = sqlite3.connect(":memory:")

    connection.execute("PRAGMA foreign_keys = ON")

    connection.executescript("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL
        );

        CREATE TABLE adherence_events (
            id INTEGER PRIMARY KEY,
            schedule_id INTEGER NOT NULL,
            scheduled_for TEXT NOT NULL,
            UNIQUE(schedule_id, scheduled_for)
        );

        INSERT INTO users
        VALUES (1, 'test@example.com', 'Test User');

        INSERT INTO adherence_events
        VALUES (1, 10, '2026-11-15T08:00:00');
    """)

    try:
        yield connection

    finally:
        connection.close()


@pytest.mark.parametrize(
    "statement, expected",
    [
        (
            "INSERT INTO users VALUES "
            "(2, 'test@example.com', 'Other User')",
            True,
        ),
        (
            "INSERT INTO users VALUES "
            "(1, 'other@example.com', 'Other User')",
            False,
        ),
        (
            "INSERT INTO users VALUES "
            "(2, 'other@example.com', NULL)",
            False,
        ),
        (
            "INSERT INTO adherence_events VALUES "
            "(2, 10, '2026-11-15T08:00:00')",
            False,
        ),
    ],
)
def test_real_sqlite_email_constraint_classification(
    sqlite_connection,
    statement,
    expected,
):
    with pytest.raises(
        sqlite3.IntegrityError
    ) as captured:
        sqlite_connection.execute(statement)

    error = wrap_error(captured.value)

    assert is_unique_constraint_violation(
        error,
        constraint_name="ix_users_email",
        sqlite_columns=("users.email",),
    ) is expected


@pytest.mark.parametrize(
    "statement, expected",
    [
        (
            "INSERT INTO adherence_events VALUES "
            "(2, 10, '2026-11-15T08:00:00')",
            True,
        ),
        (
            "INSERT INTO adherence_events VALUES "
            "(1, 20, '2026-11-16T08:00:00')",
            False,
        ),
        (
            "INSERT INTO adherence_events VALUES "
            "(2, NULL, '2026-11-16T08:00:00')",
            False,
        ),
    ],
)
def test_real_sqlite_adherence_constraint_classification(
    sqlite_connection,
    statement,
    expected,
):
    with pytest.raises(
        sqlite3.IntegrityError
    ) as captured:
        sqlite_connection.execute(statement)

    error = wrap_error(captured.value)

    assert is_unique_constraint_violation(
        error,
        constraint_name=(
            "uq_adherence_schedule_occurrence"
        ),
        sqlite_columns=(
            "adherence_events.schedule_id",
            "adherence_events.scheduled_for",
        ),
    ) is expected


def test_unknown_database_error_not_classified():
    error = wrap_error(
        RuntimeError("Synthetic unknown database error")
    )

    assert not is_unique_constraint_violation(
        error,
        constraint_name="ix_users_email",
        sqlite_columns=("users.email",),
    )


@pytest.mark.parametrize(
    "role",
    [
        UserRole.PATIENT,
        UserRole.CAREGIVER,
    ],
)
def test_registration_duplicate_constraint_mapped(role):
    db = Mock()

    db.scalar.return_value = None

    db.commit.side_effect = postgres_error(
        "23505",
        "ix_users_email",
    )

    data = UserCreate(
        full_name="Synthetic User",
        email="synthetic@example.com",
        password="SecurePassword123!",
    )

    with patch(
        "app.services.user_service.hash_password",
        return_value="synthetic-hash",
    ):
        with pytest.raises(
            EmailAlreadyRegisteredError
        ):
            register_user(db, data, role)

    db.rollback.assert_called_once()
    db.refresh.assert_not_called()


@pytest.mark.parametrize(
    "sqlstate, constraint_name",
    [
        ("23505", "users_pkey"),
        ("23502", None),
        ("23514", "unrelated_constraint"),
    ],
)
def test_registration_unrelated_integrity_error_propagates(
    sqlstate,
    constraint_name,
):
    db = Mock()
    db.scalar.return_value = None

    original_error = postgres_error(
        sqlstate,
        constraint_name,
    )

    db.commit.side_effect = original_error

    data = UserCreate(
        full_name="Synthetic User",
        email="synthetic@example.com",
        password="SecurePassword123!",
    )

    with patch(
        "app.services.user_service.hash_password",
        return_value="synthetic-hash",
    ):
        with pytest.raises(
            IntegrityError
        ) as captured:
            register_user(
                db,
                data,
                UserRole.PATIENT,
            )

    assert captured.value is original_error

    db.rollback.assert_called_once()
    db.refresh.assert_not_called()


@pytest.fixture
def adherence_error_context():
    db = Mock()

    patient_id = uuid4()
    medication_id = uuid4()

    medication = SimpleNamespace(
        id=medication_id,
        patient_id=patient_id,
        is_active=True,
    )

    schedule = SimpleNamespace(
        id=uuid4(),
        medication_id=medication_id,
        medication=medication,
        is_active=True,
        start_date=date(2025, 1, 1),
        end_date=None,
        scheduled_time=time(8, 0),
        timezone_name="UTC",
        days_of_week=[],
    )

    db.scalar.side_effect = [
        medication,
        schedule,
    ]

    data = AdherenceEventCreate(
        scheduled_for=datetime(
            2025, 1, 2, 8, 0,
            tzinfo=timezone.utc,
        ),
        status="taken",
    )

    return db, schedule, patient_id, data


def test_adherence_duplicate_constraint_mapped(
    adherence_error_context,
):
    db, schedule, patient_id, data = (
        adherence_error_context
    )

    db.commit.side_effect = postgres_error(
        "23505",
        "uq_adherence_schedule_occurrence",
    )

    with pytest.raises(DuplicateDoseEventError):
        create_adherence_event(
            db,
            schedule,
            patient_id,
            data,
        )

    db.rollback.assert_called_once()
    db.refresh.assert_not_called()


@pytest.mark.parametrize(
    "sqlstate, constraint_name",
    [
        ("23505", "adherence_events_pkey"),
        ("23503", "unrelated_foreign_key"),
        ("23502", None),
        ("23514", "unrelated_check_constraint"),
    ],
)
def test_adherence_unrelated_integrity_error_propagates(
    adherence_error_context,
    sqlstate,
    constraint_name,
):
    db, schedule, patient_id, data = (
        adherence_error_context
    )

    original_error = postgres_error(
        sqlstate,
        constraint_name,
    )

    db.commit.side_effect = original_error

    with pytest.raises(IntegrityError) as captured:
        create_adherence_event(
            db,
            schedule,
            patient_id,
            data,
        )

    assert captured.value is original_error

    db.rollback.assert_called_once()
    db.refresh.assert_not_called()
