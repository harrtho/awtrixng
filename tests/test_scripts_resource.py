"""Tests for ``scripts`` of both clients."""

import inspect
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    RequestTimeout,
    ScriptsResource,
    UnavailableError,
)
from tests.clients import Connect, Driver, error_answer, resolve

_SECRET = "SECRET-VALUE-7731"
_SOURCE = "class Tiny\n  def draw()\n    clear()\nend\nreturn Tiny()\n"


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [httpx.Response(200, text=_SOURCE)]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def _refused(
    status: int, code: str, message: str, field: str | None = None
) -> httpx.Response:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return httpx.Response(status, json={"error": error})


async def _source(clock: Driver, name: Any = "clock") -> object:
    return await resolve(clock.client.scripts.source(name))


_CALLS: dict[str, Callable[[Driver], Awaitable[object]]] = {"source": _source}


# The resource.


def test_the_signatures_are_the_same_on_both_clients() -> None:
    for cls in (ScriptsResource, awtrixng.AsyncScriptsResource):
        signature = inspect.signature(cls.source, eval_str=True)
        assert list(signature.parameters) == ["self", "name"]
        assert signature.return_annotation is str
    assert inspect.iscoroutinefunction(awtrixng.AsyncScriptsResource.source)
    assert not inspect.iscoroutinefunction(ScriptsResource.source)


def test_the_clients_have_the_resource() -> None:
    sync = awtrixng.AwtrixClient("clock.invalid")
    try:
        assert type(sync.scripts) is ScriptsResource
    finally:
        sync.close()
    asynchronous = awtrixng.AsyncAwtrixClient("clock.invalid")
    assert type(asynchronous.scripts) is awtrixng.AsyncScriptsResource


# What is sent.


async def test_the_source_is_asked_for_with_a_plain_get(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    assert await _source(clock) == _SOURCE

    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/apps/script/clock"
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Accept-Encoding"] == "identity"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_no_capabilities_are_read(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _source(clock)

    assert [r.url.path for r in handler.requests] == ["/api/v1/apps/script/clock"]


# What is returned.


@pytest.mark.parametrize(
    "source",
    [
        _SOURCE,
        "",
        "no newline",
        "a\r\nb\r\n",
        "a\rb",
        "﻿bom",
        "grüße \U0001f600",
        "tab\tnul\x00",
        "   \n",
        '{"ok":true}',
    ],
)
async def test_the_source_is_returned_exactly_as_sent(
    connect: Connect, source: str
) -> None:
    clock = connect(
        _Clock(
            httpx.Response(
                200, content=source.encode(), headers={"Content-Type": "text/plain"}
            )
        )
    )

    result = await _source(clock)

    assert result == source
    assert type(result) is str


async def test_a_source_that_is_no_utf8_is_invalid_and_not_shown(
    connect: Connect,
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=_SECRET.encode() + b"\xff\xfe")))

    with pytest.raises(InvalidResponseError) as caught:
        await _source(clock)

    assert _SECRET not in str(caught.value)
    assert _SECRET not in repr(caught.value)


# What the clock answers.


async def test_a_missing_script_is_not_found(connect: Connect) -> None:
    handler = _Clock(_refused(404, "notFound", "no such script"))
    clock = connect(handler)

    with pytest.raises(NotFoundError) as caught:
        await _source(clock)

    assert caught.value.code == "notFound"
    assert caught.value.message == "no such script"
    assert len(handler.requests) == 1


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (403, "forbidden", ForbiddenError),
        (409, "scriptsOnHost", ConflictError),
        (503, "unavailable", UnavailableError),
        (500, "internalError", ApiError),
    ],
)
async def test_an_error_answer_raises_its_exception(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(_refused(status, code, "reason", "name"))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _source(clock)

    assert caught.value.status == status
    assert caught.value.code == code
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_login_that_fails_is_an_authentication_error(
    connect: Connect,
) -> None:
    handler = _Clock(_refused(401, "unauthorized", "authentication required"))
    clock = connect(handler)

    with pytest.raises(AuthenticationError):
        await _source(clock)

    assert len(handler.requests) == 1


async def test_a_busy_clock_gets_the_same_request_again(connect: Connect) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), httpx.Response(200, text="x"))
    clock = connect(retried)

    assert await _source(clock) == "x"

    first, second = retried.requests
    assert (first.method, first.url, first.content) == (
        second.method,
        second.url,
        second.content,
    )
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await _source(other)
    assert len(busy.requests) == 3


async def test_a_request_that_times_out_is_not_sent_again(connect: Connect) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    clock = connect(handler)

    with pytest.raises(RequestTimeout):
        await _source(clock)

    assert len(requests) == 1
    assert clock.sleeps == []


# What is refused before anything is sent.


_REFUSED_NAMES: list[Any] = [
    *("active", "next", "previous", "order"),
    *("", ".", "..", "a/b", "a b", "ä", "a" * 33, "a\ud800"),
    *(None, 1, b"a", ["a"]),
]


@pytest.mark.parametrize("name", _REFUSED_NAMES)
async def test_a_name_that_is_refused_sends_nothing(
    connect: Connect, name: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"."):
        await _source(clock, name)

    assert handler.requests == []


async def test_a_refusal_never_shows_the_name(connect: Connect) -> None:
    clock = connect(_Clock())

    for bad in (_SECRET + "/x", _SECRET + "\ud800", _SECRET + "a" * 33):
        with pytest.raises(ValueError, match=r".") as caught:
            await _source(clock, bad)
        assert _SECRET not in str(caught.value)
        assert _SECRET not in repr(caught.value)


async def test_the_debug_log_of_the_library_holds_the_method_and_the_path_only(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    source = f"-- {_SECRET}\nreturn nil\n"
    clock = connect(_Clock(httpx.Response(200, text=source)))

    caplog.set_level(logging.DEBUG, logger="awtrixng")
    await _source(clock, "clock")

    own = [record for record in caplog.records if record.name == "awtrixng"]
    assert [record.getMessage() for record in own] == [
        "GET /api/v1/apps/script/clock answered 200"
    ]
    assert _SECRET not in caplog.text
