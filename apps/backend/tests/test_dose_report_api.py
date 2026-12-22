from datetime import (
    datetime,
    timedelta,
    timezone,
)
from uuid import UUID, uuid4

import pytest

from sqlalchemy import select

from app.models import (
    AdherenceEvent,
    AdherenceStatus,
    DoseReportRevision,
)

from tests.test_registration import client
from tests.test_medications import register_and_login

from tests.test_grouped_schedule_api import (
    create_group,
    schedule_data,
)

from tests.test_caregiver_dashboard import (
    setup_linked_accounts,
)


def create_report_group(test_client, patient):
    payload = schedule_data()
    payload["times"] = ["00:00"]

    return create_group(
        test_client,
        patient,
        payload,
    )


def report_payload(group):
    now = datetime.now(timezone.utc)

    return {
        "request_id": uuid4().hex,
        "schedule_id": group["id"],
        "day": group["start"],
        "time": "00:00",
        "outcome": "taken",
        "taken_at": now.isoformat(),
        "recorded_at": now.isoformat(),
        "approximate": False,
        "expected_version": 0,
        "reason": "",
    }


def report(test_client, patient, payload):
    return test_client.post(
        "/reports",
        json=payload,
        headers=patient["headers"],
    )


def read_doses(test_client, patient, group):
    return test_client.get(
        f"/patients/{patient['id']}/doses",
        params={
            "start": group["start"],
            "end": group["start"],
        },
        headers=patient["headers"],
    )


