from http import HTTPStatus
import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.errors import APIErrorResponse, ErrorDetail, ValidationIssue


logger = logging.getLogger(__name__)


class APIException(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        if status_code < 400 or status_code > 599:
            raise ValueError("API errors must use an HTTP error status code")
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


async def handle_api_exception(
    _request: Request,
    exception: APIException,
) -> JSONResponse:
    return JSONResponse(
        status_code=exception.status_code,
        content=APIErrorResponse(
            error=ErrorDetail(code=exception.code, message=exception.message)
        ).model_dump(mode="json"),
    )


async def handle_validation_exception(
    _request: Request,
    exception: RequestValidationError,
) -> JSONResponse:
    issues = [
        ValidationIssue(field=list(error["loc"]), code=error["type"])
        for error in exception.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=APIErrorResponse(
            error=ErrorDetail(
                code="request_validation_error",
                message="Request validation failed",
                details=issues,
            )
        ).model_dump(mode="json"),
    )


async def handle_http_exception(
    _request: Request,
    exception: StarletteHTTPException,
) -> JSONResponse:
    try:
        phrase = HTTPStatus(exception.status_code).phrase
    except ValueError:
        phrase = "Request failed"
    code = {
        404: "not_found",
        405: "method_not_allowed",
    }.get(exception.status_code, "http_error")
    return JSONResponse(
        status_code=exception.status_code,
        content=APIErrorResponse(
            error=ErrorDetail(code=code, message=phrase)
        ).model_dump(mode="json"),
        headers=exception.headers,
    )


async def handle_unexpected_exception(
    _request: Request,
    exception: Exception,
) -> JSONResponse:
    logger.error("Unhandled API exception type=%s", type(exception).__name__)
    return JSONResponse(
        status_code=500,
        content=APIErrorResponse(
            error=ErrorDetail(
                code="internal_error",
                message="An unexpected error occurred",
            )
        ).model_dump(mode="json"),
    )
