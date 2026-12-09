"""Tests for switching one app on or off."""

import base64
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    UnavailableError,
)
from awtrixng._requests.apps import set_app_enabled
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
# What is not text.
_NO_NAMES: list[object] = [None, True, 1, 1.5, b"a", ["a"], ("a",), {"a": 1}]
# What is no bool: the clock refused these with 422.
_NO_BOOLS: list[object] = [None, 0, 1, 2.5, "true", "false", "", [], [True], {}]
_VALID_NAMES = ["a", "Time", "Date", "a_b-c", "0", "grp0", "x" * 32, "Active", "ORDER"]
_INVALID_NAMES = [
    "",
    "a b",
    "a.b",
    "a/b",
    "a%20b",
    "ä",
    "x" * 33,
    "active",
    "next",
    "previous",
    "order",
]


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _set(clock: Driver, *args: Any, **kwargs: Any) -> None:
    await resolve(clock.client.apps.set_enabled(*args, **kwargs))


async def _off(clock: Driver) -> None:
    await _set(clock, "weather", False)


async def test_an_app_is_switched_with_a_put_and_a_bare_bool(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.apps.set_enabled("weather", False)  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == b"/api/v1/apps/weather/enabled"
    assert request.url.query == b""
    assert request.read() == b"false"
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(("enabled", "body"), [(True, b"true"), (False, b"false")])
async def test_the_body_is_the_bool_itself(
    connect: Connect, enabled: bool, body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, "a", enabled)
    await _set(clock, "a", enabled=enabled)

    assert [request.read() for request in handler.requests] == [body, body]


@pytest.mark.parametrize("name", _VALID_NAMES)
async def test_a_name_is_sent_in_the_path(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, name, True)

    assert (
        handler.requests[0].url.raw_path == b"/api/v1/apps/%b/enabled" % name.encode()
    )


@pytest.mark.parametrize("name", _INVALID_NAMES)
async def test_a_refused_name_is_not_sent(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name"):
        await _set(clock, name, True)

    assert handler.requests == []


@pytest.mark.parametrize("name", _NO_NAMES)
async def test_a_name_that_is_not_text_is_refused(
    connect: Connect, name: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a str"):
        await _set(clock, name, True)

    assert handler.requests == []


@pytest.mark.parametrize("enabled", _NO_BOOLS)
async def test_an_enabled_that_is_no_bool_is_refused(
    connect: Connect, enabled: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="enabled must be a bool"):
        await _set(clock, "a", enabled)

    assert handler.requests == []


async def test_the_name_is_checked_before_enabled(connect: Connect) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="name") as caught:
        await _set(clock, "active", 1)
    with pytest.raises(ValueError, match="must be a str"):
        await _set(clock, 1, 1)

    assert "enabled" not in str(caught.value)


def test_the_builder_makes_a_plain_operation() -> None:
    off = set_app_enabled("a", False)
    on = set_app_enabled("a", True)

    assert (off.method, off.path) == ("PUT", "/api/v1/apps/a/enabled")
    assert off.json_body is False
    assert on.json_body is True
    assert off.requires is None


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_error_answer_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _off(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1


async def test_a_change_that_is_not_saved_is_told_apart(connect: Connect) -> None:
    body = {
        "error": {"code": "insufficientStorage", "message": "applied, not saved yet"}
    }
    handler = _Clock(httpx.Response(507, json=body))
    clock = connect(handler)

    with pytest.raises(NotPersistedError) as caught:
        await _off(clock)

    assert isinstance(caught.value, InsufficientStorageError)
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_call_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await _off(clock)

    assert len(handler.requests) == 2
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await _off(clock)

    assert len(handler.requests) == 3


@pytest.mark.parametrize("content", [b"", b"<html></html>", b"[]", b'{"ok":false}'])
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await _off(clock)


async def test_no_capabilities_are_asked_for(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _off(clock)

    assert [request.url.path for request in handler.requests] == [
        "/api/v1/apps/weather/enabled"
    ]
