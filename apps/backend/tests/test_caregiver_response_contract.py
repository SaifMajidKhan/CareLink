
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models import CaregiverRelationshipStatus
from app.schemas.caregiver import CaregiverLinkRead


def relationship_payload():
    return {
        "id": uuid4(),
        "patient_id": uuid4(),
        "caregiver_id": uuid4(),
        "relationship_type": "family",
        "is_active": False,
        "created_at": datetime.now(timezone.utc),
        "status": "pending",
        "responded_at": None,
    }


def test_consent_status_is_required():
    payload = relationship_payload()

    del payload["status"]

    with pytest.raises(ValidationError):
        CaregiverLinkRead(**payload)


def test_null_consent_status_is_rejected():
    payload = relationship_payload()

    payload["status"] = None

    with pytest.raises(ValidationError):
        CaregiverLinkRead(**payload)


def test_unknown_consent_status_is_rejected():
    payload = relationship_payload()

    payload["status"] = "unauthorized"

    with pytest.raises(ValidationError):
        CaregiverLinkRead(**payload)


@pytest.mark.parametrize(
    "consent_status",
    list(CaregiverRelationshipStatus),
)
def test_valid_consent_status_is_serialized(
    consent_status,
):
    payload = relationship_payload()

    payload["status"] = consent_status

    payload["is_active"] = (
        consent_status
        == CaregiverRelationshipStatus.ACCEPTED
    )

    if consent_status in {
        CaregiverRelationshipStatus.ACCEPTED,
        CaregiverRelationshipStatus.DECLINED,
    }:
        payload["responded_at"] = datetime.now(
            timezone.utc
        )

    relationship = CaregiverLinkRead(**payload)

    serialized = relationship.model_dump(mode="json")

    assert serialized["status"] == consent_status.value


def test_openapi_response_requires_consent_status():
    schema = CaregiverLinkRead.model_json_schema()

    assert "status" in schema["required"]
