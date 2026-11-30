from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.models import PatientCaregiver
from app.services.caregiver_service import link_caregiver
from tests.test_alert_service import create_account
from tests.test_registration import client


def test_caregiver_link_audit_failure_rolls_back(client):
    test_client, TestSession = client

    patient_id = create_account(
        test_client,
        "transactionpatient@example.com",
    )

    caregiver_email = "transactioncaregiver@example.com"

    caregiver_id = create_account(
        test_client,
        caregiver_email,
        caregiver=True,
    )

    with TestSession() as db:
        with patch(
            "app.services.caregiver_service.record_audit_event",
            side_effect=RuntimeError("Audit failure"),
        ):
            with pytest.raises(
                RuntimeError,
                match="Audit failure",
            ):
                link_caregiver(
                    db=db,
                    patient_id=patient_id,
                    caregiver_email=caregiver_email,
                )

        assert not db.in_transaction()

        relationship = db.scalar(
            select(PatientCaregiver).where(
                PatientCaregiver.patient_id == patient_id,
                PatientCaregiver.caregiver_id == caregiver_id,
            )
        )

        assert relationship is None

        # Verify that the session remains usable.
        relationship = link_caregiver(
            db=db,
            patient_id=patient_id,
            caregiver_email=caregiver_email,
        )

        assert relationship.is_active is True