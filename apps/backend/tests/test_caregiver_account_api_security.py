
from uuid import UUID

import pytest

from app.models import CaregiverAlert

from tests.test_registration import client

from tests.test_caregiver_alert_api import setup_alert

from tests.test_caregiver_dashboard import (
    adherence_url,
    risk_url,
)

from tests.test_caregiver_account_security import (
    invalidate_account,
)


@pytest.fixture
def linked_alert_accounts(client):
    test_client, TestSession = client

    patient, caregiver, patient_id, alert_id = setup_alert(
        test_client,
        TestSession,
        "accountapisecurity",
    )

    return (
        test_client,
        TestSession,
        patient,
        caregiver,
        patient_id,
        alert_id,
    )


@pytest.mark.parametrize(
    "state",
    ["inactive", "wrong-role"],
)
@pytest.mark.parametrize(
    "endpoint",
    [adherence_url, risk_url],
    ids=["adherence", "risk"],
)
def test_invalid_patient_denies_dashboard_access(
    linked_alert_accounts,
    state,
    endpoint,
):
    (
        test_client,
        TestSession,
        patient,
        caregiver,
        patient_id,
        alert_id,
    ) = linked_alert_accounts

    url = endpoint(patient_id)

    before = test_client.get(
        url,
        headers=caregiver["headers"],
    )

    assert before.status_code == 200

    with TestSession() as db:
        invalidate_account(
            db,
            UUID(patient_id),
            UUID(str(caregiver["id"])),
            "patient",
            state,
        )

    after = test_client.get(
        url,
        headers=caregiver["headers"],
    )

    assert after.status_code == 404
    assert after.json()["detail"] == (
        "Linked patient not found"
    )


@pytest.mark.parametrize(
    "state",
    ["inactive", "wrong-role"],
)
@pytest.mark.parametrize(
    "unacknowledged_only",
    [False, True],
)
def test_invalid_patient_hides_alerts(
    linked_alert_accounts,
    state,
    unacknowledged_only,
):
    (
        test_client,
        TestSession,
        patient,
        caregiver,
        patient_id,
        alert_id,
    ) = linked_alert_accounts

    url = "/caregiver-alerts"

    if unacknowledged_only:
        url += "?unacknowledged_only=true"

    before = test_client.get(
        url,
        headers=caregiver["headers"],
    )

    assert before.status_code == 200
    assert len(before.json()) == 1
    assert before.json()[0]["id"] == alert_id

    with TestSession() as db:
        invalidate_account(
            db,
            UUID(patient_id),
            UUID(str(caregiver["id"])),
            "patient",
            state,
        )

    after = test_client.get(
        url,
        headers=caregiver["headers"],
    )

    assert after.status_code == 200
    assert after.json() == []

    # Historical records must remain stored.
    with TestSession() as db:
        assert db.get(
            CaregiverAlert,
            UUID(alert_id),
        ) is not None


@pytest.mark.parametrize(
    "state",
    ["inactive", "wrong-role"],
)
def test_invalid_patient_prevents_acknowledgment(
    linked_alert_accounts,
    state,
):
    (
        test_client,
        TestSession,
        patient,
        caregiver,
        patient_id,
        alert_id,
    ) = linked_alert_accounts

    with TestSession() as db:
        invalidate_account(
            db,
            UUID(patient_id),
            UUID(str(caregiver["id"])),
            "patient",
            state,
        )

    response = test_client.patch(
        f"/caregiver-alerts/{alert_id}/acknowledge",
        headers=caregiver["headers"],
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Alert not found"

    with TestSession() as db:
        stored_alert = db.get(
            CaregiverAlert,
            UUID(alert_id),
        )

        assert stored_alert is not None
        assert stored_alert.is_acknowledged is False
        assert stored_alert.acknowledged_at is None


@pytest.mark.parametrize(
    "state,expected_status",
    [
        ("inactive", 401),
        ("wrong-role", 403),
    ],
)
@pytest.mark.parametrize(
    "operation",
    [
        "adherence",
        "risk",
        "list-alerts",
        "acknowledge-alert",
    ],
)
def test_invalid_caregiver_cannot_use_existing_token(
    linked_alert_accounts,
    state,
    expected_status,
    operation,
):
    (
        test_client,
        TestSession,
        patient,
        caregiver,
        patient_id,
        alert_id,
    ) = linked_alert_accounts

    operations = {
        "adherence": (
            "GET",
            adherence_url(patient_id),
        ),
        "risk": (
            "GET",
            risk_url(patient_id),
        ),
        "list-alerts": (
            "GET",
            "/caregiver-alerts",
        ),
        "acknowledge-alert": (
            "PATCH",
            f"/caregiver-alerts/{alert_id}/acknowledge",
        ),
    }

    method, url = operations[operation]

    # Confirm the existing token works before
    # invalidating the caregiver account.
    before = test_client.get(
        "/caregiver-alerts",
        headers=caregiver["headers"],
    )

    assert before.status_code == 200
    assert len(before.json()) == 1

    with TestSession() as db:
        invalidate_account(
            db,
            UUID(patient_id),
            UUID(str(caregiver["id"])),
            "caregiver",
            state,
        )

    response = test_client.request(
        method,
        url,
        headers=caregiver["headers"],
    )

    assert response.status_code == expected_status

    if expected_status == 401:
        assert response.headers.get(
            "WWW-Authenticate"
        ) == "Bearer"

    # Denied requests must not acknowledge alerts.
    with TestSession() as db:
        stored_alert = db.get(
            CaregiverAlert,
            UUID(alert_id),
        )

        assert stored_alert is not None
        assert stored_alert.is_acknowledged is False
        assert stored_alert.acknowledged_at is None
