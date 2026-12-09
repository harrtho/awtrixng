"""Tests for showing an app, and for the next and the previous app."""

import base64
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidValueError,
    NotFoundError,
    UnavailableError,
)
from awtrixng._requests.apps import next_app, previous_app, show_app
from awtrixng.models.base import UNSET
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
_SHOW = b"/api/v1/apps/active"
# What is not text.
_NO_NAMES: list[object] = [None, True, 1, 1.5, b"a", ["a"], ("a",), {"a": 1}]
# What is no bool: the clock read these as false, without a sign.
_NO_BOOLS: list[object] = [None, 0, 1, 2.5, "true", "false", "", [], [True], {}]
# Built-in names are valid, as are all that an app can have.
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


def _sent(requests: list[httpx.Request]) -> list[tuple[str, bytes]]:
    """Return the method and the path of each request."""
    return [(request.method, request.url.raw_path) for request in requests]


async def _show(clock: Driver, *args: Any, **kwargs: Any) -> None:
    await resolve(clock.client.apps.show(*args, **kwargs))


async def _next(clock: Driver) -> None:
    await resolve(clock.client.apps.next())


async def _previous(clock: Driver) -> None:
    await resolve(clock.client.apps.previous())


async def _show_weather(clock: Driver) -> None:
    await _show(clock, "weather")


_Call = Callable[[Driver], Awaitable[None]]

# Each call, with the method and the path of its request.
_all_calls = pytest.mark.parametrize(
    ("call", "method", "path"),
    [
        pytest.param(_show_weather, "PUT", _SHOW, id="show"),
        pytest.param(_next, "POST", b"/api/v1/apps/next", id="next"),
        pytest.param(_previous, "POST", b"/api/v1/apps/previous", id="previous"),
    ],
)
_no_body_calls = pytest.mark.parametrize(
    ("call", "path"),
    [
        pytest.param(_next, b"/api/v1/apps/next", id="next"),
        pytest.param(_previous, b"/api/v1/apps/previous", id="previous"),
    ],
)


