"""Tests for the request that saves the client of a sign-in."""

import json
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
from awtrixng._requests.oauth import set_client
from awtrixng._transport import client_config, request_arguments

_MARK = "MARKER-3317-os"
_PATH = "/api/v1/oauth/script-a"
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


def test_the_change_is_a_post_with_the_marker_and_a_limit() -> None:
    operation = set_client("script-a", client_id="id")

    assert operation.method == "POST"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.web_ui_header == "X-Awtrix-OAuth"
    assert operation.body_limit == 8192
    assert operation.drops_capabilities is False
    assert operation.success == {200}


def test_the_change_needs_the_flag_oauth_and_tc002_or_linux() -> None:
    requirement = set_client("script-a", client_id="id").requires

    assert requirement is not None
    assert requirement.feature == "the script sign-ins"
    assert requirement.flags == {"oauth"}
    assert requirement.platforms == frozenset({"tc002", "linux"})


@pytest.mark.parametrize(
    ("arguments", "body"),
    [
        ({"client_id": "id"}, b'{"clientId":"id"}'),
        ({"client_secret": "s"}, b'{"clientSecret":"s"}'),
        ({"clear_secret": True}, b'{"clearSecret":true}'),
        (
            {"client_id": "id", "client_secret": "s"},
            b'{"clientId":"id","clientSecret":"s"}',
        ),
        (
            {"client_id": "id", "clear_secret": True},
            b'{"clientId":"id","clearSecret":true}',
        ),
        ({"client_secret": SecretStr("s")}, b'{"clientSecret":"s"}'),
        (
            {"client_id": "id", "client_secret": None, "clear_secret": None},
            b'{"clientId":"id"}',
        ),
        ({"client_id": "ä€"}, '{"clientId":"ä€"}'.encode()),
        ({"client_id": 'a"b\\c'}, b'{"clientId":"a\\"b\\\\c"}'),
    ],
)
def test_the_body_holds_exactly_the_fields_that_are_given_in_this_order(
    arguments: dict[str, Any], body: bytes
) -> None:
    operation = set_client("script-a", **arguments)

    assert _content(operation) == body
    assert operation.json_body == json.loads(body)


def test_the_headers_are_the_marker_and_the_origin_of_the_clock() -> None:
    arguments = request_arguments(_config(), set_client("script-a", client_id="id"))

    assert arguments["headers"] == {
        "X-Awtrix-OAuth": "1",
        "Origin": "http://clock.invalid",
        "Content-Type": "application/json",
    }
    assert arguments["method"] == "POST"
    assert arguments["params"] is None


def test_a_client_without_the_option_cannot_build_the_request() -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        request_arguments(_config(allow=False), set_client("script-a", client_id="i"))


def test_nothing_given_is_refused() -> None:
    for arguments in ({}, {"client_id": None, "client_secret": None}):
        with pytest.raises(ValueError, match="nothing is given"):
            set_client("script-a", **arguments)


def test_the_fields_are_keyword_only() -> None:
    with pytest.raises(TypeError):
        set_client("script-a", "id")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        set_client(client_id="id")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        set_client("script-a", client_id="id", client_token="x")  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "name", ["", "a/b", "..", "a.b", "a" * 33, "active", "order", None, 5]
)
def test_a_name_that_is_refused_raises_value_error(name: Any) -> None:
    with pytest.raises(ValueError, match="name"):
        set_client(name, client_id="id")


def test_an_empty_secret_is_refused_and_the_message_points_to_clear_secret() -> None:
    for secret in ("", SecretStr("")):
        with pytest.raises(ValueError, match="clear_secret=True"):
            set_client("script-a", client_secret=secret)


def test_an_empty_client_id_is_refused() -> None:
    with pytest.raises(ValueError, match="client_id must not be empty"):
        set_client("script-a", client_id="")


@pytest.mark.parametrize("value", [False, 1, 0, "true", [True], object()])
def test_a_clear_secret_that_is_not_true_is_refused(value: Any) -> None:
    with pytest.raises(ValueError, match="clear_secret must be True or None"):
        set_client("script-a", clear_secret=value)


@pytest.mark.parametrize("secret", ["s", SecretStr("s")])
def test_a_secret_together_with_clear_secret_is_refused(secret: Any) -> None:
    with pytest.raises(ValueError, match="cannot be given together"):
        set_client("script-a", client_secret=secret, clear_secret=True)


@pytest.mark.parametrize("field", ["client_id", "client_secret"])
@pytest.mark.parametrize("value", [5, 1.5, b"x", ["x"], {"x": 1}, True, object()])
def test_a_value_that_is_no_text_is_refused(field: str, value: Any) -> None:
    with pytest.raises(ValueError, match=f"{field} must be a str") as caught:
        set_client("script-a", **{field: value})

    assert type(value).__name__ in str(caught.value) or field == "client_secret"
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("field", ["client_id", "client_secret"])
@pytest.mark.parametrize("value", ["\ud800", f"{_MARK}\udfff", "a\ud83d"])
def test_a_text_with_a_lone_surrogate_is_refused_without_showing_it(
    field: str, value: str
) -> None:
    arguments: dict[str, Any] = {field: value}

    with pytest.raises(ValueError, match="UTF-8") as caught:
        set_client("script-a", **arguments)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("field", ["client_id", "client_secret"])
