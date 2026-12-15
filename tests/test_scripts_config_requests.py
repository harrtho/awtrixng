"""Tests for the requests that read and change the settings of a script."""

import enum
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
    ScriptConfig,
    ScriptError,
    ScriptResult,
    UnavailableError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.limits import SizeCheck, check_size
from awtrixng._requests.scripts import get_script_config, update_script_config
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_SECRET = "SECRET-VALUE-7731"
_RESERVED = ["active", "next", "previous", "order"]
_CONFIG_ANSWER = (
    b'{"name":"clock","fields":[{"key":"who","type":"text","label":"Name",'
    b'"maxlen":8,"default":"World","value":"Ada"}],"warnings":[]}'
)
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
    arguments = request_arguments(_config(), update_script_config("clock", changes))
    content = arguments["content"]
    assert isinstance(content, bytes)
    return content


def _error(code: str, message: str = "reason", field: str | None = None) -> bytes:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return json.dumps({"error": error}).encode()


# Reading.


def test_the_read_is_a_get_without_a_body() -> None:
    operation = get_script_config("clock")

    assert operation.method == "GET"
    assert operation.path == "/api/v1/apps/clock/config"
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


def test_the_answer_is_a_script_config() -> None:
    config = read_answer(get_script_config("clock"), 200, {}, _CONFIG_ANSWER)

    assert isinstance(config, ScriptConfig)
    assert config.name == "clock"
    assert config.field("who").value == "Ada"
    assert config.warnings == []


def test_a_script_without_settings_is_an_empty_list() -> None:
    answer = b'{"name":"clock","fields":[],"warnings":[]}'

    assert read_answer(get_script_config("clock"), 200, {}, answer).fields == []


@pytest.mark.parametrize("content", [b"", b"[]", b"null", b"{}", b'{"name":1}', b"x"])
def test_an_answer_that_is_no_config_is_invalid(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(get_script_config("clock"), 200, {}, content)


@pytest.mark.parametrize("name", _RESERVED)
def test_a_reserved_name_is_refused_for_both(name: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        get_script_config(name)
    with pytest.raises(ValueError, match="reserved"):
        update_script_config(name, {"a": 1})


@pytest.mark.parametrize("name", _BAD_NAMES)
def test_a_name_that_is_refused_is_never_sent(name: Any) -> None:
    with pytest.raises(ValueError, match=r"."):
        get_script_config(name)
    with pytest.raises(ValueError, match=r"."):
        update_script_config(name, {"a": 1})


@pytest.mark.parametrize("name", ["a", "A", "_", "-", "a" * 32, "Time", "a-b_9"])
def test_a_name_of_the_rule_is_taken(name: str) -> None:
    assert get_script_config(name).path == f"/api/v1/apps/{name}/config"
    assert update_script_config(name, {"a": 1}).path == f"/api/v1/apps/{name}/config"


def test_no_message_holds_a_name_that_is_not_taken() -> None:
    for name in (_SECRET + "/x", _SECRET + "\ud800", None):
        with pytest.raises(ValueError, match=r".") as read:
            get_script_config(name)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match=r".") as write:
            update_script_config(name, {"a": 1})  # type: ignore[arg-type]
        assert _SECRET not in str(read.value)
        assert _SECRET not in str(write.value)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (409, "scriptsOnHost", ConflictError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
        (500, "internalError", ApiError),
    ],
)
def test_an_error_answer_of_the_read_raises_its_exception(
    status: int, code: str, expected: type[ApiError]
) -> None:
    with pytest.raises(expected) as raised:
        read_answer(get_script_config("clock"), status, {}, _error(code))

    assert type(raised.value) is expected
    assert raised.value.status == status
    assert raised.value.code == code


# Writing.


def test_the_change_is_a_patch_with_a_json_body() -> None:
    operation = update_script_config("clock", {"who": "Ada"})

    assert operation.method == "PATCH"
    assert operation.path == "/api/v1/apps/clock/config"
    assert dict(operation.query) == {}
    assert operation.content is None
    assert operation.files == ()
    assert operation.json_body == {"who": "Ada"}
    assert operation.requires is None
    assert operation.timeout is None
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False


def test_the_body_and_the_type_are_exactly_these() -> None:
    arguments = request_arguments(
        _config(), update_script_config("clock", {"who": "Ada", "on": False})
    )

    assert arguments["method"] == "PATCH"
    assert arguments["content"] == b'{"who":"Ada","on":false}'
    assert arguments["headers"] == {"Content-Type": "application/json"}
    assert arguments["params"] is None


def test_the_keys_are_sent_in_the_order_of_the_mapping() -> None:
    changes = OrderedDict([("b", 1), ("a", 2), ("_c", 3)])

    assert _body(changes) == b'{"b":1,"a":2,"_c":3}'


def test_text_that_is_not_ascii_is_not_escaped() -> None:
    body = _body({"who": "grüße € \U0001f600"})

    assert body == '{"who":"grüße € \U0001f600"}'.encode()
    assert b"\\u" not in body


