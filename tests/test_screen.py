"""Tests for the picture that the display shows."""

import json
from typing import Any

import pytest

import awtrixng
from awtrixng import Color, InvalidResponseError, Screen
from awtrixng._requests.base import Operation, model_parser, read_answer
from tests.answers import screen_answer
from tests.png import decode_rgb_png
from tests.unknown_fields import unknown_fields

_SIZES = [(32, 8), (52, 16)]


def _parse(answer: dict[str, Any]) -> Screen:
    return Screen.model_validate_json(json.dumps(answer))


def _read(content: bytes) -> Screen:
    """Read an answer like the clients do, which turn every error into one."""
    operation = Operation(
        method="GET", path="/api/v1/display/screen", parse=model_parser(Screen)
    )
    return read_answer(operation, 200, {}, content)


def _answer_with(**changes: Any) -> bytes:
    answer = screen_answer(3, 2)
    answer.update(changes)
    return json.dumps(answer).encode()


def _without(key: str) -> bytes:
    answer = screen_answer(3, 2)
    del answer[key]
    return json.dumps(answer).encode()


def _with_pixels(pixels: list[Any]) -> bytes:
    return _answer_with(pixels=pixels)


def test_screen_is_exported() -> None:
    assert "Screen" in awtrixng.__all__


def test_wire_names() -> None:
    assert list(Screen.model_fields) == ["width", "height", "pixels"]
    assert {field.alias for field in Screen.model_fields.values()} == {
        "width",
        "height",
        "pixels",
    }


@pytest.mark.parametrize(("width", "height"), _SIZES)
def test_answer_is_read(width: int, height: int) -> None:
    answer = screen_answer(width, height)

    screen = _parse(answer)

    assert (screen.width, screen.height) == (width, height)
    assert screen.pixels == answer["pixels"]
    assert unknown_fields(screen) == []


def test_unknown_keys_are_kept() -> None:
    answer = screen_answer(3, 2) | {"frame": 7}

    screen = _parse(answer)

    assert screen.model_extra == {"frame": 7}
    assert unknown_fields(screen) == ["frame"]


