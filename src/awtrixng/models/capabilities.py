"""What a clock offers."""

from pydantic import Field

from awtrixng.models.base import ResponseModel


class PlatformInfo(ResponseModel):
    """The platform of the clock.

    ``id`` is ``"esp32"``, ``"esp32s3"``, ``"tc002"`` or ``"linux"``. Newer
    firmware may know further platforms.
    """

    id: str


class DisplayCapabilities(ResponseModel):
    """The size of the display in pixels and what can be changed about it.

    The ``requested`` size is the saved one, which differs from the size in use
    until a restart, or if the clock cannot use it.
    """

    width: int | None = None
    height: int | None = None
    requested_width: int | None = None
    requested_height: int | None = None
    min_width: int | None = None
    max_width: int | None = None
    min_height: int | None = None
    max_height: int | None = None
    max_pixels: int | None = None
    # How long it takes to send one picture to the LEDs.
    estimated_wire_time_us: int | None = None
    configurable: bool | None = None
    restart_required: bool | None = None
    ready: bool | None = None
    wire_time_is_estimate: bool | None = None


class FontMetrics(ResponseModel):
    """The name of a font and its heights in pixels."""

    name: str | None = None
    ascent: int | None = None
    descent: int | None = None
    line_height: int | None = None


class AudioCapabilities(ResponseModel):
    """The kinds of sound that the clock can play.

    ``url`` means that a sound file can be given as a web address, ``effect``
    that sounds can be played over music, and ``clip`` that a recording can be
    sent to the clock to be played once.
    """

    mp3: bool = False
    rtttl: bool = False
    song: bool = False
    speech: bool = False
    track: bool = False
    radio: bool = False
    url: bool = False
    effect: bool = False
    clip: bool = False


class SensorCapabilities(ResponseModel):
    """The sensors that matter to the settings of the clock."""

    light: bool = False


class ReservedPins(ResponseModel):
    """Pins from ``lo`` to ``hi`` that are taken, and ``why``."""

    lo: int | None = None
    hi: int | None = None
    why: str | None = None


class GpioRules(ResponseModel):
    """Which pins of the chip can be used for what.

    ``missing``, ``input_only``, ``adc1``, ``strapping`` and ``rtc`` are lists
    of ranges, each given by its lowest and highest pin. The display can only be
    connected to a pin in ``matrix``. ``defaults`` holds the pins of a new clock
    by the names of the system settings.
    """

    soc: str | None = None
    label: str | None = None
    max: int | None = None
    missing: list[list[int]] | None = None
    input_only: list[list[int]] | None = None
    reserved: list[ReservedPins] | None = None
    adc1: list[list[int]] | None = None
    strapping: list[list[int]] | None = None
    rtc: list[list[int]] | None = None
    matrix: list[int] | None = None
    defaults: dict[str, int] | None = None


class LayoutLimits(ResponseModel):
    """How much layouts can hold."""

    regions: int | None = None
    scrollers: int | None = None
    assets: int | None = None
    chart_points: int | None = None
    text_bytes: int | None = None
    prepared_bytes: int | None = None
    script_handles: int | None = None
    script_handles_per_script: int | None = None


class LayoutCapabilities(ResponseModel):
    """The version of the layout format and the limits of layouts."""

    version: int | None = None
    limits: LayoutLimits | None = None


class Capabilities(ResponseModel):
    """What a clock offers.

    A flag that the clock did not send is false, and other values that it did not
    send are ``None``. Several flags are only true while scripts are switched on.
    ``layout`` is one of these and concerns scripts only. ``gpio`` is ``None``
    for a clock whose pins cannot be changed.
    """

    platform: PlatformInfo
    display: DisplayCapabilities | None = None
    fonts: list[FontMetrics] | None = None
    effects: list[str] | None = None
    # Those of the effects whose colors a palette can set.
    palette_effects: list[str] | None = None
    transitions: list[str] | None = None
    overlays: list[str] | None = None
    # Names that the firmware knows by itself. Palette files are not listed.
    palettes: list[str] | None = None
    audio: AudioCapabilities = Field(default_factory=AudioCapabilities)
    microphone: bool = False
    sensors: SensorCapabilities = Field(default_factory=SensorCapabilities)
    gpio: GpioRules | None = None
    clock_faces: list[str] | None = None
    script_updates: bool = False
    ble: bool = False
    gamepad: bool = False
    gamepad_remote: bool = False
    mqtt_tls: bool = False
    voice: bool = False
    boot_sound: bool = False
    enlarge_apps: bool = False
    oauth: bool = False
    secret: bool = False
    activation: bool = False
    crypto: bool = False
    tcp: bool = False
    layout: bool = False
    layouts: LayoutCapabilities | None = None
