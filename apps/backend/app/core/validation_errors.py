
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


# Only known request locations and schema fields
# may appear in public validation responses.
SAFE_LOCATION_NAMES = frozenset({
    "body",
    "query",
    "path",
    "header",
    "cookie",
    "full_name",
    "email",
    "password",
    "refresh_token",
    "provider",
    "id_token",
    "access_token",
    "state",
    "code",
    "code_challenge",
    "code_verifier",
    "error",
    "role",
    "username",
    "grant_type",
    "scope",
    "client_id",
    "client_secret",
    "name",
    "dosage",
    "condition",
    "instructions",
    "start_date",
    "end_date",
    "scheduled_time",
    "timezone_name",
    "timezone",
    "times",
    "start",
    "end",
    "important",
    "days_of_week",
    "scheduled_for",
    "status",
    "notes",
    "caregiver_email",
    "relationship_type",
    "medication_id",
    "schedule_id",
    "patient_id",
    "caregiver_id",
    "invitation_id",
    "alert_id",
    "unacknowledged_only",
    "request_id",
    "day",
    "time",
    "outcome",
    "taken_at",
    "recorded_at",
    "approximate",
    "expected_version",
    "reason",
    "connection_id",
    "action",
    "clinic_name",
    "confirm",
})


# Never return raw Pydantic messages because custom
# validators may include submitted values.
SAFE_ERROR_MESSAGES = {
    "missing": "Required field is missing",
    "extra_forbidden": "Unexpected field is not allowed",
    "string_type": "Value must be a string",
    "string_too_short": "Value is too short",
    "string_too_long": "Value is too long",
    "string_pattern_mismatch": "Value has an invalid format",
    "int_type": "Value must be an integer",
    "int_parsing": "Value must be a valid integer",
    "int_from_float": "Value must be a whole number",
    "bool_type": "Value must be a boolean",
    "bool_parsing": "Value must be a valid boolean",
    "list_type": "Value must be a list",
    "dict_type": "Value must be an object",
    "model_type": "Value must be an object",
    "model_attributes_type": "Value must be an object",
    "uuid_type": "Value must be a UUID",
    "uuid_parsing": "Value must be a valid UUID",
    "uuid_version": "UUID version is invalid",
    "date_type": "Value must be a date",
    "date_parsing": "Value must be a valid date",
    "date_from_datetime_parsing": "Value must be a valid date",
    "date_from_datetime_inexact": "Value must be a date",
    "datetime_type": "Value must be a datetime",
    "datetime_parsing": "Value must be a valid datetime",
    "datetime_from_date_parsing": "Value must be a valid datetime",
    "time_type": "Value must be a time",
    "time_parsing": "Value must be a valid time",
    "timezone_aware": "Value must include a timezone",
    "timezone_naive": "Value must not include a timezone",
    "enum": "Value is not an allowed option",
    "literal_error": "Value is not an allowed option",
    "json_invalid": "Request contains invalid JSON",
    "greater_than": "Value is below the permitted range",
    "greater_than_equal": "Value is below the permitted range",
    "less_than": "Value exceeds the permitted range",
    "less_than_equal": "Value exceeds the permitted range",
    "too_short": "Value contains too few items",
    "too_long": "Value contains too many items",
    "value_error": "Value does not satisfy validation rules",
    "assertion_error": "Value does not satisfy validation rules",
}


def sanitize_validation_error(error: dict) -> dict:
    """Convert a validation error into a safe public response."""

    raw_type = error.get("type")

    if (
        isinstance(raw_type, str)
        and raw_type in SAFE_ERROR_MESSAGES
    ):
        error_type = raw_type
        message = SAFE_ERROR_MESSAGES[raw_type]
    else:
        error_type = "validation_error"
        message = "Invalid request value"

    raw_location = error.get("loc", ())

    if not isinstance(raw_location, (tuple, list)):
        raw_location = ()

    location = []

    for index, part in enumerate(raw_location):

        # Extra field names originate from the request.
        # Never reflect the unexpected field name.
        if (
            error_type == "extra_forbidden"
            and index == len(raw_location) - 1
        ):
            location.append("unknown_field")

        elif (
            isinstance(part, str)
            and part in SAFE_LOCATION_NAMES
        ):
            location.append(part)

        elif type(part) is int and part >= 0:
            location.append(part)

        else:
            location.append("unknown_field")

    return {
        "type": error_type,
        "loc": location,
        "msg": message,
    }


async def request_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return validation feedback without rejected input values."""

    raw_errors = exc.errors()

    if (
        request.url.path == "/auth/register"
        and request.method == "POST"
    ):
        body = exc.body

        selected_schema = (
            "UnifiedRegistrationRequest"
            if isinstance(body, dict)
            and ("name" in body or "role" in body)
            else "UserCreate"
        )

        normalized_errors = []

        for error in raw_errors:
            location = error.get("loc", ())

            if (
                isinstance(location, (tuple, list))
                and len(location) >= 2
                and location[0] == "body"
                and location[1] in (
                    "UserCreate",
                    "UnifiedRegistrationRequest",
                )
            ):
                if location[1] != selected_schema:
                    continue

                error = {
                    **error,
                    "loc": (
                        "body",
                        *location[2:],
                    ),
                }

            normalized_errors.append(error)

        if normalized_errors:
            raw_errors = normalized_errors

    errors = [
        sanitize_validation_error(error)
        for error in raw_errors
    ]


    headers = {}

    if request.url.path.startswith("/auth/"):
        headers = {
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
        }

    if request.url.path.startswith("/auth/social/"):
        headers["Referrer-Policy"] = "no-referrer"

    return JSONResponse(
        status_code=422,
        content={"detail": errors},
        headers=headers,
    )
