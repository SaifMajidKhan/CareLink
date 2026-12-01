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
    CaregiverInvitationNotFoundError,
    InvalidInvitationStateError,
    revoke_caregiver_consent,
    respond_to_invitation,
    list_caregiver_invitations,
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

def test_patient_can_revoke_accepted_consent(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        respond_to_invitation(
            db, caregiver_id, invitation.id, True
        )

        revoked = revoke_caregiver_consent(
            db, patient_id, caregiver_id
        )

        assert revoked.status == (
            CaregiverRelationshipStatus.REVOKED
        )

        assert revoked.is_active is False

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is False

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action
                == "caregiver.consent_revoked",
                AuditLog.entity_id == str(revoked.id),
            )
        )

        assert audit is not None
        assert audit.actor_user_id == patient_id


def test_patient_can_cancel_pending_invitation(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        cancelled = revoke_caregiver_consent(
            db, patient_id, caregiver_id
        )

        assert cancelled.status == (
            CaregiverRelationshipStatus.REVOKED
        )

        assert cancelled.is_active is False

        assert list_caregiver_invitations(
            db, caregiver_id
        ) == []

        with pytest.raises(InvalidInvitationStateError):
            respond_to_invitation(
                db, caregiver_id, invitation.id, True
            )


def test_patient_can_reinvite_declined_caregiver(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        old_id = invitation.id

        respond_to_invitation(
            db, caregiver_id, old_id, False
        )

        renewed = invite_caregiver(
            db, patient_id, email
        )

        assert renewed.id != old_id

        assert renewed.status == (
            CaregiverRelationshipStatus.PENDING
        )

        assert renewed.is_active is False
        assert renewed.responded_at is None

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "caregiver.reinvited",
                AuditLog.entity_id == str(renewed.id),
            )
        )

        assert audit is not None

        assert audit.details[
            "previous_invitation_id"
        ] == str(old_id)


def test_reinvited_caregiver_requires_fresh_consent(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        old_id = invitation.id

        respond_to_invitation(
            db, caregiver_id, old_id, True
        )

        revoke_caregiver_consent(
            db, patient_id, caregiver_id
        )

        renewed = invite_caregiver(
            db, patient_id, email
        )

        new_id = renewed.id

        assert new_id != old_id

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is False

        with pytest.raises(
            CaregiverInvitationNotFoundError
        ):
            respond_to_invitation(
                db, caregiver_id, old_id, True
            )

        respond_to_invitation(
            db, caregiver_id, new_id, True
        )

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is True


def test_unrelated_patient_cannot_revoke_consent(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    other_patient_id = create_account(
        test_client,
        "otherpatient@example.com",
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        respond_to_invitation(
            db, caregiver_id, invitation.id, True
        )

        with pytest.raises(
            CaregiverInvitationNotFoundError
        ):
            revoke_caregiver_consent(
                db, other_patient_id, caregiver_id
            )

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is True


def test_revocation_audit_failure_rolls_back(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        invitation_id = invitation.id

        respond_to_invitation(
            db, caregiver_id, invitation_id, True
        )

        with patch(
            "app.services.caregiver_consent_service."
            "record_audit_event",
            side_effect=RuntimeError("Audit failure"),
        ):
            with pytest.raises(
                RuntimeError,
                match="Audit failure",
            ):
                revoke_caregiver_consent(
                    db, patient_id, caregiver_id
                )

        assert not db.in_transaction()

        relationship = db.get(
            PatientCaregiver,
            invitation_id,
        )

        assert relationship.status == (
            CaregiverRelationshipStatus.ACCEPTED
        )

        assert relationship.is_active is True

def test_caregiver_can_accept_invitation(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        accepted = respond_to_invitation(
            db, caregiver_id, invitation.id, True
        )

        assert accepted.status == (
            CaregiverRelationshipStatus.ACCEPTED
        )

        assert accepted.is_active is True
        assert accepted.responded_at is not None

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is True


def test_caregiver_can_decline_invitation(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        declined = respond_to_invitation(
            db, caregiver_id, invitation.id, False
        )

        assert declined.status == (
            CaregiverRelationshipStatus.DECLINED
        )

        assert declined.is_active is False
        assert declined.responded_at is not None

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is False


def test_unrelated_caregiver_cannot_accept(client):
    test_client, TestSession = client

    patient_id, _, email = (
        setup_consent_accounts(test_client)
    )

    other_caregiver_id = create_account(
        test_client,
        "unrelatedcaregiver@example.com",
        caregiver=True,
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        with pytest.raises(
            CaregiverInvitationNotFoundError
        ):
            respond_to_invitation(
                db,
                other_caregiver_id,
                invitation.id,
                True,
            )

        db.refresh(invitation)

        assert invitation.status == (
            CaregiverRelationshipStatus.PENDING
        )

        assert invitation.is_active is False


def test_accepted_invitation_cannot_be_accepted_again(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        respond_to_invitation(
            db, caregiver_id, invitation.id, True
        )

        with pytest.raises(InvalidInvitationStateError):
            respond_to_invitation(
                db, caregiver_id, invitation.id, True
            )


def test_declined_invitation_cannot_be_accepted(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        respond_to_invitation(
            db, caregiver_id, invitation.id, False
        )

        with pytest.raises(InvalidInvitationStateError):
            respond_to_invitation(
                db, caregiver_id, invitation.id, True
            )


def test_invitation_acceptance_creates_audit(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        respond_to_invitation(
            db, caregiver_id, invitation.id, True
        )

        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action
                == "caregiver.invitation_accepted",
                AuditLog.entity_id == str(invitation.id),
            )
        )

        assert audit is not None
        assert audit.actor_user_id == caregiver_id
        assert audit.details["status"] == "accepted"
        assert audit.details["patient_id"] == str(
            patient_id
        )


def test_invitation_response_audit_failure_rolls_back(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        invitation_id = invitation.id

        with patch(
            "app.services.caregiver_consent_service."
            "record_audit_event",
            side_effect=RuntimeError("Audit failure"),
        ):
            with pytest.raises(
                RuntimeError,
                match="Audit failure",
            ):
                respond_to_invitation(
                    db,
                    caregiver_id,
                    invitation_id,
                    True,
                )

        assert not db.in_transaction()

        invitation = db.get(
            PatientCaregiver,
            invitation_id,
        )

        assert invitation.status == (
            CaregiverRelationshipStatus.PENDING
        )

        assert invitation.is_active is False
        assert invitation.responded_at is None


def test_caregiver_lists_only_own_pending_invitations(client):
    test_client, TestSession = client

    patient_id, caregiver_id, email = (
        setup_consent_accounts(test_client)
    )

    other_email = "secondcaregiver@example.com"

    other_caregiver_id = create_account(
        test_client,
        other_email,
        caregiver=True,
    )

    with TestSession() as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        other_invitation = invite_caregiver(
            db, patient_id, other_email
        )

        invitations = list_caregiver_invitations(
            db, caregiver_id
        )

        assert len(invitations) == 1
        assert invitations[0].id == invitation.id

        respond_to_invitation(
            db, caregiver_id, invitation.id, True
        )

        assert list_caregiver_invitations(
            db, caregiver_id
        ) == []

        other_invitations = list_caregiver_invitations(
            db, other_caregiver_id
        )

        assert len(other_invitations) == 1

        assert other_invitations[0].id == (
            other_invitation.id
        )
