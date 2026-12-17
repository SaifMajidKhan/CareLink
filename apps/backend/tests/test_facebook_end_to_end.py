
import time

from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest

from sqlalchemy import func, select

from app.core.social_tokens import (
    generate_social_token,
    create_pkce_challenge,
)

from app.models import (
    User,
    SocialIdentity,
    SocialFlow,
    AuthSession,
    AuthRefreshToken,
)

from tests.test_registration import client


APP_ID = "123456789"
APP_SECRET = "synthetic-facebook-secret"

TOKEN = "synthetic-facebook-user-access-token"
CODE = "synthetic-facebook-authorization-code"

BASE = "/auth/social/facebook"


@pytest.fixture
def configured_facebook(monkeypatch):
    settings = {
        "FACEBOOK_APP_ID": APP_ID,
        "FACEBOOK_APP_SECRET": APP_SECRET,
        "FACEBOOK_GRAPH_VERSION": "v99.0",
        "PUBLIC_API_URL": "https://api.example.com",
    }

    for name, value in settings.items():
        monkeypatch.setenv(name, value)


@pytest.fixture
def provider_data():
    subject = str(uuid4().int)
    email = f"{uuid4().hex}@example.com"
    now = int(time.time())

    return {
        "debug": {
            "is_valid": True,
            "app_id": APP_ID,
            "type": "USER",
            "user_id": subject,
            "expires_at": now + 3600,
            "data_access_expires_at": now + 7200,
        },
        "profile": {
            "id": subject,
            "name": "Facebook Test Patient",
            "email": email,
        },
    }


@pytest.fixture
def graph(
    configured_facebook,
    provider_data,
    monkeypatch,
):
    calls = []

    def handler(request):
        calls.append(request.url.path)

        assert request.url.host == "graph.facebook.com"

        if request.url.path.endswith(
            "/oauth/access_token"
        ):
            assert request.url.params["code"] == CODE

            assert (
                request.url.params["client_secret"]
                == APP_SECRET
            )

            return httpx.Response(
                200,
                json={"access_token": TOKEN},
            )

        if request.url.path.endswith("/debug_token"):
            assert (
                request.url.params["input_token"]
                == TOKEN
            )

            assert (
                request.headers["Authorization"]
                == f"Bearer {APP_ID}|{APP_SECRET}"
            )

            return httpx.Response(
                200,
                json={"data": provider_data["debug"]},
            )

        if request.url.path.endswith("/me"):
            assert (
                request.headers["Authorization"]
                == f"Bearer {TOKEN}"
            )

            assert "appsecret_proof" in request.url.params

            return httpx.Response(
                200,
                json=provider_data["profile"],
            )

        pytest.fail("Unexpected external HTTP request")

    original_client = httpx.Client

    def mock_client(*args, **kwargs):
        kwargs["transport"] = (
            httpx.MockTransport(handler)
        )

        return original_client(*args, **kwargs)

    monkeypatch.setattr(
        httpx,
        "Client",
        mock_client,
    )

    return calls


def counts(session_factory):
    with session_factory() as db:
        return tuple(
            db.scalar(
                select(func.count()).select_from(model)
            )
            for model in (
                User,
                SocialIdentity,
                AuthSession,
                AuthRefreshToken,
                SocialFlow,
            )
        )


def start_browser(api):
    verifier = generate_social_token()

    response = api.post(
        f"{BASE}/start",
        json={
            "code_challenge": (
                create_pkce_challenge(verifier)
            ),
        },
    )

    assert response.status_code == 200

    body = response.json()

    authorization = urlsplit(
        body["authorization_url"]
    )

    assert authorization.netloc == "www.facebook.com"

    assert parse_qs(
        authorization.query
    )["state"] == [body["state"]]

    return body["state"], verifier


def callback(api, state):
    return api.get(
        f"{BASE}/callback",
        params={
            "state": state,
            "code": CODE,
        },
        follow_redirects=False,
    )


def exchange(api, state, code, verifier):
    return api.post(
        "/auth/social/exchange",
        json={
            "state": state,
            "code": code,
            "code_verifier": verifier,
        },
    )


def native(api):
    return api.post(
        f"{BASE}/native",
        json={"access_token": TOKEN},
    )


def assert_private(response):
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"
    assert response.headers["referrer-policy"] == "no-referrer"


def assert_authenticated(api, response):
    assert response.status_code == 200
    assert_private(response)

    body = response.json()

    assert body["user"]["role"] == "patient"

    assert body["token"] == body["access_token"]

    me = api.get(
        "/me",
        headers={
            "Authorization": (
                f"Bearer {body['access_token']}"
            ),
        },
    )

    assert me.status_code == 200

    assert me.json()["id"] == body["user"]["id"]

    return body


def test_native_full_pipeline(client, graph):
    api, session_factory = client

    response = native(api)

    assert_authenticated(api, response)

    assert counts(session_factory) == (
        1, 1, 1, 1, 0
    )

    assert graph == [
        "/v99.0/debug_token",
        "/v99.0/me",
    ]


