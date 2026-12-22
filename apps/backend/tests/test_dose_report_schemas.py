from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.dose_report import DoseReportCreate


def valid_report():
    now = datetime.now(timezone.utc)

    return {
        "request_id": uuid4().hex,
        "schedule_id": str(uuid4()),
        "day": now.date().isoformat(),
        "time": "08:00",
        "outcome": "taken",
        "taken_at": now - timedelta(minutes=5),
        "recorded_at": now,
        "approximate": False,
        "expected_version": 0,
        "reason": "",
    }


def test_valid_taken_report():
    report = DoseReportCreate.model_validate(
        valid_report()
    )

    assert report.outcome == "taken"
    assert report.expected_version == 0
    assert report.taken_at is not None


def test_valid_skipped_report():
    payload = valid_report()

    payload.update(
        outcome="skipped",
        taken_at=None,
        reason="Synthetic skipped dose",
    )

    report = DoseReportCreate.model_validate(payload)

    assert report.outcome == "skipped"
    assert report.taken_at is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("request_id", ""),
        ("request_id", "x" * 81),
        ("request_id", "invalid request id"),
        ("schedule_id", "invalid-uuid"),
        ("time", "24:00"),
        ("time", "08:60"),
        ("time", "8:00"),
        ("time", "08:00:00"),
        ("outcome", "unknown"),
        ("outcome", "missed"),
        ("expected_version", -1),
        ("expected_version", True),
        ("expected_version", "1"),
        ("approximate", "true"),
        ("reason", "x" * 301),
        ("taken_at", None),
        ("recorded_at", None),
    ],
)
def test_invalid_report_fields(field, value):
    payload = valid_report()
    payload[field] = value

    with pytest.raises(ValidationError):
        DoseReportCreate.model_validate(payload)


@pytest.mark.parametrize(
    "field",
    [
        "taken_at",
        "recorded_at",
    ],
)
def test_naive_timestamps_rejected(field):
    payload = valid_report()

    payload[field] = datetime.now()

    with pytest.raises(ValidationError):
        DoseReportCreate.model_validate(payload)


@pytest.mark.parametrize(
    "field",
    [
        "taken_at",
        "recorded_at",
    ],
)
def test_future_timestamps_rejected(field):
    payload = valid_report()

    payload[field] = (
        datetime.now(timezone.utc)
        + timedelta(hours=1)
    )

    with pytest.raises(ValidationError):
        DoseReportCreate.model_validate(payload)


def test_taken_time_cannot_follow_recording():
    payload = valid_report()

    payload["taken_at"] = (
        payload["recorded_at"]
        + timedelta(seconds=30)
    )

    with pytest.raises(ValidationError):
        DoseReportCreate.model_validate(payload)


def test_skipped_report_cannot_include_taken_time():
    payload = valid_report()
    payload["outcome"] = "skipped"

    with pytest.raises(ValidationError):
        DoseReportCreate.model_validate(payload)


def test_skipped_report_cannot_be_approximate():
    payload = valid_report()

    payload.update(
        outcome="skipped",
        taken_at=None,
        approximate=True,
    )

    with pytest.raises(ValidationError):
        DoseReportCreate.model_validate(payload)


@pytest.mark.parametrize(
    "reason",
    ["", "   "],
)
def test_correction_requires_reason(reason):
    payload = valid_report()

    payload.update(
        expected_version=1,
        reason=reason,
    )

    with pytest.raises(ValidationError):
        DoseReportCreate.model_validate(payload)


def test_valid_correction():
    payload = valid_report()

    payload.update(
        expected_version=1,
        reason="  Corrected dose entry  ",
    )

    report = DoseReportCreate.model_validate(payload)

    assert report.expected_version == 1
    assert report.reason == "Corrected dose entry"


def test_timezones_normalized_to_utc():
    payload = valid_report()

    pakistan = timezone(timedelta(hours=5))

    payload["taken_at"] = (
        payload["taken_at"].astimezone(pakistan)
    )

    payload["recorded_at"] = (
        payload["recorded_at"].astimezone(pakistan)
    )

    report = DoseReportCreate.model_validate(payload)

    assert report.taken_at.utcoffset() == timedelta(0)
    assert report.recorded_at.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "field",
    [
        "patient_id",
        "user_id",
        "version",
        "received_at",
        "is_admin",
    ],
)
def test_extra_fields_rejected(field):
    payload = valid_report()
    payload[field] = "synthetic-value"

    with pytest.raises(ValidationError):
        DoseReportCreate.model_validate(payload)