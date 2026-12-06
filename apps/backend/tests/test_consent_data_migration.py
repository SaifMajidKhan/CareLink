
import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from alembic.migration import MigrationContext
from alembic.operations import Operations


MIGRATIONS_DIR = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
)


@pytest.fixture
def migration_module():
    files = list(
        MIGRATIONS_DIR.glob(
            "*_migrate_legacy_caregiver_relationships*.py"
        )
    )

    assert len(files) == 1

    spec = importlib.util.spec_from_file_location(
        "consent_data_migration",
        files[0],
    )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


@pytest.fixture
def migration_database():
    engine = sa.create_engine("sqlite://")

    try:
        with engine.begin() as connection:
            connection.execute(
                sa.text("""
                    CREATE TABLE patient_caregivers (
                        id INTEGER PRIMARY KEY,
                        status VARCHAR(20),
                        is_active BOOLEAN NOT NULL,
                        responded_at TIMESTAMP
                    )
                """)
            )

            yield connection

    finally:
        engine.dispose()


def insert_relationship(
    connection,
    status,
    is_active,
    responded_at=None,
):
    connection.execute(
        sa.text("""
            INSERT INTO patient_caregivers (
                id,
                status,
                is_active,
                responded_at
            )
            VALUES (
                1,
                :status,
                :is_active,
                :responded_at
            )
        """),
        {
            "status": status,
            "is_active": is_active,
            "responded_at": responded_at,
        },
    )


def run_migration(connection, migration_module):
    context = MigrationContext.configure(connection)

    with Operations.context(context):
        migration_module.upgrade()


def get_relationship(connection):
    return connection.execute(
        sa.text("""
            SELECT
                id,
                status,
                is_active,
                responded_at
            FROM patient_caregivers
            WHERE id = 1
        """)
    ).mappings().one()


def test_legacy_active_becomes_pending(
    migration_database,
    migration_module,
):
    connection = migration_database

    insert_relationship(connection, None, True)

    run_migration(connection, migration_module)

    row = get_relationship(connection)

    assert row["id"] == 1
    assert row["status"] == "pending"
    assert row["is_active"] == 0
    assert row["responded_at"] is None


def test_legacy_inactive_becomes_revoked(
    migration_database,
    migration_module,
):
    connection = migration_database

    insert_relationship(connection, None, False)

    run_migration(connection, migration_module)

    row = get_relationship(connection)

    assert row["id"] == 1
    assert row["status"] == "revoked"
    assert row["is_active"] == 0
    assert row["responded_at"] is None


@pytest.mark.parametrize(
    "status,is_active",
    [
        ("pending", False),
        ("accepted", True),
        ("declined", False),
        ("revoked", False),
        ("pending", True),
        ("accepted", False),
        ("declined", True),
        ("revoked", True),
    ],
)
def test_explicit_consent_states_are_preserved(
    migration_database,
    migration_module,
    status,
    is_active,
):
    connection = migration_database

    insert_relationship(
        connection,
        status,
        is_active,
        responded_at="2026-12-01 12:00:00",
    )

    before = dict(get_relationship(connection))

    run_migration(connection, migration_module)

    after = dict(get_relationship(connection))

    assert before == after


@pytest.mark.parametrize("is_active", [True, False])
def test_migration_is_idempotent(
    migration_database,
    migration_module,
    is_active,
):
    connection = migration_database

    insert_relationship(
        connection,
        None,
        is_active,
    )

    run_migration(connection, migration_module)

    first_result = dict(get_relationship(connection))

    run_migration(connection, migration_module)

    second_result = dict(get_relationship(connection))

    assert first_result == second_result


def test_empty_database_migration_succeeds(
    migration_database,
    migration_module,
):
    connection = migration_database

    run_migration(connection, migration_module)

    count = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM patient_caregivers"
        )
    ).scalar_one()

    assert count == 0


def test_unsafe_downgrade_is_rejected(
    migration_module,
):
    with pytest.raises(
        RuntimeError,
        match="cannot be safely reversed",
    ):
        migration_module.downgrade()


from tests.test_postgresql_integration import pg_engine


@pytest.fixture
def postgresql_migration_database(pg_engine):
    with pg_engine.connect() as connection:
        transaction = connection.begin()

        try:
            actual_database = connection.execute(
                sa.text("SELECT current_database()")
            ).scalar_one()

            assert actual_database == "carelink_test_db"

            connection.execute(
                sa.text("""
                    CREATE TEMPORARY TABLE patient_caregivers (
                        id INTEGER PRIMARY KEY,
                        status VARCHAR(20),
                        is_active BOOLEAN NOT NULL,
                        responded_at TIMESTAMPTZ,
                        CHECK (
                            status IN (
                                'pending',
                                'accepted',
                                'declined',
                                'revoked'
                            )
                        )
                    ) ON COMMIT DROP
                """)
            )

            connection.execute(
                sa.text(
                    "SET LOCAL search_path TO pg_temp"
                )
            )

            yield connection

        finally:
            transaction.rollback()


@pytest.mark.postgresql
def test_postgresql_legacy_active_requires_consent(
    postgresql_migration_database,
    migration_module,
):
    connection = postgresql_migration_database

    insert_relationship(connection, None, True)

    run_migration(connection, migration_module)

    row = get_relationship(connection)

    assert row["id"] == 1
    assert row["status"] == "pending"
    assert row["is_active"] is False
    assert row["responded_at"] is None


@pytest.mark.postgresql
def test_postgresql_legacy_inactive_remains_revoked(
    postgresql_migration_database,
    migration_module,
):
    connection = postgresql_migration_database

    insert_relationship(connection, None, False)

    run_migration(connection, migration_module)

    row = get_relationship(connection)

    assert row["id"] == 1
    assert row["status"] == "revoked"
    assert row["is_active"] is False
    assert row["responded_at"] is None


@pytest.mark.postgresql
@pytest.mark.parametrize(
    "status,is_active",
    [
        ("pending", False),
        ("accepted", True),
        ("declined", False),
        ("revoked", False),
    ],
)
def test_postgresql_preserves_explicit_consent(
    postgresql_migration_database,
    migration_module,
    status,
    is_active,
):
    connection = postgresql_migration_database

    insert_relationship(
        connection,
        status,
        is_active,
        responded_at="2026-12-01 12:00:00+00",
    )

    before = dict(get_relationship(connection))

    run_migration(connection, migration_module)

    after = dict(get_relationship(connection))

    assert before == after


@pytest.mark.postgresql
def test_postgresql_migration_is_idempotent(
    postgresql_migration_database,
    migration_module,
):
    connection = postgresql_migration_database

    insert_relationship(connection, None, True)

    run_migration(connection, migration_module)

    first_result = dict(get_relationship(connection))

    run_migration(connection, migration_module)

    second_result = dict(get_relationship(connection))

    assert first_result == second_result
