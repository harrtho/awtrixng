"""Tests for colors in requests and answers."""

from dataclasses import FrozenInstanceError
from typing import Annotated, Literal

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import Color, ColorValue, Hsv, RequestModel, ResponseModel
from awtrixng.models.base import _NULLABLE, _wire_dump
from tests.hues import BEYOND_BOUNDS, BOUNDS, HSV_FORMS, HUE_ERROR, HsvForm

_ORANGE = Color(255, 136, 0)


class _Stop(RequestModel):
    stop_color: ColorValue


class _Request(RequestModel):
    fill_color: ColorValue | None = None
    off_color: Annotated[ColorValue | None, _NULLABLE] = None
    text_color: ColorValue | Literal["palette"] | None = None
    chart_color: Literal["palette"] | ColorValue | None = None
    color_list: list[ColorValue] | None = None
    name_or_colors: str | list[ColorValue] | None = None
    stop_list: list[_Stop] | None = None


class _Response(ResponseModel):
    main_color: Color
    other_color: Color | None = None
    color_list: list[Color] | None = None


@pytest.mark.parametrize("name", ["Color", "ColorValue", "Hsv"])
def test_color_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


@pytest.mark.parametrize(
    ("value", "color"),
    [
        (_ORANGE, _ORANGE),
        ("#FF8800", _ORANGE),
        ("#ff8800", _ORANGE),
        ("FF8800", _ORANGE),
        ("#F80", _ORANGE),
        ("f80", _ORANGE),
        ("#000000", Color(0, 0, 0)),
        ([255, 136, 0], _ORANGE),
        ((255, 136, 0), _ORANGE),
        (0xFF8800, _ORANGE),
        (0, Color(0, 0, 0)),
        (0xFFFFFF, Color(255, 255, 255)),
        (Hsv(32, 100, 100), Hsv(32, 100, 100)),
        (["HSV", 32, 100, 100], Hsv(32, 100, 100)),
        (["HSV", -30, 0, 0], Hsv(-30, 0, 0)),
        (["HSV", 720, 100, 0], Hsv(720, 100, 0)),
    ],
)
def test_color_form_is_accepted(value: object, color: Color | Hsv) -> None:
    request = _Request.model_validate({"fill_color": value})

    assert request.fill_color == color


@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        1.0,
        -1,
        0x1000000,
        "",
        "#",
        "palette",
        "red",
        "#FF88001",
        "#FF8800FF",
        "FF8800FF",
        "#FF88",
        "##FF8800",
        "#FF880G",
        " #FF8800",
        "#FF8800 ",
        "#FF8800\n",
        "F80\n",
        "0xFF8800",
        b"#FF8800",
        [],
        [255, 136],
        [255, 136, 0, 0],
        [256, 0, 0],
        [0, -1, 0],
        [0, 0, 1.0],
        [True, 0, 0],
        ["255", "136", "0"],
        (256, 0, 0),
        ("HSV", 32, 100, 100),
        ["hsv", 32, 100, 100],
        ["HSV", 32, 100],
        ["HSV", 32, 100, 100, 0],
        ["HSV", 32.0, 100, 100],
        ["HSV", True, 100, 100],
        ["HSV", 32, 101, 100],
        ["HSV", 32, 100, 101],
        ["HSV", 32, -1, 100],
        ["HSV", 32, 100, -1],
        ["HSV", 32, 100.0, 100],
        {"r": 255, "g": 136, "b": 0},
        {255, 136, 0},
        object(),
    ],
)
def test_invalid_color_is_rejected(value: object) -> None:
    with pytest.raises(ValidationError):
        _Request.model_validate({"fill_color": value})


@pytest.mark.parametrize(
    ("value", "wire"),
    [
        ("f80", "#FF8800"),
        ([1, 2, 3], "#010203"),
        ((10, 11, 12), "#0A0B0C"),
        (255, "#0000FF"),
        (_ORANGE, "#FF8800"),
        (Hsv(-30, 50, 100), ["HSV", -30, 50, 100]),
        (["HSV", 400, 0, 5], ["HSV", 400, 0, 5]),
    ],
)
def test_color_is_sent_in_its_wire_form(value: ColorValue, wire: object) -> None:
    assert _wire_dump(_Request(fill_color=value)) == {"fillColor": wire}


def test_float_is_rejected_by_the_type_checker_too() -> None:
    with pytest.raises(ValidationError):
        _Request(fill_color=1.0)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        _Request(fill_color=[255, 136, 0.0])  # type: ignore[list-item]


def test_color_is_converted_on_assignment() -> None:
    request = _Request()

    request.fill_color = "#F80"

    assert request == _Request(fill_color=_ORANGE)


def test_failed_assignment_keeps_the_color() -> None:
    request = _Request(fill_color=_ORANGE)

    with pytest.raises(ValidationError):
        request.fill_color = "palette"

    assert request.fill_color == _ORANGE


def test_color_cannot_be_none_unless_nullable() -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _Request(fill_color=None)


