from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.models import (
    AuditLog,
    CaregiverRelationshipStatus,
    PatientCaregiver,
)

from app.services.caregiver_service import (
    CaregiverNotFoundError,
    caregiver_has_access,
)

from app.services.caregiver_consent_service import (
    CaregiverInvitationAlreadyExistsError,
    InvalidPatientError,
    invite_caregiver,
)

from tests.test_alert_service import create_account
from tests.test_registration import client


def setup_consent_accounts(test_client):
    patient_id = create_account(
        test_client,
        "consentpatient@example.com",
    )

    caregiver_email = "consentcaregiver@example.com"

    caregiver_id = create_account(
        test_client,
        caregiver_email,
        caregiver=True,
    )

    return patient_id, caregiver_id, caregiver_email


def test_create_pending_caregiver_invitation(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db=db,
            patient_id=patient_id,
            caregiver_email=email,
            relationship_type="family",
        )

        assert invitation.patient_id == patient_id
        assert invitation.caregiver_id == caregiver_id
        assert invitation.relationship_type == "family"

        assert (
            invitation.status
            == CaregiverRelationshipStatus.PENDING
        )

        assert invitation.is_active is False
        assert invitation.responded_at is None


def test_pending_invitation_does_not_grant_access(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invite_caregiver(
            db=db,
            patient_id=patient_id,
            caregiver_email=email,
        )

        assert caregiver_has_access(
            db=db,
            caregiver_id=caregiver_id,
            patient_id=patient_id,
        ) is False


def test_duplicate_pending_invitation_is_rejected(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invite_caregiver(
            db=db,
            patient_id=patient_id,
            caregiver_email=email,
        )

        with pytest.raises(
            CaregiverInvitationAlreadyExistsError
        ):
            invite_caregiver(
                db=db,
                patient_id=patient_id,
                caregiver_email=email,
            )

        relationships = db.scalars(
            select(PatientCaregiver).where(
                PatientCaregiver.patient_id == patient_id,
                PatientCaregiver.caregiver_id == caregiver_id,
            )
        ).all()

        assert len(relationships) == 1


def test_invitation_requires_existing_caregiver(client):
    test_client, TestSession = client

    patient_id, _, _ = setup_consent_accounts(
        test_client
    )

    with TestSession() as db:
        with pytest.raises(CaregiverNotFoundError):
            invite_caregiver(
                db=db,
                patient_id=patient_id,
                caregiver_email="missing@example.com",
            )


def test_caregiver_cannot_invite_as_patient(client):
    test_client, TestSession = client

    _, caregiver_id, email = setup_consent_accounts(
        test_client
    )

    with TestSession() as db:
        with pytest.raises(InvalidPatientError):
            invite_caregiver(
                db=db,
                patient_id=caregiver_id,
                caregiver_email=email,
            )


def test_invitation_creates_audit_event(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db=db,
            patient_id=patient_id,
            caregiver_email=email,
        )

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "caregiver.invited",
                AuditLog.entity_id == str(invitation.id),
            )
        )

        assert audit is not None
        assert audit.actor_user_id == patient_id
        assert audit.details["caregiver_id"] == str(
            caregiver_id
        )
        assert audit.details["status"] == "pending"


def test_invitation_audit_failure_rolls_back(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        with patch(
            "app.services.caregiver_consent_service."
            "record_audit_event",
            side_effect=RuntimeError("Audit failure"),
        ):
            with pytest.raises(
                RuntimeError,
                match="Audit failure",
            ):
                invite_caregiver(
                    db=db,
                    patient_id=patient_id,
                    caregiver_email=email,
                )

        assert not db.in_transaction()

        relationship = db.scalar(
            select(PatientCaregiver).where(
                PatientCaregiver.patient_id == patient_id,
                PatientCaregiver.caregiver_id == caregiver_id,
            )
        )

        assert relationship is None