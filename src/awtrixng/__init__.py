"""Python library for pixel clocks running the AWTRIX NG firmware."""

from importlib.metadata import version as _distribution_version

from awtrixng._resources.apps import AppsResource, AsyncAppsResource
from awtrixng._resources.device import AsyncDeviceResource, DeviceResource
from awtrixng._resources.display import AsyncDisplayResource, DisplayResource
from awtrixng._resources.indicators import AsyncIndicatorsResource, IndicatorsResource
from awtrixng._resources.notifications import (
    AsyncNotificationsResource,
    NotificationsResource,
)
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
from awtrixng.models.apps import (
    AppInfo,
    ScriptDisplayRequirement,
    ScriptErrorInfo,
    ScriptMeta,
    ScriptNeed,
    ScriptRequirement,
)
from awtrixng.models.base import (
    UNSET,
    RequestModel,
    ResponseModel,
    SecretValue,
    Unset,
)
from awtrixng.models.capabilities import (
    AudioCapabilities,
    Capabilities,
    DisplayCapabilities,
    FontMetrics,
    GpioRules,
    LayoutCapabilities,
    LayoutLimits,
    PlatformInfo,
    ReservedPins,
    SensorCapabilities,
)
from awtrixng.models.colors import Color, ColorValue, Hsv
from awtrixng.models.display import DisplayState, MoodlightState, OverlaySettings
from awtrixng.models.draw import (
    DrawBitmap,
    DrawCircle,
    DrawCircleFill,
    DrawCommand,
    Drawing,
    DrawLine,
    DrawPixel,
    DrawPixels,
    DrawRect,
    DrawRectFill,
    DrawText,
    DrawValue,
)
from awtrixng.models.icons import IconMode, PlacedIcon, icon_data_url
from awtrixng.models.names import AppName, MelodyName, Mp3Name
from awtrixng.models.notification import Notification
from awtrixng.models.palette import PaletteStop, PaletteValue
from awtrixng.models.payload import Payload
from awtrixng.models.pushed_app import LifetimeExpiry, PushedApp
from awtrixng.models.screen import Screen
from awtrixng.models.sound import Sound, SoundInput, SoundKind
from awtrixng.models.state import (
    ConnectionStatus,
    DeviceState,
    IndicatorState,
    MirrorStatus,
    UpdateStatus,
)
from awtrixng.models.text import (
    Scroll,
    ScrollDirection,
    ScrollEntry,
    ScrollMode,
    ScrollWhenFits,
    TextAlign,
    TextCase,
    TextFragment,
)
from awtrixng.models.types import DurationValue

__all__ = [
    "UNSET",
    "ApiError",
    "AppInfo",
    "AppName",
    "AppsResource",
    "AsyncAppsResource",
    "AsyncAwtrixClient",
    "AsyncDeviceResource",
    "AsyncDisplayResource",
    "AsyncIndicatorsResource",
    "AsyncNotificationsResource",
    "AudioCapabilities",
    "AuthenticationError",
    "AwtrixClient",
    "AwtrixError",
    "BadRequestError",
    "Capabilities",
    "Color",
    "ColorValue",
    "ConfirmationRequiredError",
    "ConflictError",
    "ConnectionFailed",
    "ConnectionStatus",
    "DeviceBusyError",
    "DeviceResource",
    "DeviceState",
    "DisplayCapabilities",
    "DisplayResource",
    "DisplayState",
    "DrawBitmap",
    "DrawCircle",
    "DrawCircleFill",
    "DrawCommand",
    "DrawLine",
    "DrawPixel",
    "DrawPixels",
    "DrawRect",
    "DrawRectFill",
    "DrawText",
    "DrawValue",
    "Drawing",
    "DurationValue",
    "FontMetrics",
    "ForbiddenError",
    "GpioRules",
    "Hsv",
    "IconMode",
    "IndicatorState",
    "IndicatorsResource",
    "InsufficientStorageError",
    "InvalidResponseError",
    "InvalidValueError",
    "LayoutCapabilities",
    "LayoutLimits",
    "LifetimeExpiry",
    "MelodyName",
    "MirrorStatus",
    "MoodlightState",
    "Mp3Name",
    "NotFoundError",
    "NotPersistedError",
    "Notification",
    "NotificationsResource",
    "OverlaySettings",
    "PaletteStop",
    "PaletteValue",
    "Payload",
    "PayloadTooLargeError",
    "PlacedIcon",
    "PlatformInfo",
    "PushedApp",
    "RequestModel",
    "RequestTimeout",
    "ReservedPins",
    "ResponseModel",
    "Screen",
    "ScriptDisplayRequirement",
    "ScriptError",
    "ScriptErrorInfo",
    "ScriptMeta",
    "ScriptNeed",
    "ScriptRequirement",
    "Scroll",
    "ScrollDirection",
    "ScrollEntry",
    "ScrollMode",
    "ScrollWhenFits",
    "SecretValue",
    "SensorCapabilities",
    "Sound",
    "SoundInput",
    "SoundKind",
    "TextAlign",
    "TextCase",
    "TextFragment",
    "UnavailableError",
    "Unset",
    "UnsupportedFeatureError",
    "UpdateStatus",
    "WebUiRoutesDisabledError",
    "__version__",
    "icon_data_url",
]

__version__ = _distribution_version("awtrixng")
