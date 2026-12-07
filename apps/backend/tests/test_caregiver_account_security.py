
from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.models import (
    User,
    UserRole,
    CaregiverAlert,
)

from app.services.caregiver_service import (
    caregiver_has_access,
)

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

from tests.test_registration import client

from tests.test_caregiver_consent_security import (
    security_accounts,
)

from tests.test_alert_service import sample_assessment


INVALID_ACCOUNT_STATES = [
    ("patient", "inactive"),
    ("patient", "wrong-role"),
    ("caregiver", "inactive"),
    ("caregiver", "wrong-role"),
]


def invalidate_account(
    db,
    patient_id,
    caregiver_id,
    account,
    state,
):
    user_id = (
        patient_id
        if account == "patient"
        else caregiver_id
    )

    user = db.get(User, user_id)

    assert user is not None

    if state == "inactive":
        user.is_active = False

    elif state == "wrong-role":
        user.role = UserRole.ADMIN

    else:
        raise AssertionError(
            "Unknown test account state"
        )

    db.commit()


def create_test_alert(
    db,
    patient_id,
    caregiver_id,
):
    return create_caregiver_alert(
        db=db,
        patient_id=patient_id,
        caregiver_id=caregiver_id,
        assessment=sample_assessment(),
        severity="high",
        title="Account security test",
        message="Synthetic test alert.",
    )


@pytest.mark.parametrize(
    "account,state",
    INVALID_ACCOUNT_STATES,
)
def test_invalid_account_denies_caregiver_access(
    security_accounts,
    account,
    state,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        assert caregiver_has_access(
            db,
            caregiver_id,
            patient_id,
        )

        invalidate_account(
            db,
            patient_id,
            caregiver_id,
            account,
            state,
        )

        assert not caregiver_has_access(
            db,
            caregiver_id,
            patient_id,
        )


@pytest.mark.parametrize(
    "account,state",
    INVALID_ACCOUNT_STATES,
)
def test_invalid_account_prevents_alert_creation(
    security_accounts,
    account,
    state,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        invalidate_account(
            db,
            patient_id,
            caregiver_id,
            account,
            state,
        )

        with pytest.raises(AlertAccessDeniedError):
            create_test_alert(
                db,
                patient_id,
                caregiver_id,
            )

        alerts = db.scalars(
            select(CaregiverAlert).where(
                CaregiverAlert.patient_id
                == patient_id,
                CaregiverAlert.caregiver_id
                == caregiver_id,
            )
        ).all()

        assert alerts == []


@pytest.mark.parametrize(
    "account,state",
    INVALID_ACCOUNT_STATES,
)
def test_invalid_account_hides_existing_alerts(
    security_accounts,
    account,
    state,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        alert = create_test_alert(
            db,
            patient_id,
            caregiver_id,
        )

        alert_id = alert.id

        assert len(
            list_caregiver_alerts(
                db,
                caregiver_id,
            )
        ) == 1

        invalidate_account(
            db,
            patient_id,
            caregiver_id,
            account,
            state,
        )

        assert list_caregiver_alerts(
            db,
            caregiver_id,
        ) == []

        # Preserve historical alert records.
        assert db.get(
            CaregiverAlert,
            alert_id,
        ) is not None


@pytest.mark.parametrize(
    "account,state",
    INVALID_ACCOUNT_STATES,
)
def test_invalid_account_prevents_acknowledgment(
    security_accounts,
    account,
    state,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        alert = create_test_alert(
            db,
            patient_id,
            caregiver_id,
        )

        alert_id = alert.id

        invalidate_account(
            db,
            patient_id,
            caregiver_id,
            account,
            state,
        )

        with pytest.raises(AlertNotFoundError):
            acknowledge_caregiver_alert(
                db=db,
                caregiver_id=caregiver_id,
                alert_id=alert_id,
            )

        db.expire_all()

        stored_alert = db.get(
            CaregiverAlert,
            alert_id,
        )

        assert stored_alert is not None
        assert stored_alert.is_acknowledged is False
        assert stored_alert.acknowledged_at is None


@pytest.mark.parametrize(
    "account,state",
    INVALID_ACCOUNT_STATES,
)
def test_invalid_account_excluded_from_generation(
    security_accounts,
    account,
    state,
):
    TestSession, patient_id, caregiver_id = (
        security_accounts
    )

    with TestSession() as db:
        invalidate_account(
            db,
            patient_id,
            caregiver_id,
            account,
            state,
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
                CaregiverAlert.patient_id
                == patient_id,
                CaregiverAlert.caregiver_id
                == caregiver_id,
            )
        ).all()

        assert alerts == []
