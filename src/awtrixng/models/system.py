"""The configuration of the system of the clock."""

from collections.abc import Iterator
from typing import Annotated, Any, Final, Literal, TypeAlias

from pydantic import (
    Field,
    Secret,
    SecretStr,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationInfo,
    field_validator,
    model_validator,
)

from awtrixng.models.base import RequestModel, ResponseModel, SecretValue

# A number that is not NaN or infinite, which fails early with no value shown.
_Number: TypeAlias = Annotated[float, Field(allow_inf_nan=False)]
PanelStart: TypeAlias = Literal["topLeft", "topRight", "bottomLeft", "bottomRight"]
PanelWiring: TypeAlias = Literal["rows", "columns"]
PanelColorOrder: TypeAlias = Literal["rgb", "rbg", "grb", "gbr", "brg", "bgr"]

# A key that is not known to the model and holds one of these words is taken for
# a secret, so that a key of a newer firmware does not show its value.
_SECRET_WORDS: Final = (
    "pass",
    "key",
    "secret",
    "token",
    "pwd",
    "psk",
    "cred",
    "auth",
    "bearer",
)
# The fields of SystemUpdate that hold a secret, which the clock keeps if it gets
# an empty one.
_SECRET_FIELDS: Final = ("wifi_pass", "mqtt_pass", "auth_pass", "script_host_key")


def _empty_secret_message(name: str) -> str:
    """Return the message for an empty secret. It names the field, no value."""
    return (
        f"{name} must not be empty: the clock ignores an empty value and keeps the "
        "stored secret, and a secret cannot be cleared with an update"
    )


def _hide(value: object) -> object:
    """Wrap a value so that ``repr`` and the dumps show a mask and no content."""
    if value is None or isinstance(value, SecretStr | Secret):
        return value
    return SecretStr(value) if isinstance(value, str) else Secret(value)


