import pytest

from tests.test_registration import client

from tests.test_connection_api import (
    accounts,
    decide,
    request_connection,
)

from tests.test_dose_report_api import (
    create_report_group,
    report_payload,
    report,
)


@pytest.mark.parametrize(
    "termination_action",
    ["remove", "leave"],
)
def test_complete_connection_lifecycle(
    accounts,
    termination_action,
):
    test_client, _, patient, caregiver = accounts

    patient_id = patient["id"]

    # Patient creates a medication schedule.
    group = create_report_group(
        test_client,
        patient,
    )

    # Patient records a medication dose.
    payload = report_payload(group)

    recorded = report(
        test_client,
        patient,
        payload,
    )

    assert recorded.status_code == 200

    # Caregiver requests access through the unified API.
    requested = request_connection(
        test_client,
        patient,
        caregiver,
        patient_id=f"carelink:patient:{patient_id}",
    )

    assert requested.status_code == 201
    assert requested.json()["state"] == "pending"

    connection_id = requested.json()["id"]

    day = group["start"]

    protected_resources = [
        (
            f"/patients/{patient_id}/schedules",
            {},
        ),
        (
            f"/patients/{patient_id}/doses",
            {
                "start": day,
                "end": day,
            },
        ),
        (
            f"/patients/{patient_id}/summary",
            {
                "start": day,
                "end": day,
            },
        ),
        (
            f"/caregiver-dashboard/patients/{patient_id}/adherence",
            {
                "start_date": day,
                "end_date": day,
            },
        ),
        (
            f"/caregiver-dashboard/patients/{patient_id}/risk",
            {},
        ),
    ]

    # Pending consent must not grant medical access.
    for path, params in protected_resources:
        response = test_client.get(
            path,
            params=params,
            headers=caregiver["headers"],
        )

        assert response.status_code == 404, path

    # Patient explicitly approves the connection.
    approved = decide(
        test_client,
        patient,
        connection_id,
        "accept",
    )

    assert approved.status_code == 200
    assert approved.json() == {"state": "active"}

    # Approved caregiver can now read patient data.
    for path, params in protected_resources:
        response = test_client.get(
            path,
            params=params,
            headers=caregiver["headers"],
        )

        assert response.status_code == 200, (
            path,
            response.text,
        )

    doses = test_client.get(
        f"/patients/{patient_id}/doses",
        params={
            "start": day,
            "end": day,
        },
        headers=caregiver["headers"],
    )

    assert doses.status_code == 200

    assert any(
        dose["report"] is not None
        and dose["report"]["id"] == recorded.json()["id"]
        for dose in doses.json()
    )

    # Consent never grants permission to modify reports.
    unauthorized_write = report(
        test_client,
        caregiver,
        payload,
    )

    assert unauthorized_write.status_code == 403

    # Patient removes or caregiver leaves the connection.
    actor = (
        patient
        if termination_action == "remove"
        else caregiver
    )

    terminated = decide(
        test_client,
        actor,
        connection_id,
        termination_action,
    )

    assert terminated.status_code == 200
    assert terminated.json() == {"state": "removed"}

    # Subsequent medical access must be denied again.
    for path, params in protected_resources:
        response = test_client.get(
            path,
            params=params,
            headers=caregiver["headers"],
        )

        assert response.status_code == 404, path

    # Patient's own medication history remains intact.
    own_doses = test_client.get(
        f"/patients/{patient_id}/doses",
        params={
            "start": day,
            "end": day,
        },
        headers=patient["headers"],
    )

    assert own_doses.status_code == 200

    assert any(
        dose["report"] is not None
        and dose["report"]["id"] == recorded.json()["id"]
        for dose in own_doses.json()
    )