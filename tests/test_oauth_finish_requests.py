"""Tests for the request that finishes a sign-in."""

import json
from typing import Any

import pytest
from pydantic import SecretStr

from awtrixng import (
    ApiError,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    WebUiRoutesDisabledError,
)
from awtrixng._requests.base import Operation, read_answer
from awtrixng._requests.oauth import finish_sign_in
from awtrixng._transport import client_config, request_arguments

_MARK = "MARKER-3317-os"
_PATH = "/api/v1/oauth/script-a/code"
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


def _finish(**arguments: Any) -> Operation[None]:
    return finish_sign_in("script-a", **{"code": "c", "state": "s", **arguments})


def test_the_finish_is_a_post_with_the_marker_and_a_limit() -> None:
    operation = _finish()

    assert operation.method == "POST"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.web_ui_header == "X-Awtrix-OAuth"
    assert operation.body_limit == 8192
    assert operation.drops_capabilities is False
    assert operation.success == {202}


def test_the_finish_needs_the_flag_oauth_and_tc002_or_linux() -> None:
    requirement = _finish().requires

    assert requirement is not None
    assert requirement.feature == "the script sign-ins"
    assert requirement.flags == {"oauth"}
    assert requirement.platforms == frozenset({"tc002", "linux"})


def test_the_body_is_exactly_the_code_and_the_state_in_this_order() -> None:
    operation = finish_sign_in("script-a", state="the-state", code="the-code")

    assert _content(operation) == b'{"code":"the-code","state":"the-state"}'
    assert operation.json_body == {"code": "the-code", "state": "the-state"}


def test_a_secret_str_is_written_as_its_text() -> None:
    operation = _finish(code=SecretStr("c1"), state=SecretStr("s1"))

    assert _content(operation) == b'{"code":"c1","state":"s1"}'


def test_the_headers_are_the_marker_and_the_origin_of_the_clock() -> None:
    arguments = request_arguments(_config(), _finish())

    assert arguments["method"] == "POST"
    assert arguments["params"] is None
    assert arguments["headers"] == {
        "X-Awtrix-OAuth": "1",
        "Origin": "http://clock.invalid",
        "Content-Type": "application/json",
    }


def test_a_client_without_the_option_cannot_build_the_request() -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        request_arguments(_config(allow=False), _finish())


def test_the_code_and_the_state_are_required_and_keyword_only() -> None:
    with pytest.raises(TypeError):
        finish_sign_in("script-a")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        finish_sign_in("script-a", code="c")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        finish_sign_in("script-a", state="s")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        finish_sign_in("script-a", "c", "s")  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "name", ["", "a/b", "..", "a.b", "a" * 33, "active", "order", None, 5]
)
def test_a_name_that_is_refused_raises_value_error(name: Any) -> None:
    with pytest.raises(ValueError, match="name"):
        finish_sign_in(name, code="c", state="s")


@pytest.mark.parametrize("field", ["code", "state"])
@pytest.mark.parametrize("value", [None, 5, 1.5, b"x", ["x"], {"x": 1}, True])
def test_a_value_that_is_no_text_is_refused(field: str, value: Any) -> None:
    with pytest.raises(ValueError, match=f"{field} must be a str") as caught:
        _finish(**{field: value})

    assert caught.value.__cause__ is None


@pytest.mark.parametrize("field", ["code", "state"])
@pytest.mark.parametrize("value", ["", SecretStr("")])
def test_an_empty_value_is_refused(field: str, value: Any) -> None:
    with pytest.raises(ValueError, match=f"{field} must not be empty"):
        _finish(**{field: value})


@pytest.mark.parametrize("field", ["code", "state"])
@pytest.mark.parametrize("value", ["\ud800", f"{_MARK}\udfff"])
def test_a_text_with_a_lone_surrogate_is_refused_without_showing_it(
    field: str, value: str
) -> None:
    with pytest.raises(ValueError, match="UTF-8") as caught:
        _finish(**{field: value})

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("field", ["code", "state"])
def test_a_text_of_4096_bytes_is_taken_and_one_of_4097_is_refused(field: str) -> None:
    for text in ("a" * 4096, "ä" * 2048):
        _finish(**{field: text})
    for text in ("a" * 4097, "ä" * 2049):
        with pytest.raises(ValueError, match="at most 4096 bytes"):
            _finish(**{field: text})


@pytest.mark.parametrize("field", ["code", "state"])
@pytest.mark.parametrize("value", [_MASK, SecretStr(_MASK)])
def test_the_mask_of_a_secret_is_refused(field: str, value: Any) -> None:
    with pytest.raises(ValueError, match="mask"):
        _finish(**{field: value})


def test_the_messages_of_the_refusals_never_show_a_value() -> None:
    cases: list[dict[str, Any]] = [
        {"code": [_MARK]},
        {"state": [_MARK]},
        {"code": _MARK * 400},
        {"state": SecretStr(_MARK * 400)},
        {"code": "\ud800" + _MARK},
    ]
    for case in cases:
        with pytest.raises(ValueError) as caught:
            _finish(**case)

        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)


def test_the_code_and_the_state_are_in_the_body_and_nowhere_else() -> None:
    operation = _finish(code=f"{_MARK}-c", state=SecretStr(f"{_MARK}-s"))
    arguments = request_arguments(_config(), operation)

    assert f"{_MARK}-c".encode() in _content(operation)
    assert f"{_MARK}-s".encode() in _content(operation)
    shown = [
        repr(operation),
        str(operation),
        repr(arguments["headers"]),
        repr(arguments["params"]),
        repr(operation.path),
    ]
    assert not any(_MARK in text for text in shown)


def test_a_body_of_two_values_of_4096_bytes_is_above_the_limit() -> None:
    operation = _finish(code="a" * 4096, state="b" * 4096)

    assert len(_content(operation)) > 8192
    assert operation.body_limit == 8192


def test_an_answer_with_202_and_ok_is_nothing() -> None:
    assert read_answer(_finish(), 202, {}, b'{"ok":true}') is None


def test_a_200_is_not_the_answer_of_the_finish() -> None:
    with pytest.raises(ApiError) as caught:
        read_answer(_finish(), 200, {}, b'{"ok":true}')

    assert type(caught.value) is ApiError
    assert caught.value.status == 200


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
def test_a_202_without_ok_is_an_invalid_response(content: bytes) -> None:
    operation = _finish(code=f"{_MARK}-c")

    with pytest.raises(InvalidResponseError) as caught:
        read_answer(operation, 202, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "message", "error"),
    [
        (401, "unauthorized", "reason", AuthenticationError),
        (403, "forbiddenOrigin", "only from this device's web page", ForbiddenError),
        (404, "notFound", "no @oauth line", NotFoundError),
        (422, "validationFailed", "sign-in expired or unknown", InvalidValueError),
        (422, "validationFailed", "invalid code", InvalidValueError),
        (422, "validationFailed", "code and state required", InvalidValueError),
        (405, "methodNotAllowed", "allowed: POST", ApiError),
        (500, "internalError", "reason", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, message: str, error: type[ApiError]
) -> None:
    operation = _finish(code=f"{_MARK}-c", state=f"{_MARK}-s")

    with pytest.raises(error) as caught:
        read_answer(operation, status, {}, _error(code, message))

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
