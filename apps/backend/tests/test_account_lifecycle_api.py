from uuid import UUID

import pytest

from sqlalchemy import select

from app.models import (
    User,
    Medication,
    AdherenceEvent,
    AuditLog,
    AuthSession,
    AuthRefreshToken,
    PatientCaregiver,
    DoseReportRevision,
)

from tests.test_registration import client

from tests.test_connection_api import (
    accounts,
    request_connection,
    decide,
    list_connections,
)

from tests.test_medications import register_and_login

from tests.test_dose_report_api import (
    create_report_group,
    report_payload,
    report,
)


def remove_account(test_client, account, payload=None):
    return test_client.post(
        "/me/delete",
        headers=account["headers"],
        json=(
            payload
            if payload is not None
            else {"confirm": "DELETE"}
        ),
    )


def approve_connection(test_client, patient, caregiver):
    response = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert response.status_code == 201

    connection_id = response.json()["id"]

    approved = decide(
        test_client,
        patient,
        connection_id,
        "accept",
    )

    assert approved.status_code == 200

    return connection_id


def test_account_deletion_summary(accounts):
    test_client, _, patient, caregiver = accounts

    approve_connection(
        test_client,
        patient,
        caregiver,
    )

    group = create_report_group(
        test_client,
        patient,
    )

    created = report(
        test_client,
        patient,
        report_payload(group),
    )

    assert created.status_code == 200

    response = test_client.get(
        "/me/delete-summary",
        headers=patient["headers"],
    )

    assert response.status_code == 200

    assert response.json() == {
        "role": "patient",
        "connections": 1,
        "medicines": 1,
        "reports": 1,
        "readings": 0,
        "notes_written": 0,
    }

    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"confirm": "delete"},
        {"confirm": "YES"},
        {"confirm": True},
        {"confirm": None},
        {"confirm": "DELETE", "user_id": "another-user"},
    ],
)
def test_invalid_confirmation_preserves_account(
    accounts,
    payload,
):
    test_client, TestSession, patient, _ = accounts

    response = remove_account(
        test_client,
        patient,
        payload,
    )

    assert response.status_code == 422

    with TestSession() as db:
        assert db.get(
            User,
            UUID(patient["id"]),
        ) is not None


def test_patient_deletion_removes_owned_data(accounts):
    test_client, TestSession, patient, caregiver = accounts

    connection_id = approve_connection(
        test_client,
        patient,
        caregiver,
    )

    group = create_report_group(
        test_client,
        patient,
    )

    created = report(
        test_client,
        patient,
        report_payload(group),
    )

    assert created.status_code == 200

    event_id = UUID(created.json()["id"])

    # Generate a caregiver audit record referencing
    # this patient before deleting the account.

    viewed = test_client.get(
        f"/patients/{patient['id']}/profile",
        headers=caregiver["headers"],
    )

    assert viewed.status_code == 200

    response = remove_account(
        test_client,
        patient,
    )

    assert response.status_code == 200
    assert response.json() == {"deleted": True}

    with TestSession() as db:
        assert db.get(
            User,
            UUID(patient["id"]),
        ) is None

        assert db.get(
            Medication,
            UUID(group["id"]),
        ) is None

        assert db.get(
            AdherenceEvent,
            event_id,
        ) is None

        assert db.get(
            PatientCaregiver,
            UUID(connection_id),
        ) is None

        assert db.scalar(
            select(DoseReportRevision).where(
                DoseReportRevision.event_id == event_id
            )
        ) is None

        assert db.scalar(
            select(AuditLog).where(
                AuditLog.entity_id == patient["id"]
            )
        ) is None

        assert db.get(
            User,
            UUID(caregiver["id"]),
        ) is not None

    assert list_connections(
        test_client,
        caregiver,
    ) == []

    assert test_client.get(
        "/me",
        headers=patient["headers"],
    ).status_code == 401


