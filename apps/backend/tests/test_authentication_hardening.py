
from unittest.mock import patch
from uuid import UUID

import pytest

from app.core.security import (
    MAX_PASSWORD_LENGTH,
    perform_dummy_password_verification,
)
from app.models import User
from app.services.auth_service import authenticate_user

from tests.test_registration import client
from tests.test_login import registered_user


def test_unknown_account_performs_dummy_verification(
    client,
):
    _, TestSession = client

    with TestSession() as db:
        with patch(
            "app.services.auth_service."
            "perform_dummy_password_verification"
        ) as dummy:

            result = authenticate_user(
                db,
                "nonexistent@example.com",
                "SyntheticPassword123!",
            )

            assert result is None

            dummy.assert_called_once_with(
                "SyntheticPassword123!"
            )


def test_inactive_account_performs_dummy_verification(
    registered_user,
):
    _, TestSession, user_id = registered_user

    with TestSession() as db:
        user = db.get(User, UUID(str(user_id)))
        user.is_active = False
        db.commit()

        with patch(
            "app.services.auth_service."
            "perform_dummy_password_verification"
        ) as dummy:

            result = authenticate_user(
                db,
                user.email,
                "SecurePassword123!",
            )

            assert result is None

            dummy.assert_called_once_with(
                "SecurePassword123!"
            )


def test_active_account_uses_real_verification(
    registered_user,
):
    _, TestSession, user_id = registered_user

    with TestSession() as db:
        user = db.get(User, UUID(str(user_id)))

        with patch(
            "app.services.auth_service."
            "perform_dummy_password_verification"
        ) as dummy:

            with patch(
                "app.services.auth_service.verify_password",
                return_value=True,
            ) as verify:

                result = authenticate_user(
                    db,
                    user.email,
                    "SecurePassword123!",
                )

                assert result.id == user.id

                verify.assert_called_once_with(
                    "SecurePassword123!",
                    user.password_hash,
                )

                dummy.assert_not_called()


@pytest.mark.parametrize(
    "password",
    [
        "",
        "a" * (MAX_PASSWORD_LENGTH + 1),
        "a" * 10000,
    ],
)
def test_invalid_password_length_rejected_before_lookup(
    client,
    password,
):
    _, TestSession = client

    with TestSession() as db:
        with patch.object(db, "scalar") as lookup:

            result = authenticate_user(
                db,
                "login@example.com",
                password,
            )

            assert result is None
            lookup.assert_not_called()


def test_maximum_password_length_is_processed(
    client,
):
    _, TestSession = client

    password = "a" * MAX_PASSWORD_LENGTH

    with TestSession() as db:
        with patch(
            "app.services.auth_service."
            "perform_dummy_password_verification"
        ) as dummy:

            result = authenticate_user(
                db,
                "nonexistent@example.com",
                password,
            )

            assert result is None
            dummy.assert_called_once_with(password)


@pytest.mark.parametrize(
    "password",
    [
        "SyntheticPassword123!",
        "DifferentPassword456!",
    ],
)
def test_dummy_verification_executes_successfully(
    password,
):
    assert (
        perform_dummy_password_verification(password)
        is None
    )


@pytest.mark.parametrize(
    "email",
    [
        "login@example.com",
        "nonexistent@example.com",
    ],
)
def test_oversized_login_password_returns_generic_401(
    registered_user,
    email,
):
    test_client, _, _ = registered_user

    response = test_client.post(
        "/auth/login",
        data={
            "username": email,
            "password": "a" * 10000,
        },
    )

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid email or password"
    }

    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_login_failures_have_identical_response_contract(
    registered_user,
):
    test_client, TestSession, user_id = registered_user

    wrong_password = test_client.post(
        "/auth/login",
        data={
            "username": "login@example.com",
            "password": "IncorrectPassword123!",
        },
    )

    unknown_account = test_client.post(
        "/auth/login",
        data={
            "username": "nonexistent@example.com",
            "password": "IncorrectPassword123!",
        },
    )

    with TestSession() as db:
        user = db.get(User, UUID(str(user_id)))
        user.is_active = False
        db.commit()

    inactive_account = test_client.post(
        "/auth/login",
        data={
            "username": "login@example.com",
            "password": "SecurePassword123!",
        },
    )

    for response in [
        wrong_password,
        unknown_account,
        inactive_account,
    ]:
        assert response.status_code == 401

        assert response.json() == {
            "detail": "Invalid email or password"
        }

        assert (
            response.headers["WWW-Authenticate"]
            == "Bearer"
        )


@pytest.mark.parametrize(
    "malformed_hash",
    [
        "",
        "invalid-hash",
        "$argon2id$v=19",
    ],
)
def test_malformed_password_hash_rejects_authentication(
    registered_user,
    malformed_hash,
):
    _, TestSession, user_id = registered_user

    with TestSession() as db:
        user = db.get(User, UUID(str(user_id)))
        user.password_hash = malformed_hash
        db.commit()

        with patch(
            "app.services.auth_service."
            "perform_dummy_password_verification"
        ) as dummy:

            result = authenticate_user(
                db,
                user.email,
                "SecurePassword123!",
            )

            assert result is None

            dummy.assert_called_once_with(
                "SecurePassword123!"
            )


@pytest.mark.parametrize(
    "malformed_hash",
    [
        "",
        "invalid-hash",
        "$argon2id$v=19",
    ],
)
def test_malformed_password_hash_returns_generic_401(
    registered_user,
    malformed_hash,
):
    test_client, TestSession, user_id = registered_user

    with TestSession() as db:
        user = db.get(User, UUID(str(user_id)))
        user.password_hash = malformed_hash
        db.commit()

    response = test_client.post(
        "/auth/login",
        data={
            "username": "login@example.com",
            "password": "SecurePassword123!",
        },
    )

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid email or password"
    }

    assert response.headers["WWW-Authenticate"] == "Bearer"

    assert "access_token" not in response.json()


def test_unexpected_verification_error_is_not_swallowed(
    registered_user,
):
    _, TestSession, user_id = registered_user

    with TestSession() as db:
        user = db.get(User, UUID(str(user_id)))

        with patch(
            "app.services.auth_service.verify_password",
            side_effect=RuntimeError(
                "Synthetic unexpected verification failure"
            ),
        ):
            with pytest.raises(
                RuntimeError,
                match="Synthetic unexpected verification failure",
            ):
                authenticate_user(
                    db,
                    user.email,
                    "SecurePassword123!",
                )

@pytest.mark.parametrize(
    "email,password",
    [
        (
            "login@example.com",
            "WrongPassword123!",
        ),
        (
            "nonexistent@example.com",
            "WrongPassword123!",
        ),
    ],
)
def test_failed_login_disables_caching(
    registered_user,
    email,
    password,
):
    test_client, _, _ = registered_user

    response = test_client.post(
        "/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )

    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"