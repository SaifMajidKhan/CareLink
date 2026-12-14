import json
import time

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from cryptography import x509

from cryptography.hazmat.primitives import (
    hashes,
    serialization,
)

from cryptography.hazmat.primitives.asymmetric import rsa

from cryptography.x509.oid import NameOID

from google.auth import crypt, jwt

from sqlalchemy import func, select

from app.core.social_identity import (
    InvalidSocialIdentityError,
)

from app.models import (
    User,
    SocialIdentity,
    AuthSession,
    AuthRefreshToken,
    SocialFlow,
)

from app.services import google_auth_service

from tests.test_registration import client


SERVER_ID = "server.apps.googleusercontent.com"

ANDROID_ID = "android.apps.googleusercontent.com"

KEY_ID = "carelink-test-key"

NONCE = "synthetic-browser-nonce"

ENDPOINT = "/auth/social/google/native"


@pytest.fixture(autouse=True)
def configured_google(monkeypatch):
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


@pytest.fixture(scope="module")
def signing_material():
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    name = x509.Name([
        x509.NameAttribute(
            NameOID.COMMON_NAME,
            "CareLink Synthetic Google Test",
        ),
    ])

    now = datetime.now(timezone.utc)

    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(private_key.public_key())
        .serial_number(
            x509.random_serial_number()
        )
        .not_valid_before(
            now - timedelta(days=1)
        )
        .not_valid_after(
            now + timedelta(days=1)
        )
        .sign(
            private_key,
            hashes.SHA256(),
        )
    )

    certificate_pem = certificate.public_bytes(
        serialization.Encoding.PEM
    ).decode("ascii")

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=(
            serialization.PrivateFormat
            .PKCS8
        ),
        encryption_algorithm=(
            serialization.NoEncryption()
        ),
    )

    signer = crypt.RSASigner.from_string(
        private_pem,
        key_id=KEY_ID,
    )

    return signer, certificate_pem


@pytest.fixture(scope="module")
def forged_signer():
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=(
            serialization.PrivateFormat
            .PKCS8
        ),
        encryption_algorithm=(
            serialization.NoEncryption()
        ),
    )

    return crypt.RSASigner.from_string(
        private_pem,
        key_id=KEY_ID,
    )


@pytest.fixture(autouse=True)
def trusted_certificates(
    monkeypatch,
    signing_material,
):
    _, certificate_pem = signing_material

    class CertificateResponse:
        status = 200

        data = json.dumps({
            KEY_ID: certificate_pem,
        }).encode("utf-8")

    def fetch_certificates(
        self,
        url,
        method="GET",
        **kwargs,
    ):
        assert url == (
            "https://www.googleapis.com"
            "/oauth2/v1/certs"
        )

        assert method == "GET"

        return CertificateResponse()

    monkeypatch.setattr(
        google_auth_service
        .GoogleVerificationRequest,
        "__call__",
        fetch_certificates,
    )


@pytest.fixture
def claims():
    now = int(time.time())

    return {
        "iss": "https://accounts.google.com",
        "aud": SERVER_ID,
        "azp": ANDROID_ID,
        "sub": f"google-{uuid4().hex}",
        "email": (
            f"patient-{uuid4().hex}@example.com"
        ),
        "email_verified": True,
        "name": "Signed Token Patient",
        "iat": now - 5,
        "exp": now + 300,
    }


@pytest.fixture
def sign_token(signing_material):
    signer, _ = signing_material

    def sign(payload, custom_signer=None):
        return jwt.encode(
            custom_signer or signer,
            payload,
        ).decode("ascii")

    return sign


def verify_native(token):
    return (
        google_auth_service
        .verify_native_google_identity(token)
    )


def verify_browser(token):
    return (
        google_auth_service
        .verify_google_identity(
            token,
            expected_nonce=NONCE,
            expected_client_id=SERVER_ID,
        )
    )


def login(api, token):
    return api.post(
        ENDPOINT,
        json={"id_token": token},
    )


def database_counts(session_factory):
    with session_factory() as db:
        return tuple(
            db.scalar(
                select(func.count())
                .select_from(model)
            )
            for model in (
                User,
                SocialIdentity,
                AuthSession,
                AuthRefreshToken,
                SocialFlow,
            )
        )


# ==========================================
# Real native token verification
# ==========================================


def test_valid_signed_native_token(
    claims,
    sign_token,
):
    identity = verify_native(
        sign_token(claims)
    )

    assert identity.provider == "google"
    assert identity.subject == claims["sub"]
    assert identity.email == claims["email"]


def test_forged_signature_rejected(
    claims,
    sign_token,
    forged_signer,
):
    token = sign_token(
        claims,
        custom_signer=forged_signer,
    )

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_native(token)


