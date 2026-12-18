"""Tests for the models of a layout."""

from datetime import timedelta
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    Color,
    Drawing,
    DrawPixel,
    Layout,
    LayoutBox,
    LayoutChart,
    LayoutRegion,
    PaletteStop,
    Scroll,
    TextFragment,
)
from awtrixng.models.base import RequestModel, _wire_dump

_BOX = {"x": 0, "y": 0, "width": 52, "height": 16}


def _dump(model: RequestModel) -> Any:
    return _wire_dump(model)


def _build(**values: Any) -> LayoutRegion:
    return LayoutRegion(**values)


def _box(**values: Any) -> LayoutBox:
    return LayoutBox(**{**_BOX, **values})


def _region(content: dict[str, Any] | None = None, /, **values: Any) -> LayoutRegion:
    content = {"text": "Hi"} if content is None else content
    return LayoutRegion(id="a", box=_box(), **content, **values)


def _layout(**values: Any) -> Layout:
    return Layout(regions=[_region()], **values)


# Wire names.


@pytest.mark.parametrize("name", ["Layout", "LayoutBox", "LayoutChart", "LayoutRegion"])
def test_the_models_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_wire_names_of_the_chart() -> None:
    assert {n: f.alias for n, f in LayoutChart.model_fields.items()} == {
        "values": "values",
        "type": "type",
        "min": "min",
        "max": "max",
    }


def test_the_wire_names_of_the_region() -> None:
    assert {n: f.alias for n, f in LayoutRegion.model_fields.items()} == {
        "id": "id",
        "box": "box",
        "text": "text",
        "icon": "icon",
        "chart": "chart",
        "progress": "progress",
        "draw": "draw",
        "text_case": "textCase",
        "text_blink_ms": "textBlinkMs",
        "text_fade_ms": "textFadeMs",
        "font": "font",
        "color": "color",
        "palette": "palette",
        "palette_blend": "paletteBlend",
        "palette_span": "paletteSpan",
        "palette_speed": "paletteSpeed",
        "track_color": "trackColor",
        "align": "align",
        "valign": "valign",
        "scroll": "scroll",
        "repeat": "repeat",
    }


def test_the_wire_names_of_the_layout() -> None:
    assert {n: f.alias for n, f in Layout.model_fields.items()} == {
        "version": "version",
        "regions": "regions",
        "background_color": "backgroundColor",
        "effect": "effect",
        "effect_speed": "effectSpeed",
        "overlay": "overlay",
        "palette": "palette",
        "palette_blend": "paletteBlend",
        "palette_span": "paletteSpan",
        "palette_speed": "paletteSpeed",
    }


def test_the_wire_names_of_the_box_are_its_fields() -> None:
    assert list(LayoutBox.model_fields) == ["x", "y", "width", "height"]


# The box.


def test_a_box_is_sent_as_a_list_of_four_numbers() -> None:
    box: Any = LayoutBox(x=1, y=2, width=3, height=4)

    assert box.model_dump(mode="json") == [
        1,
        2,
        3,
        4,
    ]
    assert _dump(_box(x=5)) == [5, 0, 52, 16]


@pytest.mark.parametrize(
    "values",
    [
        {"x": 0, "y": 0, "width": 1, "height": 1},
        {"x": 32767, "y": 32767, "width": 32767, "height": 32767},
    ],
)
def test_the_ends_of_the_ranges_of_a_box_are_taken(values: dict[str, int]) -> None:
    assert _dump(LayoutBox(**values)) == list(values.values())


