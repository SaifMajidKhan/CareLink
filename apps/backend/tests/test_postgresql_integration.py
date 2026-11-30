import uuid

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.database import DATABASE_URL
from app.models import AuditLog


TEST_DATABASE_NAME = "carelink_test_db"


@pytest.fixture
def pg_engine():
    """
    Connect only to the dedicated PostgreSQL test database.

    Never run these tests against the development database.
    """

    test_url = DATABASE_URL.set(
        database=TEST_DATABASE_NAME
    )

    engine = create_engine(
        test_url,
        pool_pre_ping=True,
    )

    try:
        with engine.connect() as connection:
            actual_database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if actual_database != TEST_DATABASE_NAME:
                raise RuntimeError(
                    "Refusing to test a non-test database"
                )

        yield engine

    finally:
        engine.dispose()


@pytest.mark.postgresql
def test_postgresql_schema_is_migrated(pg_engine):
    """Verify the real PostgreSQL database schema."""

    tables = set(inspect(pg_engine).get_table_names())

    expected = {
        "users",
        "patient_caregivers",
        "medications",
        "medication_schedules",
        "adherence_events",
        "audit_logs",
        "caregiver_alerts",
        "alembic_version",
    }

    assert expected.issubset(tables)

    with pg_engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

    assert revision == "7e4cc329d468"


@pytest.mark.postgresql
def test_postgresql_audit_rollback(pg_engine):
    """
    Verify that an uncommitted audit event is
    rolled back by the actual PostgreSQL database.
    """

    audit_id = uuid.uuid4()

    with Session(pg_engine) as db:
        audit = AuditLog(
            id=audit_id,
            actor_user_id=None,
            action="test.postgresql_rollback",
            entity_type="integration_test",
            entity_id=str(audit_id),
            details={"test": True},
        )

        db.add(audit)
        db.flush()

        stored = db.scalar(
            select(AuditLog).where(
                AuditLog.id == audit_id
            )
        )

        assert stored is not None

        db.rollback()

    with Session(pg_engine) as db:
        stored = db.scalar(
            select(AuditLog).where(
                AuditLog.id == audit_id
            )
        )

        assert stored is None