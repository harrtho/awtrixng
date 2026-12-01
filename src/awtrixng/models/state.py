"""The state of the clock."""

from awtrixng.models.base import ResponseModel
from awtrixng.models.colors import Color


class IndicatorState(ResponseModel):
    """What one of the three indicators shows.

    A blink or fade time of 0 means that the indicator does not blink or fade.
    """

    on: bool | None = None
    color: Color | None = None
    blink_ms: int | None = None
    fade_ms: int | None = None


class ConnectionStatus(ResponseModel):
    """The state of the connection to the Wi-Fi network or to the MQTT broker.

    For Wi-Fi, ``host`` is the name of the network and ``endpoint`` the address
    of the clock in it. For MQTT, ``host`` is the broker as it is configured and
    ``endpoint`` the address and port in use. ``error`` tells why there is no
    connection now, ``last_error`` why it was lost the last time.
    """

    enabled: bool | None = None
    state: str | None = None
    host: str | None = None
    endpoint: str | None = None
    attempts: int | None = None
    retry_in_ms: int | None = None
    connects: int | None = None
    error: str | None = None
    last_error: str | None = None


class MirrorStatus(ResponseModel):
    """The state of display mirroring between clocks.

    ``source`` is the clock whose display is mirrored. Its size is only present
    once it has answered.
    """

    sharing: bool | None = None
    viewers: int | None = None
    source: str | None = None
    state: str | None = None
    source_width: int | None = None
    source_height: int | None = None


class UpdateStatus(ResponseModel):
    """The state of a firmware update, which only the TC002 reports."""

    state: str | None = None
    release: str | None = None
    error: str | None = None


class DeviceState(ResponseModel):
    """The state and the statistics of the clock.

    Which fields are present depends on the platform and on the hardware, such as
    sensors and a battery. A field that the clock did not send is ``None``.
    ``brightness`` is the brightness in use, which can differ from the setting.
    """

    version: str
    uid: str
    board_type: str | None = None
    soc: str | None = None
    # The name of the file that a firmware update of this clock needs.
    update_image: str | None = None
    ip_address: str | None = None
    mac_address: str | None = None
    hostname: str | None = None
    wifi_rssi: int | None = None
    uptime_seconds: int | None = None
    reset_reason: str | None = None
    free_heap_bytes: int | None = None
    min_free_heap_bytes: int | None = None
    largest_free_block_bytes: int | None = None
    psram_total_bytes: int | None = None
    psram_free_bytes: int | None = None
    scripting_running: bool | None = None
    script_heap_pool: str | None = None
    script_heap_budget_bytes: int | None = None
    fps: int | None = None
    brightness: int | None = None
    light_level: float | None = None
    ldr_raw: int | None = None
    battery_percent: int | None = None
    battery_voltage: float | None = None
    battery_pin_millivolts: int | None = None
    low_battery: bool | None = None
    usb_power: bool | None = None
    temperature: float | None = None
    humidity: float | None = None
    pressure_hpa: float | None = None
    matrix_power: bool | None = None
    current_app: str | None = None
    indicators: list[IndicatorState] | None = None
    message_count: int | None = None
    wifi: ConnectionStatus | None = None
    mqtt: ConnectionStatus | None = None
    mirror: MirrorStatus | None = None
    update: UpdateStatus | None = None
