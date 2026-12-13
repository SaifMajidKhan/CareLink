from datetime import datetime, timedelta, timezone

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

from app.services import session_service

from app.services.session_service import (
    InvalidSessionError,
    RefreshTokenReplayError,
    as_utc,
    create_authenticated_session,
    get_active_session,
    rotate_refresh_token,
)

from tests.test_auth_models import auth_db
from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine


def find_token(db, raw_token):
    return db.scalar(
        select(AuthRefreshToken)
        .where(
            AuthRefreshToken.token_hash
            == hash_refresh_token(raw_token)
        )
        .execution_options(populate_existing=True)
    )


def session_tokens(db, session_id):
    return db.scalars(
        select(AuthRefreshToken)
        .where(
            AuthRefreshToken.session_id == session_id
        )
        .execution_options(populate_existing=True)
    ).all()


def test_refresh_rotation_returns_new_credentials(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    renewed = rotate_refresh_token(
        db, original.refresh_token
    )

    assert renewed.refresh_token != original.refresh_token
    assert renewed.session_id == original.session_id
    assert renewed.user_id == user_id

    claims = decode_access_token(
        renewed.access_token
    )

    assert claims.user_id == user_id
    assert claims.session_id == original.session_id


def test_rotation_consumes_original_token(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    rotate_refresh_token(
        db, original.refresh_token
    )

    token = find_token(
        db, original.refresh_token
    )

    assert token.consumed_at is not None


def test_rotation_stores_replacement_hash(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    renewed = rotate_refresh_token(
        db, original.refresh_token
    )

    replacement = find_token(
        db, renewed.refresh_token
    )

    assert replacement is not None
    assert replacement.consumed_at is None

    assert replacement.session_id == original.session_id

    assert (
        replacement.token_hash
        != renewed.refresh_token
    )


def test_rotation_preserves_session_expiration(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    renewed = rotate_refresh_token(
        db, original.refresh_token
    )

    replacement = find_token(
        db, renewed.refresh_token
    )

    assert renewed.expires_at == original.expires_at

    assert (
        as_utc(replacement.expires_at)
        == original.expires_at
    )


def test_multiple_sequential_rotations(auth_db):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db, user_id
    )

    session_id = credentials.session_id

    for _ in range(5):
        credentials = rotate_refresh_token(
            db, credentials.refresh_token
        )

        assert credentials.session_id == session_id

    tokens = session_tokens(db, session_id)

    assert len(tokens) == 6

    active = [
        token
        for token in tokens
        if token.consumed_at is None
    ]

    assert len(active) == 1

    assert active[0].token_hash == hash_refresh_token(
        credentials.refresh_token
    )


def test_reused_token_revokes_session(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    rotate_refresh_token(
        db, original.refresh_token
    )

    with pytest.raises(RefreshTokenReplayError):
        rotate_refresh_token(
            db, original.refresh_token
        )

    # Confirm revocation survives a later rollback.
    db.rollback()
    db.expire_all()

    session = db.get(
        AuthSession,
        original.session_id,
    )

    assert session.revoked_at is not None


def test_replay_invalidates_replacement_token(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    renewed = rotate_refresh_token(
        db, original.refresh_token
    )

    with pytest.raises(RefreshTokenReplayError):
        rotate_refresh_token(
            db, original.refresh_token
        )

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, renewed.refresh_token
        )


def test_replay_invalidates_access_session(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    renewed = rotate_refresh_token(
        db, original.refresh_token
    )

    with pytest.raises(RefreshTokenReplayError):
        rotate_refresh_token(
            db, original.refresh_token
        )

    claims = decode_access_token(
        renewed.access_token
    )

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            claims.session_id,
            claims.user_id,
        )


def test_replay_preserves_independent_session(auth_db):
    db, user_id = auth_db

    first = create_authenticated_session(
        db, user_id
    )

    second = create_authenticated_session(
        db, user_id
    )

    rotate_refresh_token(
        db, first.refresh_token
    )

    with pytest.raises(RefreshTokenReplayError):
        rotate_refresh_token(
            db, first.refresh_token
        )

    renewed = rotate_refresh_token(
        db, second.refresh_token
    )

    assert renewed.session_id == second.session_id

    assert get_active_session(
        db,
        second.session_id,
        user_id,
    ) is not None


def test_unknown_refresh_token_rejected(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, generate_refresh_token()
        )

    assert get_active_session(
        db,
        original.session_id,
        user_id,
    ) is not None


@pytest.mark.parametrize(
    "invalid_token",
    [
        None,
        "",
        "invalid-token",
        "a" * 10000,
    ],
)
def test_malformed_refresh_token_rejected(
    auth_db,
    invalid_token,
):
    db, _ = auth_db

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, invalid_token
        )


def test_expired_refresh_token_rejected(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    token = find_token(
        db, original.refresh_token
    )

    now = datetime.now(timezone.utc)

    token.created_at = now - timedelta(days=2)
    token.expires_at = now - timedelta(days=1)

    db.commit()

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, original.refresh_token
        )


def test_expired_session_cannot_rotate(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    session = db.get(
        AuthSession,
        original.session_id,
    )

    now = datetime.now(timezone.utc)

    session.created_at = now - timedelta(days=31)
    session.expires_at = now - timedelta(days=1)

    db.commit()

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, original.refresh_token
        )


def test_revoked_session_cannot_rotate(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    session = db.get(
        AuthSession,
        original.session_id,
    )

    session.revoked_at = datetime.now(timezone.utc)

    db.commit()

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, original.refresh_token
        )


def test_disabled_user_cannot_rotate(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    user = db.get(User, user_id)

    user.is_active = False

    db.commit()

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, original.refresh_token
        )


def test_deleted_user_cannot_rotate(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    user = db.get(User, user_id)

    db.delete(user)
    db.commit()
    db.expire_all()

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, original.refresh_token
        )


def test_access_token_cannot_be_used_for_refresh(auth_db):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db, original.access_token
        )


def test_signing_failure_rolls_back_rotation(
    auth_db,
    monkeypatch,
):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    def fail_signing(*args, **kwargs):
        raise RuntimeError("Simulated signing failure")

    with monkeypatch.context() as patch:
        patch.setattr(
            session_service,
            "create_access_token",
            fail_signing,
        )

        with pytest.raises(
            RuntimeError,
            match="Simulated signing failure",
        ):
            rotate_refresh_token(
                db, original.refresh_token
            )

    token = find_token(
        db, original.refresh_token
    )

    assert token.consumed_at is None

    assert len(
        session_tokens(db, original.session_id)
    ) == 1

    # The original token remains usable.
    renewed = rotate_refresh_token(
        db, original.refresh_token
    )

    assert renewed.session_id == original.session_id


def test_generation_failure_rolls_back_rotation(
    auth_db,
    monkeypatch,
):
    db, user_id = auth_db

    original = create_authenticated_session(
        db, user_id
    )

    def fail_generation():
        raise RuntimeError("Simulated generation failure")

    with monkeypatch.context() as patch:
        patch.setattr(
            session_service,
            "generate_refresh_token",
            fail_generation,
        )

        with pytest.raises(
            RuntimeError,
            match="Simulated generation failure",
        ):
            rotate_refresh_token(
                db, original.refresh_token
            )

    token = find_token(
        db, original.refresh_token
    )

    assert token.consumed_at is None

    assert len(
        session_tokens(db, original.session_id)
    ) == 1

    assert get_active_session(
        db,
        original.session_id,
        user_id,
    ) is not None

def test_rotated_jwt_respects_session_expiration(
    auth_db,
):
    import jwt

    db, user_id = auth_db

    original = create_authenticated_session(
        db,
        user_id,
    )

    session = db.get(
        AuthSession,
        original.session_id,
    )

    expiration = (
        datetime.now(timezone.utc)
        + timedelta(minutes=10)
    )

    session.expires_at = expiration

    token = find_token(
        db,
        original.refresh_token,
    )

    token.expires_at = expiration

    db.commit()

    renewed = rotate_refresh_token(
        db,
        original.refresh_token,
    )

    claims = decode_access_token(
        renewed.access_token
    )

    assert claims.session_id == original.session_id
    assert claims.user_id == user_id

    # Inspect expiration after verifying the JWT above.
    payload = jwt.decode(
        renewed.access_token,
        options={"verify_signature": False},
    )

    assert payload["exp"] == int(
        expiration.timestamp()
    )

    assert renewed.expires_at == expiration