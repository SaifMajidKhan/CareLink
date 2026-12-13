
from uuid import UUID

import pytest
from sqlalchemy import select, func

from app.models import (
    User,
    UserRole,
    AuthSession,
    AuthRefreshToken,
)

from app.core.security import hash_password

from tests.test_registration import client


PASSWORD = "SyntheticRolePassword123!"


@pytest.fixture(
    params=list(UserRole),
    ids=lambda role: role.value,
)
def role_account(client, request):
    test_client, TestSession = client
    role = request.param

    email = f"role-{role.value}@example.com"

    with TestSession() as db:
        user = User(
            full_name="Authentication Role Test User",
            email=email,
            password_hash=hash_password(PASSWORD),
            role=role,
            is_active=True,
        )

        db.add(user)
        db.commit()
        db.refresh(user)

        user_id = user.id

    return (
        test_client,
        TestSession,
        user_id,
        email,
        role,
    )


def login(test_client, email, **overrides):
    payload = {
        "email": email,
        "password": PASSWORD,
    }

    payload.update(overrides)

    return test_client.post(
        "/auth/login",
        json=payload,
    )


def authorization(token):
    return {
        "Authorization": f"Bearer {token}"
    }


def database_counts(TestSession):
    with TestSession() as db:
        return tuple(
            db.scalar(
                select(func.count()).select_from(model)
            )
            for model in (
                User,
                AuthSession,
                AuthRefreshToken,
            )
        )


def test_all_roles_can_login(role_account):
    test_client, _, user_id, email, role = role_account

    response = login(test_client, email)

    assert response.status_code == 200

    data = response.json()

    assert data["token"] == data["access_token"]
    assert data["user"]["id"] == str(user_id)
    assert data["user"]["role"] == role.value
    assert data["user"]["enabled"] is True


def test_all_roles_can_access_own_profile(role_account):
    test_client, _, user_id, email, role = role_account

    response = login(test_client, email)

    assert response.status_code == 200

    profile = test_client.get(
        "/me",
        headers=authorization(
            response.json()["access_token"]
        ),
    )

    assert profile.status_code == 200
    assert profile.json()["id"] == str(user_id)
    assert profile.json()["role"] == role.value


def test_all_roles_support_legacy_login(role_account):
    test_client, _, user_id, email, role = role_account

    response = test_client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    profile = test_client.get(
        "/auth/me",
        headers=authorization(
            response.json()["access_token"]
        ),
    )

    assert profile.status_code == 200
    assert profile.json()["id"] == str(user_id)
    assert profile.json()["role"] == role.value


def test_all_roles_support_refresh(role_account):
    test_client, _, user_id, email, role = role_account

    response = login(test_client, email)

    assert response.status_code == 200

    refresh = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": response.json()["refresh_token"]
        },
    )

    assert refresh.status_code == 200

    profile = test_client.get(
        "/me",
        headers=authorization(
            refresh.json()["access_token"]
        ),
    )

    assert profile.status_code == 200
    assert profile.json()["id"] == str(user_id)
    assert profile.json()["role"] == role.value


def test_disabled_roles_cannot_login(role_account):
    test_client, TestSession, user_id, email, _ = role_account

    with TestSession() as db:
        user = db.get(User, user_id)
        user.is_active = False
        db.commit()

    before = database_counts(TestSession)

    response = login(test_client, email)

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid email or password"
    }

    assert database_counts(TestSession) == before


def test_disabled_roles_lose_existing_access(role_account):
    test_client, TestSession, user_id, email, _ = role_account

    response = login(test_client, email)

    assert response.status_code == 200

    credentials = response.json()

    with TestSession() as db:
        user = db.get(User, user_id)
        user.is_active = False
        db.commit()

    for path in ("/me", "/auth/me"):
        profile = test_client.get(
            path,
            headers=authorization(
                credentials["access_token"]
            ),
        )

        assert profile.status_code == 401

    refresh = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": credentials["refresh_token"]
        },
    )

    assert refresh.status_code == 401


@pytest.mark.parametrize(
    "role",
    [
        role.value
        for role in UserRole
        if role not in (
            UserRole.PATIENT,
            UserRole.CAREGIVER,
        )
    ],
)
def test_public_registration_rejects_privileged_roles(
    client,
    role,
):
    test_client, TestSession = client

    before = database_counts(TestSession)

    response = test_client.post(
        "/auth/register",
        json={
            "name": "Unauthorized Privileged User",
            "email": "privileged@example.com",
            "password": PASSWORD,
            "role": role,
        },
    )

    assert response.status_code == 422
    assert database_counts(TestSession) == before


