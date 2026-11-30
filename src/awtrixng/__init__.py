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
from awtrixng.models.base import (
    UNSET,
    RequestModel,
    ResponseModel,
    SecretValue,
    Unset,
)

__all__ = [
    "UNSET",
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
    "Unset",
    "UnsupportedFeatureError",
    "WebUiRoutesDisabledError",
    "__version__",
]

__version__ = _distribution_version("awtrixng")
