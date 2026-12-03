from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.models import (
    CaregiverRelationshipStatus,
    PatientCaregiver,
    CaregiverAlert,
)
from app.services.caregiver_service import caregiver_has_access
from app.services.alert_service import (
    AlertAccessDeniedError,
    AlertNotFoundError,
    create_caregiver_alert,
    list_caregiver_alerts,
    acknowledge_caregiver_alert,
)
from app.services.alert_generation_service import (
    generate_patient_caregiver_alerts,
)
from tests.consent_helpers import create_accepted_relationship
from tests.test_alert_service import (
    create_account,
    sample_assessment,
)
from tests.test_registration import client


@pytest.fixture
def security_accounts(client):
    test_client, TestSession = client

    patient_id = create_account(
        test_client,
        "securitypatient@example.com",
    )

    caregiver_email = "securitycaregiver@example.com"

    caregiver_id = create_account(
        test_client,
        caregiver_email,
        caregiver=True,
    )

    with TestSession() as db:
        create_accepted_relationship(
            db,
            patient_id,
            caregiver_email,
        )

    return TestSession, patient_id, caregiver_id


DENIED_STATES = [
    (CaregiverRelationshipStatus.ACCEPTED, False),
    (CaregiverRelationshipStatus.PENDING, True),
    (CaregiverRelationshipStatus.PENDING, False),
    (CaregiverRelationshipStatus.DECLINED, True),
    (CaregiverRelationshipStatus.DECLINED, False),
    (CaregiverRelationshipStatus.REVOKED, True),
    (CaregiverRelationshipStatus.REVOKED, False),
    (None, True),
    (None, False),
]


def set_relationship_state(
    db,
    patient_id,
    caregiver_id,
    consent_status,
    is_active,
):
    """Deliberately simulate an inconsistent database record."""

    relationship = db.scalar(
        select(PatientCaregiver).where(
            PatientCaregiver.patient_id == patient_id,
            PatientCaregiver.caregiver_id == caregiver_id,
        )
    )

    assert relationship is not None

    relationship.status = consent_status
    relationship.is_active = is_active

    db.commit()


def test_accepted_active_relationship_allows_access(
    security_accounts,
):
    TestSession, patient_id, caregiver_id = security_accounts

    with TestSession() as db:
        assert caregiver_has_access(
            db, caregiver_id, patient_id
        )


@pytest.mark.parametrize(
    "consent_status,is_active",
    DENIED_STATES,
)
def test_invalid_consent_states_deny_access(
    security_accounts,
    consent_status,
    is_active,
):
    TestSession, patient_id, caregiver_id = security_accounts

    with TestSession() as db:
        set_relationship_state(
            db,
            patient_id,
            caregiver_id,
            consent_status,
            is_active,
        )

        assert not caregiver_has_access(
            db, caregiver_id, patient_id
        )


@pytest.mark.parametrize(
    "consent_status,is_active",
    DENIED_STATES,
)
def test_invalid_consent_prevents_alert_creation(
    security_accounts,
    consent_status,
    is_active,
):
    TestSession, patient_id, caregiver_id = security_accounts

    with TestSession() as db:
        set_relationship_state(
            db,
            patient_id,
            caregiver_id,
            consent_status,
            is_active,
        )

        with pytest.raises(AlertAccessDeniedError):
            create_caregiver_alert(
                db=db,
                patient_id=patient_id,
                caregiver_id=caregiver_id,
                assessment=sample_assessment(),
                severity="high",
                title="Security test",
                message="This alert must not be created.",
            )

        alerts = db.scalars(
            select(CaregiverAlert).where(
                CaregiverAlert.patient_id == patient_id,
                CaregiverAlert.caregiver_id == caregiver_id,
            )
        ).all()

        assert len(alerts) == 0


@pytest.mark.parametrize(
    "consent_status,is_active",
    DENIED_STATES,
)
def test_invalid_consent_hides_existing_alerts(
    security_accounts,
    consent_status,
    is_active,
):
    TestSession, patient_id, caregiver_id = security_accounts

    with TestSession() as db:
        alert = create_caregiver_alert(
            db=db,
            patient_id=patient_id,
            caregiver_id=caregiver_id,
            assessment=sample_assessment(),
            severity="high",
            title="Existing alert",
            message="Previously authorized alert.",
        )

        alert_id = alert.id

        assert len(
            list_caregiver_alerts(db, caregiver_id)
        ) == 1

        set_relationship_state(
            db,
            patient_id,
            caregiver_id,
            consent_status,
            is_active,
        )

        assert list_caregiver_alerts(
            db, caregiver_id
        ) == []

        # The historical record must still exist.
        assert db.get(CaregiverAlert, alert_id) is not None


@pytest.mark.parametrize(
    "consent_status,is_active",
    DENIED_STATES,
)
def test_invalid_consent_prevents_alert_acknowledgment(
    security_accounts,
    consent_status,
    is_active,
):
    TestSession, patient_id, caregiver_id = security_accounts

    with TestSession() as db:
        alert = create_caregiver_alert(
            db=db,
            patient_id=patient_id,
            caregiver_id=caregiver_id,
            assessment=sample_assessment(),
            severity="high",
            title="Acknowledgment security test",
            message="Consent is required.",
        )

        alert_id = alert.id

        set_relationship_state(
            db,
            patient_id,
            caregiver_id,
            consent_status,
            is_active,
        )

        with pytest.raises(AlertNotFoundError):
            acknowledge_caregiver_alert(
                db=db,
                caregiver_id=caregiver_id,
                alert_id=alert_id,
            )

        db.expire_all()

        stored_alert = db.get(CaregiverAlert, alert_id)

        assert stored_alert.is_acknowledged is False
        assert stored_alert.acknowledged_at is None


@pytest.mark.parametrize(
    "consent_status,is_active",
    DENIED_STATES,
)
def test_invalid_consent_excluded_from_alert_generation(
    security_accounts,
    consent_status,
    is_active,
):
    TestSession, patient_id, caregiver_id = security_accounts

    with TestSession() as db:
        set_relationship_state(
            db,
            patient_id,
            caregiver_id,
            consent_status,
            is_active,
        )

        with patch(
            "app.services.alert_generation_service."
            "get_patient_risk_assessment",
            return_value=sample_assessment(),
        ):
            result = generate_patient_caregiver_alerts(
                db=db,
                patient_id=patient_id,
            )

        assert result["should_alert"] is True
        assert result["caregivers_processed"] == 0
        assert result["alerts_created"] == 0
        assert result["alerts_existing"] == 0

        alerts = db.scalars(
            select(CaregiverAlert).where(
                CaregiverAlert.patient_id == patient_id,
                CaregiverAlert.caregiver_id == caregiver_id,
            )
        ).all()

        assert len(alerts) == 0
