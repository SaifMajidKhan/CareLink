
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from sqlalchemy import select

from app.models import (
    AuthRefreshToken,
    AuthSession,
    User,
    UserRole,
)

from app.core.refresh_tokens import hash_refresh_token

from app.services.session_service import (
    InvalidSessionError,
    as_utc,
    create_authenticated_session,
    get_active_session,
    revoke_auth_session,
    rotate_refresh_token,
)

from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine
from tests.test_auth_models import auth_db


def create_second_user(db):
    user = User(
        full_name="Second Revocation Test User",
        email=f"revocation-{uuid4().hex}@example.com",
        password_hash="test-only-placeholder",
        role=UserRole.PATIENT,
        is_active=True,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user.id


def get_session(db, session_id):
    return db.get(
        AuthSession,
        session_id,
        populate_existing=True,
    )


def get_tokens(db, session_id):
    return db.scalars(
        select(AuthRefreshToken)
        .where(
            AuthRefreshToken.session_id == session_id
        )
        .execution_options(populate_existing=True)
    ).all()


# ==========================================
# Basic session revocation
# ==========================================


def test_active_session_can_be_revoked(auth_db):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    result = revoke_auth_session(
        db,
        credentials.session_id,
        user_id,
    )

    assert result is True

    session = get_session(
        db,
        credentials.session_id,
    )

    assert session.revoked_at is not None


def test_revocation_timestamp_is_valid(auth_db):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    before = datetime.now(timezone.utc)

    revoke_auth_session(
        db,
        credentials.session_id,
        user_id,
    )

    after = datetime.now(timezone.utc)

    session = get_session(
        db,
        credentials.session_id,
    )

    revoked_at = as_utc(session.revoked_at)

    assert before <= revoked_at <= after

    assert revoked_at >= as_utc(
        session.created_at
    )


def test_repeated_revocation_preserves_timestamp(
    auth_db,
):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    assert revoke_auth_session(
        db,
        credentials.session_id,
        user_id,
    ) is True

    original_timestamp = get_session(
        db,
        credentials.session_id,
    ).revoked_at

    assert revoke_auth_session(
        db,
        credentials.session_id,
        user_id,
    ) is False

    session = get_session(
        db,
        credentials.session_id,
    )

    assert session.revoked_at == original_timestamp


# ==========================================
# Credential invalidation
# ==========================================


def test_revoked_session_is_no_longer_active(
    auth_db,
):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    revoke_auth_session(
        db,
        credentials.session_id,
        user_id,
    )

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            credentials.session_id,
            user_id,
        )


def test_revoked_session_cannot_refresh(auth_db):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    revoke_auth_session(
        db,
        credentials.session_id,
        user_id,
    )

    with pytest.raises(InvalidSessionError):
        rotate_refresh_token(
            db,
            credentials.refresh_token,
        )


def test_revocation_invalidates_rotated_credentials(
    auth_db,
):
    db, user_id = auth_db

    original = create_authenticated_session(
        db,
        user_id,
    )

    renewed = rotate_refresh_token(
        db,
        original.refresh_token,
    )

    revoke_auth_session(
        db,
        original.session_id,
        user_id,
    )

    for credentials in (original, renewed):
        with pytest.raises(InvalidSessionError):
            rotate_refresh_token(
                db,
                credentials.refresh_token,
            )

        with pytest.raises(InvalidSessionError):
            get_active_session(
                db,
                credentials.session_id,
                user_id,
            )


def test_revocation_preserves_refresh_token_history(
    auth_db,
):
    db, user_id = auth_db

    original = create_authenticated_session(
        db,
        user_id,
    )

    renewed = rotate_refresh_token(
        db,
        original.refresh_token,
    )

    revoke_auth_session(
        db,
        original.session_id,
        user_id,
    )

    tokens = get_tokens(
        db,
        original.session_id,
    )

    assert len(tokens) == 2

    tokens_by_hash = {
        token.token_hash: token
        for token in tokens
    }

    old_token = tokens_by_hash[
        hash_refresh_token(
            original.refresh_token
        )
    ]

    new_token = tokens_by_hash[
        hash_refresh_token(
            renewed.refresh_token
        )
    ]

    assert old_token.consumed_at is not None
    assert new_token.consumed_at is None


# ==========================================
# Session isolation
# ==========================================


def test_revocation_preserves_other_device_session(
    auth_db,
):
    db, user_id = auth_db

    first = create_authenticated_session(
        db,
        user_id,
    )

    second = create_authenticated_session(
        db,
        user_id,
    )

    revoke_auth_session(
        db,
        first.session_id,
        user_id,
    )

    assert get_active_session(
        db,
        second.session_id,
        user_id,
    ) is not None

    renewed = rotate_refresh_token(
        db,
        second.refresh_token,
    )

    assert renewed.session_id == second.session_id

    assert get_session(
        db,
        second.session_id,
    ).revoked_at is None


