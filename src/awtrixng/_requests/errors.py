"""Exceptions for the error answers of the clock."""

import json
from collections.abc import Mapping
from contextlib import suppress
from typing import Final

from awtrixng.exceptions import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    UnavailableError,
)

_ERRORS_BY_STATUS: Final[Mapping[int, type[ApiError]]] = {
    400: BadRequestError,
    401: AuthenticationError,
    403: ForbiddenError,
    404: NotFoundError,
    409: ConflictError,
    413: PayloadTooLargeError,
    422: InvalidValueError,
    503: UnavailableError,
    507: InsufficientStorageError,
}


def error_from_answer(status: int, content: bytes) -> ApiError:
    """Return the exception for an answer that reports an error.

    The code, message and field are ``None`` where the body does not hold them
    as ``{"error": {"code", "message", "field"}}``. The exception keeps nothing
    else of the body.
    """
    error = _error_object(content)
    code = _text(error.get("code"))
    message = _text(error.get("message"))
    field = _text(error.get("field"))
    return _error_class(status, code, message)(status, code, message, field)


def _error_object(content: bytes) -> Mapping[str, object]:
    # The body need not be JSON, for example if something else than the clock
    # answered.
    with suppress(ValueError, RecursionError):
        answer = json.loads(content)
        if isinstance(answer, dict) and isinstance(answer.get("error"), dict):
            return dict(answer["error"])
    return {}


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _error_class(status: int, code: str | None, message: str | None) -> type[ApiError]:
    if status == 503 and code == "serviceBusy":
        return DeviceBusyError
    if status == 507 and _says_not_saved(message):
        return NotPersistedError
    return _ERRORS_BY_STATUS.get(status, ApiError)


def _says_not_saved(message: str | None) -> bool:
    # A change that is not saved and a full store have the same code, so only the
    # message tells them apart.
    return message is not None and "not saved yet" in message
