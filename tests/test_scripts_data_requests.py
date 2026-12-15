"""Tests for the requests that read and change the data of a script and read what
scripts share.
"""

import json
import math
from collections import OrderedDict
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    Color,
    ConflictError,
    ForbiddenError,
    Hsv,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    PayloadTooLargeError,
    ScriptError,
    ScriptResult,
    SharedValue,
    UnavailableError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.limits import SizeCheck, check_size
from awtrixng._requests.scripts import (
    get_script_data,
    get_shared_values,
    update_script_data,
)
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_SECRET = "SECRET-VALUE-7731"
_RESERVED = ["active", "next", "previous", "order"]
_OK_ANSWER = b'{"ok":true,"name":"clock","error":null}'
_BAD_NAMES = [
    "",
    ".",
    "..",
    "a/b",
    "a b",
    "a.b",
    "ä",
    "a" * 33,
    "a\n",
    "a\ud800",
    None,
    1,
    b"a",
]


def _config() -> Any:
    return client_config(
        "clock.invalid",
        port=None,
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=False,
    )


def _body(changes: Mapping[str, object]) -> bytes:
    arguments = request_arguments(_config(), update_script_data("clock", changes))
    content = arguments["content"]
    assert isinstance(content, bytes)
    return content


def _error(code: str, message: str = "reason", field: str | None = None) -> bytes:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return json.dumps({"error": error}).encode()


def _nested(depth: int, inner: object = 1) -> object:
    value = inner
    for _ in range(depth):
        value = [value]
    return value


# Reading the data.


def test_the_read_is_a_get_without_a_body() -> None:
    operation = get_script_data("clock")

    assert operation.method == "GET"
    assert operation.path == "/api/v1/apps/clock/data"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.requires is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "GET"
    assert arguments["content"] is None
    assert arguments["params"] is None


def test_the_answer_is_a_plain_dict_with_the_types_of_json() -> None:
    answer = (
        b'{"unl":7,"best":[12,40,9,0],"on":true,"gone":null,"txt":"x",'
        b'"f":1.5,"nest":{"a":[1,{"z":2.5}]}}'
    )

    data = read_answer(get_script_data("clock"), 200, {}, answer)

    assert type(data) is dict
    assert data == {
        "unl": 7,
        "best": [12, 40, 9, 0],
        "on": True,
        "gone": None,
        "txt": "x",
        "f": 1.5,
        "nest": {"a": [1, {"z": 2.5}]},
    }
    assert type(data["unl"]) is int
    assert type(data["on"]) is bool
    assert type(data["f"]) is float


def test_the_order_of_the_keys_is_that_of_the_answer() -> None:
    data = read_answer(get_script_data("clock"), 200, {}, b'{"b":1,"a":2,"c":3}')

    assert list(data) == ["b", "a", "c"]


def test_nothing_stored_is_an_empty_dict() -> None:
    assert read_answer(get_script_data("clock"), 200, {}, b"{}") == {}