def test_caregiver_deletion_preserves_patient_records(accounts):
    test_client, TestSession, patient, caregiver = accounts

    approve_connection(
        test_client,
        patient,
        caregiver,
    )

    group = create_report_group(
        test_client,
        patient,
    )

    created = report(
        test_client,
        patient,
        report_payload(group),
    )

    assert created.status_code == 200

    event_id = UUID(created.json()["id"])

    # Simulate an existing historical event recorded
    # by the caregiver.

    with TestSession() as db:
        event = db.get(AdherenceEvent, event_id)

        event.recorded_by_user_id = UUID(
            caregiver["id"]
        )

        db.commit()

    response = remove_account(
        test_client,
        caregiver,
    )

    assert response.status_code == 200

    with TestSession() as db:
        assert db.get(
            User,
            UUID(caregiver["id"]),
        ) is None

        assert db.get(
            User,
            UUID(patient["id"]),
        ) is not None

        assert db.get(
            Medication,
            UUID(group["id"]),
        ) is not None

        event = db.get(
            AdherenceEvent,
            event_id,
        )

        assert event is not None
        assert event.recorded_by_user_id is None

    assert list_connections(
        test_client,
        patient,
    ) == []

    assert test_client.get(
        "/me",
        headers=patient["headers"],
    ).status_code == 200


def test_deleting_account_preserves_unrelated_patient(client):
    test_client, TestSession = client

    first = register_and_login(
        test_client,
        "deletion-first@example.com",
    )

    second = register_and_login(
        test_client,
        "deletion-second@example.com",
    )

    first_group = create_report_group(
        test_client,
        first,
    )

    second_group = create_report_group(
        test_client,
        second,
    )

    assert remove_account(
        test_client,
        first,
    ).status_code == 200

    with TestSession() as db:
        assert db.get(
            Medication,
            UUID(first_group["id"]),
        ) is None

        assert db.get(
            Medication,
            UUID(second_group["id"]),
        ) is not None

        assert db.get(
            User,
            UUID(second["id"]),
        ) is not None


def test_all_sessions_removed_and_email_reusable(client):
    test_client, TestSession = client

    payload = {
        "name": "Account Lifecycle User",
        "email": "deletion-lifecycle@example.com",
        "password": "SyntheticPassword123!",
        "role": "patient",
    }

    registered = test_client.post(
        "/auth/register",
        json=payload,
    )

    assert registered.status_code == 201

    first = registered.json()

    login = test_client.post(
        "/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )

    assert login.status_code == 200

    second = login.json()

    user_id = UUID(first["user"]["id"])

    session_ids = [
        UUID(first["session_id"]),
        UUID(second["session_id"]),
    ]

    deleted = test_client.post(
        "/me/delete",
        headers={
            "Authorization": (
                f"Bearer {first['access_token']}"
            )
        },
        json={"confirm": "DELETE"},
    )

    assert deleted.status_code == 200

    for credentials in (first, second):
        assert test_client.get(
            "/me",
            headers={
                "Authorization": (
                    f"Bearer {credentials['access_token']}"
                )
            },
        ).status_code == 401

        assert test_client.post(
            "/auth/refresh",
            json={
                "refresh_token": credentials["refresh_token"]
            },
        ).status_code == 401

    with TestSession() as db:
        assert db.get(User, user_id) is None

        assert db.scalar(
            select(AuthSession).where(
                AuthSession.user_id == user_id
            )
        ) is None

        assert db.scalar(
            select(AuthRefreshToken).where(
                AuthRefreshToken.session_id.in_(
                    session_ids
                )
            )
        ) is None

    recreated = test_client.post(
        "/auth/register",
        json=payload,
    )

    assert recreated.status_code == 201

    assert recreated.json()["user"]["id"] != str(user_id)


def test_account_deletion_cannot_be_repeated(accounts):
    test_client, _, patient, _ = accounts

    assert remove_account(
        test_client,
        patient,
    ).status_code == 200

    assert remove_account(
        test_client,
        patient,
    ).status_code == 401


def test_public_privacy_page(client, monkeypatch):
    test_client, _ = client

    monkeypatch.setenv(
        "PRIVACY_CONTACT_EMAIL",
        "team@example.com",
    )

    response = test_client.get("/privacy")

    assert response.status_code == 200

    assert response.headers[
        "content-type"
    ].startswith("text/html")

    assert "CareLink Privacy Policy" in response.text
    assert "Account deletion" in response.text
    assert "team@example.com" in response.text


def test_privacy_contact_is_html_escaped(client, monkeypatch):
    test_client, _ = client

    monkeypatch.setenv(
        "PRIVACY_CONTACT_EMAIL",
        "<script>alert(1)</script>",
    )

    response = test_client.get("/privacy")

    assert response.status_code == 200
    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text