from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from sqlalchemy import select

from app.core.jwt_handler import decode_access_token

from app.core.refresh_tokens import (
    generate_refresh_token,
    hash_refresh_token,
)

from app.models import (
    AuthRefreshToken,
    AuthSession,
    User,
)

from tests.test_registration import client
from tests.test_login import registered_user, login


def login_successfully(test_client):
    response = login(test_client)

    assert response.status_code == 200

    return response.json()


def refresh(test_client, raw_token):
    return test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": raw_token,
        },
    )


def auth_headers(token):
    return {
        "Authorization": f"Bearer {token}",
    }


def test_refresh_returns_new_credentials(registered_user):
    test_client, _, user_id = registered_user

    original = login_successfully(test_client)

    response = refresh(
        test_client,
        original["refresh_token"],
    )

    assert response.status_code == 200

    renewed = response.json()

    assert renewed["access_token"]
    assert renewed["token_type"] == "bearer"

    assert (
        renewed["refresh_token"]
        != original["refresh_token"]
    )

    assert renewed["session_id"] == original["session_id"]

    assert (
        renewed["session_expires_at"]
        == original["session_expires_at"]
    )

    claims = decode_access_token(
        renewed["access_token"]
    )

    assert claims.user_id == UUID(user_id)

    assert claims.session_id == UUID(
        original["session_id"]
    )


def test_refresh_does_not_require_access_token(
    registered_user,
):
    test_client, _, _ = registered_user

    original = login_successfully(test_client)

    response = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": original["refresh_token"],
        },
        headers={
            "Authorization": "Bearer invalid-access-token",
        },
    )

    assert response.status_code == 200


def test_refreshed_access_token_can_access_profile(
    registered_user,
):
    test_client, _, user_id = registered_user

    original = login_successfully(test_client)

    renewed = refresh(
        test_client,
        original["refresh_token"],
    ).json()

    response = test_client.get(
        "/auth/me",
        headers=auth_headers(
            renewed["access_token"]
        ),
    )

    assert response.status_code == 200
    assert response.json()["id"] == user_id


def test_refresh_persists_rotation(registered_user):
    test_client, test_session, _ = registered_user

    original = login_successfully(test_client)

    response = refresh(
        test_client,
        original["refresh_token"],
    )

    assert response.status_code == 200

    renewed = response.json()

    with test_session() as db:
        old_token = db.scalar(
            select(AuthRefreshToken).where(
                AuthRefreshToken.token_hash
                == hash_refresh_token(
                    original["refresh_token"]
                )
            )
        )

        new_token = db.scalar(
            select(AuthRefreshToken).where(
                AuthRefreshToken.token_hash
                == hash_refresh_token(
                    renewed["refresh_token"]
                )
            )
        )

        assert old_token is not None
        assert new_token is not None

        assert old_token.consumed_at is not None
        assert new_token.consumed_at is None

        assert old_token.session_id == new_token.session_id


def test_replayed_refresh_token_rejected(registered_user):
    test_client, test_session, _ = registered_user

    original = login_successfully(test_client)

    first = refresh(
        test_client,
        original["refresh_token"],
    )

    assert first.status_code == 200

    replay = refresh(
        test_client,
        original["refresh_token"],
    )

    assert replay.status_code == 401

    assert replay.json()["detail"] == (
        "Invalid or expired refresh token"
    )

    with test_session() as db:
        session = db.get(
            AuthSession,
            UUID(original["session_id"]),
        )

        assert session.revoked_at is not None


def test_replay_invalidates_new_credentials(registered_user):
    test_client, _, _ = registered_user

    original = login_successfully(test_client)

    response = refresh(
        test_client,
        original["refresh_token"],
    )

    assert response.status_code == 200

    renewed = response.json()

    replay = refresh(
        test_client,
        original["refresh_token"],
    )

    assert replay.status_code == 401

    access_response = test_client.get(
        "/auth/me",
        headers=auth_headers(
            renewed["access_token"]
        ),
    )

    refresh_response = refresh(
        test_client,
        renewed["refresh_token"],
    )

    assert access_response.status_code == 401
    assert refresh_response.status_code == 401


def test_replay_preserves_other_device_session(
    registered_user,
):
    test_client, _, _ = registered_user

    first = login_successfully(test_client)
    second = login_successfully(test_client)

    assert refresh(
        test_client,
        first["refresh_token"],
    ).status_code == 200

    assert refresh(
        test_client,
        first["refresh_token"],
    ).status_code == 401

    response = refresh(
        test_client,
        second["refresh_token"],
    )

    assert response.status_code == 200

    assert response.json()["session_id"] == (
        second["session_id"]
    )