def test_report_creation_and_persistence(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "report-create@example.com",
    )

    group = create_report_group(
        test_client,
        patient,
    )

    response = report(
        test_client,
        patient,
        report_payload(group),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["version"] == 1
    assert data["outcome"] == "taken"
    assert data["schedule_id"] == group["id"]

    with TestSession() as db:
        event = db.get(
            AdherenceEvent,
            UUID(data["id"]),
        )

        assert event is not None
        assert event.status == AdherenceStatus.TAKEN

        revisions = db.scalars(
            select(DoseReportRevision).where(
                DoseReportRevision.event_id == event.id
            )
        ).all()

        assert len(revisions) == 1
        assert revisions[0].version == 1


def test_idempotent_report_retry(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "report-retry@example.com",
    )

    group = create_report_group(
        test_client,
        patient,
    )

    payload = report_payload(group)

    first = report(test_client, patient, payload)
    second = report(test_client, patient, payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()

    with TestSession() as db:
        assert len(
            db.scalars(select(AdherenceEvent)).all()
        ) == 1

        assert len(
            db.scalars(select(DoseReportRevision)).all()
        ) == 1


def test_request_id_reuse_with_changed_content(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "report-reused-id@example.com",
    )

    group = create_report_group(
        test_client,
        patient,
    )

    payload = report_payload(group)

    assert report(
        test_client, patient, payload
    ).status_code == 200

    changed = {
        **payload,
        "reason": "Changed content",
    }

    response = report(
        test_client,
        patient,
        changed,
    )

    assert response.status_code == 409


def test_request_id_cannot_be_reused_across_groups(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "report-cross-group@example.com",
    )

    first_group = create_report_group(
        test_client,
        patient,
    )

    second_group = create_report_group(
        test_client,
        patient,
    )

    payload = report_payload(first_group)

    assert report(
        test_client, patient, payload
    ).status_code == 200

    changed = {
        **payload,
        "schedule_id": second_group["id"],
    }

    assert report(
        test_client, patient, changed
    ).status_code == 409


def test_report_correction_preserves_revisions(client):
    test_client, TestSession = client

    patient = register_and_login(
        test_client,
        "report-correction@example.com",
    )

    group = create_report_group(
        test_client,
        patient,
    )

    original = report_payload(group)

    first = report(
        test_client,
        patient,
        original,
    )

    corrected = {
        **original,
        "request_id": uuid4().hex,
        "expected_version": 1,
        "outcome": "skipped",
        "taken_at": None,
        "reason": "Corrected synthetic report",
    }

    second = report(
        test_client,
        patient,
        corrected,
    )

    assert second.status_code == 200
    assert second.json()["version"] == 2
    assert second.json()["outcome"] == "skipped"
    assert second.json()["id"] == first.json()["id"]

    replay = report(
        test_client,
        patient,
        original,
    )

    assert replay.status_code == 200
    assert replay.json() == first.json()

    current = read_doses(
        test_client,
        patient,
        group,
    )

    assert current.status_code == 200
    assert current.json()[0]["status"] == "skipped"
    assert current.json()[0]["report"]["version"] == 2

    with TestSession() as db:
        revisions = db.scalars(
            select(DoseReportRevision).order_by(
                DoseReportRevision.version
            )
        ).all()

        assert [row.version for row in revisions] == [1, 2]

        assert revisions[0].response["outcome"] == "taken"
        assert revisions[1].response["outcome"] == "skipped"


def test_stale_report_version_rejected(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "report-stale@example.com",
    )

    group = create_report_group(
        test_client,
        patient,
    )

    payload = report_payload(group)

    assert report(
        test_client, patient, payload
    ).status_code == 200

    payload["request_id"] = uuid4().hex

    response = report(
        test_client,
        patient,
        payload,
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "case",
    ["wrong_time", "future_day", "before_start"],
)
def test_invalid_occurrence_rejected(client, case):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "report-invalid@example.com",
    )

    group = create_report_group(
        test_client,
        patient,
    )

    payload = report_payload(group)

    if case == "wrong_time":
        payload["time"] = "01:00"

    elif case == "future_day":
        payload["day"] = (
            datetime.now(timezone.utc).date()
            + timedelta(days=1)
        ).isoformat()

    else:
        payload["day"] = (
            datetime.now(timezone.utc).date()
            - timedelta(days=1)
        ).isoformat()

    assert report(
        test_client,
        patient,
        payload,
    ).status_code == 422


def test_patient_cannot_report_for_another_patient(client):
    test_client, _ = client

    owner = register_and_login(
        test_client,
        "report-owner@example.com",
    )

    outsider = register_and_login(
        test_client,
        "report-outsider@example.com",
    )

    group = create_report_group(
        test_client,
        owner,
    )

    assert report(
        test_client,
        outsider,
        report_payload(group),
    ).status_code == 404


def test_authorized_caregiver_reads_doses_but_cannot_report(client):
    test_client, _ = client

    patient, caregiver, patient_id = (
        setup_linked_accounts(
            test_client,
            "unifiedreport",
        )
    )

    group = create_report_group(
        test_client,
        patient,
    )

    params = {
        "start": group["start"],
        "end": group["start"],
    }

    response = test_client.get(
        f"/patients/{patient_id}/doses",
        params=params,
        headers=caregiver["headers"],
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    assert report(
        test_client,
        caregiver,
        report_payload(group),
    ).status_code == 403

    revoked = test_client.delete(
        f"/caregivers/{caregiver['id']}",
        headers=patient["headers"],
    )

    assert revoked.status_code == 200

    response = test_client.get(
        f"/patients/{patient_id}/doses",
        params=params,
        headers=caregiver["headers"],
    )

    assert response.status_code == 404


def test_reporting_summary_distinguishes_unconfirmed(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "report-summary@example.com",
    )

    group = create_report_group(
        test_client,
        patient,
    )

    url = (
        f"/patients/{patient['id']}/summary"
    )

    params = {
        "start": group["start"],
        "end": group["start"],
    }

    before = test_client.get(
        url,
        params=params,
        headers=patient["headers"],
    )

    assert before.status_code == 200
    assert before.json()["expected"] == 1
    assert before.json()["not_confirmed"] == 1
    assert before.json()["missed"] == 0
    assert before.json()["reporting_coverage"] == 0

    assert report(
        test_client,
        patient,
        report_payload(group),
    ).status_code == 200

    after = test_client.get(
        url,
        params=params,
        headers=patient["headers"],
    )

    assert after.status_code == 200
    assert after.json()["expected"] == 1
    assert after.json()["taken"] == 1
    assert after.json()["not_confirmed"] == 0
    assert after.json()["reporting_coverage"] == 1


def test_reported_medication_cannot_be_deleted(client):
    test_client, _ = client

    patient = register_and_login(
        test_client,
        "report-delete@example.com",
    )

    group = create_report_group(
        test_client,
        patient,
    )

    assert report(
        test_client,
        patient,
        report_payload(group),
    ).status_code == 200

    response = test_client.delete(
        f"/schedules/{group['id']}",
        headers=patient["headers"],
    )

    assert response.status_code == 409