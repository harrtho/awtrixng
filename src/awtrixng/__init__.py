"""Python library for pixel clocks running the AWTRIX NG firmware."""

from importlib.metadata import version as _distribution_version

from awtrixng._resources.activation import ActivationResource, AsyncActivationResource
from awtrixng._resources.apps import AppsResource, AsyncAppsResource
from awtrixng._resources.audio import (
    AsyncAudioMelodiesResource,
    AsyncAudioMp3Resource,
    AsyncAudioResource,
    AsyncAudioStationsResource,
    AudioMelodiesResource,
    AudioMp3Resource,
    AudioResource,
    AudioStationsResource,
)
from awtrixng._resources.device import AsyncDeviceResource, DeviceResource
from awtrixng._resources.display import AsyncDisplayResource, DisplayResource
from awtrixng._resources.files import AsyncFilesResource, FilesResource
from awtrixng._resources.gamepad import AsyncGamepadResource, GamepadResource
from awtrixng._resources.icons import AsyncIconsResource, IconsResource
from awtrixng._resources.indicators import AsyncIndicatorsResource, IndicatorsResource
from awtrixng._resources.maintenance import (
    AsyncMaintenanceResource,
    MaintenanceResource,
)
from awtrixng._resources.mqtt_tls import AsyncMqttTlsResource, MqttTlsResource
from awtrixng._resources.notifications import (
    AsyncNotificationsResource,
    NotificationsResource,
)
from awtrixng._resources.oauth import AsyncOAuthResource, OAuthResource
from awtrixng._resources.script_host import AsyncScriptHostResource, ScriptHostResource
from awtrixng._resources.scripts import (
    AsyncScriptSoundsResource,
    AsyncScriptsResource,
    ScriptSoundsResource,
    ScriptsResource,
)
from awtrixng._resources.secrets import AsyncSecretsResource, SecretsResource
from awtrixng._resources.settings import AsyncSettingsResource, SettingsResource
from awtrixng._resources.speech import AsyncSpeechResource, SpeechResource
from awtrixng._resources.system import AsyncSystemResource, SystemResource
from awtrixng._resources.voice import AsyncVoiceResource, VoiceResource
from awtrixng.aio import AsyncAwtrixClient
from awtrixng.backup import Backup
from awtrixng.client import AwtrixClient
from awtrixng.exceptions import (
    ApiError,
    AuthenticationError,
    AwtrixError,
    BackupError,
    BackupFormatError,
    BadRequestError,
    ConfirmationRequiredError,
    ConflictError,
    ConnectionFailed,
    DeviceBusyError,
    DiscoveryError,
    FirmwareUpdateError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    RequestTimeout,
    RestoreRejectedError,
    ScriptError,
    UnavailableError,
    UnsupportedFeatureError,
    WebUiRoutesDisabledError,
)
from awtrixng.models.activation import Activation
from awtrixng.models.apps import (
    AppInfo,
    BuiltinAppConfig,
    BuiltinAppField,
    ConfigWriteResult,
    ScriptConfig,
    ScriptConfigField,
    ScriptDisplayRequirement,
    ScriptErrorInfo,
    ScriptMeta,
    ScriptNeed,
    ScriptRequirement,
    ScriptResult,
    SharedValue,
)
from awtrixng.models.audio import (
    AudioGroupState,
    AudioState,
    Melody,
    MelodyList,
    Mp3File,
    Mp3List,
    Mp3Script,
    RadioState,
    RadioStation,
    ScriptSound,
    ScriptSoundList,
)
from awtrixng.models.backup import BackupKind, BackupSkipped, BackupWarning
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
from awtrixng.models.discovery import DiscoveredClock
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
from awtrixng.models.files import FileList, StoredFile
from awtrixng.models.firmware import FirmwareUpdateResult
from awtrixng.models.gamepad import (
    GamepadDevice,
    GamepadRemote,
    GamepadRemoteSession,
    GamepadState,
)
from awtrixng.models.icon_origins import IconOrigin
from awtrixng.models.icons import IconMode, PlacedIcon, icon_data_url
from awtrixng.models.layout import Layout, LayoutBox, LayoutChart, LayoutRegion
from awtrixng.models.logs import LogPage
from awtrixng.models.mqtt_tls import MqttTlsState
from awtrixng.models.names import AppName, MelodyName, Mp3Name
from awtrixng.models.notification import Notification
from awtrixng.models.oauth import OAuthList, OAuthStatus
from awtrixng.models.palette import PaletteStop, PaletteValue
from awtrixng.models.payload import Payload
from awtrixng.models.pushed_app import LifetimeExpiry, PushedApp
from awtrixng.models.restore import RestoreApplied, RestoreResult
from awtrixng.models.screen import Screen
from awtrixng.models.script_host import ScriptHostOffer, ScriptHostStatus
from awtrixng.models.secrets import SecretKeyStatus, SecretStatus
from awtrixng.models.settings import ScrollSettings, Settings, WeekdayBar
from awtrixng.models.settings_update import (
    ClockFace,
    DateOrder,
    DateSeparator,
    DateYearMode,
    MusicSource,
    SettingsUpdate,
    TimeSeparatorMode,
    TransitionDirection,
    WeekdayBarUpdate,
    WeekendDay,
)
from awtrixng.models.sound import Sound, SoundInput, SoundKind
from awtrixng.models.speech import SpeechVoice
from awtrixng.models.state import (
    ConnectionStatus,
    DeviceState,
    IndicatorState,
    MirrorStatus,
    UpdateStatus,
)
from awtrixng.models.system import SystemConfig, SystemUpdate, WifiNetwork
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
from awtrixng.models.voice import VoiceConfig, VoiceState, VoiceUpdate
from awtrixng.virtual_gamepad import (
    AsyncGamepadSender,
    AsyncGamepadSession,
    GamepadButton,
    GamepadControls,
    GamepadSender,
    GamepadSendError,
    GamepadSession,
    encode_controls,
)

