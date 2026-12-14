
from dataclasses import replace
from uuid import uuid4

import pytest

from sqlalchemy import func, select

from app.core.security import (
    SOCIAL_ONLY_PASSWORD_HASH,
    hash_password,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
    VerifiedSocialIdentity,
)

from app.models import (
    AuthRefreshToken,
    AuthSession,
    SocialIdentity,
    User,
    UserRole,
)

from app.services.auth_service import (
    authenticate_user,
)

from app.services.session_service import (
    get_active_session,
    rotate_refresh_token,
)

from app.services import social_auth_service

from app.services.social_auth_service import (
    SocialAccountConflictError,
    authenticate_social_identity,
)

from tests.test_registration import client

from tests.test_postgresql_integration import (
    pg_engine,
)

from tests.test_auth_models import auth_db


@pytest.fixture(
    params=["google", "facebook"]
)
def identity(request):
    return VerifiedSocialIdentity(
        provider=request.param,
        subject=f"subject-{uuid4().hex}",
        email=f"social-{uuid4().hex}@example.com",
        full_name="Social Test User",
    )


def register(db, identity, role=UserRole.PATIENT):
    return authenticate_social_identity(
        db,
        identity,
        registration_role=role,
    )


def database_counts(db):
    return tuple(
        db.scalar(
            select(func.count()).select_from(model)
        )
        for model in (
            User,
            SocialIdentity,
            AuthSession,
            AuthRefreshToken,
        )
    )


def get_user(db, user_id):
    return db.get(
        User,
        user_id,
        populate_existing=True,
    )


# ==========================================
# Social account registration
# ==========================================


@pytest.mark.parametrize(
    "role",
    [
        UserRole.PATIENT,
        UserRole.CAREGIVER,
    ],
)
def test_social_registration(
    auth_db,
    identity,
    role,
):
    db, _ = auth_db

    before = database_counts(db)

    result = register(
        db,
        identity,
        role,
    )

    user = get_user(
        db,
        result.user.id,
    )

    assert user.email == identity.email
    assert user.full_name == identity.full_name
    assert user.role == role
    assert user.is_active is True

    assert user.password_hash == (
        SOCIAL_ONLY_PASSWORD_HASH
    )

    linked = db.scalar(
        select(SocialIdentity).where(
            SocialIdentity.provider
            == identity.provider,
            SocialIdentity.provider_subject
            == identity.subject,
        )
    )

    assert linked is not None
    assert linked.user_id == user.id

    after = database_counts(db)

    assert after == tuple(
        count + 1 for count in before
    )

    response = result.to_response()

    assert response.user.id == user.id
    assert response.token == response.access_token
    assert response.refresh_token


def test_registration_requires_role(
    auth_db,
    identity,
):
    db, _ = auth_db

    before = database_counts(db)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        authenticate_social_identity(
            db,
            identity,
        )

    assert database_counts(db) == before


@pytest.mark.parametrize(
    "role",
    [
        UserRole.ADMIN,
        UserRole.COORDINATOR,
    ],
)
def test_privileged_registration_rejected(
    auth_db,
    identity,
    role,
):
    db, _ = auth_db

    before = database_counts(db)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        register(db, identity, role)

    assert database_counts(db) == before


def test_invalid_provider(
    auth_db,
    identity,
):
    db, _ = auth_db

    invalid = replace(
        identity,
        provider="untrusted-provider",
    )

    before = database_counts(db)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        register(db, invalid)

    assert database_counts(db) == before


# ==========================================
# Returning social accounts
# ==========================================