def test_revocation_preserves_other_user_session(
    auth_db,
):
    db, user_id = auth_db

    other_user_id = create_second_user(db)

    first = create_authenticated_session(
        db,
        user_id,
    )

    second = create_authenticated_session(
        db,
        other_user_id,
    )

    revoke_auth_session(
        db,
        first.session_id,
        user_id,
    )

    assert get_active_session(
        db,
        second.session_id,
        other_user_id,
    ) is not None


def test_user_can_create_new_session_after_logout(
    auth_db,
):
    db, user_id = auth_db

    original = create_authenticated_session(
        db,
        user_id,
    )

    revoke_auth_session(
        db,
        original.session_id,
        user_id,
    )

    new_credentials = create_authenticated_session(
        db,
        user_id,
    )

    assert (
        new_credentials.session_id
        != original.session_id
    )

    assert get_active_session(
        db,
        new_credentials.session_id,
        user_id,
    ) is not None

    with pytest.raises(InvalidSessionError):
        get_active_session(
            db,
            original.session_id,
            user_id,
        )


# ==========================================
# Invalid revocation requests
# ==========================================


def test_unknown_session_cannot_be_revoked(auth_db):
    db, user_id = auth_db

    with pytest.raises(InvalidSessionError):
        revoke_auth_session(
            db,
            uuid4(),
            user_id,
        )


def test_unknown_user_cannot_revoke_session(auth_db):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    with pytest.raises(InvalidSessionError):
        revoke_auth_session(
            db,
            credentials.session_id,
            uuid4(),
        )

    assert get_session(
        db,
        credentials.session_id,
    ).revoked_at is None


def test_wrong_owner_cannot_revoke_session(auth_db):
    db, user_id = auth_db

    other_user_id = create_second_user(db)

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    with pytest.raises(InvalidSessionError):
        revoke_auth_session(
            db,
            credentials.session_id,
            other_user_id,
        )

    assert get_session(
        db,
        credentials.session_id,
    ).revoked_at is None


def test_disabled_user_cannot_revoke_session(auth_db):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    user = db.get(User, user_id)
    user.is_active = False

    db.commit()

    with pytest.raises(InvalidSessionError):
        revoke_auth_session(
            db,
            credentials.session_id,
            user_id,
        )

    assert get_session(
        db,
        credentials.session_id,
    ).revoked_at is None


def test_expired_session_cannot_be_revoked(auth_db):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    session = get_session(
        db,
        credentials.session_id,
    )

    now = datetime.now(timezone.utc)

    session.created_at = now - timedelta(days=31)
    session.expires_at = now - timedelta(days=1)

    db.commit()

    with pytest.raises(InvalidSessionError):
        revoke_auth_session(
            db,
            credentials.session_id,
            user_id,
        )

    assert get_session(
        db,
        credentials.session_id,
    ).revoked_at is None


# ==========================================
# Transaction safety
# ==========================================


def test_revocation_uses_single_commit(
    auth_db,
    monkeypatch,
):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    original_commit = db.commit
    commits = []

    def tracked_commit():
        commits.append(True)
        return original_commit()

    monkeypatch.setattr(
        db,
        "commit",
        tracked_commit,
    )

    result = revoke_auth_session(
        db,
        credentials.session_id,
        user_id,
    )

    assert result is True
    assert len(commits) == 1


def test_revocation_rolls_back_on_commit_failure(
    auth_db,
    monkeypatch,
):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    original_commit = db.commit

    def failing_commit():
        # Force the update into the database transaction
        # before simulating a failure.
        db.flush()

        raise RuntimeError(
            "Simulated revocation commit failure"
        )

    monkeypatch.setattr(
        db,
        "commit",
        failing_commit,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated revocation commit failure",
    ):
        revoke_auth_session(
            db,
            credentials.session_id,
            user_id,
        )

    monkeypatch.setattr(
        db,
        "commit",
        original_commit,
    )

    session = get_session(
        db,
        credentials.session_id,
    )

    assert session.revoked_at is None

    assert get_active_session(
        db,
        credentials.session_id,
        user_id,
    ) is not None


def test_revocation_can_be_retried_after_failure(
    auth_db,
    monkeypatch,
):
    db, user_id = auth_db

    credentials = create_authenticated_session(
        db,
        user_id,
    )

    original_commit = db.commit

    def failing_commit():
        db.flush()
        raise RuntimeError("Simulated failure")

    monkeypatch.setattr(
        db,
        "commit",
        failing_commit,
    )

    with pytest.raises(RuntimeError):
        revoke_auth_session(
            db,
            credentials.session_id,
            user_id,
        )

    monkeypatch.setattr(
        db,
        "commit",
        original_commit,
    )

    assert revoke_auth_session(
        db,
        credentials.session_id,
        user_id,
    ) is True

    assert get_session(
        db,
        credentials.session_id,
    ).revoked_at is not None