@pytest.mark.parametrize(
    "content", [b"", b"[]", b"null", b"7", b'"x"', b"x", b'{"a":', b"[1]", b"\xff"]
)
def test_an_answer_that_is_no_object_is_invalid(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(get_script_data("clock"), 200, {}, content)


def test_a_key_that_is_empty_or_unusual_is_kept() -> None:
    data = read_answer(
        get_script_data("clock"), 200, {}, '{"":1,"a b":2,"a.b":3,"ü😀":4}'.encode()
    )

    assert data == {"": 1, "a b": 2, "a.b": 3, "ü😀": 4}


@pytest.mark.parametrize("name", _RESERVED)
def test_a_reserved_name_is_refused_for_both(name: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        get_script_data(name)
    with pytest.raises(ValueError, match="reserved"):
        update_script_data(name, {"a": 1})


@pytest.mark.parametrize("name", _BAD_NAMES)
def test_a_name_that_is_refused_is_never_sent(name: Any) -> None:
    with pytest.raises(ValueError, match=r"."):
        get_script_data(name)
    with pytest.raises(ValueError, match=r"."):
        update_script_data(name, {"a": 1})


@pytest.mark.parametrize(
    "name", ["a", "A", "_", "-", "a" * 32, "Time", "a-b_9", "data", "builtin"]
)
def test_a_name_of_the_rule_is_taken(name: str) -> None:
    assert get_script_data(name).path == f"/api/v1/apps/{name}/data"
    assert update_script_data(name, {"a": 1}).path == f"/api/v1/apps/{name}/data"


def test_no_message_holds_a_name_that_is_not_taken() -> None:
    for name in (_SECRET + "/x", _SECRET + "\ud800", None):
        with pytest.raises(ValueError, match=r".") as read:
            get_script_data(name)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match=r".") as write:
            update_script_data(name, {"a": 1})  # type: ignore[arg-type]
        assert _SECRET not in str(read.value)
        assert _SECRET not in str(write.value)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
        (500, "internalError", ApiError),
    ],
)
def test_an_error_answer_of_the_read_raises_its_exception(
    status: int, code: str, expected: type[ApiError]
) -> None:
    with pytest.raises(expected) as raised:
        read_answer(get_script_data("clock"), status, {}, _error(code))

    assert type(raised.value) is expected
    assert raised.value.status == status
    assert raised.value.code == code


# Changing the data.


def test_the_change_is_a_patch_with_a_json_body() -> None:
    operation = update_script_data("clock", {"unl": 7})

    assert operation.method == "PATCH"
    assert operation.path == "/api/v1/apps/clock/data"
    assert dict(operation.query) == {}
    assert operation.content is None
    assert operation.files == ()
    assert operation.json_body == {"unl": 7}
    assert operation.requires is None
    assert operation.timeout is None
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False
    assert operation.body_limit is BodyLimit.PLATFORM


def test_the_body_and_the_type_are_exactly_these() -> None:
    arguments = request_arguments(
        _config(), update_script_data("clock", {"unl": 7, "best": [12, 40, 9, 0]})
    )

    assert arguments["method"] == "PATCH"
    assert arguments["content"] == b'{"unl":7,"best":[12,40,9,0]}'
    assert arguments["headers"] == {"Content-Type": "application/json"}
    assert arguments["params"] is None


def test_none_removes_a_key_and_is_sent_as_null() -> None:
    assert _body({"gone": None, "kept": 1}) == b'{"gone":null,"kept":1}'


def test_the_keys_are_sent_in_the_order_of_the_mapping() -> None:
    assert _body(OrderedDict([("b", 1), ("a", 2), ("_c", 3)])) == (
        b'{"b":1,"a":2,"_c":3}'
    )


def test_text_that_is_not_ascii_is_not_escaped() -> None:
    body = _body({"who": "grüße € \U0001f600", "ü😀": 1})

    assert body == '{"who":"grüße € \U0001f600","ü😀":1}'.encode()
    assert b"\\u" not in body


@pytest.mark.parametrize(
    "text",
    ["", "  ", 'quote " and backslash \\ and / slash', "a\nb\r\n", "x" * 100_000],
)
def test_a_text_is_sent_unchanged(text: str) -> None:
    assert json.loads(_body({"who": text})) == {"who": text}


def test_a_whole_number_a_float_and_a_bool_are_sent_as_they_are() -> None:
    body = _body({"a": 7, "b": -3, "c": 7.5, "d": 3.0, "e": True, "f": False, "g": 0})

    assert body == b'{"a":7,"b":-3,"c":7.5,"d":3.0,"e":true,"f":false,"g":0}'


@pytest.mark.parametrize("number", [2**53 - 1, 2**63 - 1, -(2**63), 2**53, 0])
def test_a_whole_number_of_64_bits_is_taken(number: int) -> None:
    assert json.loads(_body({"n": number})) == {"n": number}


