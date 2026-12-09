"""Tests for the body of a change of the settings of a built-in app."""

import copy
import math
import re
from collections import OrderedDict
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

import pytest

from awtrixng import Color, Hsv
from awtrixng._requests.apps import _expand_changes

_SECRET = "secret value"


def test_a_flat_mapping_is_kept() -> None:
    assert _expand_changes({"time24h": False, "timeMode": 3}) == {
        "time24h": False,
        "timeMode": 3,
    }


def test_the_order_of_the_keys_is_kept() -> None:
    body = _expand_changes({"b": 1, "a": 2, "c": {"z": 1, "y": 2}})

    assert list(body) == ["b", "a", "c"]
    assert list(body["c"]) == ["z", "y"]  # type: ignore[call-overload]


def test_a_dotted_key_becomes_nested_objects() -> None:
    assert _expand_changes({"weekdayBar.show": False}) == {
        "weekdayBar": {"show": False}
    }


def test_a_key_with_three_parts_is_nested_three_deep() -> None:
    assert _expand_changes({"a.b.c": 1}) == {"a": {"b": {"c": 1}}}


def test_dotted_keys_with_the_same_prefix_are_merged() -> None:
    body = _expand_changes({"weekdayBar.show": True, "weekdayBar.activeColor": 5})

    assert body == {"weekdayBar": {"show": True, "activeColor": 5}}


def test_a_dotted_key_and_a_nested_mapping_are_merged() -> None:
    body = _expand_changes(
        {"weekdayBar.show": True, "weekdayBar": {"startOnMonday": False}}
    )

    assert body == {"weekdayBar": {"show": True, "startOnMonday": False}}


def test_a_nested_mapping_is_kept() -> None:
    assert _expand_changes({"weekdayBar": {"show": False}}) == {
        "weekdayBar": {"show": False}
    }


def test_dotted_keys_are_expanded_at_every_level() -> None:
    body = _expand_changes({"a": {"b.c": 1, "b.d": {"e.f": 2}}})

    assert body == {"a": {"b": {"c": 1, "d": {"e": {"f": 2}}}}}


def test_a_mapping_that_is_not_a_dict_is_taken() -> None:
    body = _expand_changes(
        MappingProxyType({"a": OrderedDict(b=1), "c": MappingProxyType({"d": 2})})
    )

    assert body == {"a": {"b": 1}, "c": {"d": 2}}
    assert type(body) is dict
    assert type(body["a"]) is dict


@pytest.mark.parametrize(
    "changes", [None, "a", b"a", ["a"], [("a", 1)], ("a", 1), {"a"}, 1, True, 1.5]
)
def test_what_is_no_mapping_is_refused(changes: object) -> None:
    with pytest.raises(ValueError, match="changes must be a mapping, not"):
        _expand_changes(changes)  # type: ignore[arg-type]


def test_an_empty_mapping_is_refused() -> None:
    with pytest.raises(ValueError, match="changes must hold at least one setting"):
        _expand_changes({})


def test_an_empty_nested_mapping_is_refused() -> None:
    with pytest.raises(ValueError, match="weekdayBar: a nested mapping"):
        _expand_changes({"weekdayBar": {}})


def test_an_empty_mapping_beside_other_changes_is_refused() -> None:
    with pytest.raises(ValueError, match=r"a\.b: a nested mapping"):
        _expand_changes({"time24h": True, "a": {"b": {}}})


@pytest.mark.parametrize("key", [None, 1, 1.5, b"a", ("a",), True])
def test_a_key_that_is_not_text_is_refused(key: object) -> None:
    with pytest.raises(ValueError, match="changes: a key must be a non-empty str"):
        _expand_changes({key: 1})  # type: ignore[dict-item]


def test_a_key_that_is_not_text_is_refused_in_a_nested_mapping() -> None:
    with pytest.raises(ValueError, match=r"a\.b: a key must be a non-empty str"):
        _expand_changes({"a": {"b": {1: 1}}})


def test_an_empty_key_is_refused() -> None:
    with pytest.raises(ValueError, match="a key must be a non-empty str"):
        _expand_changes({"": 1})


@pytest.mark.parametrize("key", [".", "a.", ".a", "a..b", "..", "a.b."])
def test_a_key_with_an_empty_part_is_refused(key: str) -> None:
    with pytest.raises(ValueError, match="a key must not have an empty part"):
        _expand_changes({key: 1})


def test_a_key_with_an_empty_part_is_refused_in_a_nested_mapping() -> None:
    with pytest.raises(ValueError, match=r"a\.b\.\.c: a key must not have"):
        _expand_changes({"a": {"b..c": 1}})


@pytest.mark.parametrize(
    ("changes", "path"),
    [
        ({"a.b": 1, "a": {"b": 2}}, "a.b"),
        ({"a": {"b": 1}, "a.b": 2}, "a.b"),
        ({"a": {"b.c": 1}, "a.b": {"c": 2}}, "a.b.c"),
        ({"x": 1, "a.b": 1, "a": {"b": 1}}, "a.b"),
    ],
)
def test_a_path_that_is_given_twice_is_refused(
    changes: dict[str, Any], path: str
) -> None:
    with pytest.raises(ValueError, match=rf"^{re.escape(path)}: given twice$"):
        _expand_changes(changes)


