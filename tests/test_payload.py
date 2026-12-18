"""Tests for the payload of apps and notifications."""

from datetime import timedelta
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    Color,
    DrawCircle,
    Drawing,
    DrawPixel,
    DrawRect,
    Hsv,
    Layout,
    LayoutBox,
    LayoutRegion,
    PaletteStop,
    Payload,
    PlacedIcon,
    Scroll,
    TextFragment,
)
from awtrixng.models.base import _wire_dump

# Each group of fields, as the Python name and the wire name of each field. A
# later increment adds its group here, and the last test of this table checks
# that no field is missing.
_GROUPS: dict[str, dict[str, str]] = {
    "text": {
        "text": "text",
        "text_case": "textCase",
        "font": "font",
        "text_color": "textColor",
        "text_blink_ms": "textBlinkMs",
        "text_fade_ms": "textFadeMs",
        "text_align": "textAlign",
        "text_offset_x": "textOffsetX",
        "text_in_front": "textInFront",
    },
    "scroll": {"scroll": "scroll"},
    "icons": {
        "icon": "icon",
        "icon_mode": "iconMode",
        "icon_offset_x": "iconOffsetX",
        "icon_gap": "iconGap",
        "icons": "icons",
    },
    "timing": {"duration_ms": "durationMs", "repeat": "repeat"},
    "charts": {
        "bar_chart": "barChart",
        "line_chart": "lineChart",
        "chart_autoscale": "chartAutoscale",
        "chart_color": "chartColor",
    },
    "progress": {
        "progress": "progress",
        "progress_color": "progressColor",
        "progress_track_color": "progressTrackColor",
    },
    "background": {"background_color": "backgroundColor"},
    "effects": {
        "effect": "effect",
        "effect_speed": "effectSpeed",
        "overlay": "overlay",
    },
    "palette": {
        "palette": "palette",
        "palette_blend": "paletteBlend",
        "palette_span": "paletteSpan",
        "palette_speed": "paletteSpeed",
    },
    "draw": {"draw": "draw"},
    "layout": {"layout": "layout"},
}
_FIELDS = {name: wire for group in _GROUPS.values() for name, wire in group.items()}

# A value that is valid for each field, except the scroll that has its own tests.
_SAMPLES: dict[str, Any] = {
    "text": "Door",
    "text_case": "upper",
    "font": "large",
    "text_color": "#ff8800",
    "text_blink_ms": 600,
    "text_fade_ms": 900,
    "text_align": "end",
    "text_offset_x": -3,
    "text_in_front": True,
    "icon": "lamp",
    "icon_mode": "pushOnce",
    "icon_offset_x": -2,
    "icon_gap": 3,
    "icons": [PlacedIcon(icon="sun", x=2, y=-3)],
    "duration_ms": 5000,
    "repeat": 2,
    "bar_chart": [1, -2, 3],
    "line_chart": [4, 5, 6],
    "chart_autoscale": False,
    "chart_color": "palette",
    "progress": 40,
    "progress_color": "palette",
    "progress_track_color": "#102030",
    "background_color": "#102030",
    "effect": "Plasma",
    "effect_speed": 2.5,
    "overlay": "rain",
    "palette": [PaletteStop(color="#102030", pos=0), PaletteStop(color="#fff", pos=70)],
    "palette_blend": False,
    "palette_span": 24,
    "palette_speed": 1.5,
    "draw": Drawing().rect_fill(0, 0, 4, 2, "#102030").text(5, 1, "Hi"),
    "layout": Layout(
        regions=[
            LayoutRegion(
                id="a", box=LayoutBox(x=0, y=0, width=52, height=16), text="Hi"
            )
        ]
    ),
}
_SENT = {
    "text": "Door",
    "text_case": "upper",
    "font": "large",
    "text_color": "#FF8800",
    "text_blink_ms": 600,
    "text_fade_ms": 900,
    "text_align": "end",
    "text_offset_x": -3,
    "text_in_front": True,
    "icon": "lamp",
    "icon_mode": "pushOnce",
    "icon_offset_x": -2,
    "icon_gap": 3,
    "icons": [{"icon": "sun", "x": 2, "y": -3}],
    "duration_ms": 5000,
    "repeat": 2,
    "bar_chart": [1, -2, 3],
    "line_chart": [4, 5, 6],
    "chart_autoscale": False,
    "chart_color": "palette",
    "progress": 40,
    "progress_color": "palette",
    "progress_track_color": "#102030",
    "background_color": "#102030",
    "effect": "Plasma",
    "effect_speed": 2.5,
    "overlay": "rain",
    "palette": [
        {"color": "#102030", "pos": 0},
        {"color": "#FFFFFF", "pos": 70},
    ],
    "palette_blend": False,
    "palette_span": 24,
    "palette_speed": 1.5,
    "draw": [["rectFill", 0, 0, 4, 2, "#102030"], ["text", 5, 1, "Hi"]],
    "layout": {
        "version": 1,
        "regions": [{"id": "a", "box": [0, 0, 52, 16], "text": "Hi"}],
    },
}


def _payload(**values: Any) -> Payload:
    return Payload(**values)


def _fragments() -> list[TextFragment]:
    return [
        TextFragment(text="Temp ", color="#888888"),
        TextFragment(text="19", color=Hsv(0, 100, 100)),
        TextFragment(text="C"),
    ]


_FRAGMENTS_SENT = {
    "text": [
        {"text": "Temp ", "color": "#888888"},
        {"text": "19", "color": ["HSV", 0, 100, 100]},
        {"text": "C"},
    ]
}


def test_payload_is_exported() -> None:
    assert "Payload" in awtrixng.__all__


def test_wire_names() -> None:
    assert {
        name: field.alias for name, field in Payload.model_fields.items()
    } == _FIELDS


def test_the_groups_cover_every_field_in_order() -> None:
    assert list(Payload.model_fields) == list(_FIELDS)


def test_unset_payload_sends_nothing() -> None:
    assert _wire_dump(Payload()) == {}


@pytest.mark.parametrize("name", list(_SAMPLES))
def test_each_field_is_sent_alone(name: str) -> None:
    assert _wire_dump(_payload(**{name: _SAMPLES[name]})) == {
        _FIELDS[name]: _SENT[name]
    }


# Fields that the clock cannot take together with another one that is set in
# every sample, and which the tests that set all fields leave out. A layout
# goes with the duration and the repeat only.
_CONFLICTING = {"text_fade_ms", "background_color", "layout"}


def test_all_fields_are_sent_in_the_order_of_the_fields() -> None:
    names = [name for name in _SAMPLES if name not in _CONFLICTING]
    payload = _payload(**{name: _SAMPLES[name] for name in reversed(names)})

    body = _wire_dump(payload)

    assert list(body.items()) == [(_FIELDS[name], _SENT[name]) for name in names]


def test_the_fade_is_sent_in_the_slot_of_the_blinking() -> None:
    names = [
        name
        for name in _SAMPLES
        if name not in {"text_blink_ms", "background_color", "layout"}
    ]
    payload = _payload(**{name: _SAMPLES[name] for name in reversed(names)})

    body = _wire_dump(payload)

    assert list(body.items()) == [(_FIELDS[name], _SENT[name]) for name in names]


def test_an_empty_effect_with_a_background_is_sent_in_the_order() -> None:
    names = [name for name in _SAMPLES if name not in {"text_fade_ms", "layout"}]
    values = {**_SAMPLES, "effect": ""}
    payload = _payload(**{name: values[name] for name in reversed(names)})

    body = _wire_dump(payload)

    assert list(body.items()) == [
        (_FIELDS[name], "" if name == "effect" else _SENT[name]) for name in names
    ]