@pytest.mark.parametrize(("width", "height"), _SIZES)
def test_pixel_is_found_at_the_row_and_column(width: int, height: int) -> None:
    answer = screen_answer(width, height)
    screen = _parse(answer)
    last = (width - 1, height - 1)

    for x, y in [
        (0, 0),
        last,
        (width // 2, height // 2),
        (width - 1, 0),
        (0, height - 1),
    ]:
        assert screen.pixel(x, y) == Color.from_int(answer["pixels"][y * width + x])


def test_pixel_follows_the_rows() -> None:
    # Row 0 holds 1, 2, 3 and row 1 holds 4, 5, 6.
    screen = _parse({"width": 3, "height": 2, "pixels": [1, 2, 3, 4, 5, 6]})

    assert screen.pixel(2, 0) == Color(0, 0, 3)
    assert screen.pixel(0, 1) == Color(0, 0, 4)
    assert screen.pixel(1, 1) == Color(0, 0, 5)


def test_pixel_gives_the_channels_of_the_color() -> None:
    screen = _parse({"width": 1, "height": 1, "pixels": [0x102030]})

    assert screen.pixel(0, 0) == Color(0x10, 0x20, 0x30)


def test_rows_start_with_the_top_row() -> None:
    screen = _parse({"width": 3, "height": 2, "pixels": [1, 2, 3, 4, 5, 6]})

    assert screen.rows() == [
        [Color(0, 0, 1), Color(0, 0, 2), Color(0, 0, 3)],
        [Color(0, 0, 4), Color(0, 0, 5), Color(0, 0, 6)],
    ]


@pytest.mark.parametrize(("width", "height"), _SIZES)
def test_rows_have_the_shape_of_the_display(width: int, height: int) -> None:
    rows = _parse(screen_answer(width, height)).rows()

    assert len(rows) == height
    assert all(len(row) == width for row in rows)


def test_rows_are_new_lists_on_every_call() -> None:
    screen = _parse(screen_answer(3, 2))

    first = screen.rows()
    first[0][0] = Color(1, 2, 3)
    first[1].clear()
    first.clear()

    assert screen.rows() == _parse(screen_answer(3, 2)).rows()


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(_answer_with(width=0, height=2, pixels=[]), id="width-zero"),
        pytest.param(_answer_with(height=0, pixels=[]), id="height-zero"),
        pytest.param(_answer_with(width=-3), id="width-negative"),
        pytest.param(_answer_with(height=-2), id="height-negative"),
        pytest.param(_answer_with(width=3.0), id="width-float"),
        pytest.param(_answer_with(height=2.5), id="height-float"),
        pytest.param(_answer_with(width=True, height=1, pixels=[1]), id="width-bool"),
        pytest.param(
            _answer_with(height=True, width=6, pixels=[1] * 6), id="height-bool"
        ),
        pytest.param(_answer_with(width="3"), id="width-text"),
        pytest.param(_answer_with(height="2"), id="height-text"),
        pytest.param(_answer_with(width=None), id="width-null"),
        pytest.param(_without("width"), id="width-missing"),
        pytest.param(_without("height"), id="height-missing"),
        pytest.param(_without("pixels"), id="pixels-missing"),
        pytest.param(_answer_with(pixels=None), id="pixels-null"),
        pytest.param(_answer_with(pixels=5), id="pixels-number"),
        pytest.param(_answer_with(pixels="123456"), id="pixels-text"),
        pytest.param(_answer_with(pixels={"0": 1}), id="pixels-object"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5]), id="one-short"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, 6, 7]), id="one-long"),
        pytest.param(_with_pixels([]), id="none"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, 6.0]), id="float-whole"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, 6.5]), id="float"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, "6"]), id="text"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, True]), id="bool"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, None]), id="null"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, [6]]), id="nested-list"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, -1]), id="negative"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, 0x1000000]), id="beyond-the-colors"),
        pytest.param(_with_pixels([1, 2, 3, 4, 5, 0xFF000000]), id="with-alpha"),
        pytest.param(b"{}", id="empty-object"),
        pytest.param(b"[]", id="list"),
        pytest.param(b'{"ok":true}', id="ok"),
        pytest.param(b"<html></html>", id="html"),
        pytest.param(b"", id="empty"),
    ],
)
def test_invalid_answer_raises_invalid_response_error(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        _read(content)

    # Neither pydantic nor the answer is passed on.
    assert caught.value.__cause__ is None
    assert str(caught.value) == (
        "GET /api/v1/display/screen: the answer with status 200 is not valid"
    )


@pytest.mark.parametrize("pixel", [0, 0xFFFFFF])
def test_colors_at_the_limits_are_read(pixel: int) -> None:
    screen = _read(_with_pixels([pixel] * 6))

    assert screen.pixel(2, 1) == Color.from_int(pixel)


@pytest.mark.parametrize(
    ("x", "y"),
    [
        (-1, 0),
        (0, -1),
        (-3, 0),
        (3, 0),
        (0, 2),
        (3, 2),
        (True, 0),
        (0, True),
        (1.0, 0),
        (0, 1.0),
        ("1", 0),
        (0, "1"),
        (None, 0),
    ],
)
def test_pixel_outside_the_picture_or_of_the_wrong_type_is_refused(
    x: Any, y: Any
) -> None:
    screen = _parse(screen_answer(3, 2))

    with pytest.raises(ValueError):
        screen.pixel(x, y)


@pytest.mark.parametrize("scale", [0, -1, 65, True, False, 2.0, "2", None, 1000])
def test_to_png_refuses_an_invalid_scale(scale: Any) -> None:
    screen = _parse(screen_answer(3, 2))

    with pytest.raises(ValueError, match="scale"):
        screen.to_png(scale)


@pytest.mark.parametrize(("width", "height"), _SIZES)
def test_to_png_writes_the_rows(width: int, height: int) -> None:
    screen = _parse(screen_answer(width, height))

    png_width, png_height, rows = decode_rgb_png(screen.to_png())

    assert (png_width, png_height) == (width, height)
    assert rows == [[(c.r, c.g, c.b) for c in row] for row in screen.rows()]


def test_to_png_keeps_an_asymmetric_picture_apart() -> None:
    # The only colors are red at the top right and blue at the bottom left.
    pixels = [0] * 6
    pixels[2] = 0xFF0000
    pixels[3] = 0x0000FF
    screen = _parse({"width": 3, "height": 2, "pixels": pixels})

    _, _, rows = decode_rgb_png(screen.to_png())

    assert rows[0][2] == (255, 0, 0)
    assert rows[1][0] == (0, 0, 255)
    assert sum(pixel != (0, 0, 0) for row in rows for pixel in row) == 2


@pytest.mark.parametrize("scale", [1, 2, 3, 8])
def test_to_png_scales_to_squares(scale: int) -> None:
    screen = _parse(screen_answer(5, 3))
    expected = screen.rows()

    width, height, rows = decode_rgb_png(screen.to_png(scale=scale))

    assert (width, height) == (5 * scale, 3 * scale)
    for y, line in enumerate(rows):
        for x, pixel in enumerate(line):
            color = expected[y // scale][x // scale]
            assert pixel == (color.r, color.g, color.b)


def test_to_png_takes_the_scale_by_position_and_by_name() -> None:
    screen = _parse(screen_answer(2, 2))

    assert decode_rgb_png(screen.to_png(3))[:2] == (6, 6)
    assert decode_rgb_png(screen.to_png(scale=3))[:2] == (6, 6)


def test_to_png_writes_black_and_white() -> None:
    black = _parse({"width": 2, "height": 1, "pixels": [0, 0]})
    white = _parse({"width": 2, "height": 1, "pixels": [0xFFFFFF, 0xFFFFFF]})

    assert decode_rgb_png(black.to_png())[2] == [[(0, 0, 0)] * 2]
    assert decode_rgb_png(white.to_png())[2] == [[(255, 255, 255)] * 2]


def test_to_png_of_a_large_display_at_the_largest_scale() -> None:
    screen = _parse(screen_answer(100, 100))

    width, height, rows = decode_rgb_png(screen.to_png(scale=64))

    assert (width, height) == (6400, 6400)
    assert rows[6399][6399] == (
        screen.pixel(99, 99).r,
        screen.pixel(99, 99).g,
        screen.pixel(99, 99).b,
    )


@pytest.mark.parametrize(
    "change",
    [
        lambda screen: screen.pixels.append(0),
        lambda screen: screen.pixels.pop(),
        lambda screen: screen.pixels.clear(),
        lambda screen: screen.pixels.__setitem__(0, -1),
        lambda screen: screen.pixels.__setitem__(0, 0x1000000),
        lambda screen: screen.pixels.__setitem__(0, "1"),
        lambda screen: screen.pixels.__setitem__(0, True),
        lambda screen: setattr(screen, "width", 4),
    ],
    ids=[
        "appended",
        "removed",
        "cleared",
        "negative",
        "too-large",
        "text",
        "bool",
        "width",
    ],
)
@pytest.mark.parametrize(
    "use",
    [
        lambda screen: screen.pixel(0, 0),
        lambda screen: screen.rows(),
        lambda screen: screen.to_png(),
    ],
    ids=["pixel", "rows", "to_png"],
)
def test_a_changed_pixel_list_is_refused_by_every_method(change: Any, use: Any) -> None:
    screen = _parse(screen_answer(3, 2))
    change(screen)

    with pytest.raises(ValueError):
        use(screen)