@pytest.mark.parametrize(
    "text",
    ["", "  ", 'quote " and backslash \\ and / slash', "a\nb\r\n", "nul\x00here"],
)
def test_a_text_is_sent_unchanged(text: str) -> None:
    assert json.loads(_body({"who": text})) == {"who": text}


def test_a_whole_number_a_float_and_a_bool_are_sent_as_they_are() -> None:
    body = _body({"a": 7, "b": -3, "c": 7.5, "d": 3.0, "e": True, "f": False, "g": 0})

    assert body == b'{"a":7,"b":-3,"c":7.5,"d":3.0,"e":true,"f":false,"g":0}'


def test_a_bool_stays_a_bool_and_is_no_number() -> None:
    assert _body({"on": True}) == b'{"on":true}'
    assert _body({"n": 1}) == b'{"n":1}'


@pytest.mark.parametrize(
    "number", [2**53 - 1, 2**53, -(2**53), 10**15, 10**30, -(10**30), 2**64, 0]
)
def test_a_whole_number_is_taken_whatever_its_size(number: int) -> None:
    assert json.loads(_body({"n": number})) == {"n": number}


def test_a_whole_number_of_a_subclass_is_sent_as_a_number() -> None:
    class Mode(enum.IntEnum):
        WEEK = 2

    assert _body({"n": Mode.WEEK}) == b'{"n":2}'


def test_a_whole_number_that_python_cannot_write_is_refused_with_its_key() -> None:
    number = 10**5000 + 123456

    with pytest.raises(ValueError, match="n: a whole number is too large") as raised:
        update_script_config("clock", {"n": number})

    assert "123456" not in str(raised.value)


@pytest.mark.parametrize("number", [1e300, -1e300, 1e-300, 0.1])
def test_a_finite_float_is_taken(number: float) -> None:
    assert json.loads(_body({"n": number})) == {"n": number}


@pytest.mark.parametrize("number", [math.nan, math.inf, -math.inf])
def test_a_float_that_is_not_finite_is_refused(number: float) -> None:
    with pytest.raises(ValueError, match="n: a float must be finite"):
        update_script_config("clock", {"n": number})


def test_a_color_is_sent_as_text_and_an_hsv_as_a_list() -> None:
    body = _body({"tint": Color(255, 136, 0), "glow": Hsv(120, 100, 50)})

    assert body == b'{"tint":"#FF8800","glow":["HSV",120,100,50]}'


def test_a_hex_text_is_sent_unchanged() -> None:
    changes = {"a": "#00FF00", "b": "#00ff00", "c": "#0F0", "d": "not a color"}

    assert json.loads(_body(changes)) == changes


def test_the_body_is_given_as_json_and_not_as_raw_content() -> None:
    operation = update_script_config("clock", {"who": "x"})

    assert operation.json_body is not UNSET
    assert operation.content is None


def test_the_limit_of_the_body_is_that_of_the_platform() -> None:
    operation = update_script_config("clock", {"who": "x" * 300})
    arguments = request_arguments(_config(), operation)

    assert operation.body_limit is BodyLimit.PLATFORM
    assert arguments["content"] is not None
    assert check_size(operation.body_limit, len(arguments["content"])) is SizeCheck.SEND
    assert check_size(operation.body_limit, 3 * 1024 * 1024) is SizeCheck.ASK_PLATFORM


def test_a_later_change_of_the_mapping_is_not_seen() -> None:
    changes: dict[str, object] = {"who": "Ada"}
    operation = update_script_config("clock", changes)

    changes["who"] = "Bob"
    changes["extra"] = 1

    assert operation.json_body == {"who": "Ada"}


def test_the_mapping_is_not_changed() -> None:
    changes: dict[str, object] = {"tint": Color(1, 2, 3), "who": "Ada"}

    update_script_config("clock", changes)

    assert changes == {"tint": Color(1, 2, 3), "who": "Ada"}


def test_an_empty_mapping_is_refused_because_it_restarts_the_script() -> None:
    with pytest.raises(ValueError, match="at least one setting") as raised:
        update_script_config("clock", {})

    assert "restarts" in str(raised.value)


@pytest.mark.parametrize("changes", [None, [], [("a", 1)], "a", b"{}", 1, {1, 2}])
def test_changes_that_are_no_mapping_are_refused(changes: Any) -> None:
    with pytest.raises(ValueError, match="changes must be a mapping"):
        update_script_config("clock", changes)


@pytest.mark.parametrize("key", ["a", "A", "_", "_a1", "a" * 24, "Z9_z"])
def test_a_key_of_the_rule_is_taken(key: str) -> None:
    assert json.loads(_body({key: 1})) == {key: 1}


@pytest.mark.parametrize(
    "key",
    ["", "1a", "a b", "a.b", "a-b", "ä", "a" * 25, "a\n", "who ", "a/b", "a\ud800"],
)
def test_a_key_that_does_not_match_is_refused(key: str) -> None:
    with pytest.raises(ValueError, match="the key of a setting must match"):
        update_script_config("clock", {key: 1})


