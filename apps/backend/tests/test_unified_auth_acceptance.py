import pytest

from tests.test_registration import client


EMAIL = "acceptance@example.com"

PASSWORD = "SyntheticPassword123!"


def authorization(token):
    return {
        "Authorization": f"Bearer {token}",
    }


def login(test_client, login_format):
    if login_format == "json":
        return test_client.post(
            "/auth/login",
            json={
                "email": EMAIL,
                "password": PASSWORD,
            },
        )

    return test_client.post(
        "/auth/login",
        data={
            "username": EMAIL,
            "password": PASSWORD,
        },
    )


@pytest.mark.parametrize(
    "role",
    ["patient", "caregiver"],
)
@pytest.mark.parametrize(
    "login_format",
    ["json", "form"],
)
def test_complete_authentication_lifecycle(
    client,
    role,
    login_format,
):
    test_client, _ = client

    # 1. Unified registration with automatic authentication.
    registration = test_client.post(
        "/auth/register",
        json={
            "name": "Acceptance Test User",
            "email": EMAIL,
            "password": PASSWORD,
            "role": role,
        },
    )

    assert registration.status_code == 201

    first = registration.json()

    assert first["token"] == first["access_token"]

    assert first["user"]["role"] == role

    user_id = first["user"]["id"]

    # 2. Unified profile access.
    profile = test_client.get(
        "/me",
        headers=authorization(
            first["access_token"]
        ),
    )

    assert profile.status_code == 200

    assert profile.json() == first["user"]

    # 3. Authenticate on another device.
    second_login = login(
        test_client,
        login_format,
    )

    assert second_login.status_code == 200

    second = second_login.json()

    assert second["session_id"] != first["session_id"]

    if login_format == "json":
        assert second["token"] == second["access_token"]

        assert second["user"]["id"] == user_id

    else:
        assert "user" not in second

    # 4. Verify legacy profile compatibility.
    legacy_profile = test_client.get(
        "/auth/me",
        headers=authorization(
            second["access_token"]
        ),
    )

    assert legacy_profile.status_code == 200

    assert legacy_profile.json()["id"] == user_id

    assert legacy_profile.json()["role"] == role

    # 5. Rotate the first device's refresh token.
    refreshed = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": first["refresh_token"],
        },
    )

    assert refreshed.status_code == 200

    rotated = refreshed.json()

    assert rotated["session_id"] == first["session_id"]

    assert (
        rotated["refresh_token"]
        != first["refresh_token"]
    )

    # 6. Logout the second device.
    logout = test_client.post(
        "/auth/logout",
        headers=authorization(
            second["access_token"]
        ),
        json={},
    )

    assert logout.status_code == 200

    assert logout.json() == {
        "signed_out": True,
    }

    # 7. Logged-out credentials must be unusable.
    rejected_profile = test_client.get(
        "/me",
        headers=authorization(
            second["access_token"]
        ),
    )

    assert rejected_profile.status_code == 401

    rejected_refresh = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": second["refresh_token"],
        },
    )

    assert rejected_refresh.status_code == 401

    # 8. The first device remains authenticated.
    first_profile = test_client.get(
        "/me",
        headers=authorization(
            rotated["access_token"]
        ),
    )

    assert first_profile.status_code == 200

    assert first_profile.json()["id"] == user_id

    # 9. Replaying an old refresh token revokes its session.
    replay = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": first["refresh_token"],
        },
    )

    assert replay.status_code == 401

    revoked_profile = test_client.get(
        "/me",
        headers=authorization(
            rotated["access_token"]
        ),
    )

    assert revoked_profile.status_code == 401

    # 10. A fresh login restores legitimate access.
    final_login = login(
        test_client,
        login_format,
    )

    assert final_login.status_code == 200

    final = final_login.json()

    assert final["session_id"] not in (
        first["session_id"],
        second["session_id"],
    )

    final_profile = test_client.get(
        "/me",
        headers=authorization(
            final["access_token"]
        ),
    )

    assert final_profile.status_code == 200

    assert final_profile.json()["id"] == user_id

    assert final_profile.json()["role"] == role