from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import select

from app.core.schedule_time import schedule_zone
from app.models import Medication, MedicationSchedule

from tests.test_registration import client
from tests.test_medications import (
    register_and_login,
    medication_payload,
)
from tests.test_caregiver_dashboard import setup_linked_accounts


def schedule_data():
    today = datetime.now(
        schedule_zone("UTC")
    ).date()

    return {
        "name": "Synthetic Medication",
        "instructions": "Synthetic test instructions",
        "times": ["20:00", "00:00", "08:00"],
        "start": today.isoformat(),
        "end": (today + timedelta(days=10)).isoformat(),
        "timezone": "UTC",
        "important": False,
    }


def create_group(test_client, patient, payload=None):
    response = test_client.post(
        "/schedules",
        json=payload if payload is not None else schedule_data(),
        headers=patient["headers"],
    )

    assert response.status_code == 201

    return response.json()


def test_group_creation_and_storage(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "group-create@example.com",
    )

    payload = schedule_data()
    payload["instructions"] = "Test instructions " * 14
    payload["timezone"] = "Asia/Karachi"
    payload["start"] = datetime.now(
        schedule_zone("Asia/Karachi")
    ).date().isoformat()
    payload["important"] = True

    result = create_group(
        test_client,
        patient,
        payload,
    )

    assert result["times"] == [
        "00:00",
        "08:00",
        "20:00",
    ]

    assert result["timezone"] == "Asia/Karachi"
    assert result["version"] == 1
    assert result["important"] is True
    assert result["instructions"] == payload["instructions"].strip()

    with TestSession() as db:
        medication = db.get(
            Medication,
            UUID(result["id"]),
        )

        assert medication.is_grouped_schedule is True
        assert medication.is_important is True
        assert len(medication.schedules) == 3

        assert all(
            schedule.timezone_name == "Asia/Karachi"
            for schedule in medication.schedules
        )

        assert all(
            schedule.days_of_week == []
            for schedule in medication.schedules
        )

    legacy = test_client.get(
        f"/medications/{result['id']}/schedules",
        headers=patient["headers"],
    )

    assert legacy.status_code == 200
    assert len(legacy.json()) == 3


@pytest.mark.parametrize(
    "field,value",
    [
        ("times", []),
        ("times", ["08:00", "08:00"]),
        ("times", ["25:00"]),
        ("times", ["8:00"]),
        ("times", ["08:00:00"]),
        ("name", "   "),
        ("instructions", ""),
        ("timezone", "invalid-zone"),
        ("important", "true"),
        ("patient_id", "unexpected"),
    ],
)
def test_invalid_group_rejected(client, field, value):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "group-invalid@example.com",
    )

    payload = schedule_data()
    payload[field] = value

    response = test_client.post(
        "/schedules",
        json=payload,
        headers=patient["headers"],
    )

    assert response.status_code == 422

    with TestSession() as db:
        rows = db.scalars(
            select(Medication).where(
                Medication.patient_id == UUID(patient["id"])
            )
        ).all()

        assert rows == []


def test_historical_start_rejected(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "group-past@example.com",
    )

    payload = schedule_data()

    payload["start"] = (
        datetime.now(timezone.utc).date()
        - timedelta(days=1)
    ).isoformat()

    response = test_client.post(
        "/schedules",
        json=payload,
        headers=patient["headers"],
    )

    assert response.status_code == 422


def test_stop_preserves_group_and_versions(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "group-stop@example.com",
    )

    group = create_group(test_client, patient)
    group_id = group["id"]

    new_end = (
        datetime.now(timezone.utc).date()
        + timedelta(days=2)
    ).isoformat()

    response = test_client.post(
        f"/schedules/{group_id}/stop",
        json={"end": new_end},
        headers=patient["headers"],
    )

    assert response.status_code == 200
    assert response.json()["end"] == new_end
    assert response.json()["version"] == 2

    with TestSession() as db:
        medication = db.get(
            Medication,
            UUID(group_id),
        )

        assert len(medication.schedules) == 3

        assert all(
            schedule.end_date.isoformat() == new_end
            for schedule in medication.schedules
        )

    repeated = test_client.post(
        f"/schedules/{group_id}/stop",
        json={"end": new_end},
        headers=patient["headers"],
    )

    assert repeated.json()["version"] == 2

    extended = test_client.post(
        f"/schedules/{group_id}/stop",
        json={"end": group["end"]},
        headers=patient["headers"],
    )

    assert extended.status_code == 409


