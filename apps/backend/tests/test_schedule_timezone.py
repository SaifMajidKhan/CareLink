from datetime import date, datetime, time, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.schedule_time import occurrence_utc
from app.models import MedicationSchedule
from app.schemas.schedule import ScheduleCreate
from app.services.analytics_service import (
    get_patient_adherence_summary,
)
from app.services.risk_service import (
    get_patient_risk_assessment,
)

from tests.test_registration import client
from tests.test_schedules import (
    create_patient_and_medication,
    schedule_payload,
)


@pytest.mark.parametrize(
    "zone, expected",
    [
        (
            "UTC",
            datetime(
                2026, 11, 16, 8,
                tzinfo=timezone.utc,
            ),
        ),
        (
            "Asia/Karachi",
            datetime(
                2026, 11, 16, 3,
                tzinfo=timezone.utc,
            ),
        ),
    ],
)
def test_occurrence_timezone(zone, expected):
    assert occurrence_utc(
        date(2026, 11, 16),
        time(8),
        zone,
    ) == expected


def test_local_midnight_crosses_utc_date():
    assert occurrence_utc(
        date(2026, 11, 16),
        time(0, 30),
        "Asia/Karachi",
    ) == datetime(
        2026, 11, 15, 19, 30,
        tzinfo=timezone.utc,
    )


def test_legacy_schedule_defaults_to_utc():
    schedule = ScheduleCreate.model_validate(
        schedule_payload()
    )

    assert schedule.timezone_name == "UTC"


@pytest.mark.parametrize(
    "zone",
    [
        "",
        "invalid-zone",
        "+05:00",
        None,
    ],
)
def test_invalid_timezone_rejected(zone):
    payload = schedule_payload()
    payload["timezone_name"] = zone

    with pytest.raises(ValidationError):
        ScheduleCreate.model_validate(payload)


@pytest.mark.parametrize(
    "zone",
    ["UTC", "Asia/Karachi"],
)
def test_schedule_timezone_persisted(client, zone):
    test_client, TestSession = client

    patient, medication_id = create_patient_and_medication(
        test_client,
        "timezone-patient@example.com",
    )

    payload = schedule_payload()
    payload["timezone_name"] = zone

    response = test_client.post(
        f"/medications/{medication_id}/schedules",
        json=payload,
        headers=patient["headers"],
    )

    assert response.status_code == 201
    assert response.json()["timezone_name"] == zone

    schedule_id = UUID(response.json()["id"])

    with TestSession() as db:
        schedule = db.get(
            MedicationSchedule,
            schedule_id,
        )

        assert schedule.timezone_name == zone


def test_local_dose_recording_and_analytics(client):
    test_client, TestSession = client

    patient, medication_id = create_patient_and_medication(
        test_client,
        "local-dose@example.com",
    )

    response = test_client.post(
        f"/medications/{medication_id}/schedules",
        json={
            "scheduled_time": "00:30:00",
            "timezone_name": "Asia/Karachi",
            "days_of_week": [0],
            "start_date": "2026-11-16",
            "end_date": "2026-11-16",
        },
        headers=patient["headers"],
    )

    assert response.status_code == 201

    schedule_id = response.json()["id"]

    url = (
        f"/medications/{medication_id}"
        f"/schedules/{schedule_id}/events"
    )

    wrong = test_client.post(
        url,
        json={
            "scheduled_for": "2026-11-16T00:30:00Z",
            "status": "taken",
        },
        headers=patient["headers"],
    )

    assert wrong.status_code == 422

    correct = test_client.post(
        url,
        json={
            "scheduled_for": "2026-11-15T19:30:00Z",
            "status": "taken",
        },
        headers=patient["headers"],
    )

    assert correct.status_code == 201

    duplicate = test_client.post(
        url,
        json={
            "scheduled_for": "2026-11-16T00:30:00+05:00",
            "status": "taken",
        },
        headers=patient["headers"],
    )

    assert duplicate.status_code == 409

    with TestSession() as db:
        schedule = db.get(
            MedicationSchedule,
            UUID(schedule_id),
        )

        patient_id = schedule.medication.patient_id

        summary = get_patient_adherence_summary(
            db,
            patient_id,
            date(2026, 11, 16),
            date(2026, 11, 16),
        )

        assert summary["expected"] == 1
        assert summary["taken"] == 1
        assert summary["adherence_rate"] == 100.0

        previous_day = get_patient_adherence_summary(
            db,
            patient_id,
            date(2026, 11, 15),
            date(2026, 11, 15),
        )

        assert previous_day["expected"] == 0

        risk = get_patient_risk_assessment(
            db,
            patient_id,
            as_of=datetime(
                2026, 11, 15, 20,
                tzinfo=timezone.utc,
            ),
        )

        assert risk["metrics"]["expected"] == 1
        assert risk["metrics"]["taken"] == 1