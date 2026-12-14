
from unittest.mock import Mock

import pytest

from google.auth.exceptions import (
    GoogleAuthError,
    TransportError,
)

from app.core.social_config import (
    SocialProviderUnavailableError,
    get_google_client_ids,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
)

from app.services import google_auth_service


CLIENT_ID = "carelink-test.apps.googleusercontent.com"

SECOND_CLIENT_ID = (
    "carelink-mobile.apps.googleusercontent.com"
)

TOKEN = "synthetic.header.signature"

NONCE = "synthetic-server-generated-nonce"


@pytest.fixture
def configured_google(monkeypatch):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS",
        CLIENT_ID,
    )


@pytest.fixture
def google_claims():
    return {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "azp": CLIENT_ID,
        "sub": "synthetic-google-subject",
        "email": "Google.User@example.com",
        "email_verified": True,
        "name": "Google Test User",
        "nonce": NONCE,
    }


@pytest.fixture
def provider_mock(
    monkeypatch,
    configured_google,
    google_claims,
):
    verifier = Mock(
        return_value=google_claims
    )

    monkeypatch.setattr(
        google_auth_service.id_token,
        "verify_oauth2_token",
        verifier,
    )

    return verifier


def verify(token=TOKEN, nonce=NONCE):
    return google_auth_service.verify_google_identity(
        token,
        expected_nonce=nonce,
    )


# ==========================================
# Provider configuration
# ==========================================


@pytest.mark.parametrize(
    "value",
    ["", " ", ", ,"],
)
def test_missing_configuration(
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS",
        value,
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_google_client_ids()


@pytest.mark.parametrize(
    "value",
    [
        "invalid-client-id",
        "https://example.com",
        "bad client.apps.googleusercontent.com",
    ],
)
def test_invalid_configuration(
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS",
        value,
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_google_client_ids()


def test_multiple_client_ids(monkeypatch):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS",
        f" {CLIENT_ID}, {SECOND_CLIENT_ID}, {CLIENT_ID} ",
    )

    assert get_google_client_ids() == (
        CLIENT_ID,
        SECOND_CLIENT_ID,
    )


# ==========================================
# Successful verification
# ==========================================


def test_verified_identity(provider_mock):
    identity = verify()

    assert identity.provider == "google"

    assert identity.subject == (
        "synthetic-google-subject"
    )

    assert identity.email == (
        "google.user@example.com"
    )

    assert identity.full_name == (
        "Google Test User"
    )

    provider_mock.assert_called_once()

    args, kwargs = provider_mock.call_args

    assert args[0] == TOKEN

    assert isinstance(
        args[1],
        google_auth_service.GoogleVerificationRequest,
    )

    assert kwargs["audience"] is None


def test_alternate_google_issuer(
    provider_mock,
    google_claims,
):
    google_claims["iss"] = "accounts.google.com"

    assert verify().provider == "google"


def test_second_trusted_audience(
    monkeypatch,
    provider_mock,
    google_claims,
):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS",
        f"{CLIENT_ID},{SECOND_CLIENT_ID}",
    )

    google_claims["aud"] = SECOND_CLIENT_ID

    assert verify().provider == "google"


def test_optional_authorized_party(
    provider_mock,
    google_claims,
):
    google_claims.pop("azp")

    assert verify().provider == "google"


# ==========================================
# Invalid token input
# ==========================================


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "invalid-token",
        "one.two",
        "one.two.three.four",
        "one. two.three",
        "x" * 16385,
    ],
)
def test_invalid_token_rejected_before_provider_call(
    provider_mock,
    token,
):
    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify(token=token)

    provider_mock.assert_not_called()


@pytest.mark.parametrize(
    "nonce",
    [None, "", 123],
)
def test_missing_expected_nonce(
    provider_mock,
    nonce,
):
    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify(nonce=nonce)

    provider_mock.assert_not_called()


# ==========================================
# Provider failures
# ==========================================


@pytest.mark.parametrize(
    "error",
    [
        ValueError("private-token-marker"),
        GoogleAuthError("private-token-marker"),
        TypeError("private-token-marker"),
    ],
)
def test_invalid_provider_token(
    provider_mock,
    error,
):
    provider_mock.side_effect = error

    with pytest.raises(
        InvalidSocialIdentityError
    ) as exc:
        verify()

    assert "private-token-marker" not in str(
        exc.value
    )


def test_provider_network_failure(provider_mock):
    provider_mock.side_effect = TransportError(
        "private-network-marker"
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ) as exc:
        verify()

    assert "private-network-marker" not in str(
        exc.value
    )


# ==========================================
# Invalid identity claims
# ==========================================


@pytest.mark.parametrize(
    "field,value",
    [
        ("iss", "https://malicious.example.com"),
        ("iss", None),
        ("iss", []),
        ("aud", "untrusted-client"),
        ("aud", None),
        ("aud", [CLIENT_ID]),
        ("azp", "untrusted-client"),
        ("azp", []),
        ("nonce", "incorrect-nonce"),
        ("nonce", None),
        ("sub", ""),
        ("sub", None),
        ("sub", 123),
        ("sub", " subject "),
        ("sub", "x" * 256),
        ("email_verified", False),
        ("email_verified", "true"),
        ("email_verified", 1),
        ("email_verified", None),
        ("email", "invalid-email"),
        ("email", None),
        ("email", 123),
    ],
)
def test_invalid_claims(
    provider_mock,
    google_claims,
    field,
    value,
):
    google_claims[field] = value

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()


@pytest.mark.parametrize(
    "field",
    [
        "iss",
        "aud",
        "nonce",
        "sub",
        "email",
        "email_verified",
    ],
)
def test_missing_required_claim(
    provider_mock,
    google_claims,
    field,
):
    google_claims.pop(field)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()


@pytest.mark.parametrize(
    "claims",
    [None, [], "invalid"],
)
def test_invalid_claims_container(
    provider_mock,
    claims,
):
    provider_mock.return_value = claims

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()


# ==========================================
# Profile normalization
# ==========================================


@pytest.mark.parametrize(
    "name",
    [None, "", " ", "A", 123],
)
def test_fallback_name(
    provider_mock,
    google_claims,
    name,
):
    google_claims["name"] = name

    assert verify().full_name == "Google User"


def test_name_normalization(
    provider_mock,
    google_claims,
):
    google_claims["name"] = "  Test User  "

    assert verify().full_name == "Test User"


def test_name_length_limit(
    provider_mock,
    google_claims,
):
    google_claims["name"] = "x" * 200

    assert len(verify().full_name) == 150


def test_identity_repr_hides_personal_data(
    provider_mock,
):
    identity = verify()

    representation = repr(identity)

    assert identity.subject not in representation
    assert identity.email not in representation
    assert identity.full_name not in representation


def test_unconfigured_provider_never_called(
    monkeypatch,
    provider_mock,
):
    monkeypatch.delenv(
        "GOOGLE_CLIENT_IDS",
        raising=False,
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        verify()

    provider_mock.assert_not_called()