def test_the_fade_is_sent_in_the_order_of_the_fields() -> None:
    payload = _payload(text_align="end", text_fade_ms=900, text_color="#fff")

    assert list(_wire_dump(payload)) == ["textColor", "textFadeMs", "textAlign"]


def test_blinking_together_with_fading_is_refused() -> None:
    with pytest.raises(ValidationError, match="the fade beats the blinking"):
        Payload(text_blink_ms=600, text_fade_ms=900)
    with pytest.raises(ValidationError, match="text_blink_ms and text_fade_ms"):
        Payload(text_blink_ms=0, text_fade_ms=0)


def test_blinking_and_fading_are_refused_together_by_assignment_and_copy() -> None:
    payload = Payload(text_blink_ms=600)

    with pytest.raises(ValidationError, match="the fade beats the blinking"):
        payload.text_fade_ms = 900
    with pytest.raises(ValidationError, match="the fade beats the blinking"):
        payload.model_copy(update={"text_fade_ms": 900})
    assert Payload(text_blink_ms=600).model_copy(update={"text_blink_ms": 5}) == (
        Payload(text_blink_ms=5)
    )


def test_a_failed_assignment_of_a_pair_leaves_a_payload_that_cannot_be_sent() -> None:
    payload = Payload(text_blink_ms=600)
    with pytest.raises(ValidationError):
        payload.text_fade_ms = 900

    # The failed assignment left the new value in the object.
    assert payload.text_fade_ms == 900
    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_a_pair_that_is_set_without_validation_cannot_be_sent() -> None:
    payload = Payload.model_construct(text_blink_ms=600, text_fade_ms=900)

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_a_blink_or_a_fade_alone_is_sent() -> None:
    assert _wire_dump(Payload(text_blink_ms=0)) == {"textBlinkMs": 0}
    assert _wire_dump(Payload(text_fade_ms=0)) == {"textFadeMs": 0}


@pytest.mark.parametrize(
    "color",
    [
        "#ff8800",
        0xFF8800,
        Color(255, 136, 0),
        [255, 136, 0],
        (255, 136, 0),
        Hsv(1, 2, 3),
    ],
)
def test_a_text_color_with_fragments_is_refused(color: Any) -> None:
    with pytest.raises(ValidationError, match="list of fragments"):
        Payload(text=_fragments(), text_color=color)
    with pytest.raises(ValidationError, match="list of fragments"):
        Payload(text_color=color, text=tuple(_fragments()))


def test_a_text_color_with_fragments_is_refused_by_assignment_and_copy() -> None:
    payload = Payload(text=_fragments())

    with pytest.raises(ValidationError, match="list of fragments"):
        payload.text_color = "#fff"
    with pytest.raises(ValidationError, match="list of fragments"):
        payload.model_copy(update={"text_color": "#fff"})
    with pytest.raises(ValidationError, match="list of fragments"):
        Payload(text_color="#fff").model_copy(update={"text": _fragments()})


def test_a_text_color_with_fragments_that_was_set_without_validation_is_refused() -> (
    None
):
    payload = Payload.model_construct(text=_fragments(), text_color=Color(1, 2, 3))

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_the_palette_color_goes_with_fragments() -> None:
    payload = Payload(text=_fragments(), text_color="palette")

    assert _wire_dump(payload) == {**_FRAGMENTS_SENT, "textColor": "palette"}


def test_a_text_color_goes_with_a_plain_text_and_with_no_fragments() -> None:
    assert _wire_dump(Payload(text="Door", text_color="#f00")) == {
        "text": "Door",
        "textColor": "#FF0000",
    }
    assert _wire_dump(Payload(text="", text_color="#f00")) == {
        "text": "",
        "textColor": "#FF0000",
    }
    assert _wire_dump(Payload(text=[], text_color="#f00")) == {
        "text": [],
        "textColor": "#FF0000",
    }


def test_plain_text_with_a_color_and_blinking() -> None:
    payload = Payload(
        text="Door", text_color="#ff8800", text_blink_ms=timedelta(milliseconds=600)
    )

    assert _wire_dump(payload) == {
        "text": "Door",
        "textColor": "#FF8800",
        "textBlinkMs": 600,
    }


def test_fragments_are_sent_as_objects() -> None:
    assert _wire_dump(Payload(text=_fragments())) == _FRAGMENTS_SENT


@pytest.mark.parametrize("text", ["", "Ab", " ", "äö", "\U0001f600"])
def test_any_string_is_a_text(text: str) -> None:
    assert _wire_dump(Payload(text=text)) == {"text": text}


def test_a_text_that_looks_like_a_color_stays_a_text() -> None:
    assert _wire_dump(Payload(text="fff")) == {"text": "fff"}


def test_an_empty_list_of_fragments_is_sent() -> None:
    assert _wire_dump(Payload(text=[])) == {"text": []}


def test_a_tuple_of_fragments_is_accepted() -> None:
    assert _wire_dump(Payload(text=tuple(_fragments()))) == _FRAGMENTS_SENT


def test_dicts_are_read_as_fragments_at_runtime() -> None:
    payload = _payload(text=[{"text": "Hi", "color": "#fff"}])

    assert payload.text == [TextFragment(text="Hi", color=Color(255, 255, 255))]
    assert _wire_dump(payload) == {"text": [{"text": "Hi", "color": "#FFFFFF"}]}


@pytest.mark.parametrize("word", ["inherit", "upper", "asTyped"])
def test_every_text_case_is_accepted(word: str) -> None:
    assert _wire_dump(Payload(text_case=word)) == {"textCase": word}  # type: ignore[arg-type]


@pytest.mark.parametrize("word", ["start", "center", "end"])
def test_every_text_align_is_accepted(word: str) -> None:
    assert _wire_dump(Payload(text_align=word)) == {"textAlign": word}  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        ("palette", "palette"),
        ("#abc", "#AABBCC"),
        ("ABC", "#AABBCC"),
        ("#102030", "#102030"),
        ("102030", "#102030"),
        (0x102030, "#102030"),
        (Color(16, 32, 48), "#102030"),
        ((16, 32, 48), "#102030"),
        ([16, 32, 48], "#102030"),
        (Hsv(10, 20, 30), ["HSV", 10, 20, 30]),
        (["HSV", 10, 20, 30], ["HSV", 10, 20, 30]),
    ],
)
def test_every_form_of_text_color_is_sent(color: Any, sent: object) -> None:
    assert _wire_dump(_payload(text_color=color)) == {"textColor": sent}


@pytest.mark.parametrize("offset", [0, -1, -1000, 65535])
def test_offsets_are_sent_unchanged(offset: int) -> None:
    assert _wire_dump(Payload(text_offset_x=offset)) == {"textOffsetX": offset}


# The palette is the one field that can be removed with null.
_NOT_NULLABLE = [name for name in _SAMPLES if name != "palette"]


