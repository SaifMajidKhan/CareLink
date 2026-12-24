import logging
from uuid import UUID
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from starlette.concurrency import run_in_threadpool

from app.database import SessionLocal
from app.core.rate_limit_config import (
    RateLimitOperation,
)
from app.services.rate_limit_service import (
    consume_rate_limit,
    consume_login_account_rate_limit,
    consume_connection_request_rate_limit,
)


logger = logging.getLogger(__name__)


RATE_LIMITED_OPERATIONS = {
    ("POST", "/auth/login"):
        RateLimitOperation.LOGIN,

    ("POST", "/auth/register"):
        RateLimitOperation.REGISTER,

    ("POST", "/auth/register/caregiver"):
        RateLimitOperation.REGISTER,

    ("POST", "/auth/refresh"):
        RateLimitOperation.REFRESH,

    ("GET", "/auth/providers"):
        RateLimitOperation.PROVIDERS,

    ("POST", "/auth/social/{provider}/start"):
        RateLimitOperation.SOCIAL_START,

    ("GET", "/auth/social/{provider}/callback"):
        RateLimitOperation.SOCIAL_CALLBACK,

    ("POST", "/auth/social/exchange"):
        RateLimitOperation.SOCIAL_EXCHANGE,

    ("POST", "/auth/social/google/native"):
        RateLimitOperation.SOCIAL_NATIVE,

    ("POST", "/auth/social/facebook/native"):
        RateLimitOperation.SOCIAL_NATIVE,
}


PRIVATE_HEADERS = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "Referrer-Policy": "no-referrer",
}


def rate_limit_error_responses():
    error_content = {
        "application/json": {
            "schema": {
                "type": "object",
                "required": ["detail"],
                "properties": {
                    "detail": {
                        "type": "string",
                    },
                },
                "additionalProperties": False,
            },
        },
    }

    private_headers = {
        name: {
            "schema": {
                "type": "string",
            },
        }
        for name in PRIVATE_HEADERS
    }

    return {
        429: {
            "description": "Too many requests",
            "headers": {
                **private_headers,
                "Retry-After": {
                    "description": (
                        "Seconds until the next "
                        "rate limit window"
                    ),
                    "schema": {
                        "type": "integer",
                        "minimum": 1,
                    },
                },
            },
            "content": error_content,
        },
        503: {
            "description": (
                "Authentication temporarily unavailable"
            ),
            "headers": private_headers,
            "content": error_content,
        },
    }


def consume_request_allowance(
    operation: RateLimitOperation,
    client_address: str | None,
):
    # Deliberately independent of get_db().
    with SessionLocal() as db:
        return consume_rate_limit(
            db,
            operation,
            client_address,
        )

def enforce_login_account_rate_limit(
    email: str,
) -> None:
    try:
        with SessionLocal() as db:
            decision = consume_login_account_rate_limit(
                db,
                email,
            )

    except Exception:
        logger.error(
            "Authentication account rate limit unavailable"
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Authentication temporarily unavailable"
            ),
            headers=PRIVATE_HEADERS,
        ) from None

    if not decision.allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests",
            headers={
                **PRIVATE_HEADERS,
                "Retry-After": str(
                    decision.retry_after
                ),
            },
        )

def enforce_connection_request_rate_limit(
    actor_id: UUID,
) -> None:
    try:
        with SessionLocal() as db:
            decision = consume_connection_request_rate_limit(
                db,
                actor_id,
            )

    except Exception:
        logger.error(
            "Connection request rate limiter unavailable"
        )

        raise HTTPException(
            status_code=503,
            detail="Connection requests temporarily unavailable",
            headers=PRIVATE_HEADERS,
        ) from None

    if not decision.allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests",
            headers={
                **PRIVATE_HEADERS,
                "Retry-After": str(
                    decision.retry_after
                ),
            },
        )

class RateLimitedAuthRoute(APIRoute):

    def __init__(
        self,
        path,
        endpoint,
        **kwargs,
    ):
        methods = kwargs.get("methods") or ["GET"]

        self.rate_limit_operation = next(
            (
                RATE_LIMITED_OPERATIONS[
                    (method.upper(), path)
                ]
                for method in methods
                if (method.upper(), path)
                in RATE_LIMITED_OPERATIONS
            ),
            None,
        )

        if self.rate_limit_operation is not None:
            responses = dict(
                kwargs.get("responses") or {}
            )

            for code, response in (
                rate_limit_error_responses().items()
            ):
                responses.setdefault(code, response)

            kwargs["responses"] = responses

        super().__init__(
            path,
            endpoint,
            **kwargs,
        )

    def get_route_handler(self):
        original_handler = (
            super().get_route_handler()
        )

        operation = self.rate_limit_operation

        if operation is None:
            return original_handler

        async def rate_limited_handler(
            request: Request,
        ):
            client_address = (
                request.client.host
                if request.client is not None
                else None
            )

            try:
                decision = await run_in_threadpool(
                    consume_request_allowance,
                    operation,
                    client_address,
                )

            except Exception:
                # Never log request credentials,
                # SQL parameters or exception details.
                logger.error(
                    "Authentication rate limit unavailable"
                )

                return JSONResponse(
                    status_code=503,
                    content={
                        "detail": (
                            "Authentication temporarily "
                            "unavailable"
                        ),
                    },
                    headers=PRIVATE_HEADERS,
                )

            if not decision.allowed:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Too many requests",
                    },
                    headers={
                        **PRIVATE_HEADERS,
                        "Retry-After": str(
                            decision.retry_after
                        ),
                    },
                )

            return await original_handler(request)

        return rate_limited_handler