
from uuid import uuid4

import pytest

from app.main import app
from tests.test_registration import client


RESOURCE_ID = str(uuid4())


PROTECTED_OPERATIONS = [
    ("POST", "/reports"),
    ("GET", f"/patients/{RESOURCE_ID}/doses"),
    ("GET", f"/patients/{RESOURCE_ID}/summary"),
    ("POST", "/schedules"),
    ("GET", f"/patients/{RESOURCE_ID}/schedules"),
    ("POST", f"/schedules/{RESOURCE_ID}/stop"),
    ("POST", f"/schedules/{RESOURCE_ID}/important"),
    ("DELETE", f"/schedules/{RESOURCE_ID}"),
    ("GET", "/auth/me"),
    ("GET", "/me"),
    ("GET", "/analytics/adherence"),
    ("GET", "/analytics/risk"),
    ("POST", "/analytics/risk/evaluate-alerts"),
    ("POST", "/auth/logout"),
    ("GET", "/connections"),
    ("POST", "/connections"),
    ("POST", f"/connections/{RESOURCE_ID}"),
    ("PUT", "/me"),
    ("GET", "/me/caregiver-profile"),
    ("PUT", "/me/caregiver-profile"),
    ("GET", f"/patients/{RESOURCE_ID}/profile"),
    ("GET", "/me/delete-summary"),
    ("POST", "/me/delete"),

    ("GET", "/caregiver-alerts"),
    (
        "PATCH",
        f"/caregiver-alerts/{RESOURCE_ID}/acknowledge",
    ),
    (
        "GET",
        f"/caregiver-dashboard/patients/{RESOURCE_ID}/adherence",
    ),
    (
        "GET",
        f"/caregiver-dashboard/patients/{RESOURCE_ID}/risk",
    ),

    ("GET", "/caregivers"),
    ("POST", "/caregivers"),
    ("GET", "/caregivers/invitations"),
    (
        "PATCH",
        f"/caregivers/invitations/{RESOURCE_ID}/accept",
    ),
    (
        "PATCH",
        f"/caregivers/invitations/{RESOURCE_ID}/decline",
    ),
    ("DELETE", f"/caregivers/{RESOURCE_ID}"),

    ("GET", "/medications"),
    ("POST", "/medications"),
    ("GET", f"/medications/{RESOURCE_ID}"),
    ("PATCH", f"/medications/{RESOURCE_ID}"),
    (
        "PATCH",
        f"/medications/{RESOURCE_ID}/deactivate",
    ),
    (
        "POST",
        f"/medications/{RESOURCE_ID}/schedules",
    ),
    (
        "GET",
        f"/medications/{RESOURCE_ID}/schedules",
    ),
    (
        "POST",
        f"/medications/{RESOURCE_ID}/schedules/"
        f"{RESOURCE_ID}/events",
    ),
    (
        "GET",
        f"/medications/{RESOURCE_ID}/schedules/"
        f"{RESOURCE_ID}/events",
    ),
]


PUBLIC_OPERATIONS = {
    ("GET", "/"),
    ("GET", "/health"),
    ("GET", "/health/db"),
    ("POST", "/auth/login"),
    ("POST", "/auth/register"),
    ("POST", "/auth/register/caregiver"),
    ("POST", "/auth/refresh"),
    ("GET", "/auth/providers"),
    ("POST", "/auth/social/{provider}/start"),
    ("GET", "/auth/social/{provider}/callback"),
    ("POST", "/auth/social/exchange"),
    ("POST", "/auth/social/google/native"),
    ("POST", "/auth/social/facebook/native"),
}


def test_openapi_security_contract():
    schema = app.openapi()

    public = set()
    protected = set()

    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            method = method.upper()

            if method not in {
                "GET", "POST", "PUT", "PATCH", "DELETE"
            }:
                continue

            security = operation.get(
                "security",
                schema.get("security", []),
            )

            if security and all(security):
                protected.add((method, path))
            else:
                public.add((method, path))

    assert public == PUBLIC_OPERATIONS
    assert len(protected) == 42
    assert len(public | protected) == 55

    assert {
        "type": "http",
        "scheme": "bearer",
    } == schema["components"]["securitySchemes"]["HTTPBearer"]


@pytest.mark.parametrize(
    "method,path",
    PROTECTED_OPERATIONS,
)
@pytest.mark.parametrize(
    "authorization",
    [
        None,
        "Bearer invalid-token",
        "Basic invalid-credentials",
    ],
    ids=[
        "missing-token",
        "invalid-token",
        "wrong-authentication-scheme",
    ],
)
def test_protected_endpoint_rejects_unauthorized_request(
    client,
    method,
    path,
    authorization,
):
    test_client, _ = client

    headers = {}

    if authorization is not None:
        headers["Authorization"] = authorization

    response = test_client.request(
        method,
        path,
        headers=headers,
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-01-07",
        },
        json={} if method in {"POST", "PATCH", "PUT"} else None,
    )

    assert response.status_code == 401, (
        f"{method} {path}: "
        f"expected 401, received {response.status_code}"
    )

    assert response.headers.get(
        "WWW-Authenticate"
    ) == "Bearer"

    assert response.json()["detail"] == (
        "Invalid or expired authentication credentials"
    )
