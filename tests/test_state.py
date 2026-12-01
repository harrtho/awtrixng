"""Tests for the state of the clock."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    Color,
    ConnectionStatus,
    DeviceState,
    IndicatorState,
    MirrorStatus,
    ResponseModel,
    UpdateStatus,
)
from tests.answers import ESP32_STATE, TC002_STATE

_CONNECTION_KEYS = {
    "enabled": "enabled",
    "state": "state",
    "host": "host",
    "endpoint": "endpoint",
    "attempts": "attempts",
    "retry_in_ms": "retryInMs",
    "connects": "connects",
    "error": "error",
    "last_error": "lastError",
}
# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    IndicatorState: {
        "on": "on",
        "color": "color",
        "blink_ms": "blinkMs",
        "fade_ms": "fadeMs",
    },
    ConnectionStatus: _CONNECTION_KEYS,
    MirrorStatus: {
        "sharing": "sharing",
        "viewers": "viewers",
        "source": "source",
        "state": "state",
        "source_width": "sourceWidth",
        "source_height": "sourceHeight",
    },
    UpdateStatus: {"state": "state", "release": "release", "error": "error"},
    DeviceState: {
        "version": "version",
        "uid": "uid",
        "board_type": "boardType",
        "soc": "soc",
        "update_image": "updateImage",
        "ip_address": "ipAddress",
        "mac_address": "macAddress",
        "hostname": "hostname",
        "wifi_rssi": "wifiRssi",
        "uptime_seconds": "uptimeSeconds",
        "reset_reason": "resetReason",
        "free_heap_bytes": "freeHeapBytes",
        "min_free_heap_bytes": "minFreeHeapBytes",
        "largest_free_block_bytes": "largestFreeBlockBytes",
        "psram_total_bytes": "psramTotalBytes",
        "psram_free_bytes": "psramFreeBytes",
        "scripting_running": "scriptingRunning",
        "script_heap_pool": "scriptHeapPool",
        "script_heap_budget_bytes": "scriptHeapBudgetBytes",
        "fps": "fps",
        "brightness": "brightness",
        "light_level": "lightLevel",
        "ldr_raw": "ldrRaw",
        "battery_percent": "batteryPercent",
        "battery_voltage": "batteryVoltage",
        "battery_pin_millivolts": "batteryPinMillivolts",
        "low_battery": "lowBattery",
        "usb_power": "usbPower",
        "temperature": "temperature",
        "humidity": "humidity",
        "pressure_hpa": "pressureHpa",
        "matrix_power": "matrixPower",
        "current_app": "currentApp",
        "indicators": "indicators",
        "message_count": "messageCount",
        "wifi": "wifi",
        "mqtt": "mqtt",
        "mirror": "mirror",
        "update": "update",
    },
}
_E_ONLY = (
    "largest_free_block_bytes",
    "light_level",
    "ldr_raw",
    "battery_pin_millivolts",
    "temperature",
    "humidity",
    "pressure_hpa",
)


def _parse(answer: dict[str, Any]) -> DeviceState:
    return DeviceState.model_validate_json(json.dumps(answer))


def _everything_in(model: ResponseModel) -> list[ResponseModel]:
    """Return a model and all models that it holds."""
    models = [model]
    for name in type(model).model_fields:
        value = getattr(model, name)
        items = value if isinstance(value, list) else [value]
        for item in items:
            if isinstance(item, ResponseModel):
                models += _everything_in(item)
    return models


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


@pytest.mark.parametrize("answer", [ESP32_STATE, TC002_STATE])
def test_every_key_of_an_answer_is_known(answer: dict[str, Any]) -> None:
    models = _everything_in(_parse(answer))

    assert [model.model_extra for model in models] == [{}] * len(models)


@pytest.mark.parametrize("answer", [ESP32_STATE, TC002_STATE])
def test_answer_is_read_completely(answer: dict[str, Any]) -> None:
    dumped = _parse(answer).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == answer


def test_state_of_an_esp32_is_read() -> None:
    state = _parse(ESP32_STATE)

    assert state.version == "1.3.0"
    assert state.uid == "0000deadbeef"
    assert state.current_app == "Date"
    assert state.matrix_power is False
    assert state.light_level == 12.5
    assert state.temperature == 19.0
    assert state.battery_pin_millivolts == 2162
    assert state.low_battery is True
    assert state.usb_power is None
    assert state.psram_total_bytes is None
    assert state.update is None
    assert state.indicators is not None
    assert state.indicators[0] == IndicatorState(
        on=True, color=Color(16, 160, 240), blink_ms=250, fade_ms=0
    )
    assert state.mqtt is not None
    assert (state.mqtt.state, state.mqtt.error) == ("offline", "refused")
    assert state.mqtt.retry_in_ms == 18000
    assert state.wifi is not None
    assert (state.wifi.error, state.wifi.last_error) == (None, "lost")
    assert state.mirror is not None
    assert state.mirror.source_width is None


def test_state_of_a_tc002_is_read() -> None:
    state = _parse(TC002_STATE)

    assert state.board_type == "tc002"
    assert state.usb_power is True
    assert state.current_app == ""
    assert [getattr(state, name) for name in _E_ONLY] == [None] * len(_E_ONLY)
    assert state.mirror is not None
    assert (state.mirror.source_width, state.mirror.source_height) == (40, 10)
    assert state.update is not None
    assert (state.update.state, state.update.release) == ("confirmed", "1.4.1")


def test_psram_is_read() -> None:
    state = _parse(
        {**ESP32_STATE, "psramTotalBytes": 4000000, "psramFreeBytes": 3000000}
    )

    assert (state.psram_total_bytes, state.psram_free_bytes) == (4000000, 3000000)


def test_only_version_and_uid_are_needed() -> None:
    state = _parse({"version": "1.3.0", "uid": "0000deadbeef"})

    others = set(DeviceState.model_fields) - {"version", "uid"}
    assert state.model_fields_set == {"version", "uid"}
    assert [getattr(state, name) for name in others] == [None] * len(others)


@pytest.mark.parametrize(
    "key", ["indicators", "wifi", "mqtt", "mirror", "update", "currentApp"]
)
def test_part_of_the_state_can_be_missing(key: str) -> None:
    answer = {name: value for name, value in TC002_STATE.items() if name != key}

    assert _parse(answer).uid == TC002_STATE["uid"]


@pytest.mark.parametrize("key", ["indicators", "wifi", "mqtt", "mirror", "update"])
def test_nested_object_can_be_empty(key: str) -> None:
    empty: object = [{}] if key == "indicators" else {}

    _parse({**TC002_STATE, key: empty})


@pytest.mark.parametrize("key", ["version", "uid"])
def test_version_and_uid_are_required(key: str) -> None:
    answer = {name: value for name, value in ESP32_STATE.items() if name != key}

    with pytest.raises(ValidationError, match=key):
        _parse(answer)


def test_unknown_names_and_values_are_accepted() -> None:
    state = _parse(
        {
            **ESP32_STATE,
            "newKey": 1,
            "resetReason": "somethingNew",
            "wifi": {"state": "roaming", "newPart": True},
        }
    )

    assert state.model_extra == {"newKey": 1}
    assert state.reset_reason == "somethingNew"
    assert state.wifi is not None
    assert state.wifi.state == "roaming"
    assert state.wifi.model_extra == {"newPart": True}
