"""The one place where domain errors become HTTP responses.

Responses carry a stable code that the frontend translates, never a message built from
user input.
"""

# third-party imports
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

# local imports
from app.domain.errors import (
    DomainError,
    InvalidCredential,
    InvalidInput,
    InvalidState,
    NotAllowed,
    NotFound,
    RateLimited,
    Unavailable,
)

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    InvalidCredential: status.HTTP_401_UNAUTHORIZED,
    InvalidInput: status.HTTP_422_UNPROCESSABLE_CONTENT,
    NotFound: status.HTTP_404_NOT_FOUND,
    NotAllowed: status.HTTP_403_FORBIDDEN,
    InvalidState: status.HTTP_409_CONFLICT,
    RateLimited: status.HTTP_429_TOO_MANY_REQUESTS,
    Unavailable: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def error_response(
    status_code: int, code: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code, content={"error": {"code": code}}, headers=headers
    )


async def _domain_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)  # narrows the type  # noqa: S101  # nosec B101
    headers = (
        {"Retry-After": str(exc.retry_after_seconds)}
        if isinstance(exc, RateLimited)
        else None
    )
    status_code = _STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST)
    return error_response(status_code, exc.code, headers)


async def _validation_error(_: Request, __: Exception) -> JSONResponse:
    return error_response(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_input")


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)  # narrows the type  # noqa: S101  # nosec B101
    code = "not_found" if exc.status_code == 404 else "http_error"
    return error_response(exc.status_code, code)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