def test_nullable_color_is_sent_as_null() -> None:
    assert _wire_dump(_Request(off_color=None)) == {"offColor": None}


@pytest.mark.parametrize("field", ["text_color", "chart_color"])
def test_palette_can_be_an_alternative_to_a_color(field: str) -> None:
    palette = _Request.model_validate({field: "palette"})
    color = _Request.model_validate({field: "#F80"})
    wire_name = "textColor" if field == "text_color" else "chartColor"

    assert _wire_dump(palette) == {wire_name: "palette"}
    assert _wire_dump(color) == {wire_name: "#FF8800"}


@pytest.mark.parametrize("field", ["text_color", "chart_color"])
def test_other_words_are_not_an_alternative_to_a_color(field: str) -> None:
    with pytest.raises(ValidationError):
        _Request.model_validate({field: "rainbow"})


def test_colors_in_lists_and_nested_models_are_converted() -> None:
    request = _Request(
        color_list=["#F80", 1, [1, 2, 3], (4, 5, 6), Hsv(1, 2, 3)],
        name_or_colors=["000"],
        stop_list=[_Stop(stop_color=["HSV", 4, 5, 6])],
    )

    assert _wire_dump(request) == {
        "colorList": ["#FF8800", "#000001", "#010203", "#040506", ["HSV", 1, 2, 3]],
        "nameOrColors": ["#000000"],
        "stopList": [{"stopColor": ["HSV", 4, 5, 6]}],
    }


def test_a_name_can_be_an_alternative_to_a_color_list() -> None:
    assert _wire_dump(_Request(name_or_colors="Rainbow")) == {"nameOrColors": "Rainbow"}


def test_invalid_color_in_a_list_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _Request(color_list=["#F80", "palette"])


@pytest.mark.parametrize(
    ("value", "color"),
    [
        ("#FF8800", _ORANGE),
        ("ff8800", _ORANGE),
        ("#F80", _ORANGE),
        (0xFF8800, _ORANGE),
        (_ORANGE, _ORANGE),
    ],
)
def test_response_color_is_read(value: object, color: Color) -> None:
    response = _Response.model_validate(
        {"mainColor": value, "otherColor": value, "colorList": [value]}
    )

    assert response.main_color == color
    assert response.other_color == color
    assert response.color_list == [color]


def test_response_color_is_read_from_json() -> None:
    response = _Response.model_validate_json('{"mainColor": 16746496}')

    assert response.main_color == _ORANGE


def test_response_color_can_be_null() -> None:
    response = _Response.model_validate({"mainColor": 0, "otherColor": None})

    assert response.other_color is None


@pytest.mark.parametrize(
    "value",
    [None, True, 1.0, -1, 0x1000000, "palette", [255, 136, 0], Hsv(1, 2, 3)],
)
def test_invalid_response_color_is_rejected(value: object) -> None:
    with pytest.raises(ValidationError):
        _Response.model_validate({"mainColor": value})


def test_response_color_is_written_as_hex() -> None:
    response = _Response(main_color=_ORANGE)

    assert response.model_dump(mode="json", by_alias=True, exclude_unset=True) == {
        "mainColor": "#FF8800"
    }
    assert response.model_dump(exclude_unset=True) == {"main_color": "#FF8800"}


def test_dumped_response_can_be_read_again() -> None:
    response = _Response(main_color=_ORANGE, color_list=[Color(1, 2, 3)])

    assert _Response.model_validate(response.model_dump()) == response


def test_dumped_request_can_be_read_again() -> None:
    request = _Request(
        fill_color=_ORANGE,
        off_color=None,
        text_color="palette",
        chart_color=Hsv(1, 2, 3),
        color_list=[Hsv(4, 5, 6), _ORANGE],
        stop_list=[_Stop(stop_color=1)],
    )

    copy = _Request.model_validate(request.model_dump(exclude_unset=True))

    assert copy == request


def test_response_color_can_be_used_in_a_request() -> None:
    response = _Response(main_color=_ORANGE)

    request = _Request(fill_color=response.main_color)

    assert _wire_dump(request) == {"fillColor": "#FF8800"}


@pytest.mark.parametrize(
    ("number", "text"),
    [(0, "#000000"), (0x010203, "#010203"), (0xFFFFFF, "#FFFFFF")],
)
def test_color_converts_between_forms(number: int, text: str) -> None:
    assert Color.from_int(number) == Color.from_hex(text)
    assert Color.from_int(number).to_hex() == text


@pytest.mark.parametrize("number", [True, -1, 0x1000000])
def test_color_from_invalid_number_is_rejected(number: int) -> None:
    with pytest.raises(ValueError, match="packed color"):
        Color.from_int(number)


def test_color_from_invalid_text_is_rejected() -> None:
    with pytest.raises(ValueError, match="hex color"):
        Color.from_hex("palette")