@pytest.mark.parametrize("key", [1, None, b"a", 1.5, ("a",), True])
def test_a_key_that_is_no_text_is_refused(key: Any) -> None:
    with pytest.raises(ValueError, match="the key of a setting must be a str"):
        update_script_config("clock", {key: 1})


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        ["a"],
        (1, 2, 3),
        {},
        {"a": 1},
        b"a",
        bytearray(b"a"),
        object(),
        {1},
        1 + 2j,
    ],
)
def test_a_value_of_another_type_is_refused(value: Any) -> None:
    with pytest.raises(ValueError, match=r"who: a .* cannot be sent"):
        update_script_config("clock", {"who": value})


@pytest.mark.parametrize("text", ["a\ud800", "\udfff", _SECRET + "\ud800" + _SECRET])
def test_a_lone_surrogate_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="who: the text is not valid text") as raised:
        update_script_config("clock", {"who": text})

    assert _SECRET not in str(raised.value)
    assert _SECRET not in repr(raised.value)


@pytest.mark.parametrize(
    "changes",
    [
        {"who": None},
        {"who": [_SECRET]},
        {"who": {_SECRET: 1}},
        {"who": _SECRET + "\ud800"},
        {"who": 10**5000 + 123456},
        {"who": math.nan},
        {"who": b"SECRET-VALUE-7731"},
    ],
)
def test_no_message_holds_a_value(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r".") as raised:
        update_script_config("clock", changes)

    assert _SECRET not in str(raised.value)
    assert "123456" not in str(raised.value)
    assert "who" in str(raised.value)


def test_no_message_holds_a_key_that_is_refused() -> None:
    for key in (_SECRET, _SECRET + "\ud800", _SECRET.lower() + "!"):
        with pytest.raises(ValueError, match=r".") as raised:
            update_script_config("clock", {key: 1})
        assert _SECRET not in str(raised.value)
        assert _SECRET.lower() not in str(raised.value)


def test_the_message_names_the_key_of_the_value_that_is_refused() -> None:
    with pytest.raises(ValueError, match="mode: a NoneType cannot be sent"):
        update_script_config("clock", {"who": "x", "mode": None})


def test_the_name_is_checked_before_the_changes() -> None:
    with pytest.raises(ValueError, match="reserved"):
        update_script_config("order", {})
    with pytest.raises(ValueError, match="a name must be a str"):
        update_script_config(None, {"a b": None})  # type: ignore[arg-type]


def test_any_mapping_is_taken() -> None:
    assert _body(MappingProxyType({"a": 1})) == b'{"a":1}'


# The answer of the change.


def test_the_answer_is_a_script_result() -> None:
    result = read_answer(
        update_script_config("clock", {"who": "x"}), 200, {}, _OK_ANSWER
    )

    assert isinstance(result, ScriptResult)
    assert result.ok is True
    assert result.name == "clock"
    assert result.error is None
    result.raise_for_error()


def test_a_restarted_script_that_failed_is_a_result_with_its_error() -> None:
    answer = (
        b'{"ok":true,"name":"clock","error":{"message":"attribute_error: '
        b'\'nil\' value has no method \'foo\'","line":11,"hook":"setup"}}'
    )

    result = read_answer(update_script_config("clock", {"who": "x"}), 200, {}, answer)

    assert result.error is not None
    assert (result.error.line, result.error.hook) == (11, "setup")
    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()
    assert raised.value.hook == "setup"


@pytest.mark.parametrize("content", [b"", b"[]", b"null", b"{}", b'{"ok":true}', b"x"])
def test_an_answer_that_is_no_result_is_invalid(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(update_script_config("clock", {"who": "x"}), 200, {}, content)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (409, "scriptsOnHost", ConflictError),
        (422, "validationFailed", InvalidValueError),
        (500, "internalError", ApiError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
def test_an_error_answer_raises_its_exception(
    status: int, code: str, expected: type[ApiError]
) -> None:
    operation = update_script_config("clock", {"who": "x"})

    with pytest.raises(expected) as raised:
        read_answer(operation, status, {}, _error(code))

    assert type(raised.value) is expected
    assert raised.value.status == status
    assert raised.value.code == code


@pytest.mark.parametrize(
    ("message", "field"),
    [
        ("who: expected a string", "who"),
        ("mode: not an option", "mode"),
        ("who: longer than 8 characters", "who"),
        ("tint: expected a color", "tint"),
        ("unknown setting", "nokey"),
        ("no settings", None),
        ("body required", None),
    ],
)
def test_a_refused_change_is_an_invalid_value_with_the_field(
    message: str, field: str | None
) -> None:
    operation = update_script_config("clock", {"who": "x"})

    with pytest.raises(InvalidValueError) as raised:
        read_answer(operation, 422, {}, _error("validationFailed", message, field))

    assert raised.value.message == message
    assert raised.value.field == field


def test_the_message_of_an_error_never_holds_a_sent_value() -> None:
    operation = update_script_config("clock", {"who": _SECRET})

    with pytest.raises(NotFoundError) as raised:
        read_answer(operation, 404, {}, _error("notFound", "no such script", "name"))

    assert _SECRET not in str(raised.value)
    assert _SECRET not in repr(raised.value)
