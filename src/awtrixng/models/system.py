"""The configuration of the system of the clock."""

from typing import Any, Final

from pydantic import Field, Secret, SecretStr, model_validator

from awtrixng.models.base import ResponseModel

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
