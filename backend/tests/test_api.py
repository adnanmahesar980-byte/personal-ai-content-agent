from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import get_database
from app.api.errors import APIException
from app.database import SQLiteDatabase
from app.main import create_app


def test_api_exception_uses_standard_error_envelope():
    test_app = create_app(serve_frontend=False)

    @test_app.get("/test-conflict")
    def conflict():
        raise APIException(409, "conflict", "Resource already exists")

    response = TestClient(test_app).get("/test-conflict")

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "conflict",
            "message": "Resource already exists",
            "details": None,
        }
    }


def test_validation_error_is_structured_without_echoing_input():
    class TestPayload(BaseModel):
        model_config = ConfigDict(extra="forbid")

        title: str = Field(min_length=2)

    test_app = create_app(serve_frontend=False)

    @test_app.post("/test-validation")
    def validate_payload(payload: TestPayload):
        return payload

    secret_value = "do-not-return-this-value"
    response = TestClient(test_app).post(
        "/test-validation",
        json={"title": "x", "private": secret_value},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_error"
    assert "private" in str(response.json())
    assert secret_value not in response.text


def test_http_errors_do_not_expose_detail():
    test_app = create_app(serve_frontend=False)

    @test_app.get("/test-not-found")
    def not_found():
        raise HTTPException(status_code=404, detail="sensitive internal detail")

    response = TestClient(test_app).get("/test-not-found")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert "sensitive internal detail" not in response.text


def test_unexpected_error_is_generic_and_does_not_expose_exception():
    test_app = create_app(serve_frontend=False)

    @test_app.get("/test-crash")
    def crash():
        raise RuntimeError("sensitive exception detail")

    response = TestClient(test_app, raise_server_exceptions=False).get("/test-crash")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "sensitive exception detail" not in response.text


def test_database_dependency_returns_app_database():
    test_app = create_app(serve_frontend=False)

    @test_app.get("/test-database")
    def get_test_database(
        database: Annotated[SQLiteDatabase, Depends(get_database)],
    ):
        return {"database_type": type(database).__name__}

    response = TestClient(test_app).get("/test-database")

    assert response.status_code == 200
    assert response.json() == {"database_type": "SQLiteDatabase"}


def test_ai_provider_settings_never_return_the_api_key():
    response = TestClient(create_app(serve_frontend=False)).get(
        "/api/settings/ai-provider"
    )

    assert response.status_code == 200
    assert set(response.json()) == {"provider", "model", "configured"}
    assert "api_key" not in response.json()


def test_out_of_scope_productivity_routes_are_not_registered():
    client = TestClient(create_app(serve_frontend=False))

    for route in (
        "/api/tasks",
        "/api/daily-plans",
        "/api/achievements",
        "/api/daily-reports",
        "/api/notifications",
        "/api/scheduler/runs",
        "/api/workflows/daily",
    ):
        assert client.get(route).status_code == 404
