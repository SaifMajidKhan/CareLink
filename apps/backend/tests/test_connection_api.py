from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.models import (
    AuditLog,
    CaregiverRelationshipStatus,
    PatientCaregiver,
)

from tests.test_registration import client
from tests.test_medications import register_and_login
from tests.test_caregiver_api import register_caregiver


@pytest.fixture
def accounts(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "connection-patient@example.com",
    )

    caregiver = register_caregiver(
        test_client,
        "connection-caregiver@example.com",
    )

    return test_client, TestSession, patient, caregiver


def request_connection(
    test_client,
    patient,
    caregiver,
    patient_id=None,
):
    return test_client.post(
        "/connections",
        json={
            "patient_id": (
                patient_id or patient["id"]
            ),
        },
        headers=caregiver["headers"],
    )


def decide(
    test_client,
    actor,
    connection_id,
    action,
):
    return test_client.post(
        f"/connections/{connection_id}",
        json={"action": action},
        headers=actor["headers"],
    )


def list_connections(test_client, actor):
    response = test_client.get(
        "/connections",
        headers=actor["headers"],
    )

    assert response.status_code == 200

    return response.json()


def patient_schedules(test_client, patient, caregiver):
    return test_client.get(
        f"/patients/{patient['id']}/schedules",
        headers=caregiver["headers"],
    )


@pytest.mark.parametrize("qr_code", [False, True])
def test_connection_request(accounts, qr_code):
    test_client, TestSession, patient, caregiver = accounts

    patient_id = patient["id"]

    if qr_code:
        patient_id = f"carelink:patient:{patient_id}"

    response = request_connection(
        test_client,
        patient,
        caregiver,
        patient_id=patient_id,
    )

    assert response.status_code == 201
    assert response.json()["state"] == "pending"

    with TestSession() as db:
        row = db.get(
            PatientCaregiver,
            UUID(response.json()["id"]),
        )

        assert row is not None
        assert row.initiated_by == "caregiver"
        assert row.status == CaregiverRelationshipStatus.PENDING
        assert row.is_active is False
        assert row.responded_at is None


def test_patient_approval_grants_access(accounts):
    test_client, _, patient, caregiver = accounts

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201
    connection_id = created.json()["id"]

    before = patient_schedules(
        test_client,
        patient,
        caregiver,
    )

    assert before.status_code == 404

    accepted = decide(
        test_client,
        patient,
        connection_id,
        "accept",
    )

    assert accepted.status_code == 200
    assert accepted.json() == {"state": "active"}

    after = patient_schedules(
        test_client,
        patient,
        caregiver,
    )

    assert after.status_code == 200


def test_caregiver_cannot_approve_own_request(accounts):
    test_client, _, patient, caregiver = accounts

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201

    connection_id = created.json()["id"]

    response = decide(
        test_client,
        caregiver,
        connection_id,
        "accept",
    )

    assert response.status_code == 403

    legacy = test_client.patch(
        f"/caregivers/invitations/{connection_id}/accept",
        headers=caregiver["headers"],
    )

    assert legacy.status_code == 409

    assert patient_schedules(
        test_client,
        patient,
        caregiver,
    ).status_code == 404


def test_legacy_invitation_list_excludes_own_requests(accounts):
    test_client, _, patient, caregiver = accounts

    assert request_connection(
        test_client,
        patient,
        caregiver,
    ).status_code == 201

    response = test_client.get(
        "/caregivers/invitations",
        headers=caregiver["headers"],
    )

    assert response.status_code == 200
    assert response.json() == []


def test_duplicate_request_rejected(accounts):
    test_client, _, patient, caregiver = accounts

    assert request_connection(
        test_client,
        patient,
        caregiver,
    ).status_code == 201

    assert request_connection(
        test_client,
        patient,
        caregiver,
    ).status_code == 409


def test_declined_connection_has_no_access(accounts):
    test_client, _, patient, caregiver = accounts

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201

    response = decide(
        test_client,
        patient,
        created.json()["id"],
        "decline",
    )

    assert response.status_code == 200
    assert response.json()["state"] == "declined"

    assert patient_schedules(
        test_client,
        patient,
        caregiver,
    ).status_code == 404


