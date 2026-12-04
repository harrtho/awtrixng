"""Tests for the commands of a drawing."""

from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import Color, DrawCommand, DrawPixel, DrawPixels, Hsv
from awtrixng.models.base import _wire_dump

_COLORS = [
    ("#ff0000", "#FF0000"),
    ("f00", "#FF0000"),
    (0xFF0000, "#FF0000"),
    (Color(255, 0, 0), "#FF0000"),
    ((255, 0, 0), "#FF0000"),
    ([255, 0, 0], "#FF0000"),
    (Hsv(120, 100, 100), ["HSV", 120, 100, 100]),
    (["HSV", 120, 100, 100], ["HSV", 120, 100, 100]),
]
_BAD_NUMBERS = [1.0, 1.5, True, "1", None, [1]]
_BAD_COLORS = ["red", "", "palette", True, 1.5, 0x1000000, "#11223344", [1, 2]]


def test_types_are_exported() -> None:
    assert {"DrawCommand", "DrawPixel", "DrawPixels"} <= set(awtrixng.__all__)


def test_the_commands_share_a_base() -> None:
    assert issubclass(DrawPixel, DrawCommand)
    assert issubclass(DrawPixels, DrawCommand)


def test_the_base_has_no_wire_form() -> None:
    with pytest.raises(NotImplementedError):
        DrawCommand()._wire()


def test_a_pixel_is_sent_as_a_list() -> None:
    assert DrawPixel(x=3, y=-4)._wire() == ["pixel", 3, -4]


def test_a_pixel_without_a_color_is_sent_without_one() -> None:
    assert DrawPixel(x=0, y=0)._wire() == ["pixel", 0, 0]


@pytest.mark.parametrize(("color", "sent"), _COLORS)
def test_every_form_of_a_color_is_sent_for_a_pixel(color: Any, sent: object) -> None:
    assert DrawPixel(x=1, y=2, color=color)._wire() == ["pixel", 1, 2, sent]


@pytest.mark.parametrize("color", _BAD_COLORS)
def test_a_pixel_refuses_a_bad_color(color: Any) -> None:
    with pytest.raises(ValidationError):
        DrawPixel(x=1, y=2, color=color)


def test_a_pixel_refuses_none_as_its_color() -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        DrawPixel(x=1, y=2, color=None)


@pytest.mark.parametrize("number", [0, -1, 51, 65536, 2**31 - 1, -(2**31)])
def test_a_pixel_takes_numbers_of_32_bits(number: int) -> None:
    assert DrawPixel(x=number, y=number)._wire() == ["pixel", number, number]


@pytest.mark.parametrize("number", [2**31, -(2**31) - 1, 2**32 + 3, 2**63])
@pytest.mark.parametrize("name", ["x", "y"])
def test_a_pixel_refuses_a_number_beyond_32_bits(name: str, number: int) -> None:
    with pytest.raises(ValidationError):
        DrawPixel(**{"x": 1, "y": 1, name: number})


@pytest.mark.parametrize("number", _BAD_NUMBERS)
@pytest.mark.parametrize("name", ["x", "y"])
def test_a_pixel_refuses_what_is_not_a_whole_number(name: str, number: Any) -> None:
    with pytest.raises(ValidationError):
        DrawPixel(**{"x": 1, "y": 1, name: number})


def test_a_pixel_needs_both_positions() -> None:
    with pytest.raises(ValidationError):
        DrawPixel(x=1)  # type: ignore[call-arg]


def test_a_pixel_refuses_an_unknown_field() -> None:
    with pytest.raises(ValidationError):
        DrawPixel(x=1, y=1, z=1)  # type: ignore[call-arg]


def test_a_pixel_is_immutable() -> None:
    pixel = DrawPixel(x=1, y=2)

    with pytest.raises(ValidationError):
        pixel.x = 5  # type: ignore[misc]

    assert pixel.x == 1


def test_pixels_are_equal_and_hashable_by_their_values() -> None:
    first = DrawPixel(x=1, y=2, color="#f00")
    second = DrawPixel(x=1, y=2, color=Color(255, 0, 0))

    assert first == second
    assert hash(first) == hash(second)
    assert first != DrawPixel(x=1, y=2)
    assert len({first, second, DrawPixel(x=2, y=2)}) == 2


