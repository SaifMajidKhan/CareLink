from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select

from app.core.jwt_handler import (
    create_access_token,
    decode_access_token,
)

from app.core.refresh_tokens import hash_refresh_token

from app.models import (
    AuthRefreshToken,
    AuthSession,
)

from tests.test_registration import client
from tests.test_login import registered_user, login


def login_successfully(test_client):
    response = login(test_client)

    assert response.status_code == 200

    return response.json()


def auth_headers(token):
    return {
        "Authorization": f"Bearer {token}"
    }


def test_login_returns_session_credentials(
    registered_user,
):
    test_client, _, user_id = registered_user

    data = login_successfully(test_client)

    assert data["access_token"]
    assert data["refresh_token"]
    assert data["session_id"]
    assert data["session_expires_at"]
    assert data["token_type"] == "bearer"

    claims = decode_access_token(
        data["access_token"]
    )

    assert claims.user_id == UUID(user_id)

    assert claims.session_id == UUID(
        data["session_id"]
    )


def test_login_persists_session_and_refresh_hash(
    registered_user,
):
    test_client, test_session, user_id = registered_user

    data = login_successfully(test_client)

    with test_session() as db:
        session = db.get(
            AuthSession,
            UUID(data["session_id"]),
        )

        assert session is not None
        assert session.user_id == UUID(user_id)
        assert session.revoked_at is None

        token = db.scalar(
            select(AuthRefreshToken).where(
                AuthRefreshToken.session_id
                == session.id
            )
        )

        assert token is not None

        assert token.token_hash == hash_refresh_token(
            data["refresh_token"]
        )

        assert token.consumed_at is None


def test_invalid_login_does_not_create_session(
    registered_user,
):
    test_client, test_session, _ = registered_user

    response = login(
        test_client,
        "WrongPassword123!",
    )

    assert response.status_code == 401

    with test_session() as db:
        count = db.scalar(
            select(func.count())
            .select_from(AuthSession)
        )

        assert count == 0


def test_login_creates_independent_sessions(
    registered_user,
):
    test_client, _, _ = registered_user

    first = login_successfully(test_client)
    second = login_successfully(test_client)

    assert first["session_id"] != second["session_id"]

    assert (
        first["refresh_token"]
        != second["refresh_token"]
    )


def test_active_session_can_access_profile(
    registered_user,
):
    test_client, _, user_id = registered_user

    data = login_successfully(test_client)

    response = test_client.get(
        "/auth/me",
        headers=auth_headers(
            data["access_token"]
        ),
    )

    assert response.status_code == 200
    assert response.json()["id"] == user_id


def test_revoked_session_cannot_access_profile(
    registered_user,
):
    test_client, test_session, _ = registered_user

    data = login_successfully(test_client)

    with test_session() as db:
        session = db.get(
            AuthSession,
            UUID(data["session_id"]),
        )

        session.revoked_at = datetime.now(
            timezone.utc
        )

        db.commit()

    response = test_client.get(
        "/auth/me",
        headers=auth_headers(
            data["access_token"]
        ),
    )

    assert response.status_code == 401

    assert response.headers.get(
        "WWW-Authenticate"
    ) == "Bearer"


def test_expired_session_cannot_access_profile(
    registered_user,
):
    test_client, test_session, _ = registered_user

    data = login_successfully(test_client)

    with test_session() as db:
        session = db.get(
            AuthSession,
            UUID(data["session_id"]),
        )

        now = datetime.now(timezone.utc)

        session.created_at = now - timedelta(days=31)
        session.expires_at = now - timedelta(days=1)

        db.commit()

    response = test_client.get(
        "/auth/me",
        headers=auth_headers(
            data["access_token"]
        ),
    )

    assert response.status_code == 401


def test_signed_token_with_unknown_session_rejected(
    registered_user,
):
    test_client, _, user_id = registered_user

    token = create_access_token(
        UUID(user_id),
        uuid4(),
    )

    response = test_client.get(
        "/auth/me",
        headers=auth_headers(token),
    )

    assert response.status_code == 401


def test_session_bound_to_correct_user(
    registered_user,
):
    test_client, _, _ = registered_user

    data = login_successfully(test_client)

    registration = test_client.post(
        "/auth/register",
        json={
            "full_name": "Second Test Patient",
            "email": "second-session@example.com",
            "password": "SecurePassword123!",
        },
    )

    assert registration.status_code == 201

    second_user_id = UUID(
        registration.json()["id"]
    )

    token = create_access_token(
        second_user_id,
        UUID(data["session_id"]),
    )

    response = test_client.get(
        "/auth/me",
        headers=auth_headers(token),
    )

    assert response.status_code == 401


def test_revoking_one_session_preserves_other_session(
    registered_user,
):
    test_client, test_session, _ = registered_user

    first = login_successfully(test_client)
    second = login_successfully(test_client)

    with test_session() as db:
        session = db.get(
            AuthSession,
            UUID(first["session_id"]),
        )

        session.revoked_at = datetime.now(
            timezone.utc
        )

        db.commit()

    first_response = test_client.get(
        "/auth/me",
        headers=auth_headers(
            first["access_token"]
        ),
    )

    second_response = test_client.get(
        "/auth/me",
        headers=auth_headers(
            second["access_token"]
        ),
    )

    assert first_response.status_code == 401
    assert second_response.status_code == 200


def test_refresh_token_cannot_be_used_as_access_token(
    registered_user,
):
    test_client, _, _ = registered_user

    data = login_successfully(test_client)

    response = test_client.get(
        "/auth/me",
        headers=auth_headers(
            data["refresh_token"]
        ),
    )

    assert response.status_code == 401


def test_login_response_disables_caching(
    registered_user,
):
    test_client, _, _ = registered_user

    response = login(test_client)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"


def test_revoked_session_cannot_access_medications(
    registered_user,
):
    test_client, test_session, _ = registered_user

    data = login_successfully(test_client)

    with test_session() as db:
        session = db.get(
            AuthSession,
            UUID(data["session_id"]),
        )

        session.revoked_at = datetime.now(
            timezone.utc
        )

        db.commit()

    response = test_client.get(
        "/medications",
        headers=auth_headers(
            data["access_token"]
        ),
    )

    assert response.status_code == 401