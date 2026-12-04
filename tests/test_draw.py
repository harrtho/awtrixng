"""Tests for the commands of a drawing."""

import base64
from typing import Any, ClassVar

import pytest
from pydantic import ValidationError, field_validator

import awtrixng
from awtrixng import (
    Color,
    DrawBitmap,
    DrawCircle,
    DrawCircleFill,
    DrawCommand,
    Drawing,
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
        "DrawBitmap",
        "DrawCircle",
        "DrawCircleFill",
        "DrawCommand",
        "DrawLine",
        "DrawPixel",
        "DrawPixels",
        "DrawRect",
        "DrawRectFill",
        "DrawText",
        "Drawing",
    } <= set(awtrixng.__all__)


def test_the_commands_share_a_base() -> None:
    commands: list[Any] = [DrawPixel, DrawPixels, DrawLine, DrawRect, DrawRectFill]
    commands += [DrawCircle, DrawCircleFill, DrawText, DrawBitmap]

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


_RED_GREEN = bytes([255, 0, 0, 0, 255, 0])


def _bitmap(**values: Any) -> DrawBitmap:
    return DrawBitmap(**{"x": 1, "y": 2, "w": 2, "h": 1, "data": _RED_GREEN, **values})


def test_bytes_are_sent_as_base64() -> None:
    assert _bitmap()._wire() == ["bitmap", 1, 2, 2, 1, "/wAAAP8A"]


