"""Python library for pixel clocks running the AWTRIX NG firmware."""

from importlib.metadata import version as _distribution_version

from awtrixng.exceptions import (
    ApiError,
    AuthenticationError,
    AwtrixError,
    BadRequestError,
    ConfirmationRequiredError,
    ConflictError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    RequestTimeout,
    ScriptError,
    UnavailableError,
    UnsupportedFeatureError,
    WebUiRoutesDisabledError,
)
from awtrixng.models.base import RequestModel, ResponseModel, SecretValue

__all__ = [
    "ApiError",
    "AuthenticationError",
    "AwtrixError",
    "BadRequestError",
    "ConfirmationRequiredError",
    "ConflictError",
    "ConnectionFailed",
    "DeviceBusyError",
    "ForbiddenError",
    "InsufficientStorageError",
    "InvalidResponseError",
    "InvalidValueError",
    "NotFoundError",
    "NotPersistedError",
    "PayloadTooLargeError",
    "RequestModel",
    "RequestTimeout",
    "ResponseModel",
    "ScriptError",
    "SecretValue",
    "UnavailableError",
    "UnsupportedFeatureError",
    "WebUiRoutesDisabledError",
    "__version__",
]

__version__ = _distribution_version("awtrixng")
