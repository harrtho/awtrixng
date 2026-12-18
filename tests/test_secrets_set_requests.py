"""Tests for the request that saves API keys."""

import json
from collections import OrderedDict
from collections.abc import Mapping
from typing import Any

import pytest
from pydantic import SecretStr

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    WebUiRoutesDisabledError,
)
from awtrixng._requests.base import Operation, read_answer
from awtrixng._requests.secrets import set_secrets
from awtrixng._transport import client_config, request_arguments

_MARK = "MARKER-5513-sk"
_PATH = "/api/v1/secrets/script-a"
_MASK = "**********"


def _config(*, allow: bool = True, host: str = "clock.invalid") -> Any:
    return client_config(
        host,
        port=None,
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=allow,
    )


def _content(operation: Operation[None]) -> bytes:
    content = request_arguments(_config(), operation)["content"]
    assert content is not None
    return content


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_change_is_a_put_with_the_marker_and_a_limit() -> None:
    operation = set_secrets("script-a", {"api_key": "v"})

    assert operation.method == "PUT"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.web_ui_header == "X-Awtrix-Secret"
    assert operation.body_limit == 16384
    assert operation.drops_capabilities is False
    assert operation.success == {200}


def test_the_change_needs_the_flag_secret_and_tc002_or_linux() -> None:
    requirement = set_secrets("script-a", {"api_key": "v"}).requires

    assert requirement is not None
    assert requirement.feature == "the API keys"
    assert requirement.flags == {"secret"}
    assert requirement.platforms == frozenset({"tc002", "linux"})


@pytest.mark.parametrize(
    ("values", "body"),
    [
        ({"api_key": "v"}, b'{"api_key":"v"}'),
        ({"b": "1", "a": "2"}, b'{"b":"1","a":"2"}'),
        ({"a": SecretStr("s")}, b'{"a":"s"}'),
        ({"a": "", "b": SecretStr("")}, b'{"a":"","b":""}'),
        ({"a": "ä€ 中"}, '{"a":"ä€ 中"}'.encode()),
        ({"a": 'x"y\\z'}, b'{"a":"x\\"y\\\\z"}'),
        ({"a": " lead and trail "}, b'{"a":" lead and trail "}'),
        ({"_K9": "v", "k" * 24: "w"}, ('{"_K9":"v","' + "k" * 24 + '":"w"}').encode()),
        (OrderedDict([("z", "1"), ("a", "2")]), b'{"z":"1","a":"2"}'),
    ],
)
def test_the_body_is_the_compact_json_object_in_the_order_of_the_mapping(
    values: Mapping[str, Any], body: bytes
) -> None:
    operation = set_secrets("script-a", values)

    assert _content(operation) == body
    assert operation.json_body == json.loads(body)


def test_the_headers_are_the_marker_and_the_origin_of_the_clock() -> None:
    arguments = request_arguments(_config(), set_secrets("script-a", {"a": "v"}))

    assert arguments["headers"] == {
        "X-Awtrix-Secret": "1",
        "Origin": "http://clock.invalid",
        "Content-Type": "application/json",
    }
    assert arguments["method"] == "PUT"
    assert arguments["params"] is None


def test_a_client_without_the_option_cannot_build_the_request() -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        request_arguments(_config(allow=False), set_secrets("script-a", {"a": "v"}))


def test_the_arguments_can_be_given_by_name() -> None:
    operation = set_secrets(name="script-a", values={"a": "v"})

    assert _content(operation) == b'{"a":"v"}'


def test_the_body_is_built_once_and_a_later_change_is_not_seen() -> None:
    values = {"a": "1"}
    operation = set_secrets("script-a", values)

    values["a"] = "2"
    values["b"] = "3"

    assert _content(operation) == b'{"a":"1"}'
    assert operation.json_body == {"a": "1"}


