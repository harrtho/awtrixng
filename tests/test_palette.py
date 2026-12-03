"""Tests for palettes in requests."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import Color, Hsv, PaletteStop, PaletteValue, RequestModel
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


def test_types_are_exported() -> None:
    assert {"PaletteStop", "PaletteValue"} <= set(awtrixng.__all__)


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


def test_stop_has_its_wire_names() -> None:
    assert list(PaletteStop.model_fields) == ["color", "pos"]
    assert {name: field.alias for name, field in PaletteStop.model_fields.items()} == {
        "color": "color",
        "pos": "pos",
    }


@pytest.mark.parametrize("pos", [0, 1, 50, 100])
def test_stop_is_sent_with_its_color_and_position(pos: int) -> None:
    stop = PaletteStop(color="#abc", pos=pos)

    assert _sent([stop]) == [{"color": "#AABBCC", "pos": pos}]


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        ("#102030", "#102030"),
        ((16, 32, 48), "#102030"),
        (0x102030, "#102030"),
        (Hsv(200, 50, 60), ["HSV", 200, 50, 60]),
    ],
)
def test_color_of_a_stop_takes_every_form(color: object, sent: object) -> None:
    stop = PaletteStop.model_validate({"color": color, "pos": 5})

    assert _sent([stop]) == [{"color": sent, "pos": 5}]


@pytest.mark.parametrize("container", [list, tuple])
def test_stops_are_sent_in_the_order_given(
    container: Callable[[list[PaletteStop]], object],
) -> None:
    stops = container(
        [
            PaletteStop(color="#0000ff", pos=100),
            PaletteStop(color="#ff0000", pos=0),
            PaletteStop(color="#00ff00", pos=100),
        ]
    )

    assert _sent(stops) == [
        {"color": "#0000FF", "pos": 100},
        {"color": "#FF0000", "pos": 0},
        {"color": "#00FF00", "pos": 100},
    ]


def test_stops_are_held_as_a_new_list() -> None:
    stops = [PaletteStop(color="#102030", pos=1)]

    painting = _painting(tuple(stops))

    assert painting.palette == stops
    assert isinstance(painting.palette, list)
    assert painting.palette is not stops


def test_stop_objects_are_shared_and_checked_again_at_dump() -> None:
    stop = PaletteStop(color="#102030", pos=1)
    painting = _painting([stop])
    assert isinstance(painting.palette, list)

    assert painting.palette[0] is stop
    stop.pos = 7
    with pytest.raises(ValidationError, match="pos"):
        stop.pos = "8"
    assert _wire_dump(painting) == {"palette": [{"color": "#102030", "pos": 7}]}

    stop.__dict__["pos"] = "x"
    with pytest.raises(ValueError, match="holds an invalid value"):
        _wire_dump(painting)
    stop.pos = 7

    painting.palette.append("#fff")
    with pytest.raises(ValueError, match="holds an invalid value"):
        _wire_dump(painting)


@pytest.mark.parametrize("pos", [-1, 101, 2**31, 1.5, 50.0, "50", None, True])
def test_stop_is_not_checked_for_range_but_refuses_other_types(pos: object) -> None:
    # The clock answers a position outside 0 to 100 with an error, so only
    # the type is checked here.
    if isinstance(pos, int) and not isinstance(pos, bool):
        assert PaletteStop(color="#fff", pos=pos).pos == pos
    else:
        with pytest.raises(ValidationError, match="pos"):
            PaletteStop.model_validate({"color": "#fff", "pos": pos})


@pytest.mark.parametrize(
    "stop",
    [
        {"color": "#fff"},
        {"pos": 1},
        {"color": "#fff", "pos": 1, "extra": 2},
        {"color": None, "pos": 1},
        {"color": "palette", "pos": 1},
        {"color": "red", "pos": 1},
    ],
)
def test_stop_with_a_missing_extra_or_invalid_part_is_rejected(
    stop: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        PaletteStop.model_validate(stop)


@pytest.mark.parametrize(
    "palette",
    [
        ["#102030", PaletteStop(color="#102030", pos=1)],
        [PaletteStop(color="#102030", pos=1), "#102030"],
        [PaletteStop(color="#102030", pos=1), [1, 2, 3]],
        (PaletteStop(color="#102030", pos=1), None),
    ],
    ids=["color first", "stop first", "list of numbers", "none"],
)
def test_colors_and_stops_cannot_be_mixed(palette: list[Any] | tuple[Any, ...]) -> None:
    with pytest.raises(ValidationError, match="cannot be mixed"):
        _painting(palette)


def test_dict_is_not_taken_for_a_stop() -> None:
    with pytest.raises(ValidationError, match="palette"):
        _painting([{"color": "#102030", "pos": 1}])


def test_stop_added_in_place_is_sent() -> None:
    painting = _Painting(palette=[PaletteStop(color="#102030", pos=1)])
    assert isinstance(painting.palette, list)

    painting.palette.append(PaletteStop(color="abc", pos=2))

    assert _wire_dump(painting) == {
        "palette": [{"color": "#102030", "pos": 1}, {"color": "#AABBCC", "pos": 2}]
    }


def test_color_added_to_stops_in_place_is_not_sent() -> None:
    painting = _Painting(palette=[PaletteStop(color="#102030", pos=1)])
    assert isinstance(painting.palette, list)

    painting.palette.append("#102030")

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(painting)


def test_stop_added_to_colors_in_place_is_not_sent() -> None:
    painting = _Painting(palette=["#102030"])
    assert isinstance(painting.palette, list)

    painting.palette.append(PaletteStop(color="#102030", pos=1))

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(painting)


def test_stop_is_checked_when_it_is_assigned() -> None:
    stop = PaletteStop(color="#102030", pos=1)
    painting = _Painting(palette=[stop])

    with pytest.raises(ValidationError, match="pos"):
        stop.pos = 1.5  # type: ignore[assignment]

    assert _wire_dump(painting) == {"palette": [{"color": "#102030", "pos": 1}]}


def test_palette_of_stops_can_be_validated_again() -> None:
    painting = _painting([PaletteStop(color="#102030", pos=1)])

    copied = painting.model_copy(update={})

    assert copied == painting
    assert _wire_dump(copied) == _wire_dump(painting)
