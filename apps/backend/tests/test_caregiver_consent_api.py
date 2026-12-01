from uuid import UUID, uuid4

import pytest

from app.services.caregiver_consent_service import (
    invite_caregiver,
)

from tests.test_registration import client

from tests.test_medications import (
    register_and_login,
)

from tests.test_caregiver_api import (
    register_caregiver,
)


@pytest.fixture
def consent_setup(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "consentapipatient@example.com",
    )

    caregiver_email = (
        "consentapicaregiver@example.com"
    )

    caregiver = register_caregiver(
        test_client,
        caregiver_email,
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db=db,
            patient_id=UUID(str(patient["id"])),
            caregiver_email=caregiver_email,
            relationship_type="family",
        )

        invitation_id = str(invitation.id)

    return (
        test_client,
        patient,
        caregiver,
        invitation_id,
    )


def test_caregiver_can_list_pending_invitations(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    response = test_client.get(
        "/caregivers/invitations",
        headers=caregiver["headers"],
    )

    assert response.status_code == 200

    invitations = response.json()

    assert len(invitations) == 1
    assert invitations[0]["id"] == invitation_id
    assert invitations[0]["status"] == "pending"
    assert invitations[0]["is_active"] is False
    assert invitations[0]["responded_at"] is None


def test_caregiver_can_accept_invitation_api(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    response = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/accept",
        headers=caregiver["headers"],
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "accepted"
    assert data["is_active"] is True
    assert data["responded_at"] is not None

    listed = test_client.get(
        "/caregivers/invitations",
        headers=caregiver["headers"],
    )

    assert listed.status_code == 200
    assert listed.json() == []


def test_caregiver_can_decline_invitation_api(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    response = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/decline",
        headers=caregiver["headers"],
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "declined"
    assert data["is_active"] is False
    assert data["responded_at"] is not None


def test_other_caregiver_cannot_access_invitation(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    other = register_caregiver(
        test_client,
        "otherconsentapi@example.com",
    )

    listed = test_client.get(
        "/caregivers/invitations",
        headers=other["headers"],
    )

    assert listed.status_code == 200
    assert listed.json() == []

    response = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/accept",
        headers=other["headers"],
    )

    assert response.status_code == 404

    response = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/decline",
        headers=other["headers"],
    )

    assert response.status_code == 404


def test_patient_cannot_answer_invitation(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    listed = test_client.get(
        "/caregivers/invitations",
        headers=patient["headers"],
    )

    assert listed.status_code == 403

    response = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/accept",
        headers=patient["headers"],
    )

    assert response.status_code == 403

    response = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/decline",
        headers=patient["headers"],
    )

    assert response.status_code == 403


def test_invitation_endpoints_require_authentication(
    consent_setup,
):
    test_client, _, _, invitation_id = consent_setup

    listed = test_client.get(
        "/caregivers/invitations",
    )

    assert listed.status_code == 401

    response = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/accept",
    )

    assert response.status_code == 401

    response = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/decline",
    )

    assert response.status_code == 401


def test_invitation_cannot_be_answered_twice(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    first = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/accept",
        headers=caregiver["headers"],
    )

    assert first.status_code == 200

    second = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/decline",
        headers=caregiver["headers"],
    )

    assert second.status_code == 409


def test_unknown_invitation_returns_404(
    consent_setup,
):
    test_client, _, caregiver, _ = consent_setup

    unknown_id = uuid4()

    response = test_client.patch(
        f"/caregivers/invitations/{unknown_id}/accept",
        headers=caregiver["headers"],
    )

    assert response.status_code == 404


def test_invalid_invitation_uuid_returns_422(
    consent_setup,
):
    test_client, _, caregiver, _ = consent_setup

    response = test_client.patch(
        "/caregivers/invitations/invalid-id/accept",
        headers=caregiver["headers"],
    )

    assert response.status_code == 422


def test_dashboard_requires_invitation_acceptance(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    risk_endpoint = (
        f"/caregiver-dashboard/patients/"
        f"{patient['id']}/risk"
    )

    before = test_client.get(
        risk_endpoint,
        headers=caregiver["headers"],
    )

    assert before.status_code == 404

    accepted = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/accept",
        headers=caregiver["headers"],
    )

    assert accepted.status_code == 200

    after = test_client.get(
        risk_endpoint,
        headers=caregiver["headers"],
    )

    assert after.status_code == 200