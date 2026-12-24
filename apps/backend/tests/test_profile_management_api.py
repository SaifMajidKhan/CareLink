from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.models import User, AuditLog

from tests.test_registration import client

from tests.test_connection_api import (
    accounts,
    request_connection,
    decide,
    list_connections,
)


@pytest.mark.parametrize(
    "condition",
    ["", "hypertension", "diabetes", "both"],
)
def test_patient_profile_update(accounts, condition):
    test_client, TestSession, patient, _ = accounts

    response = test_client.put(
        "/me",
        headers=patient["headers"],
        json={
            "name": "  Updated   Patient  ",
            "condition": condition,
        },
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Patient"
    assert response.json()["condition"] == condition
    assert response.headers["cache-control"] == "no-store"

    with TestSession() as db:
        user = db.get(User, UUID(patient["id"]))

        assert user.full_name == "Updated Patient"
        assert user.condition == condition

    current = test_client.get(
        "/me",
        headers=patient["headers"],
    )

    assert current.json() == response.json()


@pytest.mark.parametrize(
    "payload",
    [
        {"name": ""},
        {"name": " "},
        {"name": "x" * 151},
        {"name": "Patient", "condition": "unknown"},
        {"name": "Patient", "role": "admin"},
        {"name": "Patient", "is_active": False},
        {"name": "Patient", "email": "other@example.com"},
        {"name": "Patient", "password_hash": "secret"},
        {"name": "Patient", "condition": None},
    ],
)
def test_profile_rejects_invalid_updates(accounts, payload):
    test_client, _, patient, _ = accounts

    response = test_client.put(
        "/me",
        headers=patient["headers"],
        json=payload,
    )

    assert response.status_code == 422


def test_omitted_condition_preserves_value(accounts):
    test_client, _, patient, _ = accounts

    headers = patient["headers"]

    first = test_client.put(
        "/me",
        headers=headers,
        json={
            "name": "Test Patient",
            "condition": "diabetes",
        },
    )

    assert first.status_code == 200

    second = test_client.put(
        "/me",
        headers=headers,
        json={"name": "Renamed Patient"},
    )

    assert second.status_code == 200
    assert second.json()["condition"] == "diabetes"


def test_caregiver_cannot_set_patient_condition(accounts):
    test_client, _, _, caregiver = accounts

    response = test_client.put(
        "/me",
        headers=caregiver["headers"],
        json={
            "name": "Test Caregiver",
            "condition": "diabetes",
        },
    )

    assert response.status_code == 403


def test_profile_audit_excludes_private_values(accounts):
    test_client, TestSession, patient, _ = accounts

    response = test_client.put(
        "/me",
        headers=patient["headers"],
        json={
            "name": "Private Profile Marker",
            "condition": "hypertension",
        },
    )

    assert response.status_code == 200

    with TestSession() as db:
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.actor_user_id == UUID(patient["id"]),
                AuditLog.action == "profile.update",
            )
        )

        assert audit is not None

        assert audit.details == {
            "changed_fields": ["name", "condition"],
        }


def test_caregiver_clinic_profile(accounts):
    test_client, TestSession, _, caregiver = accounts

    headers = caregiver["headers"]

    before = test_client.get(
        "/me/caregiver-profile",
        headers=headers,
    )

    assert before.status_code == 200
    assert before.json() == {"clinic_name": ""}

    updated = test_client.put(
        "/me/caregiver-profile",
        headers=headers,
        json={"clinic_name": "  CareLink   Clinic  "},
    )

    assert updated.status_code == 200

    assert updated.json() == {
        "clinic_name": "CareLink Clinic",
    }

    assert updated.headers["cache-control"] == "no-store"

    with TestSession() as db:
        user = db.get(
            User,
            UUID(caregiver["id"]),
        )

        assert user.clinic_name == "CareLink Clinic"

    after = test_client.get(
        "/me/caregiver-profile",
        headers=headers,
    )

    assert after.json() == updated.json()


@pytest.mark.parametrize("method", ["GET", "PUT"])
def test_patient_cannot_access_clinic_profile(accounts, method):
    test_client, _, patient, _ = accounts

    response = test_client.request(
        method,
        "/me/caregiver-profile",
        headers=patient["headers"],
        json=(
            {"clinic_name": "Unauthorized Clinic"}
            if method == "PUT"
            else None
        ),
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "payload",
    [
        {"clinic_name": "x" * 121},
        {"clinic_name": None},
        {"clinic_name": "Clinic", "user_id": str(uuid4())},
    ],
)
def test_invalid_clinic_profile(accounts, payload):
    test_client, _, _, caregiver = accounts

    response = test_client.put(
        "/me/caregiver-profile",
        headers=caregiver["headers"],
        json=payload,
    )

    assert response.status_code == 422


def test_patient_can_access_own_shared_profile(accounts):
    test_client, _, patient, _ = accounts

    response = test_client.get(
        f"/patients/{patient['id']}/profile",
        headers=patient["headers"],
    )

    assert response.status_code == 200

    assert set(response.json()) == {
        "id",
        "name",
        "role",
        "condition",
    }

    assert response.json()["id"] == patient["id"]


def test_shared_profile_requires_explicit_consent(accounts):
    test_client, _, patient, caregiver = accounts

    path = f"/patients/{patient['id']}/profile"

    headers = caregiver["headers"]

    before = test_client.get(path, headers=headers)

    assert before.status_code == 404

    request = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert request.status_code == 201

    connection_id = request.json()["id"]

    pending = test_client.get(path, headers=headers)

    assert pending.status_code == 404

    accepted = decide(
        test_client,
        patient,
        connection_id,
        "accept",
    )

    assert accepted.status_code == 200

    profile = test_client.get(path, headers=headers)

    assert profile.status_code == 200
    assert profile.json()["id"] == patient["id"]

    assert set(profile.json()) == {
        "id",
        "name",
        "role",
        "condition",
    }

    assert profile.headers["cache-control"] == "no-store"

    removed = decide(
        test_client,
        patient,
        connection_id,
        "remove",
    )

    assert removed.status_code == 200

    after = test_client.get(path, headers=headers)

    assert after.status_code == 404


def test_unknown_patient_profile_is_hidden(accounts):
    test_client, _, _, caregiver = accounts

    response = test_client.get(
        f"/patients/{uuid4()}/profile",
        headers=caregiver["headers"],
    )

    assert response.status_code == 404


def test_connection_includes_caregiver_clinic(accounts):
    test_client, _, patient, caregiver = accounts

    updated = test_client.put(
        "/me/caregiver-profile",
        headers=caregiver["headers"],
        json={"clinic_name": "Test Care Clinic"},
    )

    assert updated.status_code == 200

    request = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert request.status_code == 201

    connection_id = request.json()["id"]

    rows = list_connections(test_client, patient)

    assert len(rows) == 1

    assert rows[0]["caregiver_clinic_name"] == (
        "Test Care Clinic"
    )

    declined = decide(
        test_client,
        patient,
        connection_id,
        "decline",
    )

    assert declined.status_code == 200

    rows = list_connections(test_client, patient)

    assert rows[0]["caregiver_clinic_name"] is None