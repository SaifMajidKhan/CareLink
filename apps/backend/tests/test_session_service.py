from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from sqlalchemy import func, select

from app.core.refresh_tokens import hash_refresh_token
from app.core.jwt_handler import decode_access_token

from app.services.session_service import (
    create_authenticated_session,
)

from app.models import (
    AuthRefreshToken,
    AuthSession,
    User,
)

from app.services import session_service

from app.services.session_service import (
    InvalidSessionError,
    as_utc,
    create_auth_session,
    get_active_session,
)

from tests.test_auth_models import auth_db
from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine


def count_sessions(db, user_id):
    return db.scalar(
        select(func.count())
        .select_from(AuthSession)
        .where(AuthSession.user_id == user_id)
    )


def test_create_auth_session(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    session = db.get(
        AuthSession,
        credentials.session_id,
    )

    assert session is not None
    assert session.user_id == user_id
    assert session.revoked_at is None
    assert credentials.user_id == user_id


def test_session_lifetime_is_thirty_days(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    session = db.get(
        AuthSession,
        credentials.session_id,
    )

    lifetime = (
        as_utc(session.expires_at)
        - as_utc(session.created_at)
    )

    assert lifetime == timedelta(days=30)


def test_initial_refresh_token_is_stored(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    token = db.scalar(
        select(AuthRefreshToken).where(
            AuthRefreshToken.session_id
            == credentials.session_id
        )
    )

    assert token is not None
    assert token.consumed_at is None

    assert token.token_hash == hash_refresh_token(
        credentials.refresh_token
    )

    assert token.token_hash != credentials.refresh_token


def test_refresh_token_expiration_matches_session(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    token = db.scalar(
        select(AuthRefreshToken).where(
            AuthRefreshToken.session_id
            == credentials.session_id
        )
    )

    assert as_utc(token.expires_at) == credentials.expires_at


def test_credentials_repr_hides_refresh_token(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    assert credentials.refresh_token not in repr(credentials)


def test_multiple_independent_sessions(auth_db):
    db, user_id = auth_db

    first = create_auth_session(db, user_id)
    second = create_auth_session(db, user_id)

    assert first.session_id != second.session_id
    assert first.refresh_token != second.refresh_token

    assert count_sessions(db, user_id) == 2


def test_missing_user_cannot_create_session(auth_db):
    db, _ = auth_db

    with pytest.raises(InvalidSessionError):
        create_auth_session(db, uuid4())


def test_disabled_user_cannot_create_session(auth_db):
    db, user_id = auth_db

    user = db.get(User, user_id)
    user.is_active = False

    db.commit()

    with pytest.raises(InvalidSessionError):
        create_auth_session(db, user_id)

    assert count_sessions(db, user_id) == 0


def test_active_session_can_be_retrieved(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    session = get_active_session(
        db,
        credentials.session_id,
        user_id,
    )

    assert session.id == credentials.session_id


def test_unknown_session_rejected(auth_db):
    db, user_id = auth_db

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            uuid4(),
            user_id,
        )


def test_session_cannot_be_used_by_another_user(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            credentials.session_id,
            uuid4(),
        )


def test_revoked_session_rejected(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    session = db.get(
        AuthSession,
        credentials.session_id,
    )

    session.revoked_at = datetime.now(timezone.utc)

    db.commit()

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            credentials.session_id,
            user_id,
        )


def test_expired_session_rejected(auth_db):
    db, user_id = auth_db

    now = datetime.now(timezone.utc)

    session = AuthSession(
        user_id=user_id,
        created_at=now - timedelta(days=31),
        expires_at=now - timedelta(days=1),
    )

    db.add(session)
    db.commit()
    db.refresh(session)

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            session.id,
            user_id,
        )


def test_disabled_account_session_rejected(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    user = db.get(User, user_id)
    user.is_active = False

    db.commit()

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            credentials.session_id,
            user_id,
        )


def test_deleted_account_session_rejected(auth_db):
    db, user_id = auth_db

    credentials = create_auth_session(db, user_id)

    user = db.get(User, user_id)

    db.delete(user)
    db.commit()
    db.expire_all()

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            credentials.session_id,
            user_id,
        )


def test_failed_token_creation_rolls_back_session(
    auth_db,
    monkeypatch,
):
    db, user_id = auth_db

    def fail_hashing(token):
        raise RuntimeError("Simulated token failure")

    monkeypatch.setattr(
        session_service,
        "hash_refresh_token",
        fail_hashing,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated token failure",
    ):
        create_auth_session(db, user_id)

    assert count_sessions(db, user_id) == 0

def test_authenticated_session_returns_valid_jwt(auth_db):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    claims = decode_access_token(
        credentials.access_token
    )

    assert claims.user_id == user_id
    assert claims.session_id == credentials.session_id

    session = get_active_session(
        db,
        credentials.session_id,
        user_id,
    )

    assert session.id == credentials.session_id


def test_authenticated_credentials_repr_hides_tokens(
    auth_db,
):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    representation = repr(credentials)

    assert credentials.access_token not in representation
    assert credentials.refresh_token not in representation


def test_jwt_signing_failure_rolls_back_authentication(
    auth_db,
    monkeypatch,
):
    db, user_id = auth_db

    def fail_signing(*args, **kwargs):
        raise RuntimeError("Simulated JWT signing failure")

    monkeypatch.setattr(
        session_service,
        "create_access_token",
        fail_signing,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated JWT signing failure",
    ):
        create_authenticated_session(
            db,
            user_id,
        )

    assert count_sessions(db, user_id) == 0

    token_count = db.scalar(
        select(func.count())
        .select_from(AuthRefreshToken)
    )

    assert token_count == 0


def test_authenticated_session_persists_refresh_hash(
    auth_db,
):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    token = db.scalar(
        select(AuthRefreshToken).where(
            AuthRefreshToken.session_id
            == credentials.session_id
        )
    )

    assert token is not None

    assert token.token_hash == hash_refresh_token(
        credentials.refresh_token
    )

    assert token.consumed_at is None

    assert (
        as_utc(token.expires_at)
        == credentials.expires_at
    )