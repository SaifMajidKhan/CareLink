from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

import pytest

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import AuthRefreshToken, AuthSession
from tests.test_auth_models import auth_db
from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine


def make_hash():
    return sha256(uuid4().bytes).hexdigest()


def make_auth_session(db, user_id):
    now = datetime.now(timezone.utc)

    session = AuthSession(
        user_id=user_id,
        created_at=now,
        expires_at=now + timedelta(days=30),
    )

    db.add(session)
    db.commit()
    db.refresh(session)

    return session


def make_refresh_token(session_id, **overrides):
    now = datetime.now(timezone.utc)

    values = {
        "session_id": session_id,
        "token_hash": make_hash(),
        "created_at": now,
        "expires_at": now + timedelta(days=7),
        "consumed_at": None,
    }

    values.update(overrides)

    return AuthRefreshToken(**values)


def test_refresh_token_can_be_created(auth_db):
    db, user_id = auth_db

    session = make_auth_session(db, user_id)

    token = make_refresh_token(session.id)

    db.add(token)
    db.commit()
    db.refresh(token)

    assert token.id is not None
    assert token.session_id == session.id
    assert len(token.token_hash) == 64
    assert token.consumed_at is None


def test_session_can_have_multiple_refresh_tokens(auth_db):
    db, user_id = auth_db

    session = make_auth_session(db, user_id)

    first = make_refresh_token(session.id)
    second = make_refresh_token(session.id)

    db.add_all([first, second])
    db.commit()

    tokens = db.scalars(
        select(AuthRefreshToken).where(
            AuthRefreshToken.session_id == session.id
        )
    ).all()

    assert len(tokens) == 2
    assert first.token_hash != second.token_hash


def test_duplicate_refresh_token_hash_rejected(auth_db):
    db, user_id = auth_db

    session = make_auth_session(db, user_id)

    first = make_refresh_token(session.id)

    db.add(first)
    db.commit()

    duplicate = make_refresh_token(
        session.id,
        token_hash=first.token_hash,
    )

    db.add(duplicate)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_refresh_token_requires_existing_session(auth_db):
    db, _ = auth_db

    token = make_refresh_token(uuid4())

    db.add(token)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "",
        "a" * 32,
        "a" * 63,
    ],
)
def test_invalid_refresh_token_hash_length_rejected(
    auth_db,
    invalid_hash,
):
    db, user_id = auth_db

    session = make_auth_session(db, user_id)

    token = make_refresh_token(
        session.id,
        token_hash=invalid_hash,
    )

    db.add(token)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


@pytest.mark.parametrize(
    "offset_seconds",
    [0, -1],
)
def test_invalid_refresh_token_expiration_rejected(
    auth_db,
    offset_seconds,
):
    db, user_id = auth_db

    session = make_auth_session(db, user_id)

    now = datetime.now(timezone.utc)

    token = make_refresh_token(
        session.id,
        created_at=now,
        expires_at=now + timedelta(
            seconds=offset_seconds
        ),
    )

    db.add(token)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_refresh_token_can_be_consumed(auth_db):
    db, user_id = auth_db

    session = make_auth_session(db, user_id)

    token = make_refresh_token(session.id)

    db.add(token)
    db.commit()

    token.consumed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(token)

    assert token.consumed_at is not None


def test_refresh_token_cannot_be_consumed_before_creation(
    auth_db,
):
    db, user_id = auth_db

    session = make_auth_session(db, user_id)

    now = datetime.now(timezone.utc)

    token = make_refresh_token(
        session.id,
        created_at=now,
        consumed_at=now - timedelta(seconds=1),
    )

    db.add(token)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_deleting_session_cascades_to_refresh_tokens(auth_db):
    db, user_id = auth_db

    session = make_auth_session(db, user_id)

    first = make_refresh_token(session.id)
    second = make_refresh_token(session.id)

    db.add_all([first, second])
    db.commit()

    session_id = session.id

    db.delete(session)
    db.commit()
    db.expire_all()

    remaining = db.scalars(
        select(AuthRefreshToken).where(
            AuthRefreshToken.session_id == session_id
        )
    ).all()

    assert remaining == []