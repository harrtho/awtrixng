"""Python library for pixel clocks running the AWTRIX NG firmware."""

from importlib.metadata import version as _distribution_version

from awtrixng._resources.device import AsyncDeviceResource, DeviceResource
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
from awtrixng.models.state import (
    ConnectionStatus,
    DeviceState,
    IndicatorState,
    MirrorStatus,
    UpdateStatus,
)
from awtrixng.models.types import DurationValue

__all__ = [
    "UNSET",
    "ApiError",
    "AppName",
    "AsyncAwtrixClient",
    "AsyncDeviceResource",
    "AuthenticationError",
    "AwtrixClient",
    "AwtrixError",
    "BadRequestError",
    "Color",
    "ColorValue",
    "ConfirmationRequiredError",
    "ConflictError",
    "ConnectionFailed",
    "ConnectionStatus",
    "DeviceBusyError",
    "DeviceResource",
    "DeviceState",
    "DurationValue",
    "ForbiddenError",
    "Hsv",
    "IndicatorState",
    "InsufficientStorageError",
    "InvalidResponseError",
    "InvalidValueError",
    "MelodyName",
    "MirrorStatus",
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
    "UpdateStatus",
    "WebUiRoutesDisabledError",
    "__version__",
]

__version__ = _distribution_version("awtrixng")
