
from uuid import UUID

import pytest

from app.models import User, CaregiverRelationshipStatus
from app.services.caregiver_service import (
    CaregiverAlreadyLinkedError,
    CaregiverNotFoundError,
    caregiver_has_access,
)
from app.services.caregiver_consent_service import (
    CaregiverInvitationNotFoundError,
    invite_caregiver,
    respond_to_invitation,
    list_patient_relationships,
    revoke_caregiver_consent,
)
from tests.consent_helpers import create_accepted_relationship
from tests.test_registration import client


def create_user(test_client, email, caregiver=False):
    endpoint = (
        "/auth/register/caregiver"
        if caregiver
        else "/auth/register"
    )

    response = test_client.post(
        endpoint,
        json={
            "full_name": "CareLink Test User",
            "email": email,
            "password": "SecurePass123!",
        },
    )

    assert response.status_code == 201

    return UUID(response.json()["id"])


def test_patient_can_link_caregiver(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "linkpatient@example.com"
    )
    caregiver_id = create_user(
        test_client, "linkcaregiver@example.com", True
    )

    with TestSession() as db:
        relationship = create_accepted_relationship(
            db,
            patient_id,
            "LINKCAREGIVER@example.com",
            "family",
        )

        assert relationship.caregiver_id == caregiver_id
        assert relationship.is_active is True
        assert relationship.relationship_type == "family"
        assert relationship.status == (
            CaregiverRelationshipStatus.ACCEPTED
        )
        assert caregiver_has_access(
            db, caregiver_id, patient_id
        )


def test_duplicate_link_rejected(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "duplicatepatient@example.com"
    )
    create_user(
        test_client, "duplicatecare@example.com", True
    )

    with TestSession() as db:
        create_accepted_relationship(
            db, patient_id, "duplicatecare@example.com"
        )

        with pytest.raises(CaregiverAlreadyLinkedError):
            invite_caregiver(
                db, patient_id, "duplicatecare@example.com"
            )


def test_non_caregiver_cannot_be_linked(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "patientone@example.com"
    )
    create_user(
        test_client, "patienttwo@example.com"
    )

    with TestSession() as db:
        with pytest.raises(CaregiverNotFoundError):
            invite_caregiver(
                db, patient_id, "patienttwo@example.com"
            )


def test_unknown_caregiver_rejected(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "unknownpatient@example.com"
    )

    with TestSession() as db:
        with pytest.raises(CaregiverNotFoundError):
            invite_caregiver(
                db, patient_id, "missing@example.com"
            )


def test_patient_can_list_caregiver_relationships(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "listpatient@example.com"
    )
    caregiver_id = create_user(
        test_client, "listcare@example.com", True
    )

    with TestSession() as db:
        relationship = create_accepted_relationship(
            db, patient_id, "listcare@example.com"
        )

        relationships = list_patient_relationships(
            db, patient_id
        )

        assert len(relationships) == 1
        assert relationships[0].id == relationship.id
        assert relationships[0].caregiver_id == caregiver_id
        assert relationships[0].is_active is True
        assert relationships[0].status == (
            CaregiverRelationshipStatus.ACCEPTED
        )


def test_revocation_removes_access(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "revokepatient@example.com"
    )
    caregiver_id = create_user(
        test_client, "revokecare@example.com", True
    )

    with TestSession() as db:
        relationship = create_accepted_relationship(
            db, patient_id, "revokecare@example.com"
        )

        relationship_id = relationship.id

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        )

        revoked = revoke_caregiver_consent(
            db, patient_id, caregiver_id
        )

        assert revoked.is_active is False
        assert revoked.status == (
            CaregiverRelationshipStatus.REVOKED
        )

        assert not caregiver_has_access(
            db, caregiver_id, patient_id
        )

        relationships = list_patient_relationships(
            db, patient_id
        )

        assert len(relationships) == 1
        assert relationships[0].id == relationship_id
        assert relationships[0].is_active is False
        assert relationships[0].status == (
            CaregiverRelationshipStatus.REVOKED
        )


def test_revoked_link_requires_fresh_consent(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "reactivatepatient@example.com"
    )
    caregiver_id = create_user(
        test_client, "reactivatecare@example.com", True
    )

    with TestSession() as db:
        original = create_accepted_relationship(
            db, patient_id, "reactivatecare@example.com"
        )

        original_id = original.id

        revoke_caregiver_consent(
            db, patient_id, caregiver_id
        )

        restored = invite_caregiver(
            db, patient_id, "reactivatecare@example.com"
        )

        restored_id = restored.id

        assert restored_id != original_id
        assert restored.is_active is False
        assert restored.responded_at is None
        assert restored.status == (
            CaregiverRelationshipStatus.PENDING
        )

        assert not caregiver_has_access(
            db, caregiver_id, patient_id
        )

        # An old invitation must not grant access.
        with pytest.raises(CaregiverInvitationNotFoundError):
            respond_to_invitation(
                db, caregiver_id, original_id, True
            )

        assert not caregiver_has_access(
            db, caregiver_id, patient_id
        )

        accepted = respond_to_invitation(
            db, caregiver_id, restored_id, True
        )

        assert accepted.is_active is True
        assert accepted.status == (
            CaregiverRelationshipStatus.ACCEPTED
        )

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        )


def test_caregiver_cannot_access_unlinked_patient(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "isolatedpatient@example.com"
    )
    caregiver_id = create_user(
        test_client, "isolatedcare@example.com", True
    )

    with TestSession() as db:
        assert not caregiver_has_access(
            db, caregiver_id, patient_id
        )


def test_revoking_missing_link_fails(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "missinglinkpatient@example.com"
    )
    caregiver_id = create_user(
        test_client, "missinglinkcare@example.com", True
    )

    with TestSession() as db:
        with pytest.raises(CaregiverInvitationNotFoundError):
            revoke_caregiver_consent(
                db, patient_id, caregiver_id
            )


def test_inactive_caregiver_loses_access(client):
    test_client, TestSession = client

    patient_id = create_user(
        test_client, "inactivepatient@example.com"
    )
    caregiver_id = create_user(
        test_client, "inactivecare@example.com", True
    )

    with TestSession() as db:
        create_accepted_relationship(
            db, patient_id, "inactivecare@example.com"
        )

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        )

        caregiver = db.get(User, caregiver_id)
        caregiver.is_active = False
        db.commit()

        assert not caregiver_has_access(
            db, caregiver_id, patient_id
        )
