
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models import UserRole
from app.schemas.user import (
    UnifiedRegistrationRequest,
    UnifiedLoginRequest,
    UnifiedUserRead,
    UnifiedTokenResponse,
    UserCreate,
)


PASSWORD = "SyntheticPassword123!"


def registration_payload(**overrides):
    payload = {
        "name": "Test Patient",
        "email": "unified@example.com",
        "password": PASSWORD,
        "role": "patient",
    }
    payload.update(overrides)
    return payload


@pytest.mark.parametrize(
    "role",
    ["patient", "caregiver"],
)
def test_valid_registration_roles(role):
    data = UnifiedRegistrationRequest(
        **registration_payload(role=role)
    )

    assert data.role == role


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "coordinator",
        "care_coordinator",
        "unknown",
        "",
        None,
        123,
    ],
)
def test_invalid_registration_roles(role):
    with pytest.raises(ValidationError):
        UnifiedRegistrationRequest(
            **registration_payload(role=role)
        )


def test_registration_normalizes_name():
    data = UnifiedRegistrationRequest(
        **registration_payload(
            name="  Test Patient  "
        )
    )

    assert data.name == "Test Patient"


@pytest.mark.parametrize(
    "name",
    ["", " ", "A", "a" * 151, None, 123],
)
def test_invalid_registration_names(name):
    with pytest.raises(ValidationError):
        UnifiedRegistrationRequest(
            **registration_payload(name=name)
        )


@pytest.mark.parametrize(
    "password",
    ["", "a" * 7, "a" * 129, None, 123],
)
def test_invalid_registration_passwords(password):
    with pytest.raises(ValidationError):
        UnifiedRegistrationRequest(
            **registration_payload(password=password)
        )


@pytest.mark.parametrize(
    "password",
    ["a" * 8, "a" * 128],
)
def test_registration_password_boundaries(password):
    data = UnifiedRegistrationRequest(
        **registration_payload(password=password)
    )

    assert data.password.get_secret_value() == password


def test_invalid_registration_email():
    with pytest.raises(ValidationError):
        UnifiedRegistrationRequest(
            **registration_payload(email="invalid-email")
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("is_active", True),
        ("enabled", True),
        ("is_admin", True),
        ("password_hash", "fake-hash"),
        ("full_name", "Conflicting Name"),
    ],
)
def test_registration_rejects_extra_fields(field, value):
    with pytest.raises(ValidationError):
        UnifiedRegistrationRequest(
            **registration_payload(**{field: value})
        )


def test_registration_requires_explicit_role():
    payload = registration_payload()
    del payload["role"]

    with pytest.raises(ValidationError):
        UnifiedRegistrationRequest(**payload)


def test_registration_password_is_masked():
    data = UnifiedRegistrationRequest(
        **registration_payload()
    )

    assert PASSWORD not in repr(data)
    assert PASSWORD not in str(data)
    assert PASSWORD not in data.model_dump_json()


def test_registration_converts_to_internal_schema():
    data = UnifiedRegistrationRequest(
        **registration_payload()
    )

    internal = data.to_user_create()

    assert isinstance(internal, UserCreate)
    assert internal.full_name == data.name
    assert internal.email == data.email
    assert internal.password == PASSWORD


def test_json_login_accepts_credentials():
    data = UnifiedLoginRequest(
        email="unified@example.com",
        password=PASSWORD,
    )

    assert data.email == "unified@example.com"
    assert data.password.get_secret_value() == PASSWORD


def test_json_login_masks_password():
    data = UnifiedLoginRequest(
        email="unified@example.com",
        password=PASSWORD,
    )

    assert PASSWORD not in repr(data)
    assert PASSWORD not in data.model_dump_json()


def test_json_login_rejects_extra_fields():
    with pytest.raises(ValidationError):
        UnifiedLoginRequest(
            email="unified@example.com",
            password=PASSWORD,
            role="admin",
        )


@pytest.mark.parametrize(
    "password",
    ["", "a" * 129, "a" * 10000],
)
def test_login_password_length_deferred_to_service(password):
    data = UnifiedLoginRequest(
        email="unified@example.com",
        password=password,
    )

    assert data.password.get_secret_value() == password


def test_json_login_rejects_invalid_email():
    with pytest.raises(ValidationError):
        UnifiedLoginRequest(
            email="invalid-email",
            password=PASSWORD,
        )


def test_json_login_requires_password():
    with pytest.raises(ValidationError):
        UnifiedLoginRequest(
            email="unified@example.com"
        )


def make_user(is_active=True):
    return UnifiedUserRead(
        id=uuid4(),
        full_name="Test Patient",
        email="unified@example.com",
        role=UserRole.PATIENT,
        is_active=is_active,
        created_at=datetime.now(timezone.utc),
    )


def test_user_name_alias():
    user = make_user()
    payload = user.model_dump(mode="json")

    assert payload["name"] == payload["full_name"]


@pytest.mark.parametrize(
    "is_active",
    [True, False],
)
def test_user_enabled_alias(is_active):
    user = make_user(is_active)
    payload = user.model_dump(mode="json")

    assert payload["enabled"] is is_active
    assert payload["is_active"] is is_active


def test_user_response_contains_no_password_fields():
    payload = make_user().model_dump(mode="json")

    assert "password" not in payload
    assert "password_hash" not in payload


def make_token_response():
    return UnifiedTokenResponse(
        access_token="synthetic-access-token",
        refresh_token="synthetic-refresh-token",
        session_id=uuid4(),
        session_expires_at=(
            datetime.now(timezone.utc)
            + timedelta(days=30)
        ),
        user=make_user(),
    )


def test_access_token_compatibility_alias():
    payload = make_token_response().model_dump(
        mode="json"
    )

    assert payload["token"] == payload["access_token"]


def test_unified_response_preserves_session_fields():
    payload = make_token_response().model_dump(
        mode="json"
    )

    assert payload["token_type"] == "bearer"
    assert payload["refresh_token"]
    assert payload["session_id"]
    assert payload["session_expires_at"]


def test_unified_response_contains_safe_user():
    payload = make_token_response().model_dump(
        mode="json"
    )

    user = payload["user"]

    assert user["role"] == "patient"
    assert user["name"] == user["full_name"]
    assert user["enabled"] == user["is_active"]
    assert "password" not in user
    assert "password_hash" not in user


def test_token_response_serialization_schema():
    schema = UnifiedTokenResponse.model_json_schema(
        mode="serialization"
    )

    properties = schema["properties"]

    assert "access_token" in properties
    assert "token" in properties
    assert "refresh_token" in properties
    assert "session_id" in properties
    assert "session_expires_at" in properties
    assert "user" in properties
