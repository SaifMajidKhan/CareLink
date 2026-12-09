
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

from app.main import app
from app.core.validation_errors import (
    sanitize_validation_error,
    request_validation_exception_handler,
)


SECRET = "PRIVATE_VALIDATION_MARKER_123"


def assert_safe_response(response):
    assert response.status_code == 422
    assert SECRET not in response.text

    payload = response.json()

    assert set(payload) == {"detail"}
    assert isinstance(payload["detail"], list)
    assert payload["detail"]

    for error in payload["detail"]:
        assert set(error) == {
            "type",
            "loc",
            "msg",
        }


@pytest.mark.parametrize(
    "route",
    [
        "/auth/register",
        "/auth/register/caregiver",
    ],
)
@pytest.mark.parametrize(
    "password",
    [
        "demo123",
        SECRET * 10,
    ],
)
def test_invalid_registration_password_not_echoed(
    route,
    password,
):
    with TestClient(app) as client:
        response = client.post(
            route,
            json={
                "full_name": "Synthetic User",
                "email": "validation@example.com",
                "password": password,
            },
        )

    assert_safe_response(response)
    assert password not in response.text

    assert any(
        error["loc"] == ["body", "password"]
        for error in response.json()["detail"]
    )


@pytest.mark.parametrize(
    "route",
    [
        "/auth/register",
        "/auth/register/caregiver",
    ],
)
def test_unexpected_field_name_and_value_not_echoed(
    route,
):
    with TestClient(app) as client:
        response = client.post(
            route,
            json={
                "full_name": "Synthetic User",
                "email": "validation@example.com",
                "password": "SyntheticPassword123!",
                SECRET: SECRET,
            },
        )

    assert_safe_response(response)

    assert any(
        error["type"] == "extra_forbidden"
        and error["loc"] == [
            "body", "unknown_field"
        ]
        for error in response.json()["detail"]
    )


@pytest.mark.parametrize(
    "field",
    [
        "full_name",
        "email",
        "password",
    ],
)
def test_invalid_registration_field_not_echoed(field):
    payload = {
        "full_name": "Synthetic User",
        "email": "validation@example.com",
        "password": "SyntheticPassword123!",
    }

    payload[field] = {"private": SECRET}

    with TestClient(app) as client:
        response = client.post(
            "/auth/register",
            json=payload,
        )

    assert_safe_response(response)


def test_invalid_email_not_echoed():
    with TestClient(app) as client:
        response = client.post(
            "/auth/register",
            json={
                "full_name": "Synthetic User",
                "email": SECRET,
                "password": "SyntheticPassword123!",
            },
        )

    assert_safe_response(response)


def test_malformed_json_not_echoed():
    with TestClient(app) as client:
        response = client.post(
            "/auth/register",
            content=(
                '{"password": "' + SECRET
            ),
            headers={
                "Content-Type": "application/json",
            },
        )

    assert_safe_response(response)

    assert any(
        error["type"] == "json_invalid"
        for error in response.json()["detail"]
    )


def test_invalid_login_form_not_echoed():
    with TestClient(app) as client:
        response = client.post(
            "/auth/login",
            data={
                "password": SECRET,
            },
        )

    assert_safe_response(response)

    assert any(
        error["type"] == "missing"
        and error["loc"] == ["body", "username"]
        for error in response.json()["detail"]
    )


@pytest.mark.parametrize(
    "error_type",
    [
        "value_error",
        "assertion_error",
        "string_too_short",
        "enum",
        "json_invalid",
    ],
)
def test_raw_message_input_and_context_are_removed(
    error_type,
):
    result = sanitize_validation_error({
        "type": error_type,
        "loc": ("body", "notes"),
        "msg": f"Rejected value: {SECRET}",
        "input": SECRET,
        "ctx": {
            "error": ValueError(SECRET),
        },
        "url": f"https://example.com/{SECRET}",
    })

    assert set(result) == {
        "type",
        "loc",
        "msg",
    }

    assert SECRET not in str(result)
    assert result["type"] == error_type
    assert result["loc"] == ["body", "notes"]


def test_unknown_error_type_is_not_reflected():
    result = sanitize_validation_error({
        "type": SECRET,
        "loc": ("body", SECRET),
        "msg": SECRET,
        "input": SECRET,
    })

    assert result == {
        "type": "validation_error",
        "loc": ["body", "unknown_field"],
        "msg": "Invalid request value",
    }


def test_unknown_nested_location_is_not_reflected():
    result = sanitize_validation_error({
        "type": "string_type",
        "loc": ("body", SECRET, "notes"),
        "msg": SECRET,
    })

    assert result["loc"] == [
        "body",
        "unknown_field",
        "notes",
    ]

    assert SECRET not in str(result)


def test_extra_field_with_known_name_is_redacted():
    result = sanitize_validation_error({
        "type": "extra_forbidden",
        "loc": ("body", "password"),
        "msg": SECRET,
        "input": SECRET,
    })

    assert result["loc"] == [
        "body", "unknown_field"
    ]


def test_valid_list_index_is_preserved():
    result = sanitize_validation_error({
        "type": "int_parsing",
        "loc": ("body", "days_of_week", 2),
        "msg": SECRET,
        "input": SECRET,
    })

    assert result["loc"] == [
        "body", "days_of_week", 2
    ]

    assert SECRET not in str(result)


