"""Translate exceptions into one JSON error shape."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.context import current_request_id
from app.core.exceptions import AppError
from app.schemas.system import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)


def install_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)


def _render(status_code: int, code: str, message: str) -> JSONResponse:
    payload = ErrorResponse(
        error=ErrorBody(code=code, message=message, request_id=current_request_id())
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump(mode="json"))


async def _app_error(_request: Request, exc: Exception) -> JSONResponse:
    error = exc if isinstance(exc, AppError) else AppError(str(exc), code="error", status_code=500)
    return _render(error.status_code, error.code, error.message)


async def _validation_error(_request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        return _render(422, "validation_error", "Request validation failed")
    parts: list[str] = []
    for item in exc.errors():
        location = ".".join(str(part) for part in item.get("loc", ()) if part != "body")
        message = str(item.get("msg", "Invalid value"))
        parts.append(f"{location}: {message}" if location else message)
    summary = "; ".join(parts) if parts else "Request validation failed"
    return _render(422, "validation_error", summary)


async def _http_error(_request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        return _render(500, "internal_error", "An unexpected error occurred")
    code = {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        405: "method_not_allowed",
        409: "conflict",
        422: "validation_error",
        503: "unavailable",
    }.get(exc.status_code, "http_error")
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return _render(exc.status_code, code, detail)


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled error",
        extra={
            "request_id": current_request_id(),
            "path": request.url.path,
            "error_type": type(exc).__name__,
        },
    )
    return _render(500, "internal_error", "An unexpected error occurred")