@pytest.mark.parametrize(
    "path",
    [
        "/auth/register",
        "/auth/register/caregiver",
    ],
)
@pytest.mark.parametrize(
    "field,value",
    [
        ("role", "admin"),
        ("role", "coordinator"),
        ("is_admin", True),
        ("is_active", True),
        ("enabled", True),
    ],
)
def test_legacy_registration_rejects_privilege_fields(
    client,
    path,
    field,
    value,
):
    test_client, TestSession = client

    before = database_counts(TestSession)

    payload = {
        "full_name": "Unauthorized Role Test",
        "email": "legacy-privilege@example.com",
        "password": PASSWORD,
        field: value,
    }

    response = test_client.post(
        path,
        json=payload,
    )

    assert response.status_code == 422
    assert database_counts(TestSession) == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("role", "admin"),
        ("is_admin", True),
        ("enabled", True),
        ("user_id", "PRIVATE_USER_ID_MARKER"),
    ],
)
def test_json_login_rejects_privilege_fields(
    client,
    field,
    value,
):
    test_client, TestSession = client

    registration = test_client.post(
        "/auth/register",
        json={
            "name": "Patient Role Test",
            "email": "patient-role@example.com",
            "password": PASSWORD,
            "role": "patient",
        },
    )

    assert registration.status_code == 201

    before = database_counts(TestSession)

    response = login(
        test_client,
        "patient-role@example.com",
        **{field: value},
    )

    assert response.status_code == 422
    assert database_counts(TestSession) == before

    with TestSession() as db:
        user = db.get(
            User,
            UUID(registration.json()["user"]["id"]),
        )

        assert user.role == UserRole.PATIENT


def test_legacy_login_cannot_override_account_role(
    role_account,
):
    test_client, TestSession, user_id, email, role = role_account

    response = test_client.post(
        "/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
            "role": "admin",
            "is_admin": "true",
        },
    )

    assert response.status_code == 200

    profile = test_client.get(
        "/me",
        headers=authorization(
            response.json()["access_token"]
        ),
    )

    assert profile.status_code == 200
    assert profile.json()["role"] == role.value

    with TestSession() as db:
        user = db.get(User, user_id)

        assert user.role == role


def test_profile_uses_current_database_role(client):
    test_client, TestSession = client

    registration = test_client.post(
        "/auth/register",
        json={
            "name": "Role Change Test",
            "email": "role-change@example.com",
            "password": PASSWORD,
            "role": "patient",
        },
    )

    assert registration.status_code == 201

    data = registration.json()

    # Simulate a trusted database-side role change.
    # This is not a public account-management operation.
    with TestSession() as db:
        user = db.get(
            User,
            UUID(data["user"]["id"]),
        )

        user.role = UserRole.CAREGIVER

        db.commit()

    response = test_client.get(
        "/me",
        headers=authorization(
            data["access_token"]
        ),
    )

    assert response.status_code == 200
    assert response.json()["role"] == "caregiver"


def test_role_change_removes_previous_patient_permissions(
    client,
):
    test_client, TestSession = client

    registration = test_client.post(
        "/auth/register",
        json={
            "name": "Permission Change Test",
            "email": "permission-change@example.com",
            "password": PASSWORD,
            "role": "patient",
        },
    )

    assert registration.status_code == 201

    data = registration.json()

    headers = authorization(data["access_token"])

    before = test_client.get(
        "/medications",
        headers=headers,
    )

    assert before.status_code == 200

    with TestSession() as db:
        user = db.get(
            User,
            UUID(data["user"]["id"]),
        )

        user.role = UserRole.CAREGIVER

        db.commit()

    after = test_client.get(
        "/medications",
        headers=headers,
    )

    assert after.status_code == 403


@pytest.mark.parametrize(
    "role",
    [
        role
        for role in UserRole
        if role != UserRole.PATIENT
    ],
    ids=lambda role: role.value,
)
def test_non_patient_roles_cannot_access_patient_medications(
    client,
    role,
):
    test_client, TestSession = client

    email = "non-patient@example.com"

    with TestSession() as db:
        user = User(
            full_name="Non Patient Role Test",
            email=email,
            password_hash=hash_password(PASSWORD),
            role=role,
            is_active=True,
        )

        db.add(user)
        db.commit()

    response = login(test_client, email)

    assert response.status_code == 200

    medications = test_client.get(
        "/medications",
        headers=authorization(
            response.json()["access_token"]
        ),
    )

    assert medications.status_code == 403
