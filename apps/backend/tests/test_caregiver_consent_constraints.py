
from datetime import datetime, timezone

import pytest

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import (
    CaregiverRelationshipStatus,
    PatientCaregiver,
)

from tests.test_caregiver_consent_security import (
    security_accounts,
)
from tests.test_registration import client


INVALID_ACTIVE_STATES = [
    (CaregiverRelationshipStatus.ACCEPTED, False),
    (CaregiverRelationshipStatus.PENDING, True),
    (CaregiverRelationshipStatus.DECLINED, True),
    (CaregiverRelationshipStatus.REVOKED, True),
]


def get_relationship(db, patient_id, caregiver_id):
    relationship = db.scalar(
        select(PatientCaregiver).where(
            PatientCaregiver.patient_id == patient_id,
            PatientCaregiver.caregiver_id == caregiver_id,
        )
    )

    assert relationship is not None

    return relationship


@pytest.mark.parametrize(
    "status,is_active",
    INVALID_ACTIVE_STATES,
)
def test_database_rejects_inconsistent_active_state(
    security_accounts,
    status,
    is_active,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        relationship = get_relationship(
            db,
            patient_id,
            caregiver_id,
        )

        relationship.status = status
        relationship.is_active = is_active

        if status == CaregiverRelationshipStatus.PENDING:
            relationship.responded_at = None

        with pytest.raises(IntegrityError) as exc:
            db.flush()

        assert (
            "ck_patient_caregivers_ck_caregiver_consent_active"
            in str(exc.value.orig)
        )

        db.rollback()

        restored = get_relationship(
            db,
            patient_id,
            caregiver_id,
        )

        assert restored.status == (
            CaregiverRelationshipStatus.ACCEPTED
        )
        assert restored.is_active is True


@pytest.mark.parametrize("is_active", [True, False])
def test_database_rejects_null_consent_status(
    security_accounts,
    is_active,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        relationship = get_relationship(
            db,
            patient_id,
            caregiver_id,
        )

        relationship.status = None
        relationship.is_active = is_active

        with pytest.raises(IntegrityError) as exc:
            db.flush()

        assert "NOT NULL" in str(exc.value.orig)

        db.rollback()


@pytest.mark.parametrize(
    "status,is_active,has_response",
    [
        (
            CaregiverRelationshipStatus.PENDING,
            False,
            True,
        ),
        (
            CaregiverRelationshipStatus.ACCEPTED,
            True,
            False,
        ),
        (
            CaregiverRelationshipStatus.DECLINED,
            False,
            False,
        ),
    ],
)
def test_database_rejects_invalid_response_timestamp(
    security_accounts,
    status,
    is_active,
    has_response,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        relationship = get_relationship(
            db,
            patient_id,
            caregiver_id,
        )

        relationship.status = status
        relationship.is_active = is_active

        relationship.responded_at = (
            datetime.now(timezone.utc)
            if has_response
            else None
        )

        with pytest.raises(IntegrityError) as exc:
            db.flush()

        assert (
            "ck_patient_caregivers_ck_caregiver_consent_response"
            in str(exc.value.orig)
        )

        db.rollback()


@pytest.mark.parametrize(
    "status,is_active,has_response",
    [
        (
            CaregiverRelationshipStatus.PENDING,
            False,
            False,
        ),
        (
            CaregiverRelationshipStatus.ACCEPTED,
            True,
            True,
        ),
        (
            CaregiverRelationshipStatus.DECLINED,
            False,
            True,
        ),
        (
            CaregiverRelationshipStatus.REVOKED,
            False,
            False,
        ),
        (
            CaregiverRelationshipStatus.REVOKED,
            False,
            True,
        ),
    ],
)
def test_database_accepts_valid_consent_state(
    security_accounts,
    status,
    is_active,
    has_response,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        relationship = get_relationship(
            db,
            patient_id,
            caregiver_id,
        )

        relationship.status = status
        relationship.is_active = is_active

        relationship.responded_at = (
            datetime.now(timezone.utc)
            if has_response
            else None
        )

        db.commit()
        db.refresh(relationship)

        assert relationship.status == status
        assert relationship.is_active == is_active

        assert (
            relationship.responded_at is not None
        ) == has_response


def test_database_rejects_unknown_consent_status(
    security_accounts,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        relationship = get_relationship(
            db,
            patient_id,
            caregiver_id,
        )

        relationship.status = "unauthorized"
        relationship.is_active = False

        with pytest.raises(IntegrityError):
            db.flush()

        db.rollback()
