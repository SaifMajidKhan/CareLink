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