"""Tests for the model of what a clock offers."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    AudioCapabilities,
    Capabilities,
    DisplayCapabilities,
    FontMetrics,
    GpioRules,
    LayoutCapabilities,
    LayoutLimits,
    PlatformInfo,
    ReservedPins,
    ResponseModel,
    SensorCapabilities,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES

_ANSWERS = [ESP32_CAPABILITIES, TC002_CAPABILITIES, LINUX_CAPABILITIES]
_AUDIO_FLAGS = (
    "mp3",
    "rtttl",
    "song",
    "speech",
    "track",
    "radio",
    "url",
    "effect",
    "clip",
)
_TOP_FLAGS = (
    "microphone",
    "script_updates",
    "ble",
    "gamepad",
    "gamepad_remote",
    "mqtt_tls",
    "voice",
    "boot_sound",
    "enlarge_apps",
    "oauth",
    "secret",
    "activation",
    "crypto",
    "tcp",
    "layout",
)
# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    PlatformInfo: {"id": "id"},
    DisplayCapabilities: {
        "width": "width",
        "height": "height",
        "requested_width": "requestedWidth",
        "requested_height": "requestedHeight",
        "min_width": "minWidth",
        "max_width": "maxWidth",
        "min_height": "minHeight",
        "max_height": "maxHeight",
        "max_pixels": "maxPixels",
        "estimated_wire_time_us": "estimatedWireTimeUs",
        "configurable": "configurable",
        "restart_required": "restartRequired",
        "ready": "ready",
        "wire_time_is_estimate": "wireTimeIsEstimate",
    },
    FontMetrics: {
        "name": "name",
        "ascent": "ascent",
        "descent": "descent",
        "line_height": "lineHeight",
    },
    AudioCapabilities: {name: name for name in _AUDIO_FLAGS},
    SensorCapabilities: {"light": "light"},
    ReservedPins: {"lo": "lo", "hi": "hi", "why": "why"},
    GpioRules: {
        "soc": "soc",
        "label": "label",
        "max": "max",
        "missing": "missing",
        "input_only": "inputOnly",
        "reserved": "reserved",
        "adc1": "adc1",
        "strapping": "strapping",
        "rtc": "rtc",
        "matrix": "matrix",
        "defaults": "defaults",
    },
    LayoutLimits: {
        "regions": "regions",
        "scrollers": "scrollers",
        "assets": "assets",
        "chart_points": "chartPoints",
        "text_bytes": "textBytes",
        "prepared_bytes": "preparedBytes",
        "script_handles": "scriptHandles",
        "script_handles_per_script": "scriptHandlesPerScript",
    },
    LayoutCapabilities: {"version": "version", "limits": "limits"},
    Capabilities: {
        "platform": "platform",
        "display": "display",
        "fonts": "fonts",
        "effects": "effects",
        "palette_effects": "paletteEffects",
        "transitions": "transitions",
        "overlays": "overlays",
        "palettes": "palettes",
        "audio": "audio",
        "microphone": "microphone",
        "sensors": "sensors",
        "gpio": "gpio",
        "clock_faces": "clockFaces",
        "script_updates": "scriptUpdates",
        "ble": "ble",
        "gamepad": "gamepad",
        "gamepad_remote": "gamepadRemote",
        "mqtt_tls": "mqttTls",
        "voice": "voice",
        "boot_sound": "bootSound",
        "enlarge_apps": "enlargeApps",
        "oauth": "oauth",
        "secret": "secret",
        "activation": "activation",
        "crypto": "crypto",
        "tcp": "tcp",
        "layout": "layout",
        "layouts": "layouts",
    },
}


def _parse(answer: dict[str, Any]) -> Capabilities:
    return Capabilities.model_validate_json(json.dumps(answer))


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


@pytest.mark.parametrize("answer", _ANSWERS)
def test_every_key_of_an_answer_is_known(answer: dict[str, Any]) -> None:
    models = _everything_in(_parse(answer))

    assert [model.model_extra for model in models] == [{}] * len(models)


@pytest.mark.parametrize("answer", _ANSWERS)
def test_answer_is_read_completely(answer: dict[str, Any]) -> None:
    dumped = _parse(answer).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == answer


def test_capabilities_of_an_esp32_are_read() -> None:
    capabilities = _parse(ESP32_CAPABILITIES)

    assert capabilities.platform.id == "esp32"
    assert capabilities.display is not None
    assert (capabilities.display.width, capabilities.display.requested_width) == (
        40,
        48,
    )
    assert capabilities.fonts is not None
    assert capabilities.fonts[0].line_height == 6
    assert capabilities.palette_effects == ["EffectTwo"]
    assert capabilities.audio.rtttl is True
    assert capabilities.audio.mp3 is False
    assert capabilities.sensors.light is True
    assert capabilities.script_updates is True
    assert capabilities.gpio is not None
    assert capabilities.gpio.input_only == [[17, 19]]
    assert capabilities.gpio.reserved == [
        ReservedPins(lo=3, hi=4, why="taken in this test")
    ]
    assert capabilities.gpio.defaults == {
        "pinBuzzer": 22,
        "pinLdr": -1,
        "pinMatrix": 14,
    }
    assert capabilities.clock_faces is None
    assert capabilities.layouts is None


def test_capabilities_of_a_tc002_are_read() -> None:
    capabilities = _parse(TC002_CAPABILITIES)

    assert [getattr(capabilities, name) for name in _TOP_FLAGS] == [True] * len(
        _TOP_FLAGS
    )
    assert capabilities.audio.clip is True
    assert capabilities.gpio is None
    assert capabilities.clock_faces == ["faceOne", "faceTwo"]
    assert capabilities.layouts is not None
    assert capabilities.layouts.limits is not None
    assert capabilities.layouts.limits.script_handles_per_script == 3


def test_capabilities_of_the_linux_build_are_read() -> None:
    capabilities = _parse(LINUX_CAPABILITIES)

    assert capabilities.platform.id == "linux"
    assert capabilities.gpio is None
    assert capabilities.effects is None
    assert capabilities.gamepad is False
    assert capabilities.sensors.light is False


def test_missing_flags_are_false() -> None:
    capabilities = _parse({"platform": {"id": "esp32"}})

    assert [getattr(capabilities, name) for name in _TOP_FLAGS] == [False] * len(
        _TOP_FLAGS
    )
    assert capabilities.audio == AudioCapabilities()
    assert [getattr(capabilities.audio, name) for name in _AUDIO_FLAGS] == [
        False
    ] * len(_AUDIO_FLAGS)
    assert capabilities.sensors.light is False


def test_other_missing_values_are_none() -> None:
    capabilities = _parse({"platform": {"id": "esp32"}})

    given = {"platform", "audio", "sensors", *_TOP_FLAGS}
    others = set(Capabilities.model_fields) - given
    assert [getattr(capabilities, name) for name in others] == [None] * len(others)


@pytest.mark.parametrize("key", ["display", "audio", "sensors", "gpio", "layouts"])
def test_nested_object_can_be_empty(key: str) -> None:
    _parse({"platform": {"id": "esp32"}, key: {}})


@pytest.mark.parametrize(
    "answer", [{}, {"platform": {}}, {"platform": None}, {"platform": "esp32"}]
)
def test_platform_is_required(answer: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="platform"):
        _parse(answer)


def test_unknown_names_and_platforms_are_accepted() -> None:
    capabilities = _parse(
        {
            "platform": {"id": "somethingNew"},
            "newFlag": True,
            "audio": {"newSound": True},
        }
    )

    assert capabilities.platform.id == "somethingNew"
    assert capabilities.model_extra == {"newFlag": True}
    assert capabilities.audio.model_extra == {"newSound": True}
