"""Tests for the scrolling and text types of the payload."""

from datetime import timedelta
from typing import Any, get_args

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    Color,
    Hsv,
    Scroll,
    ScrollDirection,
    ScrollEntry,
    ScrollMode,
    ScrollWhenFits,
    TextAlign,
    TextCase,
    TextFragment,
)
from awtrixng.models.base import _wire_dump

_WORDS: dict[str, Any] = {
    "mode": ScrollMode,
    "direction": ScrollDirection,
    "entry": ScrollEntry,
    "when_fits": ScrollWhenFits,
}
_WIRE_NAMES = {
    "mode": "mode",
    "direction": "direction",
    "entry": "entry",
    "when_fits": "whenFits",
    "speed": "speed",
    "gap": "gap",
    "hold_ms": "holdMs",
}


def _scroll(**values: Any) -> Scroll:
    return Scroll(**values)


_WORD_CHOICES = [
    (field, word) for field, alias in _WORDS.items() for word in get_args(alias)
]


@pytest.mark.parametrize(
    "name",
    [
        "Scroll",
        "TextCase",
        "TextAlign",
        "ScrollMode",
        "ScrollDirection",
        "ScrollEntry",
        "ScrollWhenFits",
    ],
)
def test_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_words_of_the_aliases() -> None:
    assert get_args(TextCase) == ("inherit", "upper", "asTyped")
    assert get_args(TextAlign) == ("start", "center", "end")
    assert get_args(ScrollMode) == ("static", "wrap", "loop", "bounce")
    assert get_args(ScrollDirection) == ("left", "right")
    assert get_args(ScrollEntry) == ("inline", "offscreen")
    assert get_args(ScrollWhenFits) == ("static", "scroll")


def test_wire_names_of_scroll() -> None:
    assert {
        name: field.alias for name, field in Scroll.model_fields.items()
    } == _WIRE_NAMES


def test_unset_scroll_sends_nothing() -> None:
    assert _wire_dump(Scroll()) == {}


@pytest.mark.parametrize(("field", "word"), _WORD_CHOICES)
def test_every_word_is_sent_unchanged(field: str, word: str) -> None:
    assert _wire_dump(_scroll(**{field: word})) == {_WIRE_NAMES[field]: word}


@pytest.mark.parametrize(("field", "word"), _WORD_CHOICES)
def test_every_word_can_be_assigned(field: str, word: str) -> None:
    scroll = Scroll()

    setattr(scroll, field, word)

    assert _wire_dump(scroll) == {_WIRE_NAMES[field]: word}