@pytest.mark.parametrize(
    "number",
    [
        pytest.param(2**63, id="2**63"),
        pytest.param(-(2**63) - 1, id="below-int64"),
        pytest.param(2**64, id="2**64"),
        pytest.param(10**30, id="10**30"),
        pytest.param(-(10**30), id="-10**30"),
        pytest.param(10**4000 + 123456, id="4000-digits"),
    ],
)
def test_a_whole_number_beyond_64_bits_is_refused_with_its_key(number: int) -> None:
    with pytest.raises(
        ValueError, match="'n': a whole number must fit in 64 bits"
    ) as e:
        update_script_data("clock", {"n": number})

    assert "123456" not in str(e.value)
    assert str(number)[:20] not in str(e.value)


def test_a_whole_number_of_5000_digits_is_refused_without_showing_it() -> None:
    with pytest.raises(ValueError, match="'n': a whole number must fit") as e:
        update_script_data("clock", {"n": 10**5000 + 123456})

    assert "123456" not in str(e.value)


@pytest.mark.parametrize(
    "number",
    [1e-300, 0.1, -0.0, 3.4028234663852886e38, -3.4028234663852886e38, 1e38],
)
def test_a_finite_float_that_fits_in_32_bits_is_taken(number: float) -> None:
    assert json.loads(_body({"n": number})) == {"n": number}


@pytest.mark.parametrize("number", [3.5e38, -3.5e38, 1e39, 1e300, -1e300])
def test_a_float_beyond_32_bits_is_refused_with_its_key(number: float) -> None:
    with pytest.raises(ValueError, match="'n': a float is too large for the clock"):
        update_script_data("clock", {"n": number})


@pytest.mark.parametrize("number", [math.nan, math.inf, -math.inf])
def test_a_float_that_is_not_finite_is_refused(number: float) -> None:
    with pytest.raises(ValueError, match="'n': a float must be finite"):
        update_script_data("clock", {"n": number})


@pytest.mark.parametrize("value", [[1, 2], [], {}, {"a": {"b": [1, None, "x"]}}])
def test_a_list_and_a_mapping_are_sent_as_json(value: Any) -> None:
    assert json.loads(_body({"v": value})) == {"v": value}


def test_a_none_inside_a_list_or_a_mapping_stays_a_null() -> None:
    assert _body({"v": [None], "w": {"a": None}}) == b'{"v":[null],"w":{"a":null}}'


def test_any_mapping_is_taken_as_a_value_and_as_the_changes() -> None:
    assert _body(MappingProxyType({"a": MappingProxyType({"b": 1})})) == (
        b'{"a":{"b":1}}'
    )


@pytest.mark.parametrize("depth", [1, 5, 14])
def test_a_list_nested_up_to_the_limit_is_taken(depth: int) -> None:
    assert json.loads(_body({"v": _nested(depth)})) == {"v": _nested(depth)}


@pytest.mark.parametrize("depth", [15, 16, 100])
def test_a_list_nested_deeper_is_refused(depth: int) -> None:
    with pytest.raises(ValueError, match="'v': nested deeper than 14 levels"):
        update_script_data("clock", {"v": _nested(depth)})


def test_a_mapping_nested_up_to_the_limit_is_taken_and_deeper_is_refused() -> None:
    def nested(depth: int) -> object:
        value: object = 1
        for _ in range(depth):
            value = {"a": value}
        return value

    assert json.loads(_body({"v": nested(14)})) == {"v": nested(14)}
    with pytest.raises(ValueError, match="nested deeper"):
        update_script_data("clock", {"v": nested(15)})


def test_a_list_that_holds_itself_is_refused_and_does_not_recurse() -> None:
    loop: list[Any] = []
    loop.append(loop)

    with pytest.raises(ValueError, match="'v': nested deeper than 14 levels"):
        update_script_data("clock", {"v": loop})


def test_a_mapping_that_holds_itself_is_refused() -> None:
    loop: dict[str, Any] = {}
    loop["a"] = loop

    with pytest.raises(ValueError, match="nested deeper"):
        update_script_data("clock", {"v": loop})


def test_a_key_inside_a_value_that_is_no_text_is_refused() -> None:
    for key in (1, None, b"a", 1.5, ("a",), True):
        with pytest.raises(
            ValueError, match="'v': a key inside the value must be"
        ) as e:
            update_script_data("clock", {"v": {key: 1}})
        assert "str" in str(e.value)


