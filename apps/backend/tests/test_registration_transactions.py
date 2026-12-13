
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.security import verify_password
from app.models import User, UserRole
from app.schemas.user import UserCreate
from app.services.user_service import (
    EmailAlreadyRegisteredError,
    prepare_user_registration,
    register_user,
)

from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine
from tests.test_auth_models import auth_db


PASSWORD = "SyntheticPassword123!"


def registration_data(**overrides):
    payload = {
        "full_name": "Transaction Test User",
        "email": f"registration-{uuid4().hex}@example.com",
        "password": PASSWORD,
    }

    payload.update(overrides)

    return UserCreate(**payload)


def find_user(db, email):
    return db.scalar(
        select(User).where(
            User.email == str(email).lower()
        )
    )


@pytest.mark.parametrize(
    "role",
    [UserRole.PATIENT, UserRole.CAREGIVER],
)
def test_prepare_registration_creates_user(auth_db, role):
    db, _ = auth_db
    data = registration_data()

    user = prepare_user_registration(db, data, role)

    assert user.id is not None
    assert user.role == role
    assert user.is_active is True
    assert user.email == str(data.email).lower()
    assert find_user(db, data.email).id == user.id


def test_prepare_registration_does_not_commit(auth_db):
    db, _ = auth_db
    data = registration_data()

    with patch.object(
        db,
        "commit",
        wraps=db.commit,
    ) as commit:

        prepare_user_registration(
            db,
            data,
            UserRole.PATIENT,
        )

        commit.assert_not_called()


def test_prepared_registration_can_be_rolled_back(auth_db):
    db, _ = auth_db
    data = registration_data()

    prepare_user_registration(
        db,
        data,
        UserRole.PATIENT,
    )

    assert find_user(db, data.email) is not None

    db.rollback()

    assert find_user(db, data.email) is None


def test_prepared_registration_can_be_committed(auth_db):
    db, _ = auth_db
    data = registration_data()

    user = prepare_user_registration(
        db,
        data,
        UserRole.PATIENT,
    )

    user_id = user.id

    db.commit()
    db.expire_all()

    persisted = find_user(db, data.email)

    assert persisted is not None
    assert persisted.id == user_id


def test_prepared_registration_hashes_password(auth_db):
    db, _ = auth_db
    data = registration_data()

    user = prepare_user_registration(
        db,
        data,
        UserRole.PATIENT,
    )

    assert user.password_hash != PASSWORD
    assert user.password_hash.startswith("$argon2")

    assert verify_password(
        PASSWORD,
        user.password_hash,
    )


def test_prepared_registration_normalizes_email(auth_db):
    db, _ = auth_db

    data = registration_data(
        email=f"TEST-{uuid4().hex}@EXAMPLE.COM",
    )

    user = prepare_user_registration(
        db,
        data,
        UserRole.PATIENT,
    )

    assert user.email == str(data.email).lower()


def test_prepared_registration_rejects_duplicate(auth_db):
    db, _ = auth_db
    data = registration_data()

    prepare_user_registration(
        db,
        data,
        UserRole.PATIENT,
    )

    with pytest.raises(EmailAlreadyRegisteredError):
        prepare_user_registration(
            db,
            data,
            UserRole.CAREGIVER,
        )

    db.rollback()

    assert find_user(db, data.email) is None


@pytest.mark.parametrize(
    "role",
    [
        role
        for role in UserRole
        if role not in (
            UserRole.PATIENT,
            UserRole.CAREGIVER,
        )
    ],
)
def test_prepare_registration_rejects_privileged_roles(
    auth_db,
    role,
):
    db, _ = auth_db
    data = registration_data()

    with pytest.raises(ValueError):
        prepare_user_registration(
            db,
            data,
            role,
        )

    assert find_user(db, data.email) is None


@pytest.mark.parametrize(
    "role",
    [UserRole.PATIENT, UserRole.CAREGIVER],
)
def test_legacy_registration_still_commits(auth_db, role):
    db, _ = auth_db
    data = registration_data()

    with patch.object(
        db,
        "commit",
        wraps=db.commit,
    ) as commit:

        user = register_user(db, data, role)

        commit.assert_called_once()

    assert find_user(db, data.email).id == user.id


def test_registration_rolls_back_on_commit_failure(auth_db):
    db, _ = auth_db
    data = registration_data()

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
            register_user(
                db,
                data,
                UserRole.PATIENT,
            )

    assert find_user(db, data.email) is None


def test_registration_rolls_back_on_hash_failure(auth_db):
    db, _ = auth_db
    data = registration_data()

    with patch(
        "app.services.user_service.hash_password",
        side_effect=RuntimeError(
            "Synthetic hashing failure"
        ),
    ):
        with pytest.raises(
            RuntimeError,
            match="Synthetic hashing failure",
        ):
            register_user(
                db,
                data,
                UserRole.PATIENT,
            )

    assert find_user(db, data.email) is None


def test_legacy_registration_rejects_duplicate(auth_db):
    db, _ = auth_db
    data = registration_data()

    original = register_user(
        db,
        data,
        UserRole.PATIENT,
    )

    original_id = original.id

    with pytest.raises(EmailAlreadyRegisteredError):
        register_user(
            db,
            data,
            UserRole.CAREGIVER,
        )

    persisted = find_user(db, data.email)

    assert persisted.id == original_id
    assert persisted.role == UserRole.PATIENT