def test_handler_does_not_serialize_exception_body():
    test_app = FastAPI()

    test_app.add_exception_handler(
        RequestValidationError,
        request_validation_exception_handler,
    )

    @test_app.post("/probe")
    def probe():
        raise RequestValidationError(
            errors=[
                {
                    "type": "value_error",
                    "loc": ("body", "notes"),
                    "msg": SECRET,
                    "input": SECRET,
                    "ctx": {
                        "error": ValueError(SECRET),
                    },
                },
            ],
            body={
                "password": SECRET,
            },
        )

    with TestClient(test_app) as client:
        response = client.post("/probe")

    assert_safe_response(response)


def test_business_logic_http_exception_is_preserved():
    test_app = FastAPI()

    test_app.add_exception_handler(
        RequestValidationError,
        request_validation_exception_handler,
    )

    @test_app.get("/probe")
    def probe():
        raise HTTPException(
            status_code=422,
            detail="Invalid medication field",
        )

    with TestClient(test_app) as client:
        response = client.get("/probe")

    assert response.status_code == 422

    assert response.json() == {
        "detail": "Invalid medication field",
    }


def test_invalid_login_credentials_remain_unauthorized():
    with TestClient(app) as client:
        response = client.post(
            "/auth/login",
            data={
                "username": "",
                "password": SECRET,
            },
        )

    # An empty required form field may be rejected
    # during validation rather than authentication.
    assert response.status_code in {401, 422}
    assert SECRET not in response.text

    if response.status_code == 422:
        assert_safe_response(response)
    else:
        assert response.json() == {
            "detail": "Invalid email or password",
        }


from uuid import uuid4

from tests.test_registration import client


@pytest.fixture
def authenticated_patient(client):
    test_client, _ = client

    email = f"validation-{uuid4().hex}@example.com"
    password = "SyntheticPassword123!"

    registration = test_client.post(
        "/auth/register",
        json={
            "full_name": "Validation Test Patient",
            "email": email,
            "password": password,
        },
    )

    assert registration.status_code == 201

    login = test_client.post(
        "/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )

    assert login.status_code == 200

    headers = {
        "Authorization": (
            "Bearer " + login.json()["access_token"]
        ),
    }

    return test_client, headers


@pytest.mark.parametrize(
    "field",
    [
        "name",
        "dosage",
        "condition",
        "instructions",
    ],
)
def test_invalid_medication_information_not_echoed(
    authenticated_patient,
    field,
):
    test_client, headers = authenticated_patient

    payload = {
        "name": "Synthetic Medication",
        "dosage": "1 tablet",
        "start_date": "2026-11-15",
    }

    payload[field] = {
        "private": SECRET,
    }

    response = test_client.post(
        "/medications",
        headers=headers,
        json=payload,
    )

    assert_safe_response(response)

    assert any(
        error["loc"] == ["body", field]
        for error in response.json()["detail"]
    )


def test_medication_model_validation_does_not_echo_body(
    authenticated_patient,
):
    test_client, headers = authenticated_patient

    response = test_client.post(
        "/medications",
        headers=headers,
        json={
            "name": SECRET,
            "dosage": "1 tablet",
            "instructions": SECRET,
            "start_date": "2026-12-09",
            "end_date": "2026-12-01",
        },
    )

    assert_safe_response(response)

    assert any(
        error["type"] == "value_error"
        for error in response.json()["detail"]
    )


def test_invalid_schedule_information_not_echoed(
    authenticated_patient,
):
    test_client, headers = authenticated_patient

    response = test_client.post(
        f"/medications/{uuid4()}/schedules",
        headers=headers,
        json={
            "scheduled_time": SECRET,
            "start_date": "2026-11-15",
            "days_of_week": [0, 2, 4],
        },
    )

    assert_safe_response(response)


def test_invalid_adherence_notes_not_echoed(
    authenticated_patient,
):
    test_client, headers = authenticated_patient

    medication_id = uuid4()
    schedule_id = uuid4()

    response = test_client.post(
        f"/medications/{medication_id}"
        f"/schedules/{schedule_id}/events",
        headers=headers,
        json={
            "scheduled_for": "2026-11-15T08:00:00Z",
            "status": "taken",
            "notes": SECRET * 30,
        },
    )

    assert_safe_response(response)


def test_invalid_caregiver_email_not_echoed(
    authenticated_patient,
):
    test_client, headers = authenticated_patient

    response = test_client.post(
        "/caregivers",
        headers=headers,
        json={
            "caregiver_email": SECRET,
        },
    )

    assert_safe_response(response)


def test_invalid_query_parameter_not_echoed(
    authenticated_patient,
):
    test_client, headers = authenticated_patient

    response = test_client.get(
        "/analytics/adherence",
        headers=headers,
        params={
            "start_date": SECRET,
            "end_date": "2026-12-09",
        },
    )

    assert_safe_response(response)

    assert any(
        error["loc"] == ["query", "start_date"]
        for error in response.json()["detail"]
    )


def test_invalid_path_parameter_not_echoed(
    authenticated_patient,
):
    test_client, headers = authenticated_patient

    response = test_client.get(
        f"/medications/{SECRET}",
        headers=headers,
    )

    assert_safe_response(response)

    assert any(
        error["loc"] == ["path", "medication_id"]
        for error in response.json()["detail"]
    )