def test_a_key_inside_a_value_with_a_lone_surrogate_is_refused() -> None:
    with pytest.raises(ValueError, match="a key inside the value is not valid text"):
        update_script_data("clock", {"v": {_SECRET + "\ud800": 1}})


def test_a_value_inside_a_value_is_checked_too() -> None:
    for value in (math.nan, b"x", {1}, "\ud800", 10**5000):
        with pytest.raises(ValueError, match="'v': "):
            update_script_data("clock", {"v": [{"a": [value]}]})


def test_the_body_is_built_at_the_call_so_a_later_change_is_not_seen() -> None:
    inner = [1, 2]
    changes: dict[str, object] = {"v": inner, "w": {"a": [3]}}
    operation = update_script_data("clock", changes)

    inner.append(3)
    changes["extra"] = 1
    changes["w"]["a"].append(4)  # type: ignore[index]

    assert operation.json_body == {"v": [1, 2], "w": {"a": [3]}}


def test_the_mapping_is_not_changed() -> None:
    changes: dict[str, object] = {"v": [None, {"a": 1}], "n": None}

    update_script_data("clock", changes)

    assert changes == {"v": [None, {"a": 1}], "n": None}


def test_the_limit_of_the_body_is_that_of_the_platform() -> None:
    operation = update_script_data("clock", {"who": "x" * 300})
    arguments = request_arguments(_config(), operation)

    assert operation.body_limit is BodyLimit.PLATFORM
    assert arguments["content"] is not None
    assert check_size(operation.body_limit, len(arguments["content"])) is SizeCheck.SEND
    assert check_size(operation.body_limit, 3 * 1024 * 1024) is SizeCheck.ASK_PLATFORM


def test_an_empty_mapping_is_refused_because_it_restarts_the_script() -> None:
    with pytest.raises(ValueError, match="at least one key") as raised:
        update_script_data("clock", {})

    assert "restarts" in str(raised.value)


@pytest.mark.parametrize("changes", [None, [], [("a", 1)], "a", b"{}", 1, {1, 2}])
def test_changes_that_are_no_mapping_are_refused(changes: Any) -> None:
    with pytest.raises(ValueError, match="changes must be a mapping"):
        update_script_data("clock", changes)


@pytest.mark.parametrize(
    "key",
    ["a", "A", "_", "1a", "a b", "a.b", "a-b", "ä", "a" * 1024, "a/b", "a\n", "😀"],
)
def test_a_key_of_any_form_is_taken(key: str) -> None:
    assert json.loads(_body({key: 1})) == {key: 1}


def test_an_empty_key_is_refused() -> None:
    with pytest.raises(ValueError, match="a key must not be empty"):
        update_script_data("clock", {"": 1})


@pytest.mark.parametrize("key", [1, None, b"a", 1.5, ("a",), True])
def test_a_key_that_is_no_text_is_refused(key: Any) -> None:
    with pytest.raises(ValueError, match="a key must be a str"):
        update_script_data("clock", {key: 1})


@pytest.mark.parametrize("key", ["a\ud800", "\udfff", _SECRET + "\ud800"])
def test_a_key_that_cannot_be_written_as_utf8_is_refused(key: str) -> None:
    with pytest.raises(ValueError, match="a key is not valid text") as raised:
        update_script_data("clock", {key: 1})

    assert _SECRET not in str(raised.value)


@pytest.mark.parametrize(
    "value",
    [
        b"a",
        bytearray(b"a"),
        object(),
        {1},
        frozenset({1}),
        (1, 2, 3),
        1 + 2j,
        Color(1, 2, 3),
        Hsv(1, 2, 3),
    ],
)
def test_a_value_of_another_type_is_refused(value: Any) -> None:
    with pytest.raises(ValueError, match=r"'who': a .* cannot be sent"):
        update_script_data("clock", {"who": value})


@pytest.mark.parametrize("text", ["a\ud800", "\udfff", _SECRET + "\ud800" + _SECRET])
def test_a_lone_surrogate_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="'who': the text is not valid text") as raised:
        update_script_data("clock", {"who": text})

    assert _SECRET not in str(raised.value)
    assert _SECRET not in repr(raised.value)