def test_importance_update(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "group-important@example.com",
    )

    group = create_group(test_client, patient)

    url = f"/schedules/{group['id']}/important"

    response = test_client.post(
        url,
        json={"important": True},
        headers=patient["headers"],
    )

    assert response.status_code == 200
    assert response.json()["important"] is True
    assert response.json()["version"] == 2

    repeated = test_client.post(
        url,
        json={"important": True},
        headers=patient["headers"],
    )

    assert repeated.json()["version"] == 2

    listed = test_client.get(
        f"/patients/{patient['id']}/schedules",
        headers=patient["headers"],
    )

    assert listed.json()[0]["important"] is True


def test_group_deletion_without_records(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "group-delete@example.com",
    )

    group = create_group(test_client, patient)

    response = test_client.delete(
        f"/schedules/{group['id']}",
        headers=patient["headers"],
    )

    assert response.status_code == 200
    assert response.json()["deleted"] == group["id"]

    with TestSession() as db:
        assert db.get(
            Medication,
            UUID(group["id"]),
        ) is None

        schedules = db.scalars(
            select(MedicationSchedule).where(
                MedicationSchedule.medication_id
                == UUID(group["id"])
            )
        ).all()

        assert schedules == []


def test_group_deletion_preserves_dose_history(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "group-history@example.com",
    )

    group = create_group(test_client, patient)

    medication_id = group["id"]

    schedules = test_client.get(
        f"/medications/{medication_id}/schedules",
        headers=patient["headers"],
    ).json()

    midnight = next(
        schedule
        for schedule in schedules
        if schedule["scheduled_time"] == "00:00:00"
    )

    event_url = (
        f"/medications/{medication_id}/schedules/"
        f"{midnight['id']}/events"
    )

    event = test_client.post(
        event_url,
        json={
            "scheduled_for": f"{group['start']}T00:00:00Z",
            "status": "taken",
        },
        headers=patient["headers"],
    )

    assert event.status_code == 201

    rejected = test_client.delete(
        f"/schedules/{medication_id}",
        headers=patient["headers"],
    )

    assert rejected.status_code == 409

    history = test_client.get(
        event_url,
        headers=patient["headers"],
    )

    assert history.status_code == 200
    assert len(history.json()) == 1


def test_group_ownership_isolation(client):
    test_client, _ = client

    owner = register_and_login(
        test_client,
        "group-owner@example.com",
    )

    outsider = register_and_login(
        test_client,
        "group-outsider@example.com",
    )

    group = create_group(test_client, owner)

    attempts = [
        (
            "GET",
            f"/patients/{owner['id']}/schedules",
            None,
        ),
        (
            "POST",
            f"/schedules/{group['id']}/important",
            {"important": True},
        ),
        (
            "POST",
            f"/schedules/{group['id']}/stop",
            {"end": group["end"]},
        ),
        (
            "DELETE",
            f"/schedules/{group['id']}",
            None,
        ),
    ]

    for method, url, body in attempts:
        response = test_client.request(
            method,
            url,
            json=body,
            headers=outsider["headers"],
        )

        assert response.status_code == 404


def test_group_caregiver_consent(client):
    test_client, _ = client

    patient, caregiver, patient_id = setup_linked_accounts(
        test_client,
        "groups",
    )

    group = create_group(test_client, patient)

    url = f"/patients/{patient_id}/schedules"

    allowed = test_client.get(
        url,
        headers=caregiver["headers"],
    )

    assert allowed.status_code == 200
    assert allowed.json()[0]["id"] == group["id"]

    forbidden = test_client.post(
        f"/schedules/{group['id']}/important",
        json={"important": True},
        headers=caregiver["headers"],
    )

    assert forbidden.status_code == 403

    revoked = test_client.delete(
        f"/caregivers/{caregiver['id']}",
        headers=patient["headers"],
    )

    assert revoked.status_code == 200

    denied = test_client.get(
        url,
        headers=caregiver["headers"],
    )

    assert denied.status_code == 404


def test_legacy_medication_creation_still_works(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "group-legacy@example.com",
    )

    response = test_client.post(
        "/medications",
        json=medication_payload(),
        headers=patient["headers"],
    )

    assert response.status_code == 201

    with TestSession() as db:
        medication = db.get(
            Medication,
            UUID(response.json()["id"]),
        )

        assert medication.is_grouped_schedule is False
        assert medication.is_important is False


def test_legacy_writes_cannot_break_group(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "group-invariant@example.com",
    )

    group = create_group(test_client, patient)

    url = f"/medications/{group['id']}"

    edited = test_client.patch(
        url,
        json={"name": "Conflicting update"},
        headers=patient["headers"],
    )

    assert edited.status_code == 409

    deactivated = test_client.patch(
        f"{url}/deactivate",
        headers=patient["headers"],
    )

    assert deactivated.status_code == 409

    added = test_client.post(
        f"{url}/schedules",
        json={
            "scheduled_time": "12:00",
            "start_date": group["start"],
            "end_date": group["end"],
            "days_of_week": [],
        },
        headers=patient["headers"],
    )

    assert added.status_code == 409