"""Tests for the state of the display."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    Color,
    DisplayState,
    MoodlightState,
    OverlaySettings,
    ResponseModel,
)
from tests.answers import DISPLAY_STATE, PLAIN_DISPLAY_STATE
from tests.unknown_fields import unknown_fields

# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    DisplayState: {
        "power": "power",
        "brightness": "brightness",
        "overlay": "overlay",
        "overlay_settings": "overlaySettings",
        "moodlight": "moodlight",
    },
    OverlaySettings: {"speed": "speed", "palette": "palette", "blend": "blend"},
    MoodlightState: {"color": "color", "brightness": "brightness"},
}


def _parse(answer: dict[str, Any]) -> DisplayState:
    return DisplayState.model_validate_json(json.dumps(answer))


def _with_settings(**settings: object) -> DisplayState:
    return _parse({"power": True, "overlaySettings": settings})


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


@pytest.mark.parametrize("answer", [DISPLAY_STATE, PLAIN_DISPLAY_STATE])
def test_every_key_of_an_answer_is_known(answer: dict[str, Any]) -> None:
    assert unknown_fields(_parse(answer)) == []


@pytest.mark.parametrize("answer", [DISPLAY_STATE, PLAIN_DISPLAY_STATE])
def test_answer_is_read_completely(answer: dict[str, Any]) -> None:
    dumped = _parse(answer).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == answer


def test_state_with_an_overlay_and_the_mood_light_is_read() -> None:
    state = _parse(DISPLAY_STATE)

    assert state.power is False
    assert state.brightness == 33
    assert state.overlay == "thunder"
    assert state.overlay_settings == OverlaySettings(
        speed=1.75, palette=["#0A5C36", "#C8A21E", "#5B1E8F"], blend=False
    )
    assert state.moodlight == MoodlightState(color=Color(30, 144, 200), brightness=45)


def test_state_without_an_overlay_and_the_mood_light_is_read() -> None:
    state = _parse(PLAIN_DISPLAY_STATE)

    assert state.power is True
    assert state.overlay is None
    assert state.overlay_settings == OverlaySettings(
        speed=1.0, palette=None, blend=True
    )
    assert state.moodlight is None


@pytest.mark.parametrize("color", ["#1E90C8", "1e90c8", 0x1E90C8])
def test_color_of_the_mood_light_is_read(color: str | int) -> None:
    state = _parse({"power": True, "moodlight": {"color": color}})

    assert state.moodlight is not None
    assert state.moodlight.color == Color(30, 144, 200)


@pytest.mark.parametrize(
    "palette",
    [
        "Sunset",
        [],
        ["#010203", [4, 5, 6], ["HSV", 7, 8, 9], 10],
        [{"color": "#010203", "pos": 5}, {"color": "#040506", "pos": 95}],
    ],
    ids=["name", "empty", "colors", "stops"],
)
def test_palette_is_kept_as_sent(palette: str | list[Any]) -> None:
    settings = _with_settings(palette=palette).overlay_settings

    assert settings is not None
    assert settings.palette == palette


def test_only_the_power_switch_is_needed() -> None:
    state = _parse({"power": False})

    others = set(DisplayState.model_fields) - {"power"}
    assert state.power is False
    assert state.model_fields_set == {"power"}
    assert [getattr(state, name) for name in others] == [None] * len(others)


@pytest.mark.parametrize("key", ["overlaySettings", "moodlight"])
def test_nested_object_can_be_empty(key: str) -> None:
    _parse({"power": True, key: {}})


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {name: value for name, value in DISPLAY_STATE.items() if name != "power"},
    ],
    ids=["empty", "all-but-power"],
)
def test_power_switch_is_required(answer: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="power"):
        _parse(answer)


@pytest.mark.parametrize("color", ["teal", True, -1, [1, 2, 3]])
def test_invalid_color_of_the_mood_light_is_rejected(color: object) -> None:
    with pytest.raises(ValidationError, match="color"):
        _parse({"power": True, "moodlight": {"color": color}})


def test_unknown_names_and_values_are_accepted() -> None:
    state = _parse(
        {
            **DISPLAY_STATE,
            "newKey": 1,
            "overlay": "somethingNew",
            "overlaySettings": {"speed": 25, "newPart": True},
            "moodlight": {"newPart": False},
        }
    )

    assert state.model_extra == {"newKey": 1}
    assert state.overlay == "somethingNew"
    assert state.overlay_settings is not None
    # Answers have no ranges.
    assert state.overlay_settings.speed == 25
    assert state.overlay_settings.model_extra == {"newPart": True}
    assert state.moodlight is not None
    assert state.moodlight.model_extra == {"newPart": False}