@pytest.mark.parametrize("name", _NOT_NULLABLE)
def test_none_is_refused_by_the_constructor(name: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _payload(**{name: None})


@pytest.mark.parametrize("name", _NOT_NULLABLE)
def test_none_is_refused_by_assignment(name: str) -> None:
    payload = Payload()

    with pytest.raises(ValidationError, match="None is not allowed"):
        setattr(payload, name, None)

    assert _wire_dump(payload) == {}


@pytest.mark.parametrize(
    "text",
    [
        5,
        1.5,
        True,
        b"text",
        ["plain", "strings"],
        TextFragment(text="alone"),
        {"text": "alone"},
        {"a"},
        (fragment for fragment in _fragments()),
    ],
)
def test_text_of_another_kind_is_refused(text: object) -> None:
    with pytest.raises(ValidationError):
        _payload(text=text)


@pytest.mark.parametrize(
    "values",
    [
        {"text_case": "UPPER"},
        {"text_case": ""},
        {"text_align": "left"},
        {"text_align": "Center"},
        {"text_color": "red"},
        {"text_color": "palette "},
        {"text_color": "Palette"},
        {"text_color": "#11223344"},
        {"text_color": True},
        {"text_color": 1.5},
        {"text_blink_ms": True},
        {"text_blink_ms": 1.5},
        {"text_blink_ms": "600"},
        {"text_blink_ms": timedelta(microseconds=1500)},
        {"text_fade_ms": True},
        {"text_fade_ms": 1.5},
        {"text_fade_ms": timedelta(microseconds=1500)},
        {"duration_ms": True},
        {"duration_ms": 1.5},
        {"duration_ms": "5000"},
        {"duration_ms": timedelta(microseconds=1500)},
        {"repeat": True},
        {"repeat": 1.5},
        {"repeat": "2"},
        {"repeat": timedelta(seconds=1)},
        {"text_offset_x": True},
        {"text_offset_x": 1.5},
        {"text_offset_x": "3"},
        {"text_in_front": 1},
        {"text_in_front": "true"},
        {"font": 5},
        {"font": b"large"},
        {"bogus": 1},
    ],
)
def test_invalid_values_are_refused(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _payload(**values)


def test_text_is_not_a_positional_argument() -> None:
    payload_type: Any = Payload
    with pytest.raises(TypeError):
        payload_type("text")


def test_a_given_list_is_copied() -> None:
    fragments = _fragments()

    payload = Payload(text=fragments)
    fragments.append(TextFragment(text="!"))

    assert _wire_dump(payload) == _FRAGMENTS_SENT


def test_a_fragment_that_is_appended_in_place_is_sent() -> None:
    payload = Payload(text=_fragments())
    assert isinstance(payload.text, list)

    payload.text.append(TextFragment(text="!", color="#fff"))

    assert _wire_dump(payload)["text"][-1] == {"text": "!", "color": "#FFFFFF"}


def test_a_dict_that_is_appended_in_place_is_not_sent() -> None:
    payload = Payload(text=_fragments())
    assert isinstance(payload.text, list)
    payload.text.append({"text": "!"})

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_a_fragment_that_is_changed_in_place_is_checked() -> None:
    payload = Payload(text=_fragments())
    assert isinstance(payload.text, list)
    fragment = payload.text[0]

    with pytest.raises(ValidationError):
        fragment.color = "red"

    assert _wire_dump(payload) == _FRAGMENTS_SENT


def test_failed_assignment_keeps_the_old_value() -> None:
    payload = Payload(text="Door", text_case="upper")

    with pytest.raises(ValidationError):
        payload.text_case = "UPPER"  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        payload.text = 5  # type: ignore[assignment]

    assert _wire_dump(payload) == {"text": "Door", "textCase": "upper"}


def test_copy_without_changes_is_the_same() -> None:
    payload = Payload(text=_fragments(), text_blink_ms=timedelta(seconds=1))

    copied = payload.model_copy(update={})

    assert copied == payload
    assert _wire_dump(copied) == _wire_dump(payload)


def test_copy_with_a_new_value() -> None:
    payload = Payload(text="Door")

    assert _wire_dump(payload.model_copy(update={"text_case": "upper"})) == {
        "text": "Door",
        "textCase": "upper",
    }


def test_copy_with_an_invalid_value_is_refused() -> None:
    with pytest.raises(ValidationError):
        Payload().model_copy(update={"text_case": "bad"})


def test_a_subclass_can_add_fields() -> None:
    class _Sub(Payload):
        extra: int | None = None

    sub = _Sub(text="Door", text_color="#ff8800", extra=2)

    assert _wire_dump(sub) == {"text": "Door", "textColor": "#FF8800", "extra": 2}
    assert _wire_dump(_Sub(text="Door")) == {"text": "Door"}


@pytest.mark.parametrize("word", ["static", "wrap", "loop", "bounce"])
def test_a_mode_word_is_sent_as_a_string(word: str) -> None:
    assert _wire_dump(_payload(scroll=word)) == {"scroll": word}


def test_a_scroll_is_sent_as_an_object() -> None:
    scroll = Scroll(
        mode="loop",
        direction="right",
        entry="offscreen",
        when_fits="scroll",
        speed=50,
        gap=4,
        hold_ms=timedelta(0),
    )

    assert _wire_dump(Payload(scroll=scroll)) == {
        "scroll": {
            "mode": "loop",
            "direction": "right",
            "entry": "offscreen",
            "whenFits": "scroll",
            "speed": 50,
            "gap": 4,
            "holdMs": 0,
        }
    }


def test_only_the_given_settings_of_a_scroll_are_sent() -> None:
    assert _wire_dump(Payload(scroll=Scroll(speed=60))) == {"scroll": {"speed": 60}}


def test_an_empty_scroll_is_sent_as_an_empty_object() -> None:
    assert _wire_dump(Payload(scroll=Scroll())) == {"scroll": {}}


def test_scroll_comes_after_the_text_fields() -> None:
    payload = Payload(scroll="wrap", text="Door", text_in_front=True)

    assert list(_wire_dump(payload)) == ["text", "textInFront", "scroll"]


def test_a_dict_is_read_as_a_scroll_at_runtime() -> None:
    payload = _payload(scroll={"mode": "wrap", "whenFits": "scroll"})

    assert payload.scroll == Scroll(mode="wrap", when_fits="scroll")
    assert _wire_dump(payload) == {"scroll": {"mode": "wrap", "whenFits": "scroll"}}


@pytest.mark.parametrize(
    "scroll",
    [
        "",
        "Bounce",
        "bounce ",
        "bogus",
        None,
        5,
        True,
        ["wrap"],
        {"mode": "Loop"},
        {"wobble": 1},
        {"speed": 1.5},
        {"speed": True},
        {"hold_ms": 1.5},
    ],
)
def test_invalid_scrolls_are_refused(scroll: object) -> None:
    with pytest.raises(ValidationError):
        _payload(scroll=scroll)


def test_a_scroll_that_is_assigned_is_checked() -> None:
    payload = Payload(scroll="wrap")

    with pytest.raises(ValidationError):
        payload.scroll = "Bounce"  # type: ignore[assignment]

    assert _wire_dump(payload) == {"scroll": "wrap"}


def test_a_setting_that_is_assigned_to_the_nested_scroll_is_checked() -> None:
    scroll = Scroll(mode="loop")
    payload = Payload(scroll=scroll)

    with pytest.raises(ValidationError):
        scroll.speed = 1.5  # type: ignore[assignment]

    assert _wire_dump(payload) == {"scroll": {"mode": "loop"}}


def test_a_setting_that_is_changed_in_place_is_checked() -> None:
    scroll = Scroll(mode="loop")
    payload = Payload(scroll=scroll)
    # This skips the validation of the assignment.
    scroll.__dict__["mode"] = "Loop"

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_scroll_cannot_be_none_by_copy() -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        Payload(scroll="wrap").model_copy(update={"scroll": None})


@pytest.mark.parametrize("field", ["text_blink_ms", "text_fade_ms"])
@pytest.mark.parametrize("period", [0, 1, 2**31 - 1])
def test_periods_inside_the_range_are_sent(field: str, period: int) -> None:
    assert _wire_dump(_payload(**{field: period})) == {_FIELDS[field]: period}


@pytest.mark.parametrize("field", ["text_blink_ms", "text_fade_ms"])
def test_the_longest_period_is_sent_as_timedelta(field: str) -> None:
    payload = _payload(**{field: timedelta(milliseconds=2**31 - 1)})

    assert _wire_dump(payload) == {_FIELDS[field]: 2**31 - 1}


@pytest.mark.parametrize("field", ["text_blink_ms", "text_fade_ms"])
@pytest.mark.parametrize(
    "period",
    [-1, -(2**31), 2**31, 2**32, 2**32 + 600, timedelta(milliseconds=-1)],
)
def test_periods_outside_the_range_are_refused(field: str, period: object) -> None:
    with pytest.raises(ValidationError):
        _payload(**{field: period})
    payload = Payload()
    with pytest.raises(ValidationError):
        setattr(payload, field, period)
    assert _wire_dump(payload) == {}


@pytest.mark.parametrize("duration", [0, 1, 2**31, 2**32 + 1000, 2**63 - 1])
def test_durations_inside_the_range_are_sent(duration: int) -> None:
    assert _wire_dump(Payload(duration_ms=duration)) == {"durationMs": duration}


def test_a_duration_is_sent_as_milliseconds() -> None:
    payload = Payload(duration_ms=timedelta(seconds=2, milliseconds=500))

    assert _wire_dump(payload) == {"durationMs": 2500}


@pytest.mark.parametrize("duration", [-1, -(2**31), timedelta(milliseconds=-1)])
def test_negative_durations_are_refused(duration: object) -> None:
    with pytest.raises(ValidationError, match="must not be negative"):
        _payload(duration_ms=duration)
    payload = Payload(duration_ms=3000)
    with pytest.raises(ValidationError):
        payload.duration_ms = duration  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        payload.model_copy(update={"duration_ms": duration})
    assert _wire_dump(payload) == {"durationMs": 3000}


def test_a_duration_that_is_changed_in_place_cannot_be_sent() -> None:
    payload = Payload(duration_ms=3000)
    payload.__dict__["duration_ms"] = -1

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


@pytest.mark.parametrize("repeat", [0, 1, 2**31 - 1])
def test_repeats_inside_the_range_are_sent(repeat: int) -> None:
    assert _wire_dump(Payload(repeat=repeat)) == {"repeat": repeat}


@pytest.mark.parametrize("repeat", [-1, -(2**31), 2**31, 2**32 + 2])
def test_repeats_outside_the_range_are_refused(repeat: int) -> None:
    with pytest.raises(ValidationError):
        Payload(repeat=repeat)
    payload = Payload(repeat=2)
    with pytest.raises(ValidationError):
        payload.repeat = repeat
    with pytest.raises(ValidationError):
        payload.model_copy(update={"repeat": repeat})
    assert _wire_dump(payload) == {"repeat": 2}


def test_a_repeat_that_is_changed_in_place_cannot_be_sent() -> None:
    payload = Payload(repeat=2)
    payload.__dict__["repeat"] = 2**32 + 2

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


@pytest.mark.parametrize("offset", [-(2**31), 2**31 - 1])
def test_offsets_at_the_ends_of_the_range_are_sent(offset: int) -> None:
    assert _wire_dump(Payload(text_offset_x=offset)) == {"textOffsetX": offset}


@pytest.mark.parametrize("offset", [-(2**31) - 1, 2**31, 2**32 + 3, -(2**32) + 3])
def test_offsets_outside_the_range_are_refused(offset: int) -> None:
    with pytest.raises(ValidationError):
        Payload(text_offset_x=offset)
    payload = Payload(text_offset_x=5)
    with pytest.raises(ValidationError):
        payload.text_offset_x = offset
    assert _wire_dump(payload) == {"textOffsetX": 5}


def test_a_period_that_is_changed_in_place_cannot_be_sent() -> None:
    payload = Payload(text_blink_ms=600)
    payload.__dict__["text_blink_ms"] = 2**32 + 600

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_a_nested_scroll_beyond_the_range_is_refused() -> None:
    with pytest.raises(ValidationError):
        Payload(scroll=Scroll(gap=2**32 + 10))
    with pytest.raises(ValidationError):
        _payload(scroll={"holdMs": 2**31})


@pytest.mark.parametrize("word", ["fixed", "pushOnce", "push"])
def test_every_icon_mode_is_sent(word: str) -> None:
    assert _wire_dump(Payload(icon_mode=word)) == {"iconMode": word}  # type: ignore[arg-type]


@pytest.mark.parametrize("gap", [0, 1, 128, 129, -1])
def test_icon_gaps_are_sent_unchanged(gap: int) -> None:
    # The clock refuses a gap outside 0 to 128, so there is no check here.
    assert _wire_dump(Payload(icon_gap=gap)) == {"iconGap": gap}


@pytest.mark.parametrize("offset", [0, -1, 65535, -(2**31), 2**31 - 1])
def test_icon_offsets_are_sent_unchanged(offset: int) -> None:
    assert _wire_dump(Payload(icon_offset_x=offset)) == {"iconOffsetX": offset}


@pytest.mark.parametrize("offset", [-(2**31) - 1, 2**31, 2**32 + 3, -(2**32) + 3])
def test_icon_offsets_outside_the_range_are_refused(offset: int) -> None:
    with pytest.raises(ValidationError):
        Payload(icon_offset_x=offset)
    payload = Payload(icon_offset_x=5)
    with pytest.raises(ValidationError):
        payload.icon_offset_x = offset
    assert _wire_dump(payload) == {"iconOffsetX": 5}


@pytest.mark.parametrize(
    "icon",
    [
        "1234",
        "",
        "fff",
        "x" * 100,
        "data:image/gif;base64,R0lGODlh",
        "http://a.b/c.gif",
    ],
)
def test_an_icon_is_sent_as_it_is(icon: str) -> None:
    assert _wire_dump(Payload(icon=icon)) == {"icon": icon}


@pytest.mark.parametrize(
    "values",
    [
        {"icon": 5},
        {"icon": b"lamp"},
        {"icon": True},
        {"icon": ["lamp"]},
        {"icon_mode": "Push"},
        {"icon_mode": ""},
        {"icon_mode": "bogus"},
        {"icon_mode": 5},
        {"icon_mode": True},
        {"icon_gap": True},
        {"icon_gap": 1.5},
        {"icon_gap": "1"},
        {"icon_gap": b"1"},
        {"icon_offset_x": True},
        {"icon_offset_x": 1.5},
        {"icon_offset_x": "3"},
    ],
)
def test_invalid_icon_values_are_refused(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _payload(**values)


def test_a_failed_assignment_keeps_the_old_icon() -> None:
    payload = Payload(icon="lamp", icon_mode="push")

    with pytest.raises(ValidationError):
        payload.icon_mode = "Push"  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        payload.icon = 5  # type: ignore[assignment]

    assert _wire_dump(payload) == {"icon": "lamp", "iconMode": "push"}


def test_copy_with_a_new_icon_gap() -> None:
    payload = Payload(icon="lamp")

    assert _wire_dump(payload.model_copy(update={"icon_gap": 2})) == {
        "icon": "lamp",
        "iconGap": 2,
    }
    with pytest.raises(ValidationError):
        payload.model_copy(update={"icon_gap": 1.5})


def test_the_icon_fields_come_after_scroll() -> None:
    payload = Payload(icon_gap=1, icon="lamp", scroll="wrap", text="Door")

    assert list(_wire_dump(payload)) == ["text", "scroll", "icon", "iconGap"]


def test_the_extra_icons_are_sent_as_objects() -> None:
    payload = Payload(icons=[PlacedIcon(icon="lamp", x=0, y=0), PlacedIcon(icon="a")])

    assert _wire_dump(payload) == {
        "icons": [{"icon": "lamp", "x": 0, "y": 0}, {"icon": "a"}]
    }


def test_no_extra_icons_are_sent_as_an_empty_list() -> None:
    assert _wire_dump(Payload(icons=[])) == {"icons": []}


def test_a_tuple_of_extra_icons_is_accepted() -> None:
    payload = Payload(icons=(PlacedIcon(icon="lamp"),))

    assert _wire_dump(payload) == {"icons": [{"icon": "lamp"}]}


def test_five_extra_icons_are_left_to_the_clock() -> None:
    # The clock answers 422 for more than four, so there is no limit here.
    payload = Payload(icons=[PlacedIcon(icon="lamp")] * 5)

    assert len(_wire_dump(payload)["icons"]) == 5


def test_dicts_are_read_as_extra_icons_at_runtime() -> None:
    payload = _payload(icons=[{"icon": "lamp", "x": 4}])

    assert payload.icons == [PlacedIcon(icon="lamp", x=4)]
    assert _wire_dump(payload) == {"icons": [{"icon": "lamp", "x": 4}]}


@pytest.mark.parametrize(
    "icons",
    ["lamp", ["lamp"], PlacedIcon(icon="lamp"), {"icon": "lamp"}, [{"x": 1}], 5, b"a"],
)
def test_invalid_extra_icons_are_refused(icons: object) -> None:
    with pytest.raises(ValidationError):
        _payload(icons=icons)


def test_a_given_list_of_extra_icons_is_copied() -> None:
    icons = [PlacedIcon(icon="lamp")]

    payload = Payload(icons=icons)
    icons.append(PlacedIcon(icon="door"))

    assert _wire_dump(payload) == {"icons": [{"icon": "lamp"}]}


def test_an_extra_icon_that_is_appended_in_place_is_sent() -> None:
    payload = Payload(icons=[PlacedIcon(icon="lamp")])
    assert isinstance(payload.icons, list)

    payload.icons.append(PlacedIcon(icon="door", x=3))

    assert _wire_dump(payload)["icons"][-1] == {"icon": "door", "x": 3}


def test_a_dict_that_is_appended_to_the_extra_icons_is_not_sent() -> None:
    payload = Payload(icons=[PlacedIcon(icon="lamp")])
    assert isinstance(payload.icons, list)
    payload.icons.append({"icon": "door"})

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_an_extra_icon_that_is_changed_in_place_is_checked() -> None:
    payload = Payload(icons=[PlacedIcon(icon="lamp")])
    assert isinstance(payload.icons, list)
    icon = payload.icons[0]

    with pytest.raises(ValidationError):
        icon.x = 1.5

    assert _wire_dump(payload) == {"icons": [{"icon": "lamp"}]}


def test_extra_icons_cannot_be_copied_in_with_a_wrong_value() -> None:
    with pytest.raises(ValidationError):
        Payload().model_copy(update={"icons": ["lamp"]})


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
@pytest.mark.parametrize("values", [[], [0], [1, -2, 3], [-(2**31), 2**31 - 1]])
def test_chart_values_are_sent_unchanged(field: str, values: list[int]) -> None:
    assert _wire_dump(_payload(**{field: values})) == {_FIELDS[field]: values}


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
def test_a_tuple_of_chart_values_is_accepted(field: str) -> None:
    assert _wire_dump(_payload(**{field: (1, 2)})) == {_FIELDS[field]: [1, 2]}


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
def test_sixteen_chart_values_are_accepted(field: str) -> None:
    values = list(range(16))

    assert _wire_dump(_payload(**{field: values})) == {_FIELDS[field]: values}


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
@pytest.mark.parametrize("count", [17, 40])
def test_more_than_sixteen_chart_values_are_refused(field: str, count: int) -> None:
    with pytest.raises(ValidationError, match="at most 16"):
        _payload(**{field: [1] * count})
    payload = _payload(**{field: [1, 2]})
    with pytest.raises(ValidationError, match="at most 16"):
        setattr(payload, field, [1] * count)
    with pytest.raises(ValidationError, match="at most 16"):
        payload.model_copy(update={field: [1] * count})
    assert _wire_dump(payload) == {_FIELDS[field]: [1, 2]}


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
@pytest.mark.parametrize("value", [-(2**31) - 1, 2**31, 2**32 + 3, -(2**32) + 3])
def test_chart_values_outside_32_bits_are_refused(field: str, value: int) -> None:
    with pytest.raises(ValidationError):
        _payload(**{field: [1, value]})


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
@pytest.mark.parametrize(
    "values",
    [[True], [1.5], [3.0], ["3"], [None], [[3]], [b"3"], "123", b"123", {1, 2}, 5],
)
def test_chart_values_of_another_kind_are_refused(field: str, values: object) -> None:
    with pytest.raises(ValidationError):
        _payload(**{field: values})


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
def test_a_generator_of_chart_values_is_refused(field: str) -> None:
    with pytest.raises(ValidationError):
        _payload(**{field: (value for value in range(3))})


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
def test_a_given_list_of_chart_values_is_copied(field: str) -> None:
    values = [1, 2]

    payload = _payload(**{field: values})
    values.append(3)

    assert _wire_dump(payload) == {_FIELDS[field]: [1, 2]}


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
def test_a_chart_value_that_is_appended_in_place_is_sent(field: str) -> None:
    payload = _payload(**{field: [1, 2]})
    values = getattr(payload, field)

    values.append(3)

    assert _wire_dump(payload) == {_FIELDS[field]: [1, 2, 3]}


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
@pytest.mark.parametrize("value", [1.5, "3", 2**32 + 3])
def test_a_wrong_chart_value_that_is_appended_in_place_is_not_sent(
    field: str, value: object
) -> None:
    payload = _payload(**{field: [1, 2]})
    getattr(payload, field).append(value)

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
def test_a_seventeenth_chart_value_that_is_appended_in_place_is_not_sent(
    field: str,
) -> None:
    payload = _payload(**{field: [1] * 16})
    getattr(payload, field).append(1)

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


@pytest.mark.parametrize("field", ["bar_chart", "line_chart"])
def test_chart_values_survive_a_copy(field: str) -> None:
    payload = _payload(**{field: [1] * 16})

    assert _wire_dump(payload.model_copy(update={"text": "a"})) == {
        "text": "a",
        _FIELDS[field]: [1] * 16,
    }


def test_both_charts_are_sent_in_the_order_of_the_fields() -> None:
    payload = Payload(chart_color="#fff", line_chart=[2], bar_chart=[1])

    assert list(_wire_dump(payload)) == ["barChart", "lineChart", "chartColor"]


def test_the_timing_fields_come_after_the_icons_and_before_the_charts() -> None:
    payload = Payload(bar_chart=[1], repeat=2, duration_ms=5000, icons=[])

    assert list(_wire_dump(payload)) == ["icons", "durationMs", "repeat", "barChart"]


def test_the_chart_fields_come_after_the_icons() -> None:
    payload = Payload(bar_chart=[1], icons=[], icon="lamp", text="Door")

    assert list(_wire_dump(payload)) == ["text", "icon", "icons", "barChart"]


@pytest.mark.parametrize("value", [True, False])
def test_chart_autoscale_is_sent(value: bool) -> None:
    assert _wire_dump(Payload(chart_autoscale=value)) == {"chartAutoscale": value}


@pytest.mark.parametrize("value", [0, 1, 2, "false", "true", "", 1.5, []])
def test_chart_autoscale_of_another_kind_is_refused(value: object) -> None:
    # The clock takes every one of these as true without an error.
    with pytest.raises(ValidationError):
        _payload(chart_autoscale=value)


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        ("palette", "palette"),
        ("#abc", "#AABBCC"),
        ("102030", "#102030"),
        (0x102030, "#102030"),
        (Color(16, 32, 48), "#102030"),
        ((16, 32, 48), "#102030"),
        (Hsv(10, 20, 30), ["HSV", 10, 20, 30]),
    ],
)
def test_every_form_of_chart_color_is_sent(color: Any, sent: object) -> None:
    assert _wire_dump(_payload(chart_color=color)) == {"chartColor": sent}


@pytest.mark.parametrize(
    "color", ["Palette", "PALETTE", "palette ", "red", "", True, 1.5, "#11223344"]
)
def test_invalid_chart_colors_are_refused(color: object) -> None:
    with pytest.raises(ValidationError):
        _payload(chart_color=color)


def test_a_chart_color_that_is_changed_in_place_to_palette_is_sent() -> None:
    payload = Payload(chart_color="#fff")
    payload.__dict__["chart_color"] = "palette"

    assert _wire_dump(payload) == {"chartColor": "palette"}


def test_a_failed_assignment_keeps_the_old_chart() -> None:
    payload = Payload(bar_chart=[1], chart_color="#fff")

    with pytest.raises(ValidationError):
        payload.bar_chart = [1] * 17
    with pytest.raises(ValidationError):
        payload.chart_color = "red"

    assert _wire_dump(payload) == {"barChart": [1], "chartColor": "#FFFFFF"}


@pytest.mark.parametrize("progress", [0, 1, 50, 100, -1, -100, -(2**31)])
def test_progress_inside_the_range_is_sent(progress: int) -> None:
    assert _wire_dump(Payload(progress=progress)) == {"progress": progress}


@pytest.mark.parametrize("progress", [101, 1000, 2**31 - 1, 2**32 + 50, -(2**31) - 1])
def test_progress_outside_the_range_is_refused(progress: int) -> None:
    with pytest.raises(ValidationError):
        Payload(progress=progress)
    payload = Payload(progress=5)
    with pytest.raises(ValidationError):
        payload.progress = progress
    with pytest.raises(ValidationError):
        payload.model_copy(update={"progress": progress})
    assert _wire_dump(payload) == {"progress": 5}


@pytest.mark.parametrize("progress", [True, False, 50.5, 50.0, "50", b"50", [50]])
def test_progress_of_another_kind_is_refused(progress: object) -> None:
    with pytest.raises(ValidationError):
        _payload(progress=progress)


def test_a_progress_that_is_changed_in_place_cannot_be_sent() -> None:
    payload = Payload(progress=50)
    payload.__dict__["progress"] = 101

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        ("palette", "palette"),
        ("#abc", "#AABBCC"),
        ("102030", "#102030"),
        (0x102030, "#102030"),
        (Color(16, 32, 48), "#102030"),
        ((16, 32, 48), "#102030"),
        (Hsv(10, 20, 30), ["HSV", 10, 20, 30]),
    ],
)
def test_every_form_of_progress_color_is_sent(color: Any, sent: object) -> None:
    assert _wire_dump(_payload(progress_color=color)) == {"progressColor": sent}


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        ("#abc", "#AABBCC"),
        ("102030", "#102030"),
        (0x102030, "#102030"),
        (Color(16, 32, 48), "#102030"),
        ((16, 32, 48), "#102030"),
        (Hsv(10, 20, 30), ["HSV", 10, 20, 30]),
    ],
)
def test_every_form_of_progress_track_color_is_sent(color: Any, sent: object) -> None:
    payload = _payload(progress_track_color=color)

    assert _wire_dump(payload) == {"progressTrackColor": sent}