@pytest.mark.parametrize(
    "changes",
    [
        {"who": [_SECRET, b"x"]},
        {"who": {_SECRET: object()}},
        {"who": _SECRET + "\ud800"},
        {"who": 10**5000 + 123456},
        {"who": math.nan},
        {"who": b"SECRET-VALUE-7731"},
        {"who": [_nested(20, _SECRET)]},
    ],
)
def test_no_message_holds_a_value(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r".") as raised:
        update_script_data("clock", changes)

    assert _SECRET not in str(raised.value)
    assert "123456" not in str(raised.value)
    assert "who" in str(raised.value)


def test_a_key_is_named_escaped_and_cut_short() -> None:
    key = "line\nbreak" + "x" * 500

    with pytest.raises(ValueError, match="cannot be sent") as raised:
        update_script_data("clock", {key: object()})

    assert "\n" not in str(raised.value)
    assert "\\n" in str(raised.value)
    assert len(str(raised.value)) < 200


def test_the_message_names_the_key_of_the_value_that_is_refused() -> None:
    with pytest.raises(ValueError, match="'mode': a bytes cannot be sent"):
        update_script_data("clock", {"who": "x", "mode": b"x"})


def test_the_name_is_checked_before_the_changes() -> None:
    with pytest.raises(ValueError, match="reserved"):
        update_script_data("order", {})
    with pytest.raises(ValueError, match="a name must be a str"):
        update_script_data(None, {"a b": b"x"})  # type: ignore[arg-type]


# A value that holds the same value many times.


def test_a_value_that_holds_the_same_list_many_times_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("awtrixng._requests.scripts._MAX_DATA_NODES", 1000)
    value: object = [1]
    for _ in range(10):
        value = [value] * 10

    with pytest.raises(ValueError, match="'v': more than 1000 values"):
        update_script_data("clock", {"v": value})


