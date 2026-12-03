"""Tests for the icon types of the payload."""

from typing import Any, get_args

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import IconMode, PlacedIcon
from awtrixng.models.base import _wire_dump


def test_the_icon_types_are_exported() -> None:
    assert {"IconMode", "PlacedIcon"} <= set(awtrixng.__all__)


def test_the_icon_modes() -> None:
    assert get_args(IconMode) == ("fixed", "pushOnce", "push")


def test_wire_names() -> None:
    assert list(PlacedIcon.model_fields) == ["icon", "x", "y"]
    assert {name: field.alias for name, field in PlacedIcon.model_fields.items()} == {
        "icon": "icon",
        "x": "x",
        "y": "y",
    }


def test_only_the_given_values_are_sent() -> None:
    assert _wire_dump(PlacedIcon(icon="lamp")) == {"icon": "lamp"}
    assert _wire_dump(PlacedIcon(icon="lamp", y=2)) == {"icon": "lamp", "y": 2}


def test_zero_positions_are_sent() -> None:
    assert _wire_dump(PlacedIcon(icon="lamp", x=0, y=0)) == {
        "icon": "lamp",
        "x": 0,
        "y": 0,
    }


def test_an_empty_icon_is_sent_unchanged() -> None:
    # The clock answers an empty icon with an error, so it is left to the clock.
    assert _wire_dump(PlacedIcon(icon="")) == {"icon": ""}


@pytest.mark.parametrize("position", [-65535, -1, 65535, 65536, 2**32 + 3])
def test_positions_are_sent_unchanged(position: int) -> None:
    # The clock refuses a position outside -65535 to 65535, so there is no check.
    assert _wire_dump(PlacedIcon(icon="lamp", x=position)) == {
        "icon": "lamp",
        "x": position,
    }


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"x": 1},
        {"icon": None},
        {"icon": 5},
        {"icon": "lamp", "x": None},
        {"icon": "lamp", "y": None},
        {"icon": "lamp", "x": 1.5},
        {"icon": "lamp", "x": True},
        {"icon": "lamp", "y": "1"},
        {"icon": "lamp", "z": 1},
    ],
)
def test_invalid_icons_are_refused(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        PlacedIcon(**values)


def test_the_icon_is_not_a_positional_argument() -> None:
    icon_type: Any = PlacedIcon
    with pytest.raises(TypeError):
        icon_type("lamp")


def test_a_position_that_is_assigned_is_checked() -> None:
    icon = PlacedIcon(icon="lamp", x=1)

    with pytest.raises(ValidationError):
        icon.x = 1.5  # type: ignore[assignment]

    assert _wire_dump(icon) == {"icon": "lamp", "x": 1}
