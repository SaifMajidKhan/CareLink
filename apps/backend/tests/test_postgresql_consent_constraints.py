
from datetime import datetime, timezone

import pytest

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.test_postgresql_integration import pg_engine
from tests.test_postgresql_alerts import pg_accounts


ACTIVE_CONSTRAINT = (
    "ck_patient_caregivers_ck_caregiver_consent_active"
)

RESPONSE_CONSTRAINT = (
    "ck_patient_caregivers_ck_caregiver_consent_response"
)


@pytest.fixture
def consent_connection(pg_engine, pg_accounts):
    patient_id, caregiver_id = pg_accounts

    with pg_engine.connect() as connection:
        transaction = connection.begin()

        try:
            database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            assert database == "carelink_test_db"

            yield connection, patient_id, caregiver_id

        finally:
            transaction.rollback()


def update_relationship(
    connection,
    patient_id,
    caregiver_id,
    status,
    is_active,
    has_response,
):
    result = connection.execute(
        text("""
            UPDATE patient_caregivers
            SET
                status = :status,
                is_active = :is_active,
                responded_at = :responded_at
            WHERE patient_id = :patient_id
              AND caregiver_id = :caregiver_id
        """),
        {
            "patient_id": patient_id,
            "caregiver_id": caregiver_id,
            "status": status,
            "is_active": is_active,
            "responded_at": (
                datetime.now(timezone.utc)
                if has_response
                else None
            ),
        },
    )

    assert result.rowcount == 1


@pytest.mark.postgresql
@pytest.mark.parametrize(
    "status,is_active,has_response",
    [
        ("accepted", False, True),
        ("pending", True, False),
        ("declined", True, True),
        ("revoked", True, False),
    ],
)
def test_postgresql_rejects_invalid_active_state(
    consent_connection,
    status,
    is_active,
    has_response,
):
    connection, patient_id, caregiver_id = (
        consent_connection
    )

    with pytest.raises(IntegrityError) as exc:
        update_relationship(
            connection,
            patient_id,
            caregiver_id,
            status,
            is_active,
            has_response,
        )

    assert exc.value.orig.sqlstate == "23514"

    assert (
        exc.value.orig.diag.constraint_name
        == ACTIVE_CONSTRAINT
    )


@pytest.mark.postgresql
@pytest.mark.parametrize("is_active", [True, False])
def test_postgresql_rejects_null_consent(
    consent_connection,
    is_active,
):
    connection, patient_id, caregiver_id = (
        consent_connection
    )

    with pytest.raises(IntegrityError) as exc:
        update_relationship(
            connection,
            patient_id,
            caregiver_id,
            None,
            is_active,
            False,
        )

    assert exc.value.orig.sqlstate == "23502"
    assert exc.value.orig.diag.column_name == "status"


@pytest.mark.postgresql
@pytest.mark.parametrize(
    "status,is_active,has_response",
    [
        ("pending", False, True),
        ("accepted", True, False),
        ("declined", False, False),
    ],
)
def test_postgresql_rejects_invalid_response(
    consent_connection,
    status,
    is_active,
    has_response,
):
    connection, patient_id, caregiver_id = (
        consent_connection
    )

    with pytest.raises(IntegrityError) as exc:
        update_relationship(
            connection,
            patient_id,
            caregiver_id,
            status,
            is_active,
            has_response,
        )

    assert exc.value.orig.sqlstate == "23514"

    assert (
        exc.value.orig.diag.constraint_name
        == RESPONSE_CONSTRAINT
    )


@pytest.mark.postgresql
@pytest.mark.parametrize(
    "status,is_active,has_response",
    [
        ("pending", False, False),
        ("accepted", True, True),
        ("declined", False, True),
        ("revoked", False, False),
        ("revoked", False, True),
    ],
)
def test_postgresql_accepts_valid_consent(
    consent_connection,
    status,
    is_active,
    has_response,
):
    connection, patient_id, caregiver_id = (
        consent_connection
    )

    update_relationship(
        connection,
        patient_id,
        caregiver_id,
        status,
        is_active,
        has_response,
    )

    row = connection.execute(
        text("""
            SELECT status, is_active, responded_at
            FROM patient_caregivers
            WHERE patient_id = :patient_id
              AND caregiver_id = :caregiver_id
        """),
        {
            "patient_id": patient_id,
            "caregiver_id": caregiver_id,
        },
    ).mappings().one()

    assert row["status"] == status
    assert row["is_active"] is is_active

    assert (
        row["responded_at"] is not None
    ) == has_response


@pytest.mark.postgresql
def test_postgresql_rejects_unknown_consent_status(
    consent_connection,
):
    connection, patient_id, caregiver_id = (
        consent_connection
    )

    with pytest.raises(IntegrityError) as exc:
        update_relationship(
            connection,
            patient_id,
            caregiver_id,
            "unauthorized",
            False,
            False,
        )

    assert exc.value.orig.sqlstate == "23514"