@pytest.mark.parametrize(
    ("changes", "path"),
    [
        ({"a": 1, "a.b": 2}, "a"),
        ({"a.b": 2, "a": 1}, "a"),
        ({"a.b.c": 1, "a.b": 1}, "a.b"),
        ({"a.b": 1, "a.b.c": 1}, "a.b"),
        ({"a": 1, "a.b.c": 1}, "a"),
        ({"a": {"b": 1}, "a.b.c": 1}, "a.b"),
        ({"a.b": 1, "a": {"b": {"c": 1}}}, "a.b"),
    ],
)
def test_a_path_that_is_a_value_and_a_prefix_is_refused(
    changes: dict[str, Any], path: str
) -> None:
    with pytest.raises(ValueError, match=rf"^{re.escape(path)}: is both a value"):
        _expand_changes(changes)


def test_a_conflict_names_the_path() -> None:
    with pytest.raises(ValueError, match=r"^weekdayBar\.show: given twice") as caught:
        _expand_changes({"weekdayBar.show": True, "weekdayBar": {"show": False}})

    assert "True" not in str(caught.value)


def test_different_paths_do_not_conflict() -> None:
    body = _expand_changes({"a.b": 1, "a.c": 2, "d": 3, "a": {"e": 4}})

    assert body == {"a": {"b": 1, "c": 2, "e": 4}, "d": 3}


@pytest.mark.parametrize("value", [True, False, None, 0, 1, 70, 16777215, "x", ""])
def test_plain_values_are_kept(value: object) -> None:
    body = _expand_changes({"a": value})

    assert body == {"a": value}
    assert type(body["a"]) is type(value)


def test_a_bool_is_never_turned_into_a_number() -> None:
    body = _expand_changes({"a": True, "b": 1, "c": False, "d": 0})

    assert [type(value) for value in body.values()] == [bool, int, bool, int]


@pytest.mark.parametrize(
    "text", ["#FF0000", "FF0000", "#F00", "red", "1", "true", "null", "HSV", "0"]
)
def test_a_text_is_never_read_as_something_else(text: str) -> None:
    body = _expand_changes({"a": text})

    assert body == {"a": text}
    assert type(body["a"]) is str


def test_a_color_becomes_a_hex_string() -> None:
    assert _expand_changes({"timeColor": Color(255, 0, 16)}) == {"timeColor": "#FF0010"}


def test_an_hsv_becomes_a_list() -> None:
    assert _expand_changes({"timeColor": Hsv(120, 100, 50)}) == {
        "timeColor": ["HSV", 120, 100, 50]
    }


def test_colors_are_converted_in_nested_mappings() -> None:
    body = _expand_changes({"weekdayBar.activeColor": Color(1, 2, 3)})

    assert body == {"weekdayBar": {"activeColor": "#010203"}}


@pytest.mark.parametrize("value", [[], ["saturday"], ["sunday", "saturday"]])
@pytest.mark.parametrize("kind", [list, tuple])
def test_a_list_of_text_is_sent_as_a_new_list(value: list[str], kind: type) -> None:
    given = kind(value)

    body = _expand_changes({"weekdayBar.weekendDays": given})
    days = body["weekdayBar"]["weekendDays"]  # type: ignore[index]

    assert days == value
    assert type(days) is list
    assert days is not given


def test_days_are_not_checked() -> None:
    assert _expand_changes({"d": ["funday", "SUN"]}) == {"d": ["funday", "SUN"]}


@pytest.mark.parametrize(
    "value",
    [
        [255, 0, 0],
        (255, 0, 0),
        ["HSV", 0, 100, 100],
        ("HSV", 0, 100, 100),
        [1, 2, 3],
        [True, False, True],
    ],
)
def test_a_list_for_a_color_is_refused(value: object) -> None:
    with pytest.raises(
        ValueError, match=r"^a: not a list of day names, and a color needs Color or Hsv"
    ):
        _expand_changes({"a": value})


@pytest.mark.parametrize(
    "value",
    [[1], [None], ["a", 1], [["a"]], [{}], [1, 2], [1, 2, 3, 4, 5], [Color(1, 2, 3)]],
)
def test_a_list_of_other_things_is_refused(value: object) -> None:
    with pytest.raises(ValueError, match="a list must hold only str"):
        _expand_changes({"a": value})


@pytest.mark.parametrize(
    "value", [1.0, 1.5, 0.0, -0.5, 1e30, math.nan, math.inf, -math.inf]
)
def test_a_float_is_refused(value: float) -> None:
    with pytest.raises(ValueError, match=r"^a\.b: a float is not accepted") as caught:
        _expand_changes({"a.b": value})

    assert str(value) not in str(caught.value)