@pytest.mark.parametrize(
    "name", ["", "a/b", "..", "a.b", "a" * 33, "active", "order", None, 5]
)
def test_a_name_that_is_refused_raises_value_error(name: Any) -> None:
    with pytest.raises(ValueError, match="name"):
        set_secrets(name, {"a": "v"})


@pytest.mark.parametrize("values", [None, [("a", "v")], "a", 5, ["a"], {"a"}, b"a"])
def test_values_that_are_no_mapping_are_refused(values: Any) -> None:
    with pytest.raises(ValueError, match="values must be a mapping"):
        set_secrets("script-a", values)


def test_an_empty_mapping_is_refused() -> None:
    with pytest.raises(ValueError, match="values must not be empty"):
        set_secrets("script-a", {})


@pytest.mark.parametrize(
    "key",
    [
        "",
        "1a",
        "a" * 25,
        "a.b",
        "a/b",
        "a-b",
        "a b",
        "ä",
        "\u0661",
        "a\u0661",
        "a\n",
        f"{_MARK}/x",
        "..",
        5,
    ],
)
def test_a_key_that_is_refused_raises_value_error_and_shows_no_key(key: Any) -> None:
    with pytest.raises(ValueError, match="key") as caught:
        set_secrets("script-a", {key: "v"})

    assert type(caught.value) is ValueError
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


@pytest.mark.parametrize("value", [5, 1.5, b"x", ["x"], {"x": 1}, True, None, object()])
def test_a_value_that_is_no_text_is_refused(value: Any) -> None:
    with pytest.raises(ValueError, match="a str or a SecretStr") as caught:
        set_secrets("script-a", {"a": value})

    assert caught.value.__cause__ is None


@pytest.mark.parametrize("value", ["\ud800", f"{_MARK}\udfff", "a\ud83d"])
def test_a_text_with_a_lone_surrogate_is_refused_without_showing_it(
    value: str,
) -> None:
    for values in ({"a": value}, {"a": SecretStr(value)}):
        with pytest.raises(ValueError, match="UTF-8") as caught:
            set_secrets("script-a", values)

        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)
        assert caught.value.__cause__ is None
        assert caught.value.__context__ is None


def test_a_value_of_512_bytes_is_taken_and_one_of_513_is_refused() -> None:
    for text in ("a" * 512, "ä" * 256, "€" * 170 + "ab"):
        assert len(text.encode()) <= 512
        set_secrets("script-a", {"a": text})
        set_secrets("script-a", {"a": SecretStr(text)})
    for text in ("a" * 513, "ä" * 257, "€" * 171, "😀" * 129):
        assert len(text.encode()) > 512
        for value in (text, SecretStr(text)):
            with pytest.raises(ValueError, match="at most 512 bytes"):
                set_secrets("script-a", {"a": value})


@pytest.mark.parametrize(
    "text", ["a\tb", "a\nb", "a\rb", "a\x00b", "a\x1fb", "a\x7fb", "\x7f", f"{_MARK}\n"]
)
def test_a_control_character_in_a_value_is_refused(text: str) -> None:
    for value in (text, SecretStr(text)):
        with pytest.raises(ValueError, match="control character") as caught:
            set_secrets("script-a", {"a": value})

        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)


@pytest.mark.parametrize("text", [" ", "a b", "~", "\x80", "\u0085", "\u00a0"])
def test_a_character_that_the_rule_does_not_name_is_taken(text: str) -> None:
    assert _content(set_secrets("script-a", {"a": text}))


def test_the_mask_of_a_secret_is_refused_as_a_value() -> None:
    for value in (_MASK, SecretStr(_MASK)):
        with pytest.raises(ValueError, match="mask") as caught:
            set_secrets("script-a", {"a": value})

        assert caught.value.__cause__ is None


def test_an_empty_text_and_an_empty_secret_erase_the_key() -> None:
    for value in ("", SecretStr("")):
        assert _content(set_secrets("script-a", {"a": value})) == b'{"a":""}'


