from dataclasses import replace
from uuid import uuid4

import pytest

from sqlalchemy import func, select

from app.core.social_identity import (
    VerifiedSocialIdentity,
)

from app.models import (
    User,
    UserRole,
    SocialIdentity,
    AuthSession,
    AuthRefreshToken,
)

from app.services import social_auth_service

from app.services.social_auth_service import (
    SocialAccountConflictError,
    SocialAccountUnavailableError,
    authenticate_native_patient,
)

from tests.test_registration import client

from tests.test_postgresql_integration import pg_engine

from tests.test_auth_models import auth_db


@pytest.fixture(
    params=["google", "facebook"]
)
def identity(request):
    return VerifiedSocialIdentity(
        provider=request.param,
        subject=f"native-{uuid4().hex}",
        email=f"native-{uuid4().hex}@example.com",
        full_name="Native Test Patient",
    )


def counts(db):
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


def test_native_patient_registration(
    auth_db,
    identity,
):
    db, _ = auth_db

    before = counts(db)

    result = authenticate_native_patient(
        db,
        identity,
    )

    assert result.user.role == UserRole.PATIENT
    assert result.user.email == identity.email

    assert counts(db) == tuple(
        count + 1 for count in before
    )

    response = result.to_response()

    assert response.access_token
    assert response.refresh_token
    assert response.token == response.access_token


def test_returning_native_patient(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = authenticate_native_patient(
        db,
        identity,
    )

    before = counts(db)

    second = authenticate_native_patient(
        db,
        identity,
    )

    assert first.user.id == second.user.id

    assert (
        first.credentials.session_id
        != second.credentials.session_id
    )

    assert counts(db) == (
        before[0],
        before[1],
        before[2] + 1,
        before[3] + 1,
    )


@pytest.mark.parametrize(
    "role",
    [
        UserRole.CAREGIVER,
        UserRole.COORDINATOR,
        UserRole.ADMIN,
    ],
)
def test_nonpatient_native_login_rejected(
    auth_db,
    identity,
    role,
):
    db, _ = auth_db

    first = authenticate_native_patient(
        db,
        identity,
    )

    user = db.get(User, first.user.id)

    user.role = role

    db.commit()

    before = counts(db)

    with pytest.raises(
        SocialAccountUnavailableError
    ):
        authenticate_native_patient(
            db,
            identity,
        )

    assert counts(db) == before

    assert db.get(
        User,
        first.user.id,
        populate_existing=True,
    ).role == role


def test_disabled_native_patient_rejected(
    auth_db,
    identity,
):
    db, _ = auth_db

    first = authenticate_native_patient(
        db,
        identity,
    )

    user = db.get(User, first.user.id)

    user.is_active = False

    db.commit()

    before = counts(db)

    with pytest.raises(
        SocialAccountUnavailableError
    ):
        authenticate_native_patient(
            db,
            identity,
        )

    assert counts(db) == before


def test_native_email_collision(
    auth_db,
    identity,
):
    db, existing_user_id = auth_db

    existing_user = db.get(
        User,
        existing_user_id,
    )

    conflicting = replace(
        identity,
        email=existing_user.email,
    )

    before = counts(db)

    with pytest.raises(
        SocialAccountConflictError
    ):
        authenticate_native_patient(
            db,
            conflicting,
        )

    assert counts(db) == before


def test_native_registration_is_atomic(
    auth_db,
    identity,
    monkeypatch,
):
    db, _ = auth_db

    before = counts(db)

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
            authenticate_native_patient(
                db,
                identity,
            )

    assert counts(db) == before

    result = authenticate_native_patient(
        db,
        identity,
    )

    assert result.user.email == identity.email

    assert counts(db) == tuple(
        count + 1 for count in before
    )