def test_a_pixel_is_checked_again_by_a_copy() -> None:
    pixel = DrawPixel(x=1, y=2)

    assert pixel.model_copy(update={"x": 9})._wire() == ["pixel", 9, 2]
    with pytest.raises(ValidationError):
        pixel.model_copy(update={"x": 2**31})


def test_a_pixel_that_is_changed_behind_its_back_is_found_when_sent() -> None:
    pixel = DrawPixel(x=1, y=2)
    pixel.__dict__["x"] = 2**31

    with pytest.raises(ValidationError):
        pixel.model_copy(update={})


def test_pixels_are_sent_with_the_color_first() -> None:
    command = DrawPixels(color="#f00", points=[(1, 2), (3, 4)])

    assert command._wire() == ["pixels", "#FF0000", 1, 2, 3, 4]


@pytest.mark.parametrize(("color", "sent"), _COLORS)
def test_every_form_of_a_color_is_sent_for_pixels(color: Any, sent: object) -> None:
    assert DrawPixels(color=color, points=[(1, 2)])._wire() == ["pixels", sent, 1, 2]


def test_pixels_without_a_color_send_null() -> None:
    assert DrawPixels(color=None, points=[(1, 2)])._wire() == ["pixels", None, 1, 2]


def test_pixels_need_a_color_to_be_given() -> None:
    with pytest.raises(ValidationError):
        DrawPixels(points=[(1, 2)])  # type: ignore[call-arg]


@pytest.mark.parametrize("color", _BAD_COLORS)
def test_pixels_refuse_a_bad_color(color: Any) -> None:
    with pytest.raises(ValidationError):
        DrawPixels(color=color, points=[(1, 2)])


@pytest.mark.parametrize(
    "points",
    [
        [[1, 2], [3, 4]],
        [(1, 2), (3, 4)],
        ((1, 2), (3, 4)),
        ([1, 2], (3, 4)),
    ],
)
def test_points_are_held_as_a_tuple_of_tuples(points: Any) -> None:
    command = DrawPixels(color="#f00", points=points)

    assert command.points == ((1, 2), (3, 4))
    assert hash(command) == hash(DrawPixels(color="#f00", points=[(1, 2), (3, 4)]))


def test_points_that_are_changed_later_are_not_seen() -> None:
    points = [[1, 2]]
    command = DrawPixels(color="#f00", points=points)

    points.append([3, 4])
    points[0][0] = 9

    assert command._wire() == ["pixels", "#FF0000", 1, 2]


@pytest.mark.parametrize(
    "points",
    [
        [],
        (),
        [(1,)],
        [(1, 2, 3)],
        [()],
        [1, 2],
        [(1, 2), (3,)],
        [(1.0, 2)],
        [(1, True)],
        [(1, "2")],
        [(1, None)],
        [(2**31, 0)],
        [(0, -(2**31) - 1)],
        "12",
        b"12",
        None,
        5,
        {(1, 2)},
        {1: 2},
        iter([(1, 2)]),
    ],
)
def test_pixels_refuse_bad_points(points: Any) -> None:
    with pytest.raises(ValidationError):
        DrawPixels(color="#f00", points=points)


def test_pixels_take_numbers_of_32_bits() -> None:
    command = DrawPixels(color=None, points=[(-(2**31), 2**31 - 1)])

    assert command._wire() == ["pixels", None, -(2**31), 2**31 - 1]


def test_pixels_take_many_points() -> None:
    points = [(number, number % 16) for number in range(1000)]

    command = DrawPixels(color="#f00", points=points)

    assert command._wire()[2:] == [value for point in points for value in point]


def test_pixels_are_immutable() -> None:
    command = DrawPixels(color="#f00", points=[(1, 2)])

    with pytest.raises(ValidationError):
        command.points = ((3, 4),)  # type: ignore[misc]

    assert command.points == ((1, 2),)


def test_pixels_are_checked_again_by_a_copy() -> None:
    command = DrawPixels(color="#f00", points=[(1, 2)])

    assert command.model_copy(update={"color": None})._wire() == [
        "pixels",
        None,
        1,
        2,
    ]
    assert command.model_copy(update={})._wire() == ["pixels", "#FF0000", 1, 2]
    with pytest.raises(ValidationError):
        command.model_copy(update={"points": []})


def test_a_command_is_dumped_on_its_own() -> None:
    # The dump of a model is not the wire form, which only a drawing sends.
    command = DrawPixel(x=1, y=2, color="#f00")

    assert _wire_dump(command) == {"x": 1, "y": 2, "color": "#FF0000"}
