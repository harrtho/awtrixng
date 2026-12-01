"""Tests for the indicator methods of both clients."""

import base64
from enum import IntEnum

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    RequestTimeout,
    UnavailableError,
)
from tests.clients import Connect, error_answer, ok_answer, resolve

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
# What is neither the number of an indicator nor of its type.
_NO_INDICATORS: list[object] = [0, 4, 10, -1, True, False, 1.0, "1", None, "../device"]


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


class _Position(IntEnum):
    """An indicator number that is written as its name."""

    BOTTOM = 3

    def __str__(self) -> str:
        return self.name

    def __format__(self, format_spec: str) -> str:
        return self.name


@pytest.mark.parametrize("name", ["IndicatorsResource", "AsyncIndicatorsResource"])
def test_resource_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


@pytest.mark.parametrize("indicator", [1, 2, 3])
async def test_indicator_is_cleared(connect: Connect, indicator: int) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.indicators.clear(indicator)  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == f"/api/v1/indicators/{indicator}".encode()
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize("indicator", _NO_INDICATORS)
async def test_clearing_no_indicator_is_refused(
    connect: Connect, indicator: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="indicator"):
        await resolve(
            clock.client.indicators.clear(indicator)  # type: ignore[arg-type]
        )

    assert handler.requests == []


async def test_number_of_an_int_subclass_is_sent_as_digits(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.indicators.clear(_Position.BOTTOM))

    (request,) = handler.requests
    assert request.url.raw_path == b"/api/v1/indicators/3"


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        # Not followed by a read of the capabilities.
        (404, "notFound", NotFoundError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
    ],
)
async def test_error_answer_to_clearing_raises(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await resolve(clock.client.indicators.clear(1))

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1


async def test_clearing_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await resolve(clock.client.indicators.clear(2))

    assert [(request.method, request.url.raw_path) for request in handler.requests] == [
        ("DELETE", b"/api/v1/indicators/2")
    ] * 2
    assert len(clock.sleeps) == 1


async def test_clearing_gives_up_on_a_busy_clock(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await resolve(clock.client.indicators.clear(1))

    assert len(handler.requests) == 3


@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_invalid_answer_to_clearing_raises(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await resolve(clock.client.indicators.clear(1))


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (httpx.ConnectError, ConnectionFailed),
        (httpx.ReadTimeout, RequestTimeout),
    ],
)
async def test_network_failure_while_clearing_is_not_retried(
    connect: Connect,
    failure: type[httpx.TransportError],
    expected: type[Exception],
) -> None:
    requests: list[httpx.Request] = []

    def fail(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise failure("no connection in this test")

    clock = connect(fail)

    with pytest.raises(expected):
        await resolve(clock.client.indicators.clear(1))

    assert len(requests) == 1
