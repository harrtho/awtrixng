"""Tests for the request that erases an API key."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    WebUiRoutesDisabledError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.secrets import delete_secret
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_MARK = "MARKER-5513-sk"
_PATH = "/api/v1/secrets/script-a/api_key"
_BAD_KEYS = [
    "",
    "1a",
    "a" * 25,
    "a.b",
    "a/b",
    "a-b",
    "a b",
    "ä",
    "a\n",
    "a\x00",
    f"{_MARK}/x",
    "..",
    ".",
    "a%2Fb",
    "\u0661",
    "a\u0661",
]
_NOT_TEXT = [None, 5, b"key", ["key"], 1.5, True]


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


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_delete_is_a_delete_without_a_body_and_without_a_query() -> None:
    operation = delete_secret("script-a", "api_key")

    assert operation.method == "DELETE"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.web_ui_header == "X-Awtrix-Secret"
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.drops_capabilities is False
    assert operation.success == {200}


def test_the_delete_needs_the_flag_secret_and_tc002_or_linux() -> None:
    requirement = delete_secret("script-a", "api_key").requires

    assert requirement is not None
    assert requirement.feature == "the API keys"
    assert requirement.flags == {"secret"}
    assert requirement.platforms == frozenset({"tc002", "linux"})


def test_the_request_has_no_body_and_the_headers_of_the_web_ui() -> None:
    arguments = request_arguments(_config(), delete_secret("script-a", "api_key"))

    assert arguments["method"] == "DELETE"
    assert arguments["content"] is None
    assert arguments["params"] is None
    assert arguments["headers"] == {
        "X-Awtrix-Secret": "1",
        "Origin": "http://clock.invalid",
    }


@pytest.mark.parametrize(
    ("host", "origin"),
    [
        ("[::1]:8080", "http://[::1]:8080"),
        ("clock.invalid:81", "http://clock.invalid:81"),
        ("clock.invalid", "http://clock.invalid"),
    ],
)
def test_the_origin_names_the_clock_with_its_port(host: str, origin: str) -> None:
    arguments = request_arguments(
        _config(host=host), delete_secret("script-a", "api_key")
    )

    assert arguments["headers"]["Origin"] == origin


def test_a_client_without_the_option_cannot_build_the_request() -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        request_arguments(_config(allow=False), delete_secret("script-a", "api_key"))


@pytest.mark.parametrize("key", ["a", "A", "_", "_1", "api_key", "K9_z", "a" * 24])
def test_a_key_that_follows_the_rule_is_put_into_the_path(key: str) -> None:
    assert delete_secret("script-a", key).path == f"/api/v1/secrets/script-a/{key}"


@pytest.mark.parametrize("key", [*_BAD_KEYS, *_NOT_TEXT])
def test_a_key_that_is_refused_raises_value_error_and_shows_no_key(key: Any) -> None:
    with pytest.raises(ValueError, match="key") as caught:
        delete_secret("script-a", key)

    assert type(caught.value) is ValueError
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


@pytest.mark.parametrize(
    "name", ["", "a/b", "..", "a.b", "a" * 33, "active", "order", None, 5]
)
def test_a_name_that_is_refused_raises_value_error(name: Any) -> None:
    with pytest.raises(ValueError, match="name") as caught:
        delete_secret(name, "api_key")

    assert type(caught.value) is ValueError


def test_the_delete_takes_two_arguments() -> None:
    with pytest.raises(TypeError):
        delete_secret("a")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        delete_secret("a", "b", "c")  # type: ignore[call-arg]


def test_an_answer_with_ok_is_nothing() -> None:
    operation = delete_secret("script-a", "api_key")

    assert read_answer(operation, 200, {}, b'{"ok":true}') is None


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
        read_answer(delete_secret("script-a", "api_key"), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "message", "error"),
    [
        (401, "unauthorized", "reason", AuthenticationError),
        (403, "forbiddenOrigin", "only from this device's web page", ForbiddenError),
        (404, "notFound", "no @secret line", NotFoundError),
        (404, "notFound", "unknown route", NotFoundError),
        (405, "methodNotAllowed", "allowed: GET, PUT", ApiError),
        (422, "validationFailed", "unknown key", InvalidValueError),
        (422, "validationFailed", "@secret: bad key", InvalidValueError),
        (500, "internalError", "reason", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, message: str, error: type[ApiError]
) -> None:
    operation = delete_secret("script-a", "api_key")

    with pytest.raises(error) as caught:
        read_answer(operation, status, {}, _error(code, message))

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