@pytest.mark.parametrize(
    ("channels", "name"),
    [((256, 0, 0), "r"), ((0, -1, 0), "g"), ((0, 0, True), "b")],
)
def test_color_with_invalid_channel_is_rejected(
    channels: tuple[int, int, int], name: str
) -> None:
    with pytest.raises(ValueError, match=f"{name} must be an int from 0 to 255"):
        Color(*channels)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ((True, 0, 0), HUE_ERROR),
        ((1.0, 0, 0), HUE_ERROR),
        ((-2147483649, 0, 0), HUE_ERROR),
        ((2147483648, 0, 0), HUE_ERROR),
        ((0, 101, 0), "s must be an int from 0 to 100"),
        ((0, 0, -1), "v must be an int from 0 to 100"),
    ],
)
def test_invalid_hsv_is_rejected(values: tuple[int, int, int], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Hsv(*values)


@pytest.mark.parametrize("form", HSV_FORMS)
@pytest.mark.parametrize("hue", BOUNDS)
def test_hue_at_a_bound_is_sent_unchanged(form: HsvForm, hue: int) -> None:
    request = _Request(fill_color=form(hue))

    assert request.fill_color == Hsv(hue, 100, 100)
    assert _wire_dump(request) == {"fillColor": ["HSV", hue, 100, 100]}


@pytest.mark.parametrize("form", HSV_FORMS)
@pytest.mark.parametrize("hue", BEYOND_BOUNDS)
def test_hue_beyond_a_bound_is_rejected(form: HsvForm, hue: int) -> None:
    with pytest.raises(ValueError, match=HUE_ERROR):
        _Request(fill_color=form(hue))


@pytest.mark.parametrize("color", [_ORANGE, Hsv(1, 2, 3)])
def test_color_is_immutable_and_hashable(color: Color | Hsv) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(color, "v" if isinstance(color, Hsv) else "r", 0)

    assert len({color, color}) == 1


def test_color_set_by_a_copy_is_converted() -> None:
    request = _Request().model_copy(update={"fill_color": "#F80"})

    assert request == _Request(fill_color=_ORANGE)
    assert _wire_dump(request) == {"fillColor": "#FF8800"}


def test_invalid_color_set_by_a_copy_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _Request().model_copy(update={"fill_color": "red"})


@pytest.mark.parametrize(
    ("value", "wire"),
    [
        ("#F80", "#FF8800"),
        (255, "#0000FF"),
        ([1, 2, 3], "#010203"),
        (["HSV", 1, 2, 3], ["HSV", 1, 2, 3]),
        (["HSV", -2147483648, 2, 3], ["HSV", -2147483648, 2, 3]),
        (["HSV", 2147483647, 2, 3], ["HSV", 2147483647, 2, 3]),
    ],
)
def test_color_added_in_place_is_sent_in_its_wire_form(
    value: ColorValue, wire: object
) -> None:
    request = _Request(color_list=[], name_or_colors=[])
    assert request.color_list is not None
    assert isinstance(request.name_or_colors, list)

    request.color_list.append(value)
    request.name_or_colors.append(value)

    assert _wire_dump(request) == {"colorList": [wire], "nameOrColors": [wire]}
    assert request.model_dump(exclude_unset=True) == {
        "color_list": [wire],
        "name_or_colors": [wire],
    }


@pytest.mark.parametrize("field", ["color_list", "name_or_colors"])
@pytest.mark.parametrize(
    "value",
    [
        "red",
        "palette",
        None,
        1.5,
        [1, 2],
        *(["HSV", hue, 100, 100] for hue in BEYOND_BOUNDS),
    ],
)
def test_invalid_color_added_in_place_is_not_sent(field: str, value: object) -> None:
    request = _Request.model_validate({field: []})
    getattr(request, field).append(value)

    with pytest.raises(ValueError, match="_Request holds an invalid value"):
        _wire_dump(request)


def test_response_color_added_in_place_is_dumped_as_hex() -> None:
    response = _Response(main_color=_ORANGE, color_list=[])
    assert response.color_list is not None

    response.color_list.append("#f80")  # type: ignore[arg-type]

    assert response.model_dump(exclude_unset=True)["color_list"] == ["#FF8800"]


def test_response_color_has_a_json_schema_for_reading() -> None:
    schema = _Response.model_json_schema()["properties"]["mainColor"]

    assert schema["anyOf"] == [
        {"type": "string", "pattern": "^#?([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})$"},
        {"type": "integer", "minimum": 0, "maximum": 0xFFFFFF},
    ]


def test_response_color_has_a_json_schema_for_dumping() -> None:
    properties = _Response.model_json_schema(mode="serialization")["properties"]

    assert properties["mainColor"]["type"] == "string"
    assert properties["mainColor"]["pattern"] == "^#[0-9A-F]{6}$"


@pytest.mark.parametrize("mode", ["validation", "serialization"])
@pytest.mark.parametrize("model", [_Request, _Response])
def test_model_with_colors_has_a_json_schema(
    model: type[_Request | _Response], mode: Literal["validation", "serialization"]
) -> None:
    schema = model.model_json_schema(mode=mode)

    assert len(schema["properties"]) == len(model.model_fields)