def test_returning_identity(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = register(db, identity)

    before = database_counts(db)

    second = authenticate_social_identity(
        db,
        identity,
    )

    assert first.user.id == second.user.id

    assert (
        first.credentials.session_id
        != second.credentials.session_id
    )

    after = database_counts(db)

    assert after == (
        before[0],
        before[1],
        before[2] + 1,
        before[3] + 1,
    )


def test_existing_role_is_preserved(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = register(
        db,
        identity,
        UserRole.PATIENT,
    )

    second = register(
        db,
        identity,
        UserRole.CAREGIVER,
    )

    assert first.user.id == second.user.id

    assert second.user.role == UserRole.PATIENT

    assert get_user(
        db,
        first.user.id,
    ).role == UserRole.PATIENT


def test_provider_email_change(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = register(db, identity)

    changed = replace(
        identity,
        email=f"changed-{uuid4().hex}@example.com",
    )

    second = authenticate_social_identity(
        db,
        changed,
    )

    assert second.user.id == first.user.id

    assert second.user.email == identity.email


def test_provider_name_change(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = register(db, identity)

    changed = replace(
        identity,
        full_name="Changed Provider Name",
    )

    second = authenticate_social_identity(
        db,
        changed,
    )

    assert second.user.id == first.user.id

    assert second.user.full_name == (
        identity.full_name
    )


def test_disabled_social_account(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = register(db, identity)

    user = get_user(db, first.user.id)
    user.is_active = False
    db.commit()

    before = database_counts(db)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        authenticate_social_identity(
            db,
            identity,
        )

    assert database_counts(db) == before


# ==========================================
# Account linking and isolation
# ==========================================


def test_existing_password_account_not_linked(
    auth_db,
    identity,
):
    db, existing_user_id = auth_db

    user = get_user(
        db,
        existing_user_id,
    )

    password = "SyntheticPassword123!"

    user.password_hash = hash_password(
        password
    )

    email = user.email

    db.commit()

    conflicting = replace(
        identity,
        email=email,
    )

    before = database_counts(db)

    with pytest.raises(
        SocialAccountConflictError
    ):
        register(db, conflicting)

    assert database_counts(db) == before

    authenticated = authenticate_user(
        db,
        email,
        password,
    )

    assert authenticated is not None
    assert authenticated.id == existing_user_id


def test_same_email_different_subject(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = register(db, identity)

    conflicting = replace(
        identity,
        subject=f"other-{uuid4().hex}",
    )

    before = database_counts(db)

    with pytest.raises(
        SocialAccountConflictError
    ):
        register(db, conflicting)

    assert database_counts(db) == before

    assert get_user(
        db,
        first.user.id,
    ).is_active


def test_same_email_different_provider(
    auth_db,
    identity,
):
    db, _ = auth_db

    register(db, identity)

    other_provider = (
        "facebook"
        if identity.provider == "google"
        else "google"
    )

    conflicting = replace(
        identity,
        provider=other_provider,
    )

    before = database_counts(db)

    with pytest.raises(
        SocialAccountConflictError
    ):
        register(db, conflicting)

    assert database_counts(db) == before


def test_same_subject_different_provider(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = register(db, identity)

    other_provider = (
        "facebook"
        if identity.provider == "google"
        else "google"
    )

    independent = replace(
        identity,
        provider=other_provider,
        email=f"other-{uuid4().hex}@example.com",
    )

    second = register(
        db,
        independent,
    )

    assert first.user.id != second.user.id


def test_case_insensitive_email_conflict(
    auth_db,
    identity,
):
    db, _ = auth_db

    register(db, identity)

    conflicting = replace(
        identity,
        subject=f"other-{uuid4().hex}",
        email=identity.email.upper(),
    )

    before = database_counts(db)

    with pytest.raises(
        SocialAccountConflictError
    ):
        register(db, conflicting)

    assert database_counts(db) == before


# ==========================================
# Password and session security
# ==========================================


@pytest.mark.parametrize(
    "password",
    [
        "SyntheticPassword123!",
        SOCIAL_ONLY_PASSWORD_HASH,
    ],
)
def test_social_only_password_login_rejected(
    auth_db,
    identity,
    password,
):
    db, _ = auth_db

    result = register(db, identity)

    before = database_counts(db)

    assert authenticate_user(
        db,
        result.user.email,
        password,
    ) is None

    assert database_counts(db) == before


def test_social_session_is_active(
    auth_db,
    identity,
):
    db, _ = auth_db

    result = register(db, identity)

    session = get_active_session(
        db,
        result.credentials.session_id,
        result.user.id,
    )

    assert session.user_id == result.user.id
    assert session.revoked_at is None


def test_social_refresh_rotation(
    auth_db,
    identity,
):
    db, _ = auth_db

    result = register(db, identity)

    renewed = rotate_refresh_token(
        db,
        result.credentials.refresh_token,
    )

    assert renewed.session_id == (
        result.credentials.session_id
    )

    assert renewed.user_id == result.user.id

    assert renewed.refresh_token != (
        result.credentials.refresh_token
    )


# ==========================================
# Atomic transaction handling
# ==========================================


def test_registration_rolls_back_on_session_failure(
    auth_db,
    identity,
    monkeypatch,
):
    db, _ = auth_db

    before = database_counts(db)

    def fail_session(*args, **kwargs):
        raise RuntimeError(
            "Synthetic session failure"
        )

    monkeypatch.setattr(
        social_auth_service,
        "create_authenticated_session",
        fail_session,
    )

    with pytest.raises(
        RuntimeError,
        match="Synthetic session failure",
    ):
        register(db, identity)

    assert database_counts(db) == before

    assert db.scalar(
        select(User).where(
            User.email == identity.email
        )
    ) is None


def test_returning_login_failure_preserves_account(
    auth_db,
    identity,
    monkeypatch,
):
    db, _ = auth_db

    first = register(db, identity)

    before = database_counts(db)

    def fail_session(*args, **kwargs):
        raise RuntimeError(
            "Synthetic session failure"
        )

    monkeypatch.setattr(
        social_auth_service,
        "create_authenticated_session",
        fail_session,
    )

    with pytest.raises(RuntimeError):
        authenticate_social_identity(
            db,
            identity,
        )

    assert database_counts(db) == before

    assert get_user(
        db,
        first.user.id,
    ).is_active


def test_registration_retry_after_failure(
    auth_db,
    identity,
    monkeypatch,
):
    db, _ = auth_db

    before = database_counts(db)

    def fail_session(*args, **kwargs):
        raise RuntimeError(
            "Synthetic session failure"
        )

    with monkeypatch.context() as patch:
        patch.setattr(
            social_auth_service,
            "create_authenticated_session",
            fail_session,
        )

        with pytest.raises(RuntimeError):
            register(db, identity)

    assert database_counts(db) == before

    result = register(db, identity)

    assert result.user.email == identity.email

    assert database_counts(db) == tuple(
        count + 1 for count in before
    )