@pytest.mark.parametrize(
    "values",
    [
        {"x": -1},
        {"y": -1},
        {"x": 32768},
        {"y": 32768},
        {"width": 0},
        {"height": 0},
        {"width": -1},
        {"width": 32768},
        {"height": 32768},
        {"x": 1.0},
        {"x": 0.5},
        {"width": True},
        {"height": "16"},
        {"y": None},
    ],
)
def test_a_box_outside_the_forms_of_the_clock_is_refused(
    values: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        _box(**values)


@pytest.mark.parametrize("name", ["x", "y", "width", "height"])
def test_a_box_needs_all_four_numbers(name: str) -> None:
    values = {key: value for key, value in _BOX.items() if key != name}

    with pytest.raises(ValidationError):
        LayoutBox(**values)


def test_a_box_refuses_an_unknown_field() -> None:
    with pytest.raises(ValidationError):
        LayoutBox(**_BOX, depth=1)  # type: ignore[call-arg]


def test_a_box_that_reaches_beyond_the_display_is_left_to_the_clock() -> None:
    assert _dump(LayoutBox(x=40, y=10, width=100, height=100)) == [
        40,
        10,
        100,
        100,
    ]


# The chart.


def test_a_chart_with_only_values_is_sent_with_only_values() -> None:
    assert _dump(LayoutChart(values=[1, 2])) == {"values": [1, 2]}


def test_a_chart_is_sent_with_all_its_fields_in_order() -> None:
    chart = LayoutChart(max=9, min=-1, type="bar", values=(3, 4))

    assert list(_dump(chart).items()) == [
        ("values", [3, 4]),
        ("type", "bar"),
        ("min", -1),
        ("max", 9),
    ]


@pytest.mark.parametrize("kind", ["line", "bar"])
def test_both_types_are_taken(kind: Any) -> None:
    assert _dump(LayoutChart(values=[1], type=kind)) == {
        "values": [1],
        "type": kind,
    }


@pytest.mark.parametrize("count", [1, 128])
def test_the_ends_of_the_count_of_values_are_taken(count: int) -> None:
    assert len(_dump(LayoutChart(values=[0] * count))["values"]) == count


@pytest.mark.parametrize("count", [0, 129])
def test_a_count_of_values_outside_one_to_128_is_refused(count: int) -> None:
    with pytest.raises(ValidationError):
        LayoutChart(values=[0] * count)


@pytest.mark.parametrize("value", [10**9, -(10**9), 0])
def test_the_ends_of_the_range_of_a_value_are_taken(value: int) -> None:
    assert _dump(LayoutChart(values=[value]))["values"] == [value]
    low, high = (value, value + 1) if value < 10**9 else (value - 1, value)
    assert _dump(LayoutChart(values=[0], min=low, max=high))["max"] == high


@pytest.mark.parametrize("value", [10**9 + 1, -(10**9) - 1, 1.0, 1.5, "1", True, None])
def test_a_value_that_is_no_whole_number_in_range_is_refused(value: Any) -> None:
    with pytest.raises(ValidationError):
        LayoutChart(values=[1, value])
    with pytest.raises(ValidationError):
        LayoutChart(values=[1], min=value, max=10**9)


@pytest.mark.parametrize(
    "values", [{"min": 0}, {"max": 9}, {"min": 3, "max": 3}, {"min": 9, "max": 3}]
)
def test_a_range_needs_both_ends_and_a_minimum_below_the_maximum(
    values: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError, match=r"min (and max|must be below max)"):
        LayoutChart(values=[1], **values)


def test_a_range_with_a_minimum_below_the_maximum_is_taken() -> None:
    assert _dump(LayoutChart(values=[1], min=-5, max=-4)) == {
        "values": [1],
        "min": -5,
        "max": -4,
    }


@pytest.mark.parametrize("kind", ["pie", "", "Line", 1, None])
def test_another_type_is_refused(kind: Any) -> None:
    with pytest.raises(ValidationError):
        LayoutChart(values=[1], type=kind)


def test_a_chart_refuses_an_unknown_field_and_a_missing_one() -> None:
    with pytest.raises(ValidationError):
        LayoutChart(values=[1], color="#fff")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        LayoutChart()  # type: ignore[call-arg]


def test_a_chart_that_was_changed_in_place_is_checked_again() -> None:
    chart = LayoutChart(values=[1, 2])
    chart.values.append("x")  # type: ignore[attr-defined]

    with pytest.raises(ValueError, match="invalid value"):
        _dump(chart)


def test_an_assignment_to_a_chart_is_checked() -> None:
    chart = LayoutChart(values=[1], min=0, max=5)

    with pytest.raises(ValidationError, match="min must be below max"):
        chart.max = 0
    with pytest.raises(ValidationError):
        chart.values = []


# The region: what is sent.


def test_each_kind_of_content_is_sent() -> None:
    box = [0, 0, 52, 16]
    chart = LayoutChart(values=[1, 2])
    cases: list[tuple[dict[str, Any], dict[str, Any]]] = [
        ({"text": "Hi"}, {"text": "Hi"}),
        ({"text": ""}, {"text": ""}),
        (
            {"text": [TextFragment(text="a", color="#f00"), TextFragment(text="b")]},
            {"text": [{"text": "a", "color": "#FF0000"}, {"text": "b"}]},
        ),
        ({"icon": "lamp"}, {"icon": "lamp"}),
        ({"chart": chart}, {"chart": {"values": [1, 2]}}),
        ({"progress": 0}, {"progress": 0}),
        ({"progress": 100}, {"progress": 100}),
        (
            {"draw": Drawing().pixel(1, 2, "#fff")},
            {"draw": [["pixel", 1, 2, "#FFFFFF"]]},
        ),
        ({"draw": [DrawPixel(x=0, y=0)]}, {"draw": [["pixel", 0, 0]]}),
    ]
    for content, sent in cases:
        region = _build(id="r", box=_box(), **content)
        assert _dump(region) == {"id": "r", "box": box, **sent}


def test_a_region_is_sent_in_the_order_of_its_fields() -> None:
    region = LayoutRegion(
        repeat=2,
        scroll="loop",
        valign="end",
        align="start",
        palette_speed=1,
        palette_span=3,
        palette_blend=False,
        palette="Ocean",
        color="palette",
        font="small",
        text_fade_ms=5,
        text_case="upper",
        text="Hi",
        box=_box(),
        id="r",
    )

    assert list(_dump(region)) == [
        "id",
        "box",
        "text",
        "textCase",
        "textFadeMs",
        "font",
        "color",
        "palette",
        "paletteBlend",
        "paletteSpan",
        "paletteSpeed",
        "align",
        "valign",
        "scroll",
        "repeat",
    ]


def test_every_field_of_a_text_region_is_sent_with_its_value() -> None:
    region = LayoutRegion(
        id="r",
        box=_box(),
        text="Hi",
        text_case="asTyped",
        text_blink_ms=500,
        font="large",
        color="#102030",
        palette=[PaletteStop(color="#fff", pos=0), PaletteStop(color="#000", pos=90)],
        palette_blend=True,
        palette_span=65535,
        palette_speed=10,
        align="end",
        valign="center",
        scroll=Scroll(mode="bounce", hold_ms=100),
        repeat=1_000_000,
    )

    assert _dump(region) == {
        "id": "r",
        "box": [0, 0, 52, 16],
        "text": "Hi",
        "textCase": "asTyped",
        "textBlinkMs": 500,
        "font": "large",
        "color": "#102030",
        "palette": [{"color": "#FFFFFF", "pos": 0}, {"color": "#000000", "pos": 90}],
        "paletteBlend": True,
        "paletteSpan": 65535,
        "paletteSpeed": 10,
        "align": "end",
        "valign": "center",
        "scroll": {"mode": "bounce", "holdMs": 100},
        "repeat": 1_000_000,
    }


def test_a_progress_bar_and_a_chart_take_a_palette_and_a_color() -> None:
    bar = LayoutRegion(
        id="b", box=_box(), progress=5, color="palette", palette="Ocean", track_color=1
    )
    chart = LayoutRegion(
        id="c",
        box=_box(),
        chart=LayoutChart(values=[1]),
        color="#fff",
        palette=[Color(1, 2, 3)],
    )

    assert _dump(bar)["trackColor"] == "#000001"
    assert _dump(chart)["palette"] == ["#010203"]


def test_a_drawing_takes_a_font_and_a_color_and_an_icon_takes_alignment() -> None:
    drawing = _region({"draw": [DrawPixel(x=0, y=0)]}, font="small", color="#f00")
    icon = _region({"icon": "x"}, align="end", valign="start")

    assert _dump(drawing)["font"] == "small"
    assert _dump(icon)["align"] == "end"


def test_a_region_with_a_text_color_of_palette_and_no_palette_is_left_to_the_clock() -> (
    None
):
    assert _dump(_region(color="palette"))["color"] == "palette"


@pytest.mark.parametrize("value", [0, 1_000_000])
def test_the_ends_of_the_periods_and_the_repeat_are_taken(value: int) -> None:
    region = _region(text_blink_ms=value, repeat=value)

    assert _dump(region)["textBlinkMs"] == value
    assert _dump(_region(text_fade_ms=value))["textFadeMs"] == value


@pytest.mark.parametrize("name", ["text_blink_ms", "text_fade_ms"])
def test_a_period_is_taken_as_a_timedelta(name: str) -> None:
    region = _region(**{name: timedelta(milliseconds=500)})

    assert _dump(region)[LayoutRegion.model_fields[name].alias] == 500


@pytest.mark.parametrize("name", ["text_blink_ms", "text_fade_ms"])
def test_the_largest_period_is_taken_as_a_timedelta(name: str) -> None:
    region = _region(**{name: timedelta(milliseconds=1_000_000)})

    assert _dump(region)[LayoutRegion.model_fields[name].alias] == 1_000_000


@pytest.mark.parametrize("name", ["text_blink_ms", "text_fade_ms"])
@pytest.mark.parametrize(
    ("value", "message"),
    [
        (timedelta(milliseconds=1_000_001), "a period must be from 0 to 1000000 ms"),
        (timedelta(milliseconds=-1), "a period must be from 0 to 1000000 ms"),
        (timedelta(microseconds=500), "whole milliseconds"),
        (timedelta(milliseconds=1, microseconds=1), "whole milliseconds"),
        (500.0, "int milliseconds or a timedelta"),
        (True, "int milliseconds or a timedelta"),
    ],
)
def test_a_period_outside_its_range_or_type_is_refused(
    name: str, value: Any, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        _region(**{name: value})


def test_a_period_out_of_range_names_the_range() -> None:
    with pytest.raises(ValidationError, match="a period must be from 0 to 1000000 ms"):
        _region(text_blink_ms=timedelta(milliseconds=1_000_001))


def test_a_period_is_converted_on_assignment_and_in_a_copy() -> None:
    region = _region()
    region.text_blink_ms = timedelta(milliseconds=250)
    copied = _region().model_copy(update={"text_fade_ms": timedelta(seconds=2)})

    assert region.text_blink_ms == 250
    assert _dump(region)["textBlinkMs"] == 250
    assert copied.text_fade_ms == 2000
    assert _dump(copied)["textFadeMs"] == 2000
    with pytest.raises(ValidationError):
        region.text_blink_ms = timedelta(milliseconds=1_000_001)


def test_a_repeat_as_a_timedelta_is_refused() -> None:
    with pytest.raises(ValidationError):
        _region(repeat=timedelta(milliseconds=2))


# The region: what is refused.


@pytest.mark.parametrize(
    "values",
    [
        {"progress": -1},
        {"progress": 101},
        {"progress": 1.0},
        {"progress": True},
        {"text_blink_ms": -1},
        {"text_blink_ms": 1_000_001},
        {"text_fade_ms": 1_000_001},
        {"repeat": -1},
        {"repeat": 1_000_001},
        {"repeat": 1.0},
        {"palette_span": 65536},
        {"palette_span": -1},
        {"palette_speed": 10.5},
        {"palette_speed": -1},
        {"text_case": "lower"},
        {"align": "left"},
        {"valign": "middle"},
        {"scroll": "sideways"},
        {"color": "red"},
        {"id": 5},
        {"id": ""},
        {"font": 5},
        {"icon": 5},
    ],
)
def test_a_value_outside_its_range_or_type_is_refused(values: dict[str, Any]) -> None:
    base: dict[str, Any] = {"id": "r", "box": _box(), "text": "Hi"}
    if "progress" in values:
        del base["text"]

    with pytest.raises(ValidationError):
        LayoutRegion(**{**base, **values})


@pytest.mark.parametrize(
    "name",
    [
        "text",
        "icon",
        "chart",
        "progress",
        "draw",
        "text_case",
        "text_blink_ms",
        "text_fade_ms",
        "font",
        "color",
        "palette_blend",
        "palette_span",
        "palette_speed",
        "track_color",
        "align",
        "valign",
        "scroll",
        "repeat",
        "palette",
    ],
)
def test_none_is_refused_for_every_optional_field(name: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _build(**{"id": "r", "box": _box(), "text": "Hi", name: None})
    region = _region()
    with pytest.raises(ValidationError, match="None is not allowed"):
        setattr(region, name, None)


def test_a_region_refuses_an_unknown_field_a_text_color_and_a_missing_box() -> None:
    with pytest.raises(ValidationError):
        _region(bogus=1)
    with pytest.raises(ValidationError):
        _region(text_color="#fff")
    with pytest.raises(ValidationError):
        LayoutRegion(id="r", text="Hi")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        LayoutRegion(box=_box(), text="Hi")  # type: ignore[call-arg]


_CONTENTS: dict[str, Any] = {
    "text": "Hi",
    "icon": "lamp",
    "chart": LayoutChart(values=[1]),
    "progress": 5,
    "draw": [DrawPixel(x=0, y=0)],
}


def test_a_region_without_content_is_refused() -> None:
    with pytest.raises(ValidationError, match="region 'r' must hold exactly one of"):
        LayoutRegion(id="r", box=_box())


@pytest.mark.parametrize("first", list(_CONTENTS))
@pytest.mark.parametrize("second", list(_CONTENTS))
def test_two_contents_are_refused(first: str, second: str) -> None:
    if first == second:
        return

    with pytest.raises(ValidationError, match="exactly one of"):
        _build(
            id="r", box=_box(), **{first: _CONTENTS[first], second: _CONTENTS[second]}
        )


@pytest.mark.parametrize("name", list(_CONTENTS))
def test_a_second_content_is_refused_by_assignment_and_copy(name: str) -> None:
    region = _region()
    other = "icon" if name == "text" else name

    with pytest.raises(ValidationError, match="exactly one of"):
        setattr(region, other, _CONTENTS[other])
    with pytest.raises(ValidationError, match="exactly one of"):
        _region().model_copy(update={other: _CONTENTS[other]})


def test_an_empty_text_counts_as_the_content() -> None:
    with pytest.raises(ValidationError, match="exactly one of"):
        LayoutRegion(id="r", box=_box(), text="", icon="a")


def test_an_empty_list_of_fragments_and_an_empty_drawing_are_refused() -> None:
    with pytest.raises(ValidationError, match="region 'r': text must not be an empty"):
        LayoutRegion(id="r", box=_box(), text=[])
    with pytest.raises(ValidationError, match="region 'r': draw must hold at least"):
        LayoutRegion(id="r", box=_box(), draw=Drawing())
    with pytest.raises(ValidationError, match="region 'r': draw must hold at least"):
        LayoutRegion(id="r", box=_box(), draw=[])


_TEXT_OPTIONS = {
    "text_case": "upper",
    "text_blink_ms": 100,
    "text_fade_ms": 100,
    "scroll": "loop",
    "repeat": 2,
}


@pytest.mark.parametrize("option", list(_TEXT_OPTIONS))
@pytest.mark.parametrize("content", ["icon", "chart", "progress", "draw"])
def test_a_text_option_with_other_content_is_refused(option: str, content: str) -> None:
    with pytest.raises(ValidationError, match=f"region 'r': {option} belongs to text"):
        _build(
            id="r",
            box=_box(),
            **{content: _CONTENTS[content], option: _TEXT_OPTIONS[option]},
        )


@pytest.mark.parametrize("option", list(_TEXT_OPTIONS))
def test_a_text_option_with_text_is_taken(option: str) -> None:
    region = _region(**{option: _TEXT_OPTIONS[option]})

    assert option in {
        key.replace("textCase", "text_case")
        .replace("textBlinkMs", "text_blink_ms")
        .replace("textFadeMs", "text_fade_ms")
        for key in _dump(region)
    }


@pytest.mark.parametrize("content", ["icon", "chart", "progress"])
def test_a_font_belongs_to_text_and_a_drawing_only(content: str) -> None:
    with pytest.raises(ValidationError, match="font belongs to text and to a drawing"):
        _build(id="r", box=_box(), **{content: _CONTENTS[content]}, font="small")
    assert _dump(_region(font="small"))["font"] == "small"


@pytest.mark.parametrize("content", ["text", "icon", "chart", "draw"])
def test_a_track_color_belongs_to_a_progress_bar_only(content: str) -> None:
    with pytest.raises(ValidationError, match="track_color belongs to a progress"):
        _build(id="r", box=_box(), **{content: _CONTENTS[content]}, track_color="#fff")
    region = LayoutRegion(id="r", box=_box(), progress=1, track_color="#fff")
    assert _dump(region)["trackColor"] == "#FFFFFF"


@pytest.mark.parametrize("content", ["icon", "draw"])
@pytest.mark.parametrize(
    "values",
    [
        {"palette": "Ocean"},
        {"palette": ["#fff"]},
        {"palette_blend": True},
        {"palette_span": 1},
        {"palette_speed": 1},
    ],
)
def test_palette_fields_on_an_icon_and_a_drawing_are_refused(
    content: str, values: dict[str, Any]
) -> None:
    with pytest.raises(
        ValidationError, match=f"region 'r': .* cannot be set on {content}"
    ):
        _build(id="r", box=_box(), **{content: _CONTENTS[content]}, **values)


@pytest.mark.parametrize("content", ["icon", "draw"])
def test_the_palette_color_on_an_icon_and_a_drawing_is_refused(content: str) -> None:
    with pytest.raises(ValidationError):
        _build(id="r", box=_box(), **{content: _CONTENTS[content]}, color="palette")


@pytest.mark.parametrize("content", ["text", "chart", "progress"])
def test_the_palette_goes_with_text_a_chart_and_a_progress_bar(content: str) -> None:
    region = _build(
        id="r",
        box=_box(),
        **{content: _CONTENTS[content]},
        palette="Ocean",
        palette_blend=False,
        palette_span=4,
        palette_speed=0.5,
        color="palette",
    )

    assert _dump(region)["palette"] == "Ocean"


@pytest.mark.parametrize("name", ["palette_blend", "palette_span", "palette_speed"])
def test_palette_tuning_needs_the_palette_of_the_region(name: str) -> None:
    values = {"palette_blend": True, "palette_span": 1, "palette_speed": 1}

    with pytest.raises(ValidationError, match=f"region 'a': {name} needs a palette"):
        _region(**{name: values[name]})
    tuned = _dump(_region(palette="Ocean", **{name: values[name]}))
    assert list(tuned.values())[-1] == values[name]


@pytest.mark.parametrize("content", ["chart", "progress", "draw"])
@pytest.mark.parametrize("name", ["align", "valign"])
def test_alignment_without_an_effect_on_the_screen_is_refused(
    content: str, name: str
) -> None:
    with pytest.raises(ValidationError, match=f"region 'r': {name} has no effect on"):
        _build(id="r", box=_box(), **{content: _CONTENTS[content]}, **{name: "end"})


@pytest.mark.parametrize("content", ["text", "icon"])
@pytest.mark.parametrize("name", ["align", "valign"])
def test_alignment_of_text_and_icons_is_taken(content: str, name: str) -> None:
    region = _build(
        id="r", box=_box(), **{content: _CONTENTS[content]}, **{name: "end"}
    )

    assert _dump(region)[name] == "end"


def test_a_color_on_an_icon_is_refused() -> None:
    with pytest.raises(ValidationError, match="region 'r': color has no effect"):
        LayoutRegion(id="r", box=_box(), icon="a", color="#fff")


def test_blinking_together_with_fading_is_refused() -> None:
    with pytest.raises(ValidationError, match="text_blink_ms and text_fade_ms"):
        _region(text_blink_ms=1, text_fade_ms=1)
    assert _dump(_region(text_blink_ms=0))["textBlinkMs"] == 0
    assert _dump(_region(text_fade_ms=0))["textFadeMs"] == 0


def test_a_message_names_the_region_and_never_its_content() -> None:
    with pytest.raises(ValidationError) as caught:
        LayoutRegion(id="door", box=_box(), icon="secret-icon", font="secret-font")

    assert "door" in str(caught.value)
    assert "secret" not in str(caught.value)


# The region: revalidation and copies.


def test_assignments_and_copies_of_a_region_are_checked() -> None:
    region = _region()

    with pytest.raises(ValidationError):
        _region().progress = 5
    with pytest.raises(ValidationError):
        region.model_copy(update={"font": 5})
    assert region.model_copy(update={"text": "Yo"}).text == "Yo"
    region.text = "Yo"
    assert _dump(region)["text"] == "Yo"


def test_a_failed_assignment_leaves_a_region_that_cannot_be_sent() -> None:
    region = _region()
    with pytest.raises(ValidationError):
        region.icon = "a"

    assert region.icon == "a"
    with pytest.raises(ValueError, match="invalid value"):
        _dump(region)


def test_a_region_that_was_set_without_validation_cannot_be_sent() -> None:
    region = LayoutRegion.model_construct(id="r", box=_box(), text="Hi", icon="a")

    with pytest.raises(ValueError, match="invalid value"):
        _dump(region)


def test_a_deep_copy_of_a_region_holds_its_own_fragments() -> None:
    fragments = [TextFragment(text="a")]
    region = _region({"text": fragments})
    copied = region.model_copy(deep=True)
    fragments.append(TextFragment(text="b"))

    assert _dump(copied)["text"] == [{"text": "a"}]


def test_a_nested_dict_is_read_as_a_model_at_runtime() -> None:
    region = LayoutRegion(
        id="r",
        box={"x": 0, "y": 0, "width": 2, "height": 3},  # type: ignore[arg-type]
        chart={"values": [1]},  # type: ignore[arg-type]
    )

    assert _dump(region) == {
        "id": "r",
        "box": [0, 0, 2, 3],
        "chart": {"values": [1]},
    }


def test_a_drawing_and_a_palette_are_sent_as_they_are_in_a_payload() -> None:
    region = _region(
        {"text": "x"}, palette=[PaletteStop(color="#fff", pos=1)], color="palette"
    )

    assert _dump(region)["palette"] == [{"color": "#FFFFFF", "pos": 1}]
    assert _dump(_region({"draw": Drawing().rect(0, 0, 1, 1)}))["draw"] == [
        ["rect", 0, 0, 1, 1]
    ]


# The layout.


def test_a_layout_sends_its_version_first() -> None:
    assert _dump(_layout()) == {
        "version": 1,
        "regions": [{"id": "a", "box": [0, 0, 52, 16], "text": "Hi"}],
    }


def test_a_layout_is_sent_in_the_order_of_its_fields() -> None:
    layout = Layout(
        palette_speed=1,
        palette_span=2,
        palette_blend=True,
        palette="Ocean",
        overlay="rain",
        effect_speed=2,
        effect="Plasma",
        regions=[_region()],
    )

    assert list(_dump(layout)) == [
        "version",
        "regions",
        "effect",
        "effectSpeed",
        "overlay",
        "palette",
        "paletteBlend",
        "paletteSpan",
        "paletteSpeed",
    ]


def test_a_background_color_is_sent() -> None:
    assert _dump(_layout(background_color="#102030"))["backgroundColor"] == ("#102030")


def test_the_version_can_be_given_and_is_not_sent_twice() -> None:
    body = _dump(_layout(version=1))

    assert list(body) == ["version", "regions"]
    assert body["version"] == 1


@pytest.mark.parametrize("version", [2, 0, True, 1.0, "1"])
def test_another_version_is_refused(version: Any) -> None:
    with pytest.raises(ValidationError):
        _layout(version=version)


@pytest.mark.parametrize("count", [1, 16])
def test_the_ends_of_the_count_of_regions_are_taken(count: int) -> None:
    regions = [LayoutRegion(id=f"r{i}", box=_box(), progress=1) for i in range(count)]

    assert len(_dump(Layout(regions=regions))["regions"]) == count


@pytest.mark.parametrize("count", [0, 17])
def test_a_count_of_regions_outside_one_to_16_is_refused(count: int) -> None:
    regions = [LayoutRegion(id=f"r{i}", box=_box(), progress=1) for i in range(count)]

    with pytest.raises(ValidationError):
        Layout(regions=regions)


def test_regions_can_be_a_tuple() -> None:
    assert len(_dump(Layout(regions=(_region(),)))["regions"]) == 1


def test_a_duplicate_id_is_refused() -> None:
    with pytest.raises(ValidationError, match="the ids of the regions must differ"):
        Layout(regions=[_region(), _region()])


def test_the_same_content_under_different_ids_is_taken() -> None:
    other = LayoutRegion(id="b", box=_box(), text="Hi")

    assert len(_dump(Layout(regions=[_region(), other]))["regions"]) == 2


@pytest.mark.parametrize("name", ["palette_blend", "palette_span", "palette_speed"])
def test_palette_tuning_of_a_layout_needs_its_palette(name: str) -> None:
    values = {"palette_blend": True, "palette_span": 1, "palette_speed": 1}

    with pytest.raises(ValidationError, match=f"{name} needs a palette in the layout"):
        _layout(**{name: values[name]})
    assert (
        _dump(_layout(palette="Ocean", **{name: values[name]}))[
            awtrixng.Layout.model_fields[name].alias or name
        ]
        == values[name]
    )


def test_the_palette_of_a_region_does_not_serve_the_layout() -> None:
    region = _region(palette="Ocean", palette_span=2)

    assert _dump(Layout(regions=[region]))["regions"][0]["paletteSpan"] == 2
    with pytest.raises(ValidationError, match="needs a palette in the layout"):
        Layout(regions=[region], palette_span=2)


def test_the_speed_of_an_effect_needs_an_effect() -> None:
    with pytest.raises(ValidationError, match="effect_speed needs an effect"):
        _layout(effect_speed=2)
    assert _dump(_layout(effect="Plasma", effect_speed=2))["effectSpeed"] == 2


@pytest.mark.parametrize("speed", [0.05, 10.5, float("nan"), "1", True])
def test_a_speed_outside_the_range_is_refused(speed: Any) -> None:
    with pytest.raises(ValidationError):
        _layout(effect="Plasma", effect_speed=speed)


def test_a_background_color_and_an_effect_are_refused_together() -> None:
    with pytest.raises(ValidationError, match="background_color cannot be set"):
        _layout(background_color="#000", effect="Plasma")
    assert _dump(_layout(effect="Plasma"))["effect"] == "Plasma"


@pytest.mark.parametrize("span", [-1, 65536])
def test_a_palette_span_outside_the_range_is_refused(span: int) -> None:
    with pytest.raises(ValidationError):
        _layout(palette="Ocean", palette_span=span)


def test_the_palette_of_a_layout_is_a_name_colors_or_stops() -> None:
    for palette, sent in [
        ("Ocean", "Ocean"),
        (["#fff", "#000"], ["#FFFFFF", "#000000"]),
        ([PaletteStop(color="#fff", pos=0)], [{"color": "#FFFFFF", "pos": 0}]),
    ]:
        assert _dump(_layout(palette=palette))["palette"] == sent


@pytest.mark.parametrize(
    "name",
    [
        "background_color",
        "effect",
        "effect_speed",
        "overlay",
        "palette",
        "palette_blend",
        "palette_span",
        "palette_speed",
        "regions",
        "version",
    ],
)
def test_none_is_refused_for_every_field_of_a_layout(name: str) -> None:
    values: dict[str, Any] = {"regions": [_region()], name: None}
    # Only the fields with a default say that None is not allowed. The others
    # fail already at their own type.
    with pytest.raises(ValidationError):
        Layout(**values)


def test_a_layout_refuses_an_unknown_field_and_missing_regions() -> None:
    with pytest.raises(ValidationError):
        _layout(bogus=1)
    with pytest.raises(ValidationError):
        Layout()  # type: ignore[call-arg]


# The layout: revalidation and copies.


def test_a_list_of_regions_that_was_changed_in_place_is_checked_again() -> None:
    layout = _layout()
    regions = layout.regions
    regions.append(_region())  # type: ignore[attr-defined]

    with pytest.raises(ValueError, match="invalid value"):
        _dump(layout)
    regions.clear()  # type: ignore[attr-defined]
    with pytest.raises(ValueError, match="invalid value"):
        _dump(layout)


def test_a_region_that_was_changed_in_place_is_checked_again() -> None:
    region = _region()
    layout = Layout(regions=[region])
    region.__dict__["icon"] = "a"

    with pytest.raises(ValueError, match="invalid value"):
        _dump(layout)


def test_an_assignment_to_a_layout_is_checked() -> None:
    layout = _layout()

    with pytest.raises(ValidationError):
        layout.regions = []
    with pytest.raises(ValidationError):
        layout.effect_speed = 2
    layout.effect = "Plasma"
    assert _dump(layout)["effect"] == "Plasma"


def test_a_copy_of_a_layout_is_checked() -> None:
    layout = _layout(effect="Plasma")

    with pytest.raises(ValidationError):
        layout.model_copy(update={"background_color": "#fff"})
    assert _dump(layout.model_copy(update={"effect": "Fade"}))["effect"] == "Fade"


def test_a_deep_copy_of_a_layout_is_independent() -> None:
    regions = [_region()]
    layout = Layout(regions=regions)
    copied = layout.model_copy(deep=True)
    regions.append(LayoutRegion(id="b", box=_box(), progress=1))

    assert len(_dump(copied)["regions"]) == 1


def test_a_layout_that_was_set_without_validation_cannot_be_sent() -> None:
    layout = Layout.model_construct(regions=[_region(), _region()])

    with pytest.raises(ValueError, match="invalid value"):
        _dump(layout)


def test_a_layout_has_a_json_schema() -> None:
    schema = Layout.model_json_schema()

    assert {"version", "regions", "backgroundColor"} <= set(schema["properties"])