def test_tampered_payload_rejected(
    claims,
    sign_token,
):
    original = sign_token(claims)

    changed = dict(claims)

    changed["email"] = (
        "tampered@example.com"
    )

    replacement = sign_token(changed)

    header, _, signature = original.split(".")

    _, changed_payload, _ = replacement.split(".")

    tampered = (
        f"{header}.{changed_payload}.{signature}"
    )

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_native(tampered)


def test_expired_signed_token(
    claims,
    sign_token,
):
    now = int(time.time())

    claims["iat"] = now - 600
    claims["exp"] = now - 300

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_native(
            sign_token(claims)
        )


def test_future_issued_token(
    claims,
    sign_token,
):
    now = int(time.time())

    claims["iat"] = now + 300
    claims["exp"] = now + 600

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_native(
            sign_token(claims)
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("iss", "https://untrusted.example.com"),
        ("aud", ANDROID_ID),
        ("aud", "untrusted-client"),
        ("azp", SERVER_ID),
        ("azp", "untrusted-client"),
        ("azp", None),
        ("email_verified", False),
        ("sub", ""),
        ("email", "invalid-email"),
    ],
)
def test_invalid_signed_claims(
    claims,
    sign_token,
    field,
    value,
):
    claims[field] = value

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_native(
            sign_token(claims)
        )


@pytest.mark.parametrize(
    "field",
    [
        "iat",
        "exp",
        "iss",
        "aud",
        "azp",
        "sub",
        "email",
        "email_verified",
    ],
)
def test_missing_signed_claim(
    claims,
    sign_token,
    field,
):
    claims.pop(field)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_native(
            sign_token(claims)
        )


# ==========================================
# Real browser token verification
# ==========================================


def test_valid_signed_browser_token(
    claims,
    sign_token,
):
    claims["azp"] = SERVER_ID
    claims["nonce"] = NONCE

    identity = verify_browser(
        sign_token(claims)
    )

    assert identity.subject == claims["sub"]


@pytest.mark.parametrize(
    "nonce",
    [
        None,
        "",
        "incorrect-nonce",
    ],
)
def test_browser_nonce_rejected(
    claims,
    sign_token,
    nonce,
):
    claims["azp"] = SERVER_ID
    claims["nonce"] = nonce

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_browser(
            sign_token(claims)
        )


def test_native_signed_token_rejected_by_browser(
    claims,
    sign_token,
):
    claims["nonce"] = NONCE

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_browser(
            sign_token(claims)
        )


def test_browser_signed_token_rejected_by_native(
    claims,
    sign_token,
):
    claims["azp"] = SERVER_ID
    claims["nonce"] = NONCE

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify_native(
            sign_token(claims)
        )


# ==========================================
# End-to-end native API verification
# ==========================================


def test_signed_native_api_authentication(
    client,
    claims,
    sign_token,
):
    api, session_factory = client

    token = sign_token(claims)

    response = login(api, token)

    assert response.status_code == 200

    data = response.json()

    assert data["user"]["email"] == claims["email"]
    assert data["user"]["role"] == "patient"
    assert data["token"] == data["access_token"]
    assert data["refresh_token"]

    assert token not in response.text

    assert database_counts(session_factory) == (
        1, 1, 1, 1, 0
    )

    profile = api.get(
        "/me",
        headers={
            "Authorization": (
                f"Bearer {data['access_token']}"
            ),
        },
    )

    assert profile.status_code == 200

    assert profile.json()["id"] == (
        data["user"]["id"]
    )


def test_forged_token_api_rejected(
    client,
    claims,
    sign_token,
    forged_signer,
):
    api, session_factory = client

    token = sign_token(
        claims,
        custom_signer=forged_signer,
    )

    response = login(api, token)

    assert response.status_code == 401

    assert token not in response.text

    assert database_counts(session_factory) == (
        0, 0, 0, 0, 0
    )


def test_expired_token_api_rejected(
    client,
    claims,
    sign_token,
):
    api, session_factory = client

    now = int(time.time())

    claims["iat"] = now - 600
    claims["exp"] = now - 300

    response = login(
        api,
        sign_token(claims),
    )

    assert response.status_code == 401

    assert database_counts(session_factory) == (
        0, 0, 0, 0, 0
    )


def test_returning_signed_native_patient(
    client,
    claims,
    sign_token,
):
    api, session_factory = client

    first = login(
        api,
        sign_token(claims),
    )

    assert first.status_code == 200

    changed = dict(claims)

    changed["name"] = "Updated Google Name"

    changed["email"] = (
        f"changed-{uuid4().hex}@example.com"
    )

    second = login(
        api,
        sign_token(changed),
    )

    assert second.status_code == 200

    first_data = first.json()
    second_data = second.json()

    assert first_data["user"]["id"] == (
        second_data["user"]["id"]
    )

    assert second_data["user"]["email"] == (
        claims["email"]
    )

    assert first_data["session_id"] != (
        second_data["session_id"]
    )

    assert database_counts(session_factory) == (
        1, 1, 2, 2, 0
    )