def test_a_text_of_4096_bytes_is_taken_and_one_of_4097_is_refused(field: str) -> None:
    arguments: dict[str, Any]
    for text in ("a" * 4096, "ä" * 2048, "€" * 1365 + "a"):
        assert len(text.encode()) <= 4096
        arguments = {field: text}
        set_client("script-a", **arguments)
    for text in ("a" * 4097, "ä" * 2049, "€" * 1366):
        assert len(text.encode()) > 4096
        arguments = {field: text}
        with pytest.raises(ValueError, match="at most 4096 bytes"):
            set_client("script-a", **arguments)


def test_the_mask_of_a_secret_is_refused_as_a_secret_but_not_as_a_client_id() -> None:
    for secret in (_MASK, SecretStr(_MASK)):
        with pytest.raises(ValueError, match="mask") as caught:
            set_client("script-a", client_secret=secret)

        assert caught.value.__cause__ is None
    assert _content(set_client("script-a", client_id=_MASK)) == (
        f'{{"clientId":"{_MASK}"}}'.encode()
    )


def test_the_messages_of_the_refusals_never_show_a_value() -> None:
    cases: list[dict[str, Any]] = [
        {"client_id": [_MARK]},
        {"client_secret": [_MARK]},
        {"client_secret": _MARK * 400},
        {"client_id": _MARK * 400},
        {"client_secret": _MARK, "clear_secret": True},
        {"client_id": _MARK, "clear_secret": _MARK},
        {"client_secret": SecretStr(_MARK), "clear_secret": True},
    ]
    for case in cases:
        with pytest.raises(ValueError) as caught:
            set_client("script-a", **case)

        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)


def test_the_secret_is_in_the_body_and_nowhere_else() -> None:
    secret = SecretStr(f"{_MARK}-s")
    operation = set_client("script-a", client_id="id", client_secret=secret)
    arguments = request_arguments(_config(), operation)

    assert f"{_MARK}-s".encode() in _content(operation)
    shown = [
        repr(operation),
        str(operation),
        repr(secret),
        repr(arguments["headers"]),
        repr(arguments["params"]),
    ]
    assert not any(_MARK in text for text in shown)


def test_a_plain_secret_is_never_shown_by_the_operation() -> None:
    operation = set_client("script-a", client_secret=f"{_MARK}-s")

    assert _MARK not in repr(operation)
    assert _MARK not in str(operation)


def test_the_secret_is_not_in_the_error_of_an_answer() -> None:
    operation = set_client("script-a", client_secret=f"{_MARK}-s")

    with pytest.raises(InvalidResponseError) as caught:
        read_answer(operation, 200, {}, b"not json")

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_a_body_above_8192_bytes_is_within_the_texts_and_above_the_limit() -> None:
    operation = set_client("script-a", client_id="a" * 4096, client_secret="b" * 4096)

    assert len(_content(operation)) > 8192
    assert operation.body_limit == 8192


def test_quotation_marks_double_the_size_in_the_body() -> None:
    operation = set_client("script-a", client_id='"' * 4096)

    assert len(_content(operation)) == 4096 * 2 + len('{"clientId":""}')


@pytest.mark.parametrize(
    "content", [b'{"ok":true}', b'{"ok": true}', b'{"ok":true,"x":1}']
)
def test_an_answer_with_ok_is_nothing(content: bytes) -> None:
    assert read_answer(set_client("script-a", client_id="i"), 200, {}, content) is None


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
        read_answer(set_client("script-a", client_id="i"), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "message", "error"),
    [
        (400, "invalidJson", "invalid JSON", BadRequestError),
        (401, "unauthorized", "reason", AuthenticationError),
        (403, "forbiddenOrigin", "only from this device's web page", ForbiddenError),
        (404, "notFound", "no @oauth line", NotFoundError),
        (404, "notFound", "unknown route", NotFoundError),
        (405, "methodNotAllowed", "allowed: GET, POST, DELETE", ApiError),
        (422, "validationFailed", "invalid client id", InvalidValueError),
        (422, "validationFailed", "invalid client secret", InvalidValueError),
        (422, "validationFailed", "invalid field", InvalidValueError),
        (422, "validationFailed", "storage failed", InvalidValueError),
        (422, "validationFailed", "no @oauth line", InvalidValueError),
        (500, "internalError", "reason", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, message: str, error: type[ApiError]
) -> None:
    operation = set_client("script-a", client_secret=f"{_MARK}-s")

    with pytest.raises(error) as caught:
        read_answer(operation, status, {}, _error(code, message))

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
    assert _MARK not in str(caught.value)


def test_a_422_that_is_not_saved_is_an_invalid_value_and_not_a_507() -> None:
    with pytest.raises(InvalidValueError) as caught:
        read_answer(
            set_client("script-a", client_id="i"),
            422,
            {},
            _error("validationFailed", "storage failed"),
        )

    assert caught.value.status == 422
