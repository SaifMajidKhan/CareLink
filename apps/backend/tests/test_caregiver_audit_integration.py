from uuid import UUID
from unittest.mock import patch

import pytest

from sqlalchemy import select

from app.models import AuditLog, PatientCaregiver
from tests.test_registration import client
from tests.test_medications import register_and_login
from tests.test_caregiver_api import register_caregiver
from tests.consent_helpers import accept_caregiver_invitation

def setup_relationship(test_client, prefix):
    patient = register_and_login(
        test_client,
        f"{prefix}patient@example.com",
    )

    email = f"{prefix}caregiver@example.com"

    caregiver = register_caregiver(
        test_client,
        email,
    )

    return patient, caregiver, email


def test_linking_caregiver_creates_audit(client):
    test_client, TestSession = client

    patient, caregiver, email = setup_relationship(
        test_client, "auditlink1"
    )

    response = test_client.post(
        "/caregivers",
        json={"caregiver_email": email},
        headers=patient["headers"],
    )

    assert response.status_code == 201

    with TestSession() as db:
        audits = db.scalars(
            select(AuditLog).where(
                AuditLog.action == "caregiver.invited"
            )
        ).all()

        assert len(audits) == 1
        assert audits[0].actor_user_id == UUID(patient["id"])
        assert audits[0].entity_id == response.json()["id"]
        assert audits[0].details["caregiver_id"] == caregiver["id"]
        assert audits[0].details["status"] == "pending"


def test_revoking_caregiver_creates_audit(client):
    test_client, TestSession = client

    patient, caregiver, email = setup_relationship(
        test_client, "auditlink2"
    )

    linked = test_client.post(
        "/caregivers",
        json={"caregiver_email": email},
        headers=patient["headers"],
    )

    assert linked.status_code == 201

    accept_caregiver_invitation(
        test_client,
        caregiver,
        linked,
    )

    revoked = test_client.delete(
        f"/caregivers/{caregiver['id']}",
        headers=patient["headers"],
    )

    assert revoked.status_code == 200

    with TestSession() as db:
        audits = db.scalars(
            select(AuditLog).where(
                AuditLog.action == "caregiver.consent_revoked"
            )
        ).all()

        assert len(audits) == 1
        assert audits[0].actor_user_id == UUID(patient["id"])
        assert audits[0].entity_id == linked.json()["id"]
        assert audits[0].details["previous_status"] == "accepted"
        assert audits[0].details["status"] == "revoked"


def test_reinvitation_creates_distinct_audit(client):
    test_client, TestSession = client

    patient, caregiver, email = setup_relationship(
        test_client, "auditlink3"
    )

    first = test_client.post(
        "/caregivers",
        json={"caregiver_email": email},
        headers=patient["headers"],
    )

    assert first.status_code == 201

    old_id = first.json()["id"]

    accept_caregiver_invitation(
        test_client,
        caregiver,
        first,
    )

    revoked = test_client.delete(
        f"/caregivers/{caregiver['id']}",
        headers=patient["headers"],
    )

    assert revoked.status_code == 200

    reinvited = test_client.post(
        "/caregivers",
        json={"caregiver_email": email},
        headers=patient["headers"],
    )

    assert reinvited.status_code == 201

    new_id = reinvited.json()["id"]

    assert new_id != old_id
    assert reinvited.json()["status"] == "pending"
    assert reinvited.json()["is_active"] is False

    with TestSession() as db:
        old_audits = db.scalars(
            select(AuditLog).where(
                AuditLog.entity_id == old_id
            )
        ).all()

        assert len(old_audits) == 3

        assert {audit.action for audit in old_audits} == {
            "caregiver.invited",
            "caregiver.invitation_accepted",
            "caregiver.consent_revoked",
        }

        new_audits = db.scalars(
            select(AuditLog).where(
                AuditLog.entity_id == new_id
            )
        ).all()

        assert len(new_audits) == 1

        audit = new_audits[0]

        assert audit.action == "caregiver.reinvited"
        assert audit.actor_user_id == UUID(patient["id"])
        assert audit.details["previous_invitation_id"] == old_id
        assert audit.details["status"] == "pending"


def test_unauthorized_revocation_creates_no_audit(client):
    test_client, TestSession = client

    owner, caregiver, email = setup_relationship(
        test_client, "auditlink4"
    )

    other = register_and_login(
        test_client,
        "auditlink4other@example.com",
    )

    linked = test_client.post(
        "/caregivers",
        json={"caregiver_email": email},
        headers=owner["headers"],
    )

    assert linked.status_code == 201

    accept_caregiver_invitation(
        test_client,
        caregiver,
        linked,
    )

    response = test_client.delete(
        f"/caregivers/{caregiver['id']}",
        headers=other["headers"],
    )

    assert response.status_code == 404

    with TestSession() as db:
                revoked_audits = db.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    [
                        "caregiver.consent_revoked",
                        "caregiver.invitation_cancelled",
                    ]
                )
            )
        ).all()

    assert revoked_audits == []


def test_audit_failure_rolls_back_revocation(client):
    test_client, TestSession = client

    patient, caregiver, email = setup_relationship(
        test_client, "auditlink5"
    )

    linked = test_client.post(
        "/caregivers",
        json={"caregiver_email": email},
        headers=patient["headers"],
    )

    assert linked.status_code == 201

    accept_caregiver_invitation(
        test_client,
        caregiver,
        linked,
    )

    with patch(
        "app.services.caregiver_consent_service.record_audit_event",
        side_effect=RuntimeError("Simulated audit failure"),
    ):
        with pytest.raises(RuntimeError):
            test_client.delete(
                f"/caregivers/{caregiver['id']}",
                headers=patient["headers"],
            )

    with TestSession() as db:
        relationship = db.get(
            PatientCaregiver,
            UUID(linked.json()["id"]),
        )

        assert relationship.is_active is True
        assert relationship.status.value == "accepted"

        revoked_audits = db.scalars(
            select(AuditLog).where(
                AuditLog.action == "caregiver.consent_revoked"
            )
        ).all()

        assert revoked_audits == []