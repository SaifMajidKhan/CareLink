from app.models import CaregiverRelationshipStatus
from app.services.caregiver_consent_service import (
    invite_caregiver,
    respond_to_invitation,
)

def accept_caregiver_invitation(
    test_client,
    caregiver,
    invitation_response,
):
    """Accept an invitation using the caregiver's account."""

    assert invitation_response.status_code == 201

    invitation = invitation_response.json()

    assert invitation["status"] == "pending"
    assert invitation["is_active"] is False

    response = test_client.patch(
        f"/caregivers/invitations/{invitation['id']}/accept",
        headers=caregiver["headers"],
    )

    assert response.status_code == 200, response.text

    relationship = response.json()

    assert relationship["status"] == "accepted"
    assert relationship["is_active"] is True
    assert relationship["responded_at"] is not None

    return relationship

def create_accepted_relationship(
    db,
    patient_id,
    caregiver_email,
    relationship_type=None,
):
    """Create an accepted relationship through explicit consent."""

    invitation = invite_caregiver(
        db=db,
        patient_id=patient_id,
        caregiver_email=caregiver_email,
        relationship_type=relationship_type,
    )

    assert invitation.status == CaregiverRelationshipStatus.PENDING
    assert invitation.is_active is False

    relationship = respond_to_invitation(
        db=db,
        caregiver_id=invitation.caregiver_id,
        invitation_id=invitation.id,
        accept=True,
    )

    assert relationship.status == CaregiverRelationshipStatus.ACCEPTED
    assert relationship.is_active is True
    assert relationship.responded_at is not None

    return relationship