@pytest.mark.parametrize("field", ["progress_color", "progress_track_color"])
@pytest.mark.parametrize("color", ["red", "", True, 1.5, "#11223344", "palette "])
def test_invalid_progress_colors_are_refused(field: str, color: object) -> None:
    with pytest.raises(ValidationError):
        _payload(**{field: color})


def test_a_progress_color_that_is_changed_in_place_to_palette_is_sent() -> None:
    payload = Payload(progress_color="#fff")
    payload.__dict__["progress_color"] = "palette"

    assert _wire_dump(payload) == {"progressColor": "palette"}


@pytest.mark.parametrize("word", ["palette", "Palette"])
def test_the_track_color_takes_no_palette(word: str) -> None:
    # The clock answers 422 with the field progressTrackColor.
    with pytest.raises(ValidationError):
        _payload(progress_track_color=word)


def test_the_progress_color_takes_only_lowercase_palette() -> None:
    with pytest.raises(ValidationError):
        _payload(progress_color="Palette")


def test_the_progress_fields_come_after_the_charts() -> None:
    payload = Payload(
        progress_track_color="#000",
        progress=10,
        chart_color="#fff",
        bar_chart=[1],
    )

    assert list(_wire_dump(payload)) == [
        "barChart",
        "chartColor",
        "progress",
        "progressTrackColor",
    ]


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        ("#abc", "#AABBCC"),
        ("102030", "#102030"),
        (0x102030, "#102030"),
        (Color(16, 32, 48), "#102030"),
        ((16, 32, 48), "#102030"),
        (Hsv(10, 20, 30), ["HSV", 10, 20, 30]),
    ],
)
def test_every_form_of_background_color_is_sent(color: Any, sent: object) -> None:
    assert _wire_dump(_payload(background_color=color)) == {"backgroundColor": sent}


