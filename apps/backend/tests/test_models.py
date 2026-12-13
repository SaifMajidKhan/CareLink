from sqlalchemy import create_engine, inspect

from app.models import Base


EXPECTED_TABLES = {
    "users",
    "patient_caregivers",
    "medications",
    "medication_schedules",
    "adherence_events",
    "audit_logs",
    "caregiver_alerts",
    "auth_sessions",
    "social_identities",
    "auth_refresh_tokens",
}


def test_all_core_tables_exist():
    """Check that all ten CareLink tables are registered."""

    actual_tables = set(Base.metadata.tables.keys())

    assert EXPECTED_TABLES.issubset(actual_tables)


def test_tables_can_be_created_in_test_database():
    """Check that our models can create tables in a temporary database."""

    engine = create_engine("sqlite:///:memory:")

    try:
        Base.metadata.create_all(bind=engine)

        inspector = inspect(engine)
        actual_tables = set(inspector.get_table_names())

        assert EXPECTED_TABLES.issubset(actual_tables)

    finally:
        engine.dispose()


def test_users_table_has_required_columns():
    """Check that the users table contains its essential fields."""

    users_table = Base.metadata.tables["users"]

    expected_columns = {
        "id",
        "full_name",
        "email",
        "password_hash",
        "role",
        "is_active",
    }

    actual_columns = set(users_table.columns.keys())

    assert expected_columns.issubset(actual_columns)