class SystemConfig(ResponseModel):
    """The configuration of the system of the clock, such as Wi-Fi and MQTT.

    A clock sends only the keys that it has, so every field is ``None`` when the
    key was not sent. ``model_fields_set`` tells that apart from a ``null`` that
    was sent. Test a switch with ``is True`` or ``is False``, as ``None`` is
    neither. awtrix-linux sent 50 of the keys that the model knows, 54 with the
    secrets, and none of the keys of the panel, the pins, ``mirror``, ``rotate``
    and the like, which the upstream documentation lists for the hardware
    clocks. Which keys a hardware clock sends was not seen. awtrix-linux wrote
    a float that is whole without a decimal point: the first read gave
    ``temp_offset`` -9, ``hum_offset`` 0 and ``ldr_factor`` 1 as whole numbers,
    and ``ldr_gamma`` 2 after it had been set to 2, while ``ldr_gamma`` was
    ``2.200000048`` before. A float field reads either form and holds a float.

    ``wifi_pass``, ``mqtt_pass``, ``auth_pass`` and ``script_host_key`` are
    secrets. The clock sends them only when they are asked for, so they are
    ``None`` in a normal read, and they are ``SecretStr`` otherwise: ``repr``,
    ``str``, ``model_dump`` and ``model_dump_json`` show a mask, never the text.
    A secret that is empty shows ``''`` in ``repr``, not a mask, as there is
    nothing to hide. ``get_secret_value()`` gives the text and is the
    deliberate way to it. A key that is not known and holds ``pass``, ``key``,
    ``secret``, ``token``, ``pwd``, ``psk``, ``cred``, ``auth`` or ``bearer`` in
    its name is kept in ``model_extra`` with any value that is not ``null``
    hidden the same way: a text as a ``SecretStr``, any other value (a number, a
    list, an object) as a pydantic ``Secret``, whose ``repr`` and dumps show a
    mask only. A ``null`` stays ``None``. The other unknown keys stay in
    ``model_extra`` as they were sent.

    The values are the ones that the clock holds, with the units of the
    upstream documentation: ``wifi_connect_timeout`` and ``stats_interval`` are
    in milliseconds. ``tz`` is a POSIX time zone and ``tz_name`` its name. A
    value that cannot be read as the type of its field raises ``ValidationError``
    in the model and ``InvalidResponseError`` in the client, with a message that
    shows no value. The parsing is lax and converts some values: a switch sent
    as ``"yes"`` or ``1`` reads ``True``.

    Which keys exist depends on the platform, by the upstream documentation:
    the keys of the pins, the panel, ``dfplayer`` and the like are those of a
    hardware clock, and ``script_host`` and ``script_host_key`` those of the
    scripts. A clock that lacks a key does not send it.
    """

    # Wi-Fi and network
    wifi_ssid: str | None = None
    wifi_pass: SecretStr | None = None
    net_static: bool | None = None
    ip: str | None = None
    gateway: str | None = None
    subnet: str | None = None
    dns1: str | None = None
    dns2: str | None = None
    wifi_connect_timeout: int | None = None
    wifi_roam_rssi: int | None = None
    hostname: str | None = None
    web_port: int | None = None

    # MQTT and Home Assistant
    mqtt_enabled: bool | None = None
    mqtt_host: str | None = None
    mqtt_port: int | None = None
    mqtt_user: str | None = None
    mqtt_pass: SecretStr | None = None
    mqtt_prefix: str | None = None
    mqtt_tls: bool | None = None
    mqtt_tls_pin: str | None = None
    ha_discovery: bool | None = None
    ha_prefix: str | None = None

    # Time
    ntp_server: str | None = None
    tz: str | None = None
    tz_name: str | None = None

    # Access to the web interface
    auth_enabled: bool | None = None
    auth_user: str | None = None
    auth_pass: SecretStr | None = None

    # Sensors and brightness
    temp_offset: float | None = None
    hum_offset: float | None = None
    temp_decimals: int | None = None
    battery_divider_ratio: float | None = None
    low_battery_threshold: int | None = None
    min_brightness: int | None = None
    max_brightness: int | None = None
    brightness_smoothing: int | None = None
    ldr_factor: float | None = None
    ldr_gamma: float | None = None
    ldr_on_ground: bool | None = None

    # Buttons, sound and output
    swap_buttons: bool | None = None
    button_callback: str | None = None
    dfplayer: bool | None = None
    artnet: bool | None = None
    rotate: bool | None = None

    # Mirroring to other clocks
    mirror: bool | None = None
    mirror_share: bool | None = None
    mirror_share_apps: str | None = None
    mirror_share_notifications: bool | None = None
    mirror_from: str | None = None
    mirror_from_apps: str | None = None
    mirror_from_notifications: bool | None = None

    # Diagnostics and scripts
    stats_interval: int | None = None
    debug_mode: bool | None = None
    scripting_enabled: bool | None = None
    script_host: str | None = None
    script_host_key: SecretStr | None = None

    # Panel of a hardware clock
    panel_width: int | None = None
    panels: int | None = None
    panel_start: str | None = None
    panel_wiring: str | None = None
    panel_color_order: str | None = None
    panel_serpentine: bool | None = None
    panel_chain_reverse: bool | None = None
    panel_chain_serpentine: bool | None = None

    # Pins of a hardware clock
    pin_matrix: int | None = None
    pin_btn_left: int | None = None
    pin_btn_select: int | None = None
    pin_btn_right: int | None = None
    pin_battery: int | None = None
    pin_ldr: int | None = None
    pin_buzzer: int | None = None
    pin_i2c_sda: int | None = Field(default=None, alias="pinI2cSda")
    pin_i2c_scl: int | None = Field(default=None, alias="pinI2cScl")
    pin_df_rx: int | None = None
    pin_df_tx: int | None = None
    pin_i2s_bclk: int | None = Field(default=None, alias="pinI2sBclk")
    pin_i2s_lrclk: int | None = Field(default=None, alias="pinI2sLrclk")
    pin_i2s_dout: int | None = Field(default=None, alias="pinI2sDout")
    pin_i2s_mclk: int | None = Field(default=None, alias="pinI2sMclk")
    pin_amp_enable: int | None = None

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        known = set(cls.model_fields)
        known.update(field.alias for field in cls.model_fields.values() if field.alias)
        return {
            key: (
                _hide(value)
                if key not in known
                and isinstance(key, str)
                and any(word in key.casefold() for word in _SECRET_WORDS)
                else value
            )
            for key, value in data.items()
        }