@pytest.mark.parametrize(
    "value",
    [-1, 16777216, 2**31 - 1, 2**31, -(2**31), 2**32, 2**32 + 5, 2**64, -(10**30)],
)
def test_a_number_outside_the_range_of_a_color_is_refused(value: int) -> None:
    with pytest.raises(
        ValueError, match=r"^timeColor: a number must be from 0"
    ) as caught:
        _expand_changes({"timeColor": value})

    assert str(value) not in str(caught.value)


@pytest.mark.parametrize("key", ["timeMode", "timeColor", "weekdayBar.show", "x"])
@pytest.mark.parametrize("value", [-1, 16777216])
def test_the_range_of_a_number_does_not_depend_on_the_key(key: str, value: int) -> None:
    # The type of a setting is not known here, so a number that does not fit a
    # color is refused for a select as well, where the clock refused it with 422.
    with pytest.raises(ValueError, match=r": a number must be from 0 to 16777215"):
        _expand_changes({key: value})


def test_the_message_for_a_number_says_why() -> None:
    with pytest.raises(ValueError, match="silently for color settings") as caught:
        _expand_changes({"timeMode": -1})

    assert "every setting" in str(caught.value)


@pytest.mark.parametrize("value", [0, 1, 16777215])
def test_the_ends_of_the_range_are_kept(value: int) -> None:
    assert _expand_changes({"timeColor": value}) == {"timeColor": value}


@pytest.mark.parametrize(
    "value", [b"x", bytearray(b"x"), {"x"}, frozenset(), object(), 1j, range(1), len]
)
def test_other_values_are_refused(value: object) -> None:
    with pytest.raises(ValueError, match=r"^a: a \w+ cannot be sent"):
        _expand_changes({"a": value})


def test_a_message_never_shows_a_value() -> None:
    values: list[object] = [_SECRET.encode(), {_SECRET}, [_SECRET, 1], 2**40, 1.5]
    for value in values:
        with pytest.raises(ValueError, match=r"^timeColor: ") as caught:
            _expand_changes({"timeColor": value})
        assert _SECRET not in str(caught.value)
        assert str(value) not in str(caught.value)


def test_a_conflicting_value_is_not_shown() -> None:
    with pytest.raises(ValueError, match="given twice") as caught:
        _expand_changes({"a.b": _SECRET, "a": {"b": _SECRET + "2"}})

    assert _SECRET not in str(caught.value)


def test_the_input_is_not_changed() -> None:
    days = ["saturday"]
    changes: dict[str, Any] = {
        "weekdayBar.show": False,
        "weekdayBar": {"activeColor": Color(1, 2, 3), "weekendDays": days},
        "timeColor": None,
    }
    before = copy.deepcopy(changes)

    body = _expand_changes(changes)
    body["weekdayBar"]["weekendDays"].append("sunday")  # type: ignore[index]
    body["weekdayBar"]["show"] = True  # type: ignore[index]

    assert changes == before
    assert days == ["saturday"]


def test_the_input_tuple_is_not_changed() -> None:
    days = ("saturday", "sunday")
    changes = {"d": days}

    _expand_changes(changes)

    assert changes == {"d": ("saturday", "sunday")}
    assert days == ("saturday", "sunday")


def test_a_second_call_gives_a_body_of_its_own() -> None:
    changes = {"a": {"b": 1}}

    first = _expand_changes(changes)
    second = _expand_changes(changes)
    first["a"]["c"] = 2  # type: ignore[index]

    assert second == {"a": {"b": 1}}
    assert first["a"] is not changes["a"]


def test_a_change_made_after_the_call_is_not_seen() -> None:
    changes: dict[str, Any] = {"a": {"b": 1}}

    body = _expand_changes(changes)
    changes["a"]["b"] = 2

    assert body == {"a": {"b": 1}}


def test_no_key_is_checked_against_the_settings() -> None:
    body = _expand_changes(
        {"nope": 1, "weekdayBar.nope": 2, "dateWeekdayBar": {"x": 3}}
    )

    assert body == {"nope": 1, "weekdayBar": {"nope": 2}, "dateWeekdayBar": {"x": 3}}


def test_a_mapping_that_holds_itself_is_refused() -> None:
    changes: dict[str, Any] = {}
    changes["a"] = changes

    with pytest.raises(ValueError, match="nested too deeply or hold themselves"):
        _expand_changes(changes)


def test_a_very_deep_mapping_is_refused() -> None:
    changes: dict[str, Any] = {"a": 1}
    for _ in range(5000):
        changes = {"a": changes}

    with pytest.raises(ValueError, match="nested too deeply"):
        _expand_changes(changes)


def test_a_deep_mapping_that_the_clock_may_take_is_kept() -> None:
    changes: Mapping[str, object] = {"a": 1}
    for _ in range(12):
        changes = {"a": changes}

    body: Any = _expand_changes(changes)

    for _ in range(12):
        body = body["a"]
    assert body == {"a": 1}