@pytest.mark.parametrize("color", ["red", "", "palette", "Palette", True, 1.5])
def test_invalid_background_colors_are_refused(color: object) -> None:
    with pytest.raises(ValidationError):
        _payload(background_color=color)


@pytest.mark.parametrize(
    "name", ["Plasma", "plasma", "PLASMA", "", " Plasma", "Nope", "Plasma\n"]
)
def test_an_effect_is_sent_as_it_is(name: str) -> None:
    # The clock reads the case of a name freely and refuses an unknown one.
    assert _wire_dump(Payload(effect=name)) == {"effect": name}


@pytest.mark.parametrize(
    "name", ["rain", "Rain", "SNOW", "", "hail", " rain", "rain\n"]
)
def test_an_overlay_is_sent_as_it_is(name: str) -> None:
    assert _wire_dump(Payload(overlay=name)) == {"overlay": name}


@pytest.mark.parametrize("field", ["effect", "overlay"])
@pytest.mark.parametrize("value", [1, True, 1.5, b"rain", ["rain"], {"a": 1}])
def test_a_name_of_another_kind_is_refused(field: str, value: object) -> None:
    # The clock takes each of these as no name without an error.
    with pytest.raises(ValidationError):
        _payload(**{field: value})


@pytest.mark.parametrize("speed", [0.1, 1, 2, 2.5, 10, 10.0])
def test_effect_speeds_inside_the_range_are_sent(speed: float) -> None:
    assert _wire_dump(Payload(effect_speed=speed)) == {"effectSpeed": speed}