class SystemUpdate(RequestModel):
    """Changes of the configuration of the system, for ``system.update``.

    The fields are those of ``SystemConfig``, with the same names. A field that
    is left out is not sent, so the clock keeps that value, and an update has to
    set at least one field. No field can be ``None``: leave it out instead.
    Unknown fields are errors, as the clock ignores an unknown key without a
    word and a typo would change nothing. The types are strict: a ``str`` for a
    number or a switch, a ``float`` for a whole number and a number for a text
    are refused here. The clock silently ignored a number, a switch or a list
    sent for a text field, and it took a text as a switch, ``"false"`` among
    them as on, so none of these is let through. ``panel_start``,
    ``panel_wiring`` and ``panel_color_order`` take the words of the literal
    types of this module in the spelling that the clock answers with. The
    upstream documentation says that the case does not matter for them.

    ``wifi_pass``, ``mqtt_pass``, ``auth_pass`` and ``script_host_key`` are
    secrets, a ``str`` or a ``SecretStr``, and are held as ``SecretStr``:
    ``repr``, ``str``, ``model_dump`` and ``model_dump_json`` show a mask, and
    only the request holds the text. The clock ignores an empty one and keeps
    the stored secret, so a secret cannot be cleared with an update, and an
    empty one is refused here. The message names the field and holds no value,
    but ``ValidationError.errors()`` carries the ``input``, as pydantic does, so
    its output must not be logged. The text of the mask is refused as well.

    The library does not check what the clock checks: the ranges of the numbers
    and the rules of the pins (``400`` for the pins, ``422`` for a number, with
    the name of the field, and nothing is changed), that ``wifi_ssid`` is not
    empty, that ``mqtt_enabled`` has a ``mqtt_host``, that ``auth_enabled`` has
    an ``auth_user`` and an ``auth_pass``, and that a static address has a mask.
    awtrix-linux gave ``422`` for these, and also for an ``ip`` with a prefix
    such as ``/24`` together with a ``subnet``. It split such an ``ip`` into the
    address and the mask without a word. It kept a ``web_port`` of 0 as 0, which
    the upstream documentation says is 80, and ``ldr_factor`` 0 as 0, which it
    says is 1.0. It did not change the case or the spaces of a text. A key that
    the platform lacks, such as the pins and the panel on awtrix-linux, was
    answered with success and ignored, and by the upstream documentation the
    TC002 does the same for the keys that have no effect there. Nothing was seen
    on a hardware clock.

    ``net_static`` set to ``True`` without an ``ip`` was stored with a success,
    and was not refused. A ``float`` that is NaN or infinite is refused here
    with a message that shows no value. By the upstream documentation, a clock
    in setup mode accepts only ``wifi_ssid``, ``wifi_pass`` and ``hostname`` and
    answers ``403`` for anything else, which was not seen. An ``ApiError`` that
    an answer raises carries the message of the clock as it was sent, so it
    would repeat a value that the clock echoes. awtrix-linux did not echo a body
    or a secret in the answers that were saved, and other firmware was not seen.

    ``script_host_key`` is stored only while a ``script_host`` is set. awtrix-linux
    ignored a key that it got without a ``script_host`` while none was stored,
    answered with success and kept the key empty. It took the key sent with a
    ``script_host``, and also a new key alone while a host was stored. Setting
    ``script_host`` to an empty text cleared the key as well. The key must be 64
    lower case hex digits, or the clock answers ``422``.
    """

    # Wi-Fi and network
    wifi_ssid: str | None = None
    wifi_pass: SecretValue | None = None
    net_static: bool | None = None
    ip: str | None = None
    gateway: str | None = None
    subnet: str | None = None
    dns1: str | None = None
    dns2: str | None = None
    wifi_connect_timeout: int | None = None
    wifi_roam_rssi: int | None = None
    hostname: str | None = None
    web_port: int | None = None

    # MQTT and Home Assistant
    mqtt_enabled: bool | None = None
    mqtt_host: str | None = None
    mqtt_port: int | None = None
    mqtt_user: str | None = None
    mqtt_pass: SecretValue | None = None
    mqtt_prefix: str | None = None
    mqtt_tls: bool | None = None
    mqtt_tls_pin: str | None = None
    ha_discovery: bool | None = None
    ha_prefix: str | None = None

    # Time
    ntp_server: str | None = None
    tz: str | None = None
    tz_name: str | None = None

    # Access to the web interface
    auth_enabled: bool | None = None
    auth_user: str | None = None
    auth_pass: SecretValue | None = None

    # Sensors and brightness
    temp_offset: _Number | None = None
    hum_offset: _Number | None = None
    temp_decimals: int | None = None
    battery_divider_ratio: _Number | None = None
    low_battery_threshold: int | None = None
    min_brightness: int | None = None
    max_brightness: int | None = None
    brightness_smoothing: int | None = None
    ldr_factor: _Number | None = None
    ldr_gamma: _Number | None = None
    ldr_on_ground: bool | None = None

    # Buttons, sound and output
    swap_buttons: bool | None = None
    button_callback: str | None = None
    dfplayer: bool | None = None
    artnet: bool | None = None
    rotate: bool | None = None

    # Mirroring to other clocks
    mirror: bool | None = None
    mirror_share: bool | None = None
    mirror_share_apps: str | None = None
    mirror_share_notifications: bool | None = None
    mirror_from: str | None = None
    mirror_from_apps: str | None = None
    mirror_from_notifications: bool | None = None

    # Diagnostics and scripts
    stats_interval: int | None = None
    debug_mode: bool | None = None
    scripting_enabled: bool | None = None
    script_host: str | None = None
    script_host_key: SecretValue | None = None

    # Panel of a hardware clock
    panel_width: int | None = None
    panels: int | None = None
    panel_start: PanelStart | None = None
    panel_wiring: PanelWiring | None = None
    panel_color_order: PanelColorOrder | None = None
    panel_serpentine: bool | None = None
    panel_chain_reverse: bool | None = None
    panel_chain_serpentine: bool | None = None

    # Pins of a hardware clock
    pin_matrix: int | None = None
    pin_btn_left: int | None = None
    pin_btn_select: int | None = None
    pin_btn_right: int | None = None
    pin_battery: int | None = None
    pin_ldr: int | None = None
    pin_buzzer: int | None = None
    pin_i2c_sda: int | None = Field(default=None, alias="pinI2cSda")
    pin_i2c_scl: int | None = Field(default=None, alias="pinI2cScl")
    pin_df_rx: int | None = None
    pin_df_tx: int | None = None
    pin_i2s_bclk: int | None = Field(default=None, alias="pinI2sBclk")
    pin_i2s_lrclk: int | None = Field(default=None, alias="pinI2sLrclk")
    pin_i2s_dout: int | None = Field(default=None, alias="pinI2sDout")
    pin_i2s_mclk: int | None = Field(default=None, alias="pinI2sMclk")
    pin_amp_enable: int | None = None

    @field_validator(*_SECRET_FIELDS, mode="after")
    @classmethod
    def _reject_empty_secret(
        cls, value: SecretStr | None, info: ValidationInfo
    ) -> SecretStr | None:
        if value is not None and not value.get_secret_value():
            assert info.field_name is not None
            raise ValueError(_empty_secret_message(info.field_name))
        return value