def test_the_values_of_all_keys_count_together(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("awtrixng._requests.scripts._MAX_DATA_NODES", 10)

    update_script_data("clock", {"a": list(range(5))})
    with pytest.raises(ValueError, match="'b': more than 10 values"):
        update_script_data("clock", {"a": list(range(5)), "b": list(range(5))})


def test_a_value_of_many_different_numbers_is_taken() -> None:
    assert len(json.loads(_body({"v": list(range(100_000))}))["v"]) == 100_000


# A NUL, which made the clock drop all the data of the script.


@pytest.mark.parametrize("text", ["\x00", "a\x00b", _SECRET + "\x00"])
def test_a_text_with_a_nul_is_refused_with_its_key(text: str) -> None:
    with pytest.raises(ValueError, match="'who': a text must not hold a NUL") as e:
        update_script_data("clock", {"who": text})

    assert _SECRET not in str(e.value)


def test_a_nul_in_a_nested_text_is_refused_with_the_top_key() -> None:
    with pytest.raises(ValueError, match="'v': a text must not hold a NUL"):
        update_script_data("clock", {"v": [{"a": ["x\x00"]}]})


@pytest.mark.parametrize("key", ["\x00", "a\x00", _SECRET + "\x00b"])
def test_a_key_with_a_nul_is_refused_without_showing_it(key: str) -> None:
    with pytest.raises(ValueError, match="a key must not hold a NUL") as e:
        update_script_data("clock", {key: 1})

    assert _SECRET not in str(e.value)


def test_a_nested_key_with_a_nul_is_refused() -> None:
    with pytest.raises(ValueError, match="'v': a key inside the value must not hold"):
        update_script_data("clock", {"v": {"a": {_SECRET + "\x00": 1}}})


# The answer of the change.


def test_the_answer_is_a_script_result() -> None:
    result = read_answer(update_script_data("clock", {"who": "x"}), 200, {}, _OK_ANSWER)

    assert isinstance(result, ScriptResult)
    assert result.ok is True
    assert result.name == "clock"
    assert result.error is None
    result.raise_for_error()


def test_a_restarted_script_that_failed_is_a_result_with_its_error() -> None:
    answer = (
        b'{"ok":true,"name":"clock","error":{"message":"attribute_error: '
        b'\'nil\' value has no method \'foo\'","line":12,"hook":"setup"}}'
    )

    result = read_answer(update_script_data("clock", {"who": "x"}), 200, {}, answer)

    assert result.error is not None
    assert (result.error.line, result.error.hook) == (12, "setup")
    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()
    assert raised.value.hook == "setup"


@pytest.mark.parametrize("content", [b"", b"[]", b"null", b"{}", b'{"ok":true}', b"x"])
def test_an_answer_that_is_no_result_is_invalid(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(update_script_data("clock", {"who": "x"}), 200, {}, content)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "scriptsOnHost", ConflictError),
        (413, "payloadTooLarge", PayloadTooLargeError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
def test_an_error_answer_raises_its_exception(
    status: int, code: str, expected: type[ApiError]
) -> None:
    operation = update_script_data("clock", {"who": "x"})

    with pytest.raises(expected) as raised:
        read_answer(operation, status, {}, _error(code))

    assert raised.value.status == status
    assert raised.value.code == code


@pytest.mark.parametrize(
    ("message", "field"),
    [
        ("'who' is a setting; use /config", "who"),
        ("expected an object", None),
        ("body required", None),
    ],
)
def test_a_refused_change_is_an_invalid_value_with_the_field(
    message: str, field: str | None
) -> None:
    operation = update_script_data("clock", {"who": "x"})

    with pytest.raises(InvalidValueError) as raised:
        read_answer(operation, 422, {}, _error("validationFailed", message, field))

    assert raised.value.message == message
    assert raised.value.field == field


def test_the_message_of_an_error_never_holds_a_sent_value() -> None:
    operation = update_script_data("clock", {"who": _SECRET})

    with pytest.raises(NotFoundError) as raised:
        read_answer(operation, 404, {}, _error("notFound", "no such script", "name"))

    assert _SECRET not in str(raised.value)
    assert _SECRET not in repr(raised.value)


# The shared values.

_SHARED_ANSWER = (
    b'[{"owner":"weather","key":"temp","type":"real","value":21.5,"ageMs":3200},'
    b'{"owner":"weather","key":"unit","type":"string","value":"C","ageMs":3200}]'
)


def test_the_read_of_the_shared_values_is_a_get_without_a_body_and_a_query() -> None:
    operation = get_shared_values()

    assert operation.method == "GET"
    assert operation.path == "/api/v1/scripts/shared"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.requires is None
    arguments = request_arguments(_config(), operation)
    assert arguments["content"] is None
    assert arguments["params"] is None


def test_the_answer_is_a_list_of_shared_values_in_the_order_of_the_clock() -> None:
    values = read_answer(get_shared_values(), 200, {}, _SHARED_ANSWER)

    assert [type(value) for value in values] == [SharedValue, SharedValue]
    assert [(v.owner, v.key, v.type, v.value, v.age_ms) for v in values] == [
        ("weather", "temp", "real", 21.5, 3200),
        ("weather", "unit", "string", "C", 3200),
    ]


def test_nothing_shared_is_an_empty_list() -> None:
    assert read_answer(get_shared_values(), 200, {}, b"[]") == []


@pytest.mark.parametrize(
    "content", [b"", b"{}", b"null", b"7", b"x", b'[{"owner":"a"}]', b"[1]"]
)
def test_an_answer_that_is_no_list_of_values_is_invalid(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(get_shared_values(), 200, {}, content)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", AuthenticationError),
        (405, "methodNotAllowed", ApiError),
        (503, "unavailable", UnavailableError),
        (500, "internalError", ApiError),
    ],
)
def test_an_error_answer_of_the_shared_values_raises_its_exception(
    status: int, code: str, expected: type[ApiError]
) -> None:
    with pytest.raises(expected) as raised:
        read_answer(get_shared_values(), status, {}, _error(code))

    assert raised.value.status == status
    assert raised.value.code == code
