
from unittest.mock import patch

import pytest

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.user import UserCreate
from app.schemas.schedule import ScheduleCreate
from app.services.medication_service import (
    InvalidMedicationFieldError,
)

from tests.test_registration import client
from tests.test_schedules import (
    create_patient_and_medication,
    schedule_payload,
)


REGISTRATION_ENDPOINTS = [
    "/auth/register",
    "/auth/register/caregiver",
]


@pytest.mark.parametrize(
    "full_name",
    [
        "",
        " ",
        "     ",
        "\t\n",
        " A ",
    ],
)
def test_invalid_normalized_name_rejected(full_name):
    with pytest.raises(ValidationError):
        UserCreate(
            full_name=full_name,
            email="validation@example.com",
            password="SecurePassword123!",
        )


@pytest.mark.parametrize(
    "full_name, expected",
    [
        ("  Test Patient  ", "Test Patient"),
        ("\tTest Patient\n", "Test Patient"),
        ("AB", "AB"),
        ("A" * 150, "A" * 150),
    ],
)
def test_valid_name_normalization(
    full_name,
    expected,
):
    data = UserCreate(
        full_name=full_name,
        email="validation@example.com",
        password="SecurePassword123!",
    )

    assert data.full_name == expected


def test_normalized_name_maximum_length():
    with pytest.raises(ValidationError):
        UserCreate(
            full_name="A" * 151,
            email="validation@example.com",
            password="SecurePassword123!",
        )


@pytest.mark.parametrize(
    "endpoint",
    REGISTRATION_ENDPOINTS,
)
@pytest.mark.parametrize(
    "full_name",
    [
        "     ",
        "\t\n",
        " A ",
    ],
)
def test_registration_rejects_invalid_names(
    client,
    endpoint,
    full_name,
):
    test_client, _ = client

    response = test_client.post(
        endpoint,
        json={
            "full_name": full_name,
            "email": "invalidname@example.com",
            "password": "SecurePassword123!",
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "endpoint",
    REGISTRATION_ENDPOINTS,
)
def test_registration_normalizes_valid_name(
    client,
    endpoint,
):
    test_client, _ = client

    response = test_client.post(
        endpoint,
        json={
            "full_name": "  Test User  ",
            "email": "normalized@example.com",
            "password": "SecurePassword123!",
        },
    )

    assert response.status_code == 201
    assert response.json()["full_name"] == "Test User"


@pytest.mark.parametrize(
    "scheduled_time",
    [
        "08:00:00.000001",
        "08:00:00.500000",
        "08:00:00.999999",
    ],
)
def test_fractional_schedule_time_rejected(
    scheduled_time,
):
    payload = schedule_payload()
    payload["scheduled_time"] = scheduled_time

    with pytest.raises(
        ValidationError,
        match="fractional seconds",
    ):
        ScheduleCreate(**payload)


@pytest.mark.parametrize(
    "scheduled_time",
    [
        "08:00",
        "08:00:30",
        "08:00:00.000000",
        "23:59:59",
    ],
)
def test_whole_second_schedule_time_accepted(
    scheduled_time,
):
    payload = schedule_payload()
    payload["scheduled_time"] = scheduled_time

    schedule = ScheduleCreate(**payload)

    assert schedule.scheduled_time.microsecond == 0


@pytest.fixture
def medication_account(client):
    test_client, _ = client

    patient, medication_id = (
        create_patient_and_medication(
            test_client,
            "validationpatient@example.com",
        )
    )

    return test_client, patient, medication_id


@pytest.mark.parametrize(
    "scheduled_time",
    [
        "08:00:00.000001",
        "08:00:00.500000",
    ],
)
def test_schedule_api_rejects_fractional_seconds(
    medication_account,
    scheduled_time,
):
    test_client, patient, medication_id = (
        medication_account
    )

    payload = schedule_payload()
    payload["scheduled_time"] = scheduled_time

    endpoint = (
        f"/medications/{medication_id}/schedules"
    )

    response = test_client.post(
        endpoint,
        json=payload,
        headers=patient["headers"],
    )

    assert response.status_code == 422

    listing = test_client.get(
        endpoint,
        headers=patient["headers"],
    )

    assert listing.status_code == 200
    assert listing.json() == []


def test_schedule_api_accepts_whole_seconds(
    medication_account,
):
    test_client, patient, medication_id = (
        medication_account
    )

    payload = schedule_payload()
    payload["scheduled_time"] = "08:00:30"

    response = test_client.post(
        f"/medications/{medication_id}/schedules",
        json=payload,
        headers=patient["headers"],
    )

    assert response.status_code == 201

    assert (
        response.json()["scheduled_time"]
        == "08:00:30"
    )


@pytest.mark.parametrize(
    "field",
    [
        "name",
        "dosage",
        "start_date",
    ],
)
def test_null_required_medication_field_safe_error(
    medication_account,
    field,
):
    test_client, patient, medication_id = (
        medication_account
    )

    endpoint = f"/medications/{medication_id}"

    before = test_client.get(
        endpoint,
        headers=patient["headers"],
    )

    assert before.status_code == 200

    response = test_client.patch(
        endpoint,
        json={field: None},
        headers=patient["headers"],
    )

    assert response.status_code == 422

    assert response.json() == {
        "detail": f"{field} cannot be null"
    }

    after = test_client.get(
        endpoint,
        headers=patient["headers"],
    )

    assert after.status_code == 200
    assert after.json() == before.json()


def test_unknown_medication_field_error_is_sanitized(
    medication_account,
):
    test_client, patient, medication_id = (
        medication_account
    )

    with patch(
        "app.api.medications.update_medication",
        side_effect=InvalidMedicationFieldError(
            "Synthetic internal information"
        ),
    ):
        response = test_client.patch(
            f"/medications/{medication_id}",
            json={"name": "Updated Medication"},
            headers=patient["headers"],
        )

    assert response.status_code == 422

    assert response.json() == {
        "detail": "Invalid medication field"
    }


def test_unexpected_medication_error_not_disclosed(
    medication_account,
):
    _, patient, medication_id = medication_account

    with patch(
        "app.api.medications.update_medication",
        side_effect=ValueError(
            "Synthetic internal implementation detail"
        ),
    ):
        with TestClient(
            app,
            raise_server_exceptions=False,
        ) as safe_client:

            response = safe_client.patch(
                f"/medications/{medication_id}",
                json={"name": "Updated Medication"},
                headers=patient["headers"],
            )

    assert response.status_code == 500

    assert (
        "Synthetic internal implementation detail"
        not in response.text
    )
