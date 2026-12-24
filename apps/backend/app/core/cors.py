
import os
import re

from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


CORS_ALLOWED_METHODS = [
    "GET",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
]

CORS_ALLOWED_HEADERS = [
    "Authorization",
    "Content-Type",
]

CORS_MAX_AGE = 600

CORS_EXPOSED_HEADERS = [
    "Retry-After",
]


def validate_origin(origin: str) -> str:
    """Validate an explicit HTTP or HTTPS origin."""

    if (
        "*" in origin
        or "\\" in origin
        or any(character.isspace() for character in origin)
    ):
        raise RuntimeError(
            "Invalid CORS origin configuration"
        )

    try:
        parsed = urlsplit(origin)

        # Accessing port also validates its range.
        port = parsed.port

    except ValueError:
        raise RuntimeError(
            "Invalid CORS origin configuration"
        ) from None

    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or "?" in origin
        or "#" in origin
        or port == 0
    ):
        raise RuntimeError(
            "Invalid CORS origin configuration"
        )

    hostname = parsed.hostname

    # Restrict origins to ordinary DNS names,
    # IPv4 addresses and localhost.
    if not re.fullmatch(
        r"[a-z0-9.-]+",
        hostname,
    ):
        raise RuntimeError(
            "Invalid CORS origin configuration"
        )

    canonical_origin = (
        f"{parsed.scheme}://{hostname}"
    )

    if port is not None:
        if not (
            (parsed.scheme == "http" and port == 80)
            or
            (parsed.scheme == "https" and port == 443)
        ):
            canonical_origin += f":{port}"

    if origin != canonical_origin:
        raise RuntimeError(
            "CORS origins must use canonical format"
        )

    return canonical_origin


def get_allowed_origins() -> list[str]:
    """
    Read explicitly approved browser origins.

    Missing or empty configuration denies
    cross-origin permissions by default.
    """

    raw_origins = os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "",
    )

    if not raw_origins.strip():
        return []

    origins = []

    for value in raw_origins.split(","):
        origin = validate_origin(
            value.strip()
        )

        if origin not in origins:
            origins.append(origin)

    return origins


def configure_cors(app: FastAPI) -> None:
    """Install CareLink's restricted CORS policy."""

    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_allowed_origins(),
        allow_credentials=False,
        allow_methods=CORS_ALLOWED_METHODS,
        allow_headers=CORS_ALLOWED_HEADERS,
        expose_headers=CORS_EXPOSED_HEADERS,
        max_age=CORS_MAX_AGE,
    )