def test_browser_full_pipeline(client, graph):
    api, session_factory = client

    state, verifier = start_browser(api)

    assert counts(session_factory) == (
        0, 0, 0, 0, 1
    )

    response = callback(api, state)

    assert response.status_code == 303
    assert_private(response)

    location = urlsplit(
        response.headers["location"]
    )

    assert location.scheme == "carelink"
    assert location.netloc == "auth"
    assert location.path == "/callback"

    query = parse_qs(location.query)

    assert query["state"] == [state]
    assert "error" not in query
    assert "access_token" not in query
    assert "refresh_token" not in query

    handoff = query["code"][0]

    assert counts(session_factory) == (
        1, 1, 0, 0, 1
    )

    wrong = exchange(
        api,
        state,
        handoff,
        generate_social_token(),
    )

    assert wrong.status_code == 401

    result = exchange(
        api,
        state,
        handoff,
        verifier,
    )

    assert_authenticated(api, result)

    replay = exchange(
        api,
        state,
        handoff,
        verifier,
    )

    assert replay.status_code == 401

    assert counts(session_factory) == (
        1, 1, 1, 1, 1
    )

    assert graph == [
        "/v99.0/oauth/access_token",
        "/v99.0/debug_token",
        "/v99.0/me",
    ]

    with session_factory() as db:
        flow = db.scalar(select(SocialFlow))

        assert flow.status == "consumed"
        assert flow.nonce is None
        assert flow.provider_verifier is None
        assert flow.handoff_digest is None


@pytest.mark.parametrize(
    "native_first",
    [True, False],
)
def test_account_continuity(
    client,
    graph,
    native_first,
):
    api, session_factory = client

    def browser():
        state, verifier = start_browser(api)

        response = callback(api, state)

        assert response.status_code == 303

        query = parse_qs(
            urlsplit(
                response.headers["location"]
            ).query
        )

        return exchange(
            api,
            state,
            query["code"][0],
            verifier,
        )

    if native_first:
        first = native(api)
        second = browser()

    else:
        first = browser()
        second = native(api)

    first_body = assert_authenticated(api, first)
    second_body = assert_authenticated(api, second)

    assert (
        first_body["user"]["id"]
        == second_body["user"]["id"]
    )

    assert (
        first_body["session_id"]
        != second_body["session_id"]
    )

    assert counts(session_factory) == (
        1, 1, 2, 2, 1
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("is_valid", False),
        ("app_id", "different-application"),
        ("type", "APP"),
        ("expires_at", 0),
    ],
)
def test_native_rejects_invalid_identity(
    client,
    graph,
    provider_data,
    field,
    value,
):
    api, session_factory = client

    provider_data["debug"][field] = value

    response = native(api)

    assert response.status_code == 401
    assert_private(response)

    assert counts(session_factory) == (
        0, 0, 0, 0, 0
    )

    assert graph == [
        "/v99.0/debug_token"
    ]


def test_native_rejects_profile_mismatch(
    client,
    graph,
    provider_data,
):
    api, session_factory = client

    provider_data["profile"]["id"] = (
        "different-subject"
    )

    response = native(api)

    assert response.status_code == 401

    assert counts(session_factory) == (
        0, 0, 0, 0, 0
    )


def test_browser_verification_failure(
    client,
    graph,
    provider_data,
):
    api, session_factory = client

    provider_data["debug"]["is_valid"] = False

    state, verifier = start_browser(api)

    response = callback(api, state)

    assert response.status_code == 303

    query = parse_qs(
        urlsplit(
            response.headers["location"]
        ).query
    )

    assert query["state"] == [state]
    assert "error" in query
    assert "code" not in query

    assert counts(session_factory) == (
        0, 0, 0, 0, 1
    )

    with session_factory() as db:
        flow = db.scalar(select(SocialFlow))

        assert flow.status == "failed"
        assert flow.nonce is None
        assert flow.provider_verifier is None
        assert flow.handoff_digest is None


def test_cross_provider_callback_rejected(
    client,
    graph,
):
    api, session_factory = client

    state, verifier = start_browser(api)

    response = api.get(
        "/auth/social/google/callback",
        params={
            "state": state,
            "code": CODE,
        },
        follow_redirects=False,
    )

    assert response.status_code == 400

    assert graph == []

    with session_factory() as db:
        flow = db.scalar(select(SocialFlow))

        assert flow.provider == "facebook"
        assert flow.status == "pending"

    assert counts(session_factory) == (
        0, 0, 0, 0, 1
    )


def test_browser_callback_replay(
    client,
    graph,
):
    api, session_factory = client

    state, verifier = start_browser(api)

    first = callback(api, state)

    assert first.status_code == 303

    original_calls = list(graph)

    second = callback(api, state)

    assert second.status_code == 400

    assert graph == original_calls

    assert counts(session_factory) == (
        1, 1, 0, 0, 1
    )