async def test_an_app_is_shown_with_a_put_and_a_body(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.apps.show("weather")  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == _SHOW
    assert request.url.query == b""
    assert request.read() == b'{"name":"weather","fast":false}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    ("kwargs", "body"),
    [
        ({}, b'{"name":"a","fast":false}'),
        ({"fast": False}, b'{"name":"a","fast":false}'),
        ({"fast": True}, b'{"name":"a","fast":true}'),
    ],
)
async def test_the_body_always_holds_both_keys(
    connect: Connect, kwargs: dict[str, bool], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _show(clock, "a", **kwargs)

    assert [request.read() for request in handler.requests] == [body]


async def test_fast_can_be_given_as_a_positional_argument(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _show(clock, "a", True)

    assert handler.requests[0].read() == b'{"name":"a","fast":true}'


@pytest.mark.parametrize("name", _VALID_NAMES)
async def test_a_name_is_sent_in_the_body(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _show(clock, name)

    (request,) = handler.requests
    assert request.url.raw_path == _SHOW
    assert request.read() == b'{"name":"%b","fast":false}' % name.encode()


@pytest.mark.parametrize("name", _INVALID_NAMES)
async def test_a_refused_name_is_not_sent(connect: Connect, name: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name"):
        await _show(clock, name)

    assert handler.requests == []


@pytest.mark.parametrize("name", _NO_NAMES)
async def test_a_name_that_is_not_text_is_refused(
    connect: Connect, name: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="must be a str"):
        await _show(clock, name)

    assert handler.requests == []


@pytest.mark.parametrize("fast", _NO_BOOLS)
async def test_a_fast_that_is_no_bool_is_refused(
    connect: Connect, fast: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="fast must be a bool"):
        await _show(clock, "a", fast)

    assert handler.requests == []


@pytest.mark.parametrize("fast", [True, 1, "true"])
async def test_the_name_is_checked_before_fast(connect: Connect, fast: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="name") as caught:
        await _show(clock, "active", fast=fast)

    assert "fast" not in str(caught.value)
    assert handler.requests == []


async def test_a_name_that_is_not_text_is_reported_before_fast(
    connect: Connect,
) -> None:
    clock = connect(_Clock())

    with pytest.raises(ValueError, match="must be a str"):
        await _show(clock, 1, fast=1)


async def test_a_valid_name_with_a_fast_that_is_no_bool_names_fast(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="fast must be a bool"):
        await _show(clock, "weather", fast=1)

    assert handler.requests == []


def test_the_builder_reports_the_name_before_fast() -> None:
    with pytest.raises(ValueError, match="name"):
        show_app("active", 1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="fast must be a bool"):
        show_app("active_", 1)  # type: ignore[arg-type]


class _Name(str):
    """A text of a class of its own."""


async def test_a_name_of_a_subclass_of_str_is_sent_as_text(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _show(clock, _Name("weather"))

    assert handler.requests[0].read() == b'{"name":"weather","fast":false}'


@_no_body_calls
async def test_next_and_previous_send_no_body(
    connect: Connect, call: _Call, path: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await call(clock)

    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == path
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_next_and_previous_return_nothing(connect: Connect) -> None:
    clock = connect(_Clock())

    # mypy objects to using the result, which is checked here.
    following = await resolve(
        clock.client.apps.next()  # type: ignore[func-returns-value]
    )
    preceding = await resolve(
        clock.client.apps.previous()  # type: ignore[func-returns-value]
    )

    assert following is None
    assert preceding is None


@pytest.mark.parametrize("arguments", [(1,), ("a",), (None,)])
async def test_next_and_previous_take_no_arguments(
    connect: Connect, arguments: tuple[object, ...]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError):
        await resolve(clock.client.apps.next(*arguments))
    with pytest.raises(TypeError):
        await resolve(clock.client.apps.previous(*arguments))

    assert handler.requests == []


async def test_the_same_requests_are_sent_by_both_clients(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _show(clock, "weather", fast=True)
    await _next(clock)
    await _previous(clock)

    assert [
        (request.method, request.url.raw_path, request.read())
        for request in handler.requests
    ] == [
        ("PUT", _SHOW, b'{"name":"weather","fast":true}'),
        ("POST", b"/api/v1/apps/next", b""),
        ("POST", b"/api/v1/apps/previous", b""),
    ]


def test_the_builders_make_plain_operations() -> None:
    show = show_app("weather")
    following = next_app()
    preceding = previous_app()

    assert (show.method, show.path) == ("PUT", "/api/v1/apps/active")
    assert show.json_body == {"name": "weather", "fast": False}
    assert show.requires is None
    assert (following.method, following.path) == ("POST", "/api/v1/apps/next")
    assert following.json_body is UNSET
    assert following.requires is None
    assert (preceding.method, preceding.path) == ("POST", "/api/v1/apps/previous")
    assert preceding.json_body is UNSET
    assert preceding.requires is None


@_all_calls
@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_error_answer_raises(
    connect: Connect,
    call: _Call,
    method: str,
    path: bytes,
    status: int,
    code: str,
    expected: type[ApiError],
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await call(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert _sent(handler.requests) == [(method, path)]


@_all_calls
async def test_a_call_is_retried_while_the_clock_is_busy(
    connect: Connect, call: _Call, method: str, path: bytes
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await call(clock)

    assert _sent(handler.requests) == [(method, path)] * 2
    assert len(clock.sleeps) == 1


@_all_calls
async def test_a_busy_clock_is_given_up_on(
    connect: Connect, call: _Call, method: str, path: bytes
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await call(clock)

    assert _sent(handler.requests) == [(method, path)] * 3


@_all_calls
@pytest.mark.parametrize("content", [b"", b"<html></html>", b"[]", b'{"ok":false}'])
async def test_an_invalid_answer_raises(
    connect: Connect, call: _Call, method: str, path: bytes, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(awtrixng.InvalidResponseError):
        await call(clock)


@_all_calls
async def test_no_capabilities_are_asked_for(
    connect: Connect, call: _Call, method: str, path: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await call(clock)

    assert [request.url.path.encode() for request in handler.requests] == [path]
