from unittest.mock import Mock

import pytest

from google.auth.exceptions import TransportError

from app.core.social_config import (
    SocialProviderUnavailableError,
    get_google_native_config,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
)

from app.services import google_auth_service


SERVER_ID = "server.apps.googleusercontent.com"

ANDROID_ID = "android.apps.googleusercontent.com"

SECOND_NATIVE_ID = "mobile.apps.googleusercontent.com"

TOKEN = "synthetic.header.signature"


@pytest.fixture(autouse=True)
def clean_configuration(monkeypatch):
    for name in (
        "GOOGLE_CLIENT_IDS",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_NATIVE_CLIENT_IDS",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def configured_native(monkeypatch):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS",
        SERVER_ID,
    )

    monkeypatch.setenv(
        "GOOGLE_CLIENT_ID",
        SERVER_ID,
    )

    monkeypatch.setenv(
        "GOOGLE_NATIVE_CLIENT_IDS",
        ANDROID_ID,
    )


@pytest.fixture
def claims():
    return {
        "iss": "https://accounts.google.com",
        "aud": SERVER_ID,
        "azp": ANDROID_ID,
        "sub": "native-google-subject",
        "email": "Native.Patient@example.com",
        "email_verified": True,
        "name": "Native Test Patient",
    }


@pytest.fixture
def provider_mock(
    monkeypatch,
    configured_native,
    claims,
):
    verifier = Mock(return_value=claims)

    monkeypatch.setattr(
        google_auth_service.id_token,
        "verify_oauth2_token",
        verifier,
    )

    return verifier


def verify(token=TOKEN):
    return (
        google_auth_service
        .verify_native_google_identity(token)
    )


# ==========================================
# Native configuration
# ==========================================


def test_native_configuration(configured_native):
    config = get_google_native_config()

    assert config.client_id == SERVER_ID

    assert config.authorized_parties == (
        ANDROID_ID,
    )


@pytest.mark.parametrize(
    "name",
    [
        "GOOGLE_CLIENT_IDS",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_NATIVE_CLIENT_IDS",
    ],
)
def test_missing_configuration(
    configured_native,
    monkeypatch,
    name,
):
    monkeypatch.delenv(name)

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_google_native_config()


@pytest.mark.parametrize(
    "value",
    [
        "",
        ", ,",
        "invalid-client",
        "bad client.apps.googleusercontent.com",
        SERVER_ID,
    ],
)
def test_invalid_native_client_ids(
    configured_native,
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "GOOGLE_NATIVE_CLIENT_IDS",
        value,
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_google_native_config()


def test_untrusted_server_audience(
    configured_native,
    monkeypatch,
):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_ID",
        ANDROID_ID,
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_google_native_config()


def test_multiple_native_clients(
    configured_native,
    monkeypatch,
):
    monkeypatch.setenv(
        "GOOGLE_NATIVE_CLIENT_IDS",
        (
            f" {ANDROID_ID}, "
            f"{SECOND_NATIVE_ID}, "
            f"{ANDROID_ID} "
        ),
    )

    config = get_google_native_config()

    assert config.authorized_parties == (
        ANDROID_ID,
        SECOND_NATIVE_ID,
    )


# ==========================================
# Successful native verification
# ==========================================


def test_verified_native_identity(provider_mock):
    identity = verify()

    assert identity.provider == "google"

    assert identity.subject == (
        "native-google-subject"
    )

    assert identity.email == (
        "native.patient@example.com"
    )

    assert identity.full_name == (
        "Native Test Patient"
    )

    provider_mock.assert_called_once()


def test_second_native_authorized_party(
    provider_mock,
    claims,
    monkeypatch,
):
    monkeypatch.setenv(
        "GOOGLE_NATIVE_CLIENT_IDS",
        f"{ANDROID_ID},{SECOND_NATIVE_ID}",
    )

    claims["azp"] = SECOND_NATIVE_ID

    assert verify().provider == "google"


def test_native_does_not_require_browser_secret(
    provider_mock,
    monkeypatch,
):
    monkeypatch.delenv(
        "GOOGLE_CLIENT_SECRET",
        raising=False,
    )

    assert verify().provider == "google"


# ==========================================
# Native audience and identity security
# ==========================================


@pytest.mark.parametrize(
    "field,value",
    [
        ("aud", ANDROID_ID),
        ("aud", SECOND_NATIVE_ID),
        ("aud", None),
        ("aud", [SERVER_ID]),
        ("azp", SERVER_ID),
        ("azp", SECOND_NATIVE_ID),
        ("azp", None),
        ("azp", []),
        ("azp", ""),
        ("iss", "https://untrusted.example.com"),
        ("sub", ""),
        ("sub", None),
        ("email_verified", False),
        ("email_verified", "true"),
        ("email", "invalid-email"),
        ("email", None),
    ],
)
def test_invalid_native_claims(
    provider_mock,
    claims,
    field,
    value,
):
    claims[field] = value

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()


@pytest.mark.parametrize(
    "field",
    ["aud", "azp", "sub", "email"],
)
def test_missing_native_claim(
    provider_mock,
    claims,
    field,
):
    claims.pop(field)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "invalid-token",
        "one. two.three",
        "x" * 16385,
    ],
)
def test_invalid_token_rejected_locally(
    provider_mock,
    token,
):
    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify(token)

    provider_mock.assert_not_called()


def test_unconfigured_native_never_calls_google(
    provider_mock,
    monkeypatch,
):
    monkeypatch.delenv(
        "GOOGLE_NATIVE_CLIENT_IDS"
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        verify()

    provider_mock.assert_not_called()


def test_native_provider_network_failure(
    provider_mock,
):
    provider_mock.side_effect = TransportError(
        "sensitive-network-details"
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ) as exc:
        verify()

    assert "sensitive-network-details" not in str(
        exc.value
    )


# ==========================================
# Browser/native isolation
# ==========================================


def test_native_token_rejected_by_browser(
    provider_mock,
    claims,
):
    claims["nonce"] = "browser-nonce"

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        google_auth_service.verify_google_identity(
            TOKEN,
            expected_nonce="browser-nonce",
            expected_client_id=SERVER_ID,
        )


@pytest.mark.parametrize(
    "authorized_party",
    [SERVER_ID, None],
)
def test_browser_token_rejected_by_native(
    provider_mock,
    claims,
    authorized_party,
):
    claims["azp"] = authorized_party
    claims["nonce"] = "browser-nonce"

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()


def test_browser_still_requires_nonce(
    provider_mock,
    claims,
):
    claims["azp"] = SERVER_ID

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        google_auth_service.verify_google_identity(
            TOKEN,
            expected_nonce="required-browser-nonce",
            expected_client_id=SERVER_ID,
        )