def test_an_int_effect_speed_is_sent_as_a_float() -> None:
    body = _wire_dump(Payload(effect_speed=2))

    assert body == {"effectSpeed": 2.0}
    assert isinstance(body["effectSpeed"], float)


@pytest.mark.parametrize(
    "speed",
    [0.0999, 0, -1, 10.01, 11, 1e308, float("nan"), float("inf"), -float("inf")],
)
def test_effect_speeds_outside_the_range_are_refused(speed: float) -> None:
    with pytest.raises(ValidationError):
        Payload(effect_speed=speed)
    payload = Payload(effect_speed=2)
    with pytest.raises(ValidationError):
        payload.effect_speed = speed
    with pytest.raises(ValidationError):
        payload.model_copy(update={"effect_speed": speed})
    assert _wire_dump(payload) == {"effectSpeed": 2}


@pytest.mark.parametrize("speed", [True, False, "2", b"2", [2]])
def test_effect_speeds_of_another_kind_are_refused(speed: object) -> None:
    # The clock takes each of these as the speed 1 without an error.
    with pytest.raises(ValidationError):
        _payload(effect_speed=speed)


def test_an_effect_speed_that_is_changed_in_place_cannot_be_sent() -> None:
    payload = Payload(effect_speed=2)
    payload.__dict__["effect_speed"] = 11

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


@pytest.mark.parametrize("effect", ["Plasma", "fade", " ", "unknown"])
def test_a_background_with_any_non_empty_effect_is_refused(effect: str) -> None:
    with pytest.raises(ValidationError, match="background_color cannot be set"):
        Payload(background_color="#f00", effect=effect)
    with pytest.raises(ValidationError, match="background_color cannot be set"):
        Payload(effect=effect, background_color=0)