__all__ = [
    "UNSET",
    "Activation",
    "ActivationResource",
    "ApiError",
    "AppInfo",
    "AppName",
    "AppsResource",
    "AsyncActivationResource",
    "AsyncAppsResource",
    "AsyncAudioMelodiesResource",
    "AsyncAudioMp3Resource",
    "AsyncAudioResource",
    "AsyncAudioStationsResource",
    "AsyncAwtrixClient",
    "AsyncDeviceResource",
    "AsyncDisplayResource",
    "AsyncFilesResource",
    "AsyncGamepadResource",
    "AsyncGamepadSender",
    "AsyncGamepadSession",
    "AsyncIconsResource",
    "AsyncIndicatorsResource",
    "AsyncMaintenanceResource",
    "AsyncMqttTlsResource",
    "AsyncNotificationsResource",
    "AsyncOAuthResource",
    "AsyncScriptHostResource",
    "AsyncScriptSoundsResource",
    "AsyncScriptsResource",
    "AsyncSecretsResource",
    "AsyncSettingsResource",
    "AsyncSpeechResource",
    "AsyncSystemResource",
    "AsyncVoiceResource",
    "AudioCapabilities",
    "AudioGroupState",
    "AudioMelodiesResource",
    "AudioMp3Resource",
    "AudioResource",
    "AudioState",
    "AudioStationsResource",
    "AuthenticationError",
    "AwtrixClient",
    "AwtrixError",
    "Backup",
    "BackupError",
    "BackupFormatError",
    "BackupKind",
    "BackupSkipped",
    "BackupWarning",
    "BadRequestError",
    "BuiltinAppConfig",
    "BuiltinAppField",
    "Capabilities",
    "ClockFace",
    "Color",
    "ColorValue",
    "ConfigWriteResult",
    "ConfirmationRequiredError",
    "ConflictError",
    "ConnectionFailed",
    "ConnectionStatus",
    "DateOrder",
    "DateSeparator",
    "DateYearMode",
    "DeviceBusyError",
    "DeviceResource",
    "DeviceState",
    "DiscoveredClock",
    "DiscoveryError",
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
    "FileList",
    "FilesResource",
    "FirmwareUpdateError",
    "FirmwareUpdateResult",
    "FontMetrics",
    "ForbiddenError",
    "GamepadButton",
    "GamepadControls",
    "GamepadDevice",
    "GamepadRemote",
    "GamepadRemoteSession",
    "GamepadResource",
    "GamepadSendError",
    "GamepadSender",
    "GamepadSession",
    "GamepadState",
    "GpioRules",
    "Hsv",
    "IconMode",
    "IconOrigin",
    "IconsResource",
    "IndicatorState",
    "IndicatorsResource",
    "InsufficientStorageError",
    "InvalidResponseError",
    "InvalidValueError",
    "Layout",
    "LayoutBox",
    "LayoutCapabilities",
    "LayoutChart",
    "LayoutLimits",
    "LayoutRegion",
    "LifetimeExpiry",
    "LogPage",
    "MaintenanceResource",
    "Melody",
    "MelodyList",
    "MelodyName",
    "MirrorStatus",
    "MoodlightState",
    "Mp3File",
    "Mp3List",
    "Mp3Name",
    "Mp3Script",
    "MqttTlsResource",
    "MqttTlsState",
    "MusicSource",
    "NotFoundError",
    "NotPersistedError",
    "Notification",
    "NotificationsResource",
    "OAuthList",
    "OAuthResource",
    "OAuthStatus",
    "OverlaySettings",
    "PaletteStop",
    "PaletteValue",
    "Payload",
    "PayloadTooLargeError",
    "PlacedIcon",
    "PlatformInfo",
    "PushedApp",
    "RadioState",
    "RadioStation",
    "RequestModel",
    "RequestTimeout",
    "ReservedPins",
    "ResponseModel",
    "RestoreApplied",
    "RestoreRejectedError",
    "RestoreResult",
    "Screen",
    "ScriptConfig",
    "ScriptConfigField",
    "ScriptDisplayRequirement",
    "ScriptError",
    "ScriptErrorInfo",
    "ScriptHostOffer",
    "ScriptHostResource",
    "ScriptHostStatus",
    "ScriptMeta",
    "ScriptNeed",
    "ScriptRequirement",
    "ScriptResult",
    "ScriptSound",
    "ScriptSoundList",
    "ScriptSoundsResource",
    "ScriptsResource",
    "Scroll",
    "ScrollDirection",
    "ScrollEntry",
    "ScrollMode",
    "ScrollSettings",
    "ScrollWhenFits",
    "SecretKeyStatus",
    "SecretStatus",
    "SecretValue",
    "SecretsResource",
    "SensorCapabilities",
    "Settings",
    "SettingsResource",
    "SettingsUpdate",
    "SharedValue",
    "Sound",
    "SoundInput",
    "SoundKind",
    "SpeechResource",
    "SpeechVoice",
    "StoredFile",
    "SystemConfig",
    "SystemResource",
    "SystemUpdate",
    "TextAlign",
    "TextCase",
    "TextFragment",
    "TimeSeparatorMode",
    "TransitionDirection",
    "UnavailableError",
    "Unset",
    "UnsupportedFeatureError",
    "UpdateStatus",
    "VoiceConfig",
    "VoiceResource",
    "VoiceState",
    "VoiceUpdate",
    "WebUiRoutesDisabledError",
    "WeekdayBar",
    "WeekdayBarUpdate",
    "WeekendDay",
    "WifiNetwork",
    "__version__",
    "encode_controls",
    "icon_data_url",
]

__version__ = _distribution_version("awtrixng")
