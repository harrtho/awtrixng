"""Tests for the commands of a drawing."""

from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    Color,
    DrawCircle,
    DrawCircleFill,
    DrawCommand,
    DrawLine,
    DrawPixel,
    DrawPixels,
    DrawRect,
    DrawRectFill,
    DrawText,
    Hsv,
)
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
    assert {
        "DrawCircle",
        "DrawCircleFill",
        "DrawCommand",
        "DrawLine",
        "DrawPixel",
        "DrawPixels",
        "DrawRect",
        "DrawRectFill",
        "DrawText",
    } <= set(awtrixng.__all__)


def test_the_commands_share_a_base() -> None:
    commands: list[Any] = [DrawPixel, DrawPixels, DrawLine, DrawRect, DrawRectFill]
    commands += [DrawCircle, DrawCircleFill, DrawText]

    assert all(issubclass(command, DrawCommand) for command in commands)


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


_SHAPES: list[tuple[Any, dict[str, Any], list[Any]]] = [
    (DrawLine, {"x1": 1, "y1": 2, "x2": 3, "y2": 4}, ["line", 1, 2, 3, 4]),
    (DrawRect, {"x": 1, "y": 2, "w": 3, "h": 4}, ["rect", 1, 2, 3, 4]),
    (DrawRectFill, {"x": 1, "y": 2, "w": 3, "h": 4}, ["rectFill", 1, 2, 3, 4]),
    (DrawCircle, {"cx": 1, "cy": 2, "r": 3}, ["circle", 1, 2, 3]),
    (DrawCircleFill, {"cx": 1, "cy": 2, "r": 3}, ["circleFill", 1, 2, 3]),
    (DrawText, {"x": 1, "y": 2, "text": "Hi"}, ["text", 1, 2, "Hi"]),
]
_SHAPE_IDS = [shape.__name__ for shape, _, _ in _SHAPES]


@pytest.mark.parametrize(("shape", "values", "sent"), _SHAPES, ids=_SHAPE_IDS)
def test_a_shape_without_a_color_is_sent_without_one(
    shape: Any, values: dict[str, Any], sent: list[Any]
) -> None:
    assert shape(**values)._wire() == sent


@pytest.mark.parametrize(("shape", "values", "sent"), _SHAPES, ids=_SHAPE_IDS)
@pytest.mark.parametrize(("color", "wire"), _COLORS)
def test_every_form_of_a_color_is_sent_for_a_shape(
    shape: Any,
    values: dict[str, Any],
    sent: list[Any],
    color: Any,
    wire: object,
) -> None:
    assert shape(**values, color=color)._wire() == [*sent, wire]


@pytest.mark.parametrize(("shape", "values", "sent"), _SHAPES, ids=_SHAPE_IDS)
@pytest.mark.parametrize("color", _BAD_COLORS)
def test_a_shape_refuses_a_bad_color(
    shape: Any, values: dict[str, Any], sent: list[Any], color: Any
) -> None:
    with pytest.raises(ValidationError):
        shape(**values, color=color)


@pytest.mark.parametrize(("shape", "values", "sent"), _SHAPES, ids=_SHAPE_IDS)
def test_a_shape_refuses_none_as_its_color(
    shape: Any, values: dict[str, Any], sent: list[Any]
) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        shape(**values, color=None)


def _numbers() -> list[tuple[Any, dict[str, Any], str]]:
    return [
        (shape, values, name)
        for shape, values, _ in _SHAPES
        for name in values
        if name != "text"
    ]


@pytest.mark.parametrize(("shape", "values", "name"), _numbers())
@pytest.mark.parametrize("number", [0, -1, 2**31 - 1, -(2**31), 65536])
def test_a_shape_takes_numbers_of_32_bits(
    shape: Any, values: dict[str, Any], name: str, number: int
) -> None:
    command = shape(**{**values, name: number})

    assert number in command._wire()


