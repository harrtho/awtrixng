"""Tests of the device routes against awtrix-linux.

They expect a new clock of the release that the Dockerfile builds, without a
board, as ``run.sh`` starts it.
"""

import re

from awtrixng import AsyncAwtrixClient, AwtrixClient
from awtrixng._requests.device import get_plain_version
from awtrixng.models.capabilities import AudioCapabilities, Capabilities
from awtrixng.models.state import DeviceState
from tests.clients import resolve
from tests.unknown_fields import unknown_fields

_VERSION = "1.3.0"
# What the clock leaves out, as it has no Wi-Fi hardware, sensors, battery or
# firmware updates.
_STATE_NOT_SENT = {
    "battery_percent",
    "battery_pin_millivolts",
    "battery_voltage",
    "humidity",
    "largest_free_block_bytes",
    "ldr_raw",
    "light_level",
    "low_battery",
    "mac_address",
    "pressure_hpa",
    "psram_free_bytes",
    "psram_total_bytes",
    "temperature",
    "update",
    "usb_power",
}
_CAPABILITIES_NOT_SENT = {"activation", "ble", "boot_sound", "clock_faces", "voice"}
# The flags that a new clock sets. Most of them need scripts, which are on.
_FLAGS = (
    "crypto",
    "enlarge_apps",
    "gamepad",
    "gamepad_remote",
    "layout",
    "mqtt_tls",
    "oauth",
    "script_updates",
    "secret",
    "tcp",
)


async def test_version_is_the_one_that_is_built(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    assert await resolve(clock.device.version()) == _VERSION


async def test_plain_version_is_the_same(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    # The route that wait_until_online polls, read here as a single request.
    assert await resolve(clock._send(get_plain_version())) == _VERSION


async def test_state_is_read(clock: AwtrixClient | AsyncAwtrixClient) -> None:
    state = await resolve(clock.device.state())

    assert unknown_fields(state) == []
    assert set(DeviceState.model_fields) - state.model_fields_set == _STATE_NOT_SENT
    assert (state.version, state.board_type) == (_VERSION, "linux")
    assert re.fullmatch("[0-9a-f]{16}", state.uid)
    assert state.update_image == ""
    assert state.reset_reason == "unknown"
    # A connection to a Wi-Fi network without a name, as there is no Wi-Fi.
    assert state.wifi is not None
    assert (state.wifi.state, state.wifi.host) == ("connected", "")
    assert state.wifi_rssi == 0
    assert state.scripting_running is True
    assert state.indicators is not None
    assert [indicator.on for indicator in state.indicators] == [False] * 3


async def test_capabilities_are_read(
    clock: AwtrixClient | AsyncAwtrixClient,
) -> None:
    capabilities = await resolve(clock.device.capabilities())

    assert unknown_fields(capabilities) == []
    assert (
        set(Capabilities.model_fields) - capabilities.model_fields_set
        == _CAPABILITIES_NOT_SENT
    )
    assert capabilities.platform.id == "linux"
    assert capabilities.display is not None
    assert (capabilities.display.width, capabilities.display.height) == (52, 16)
    assert capabilities.display.configurable is False
    # The clock names each kind of sound, and can play none of them.
    assert capabilities.audio.model_fields_set == set(AudioCapabilities.model_fields)
    assert not any(capabilities.audio.model_dump().values())
    # Sent as null, as the clock has no pins.
    assert capabilities.gpio is None
    assert capabilities.microphone is False
    assert capabilities.sensors.light is False
    assert [flag for flag in _FLAGS if not getattr(capabilities, flag)] == []
    assert capabilities.fonts
    assert capabilities.effects
    assert capabilities.palette_effects
    assert set(capabilities.palette_effects) <= set(capabilities.effects)
    assert capabilities.transitions
    assert capabilities.overlays
    assert capabilities.palettes