def test_the_messages_of_the_refusals_never_show_a_value() -> None:
    cases: list[Any] = [
        {"a": [_MARK]},
        {"a": _MARK * 400},
        {"a": f"{_MARK}\t"},
        {"a": SecretStr(_MARK * 400)},
        {"a": 1, _MARK: _MARK},
        {_MARK: _MARK},
        {f"{_MARK}!": "v"},
        {"a": _MARK, "b": 5},
        {"a": "ok", "b": f"{_MARK}\x7f"},
    ]
    for case in cases:
        with pytest.raises(ValueError) as caught:
            set_secrets("script-a", case)

        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)
        assert caught.value.__cause__ is None


def test_the_values_are_in_the_body_and_nowhere_else() -> None:
    secret = SecretStr(f"{_MARK}-s")
    operation = set_secrets("script-a", {"a": secret, "b": f"{_MARK}-p"})
    arguments = request_arguments(_config(), operation)

    assert f"{_MARK}-s".encode() in _content(operation)
    assert f"{_MARK}-p".encode() in _content(operation)
    shown = [
        repr(operation),
        str(operation),
        repr(secret),
        repr(arguments["headers"]),
        repr(arguments["params"]),
    ]
    assert not any(_MARK in text for text in shown)


def test_the_values_are_not_in_the_error_of_an_answer() -> None:
    operation = set_secrets("script-a", {"a": f"{_MARK}-s"})

    with pytest.raises(InvalidResponseError) as caught:
        read_answer(operation, 200, {}, b"not json")

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_a_body_that_is_larger_than_the_limit_is_built_and_left_to_the_check() -> None:
    values = {f"k{index}": "v" * 512 for index in range(40)}
    operation = set_secrets("script-a", values)

    assert len(_content(operation)) > 16384
    assert operation.body_limit == 16384


@pytest.mark.parametrize(
    "content", [b'{"ok":true}', b'{"ok": true}', b'{"ok":true,"x":1}']
)
def test_an_answer_with_ok_is_nothing(content: bytes) -> None:
    assert read_answer(set_secrets("script-a", {"a": "v"}), 200, {}, content) is None


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b"{}",
        b'{"ok":false}',
        b'{"ok":1}',
        b"not json",
        b"<html>" + _MARK.encode() + b"</html>",
    ],
)
def test_an_answer_without_ok_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(set_secrets("script-a", {"a": "v"}), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "message", "error"),
    [
        (400, "invalidJson", "invalid JSON", BadRequestError),
        (401, "unauthorized", "reason", AuthenticationError),
        (403, "forbiddenOrigin", "only from this device's web page", ForbiddenError),
        (404, "notFound", "no @secret line", NotFoundError),
        (404, "notFound", "unknown route", NotFoundError),
        (405, "methodNotAllowed", "allowed: GET", ApiError),
        (422, "validationFailed", "unknown key", InvalidValueError),
        (422, "validationFailed", "values must be strings", InvalidValueError),
        (422, "validationFailed", "value too long", InvalidValueError),
        (422, "validationFailed", "invalid value", InvalidValueError),
        (422, "validationFailed", "storage failed", InvalidValueError),
        (422, "validationFailed", "@secret: bad key", InvalidValueError),
        (500, "internalError", "reason", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, message: str, error: type[ApiError]
) -> None:
    operation = set_secrets("script-a", {"a": f"{_MARK}-s"})

    with pytest.raises(error) as caught:
        read_answer(operation, status, {}, _error(code, message))

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
    assert _MARK not in str(caught.value)


def test_a_422_that_is_not_saved_is_an_invalid_value_and_not_a_507() -> None:
    with pytest.raises(InvalidValueError) as caught:
        read_answer(
            set_secrets("script-a", {"a": "v"}),
            422,
            {},
            _error("validationFailed", "storage failed"),
        )

    assert caught.value.status == 422