class WifiNetwork(ResponseModel):
    """A Wi-Fi network that the clock found in a scan, as ``system.wifi_scan`` reads it.

    ``ssid`` is the name of the network and is required. ``rssi`` is the signal
    strength in dBm, and ``enc`` is ``True`` for a network with a password and
    ``False`` for an open one. Both are ``None`` when the clock did not send
    them, so that one entry without them does not lose a list that the clock
    delivers only once. An entry of the wrong type, such as a ``rssi`` that is
    text or an ``enc`` of ``1``, is not converted: the types are strict, and
    the entry fails the whole answer with ``InvalidResponseError`` in the
    client. The clock delivers a list once, and a new request starts a new scan.

    The names of the networks around the clock can tell where it is. ``ssid``
    is left out of ``repr`` and ``str``, and so are unknown keys, as a key of a
    newer firmware can be as private as the name. The messages of errors show
    no value. ``model_dump``, ``model_dump_json``, ``==``, ``model_extra`` and
    the attributes do use them. The list of the clock is kept as it was sent,
    in its order and with its duplicates.

    The entries of ``awtrix-linux`` were not seen, as it answered with an empty
    list.
    """

    ssid: StrictStr = Field(repr=False)
    rssi: StrictInt | None = None
    enc: StrictBool | None = None

    def __repr_args__(self) -> Iterator[tuple[str | None, Any]]:
        # The unknown keys are in model_extra, which the default repr shows.
        return (
            (name, value)
            for name, value in super().__repr_args__()
            if name in type(self).model_fields
        )
