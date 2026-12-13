
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import select, func

from app.core.jwt_handler import decode_access_token
from app.core.refresh_tokens import hash_refresh_token
from app.core.security import verify_password

from app.models import (
    User,
    UserRole,
    AuthSession,
    AuthRefreshToken,
)

from app.schemas.user import UnifiedRegistrationRequest

from app.services.user_service import (
    EmailAlreadyRegisteredError,
)

from app.services.session_service import (
    get_active_session,
    rotate_refresh_token,
)

from app.services.unified_auth_service import (
    register_and_authenticate,
)

from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine
from tests.test_auth_models import auth_db


PASSWORD = "SyntheticPassword123!"


def registration_data(**overrides):
    payload = {
        "name": "Unified Registration User",
        "email": f"unified-{uuid4().hex}@example.com",
        "password": PASSWORD,
        "role": "patient",
    }

    payload.update(overrides)

    return UnifiedRegistrationRequest(**payload)


def find_user(db, email):
    return db.scalar(
        select(User).where(
            User.email == str(email).lower()
        )
    )


def database_counts(db):
    return tuple(
        db.scalar(
            select(func.count()).select_from(model)
        )
        for model in (
            User,
            AuthSession,
            AuthRefreshToken,
        )
    )


@pytest.mark.parametrize(
    "role",
    ["patient", "caregiver"],
)
def test_registration_automatically_authenticates(
    auth_db,
    role,
):
    db, _ = auth_db
    data = registration_data(role=role)

    result = register_and_authenticate(db, data)

    user = find_user(db, data.email)

    assert user is not None
    assert user.role == UserRole(role)
    assert result.user.id == user.id
    assert result.credentials.user_id == user.id

    claims = decode_access_token(
        result.credentials.access_token
    )

    assert claims.user_id == user.id
    assert claims.session_id == (
        result.credentials.session_id
    )


def test_registration_persists_all_records(auth_db):
    db, _ = auth_db

    before = database_counts(db)

    register_and_authenticate(
        db,
        registration_data(),
    )

    after = database_counts(db)

    assert after == tuple(
        count + 1 for count in before
    )


def test_registration_uses_single_commit(auth_db):
    db, _ = auth_db

    with patch.object(
        db,
        "commit",
        wraps=db.commit,
    ) as commit:

        register_and_authenticate(
            db,
            registration_data(),
        )

        commit.assert_called_once()


def test_registration_creates_active_session(auth_db):
    db, _ = auth_db

    result = register_and_authenticate(
        db,
        registration_data(),
    )

    session = get_active_session(
        db,
        session_id=result.credentials.session_id,
        user_id=result.user.id,
    )

    assert session.id == result.credentials.session_id
    assert session.revoked_at is None


def test_registration_stores_refresh_token_hash(auth_db):
    db, _ = auth_db

    result = register_and_authenticate(
        db,
        registration_data(),
    )

    token = db.scalar(
        select(AuthRefreshToken).where(
            AuthRefreshToken.session_id
            == result.credentials.session_id
        )
    )

    assert token is not None

    assert token.token_hash == hash_refresh_token(
        result.credentials.refresh_token
    )

    assert token.token_hash != (
        result.credentials.refresh_token
    )

    assert token.consumed_at is None


def test_registration_refresh_token_can_rotate(auth_db):
    db, _ = auth_db

    result = register_and_authenticate(
        db,
        registration_data(),
    )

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


def test_registration_hashes_password(auth_db):
    db, _ = auth_db
    data = registration_data()

    register_and_authenticate(db, data)

    user = find_user(db, data.email)

    assert user.password_hash != PASSWORD

    assert verify_password(
        PASSWORD,
        user.password_hash,
    )


def test_registration_returns_compatible_response(auth_db):
    db, _ = auth_db

    result = register_and_authenticate(
        db,
        registration_data(),
    )

    response = result.to_response().model_dump(
        mode="json"
    )

    assert response["token"] == response["access_token"]
    assert response["token_type"] == "bearer"
    assert response["refresh_token"]
    assert response["session_id"]
    assert response["session_expires_at"]

    user = response["user"]

    assert user["name"] == user["full_name"]
    assert user["enabled"] is True
    assert user["is_active"] is True
    assert user["role"] == "patient"

    assert "password" not in user
    assert "password_hash" not in user


