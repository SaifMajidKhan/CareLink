
from unittest.mock import patch

import pytest
from sqlalchemy.orm import Session

from app.models import (
    User,
    UserRole,
    CaregiverAlert,
)

from app.services.caregiver_service import (
    caregiver_has_access,
)

from app.services.alert_service import (
    AlertAccessDeniedError,
    AlertNotFoundError,
    create_caregiver_alert,
    list_caregiver_alerts,
    acknowledge_caregiver_alert,
)

from app.services.alert_generation_service import (
    generate_patient_caregiver_alerts,
)

from tests.test_postgresql_integration import pg_engine
from tests.test_postgresql_alerts import pg_accounts
from tests.test_alert_service import sample_assessment


pytestmark = pytest.mark.postgresql


INVALID_ACCOUNT_STATES = [
    ("patient", "inactive"),
    ("patient", "wrong-role"),
    ("caregiver", "inactive"),
    ("caregiver", "wrong-role"),
]


@pytest.mark.parametrize(
    "account,state",
    INVALID_ACCOUNT_STATES,
)
def test_postgresql_account_authorization(
    pg_engine,
    pg_accounts,
    account,
    state,
):
    patient_id, caregiver_id = pg_accounts

    with Session(pg_engine) as db:
        try:
            assert caregiver_has_access(
                db,
                caregiver_id,
                patient_id,
            )

            alert = create_caregiver_alert(
                db=db,
                patient_id=patient_id,
                caregiver_id=caregiver_id,
                assessment=sample_assessment(),
                severity="high",
                title="PostgreSQL security test",
                message="Synthetic test alert.",
                commit=False,
            )

            alert_id = alert.id

            assert len(
                list_caregiver_alerts(
                    db,
                    caregiver_id,
                )
            ) == 1

            user_id = (
                patient_id
                if account == "patient"
                else caregiver_id
            )

            user = db.get(User, user_id)

            assert user is not None

            if state == "inactive":
                user.is_active = False
            else:
                user.role = UserRole.ADMIN

            db.flush()

            # Authorization must now be denied.
            assert not caregiver_has_access(
                db,
                caregiver_id,
                patient_id,
            )

            # Existing alerts must become inaccessible.
            assert list_caregiver_alerts(
                db,
                caregiver_id,
            ) == []

            # New alert creation must be rejected.
            with pytest.raises(AlertAccessDeniedError):
                create_caregiver_alert(
                    db=db,
                    patient_id=patient_id,
                    caregiver_id=caregiver_id,
                    assessment=sample_assessment(),
                    severity="high",
                    title="Unauthorized alert",
                    message="Must not be created.",
                    commit=False,
                )

            # Existing alerts cannot be acknowledged.
            with pytest.raises(AlertNotFoundError):
                acknowledge_caregiver_alert(
                    db=db,
                    caregiver_id=caregiver_id,
                    alert_id=alert_id,
                )

            # Invalid accounts must be excluded
            # from alert generation.
            with patch(
                "app.services.alert_generation_service."
                "get_patient_risk_assessment",
                return_value=sample_assessment(),
            ):
                result = (
                    generate_patient_caregiver_alerts(
                        db=db,
                        patient_id=patient_id,
                        commit=False,
                    )
                )

            assert result["should_alert"] is True
            assert result["caregivers_processed"] == 0
            assert result["alerts_created"] == 0
            assert result["alerts_existing"] == 0

            db.expire_all()

            stored_alert = db.get(
                CaregiverAlert,
                alert_id,
            )

            assert stored_alert is not None
            assert stored_alert.is_acknowledged is False
            assert stored_alert.acknowledged_at is None

        finally:
            db.rollback()