@pytest.mark.parametrize("field", list(_WORDS))
@pytest.mark.parametrize("value", ["Loop", "LEFT", "", " wrap", "bogus", 1, True])
def test_other_words_are_refused(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _scroll(**{field: value})


@pytest.mark.parametrize("field", list(_WIRE_NAMES))
def test_none_is_refused(field: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _scroll(**{field: None})
    scroll = Scroll()
    with pytest.raises(ValidationError, match="None is not allowed"):
        setattr(scroll, field, None)


@pytest.mark.parametrize("field", ["speed", "gap"])
@pytest.mark.parametrize("value", [True, 1.0, "5", b"5"])
def test_numbers_of_the_wrong_type_are_refused(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _scroll(**{field: value})


@pytest.mark.parametrize(
    "value", [True, 1.5, "5", timedelta(microseconds=500), timedelta(seconds=0.0005)]
)
def test_hold_of_the_wrong_kind_is_refused(value: object) -> None:
    with pytest.raises(ValidationError):
        Scroll(hold_ms=value)  # type: ignore[arg-type]


def test_hold_is_sent_as_milliseconds() -> None:
    assert _wire_dump(Scroll(hold_ms=timedelta(seconds=2))) == {"holdMs": 2000}
    assert _wire_dump(Scroll(hold_ms=0)) == {"holdMs": 0}


def test_unknown_field_is_refused() -> None:
    with pytest.raises(ValidationError):
        Scroll(wobble=1)  # type: ignore[call-arg]


def test_settings_are_sent_in_the_order_of_the_fields() -> None:
    scroll = Scroll(
        hold_ms=300,
        gap=2,
        speed=80,
        when_fits="scroll",
        entry="offscreen",
        direction="right",
        mode="loop",
    )

    assert list(_wire_dump(scroll).items()) == [
        ("mode", "loop"),
        ("direction", "right"),
        ("entry", "offscreen"),
        ("whenFits", "scroll"),
        ("speed", 80),
        ("gap", 2),
        ("holdMs", 300),
    ]


def test_failed_assignment_keeps_the_old_value() -> None:
    scroll = Scroll(mode="wrap", speed=10)

    with pytest.raises(ValidationError):
        scroll.mode = "Loop"  # type: ignore[assignment]
    with pytest.raises(ValidationError):
        scroll.speed = 1.5  # type: ignore[assignment]

    assert _wire_dump(scroll) == {"mode": "wrap", "speed": 10}


def test_copy_without_changes_is_the_same() -> None:
    scroll = Scroll(mode="bounce", hold_ms=timedelta(seconds=1), gap=3)

    assert scroll.model_copy(update={}) == scroll
    assert _wire_dump(scroll.model_copy(update={})) == _wire_dump(scroll)


def test_copy_with_an_invalid_value_is_refused() -> None:
    with pytest.raises(ValidationError):
        Scroll(mode="loop").model_copy(update={"mode": "Loop"})


def test_negative_hold_is_sent_for_the_clock_to_refuse() -> None:
    assert _wire_dump(Scroll(hold_ms=-1)) == {"holdMs": -1}
    assert _wire_dump(Scroll(hold_ms=timedelta(milliseconds=-5))) == {"holdMs": -5}


@pytest.mark.parametrize("field", ["speed", "gap"])
def test_negative_numbers_are_sent_for_the_clock_to_refuse(field: str) -> None:
    assert _wire_dump(_scroll(**{field: -1})) == {field: -1}


def test_wire_names_of_text_fragment() -> None:
    assert {name: field.alias for name, field in TextFragment.model_fields.items()} == {
        "text": "text",
        "color": "color",
    }


def test_text_fragment_is_exported() -> None:
    assert "TextFragment" in awtrixng.__all__


def test_fragment_without_color_sends_only_the_text() -> None:
    assert _wire_dump(TextFragment(text="x")) == {"text": "x"}


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        ("#abc", "#AABBCC"),
        ("abc", "#AABBCC"),
        ("#102030", "#102030"),
        (0x102030, "#102030"),
        (Color(16, 32, 48), "#102030"),
        ((16, 32, 48), "#102030"),
        ([16, 32, 48], "#102030"),
        (Hsv(10, 20, 30), ["HSV", 10, 20, 30]),
        (["HSV", 10, 20, 30], ["HSV", 10, 20, 30]),
    ],
)
def test_every_form_of_color_is_sent(color: Any, sent: object) -> None:
    assert _wire_dump(TextFragment(text="x", color=color)) == {
        "text": "x",
        "color": sent,
    }


def test_fragment_keeps_the_order_of_its_fields() -> None:
    fragment = TextFragment(color="#fff", text="x")

    assert list(_wire_dump(fragment)) == ["text", "color"]


@pytest.mark.parametrize(
    "values",
    [
        {"text": "x", "color": None},
        {"color": "#fff"},
        {},
        {"text": 5},
        {"text": b"x"},
        {"text": None},
        {"text": "x", "color": "palette"},
        {"text": "x", "color": "#11223344"},
        {"text": "x", "color": True},
        {"text": "x", "wobble": 1},
    ],
)
def test_invalid_fragments_are_refused(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        TextFragment(**values)


def test_fragment_cannot_be_given_without_keywords() -> None:
    fragment_type: Any = TextFragment
    with pytest.raises(TypeError):
        fragment_type("x")


@pytest.mark.parametrize("field", ["speed", "gap"])
def test_the_largest_number_is_sent(field: str) -> None:
    assert _wire_dump(_scroll(**{field: 2**31 - 1})) == {field: 2**31 - 1}


@pytest.mark.parametrize("field", ["speed", "gap", "hold_ms"])
@pytest.mark.parametrize("value", [2**31, 2**32, 2**32 + 10])
def test_numbers_beyond_32_bits_are_refused(field: str, value: int) -> None:
    with pytest.raises(ValidationError):
        _scroll(**{field: value})
    scroll = Scroll()
    with pytest.raises(ValidationError):
        setattr(scroll, field, value)
    assert _wire_dump(scroll) == {}


def test_the_longest_hold_is_sent() -> None:
    assert _wire_dump(Scroll(hold_ms=2**31 - 1)) == {"holdMs": 2**31 - 1}
    assert _wire_dump(Scroll(hold_ms=timedelta(milliseconds=2**31 - 1))) == {
        "holdMs": 2**31 - 1
    }


def test_a_hold_beyond_32_bits_as_timedelta_is_refused() -> None:
    with pytest.raises(ValidationError):
        Scroll(hold_ms=timedelta(milliseconds=2**31))


def test_a_number_that_is_changed_in_place_to_a_wrapping_one_is_refused() -> None:
    scroll = Scroll(speed=1, hold_ms=1)
    scroll.__dict__["speed"] = 2**32

    with pytest.raises(ValueError, match="invalid value"):
        _wire_dump(scroll)