def test_a_background_with_an_empty_effect_is_sent() -> None:
    payload = Payload(background_color="#f00", effect="")

    assert _wire_dump(payload) == {"backgroundColor": "#FF0000", "effect": ""}


def test_a_background_with_an_effect_is_refused_by_assignment_and_copy() -> None:
    payload = Payload(background_color="#f00")

    with pytest.raises(ValidationError, match="the clock draws the effect"):
        payload.effect = "Plasma"
    with pytest.raises(ValidationError, match="the clock draws the effect"):
        Payload(effect="Plasma").model_copy(update={"background_color": "#f00"})
    assert Payload(background_color="#f00", effect="").model_copy(
        update={"effect": ""}
    ) == Payload(background_color="#f00", effect="")


def test_a_background_with_an_effect_set_without_validation_is_refused() -> None:
    payload = Payload.model_construct(background_color=Color(1, 2, 3), effect="Fade")

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_a_background_with_an_effect_is_refused() -> None:
    with pytest.raises(ValidationError, match="the clock draws the effect"):
        Payload(background_color="#f00", effect="Plasma")


def test_the_last_fields_are_sent_in_the_order_of_the_fields() -> None:
    payload = Payload(
        overlay="rain",
        effect_speed=1.5,
        effect="Fade",
        progress=1,
    )

    assert list(_wire_dump(payload)) == [
        "progress",
        "effect",
        "effectSpeed",
        "overlay",
    ]


def test_the_background_is_sent_in_the_order_of_the_fields() -> None:
    payload = Payload(overlay="rain", background_color="#000", progress=1)

    assert list(_wire_dump(payload)) == ["progress", "backgroundColor", "overlay"]


def test_a_failed_assignment_keeps_the_old_effect() -> None:
    payload = Payload(effect="Fade", overlay="snow")

    with pytest.raises(ValidationError):
        payload.effect = 5  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        payload.overlay = True  # type: ignore[assignment]

    assert _wire_dump(payload) == {"effect": "Fade", "overlay": "snow"}


def test_palette_fields_are_sent_in_the_order_of_the_fields() -> None:
    payload = Payload(
        palette_speed=1,
        palette_span=3,
        palette_blend=True,
        palette="Ocean",
        overlay="rain",
    )

    assert list(_wire_dump(payload)) == [
        "overlay",
        "palette",
        "paletteBlend",
        "paletteSpan",
        "paletteSpeed",
    ]


@pytest.mark.parametrize(
    ("palette", "sent"),
    [
        ("Ocean", "Ocean"),
        ("ocean", "ocean"),
        ("", ""),
        ("fff", "fff"),
        (["#fff", Hsv(1, 2, 3)], ["#FFFFFF", ["HSV", 1, 2, 3]]),
        ((255, 0, 0), ["#0000FF", "#000000", "#000000"]),
        ([], []),
        (
            [
                PaletteStop(color="#f00", pos=0),
                PaletteStop(color=Hsv(1, 2, 3), pos=100),
            ],
            [{"color": "#FF0000", "pos": 0}, {"color": ["HSV", 1, 2, 3], "pos": 100}],
        ),
        (None, None),
    ],
)
def test_a_palette_is_sent_in_the_form_of_the_clock(
    palette: object, sent: object
) -> None:
    # A count and a name are left to the clock, which refuses what is unknown.
    assert _wire_dump(_payload(palette=palette)) == {"palette": sent}


def test_a_palette_of_many_colors_is_sent_as_it_is() -> None:
    # awtrix-linux refused 17 colors, as the overlay did, so the clock decides.
    assert _wire_dump(Payload(palette=["#000"] * 17))["palette"] == ["#000000"] * 17


@pytest.mark.parametrize(
    "palette",
    [
        5,
        True,
        b"Ocean",
        {"#fff"},
        [{"color": "#fff", "pos": 0}],
        ["#fff", PaletteStop(color="#fff", pos=0)],
        ["red"],
        [None],
    ],
)
def test_an_invalid_palette_is_refused(palette: object) -> None:
    with pytest.raises(ValidationError, match="palette"):
        _payload(palette=palette)


def test_a_palette_can_be_removed_with_none() -> None:
    payload = Payload(palette="Ocean")

    payload.palette = None

    assert _wire_dump(payload) == {"palette": None}
    assert _wire_dump(payload.model_copy(update={"palette": None})) == {"palette": None}


@pytest.mark.parametrize("blend", [True, False])
def test_a_blend_is_sent_as_a_bool(blend: bool) -> None:
    assert _wire_dump(Payload(palette_blend=blend)) == {"paletteBlend": blend}


@pytest.mark.parametrize("blend", [0, 1, "false", "true", [], {}, 1.0])
def test_a_blend_of_another_type_is_refused(blend: object) -> None:
    # awtrix-linux took each of these as the default, which is on, without an
    # error.
    with pytest.raises(ValidationError):
        _payload(palette_blend=blend)


@pytest.mark.parametrize("span", [0, 1, 24, 65535])
def test_a_span_inside_the_range_is_sent(span: int) -> None:
    assert _wire_dump(Payload(palette_span=span)) == {"paletteSpan": span}


@pytest.mark.parametrize("span", [-1, -24, -(2**31), -(2**40)])
def test_a_negative_span_is_refused(span: int) -> None:
    with pytest.raises(ValidationError):
        Payload(palette_span=span)
    payload = Payload(palette_span=3)
    with pytest.raises(ValidationError):
        payload.palette_span = span
    with pytest.raises(ValidationError):
        payload.model_copy(update={"palette_span": span})
    assert _wire_dump(payload) == {"paletteSpan": 3}


@pytest.mark.parametrize("span", [65536, 2**31, 2**40])
def test_a_span_above_the_limit_is_refused(span: int) -> None:
    # The firmware takes a span above 65535 as 65535 without an error.
    with pytest.raises(ValidationError):
        Payload(palette_span=span)
    payload = Payload(palette_span=65535)
    with pytest.raises(ValidationError):
        payload.palette_span = span
    with pytest.raises(ValidationError):
        payload.model_copy(update={"palette_span": span})
    assert _wire_dump(payload) == {"paletteSpan": 65535}


@pytest.mark.parametrize("span", [1.5, 24.0, "24", True, [24]])
def test_a_span_of_another_type_is_refused(span: object) -> None:
    # awtrix-linux cut a fraction to a whole number and ignored the other types.
    with pytest.raises(ValidationError):
        _payload(palette_span=span)


@pytest.mark.parametrize("speed", [0, 0.5, 1, 2.5, 10, 10.0])
def test_a_palette_speed_inside_the_range_is_sent(speed: float) -> None:
    assert _wire_dump(Payload(palette_speed=speed)) == {"paletteSpeed": speed}


def test_an_int_palette_speed_is_sent_as_a_float() -> None:
    body = _wire_dump(Payload(palette_speed=2))

    assert isinstance(body["paletteSpeed"], float)


@pytest.mark.parametrize(
    "speed", [-0.1, -1, -10, 10.01, 11, 1e9, float("nan"), float("inf")]
)
def test_a_palette_speed_outside_the_range_is_refused(speed: float) -> None:
    with pytest.raises(ValidationError):
        Payload(palette_speed=speed)
    payload = Payload(palette_speed=2)
    with pytest.raises(ValidationError):
        payload.palette_speed = speed
    assert _wire_dump(payload) == {"paletteSpeed": 2}


@pytest.mark.parametrize("speed", [True, "1", b"1", [1]])
def test_a_palette_speed_of_another_type_is_refused(speed: object) -> None:
    # awtrix-linux ignored each of these without an error.
    with pytest.raises(ValidationError):
        _payload(palette_speed=speed)