@pytest.mark.parametrize(
    "data",
    [bytes(3), bytes(range(255)), b"\xfb\xff\xbf" * 7, bytes(3000)],
)
def test_the_base64_is_standard_padded_and_on_one_line(data: bytes) -> None:
    command = DrawBitmap(x=0, y=0, w=len(data) // 3, h=1, data=data)

    assert command._wire()[5] == base64.b64encode(data).decode("ascii")


def test_base64_with_plus_and_slash_is_not_the_url_form() -> None:
    sent = _bitmap(data=b"\xfb\xff\xbf" * 2)._wire()[5]

    assert sent == "+/+/+/+/"


def test_bytes_that_need_padding_are_padded() -> None:
    sent = DrawBitmap(x=0, y=0, w=1, h=1, data=b"\x00\x01\x02")._wire()[5]

    assert sent == "AAEC"
    assert DrawBitmap(x=0, y=0, w=2, h=2, data=bytes(12))._wire()[5] == "A" * 16


def test_colors_are_sent_as_a_list() -> None:
    command = _bitmap(data=["#f00", (0, 255, 0)])

    assert command._wire() == ["bitmap", 1, 2, 2, 1, ["#FF0000", "#00FF00"]]


def test_colors_of_every_form_are_sent() -> None:
    forms: list[Any] = [color for color, _ in _COLORS]
    command = DrawBitmap(x=0, y=0, w=len(forms), h=1, data=forms)

    assert command._wire()[5] == [sent for _, sent in _COLORS]


@pytest.mark.parametrize("kind", [list, tuple])
def test_colors_are_held_as_a_tuple(kind: Any) -> None:
    command = _bitmap(data=kind(["#f00", Hsv(0, 100, 100)]))

    assert command.data == (Color(255, 0, 0), Hsv(0, 100, 100))
    assert hash(command) == hash(_bitmap(data=["#f00", Hsv(0, 100, 100)]))


def test_colors_that_are_changed_later_are_not_seen() -> None:
    colors = ["#f00", "#0f0"]
    command = _bitmap(data=colors)

    colors[0] = "#00f"

    assert command._wire()[5] == ["#FF0000", "#00FF00"]


def test_a_subclass_of_bytes_is_held_as_plain_bytes() -> None:
    class Odd(bytes):
        def __bytes__(self) -> bytes:
            return b"other"

        def __iter__(self) -> Any:
            return iter(b"other")

    command = _bitmap(data=Odd(_RED_GREEN))

    assert type(command.data) is bytes
    assert command.data == _RED_GREEN


@pytest.mark.parametrize(
    "data",
    [
        "/wAAAP8A",
        "#f00#0f0",
        bytearray(_RED_GREEN),
        memoryview(_RED_GREEN),
        None,
        5,
        {"a": 1, "b": 2},
        {"#f00", "#0f0"},
        iter(["#f00", "#0f0"]),
        ["#f00", None],
        ["#f00", "red"],
        ["#f00", True],
        ["#f00", [1, 2]],
        ["#f00", "palette"],
        [["#f00"], ["#0f0"]],
    ],
)
def test_data_of_another_kind_is_refused(data: Any) -> None:
    with pytest.raises(ValidationError):
        _bitmap(data=data)


@pytest.mark.parametrize("length", [0, 1, 2, 3, 4, 5, 7, 8, 9, 60])
def test_bytes_of_another_length_than_three_for_each_pixel_are_refused(
    length: int,
) -> None:
    with pytest.raises(ValidationError, match="needs 6 bytes"):
        _bitmap(data=bytes(length))


@pytest.mark.parametrize("length", [0, 1, 3, 4, 100])
def test_colors_of_another_number_than_one_for_each_pixel_are_refused(
    length: int,
) -> None:
    with pytest.raises(ValidationError, match="needs 2 colors"):
        _bitmap(data=["#f00"] * length)


def test_the_length_follows_the_size() -> None:
    assert DrawBitmap(x=0, y=0, w=3, h=2, data=bytes(18))._wire()[3:5] == [3, 2]
    assert DrawBitmap(x=0, y=0, w=3, h=2, data=["#f00"] * 6)._wire()[3:5] == [3, 2]
    with pytest.raises(ValidationError):
        DrawBitmap(x=0, y=0, w=3, h=2, data=bytes(12))
    with pytest.raises(ValidationError):
        DrawBitmap(x=0, y=0, w=2, h=3, data=bytes(12))


@pytest.mark.parametrize("size", [0, -1, -2, 2**31, 2**32 + 3, 1.0, True, None, "2"])
@pytest.mark.parametrize("name", ["w", "h"])
def test_a_size_below_one_or_not_a_whole_number_is_refused(
    name: str, size: Any
) -> None:
    with pytest.raises(ValidationError):
        _bitmap(**{name: size, "data": bytes(3 * 4)})


@pytest.mark.parametrize("size", [0, -1, 2**31 - 1])
def test_a_size_that_is_refused_is_not_sent_with_empty_data(size: int) -> None:
    with pytest.raises(ValidationError):
        _bitmap(w=size, data=b"")
    with pytest.raises(ValidationError):
        _bitmap(w=size, data=[])


@pytest.mark.parametrize("number", [0, -1, 2**31 - 1, -(2**31)])
@pytest.mark.parametrize("name", ["x", "y"])
def test_a_bitmap_takes_a_position_of_32_bits(name: str, number: int) -> None:
    assert number in _bitmap(**{name: number})._wire()


@pytest.mark.parametrize("number", [2**31, -(2**31) - 1, 2**32 + 3, 1.0, True, None])
@pytest.mark.parametrize("name", ["x", "y"])
def test_a_bitmap_refuses_a_bad_position(name: str, number: Any) -> None:
    with pytest.raises(ValidationError):
        _bitmap(**{name: number})


def test_a_bitmap_has_no_color() -> None:
    with pytest.raises(ValidationError):
        _bitmap(color="#f00")


@pytest.mark.parametrize("name", ["x", "y", "w", "h", "data"])
def test_a_bitmap_needs_every_value(name: str) -> None:
    values: dict[str, Any] = {"x": 1, "y": 2, "w": 2, "h": 1, "data": _RED_GREEN}
    del values[name]

    with pytest.raises(ValidationError):
        DrawBitmap(**values)


def test_a_bitmap_is_immutable_equal_and_hashable() -> None:
    command = _bitmap()

    with pytest.raises(ValidationError):
        command.data = b"x"  # type: ignore[misc]
    assert command == _bitmap()
    assert hash(command) == hash(_bitmap())
    assert command != _bitmap(x=0)
    assert command != _bitmap(data=["#f00", "#0f0"])


def test_a_bitmap_is_checked_again_by_a_copy() -> None:
    command = _bitmap()

    assert command.model_copy(update={"x": 5})._wire()[1] == 5
    with pytest.raises(ValidationError):
        command.model_copy(update={"w": 3})
    with pytest.raises(ValidationError):
        command.model_copy(update={"data": bytes(5)})
    assert command.model_copy(update={"w": 1, "data": bytes(3)}).w == 1


def test_a_bitmap_of_the_whole_display_is_sent() -> None:
    command = DrawBitmap(x=0, y=0, w=52, h=16, data=bytes(52 * 16 * 3))

    assert len(command._wire()[5]) == 52 * 16 * 4


def test_a_new_drawing_is_empty() -> None:
    drawing = Drawing()

    assert len(drawing) == 0
    assert not drawing
    assert drawing.commands == ()
    assert list(drawing) == []


def test_each_method_adds_its_command_with_the_values_by_position() -> None:
    drawing = (
        Drawing()
        .pixel(1, 2, "#f00")
        .pixels("#0f0", [(3, 4), (5, 6)])
        .line(1, 2, 3, 4, "#00f")
        .rect(1, 2, 3, 4, "#fff")
        .rect_fill(5, 6, 7, 8, "#111")
        .circle(9, 10, 3, "#222")
        .circle_fill(11, 12, 4, "#333")
        .text(13, 1, "Hi", "#444")
        .bitmap(0, 0, 1, 1, b"\x01\x02\x03")
    )

    assert drawing.commands == (
        DrawPixel(x=1, y=2, color="#f00"),
        DrawPixels(color="#0f0", points=[(3, 4), (5, 6)]),
        DrawLine(x1=1, y1=2, x2=3, y2=4, color="#00f"),
        DrawRect(x=1, y=2, w=3, h=4, color="#fff"),
        DrawRectFill(x=5, y=6, w=7, h=8, color="#111"),
        DrawCircle(cx=9, cy=10, r=3, color="#222"),
        DrawCircleFill(cx=11, cy=12, r=4, color="#333"),
        DrawText(x=13, y=1, text="Hi", color="#444"),
        DrawBitmap(x=0, y=0, w=1, h=1, data=b"\x01\x02\x03"),
    )
    assert len(drawing) == 9


def test_a_color_that_is_left_out_stays_out() -> None:
    drawing = (
        Drawing()
        .pixel(1, 2)
        .line(1, 2, 3, 4)
        .rect(1, 2, 3, 4)
        .rect_fill(1, 2, 3, 4)
        .circle(1, 2, 3)
        .circle_fill(1, 2, 3)
        .text(1, 2, "A")
    )

    assert [command._wire() for command in drawing] == [
        ["pixel", 1, 2],
        ["line", 1, 2, 3, 4],
        ["rect", 1, 2, 3, 4],
        ["rectFill", 1, 2, 3, 4],
        ["circle", 1, 2, 3],
        ["circleFill", 1, 2, 3],
        ["text", 1, 2, "A"],
    ]


def test_a_color_of_none_leaves_it_out_for_a_method() -> None:
    assert Drawing().pixel(1, 2, None).commands == (DrawPixel(x=1, y=2),)


def test_pixels_without_a_color_send_null_from_the_builder() -> None:
    assert Drawing().pixels(None, [(1, 2)]).commands[0]._wire() == [
        "pixels",
        None,
        1,
        2,
    ]


def test_a_method_leaves_the_drawing_it_was_called_on_as_it_was() -> None:
    base = Drawing().pixel(1, 1)

    first = base.pixel(2, 2)
    second = base.line(0, 0, 1, 1)

    assert len(base) == 1
    assert len(first) == len(second) == 2
    assert first != second
    assert first is not base


def test_a_method_that_gets_a_bad_value_raises_and_changes_nothing() -> None:
    base = Drawing().pixel(1, 1)

    with pytest.raises(ValidationError):
        base.pixel(2**31, 0)
    with pytest.raises(ValidationError):
        base.pixel(0, 0, "red")
    with pytest.raises(ValidationError):
        base.pixels("#f00", [])
    with pytest.raises(ValidationError):
        base.bitmap(0, 0, 2, 2, bytes(3))

    assert len(base) == 1


def test_a_drawing_is_made_from_commands() -> None:
    commands = [DrawPixel(x=1, y=2), DrawRect(x=0, y=0, w=2, h=2)]

    assert Drawing(commands).commands == tuple(commands)
    assert Drawing(iter(commands)).commands == tuple(commands)
    assert Drawing(tuple(commands)) == Drawing(commands)
    assert Drawing(Drawing(commands)) == Drawing(commands)


def test_a_list_that_is_changed_later_is_not_seen_by_the_drawing() -> None:
    commands = [DrawPixel(x=1, y=2)]
    drawing = Drawing(commands)

    commands.append(DrawPixel(x=3, y=4))

    assert len(drawing) == 1


@pytest.mark.parametrize(
    "item", ["pixel", ["pixel", 1, 2], {"x": 1, "y": 2}, None, 5, Drawing()]
)
def test_a_drawing_holds_only_commands(item: Any) -> None:
    with pytest.raises(TypeError, match="holds commands"):
        Drawing([DrawPixel(x=1, y=2), item])
    with pytest.raises(TypeError, match="holds commands"):
        Drawing().add(item)


def test_a_string_is_not_a_list_of_commands() -> None:
    with pytest.raises(TypeError):
        Drawing("abc")  # type: ignore[arg-type]


def test_add_appends_a_command_that_was_made_by_hand() -> None:
    command = DrawText(x=0, y=1, text="Hi")

    drawing = Drawing().pixel(0, 0).add(command)

    assert drawing.commands[-1] is command


def test_commands_are_a_tuple_and_cannot_be_replaced() -> None:
    drawing = Drawing().pixel(1, 1)

    assert isinstance(drawing.commands, tuple)
    with pytest.raises(AttributeError):
        drawing.commands = ()  # type: ignore[misc]
    with pytest.raises(AttributeError):
        drawing.other = 1  # type: ignore[attr-defined]


def test_the_commands_are_iterated_in_the_order_they_were_added() -> None:
    drawing = Drawing().pixel(1, 1).pixel(2, 2).pixel(3, 3)

    assert [command.x for command in drawing] == [1, 2, 3]  # type: ignore[attr-defined]


def test_drawings_are_equal_by_their_commands() -> None:
    first = Drawing().pixel(1, 2, "#f00").rect(0, 0, 3, 3)
    second = Drawing().pixel(1, 2, Color(255, 0, 0)).rect(0, 0, 3, 3)

    assert first == second
    assert hash(first) == hash(second)
    assert first != Drawing().rect(0, 0, 3, 3).pixel(1, 2, "#f00")
    assert first != Drawing().pixel(1, 2, "#f00")
    assert len({first, second, Drawing()}) == 2


def test_a_drawing_is_not_equal_to_a_list_or_tuple_of_commands() -> None:
    command = DrawPixel(x=1, y=2)
    drawing = Drawing([command])

    assert drawing != [command]
    assert drawing != (command,)
    assert drawing != "Drawing"
    assert [command] != drawing


def test_a_drawing_shows_its_commands() -> None:
    assert repr(Drawing().pixel(1, 2)) == "Drawing([DrawPixel(x=1, y=2, color=None)])"
    assert repr(Drawing()) == "Drawing([])"


class _Counted(DrawCommand):
    """A command that counts how often its values are checked."""

    checks: ClassVar[int] = 0
    n: int

    @field_validator("n")
    @classmethod
    def _count(cls, value: int) -> int:
        cls.checks += 1
        return value


def test_a_long_chain_checks_each_command_once() -> None:
    _Counted.checks = 0
    commands = [_Counted(n=number) for number in range(200)]
    drawing = Drawing()

    for command in commands:
        drawing = drawing.add(command)
    drawing = drawing.pixel(0, 0)
    drawing = Drawing(drawing.commands).line(0, 0, 1, 1)

    assert len(drawing) == 202
    assert _Counted.checks == 200