@pytest.mark.parametrize("action", ["remove", "leave"])
def test_connection_termination_revokes_access(
    accounts,
    action,
):
    test_client, _, patient, caregiver = accounts

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201
    connection_id = created.json()["id"]

    assert decide(
        test_client,
        patient,
        connection_id,
        "accept",
    ).status_code == 200

    actor = (
        patient
        if action == "remove"
        else caregiver
    )

    terminated = decide(
        test_client,
        actor,
        connection_id,
        action,
    )

    assert terminated.status_code == 200
    assert terminated.json()["state"] == "removed"

    assert patient_schedules(
        test_client,
        patient,
        caregiver,
    ).status_code == 404


def test_connection_list_and_patient_name_privacy(accounts):
    test_client, _, patient, caregiver = accounts

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201
    connection_id = created.json()["id"]

    patient_rows = list_connections(
        test_client,
        patient,
    )

    caregiver_rows = list_connections(
        test_client,
        caregiver,
    )

    assert len(patient_rows) == 1
    assert len(caregiver_rows) == 1

    assert patient_rows[0]["id"] == connection_id
    assert caregiver_rows[0]["id"] == connection_id

    assert caregiver_rows[0]["patient_name"] == "Patient"
    assert patient_rows[0]["caregiver_name"] == "Caregiver API Test"

    assert decide(
        test_client,
        patient,
        connection_id,
        "accept",
    ).status_code == 200

    active = list_connections(
        test_client,
        caregiver,
    )[0]

    assert active["state"] == "active"
    assert active["patient_name"] == "Test Patient"

    assert "email" not in active
    assert "password_hash" not in active


def test_unrelated_patient_cannot_decide(accounts):
    test_client, _, patient, caregiver = accounts

    outsider = register_and_login(
        test_client,
        "connection-outsider@example.com",
    )

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201

    response = decide(
        test_client,
        outsider,
        created.json()["id"],
        "accept",
    )

    assert response.status_code == 404

    assert list_connections(
        test_client,
        outsider,
    ) == []


def test_reinvitation_replaces_old_identifier(accounts):
    test_client, _, patient, caregiver = accounts

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201
    previous_id = created.json()["id"]

    assert decide(
        test_client,
        patient,
        previous_id,
        "decline",
    ).status_code == 200

    second = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert second.status_code == 201
    assert second.json()["id"] != previous_id

    assert decide(
        test_client,
        patient,
        previous_id,
        "accept",
    ).status_code == 404

    assert decide(
        test_client,
        patient,
        second.json()["id"],
        "accept",
    ).status_code == 200


def test_legacy_invitation_works_with_unified_decision(accounts):
    test_client, _, patient, caregiver = accounts

    created = test_client.post(
        "/caregivers",
        json={
            "caregiver_email": (
                "connection-caregiver@example.com"
            ),
            "relationship_type": "family",
        },
        headers=patient["headers"],
    )

    assert created.status_code == 201

    connection_id = created.json()["id"]

    assert decide(
        test_client,
        patient,
        connection_id,
        "accept",
    ).status_code == 403

    assert decide(
        test_client,
        caregiver,
        connection_id,
        "accept",
    ).status_code == 200

    assert patient_schedules(
        test_client,
        patient,
        caregiver,
    ).status_code == 200


@pytest.mark.parametrize(
    "patient_id",
    [
        "invalid-patient-id",
        str(uuid4()),
    ],
)
def test_invalid_or_unknown_patient(accounts, patient_id):
    test_client, _, patient, caregiver = accounts

    response = request_connection(
        test_client,
        patient,
        caregiver,
        patient_id=patient_id,
    )

    expected = (
        422
        if patient_id == "invalid-patient-id"
        else 404
    )

    assert response.status_code == expected


def test_patient_cannot_request_caregiver_access(accounts):
    test_client, _, patient, caregiver = accounts

    response = test_client.post(
        "/connections",
        json={"patient_id": caregiver["id"]},
        headers=patient["headers"],
    )

    assert response.status_code == 403


def test_connection_decision_is_audited(accounts):
    test_client, TestSession, patient, caregiver = accounts

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201
    connection_id = created.json()["id"]

    assert decide(
        test_client,
        patient,
        connection_id,
        "accept",
    ).status_code == 200

    with TestSession() as db:
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "connection.accept",
                AuditLog.entity_id == connection_id,
            )
        )

        assert audit is not None
        assert audit.actor_user_id == UUID(patient["id"])
        assert audit.details["previous_status"] == "pending"
        assert audit.details["status"] == "accepted"