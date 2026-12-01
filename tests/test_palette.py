"""Tests for palettes in requests."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import Color, Hsv, PaletteValue, RequestModel
from awtrixng.models.base import _wire_dump


class _Painting(RequestModel):
    """Stand-in for a request with a palette."""

    palette: PaletteValue | None = None


class _Title(str):
    """A text that writes itself differently from what it holds."""

    def __str__(self) -> str:
        return "something else"


def _painting(palette: object) -> _Painting:
    return _Painting.model_validate({"palette": palette})


def _sent(palette: object) -> object:
    return _wire_dump(_painting(palette))["palette"]


def test_type_is_exported() -> None:
    assert "PaletteValue" in awtrixng.__all__


@pytest.mark.parametrize(
    "name",
    ["Ocean", "oCEAN", "my palette", "", "fff", "#102030", "102030", "HSV", "palette"],
)
def test_text_is_a_name_and_sent_unchanged(name: str) -> None:
    assert _painting(name).palette == name
    assert _sent(name) == name


def test_name_of_a_str_subclass_becomes_a_plain_str() -> None:
    palette = _painting(_Title("Ocean")).palette

    assert type(palette) is str
    assert palette == "Ocean"
    assert _sent(_Title("Ocean")) == "Ocean"


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        (Color(16, 32, 48), "#102030"),
        ("#102030", "#102030"),
        ("102030", "#102030"),
        ("#abc", "#AABBCC"),
        ("abc", "#AABBCC"),
        ([16, 32, 48], "#102030"),
        ((16, 32, 48), "#102030"),
        (0x102030, "#102030"),
        (0, "#000000"),
        (Hsv(200, 50, 60), ["HSV", 200, 50, 60]),
        (["HSV", 200, 50, 60], ["HSV", 200, 50, 60]),
        (Hsv(-2147483648, 50, 60), ["HSV", -2147483648, 50, 60]),
        (["HSV", -2147483648, 50, 60], ["HSV", -2147483648, 50, 60]),
        (Hsv(2147483647, 50, 60), ["HSV", 2147483647, 50, 60]),
        (["HSV", 2147483647, 50, 60], ["HSV", 2147483647, 50, 60]),
    ],
)
def test_every_form_of_a_color_can_be_an_item(color: object, sent: object) -> None:
    assert _sent([color]) == [sent]


@pytest.mark.parametrize("container", [list, tuple])
def test_colors_are_sent_in_their_order(
    container: Callable[[list[object]], object],
) -> None:
    colors = container(["#0000ff", Hsv(10, 20, 30), [1, 2, 3], 0xABCDEF])

    assert _sent(colors) == ["#0000FF", ["HSV", 10, 20, 30], "#010203", "#ABCDEF"]


def test_colors_are_held_as_a_list_of_colors() -> None:
    painting = _painting(("#102030", ["HSV", 1, 2, 3]))

    assert painting.palette == [Color(16, 32, 48), Hsv(1, 2, 3)]


@pytest.mark.parametrize("numbers", [[255, 0, 0], (255, 0, 0)])
def test_three_numbers_are_three_colors(numbers: object) -> None:
    assert _sent(numbers) == ["#0000FF", "#000000", "#000000"]


# The clock decides how many colors a palette can have.
@pytest.mark.parametrize("count", [0, 1, 16, 17, 100])
def test_number_of_colors_is_not_checked(count: int) -> None:
    assert _sent(["#102030"] * count) == ["#102030"] * count


@pytest.mark.parametrize(
    "palette",
    [
        b"Ocean",
        bytearray(b"Ocean"),
        {"#102030"},
        frozenset({"#102030"}),
        {"color": "#102030"},
        (color for color in ["#102030"]),
        range(3),
        Color(1, 2, 3),
        Hsv(1, 2, 3),
        5,
        1.5,
        True,
    ],
    ids=lambda palette: type(palette).__name__,
)
def test_other_types_are_rejected(palette: object) -> None:
    with pytest.raises(ValidationError, match="palette"):
        _painting(palette)


@pytest.mark.parametrize(
    "palette",
    [
        # One HSV color is not a list of colors.
        ["HSV", 0, 100, 100],
        [None],
        [""],
        ["red"],
        ["palette"],
        ["#10203040"],
        [True],
        [1.5],
        [-1],
        [0x1000000],
        [[]],
        [[1, 2]],
        [[256, 0, 0]],
        [["HSV", 1, 101, 1]],
        [["HSV", -2147483649, 1, 1]],
        [["HSV", 2147483648, 1, 1]],
        [["hsv", 1, 2, 3]],
        [["#102030"]],
        [{"color": "#102030", "pos": 0}],
        ["#102030", "red"],
    ],
)
def test_list_with_an_invalid_color_is_rejected(palette: list[Any]) -> None:
    with pytest.raises(ValidationError, match="palette"):
        _painting(palette)


def test_given_list_is_copied() -> None:
    colors: list[str] = ["#102030"]
    painting = _Painting(palette=colors)

    colors.append("not a color")

    assert painting.palette is not colors
    assert _wire_dump(painting) == {"palette": ["#102030"]}


def test_color_added_in_place_is_sent() -> None:
    painting = _Painting(palette=["#102030"])
    assert isinstance(painting.palette, list)

    painting.palette.append("abc")

    assert _wire_dump(painting) == {"palette": ["#102030", "#AABBCC"]}


@pytest.mark.parametrize(
    "item",
    [
        "not a color",
        None,
        [1, 2],
        0x1000000,
        ["HSV", -2147483649, 1, 1],
        ["HSV", 2147483648, 1, 1],
    ],
)
def test_invalid_color_added_in_place_is_not_sent(item: object) -> None:
    painting = _Painting(palette=["#102030"])
    assert isinstance(painting.palette, list)

    painting.palette.append(item)

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(painting)


@pytest.mark.parametrize("palette", ["Ocean", ["#102030", ["HSV", 1, 2, 3]], []])
def test_palette_can_be_validated_again(palette: str | list[Any]) -> None:
    painting = _painting(palette)

    copied = painting.model_copy(update={})

    assert copied == painting
    assert _wire_dump(copied) == _wire_dump(painting)


def test_assigned_palette_is_checked() -> None:
    painting = _Painting(palette="Ocean")

    with pytest.raises(ValidationError, match="palette"):
        painting.palette = ["red"]

    assert painting.palette == "Ocean"
