"""Python library for pixel clocks running the AWTRIX NG firmware."""

from importlib.metadata import version as _distribution_version

from awtrixng.aio import AsyncAwtrixClient
from awtrixng.client import AwtrixClient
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
from awtrixng.models.colors import Color, ColorValue, Hsv
from awtrixng.models.names import AppName, MelodyName, Mp3Name
from awtrixng.models.types import DurationValue

__all__ = [
    "UNSET",
    "ApiError",
    "AppName",
    "AsyncAwtrixClient",
    "AuthenticationError",
    "AwtrixClient",
    "AwtrixError",
    "BadRequestError",
    "Color",
    "ColorValue",
    "ConfirmationRequiredError",
    "ConflictError",
    "ConnectionFailed",
    "DeviceBusyError",
    "DurationValue",
    "ForbiddenError",
    "Hsv",
    "InsufficientStorageError",
    "InvalidResponseError",
    "InvalidValueError",
    "MelodyName",
    "Mp3Name",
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
