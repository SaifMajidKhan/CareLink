
from app.main import app


def test_validation_error_schema_contains_only_safe_fields():
    schemas = app.openapi()["components"]["schemas"]

    schema = schemas["ValidationError"]

    assert set(schema["properties"]) == {
        "loc",
        "msg",
        "type",
    }

    assert set(schema["required"]) == {
        "loc",
        "msg",
        "type",
    }

    assert schema["additionalProperties"] is False


def test_http_validation_error_schema_requires_detail():
    schemas = app.openapi()["components"]["schemas"]

    schema = schemas["HTTPValidationError"]

    assert set(schema["properties"]) == {"detail"}
    assert schema["required"] == ["detail"]
    assert schema["additionalProperties"] is False

    assert schema["properties"]["detail"]["items"] == {
        "$ref": "#/components/schemas/ValidationError",
    }


def test_business_rule_error_schema():
    schemas = app.openapi()["components"]["schemas"]

    schema = schemas["BusinessRuleError"]

    assert schema["properties"] == {
        "detail": {
            "type": "string",
        },
    }

    assert schema["required"] == ["detail"]
    assert schema["additionalProperties"] is False


def test_registration_422_documents_safe_error_formats():
    response = app.openapi()["paths"][
        "/auth/register"
    ]["post"]["responses"]["422"]

    schema = response["content"][
        "application/json"
    ]["schema"]

    assert schema["oneOf"] == [
        {
            "$ref": (
                "#/components/schemas/HTTPValidationError"
            ),
        },
        {
            "$ref": (
                "#/components/schemas/BusinessRuleError"
            ),
        },
    ]


def test_all_documented_validation_responses_are_updated():
    specification = app.openapi()

    checked = 0

    for path in specification["paths"].values():
        for operation in path.values():
            if not isinstance(operation, dict):
                continue

            response = operation.get(
                "responses", {}
            ).get("422")

            if response is None:
                continue

            schema = response["content"][
                "application/json"
            ]["schema"]

            references = {
                item["$ref"]
                for item in schema["oneOf"]
            }

            assert references == {
                "#/components/schemas/HTTPValidationError",
                "#/components/schemas/BusinessRuleError",
            }

            checked += 1

    assert checked > 0


def test_openapi_generation_is_repeatable():
    first = app.openapi()
    second = app.openapi()

    assert first == second

    assert first["info"]["version"] == "0.2.0"

    methods = {
        "get",
        "post",
        "patch",
        "delete",
        "put",
        "head",
        "options",
        "trace",
    }

    operations = sum(
        method in methods
        for path in first["paths"].values()
        for method in path
    )

    assert operations == 29
