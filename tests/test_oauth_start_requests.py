"""Tests for the request that starts a sign-in."""

import json
from typing import Any

import pytest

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
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.oauth import start_sign_in
from awtrixng._transport import client_config, request_arguments

_MARK = "MARKER-3317-os"
_PATH = "/api/v1/oauth/script-a/start"
_URL = f"https://accounts.example.invalid/authorize?client_id={_MARK}&state={_MARK}"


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


def _answer(body: object) -> bytes:
    return json.dumps(body).encode()


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def test_the_start_is_a_post_with_an_empty_object_and_the_marker() -> None:
    operation = start_sign_in("script-a")

    assert operation.method == "POST"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body == {}
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.web_ui_header == "X-Awtrix-OAuth"
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.drops_capabilities is False
    assert operation.success == {200}


def test_the_start_needs_the_flag_oauth_and_tc002_or_linux() -> None:
    requirement = start_sign_in("script-a").requires

    assert requirement is not None
    assert requirement.feature == "the script sign-ins"
    assert requirement.flags == {"oauth"}
    assert requirement.platforms == frozenset({"tc002", "linux"})


def test_the_request_has_an_empty_object_and_the_headers_of_the_web_ui() -> None:
    arguments = request_arguments(_config(), start_sign_in("script-a"))

    assert arguments["method"] == "POST"
    assert arguments["content"] == b"{}"
    assert arguments["params"] is None
    assert arguments["headers"] == {
        "X-Awtrix-OAuth": "1",
        "Origin": "http://clock.invalid",
        "Content-Type": "application/json",
    }


def test_the_origin_names_the_clock_with_its_port() -> None:
    arguments = request_arguments(_config(host="[::1]:8080"), start_sign_in("a"))

    assert arguments["headers"]["Origin"] == "http://[::1]:8080"


def test_a_client_without_the_option_cannot_build_the_request() -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        request_arguments(_config(allow=False), start_sign_in("script-a"))


@pytest.mark.parametrize(
    "name", ["", "a/b", "..", "a.b", "a" * 33, "active", "order", None, 5]
)
def test_a_name_that_is_refused_raises_value_error(name: Any) -> None:
    with pytest.raises(ValueError, match="name"):
        start_sign_in(name)


def test_the_start_takes_one_argument() -> None:
    with pytest.raises(TypeError):
        start_sign_in()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        start_sign_in("a", "b")  # type: ignore[call-arg]


def test_the_address_is_returned_as_it_is() -> None:
    operation = start_sign_in("script-a")

    assert read_answer(operation, 200, {}, _answer({"url": _URL})) == _URL


def test_other_keys_of_the_answer_are_ignored() -> None:
    answer = _answer({"url": _URL, "newKey": 1})

    assert read_answer(start_sign_in("script-a"), 200, {}, answer) == _URL


def test_an_address_with_a_valid_port_is_returned_as_it_is() -> None:
    url = f"https://accounts.example.invalid:8443/authorize?state={_MARK}"

    assert read_answer(start_sign_in("script-a"), 200, {}, _answer({"url": url})) == url


def test_an_address_with_a_bracketed_ipv6_host_is_returned_as_it_is() -> None:
    url = f"https://[::1]:8443/authorize?state={_MARK}"

    assert read_answer(start_sign_in("script-a"), 200, {}, _answer({"url": url})) == url


def test_the_address_is_not_part_of_the_operation_or_its_headers() -> None:
    operation = start_sign_in("script-a")
    read_answer(operation, 200, {}, _answer({"url": _URL}))

    assert _MARK not in repr(operation)
    assert _MARK not in str(operation)
    assert _MARK not in repr(request_arguments(_config(), operation)["headers"])


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b'"text"',
        b"{}",
        b"not json",
        b"<html>" + _MARK.encode() + b"</html>",
        _answer({"url": ""}),
        _answer({"url": None}),
        _answer({"url": 5}),
        _answer({"url": [_URL]}),
        _answer({"url": f"http://accounts.example.invalid/{_MARK}"}),
        _answer({"url": f"https:///{_MARK}"}),
        _answer({"url": "https://"}),
        _answer({"url": f"javascript:alert('{_MARK}')"}),
        _answer({"url": f"//accounts.example.invalid/{_MARK}"}),
        _answer({"url": f"accounts.example.invalid/{_MARK}"}),
        _answer({"url": f"ftp://accounts.example.invalid/{_MARK}"}),
        _answer({"url": f"https://accounts.example.invalid:99999999/{_MARK}"}),
        _answer({"url": f"https://accounts.example.invalid:0/{_MARK}"}),
        _answer({"url": f"https://accounts.example.invalid:-1/{_MARK}"}),
        _answer({"url": f"https://accounts.example.invalid:/{_MARK}"}),
        _answer({"url": f"https://[::1/{_MARK}"}),
        _answer({"url": f"https://accounts.example.invalid/x?{_MARK}\tmore"}),
        _answer({"url": f"https://accounts.example.invalid:{_MARK}/x"}),
        _answer({"url": f"https://user:{_MARK}@accounts.example.invalid/x"}),
        _answer({"url": f"https://{_MARK}@accounts.example.invalid/x"}),
        _answer({"url": f"https://accounts.example.invalid/x?{_MARK}\nmore"}),
        _answer({"url": f"https://accounts.example.invalid/x?{_MARK}\r\nmore"}),
        _answer({"url": f"https://accounts.example.invalid/x?{_MARK} more"}),
        _answer({"url": f"https://accounts.example.invalid/x?{_MARK}\u0000"}),
        _answer({"url": f"https://accounts.example.invalid/x?{_MARK}\u007f"}),
        _answer({"link": _URL}),
    ],
)
def test_an_answer_that_holds_no_https_address_is_an_invalid_response(
    content: bytes,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(start_sign_in("script-a"), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "message", "error"),
    [
        (400, "invalidJson", "invalid JSON", BadRequestError),
        (401, "unauthorized", "reason", AuthenticationError),
        (403, "forbiddenOrigin", "only from this device's web page", ForbiddenError),
        (404, "notFound", "no @oauth line", NotFoundError),
        (404, "notFound", "unknown route", NotFoundError),
        (405, "methodNotAllowed", "allowed: POST", ApiError),
        (422, "validationFailed", "client id missing", InvalidValueError),
        (422, "validationFailed", "client secret missing", InvalidValueError),
        (422, "validationFailed", "no @oauth line", InvalidValueError),
        (500, "internalError", "no random numbers", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, message: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(start_sign_in("script-a"), status, {}, _error(code, message))

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