@pytest.mark.parametrize(("shape", "values", "name"), _numbers())
@pytest.mark.parametrize("number", [2**31, -(2**31) - 1, 2**32 + 3, 2**63])
def test_a_shape_refuses_a_number_beyond_32_bits(
    shape: Any, values: dict[str, Any], name: str, number: int
) -> None:
    with pytest.raises(ValidationError):
        shape(**{**values, name: number})


@pytest.mark.parametrize(("shape", "values", "name"), _numbers())
@pytest.mark.parametrize("number", _BAD_NUMBERS)
def test_a_shape_refuses_what_is_not_a_whole_number(
    shape: Any, values: dict[str, Any], name: str, number: Any
) -> None:
    with pytest.raises(ValidationError):
        shape(**{**values, name: number})


@pytest.mark.parametrize(("shape", "values", "sent"), _SHAPES, ids=_SHAPE_IDS)
def test_a_shape_needs_every_value(
    shape: Any, values: dict[str, Any], sent: list[Any]
) -> None:
    for name in values:
        with pytest.raises(ValidationError):
            shape(**{key: value for key, value in values.items() if key != name})


@pytest.mark.parametrize(("shape", "values", "sent"), _SHAPES, ids=_SHAPE_IDS)
def test_a_shape_refuses_an_unknown_field(
    shape: Any, values: dict[str, Any], sent: list[Any]
) -> None:
    with pytest.raises(ValidationError):
        shape(**values, z=1)


@pytest.mark.parametrize(("shape", "values", "sent"), _SHAPES, ids=_SHAPE_IDS)
def test_a_shape_is_immutable_equal_and_hashable(
    shape: Any, values: dict[str, Any], sent: list[Any]
) -> None:
    command = shape(**values, color="#f00")
    same = shape(**values, color=Color(255, 0, 0))

    with pytest.raises(ValidationError):
        setattr(command, next(iter(values)), 0)
    assert command == same
    assert hash(command) == hash(same)
    assert command != shape(**values)
    assert len({command, same}) == 1


@pytest.mark.parametrize(("shape", "values", "sent"), _SHAPES, ids=_SHAPE_IDS)
def test_a_shape_is_checked_again_by_a_copy(
    shape: Any, values: dict[str, Any], sent: list[Any]
) -> None:
    command = shape(**values)
    name = next(iter(values))

    assert command.model_copy(update={"color": "#f00"})._wire() == [*sent, "#FF0000"]
    with pytest.raises(ValidationError):
        command.model_copy(update={name: 2**31})


def test_different_shapes_are_not_equal() -> None:
    rect = DrawRect(x=1, y=2, w=3, h=4)
    circle = DrawCircle(cx=1, cy=2, r=3)

    assert rect != DrawRectFill(x=1, y=2, w=3, h=4)  # type: ignore[comparison-overlap]
    assert circle != DrawCircleFill(cx=1, cy=2, r=3)  # type: ignore[comparison-overlap]


def test_a_rectangle_may_be_empty_or_negative() -> None:
    # The clock draws nothing for these, so they are sent.
    assert DrawRect(x=0, y=0, w=0, h=-3)._wire() == ["rect", 0, 0, 0, -3]
    assert DrawRectFill(x=0, y=0, w=-1, h=0)._wire() == ["rectFill", 0, 0, -1, 0]


def test_a_circle_may_have_no_radius_or_a_negative_one() -> None:
    assert DrawCircle(cx=0, cy=0, r=0)._wire() == ["circle", 0, 0, 0]
    assert DrawCircleFill(cx=0, cy=0, r=-1)._wire() == ["circleFill", 0, 0, -1]


@pytest.mark.parametrize("text", ["", " ", "A\nB", 'say "hi" \\', "äö日", "\U0001f600"])
def test_any_text_is_sent_as_it_is(text: str) -> None:
    assert DrawText(x=0, y=1, text=text)._wire() == ["text", 0, 1, text]


@pytest.mark.parametrize("text", [5, 1.5, True, None, b"text", ["a"], {"a": 1}])
def test_a_text_must_be_a_str(text: Any) -> None:
    with pytest.raises(ValidationError):
        DrawText(x=0, y=1, text=text)
