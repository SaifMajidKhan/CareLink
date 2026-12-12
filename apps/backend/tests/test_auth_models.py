from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AuthSession,
    SocialIdentity,
    User,
    UserRole,
)
from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine


def create_auth_test_user(db):
    user = User(
        full_name="Authentication Test User",
        email=f"auth-model-{uuid4().hex}@example.com",
        password_hash="test-only-placeholder",
        role=UserRole.PATIENT,
        is_active=True,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user.id


@pytest.fixture(
    params=[
        pytest.param(
            "sqlite",
            id="sqlite",
        ),
        pytest.param(
            "postgresql",
            marks=pytest.mark.postgresql,
            id="postgresql",
        ),
    ]
)
def auth_db(request):
    if request.param == "sqlite":
        _, TestSession = request.getfixturevalue("client")

        with TestSession() as db:
            user_id = create_auth_test_user(db)

            yield db, user_id

        return

    engine = request.getfixturevalue("pg_engine")

    with engine.connect() as connection:
        transaction = connection.begin()

        try:
            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as db:
                user_id = create_auth_test_user(db)

                yield db, user_id

        finally:
            if transaction.is_active:
                transaction.rollback()


def make_session(user_id, **overrides):
    now = datetime.now(timezone.utc)

    values = {
        "user_id": user_id,
        "created_at": now,
        "expires_at": now + timedelta(days=30),
        "revoked_at": None,
    }

    values.update(overrides)

    return AuthSession(**values)


def make_identity(user_id, **overrides):
    values = {
        "user_id": user_id,
        "provider": "google",
        "provider_subject": "test-google-subject",
    }

    values.update(overrides)

    return SocialIdentity(**values)


# ==========================================
# Authentication session tests
# ==========================================


def test_auth_session_can_be_created(auth_db):
    db, user_id = auth_db

    session = make_session(user_id)

    db.add(session)
    db.commit()
    db.refresh(session)

    assert session.id is not None
    assert session.user_id == user_id
    assert session.revoked_at is None


def test_user_can_have_multiple_sessions(auth_db):
    db, user_id = auth_db

    first = make_session(user_id)
    second = make_session(user_id)

    db.add_all([first, second])
    db.commit()

    assert first.id != second.id


def test_auth_session_requires_existing_user(auth_db):
    db, _ = auth_db

    db.add(make_session(uuid4()))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


@pytest.mark.parametrize("offset", [0, -1])
def test_auth_session_rejects_invalid_expiration(
    auth_db,
    offset,
):
    db, user_id = auth_db

    now = datetime.now(timezone.utc)

    db.add(
        make_session(
            user_id,
            created_at=now,
            expires_at=now + timedelta(seconds=offset),
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_auth_session_can_be_revoked(auth_db):
    db, user_id = auth_db

    session = make_session(user_id)

    db.add(session)
    db.commit()

    session.revoked_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(session)

    assert session.revoked_at is not None


def test_auth_session_rejects_early_revocation(auth_db):
    db, user_id = auth_db

    now = datetime.now(timezone.utc)

    db.add(
        make_session(
            user_id,
            created_at=now,
            revoked_at=now - timedelta(seconds=1),
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


# ==========================================
# Social identity tests
# ==========================================


@pytest.mark.parametrize(
    "provider",
    ["google", "facebook"],
)
def test_social_identity_can_be_created(
    auth_db,
    provider,
):
    db, user_id = auth_db

    identity = make_identity(
        user_id,
        provider=provider,
    )

    db.add(identity)
    db.commit()
    db.refresh(identity)

    assert identity.id is not None
    assert identity.user_id == user_id
    assert identity.provider == provider


def test_social_identity_requires_existing_user(auth_db):
    db, _ = auth_db

    db.add(make_identity(uuid4()))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


@pytest.mark.parametrize(
    "provider",
    ["unknown", "github", ""],
)
def test_social_identity_rejects_invalid_provider(
    auth_db,
    provider,
):
    db, user_id = auth_db

    db.add(
        make_identity(
            user_id,
            provider=provider,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


@pytest.mark.parametrize("subject", ["", "   "])
def test_social_identity_rejects_empty_subject(
    auth_db,
    subject,
):
    db, user_id = auth_db

    db.add(
        make_identity(
            user_id,
            provider_subject=subject,
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_duplicate_social_identity_is_rejected(auth_db):
    db, user_id = auth_db

    db.add(make_identity(user_id))
    db.commit()

    db.add(make_identity(user_id))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_identity_cannot_belong_to_two_users(auth_db):
    db, user_id = auth_db

    second_user = User(
        full_name="Second Test User",
        email=f"second-auth-model-{uuid4().hex}@example.com",
        password_hash="test-only-placeholder",
        role=UserRole.PATIENT,
        is_active=True,
    )

    db.add(second_user)
    db.commit()

    db.add(make_identity(user_id))
    db.commit()

    db.add(make_identity(second_user.id))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_same_subject_allowed_for_different_providers(
    auth_db,
):
    db, user_id = auth_db

    google = make_identity(
        user_id,
        provider="google",
    )

    facebook = make_identity(
        user_id,
        provider="facebook",
    )

    db.add_all([google, facebook])
    db.commit()

    assert google.id != facebook.id


# ==========================================
# Account deletion integrity
# ==========================================


def test_user_deletion_cascades_authentication_records(
    auth_db,
):
    db, user_id = auth_db

    db.add(make_session(user_id))
    db.add(make_identity(user_id))
    db.commit()

    user = db.get(User, user_id)

    db.delete(user)
    db.commit()

    sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user_id
        )
    ).all()

    identities = db.scalars(
        select(SocialIdentity).where(
            SocialIdentity.user_id == user_id
        )
    ).all()

    assert sessions == []
    assert identities == []