@pytest.mark.parametrize("name", ["palette_blend", "palette_span", "palette_speed"])
def test_the_settings_of_a_palette_cannot_be_removed_with_none(name: str) -> None:
    # awtrix-linux ignored null for each of these.
    with pytest.raises(ValidationError, match="None is not allowed"):
        _payload(**{name: None})


def test_the_settings_are_sent_without_a_palette() -> None:
    # They do nothing then, and a later increment may refuse the pair.
    payload = Payload(palette_blend=False, palette_span=4, palette_speed=1)

    assert _wire_dump(payload) == {
        "paletteBlend": False,
        "paletteSpan": 4,
        "paletteSpeed": 1.0,
    }


def test_a_palette_goes_with_a_palette_color() -> None:
    payload = Payload(
        text="Door",
        text_color="palette",
        bar_chart=[1, 2],
        chart_color="palette",
        progress=10,
        progress_color="palette",
        palette=[PaletteStop(color="#f00", pos=0), PaletteStop(color="#00f", pos=100)],
        palette_span=16,
    )

    assert _wire_dump(payload.model_copy(update={})) == _wire_dump(payload)
    assert _wire_dump(payload)["palette"] == [
        {"color": "#FF0000", "pos": 0},
        {"color": "#0000FF", "pos": 100},
    ]


def test_a_palette_that_is_changed_in_place_is_checked_when_sent() -> None:
    palette = [PaletteStop(color="#f00", pos=0)]
    payload = Payload(palette=palette)

    palette.append("#fff")  # type: ignore[arg-type]

    # The payload holds its own copy of the list.
    assert _wire_dump(payload) == {"palette": [{"color": "#FF0000", "pos": 0}]}
    assert isinstance(payload.palette, list)
    payload.palette.append("#fff")
    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_a_failed_assignment_keeps_the_old_palette() -> None:
    payload = Payload(palette="Ocean", palette_span=3)

    with pytest.raises(ValidationError):
        payload.palette = 5  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        payload.palette_span = -1

    assert _wire_dump(payload) == {"palette": "Ocean", "paletteSpan": 3}


def _commands() -> list[Any]:
    return [
        DrawRect(x=0, y=0, w=3, h=2, color="#f00"),
        DrawPixel(x=1, y=1),
        DrawCircle(cx=5, cy=4, r=2),
    ]


_COMMANDS_SENT = [
    ["rect", 0, 0, 3, 2, "#FF0000"],
    ["pixel", 1, 1],
    ["circle", 5, 4, 2],
]


@pytest.mark.parametrize(
    "drawing",
    [
        Drawing(_commands()),
        _commands(),
        tuple(_commands()),
    ],
    ids=["Drawing", "list", "tuple"],
)
def test_a_drawing_is_sent_as_a_list_of_commands(drawing: Any) -> None:
    assert _wire_dump(Payload(draw=drawing)) == {"draw": _COMMANDS_SENT}


@pytest.mark.parametrize(
    "drawing", [Drawing(), [], ()], ids=["Drawing", "list", "tuple"]
)
def test_an_empty_drawing_is_sent_as_an_empty_list(drawing: Any) -> None:
    assert _wire_dump(Payload(draw=drawing)) == {"draw": []}


def test_the_draw_is_read_back_as_a_tuple_of_commands() -> None:
    commands = _commands()

    for drawing in (Drawing(commands), commands, tuple(commands)):
        draw = Payload(draw=drawing).draw
        assert draw == tuple(commands)
        assert isinstance(draw, tuple)


def test_a_list_that_is_changed_later_is_not_seen_by_the_payload() -> None:
    commands = _commands()
    payload = Payload(draw=commands)

    commands.append("not a command")
    commands.pop(0)

    assert _wire_dump(payload) == {"draw": _COMMANDS_SENT}


@pytest.mark.parametrize(
    "drawing",
    [
        None,
        {},
        {"pixel": [1, 2]},
        "pixel",
        b"pixel",
        5,
        True,
        [["pixel", 1, 2]],
        [("rect", 0, 0, 1, 1)],
        ["pixel"],
        [None],
        [{"x": 1, "y": 2}],
        [DrawPixel(x=1, y=2), "text"],
        [DrawPixel(x=1, y=2), Drawing()],
        [Drawing().pixel(1, 2)],
        {DrawPixel(x=1, y=2)},
        (command for command in _commands()),
        iter(_commands()),
        DrawPixel(x=1, y=2),
    ],
)
def test_anything_else_than_commands_is_refused_as_a_drawing(drawing: Any) -> None:
    with pytest.raises(ValidationError):
        Payload(draw=drawing)


def test_a_drawing_cannot_be_removed_with_none() -> None:
    payload = Payload(draw=[DrawPixel(x=1, y=1)])

    with pytest.raises(ValidationError, match="None is not allowed"):
        payload.draw = None

    assert _wire_dump(payload) == {"draw": [["pixel", 1, 1]]}


def test_a_failed_assignment_keeps_the_old_drawing() -> None:
    payload = Payload(draw=Drawing().pixel(1, 1), text="A")

    with pytest.raises(ValidationError):
        payload.draw = "pixel"  # type: ignore[assignment]

    assert _wire_dump(payload) == {"text": "A", "draw": [["pixel", 1, 1]]}


def test_a_drawing_can_be_assigned() -> None:
    payload = Payload()

    payload.draw = Drawing().pixel(2, 3, "#fff")

    assert _wire_dump(payload) == {"draw": [["pixel", 2, 3, "#FFFFFF"]]}


def test_a_command_that_is_changed_behind_its_back_is_found_when_sent() -> None:
    command = DrawPixel(x=1, y=1)
    payload = Payload(draw=[command])
    command.__dict__["x"] = 2**31

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_a_command_that_is_changed_behind_its_back_is_found_in_a_drawing() -> None:
    command = DrawPixel(x=1, y=1)
    payload = Payload(draw=Drawing().rect(0, 0, 1, 1).add(command))
    command.__dict__["color"] = "red"

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(payload)


def test_a_drawing_survives_a_copy_with_new_values() -> None:
    payload = Payload(text="A", draw=_commands())

    copied = payload.model_copy(update={"text": "B"})

    assert _wire_dump(copied) == {"text": "B", "draw": _COMMANDS_SENT}
    assert _wire_dump(payload.model_copy(update={})) == _wire_dump(payload)
    assert _wire_dump(payload.model_copy(update={"draw": []})) == {
        "text": "A",
        "draw": [],
    }
    with pytest.raises(ValidationError):
        payload.model_copy(update={"draw": [5]})


def test_a_deep_copy_keeps_the_drawing() -> None:
    payload = Payload(draw=Drawing(_commands()))

    assert _wire_dump(payload.model_copy(deep=True)) == {"draw": _COMMANDS_SENT}


def test_the_draw_is_sent_after_the_other_fields() -> None:
    payload = Payload(draw=[DrawPixel(x=0, y=0)], palette_speed=1, text="A")

    assert list(_wire_dump(payload)) == ["text", "paletteSpeed", "draw"]


@pytest.mark.parametrize("mode", ["validation", "serialization"])
def test_the_payload_has_a_json_schema_with_a_drawing(mode: Any) -> None:
    schema = Payload.model_json_schema(mode=mode)

    assert "draw" in schema["properties"]
    assert set(schema["properties"]) == {wire for wire in _FIELDS.values()}


def test_a_dump_with_a_drawing_is_json() -> None:
    payload = Payload(draw=Drawing(_commands()).bitmap(0, 0, 1, 1, b"\x01\x02\x03"))

    body = payload.model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert body["draw"][-1] == ["bitmap", 0, 0, 1, 1, "AQID"]
