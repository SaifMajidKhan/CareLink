from uuid import uuid4

import pytest


from tests.test_registration import client

from tests.test_medications import (
    register_and_login,
)

from tests.test_caregiver_api import (
    register_caregiver,
)


@pytest.fixture
def consent_setup(client):
    test_client, _ = client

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

    response = test_client.post(
        "/caregivers",
        json={
            "caregiver_email": caregiver_email,
            "relationship_type": "family",
        },
        headers=patient["headers"],
    )

    assert response.status_code == 201

    invitation = response.json()

    assert invitation["status"] == "pending"
    assert invitation["is_active"] is False
    assert invitation["responded_at"] is None

    return (
        test_client,
        patient,
        caregiver,
        invitation["id"],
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

def test_patient_can_list_pending_relationship(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    response = test_client.get(
        "/caregivers",
        headers=patient["headers"],
    )

    assert response.status_code == 200

    relationships = response.json()

    assert len(relationships) == 1
    assert relationships[0]["id"] == invitation_id
    assert relationships[0]["status"] == "pending"
    assert relationships[0]["is_active"] is False


def test_patient_can_cancel_pending_invitation_api(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    response = test_client.delete(
        f"/caregivers/{caregiver['id']}",
        headers=patient["headers"],
    )

    assert response.status_code == 200
    assert response.json()["status"] == "revoked"
    assert response.json()["is_active"] is False

    accepted = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/accept",
        headers=caregiver["headers"],
    )

    assert accepted.status_code == 409


def test_patient_revocation_removes_dashboard_access(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    accepted = test_client.patch(
        f"/caregivers/invitations/{invitation_id}/accept",
        headers=caregiver["headers"],
    )

    assert accepted.status_code == 200

    endpoint = (
        f"/caregiver-dashboard/patients/"
        f"{patient['id']}/risk"
    )

    before = test_client.get(
        endpoint,
        headers=caregiver["headers"],
    )

    assert before.status_code == 200

    revoked = test_client.delete(
        f"/caregivers/{caregiver['id']}",
        headers=patient["headers"],
    )

    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"

    after = test_client.get(
        endpoint,
        headers=caregiver["headers"],
    )

    assert after.status_code == 404


def test_duplicate_pending_invitation_api(
    consent_setup,
):
    test_client, patient, caregiver, invitation_id = (
        consent_setup
    )

    response = test_client.post(
        "/caregivers",
        json={
            "caregiver_email":
                "consentapicaregiver@example.com",
        },
        headers=patient["headers"],
    )

    assert response.status_code == 409


def test_reinvitation_requires_new_acceptance_api(
    consent_setup,
):
    test_client, patient, caregiver, old_id = (
        consent_setup
    )

    declined = test_client.patch(
        f"/caregivers/invitations/{old_id}/decline",
        headers=caregiver["headers"],
    )

    assert declined.status_code == 200

    renewed = test_client.post(
        "/caregivers",
        json={
            "caregiver_email":
                "consentapicaregiver@example.com",
        },
        headers=patient["headers"],
    )

    assert renewed.status_code == 201

    data = renewed.json()
    new_id = data["id"]

    assert new_id != old_id
    assert data["status"] == "pending"
    assert data["is_active"] is False

    stale = test_client.patch(
        f"/caregivers/invitations/{old_id}/accept",
        headers=caregiver["headers"],
    )

    assert stale.status_code == 404

    accepted = test_client.patch(
        f"/caregivers/invitations/{new_id}/accept",
        headers=caregiver["headers"],
    )

    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["is_active"] is True