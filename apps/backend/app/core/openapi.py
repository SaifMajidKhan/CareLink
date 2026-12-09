
from fastapi import FastAPI


def configure_openapi(app: FastAPI) -> None:
    """Synchronize validation error schemas with runtime responses."""

    original_openapi = app.openapi

    def custom_openapi():
        specification = original_openapi()

        schemas = specification.get(
            "components", {}
        ).get("schemas", {})

        validation_error = schemas.get("ValidationError")

        if validation_error is not None:
            properties = validation_error["properties"]

            properties.pop("input", None)
            properties.pop("ctx", None)

            validation_error["required"] = [
                "loc",
                "msg",
                "type",
            ]

            validation_error["additionalProperties"] = False

        http_validation_error = schemas.get(
            "HTTPValidationError"
        )

        if http_validation_error is not None:
            http_validation_error["required"] = ["detail"]
            http_validation_error["additionalProperties"] = False

        # Some endpoints also return controlled business-rule
        # HTTP 422 errors containing a string detail.
        schemas["BusinessRuleError"] = {
            "title": "BusinessRuleError",
            "type": "object",
            "properties": {
                "detail": {
                    "type": "string",
                },
            },
            "required": ["detail"],
            "additionalProperties": False,
        }

        for path in specification.get("paths", {}).values():
            for operation in path.values():
                if not isinstance(operation, dict):
                    continue

                response = operation.get(
                    "responses", {}
                ).get("422")

                if response is None:
                    continue

                media_type = response.get(
                    "content", {}
                ).get("application/json", {})

                schema = media_type.get("schema")

                if schema == {
                    "$ref": (
                        "#/components/schemas/"
                        "HTTPValidationError"
                    )
                }:
                    media_type["schema"] = {
                        "oneOf": [
                            {
                                "$ref": (
                                    "#/components/schemas/"
                                    "HTTPValidationError"
                                ),
                            },
                            {
                                "$ref": (
                                    "#/components/schemas/"
                                    "BusinessRuleError"
                                ),
                            },
                        ],
                    }

                    response["description"] = (
                        "Request validation or business-rule error"
                    )

        app.openapi_schema = specification

        return specification

    app.openapi = custom_openapi