def test_registration_result_hides_credentials(auth_db):
    db, _ = auth_db

    result = register_and_authenticate(
        db,
        registration_data(),
    )

    representation = repr(result)

    assert result.credentials.access_token not in representation
    assert result.credentials.refresh_token not in representation
    assert PASSWORD not in representation


def test_duplicate_registration_creates_no_extra_session(
    auth_db,
):
    db, _ = auth_db
    data = registration_data()

    original = register_and_authenticate(db, data)

    before = database_counts(db)

    with pytest.raises(EmailAlreadyRegisteredError):
        register_and_authenticate(db, data)

    assert database_counts(db) == before

    user = find_user(db, data.email)

    assert user.id == original.user.id


@pytest.mark.parametrize(
    "failure_target",
    [
        "app.services.user_service.hash_password",
        "app.services.session_service.generate_refresh_token",
        "app.services.session_service.hash_refresh_token",
        "app.services.session_service.create_access_token",
    ],
)
def test_registration_rolls_back_all_records_on_failure(
    auth_db,
    failure_target,
):
    db, _ = auth_db
    data = registration_data()

    before = database_counts(db)

    with patch(
        failure_target,
        side_effect=RuntimeError(
            "Synthetic registration failure"
        ),
    ):
        with pytest.raises(
            RuntimeError,
            match="Synthetic registration failure",
        ):
            register_and_authenticate(db, data)

    assert database_counts(db) == before
    assert find_user(db, data.email) is None


def test_registration_rolls_back_on_commit_failure(
    auth_db,
):
    db, _ = auth_db
    data = registration_data()

    before = database_counts(db)

    with patch.object(
        db,
        "commit",
        side_effect=RuntimeError(
            "Synthetic commit failure"
        ),
    ):
        with pytest.raises(
            RuntimeError,
            match="Synthetic commit failure",
        ):
            register_and_authenticate(db, data)

    assert database_counts(db) == before
    assert find_user(db, data.email) is None


def test_failed_registration_can_be_retried(auth_db):
    db, _ = auth_db
    data = registration_data()

    with patch(
        "app.services.session_service.create_access_token",
        side_effect=RuntimeError(
            "Synthetic signing failure"
        ),
    ):
        with pytest.raises(RuntimeError):
            register_and_authenticate(db, data)

    assert find_user(db, data.email) is None

    result = register_and_authenticate(db, data)

    assert result.user.id is not None
    assert result.credentials.access_token
    assert result.credentials.refresh_token

    assert find_user(db, data.email).id == result.user.id


@pytest.mark.parametrize(
    "role",
    ["patient", "caregiver"],
)
def test_registration_maps_duplicate_commit_error(
    auth_db,
    role,
):
    from tests.test_database_error_classification import (
        postgres_error,
    )

    db, _ = auth_db
    data = registration_data(role=role)

    before = database_counts(db)

    with patch.object(
        db,
        "commit",
        side_effect=postgres_error(
            "23505",
            "ix_users_email",
        ),
    ):
        with pytest.raises(
            EmailAlreadyRegisteredError
        ):
            register_and_authenticate(db, data)

    assert database_counts(db) == before
    assert find_user(db, data.email) is None


def test_registration_preserves_unrelated_integrity_error(
    auth_db,
):
    from sqlalchemy.exc import IntegrityError

    from tests.test_database_error_classification import (
        postgres_error,
    )

    db, _ = auth_db
    data = registration_data()

    before = database_counts(db)

    with patch.object(
        db,
        "commit",
        side_effect=postgres_error(
            "23505",
            "unrelated_unique_constraint",
        ),
    ):
        with pytest.raises(IntegrityError):
            register_and_authenticate(db, data)

    assert database_counts(db) == before
    assert find_user(db, data.email) is None
