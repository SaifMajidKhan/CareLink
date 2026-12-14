
import hashlib
import re

import pytest

from app.core.social_tokens import (
    SOCIAL_FLOW_LIFETIME_SECONDS,
    SOCIAL_HANDOFF_LIFETIME_SECONDS,
    generate_social_token,
    is_valid_social_token,
    hash_social_token,
    verify_social_token,
    create_pkce_challenge,
    verify_pkce_challenge,
)


def test_flow_lifetime():
    assert SOCIAL_FLOW_LIFETIME_SECONDS == 600


def test_handoff_lifetime():
    assert SOCIAL_HANDOFF_LIFETIME_SECONDS == 90


def test_generated_token_format():
    token = generate_social_token()

    assert len(token) == 43
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
    assert is_valid_social_token(token)


def test_generated_tokens_are_unique():
    tokens = {
        generate_social_token()
        for _ in range(1000)
    }

    assert len(tokens) == 1000


@pytest.mark.parametrize(
    "token",
    [
        None,
        123,
        b"a" * 43,
        "",
        "a" * 42,
        "a" * 44,
        "a" * 42 + "=",
        "a" * 42 + "/",
        "a" * 42 + "+",
        "a" * 42 + " ",
        "a" * 43 + "\n",
        "é" * 43,
    ],
)
def test_invalid_token_format(token):
    assert not is_valid_social_token(token)


def test_token_hash_matches_sha256():
    token = generate_social_token()

    expected = hashlib.sha256(
        token.encode("ascii")
    ).hexdigest()

    assert hash_social_token(token) == expected
    assert len(expected) == 64


@pytest.mark.parametrize(
    "token",
    [None, "", "short", "a" * 44],
)
def test_invalid_token_cannot_be_hashed(token):
    with pytest.raises(ValueError):
        hash_social_token(token)


def test_correct_token_verification():
    token = generate_social_token()

    assert verify_social_token(
        token,
        hash_social_token(token),
    )


def test_wrong_token_verification():
    token = generate_social_token()

    assert not verify_social_token(
        generate_social_token(),
        hash_social_token(token),
    )


@pytest.mark.parametrize(
    "digest",
    [None, "", "a" * 63, "a" * 65, "z" * 64],
)
def test_invalid_digest_rejected(digest):
    assert not verify_social_token(
        generate_social_token(),
        digest,
    )


def test_rfc7636_pkce_vector():
    verifier = (
        "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    )

    expected = (
        "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
    )

    assert create_pkce_challenge(verifier) == expected

    assert verify_pkce_challenge(
        verifier,
        expected,
    )


@pytest.mark.parametrize(
    "verifier",
    [
        "a" * 43,
        "a" * 64,
        "a" * 128,
        "a" * 39 + "-._~",
    ],
)
def test_valid_pkce_verifier(verifier):
    challenge = create_pkce_challenge(verifier)

    assert len(challenge) == 43

    assert is_valid_social_token(challenge)

    assert verify_pkce_challenge(
        verifier,
        challenge,
    )


@pytest.mark.parametrize(
    "verifier",
    [
        None,
        123,
        "",
        "a" * 42,
        "a" * 129,
        "a" * 42 + " ",
        "a" * 42 + "=",
        "a" * 42 + "/",
        "a" * 42 + "+",
        "é" * 43,
    ],
)
def test_invalid_pkce_verifier(verifier):
    with pytest.raises(ValueError):
        create_pkce_challenge(verifier)


def test_wrong_pkce_verifier_rejected():
    verifier = generate_social_token()

    challenge = create_pkce_challenge(verifier)

    assert not verify_pkce_challenge(
        generate_social_token(),
        challenge,
    )


@pytest.mark.parametrize(
    "challenge",
    [None, "", "a" * 42, "a" * 44, "!" * 43],
)
def test_invalid_pkce_challenge_rejected(challenge):
    assert not verify_pkce_challenge(
        generate_social_token(),
        challenge,
    )
