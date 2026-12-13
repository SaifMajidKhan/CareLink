
from dataclasses import dataclass, field
from json import JSONDecodeError

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.schemas.user import UnifiedLoginRequest


@dataclass(frozen=True)
class LoginCredentials:
    email: str
    password: str = field(repr=False)
    unified: bool = False


async def parse_login_request(
    request: Request,
) -> LoginCredentials:
    """Accept JSON and legacy OAuth2 form credentials."""

    content_type = (
        request.headers.get("content-type", "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )

    if content_type == "application/json":
        try:
            body = await request.json()

        except (JSONDecodeError, UnicodeDecodeError):
            raise RequestValidationError([
                {
                    "type": "json_invalid",
                    "loc": ("body",),
                }
            ]) from None

        try:
            data = UnifiedLoginRequest.model_validate(body)

        except ValidationError as exc:
            errors = [
                {
                    "type": error["type"],
                    "loc": (
                        "body",
                        *error["loc"],
                    ),
                }
                for error in exc.errors()
            ]

            raise RequestValidationError(errors) from None

        return LoginCredentials(
            email=str(data.email),
            password=data.password.get_secret_value(),
            unified=True,
        )

    if content_type in (
        "application/x-www-form-urlencoded",
        "multipart/form-data",
        "",
    ):
        async with request.form() as form:
            username = form.get("username")
            password = form.get("password")
            grant_type = form.get("grant_type")

            errors = []

            for name, value in (
                ("username", username),
                ("password", password),
            ):
                if value is None or value == "":
                    errors.append({
                        "type": "missing",
                        "loc": ("body", name),
                    })

                elif not isinstance(value, str):
                    errors.append({
                        "type": "string_type",
                        "loc": ("body", name),
                    })

            if grant_type not in (
                None,
                "",
                "password",
            ):
                errors.append({
                    "type": "string_pattern_mismatch",
                    "loc": ("body", "grant_type"),
                })

            if errors:
                raise RequestValidationError(errors)

            return LoginCredentials(
                email=username,
                password=password,
                unified=False,
            )

    raise RequestValidationError([
        {
            "type": "value_error",
            "loc": ("body",),
        }
    ])