def test_unknown_refresh_token_rejected(registered_user):
    test_client, _, _ = registered_user

    response = refresh(
        test_client,
        generate_refresh_token(),
    )

    assert response.status_code == 401

    assert response.json()["detail"] == (
        "Invalid or expired refresh token"
    )

    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_invalid_refresh_token_characters_rejected(
    registered_user,
):
    test_client, _, _ = registered_user

    response = refresh(
        test_client,
        "!" * 43,
    )

    assert response.status_code == 401


def test_expired_session_cannot_refresh(registered_user):
    test_client, test_session, _ = registered_user

    original = login_successfully(test_client)

    with test_session() as db:
        session = db.get(
            AuthSession,
            UUID(original["session_id"]),
        )

        now = datetime.now(timezone.utc)

        session.created_at = now - timedelta(days=31)
        session.expires_at = now - timedelta(days=1)

        db.commit()

    response = refresh(
        test_client,
        original["refresh_token"],
    )

    assert response.status_code == 401


def test_revoked_session_cannot_refresh(registered_user):
    test_client, test_session, _ = registered_user

    original = login_successfully(test_client)

    with test_session() as db:
        session = db.get(
            AuthSession,
            UUID(original["session_id"]),
        )

        session.revoked_at = datetime.now(timezone.utc)

        db.commit()

    response = refresh(
        test_client,
        original["refresh_token"],
    )

    assert response.status_code == 401


def test_disabled_account_cannot_refresh(registered_user):
    test_client, test_session, user_id = registered_user

    original = login_successfully(test_client)

    with test_session() as db:
        user = db.get(User, UUID(user_id))
        user.is_active = False

        db.commit()

    response = refresh(
        test_client,
        original["refresh_token"],
    )

    assert response.status_code == 401


def test_deleted_account_cannot_refresh(registered_user):
    test_client, test_session, user_id = registered_user

    original = login_successfully(test_client)

    with test_session() as db:
        user = db.get(User, UUID(user_id))

        db.delete(user)
        db.commit()

    response = refresh(
        test_client,
        original["refresh_token"],
    )

    assert response.status_code == 401


def test_refresh_response_disables_caching(registered_user):
    test_client, _, _ = registered_user

    original = login_successfully(test_client)

    response = refresh(
        test_client,
        original["refresh_token"],
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"


def test_failed_refresh_disables_caching(registered_user):
    test_client, _, _ = registered_user

    response = refresh(
        test_client,
        generate_refresh_token(),
    )

    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"refresh_token": None},
        {"refresh_token": 123},
        {"refresh_token": ""},
        {"refresh_token": "a" * 42},
        {"refresh_token": "a" * 44},
        {"refresh_token": "a" * 10000},
        {"refresh_token": []},
        {"refresh_token": {}},
        {
            "refresh_token": "a" * 43,
            "unexpected_field": "unexpected-value",
        },
    ],
)
def test_invalid_refresh_request_rejected(client, payload):
    test_client, _ = client

    response = test_client.post(
        "/auth/refresh",
        json=payload,
    )

    assert response.status_code == 422


def test_validation_error_does_not_expose_refresh_token(
    client,
):
    test_client, _ = client

    sensitive_token = "SECRET_REFRESH_TOKEN_DO_NOT_EXPOSE"

    response = refresh(
        test_client,
        sensitive_token,
    )

    assert response.status_code == 422

    assert sensitive_token not in response.text

    for error in response.json()["detail"]:
        assert set(error.keys()) == {
            "loc",
            "msg",
            "type",
        }


def test_unknown_field_does_not_expose_credentials(client):
    test_client, _ = client

    sensitive_value = "SECRET_UNEXPECTED_VALUE"

    response = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": generate_refresh_token(),
            sensitive_value: sensitive_value,
        },
    )

    assert response.status_code == 422
    assert sensitive_value not in response.text


def test_refresh_rejects_access_token_as_refresh_token(
    registered_user,
):
    test_client, _, _ = registered_user

    original = login_successfully(test_client)

    response = refresh(
        test_client,
        original["access_token"],
    )

    assert response.status_code == 422
    assert original["access_token"] not in response.text

@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"refresh_token": None},
        {"refresh_token": "short-token"},
    ],
)
def test_refresh_validation_disables_caching(
    client,
    payload,
):
    test_client, _ = client

    response = test_client.post(
        "/auth/refresh",
        json=payload,
    )

    assert response.status_code == 422
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"


def test_refresh_validation_preserves_safe_field_name(
    client,
):
    test_client, _ = client

    sensitive_token = "PRIVATE_REFRESH_TOKEN_MARKER"

    response = refresh(
        test_client,
        sensitive_token,
    )

    assert response.status_code == 422
    assert sensitive_token not in response.text

    assert any(
        error["loc"] == ["body", "refresh_token"]
        for error in response.json()["detail"]
    )