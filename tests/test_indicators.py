"""Tests for the indicator methods of both clients."""

import base64
from collections.abc import Awaitable, Callable
from datetime import timedelta
from enum import IntEnum
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    UNSET,
    ApiError,
    AuthenticationError,
    BadRequestError,
    Color,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    Hsv,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    RequestTimeout,
    UnavailableError,
)
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve
from tests.hues import BEYOND_BOUNDS, BOUNDS, HSV_FORMS, HUE_ERROR, HsvForm

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
# What is neither the number of an indicator nor of its type.
_NO_INDICATORS: list[object] = [0, 4, 10, -1, True, False, 1.0, "1", None, "../device"]
_ARGUMENTS = ("color", "blink_ms", "fade_ms")
_ALL_SENT = b'{"color":"#FF0000","blinkMs":500,"fadeMs":0}'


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


# A method of either client, called with the driver and an indicator number.
_Call = Callable[[Driver, int], Awaitable[None]]


async def _set(clock: Driver, indicator: int, **arguments: Any) -> None:
    await resolve(clock.client.indicators.set(indicator, **arguments))


async def _clear(clock: Driver, indicator: int) -> None:
    await resolve(clock.client.indicators.clear(indicator))


async def _set_color(clock: Driver, indicator: int) -> None:
    await _set(clock, indicator, color="#FF0000")


# Each method that sends a request, with the method of that request.
_both_calls = pytest.mark.parametrize(
    ("call", "method"),
    [
        pytest.param(_clear, "DELETE", id="clear"),
        pytest.param(_set_color, "PUT", id="set"),
    ],
)


def _sent(requests: list[httpx.Request]) -> list[tuple[str, bytes]]:
    """Return the method and the path of each request."""
    return [(request.method, request.url.raw_path) for request in requests]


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


@_both_calls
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
async def test_error_answer_raises(
    connect: Connect,
    call: _Call,
    method: str,
    status: int,
    code: str,
    expected: type[ApiError],
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await call(clock, 1)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert _sent(handler.requests) == [(method, b"/api/v1/indicators/1")]


async def test_clearing_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await resolve(clock.client.indicators.clear(2))

    assert [(request.method, request.url.raw_path) for request in handler.requests] == [
        ("DELETE", b"/api/v1/indicators/2")
    ] * 2
    assert len(clock.sleeps) == 1


@_both_calls
async def test_busy_clock_is_given_up_on(
    connect: Connect, call: _Call, method: str
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await call(clock, 1)

    assert _sent(handler.requests) == [(method, b"/api/v1/indicators/1")] * 3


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


@_both_calls
@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (httpx.ConnectError, ConnectionFailed),
        (httpx.ReadTimeout, RequestTimeout),
    ],
)
async def test_network_failure_is_not_retried(
    connect: Connect,
    call: _Call,
    method: str,
    failure: type[httpx.TransportError],
    expected: type[Exception],
) -> None:
    requests: list[httpx.Request] = []

    def fail(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise failure("no connection in this test")

    clock = connect(fail)

    with pytest.raises(expected):
        await call(clock, 1)

    assert _sent(requests) == [(method, b"/api/v1/indicators/1")]


@pytest.mark.parametrize(
    ("arguments", "body"),
    [
        ({"color": "#f00", "blink_ms": 500, "fade_ms": 0}, _ALL_SENT),
        # The order of the keys does not follow that of the arguments.
        ({"fade_ms": 0, "blink_ms": 500, "color": "#f00"}, _ALL_SENT),
        ({"color": "#f00"}, b'{"color":"#FF0000"}'),
        ({"color": None}, b'{"color":null}'),
        ({"blink_ms": 500}, b'{"blinkMs":500}'),
        ({"fade_ms": timedelta(seconds=1)}, b'{"fadeMs":1000}'),
    ],
)
async def test_given_arguments_are_sent(
    connect: Connect, arguments: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, 1, **arguments)

    (request,) = handler.requests
    assert request.read() == body


@pytest.mark.parametrize("indicator", [1, 2, 3])
async def test_indicator_is_set(connect: Connect, indicator: int) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.indicators.set(  # type: ignore[func-returns-value]
            indicator, blink_ms=500
        )
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == f"/api/v1/indicators/{indicator}".encode()
    assert request.url.query == b""
    assert request.read() == b'{"blinkMs":500}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    ("name", "value", "body"),
    [
        ("color", "#f00", b'{"color":"#FF0000"}'),
        ("blink_ms", 500, b'{"blinkMs":500}'),
        ("fade_ms", 900, b'{"fadeMs":900}'),
    ],
)
async def test_unset_argument_is_like_an_omitted_one(
    connect: Connect, name: str, value: object, body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, 1, **{**dict.fromkeys(_ARGUMENTS, UNSET), name: value})

    (request,) = handler.requests
    assert request.read() == body


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        (Color(255, 0, 0), b'"#FF0000"'),
        ("#FF0000", b'"#FF0000"'),
        ("ff0000", b'"#FF0000"'),
        ("#F00", b'"#FF0000"'),
        ("f00", b'"#FF0000"'),
        ([255, 0, 0], b'"#FF0000"'),
        ((255, 0, 0), b'"#FF0000"'),
        (0xFF0000, b'"#FF0000"'),
        (Hsv(120, 100, 100), b'["HSV",120,100,100]'),
        (["HSV", 120, 100, 100], b'["HSV",120,100,100]'),
        # Forms of black, which turns an indicator off.
        (0, b'"#000000"'),
        ("#000", b'"#000000"'),
        (Hsv(120, 100, 0), b'["HSV",120,100,0]'),
    ],
)
async def test_color_is_sent(connect: Connect, color: object, sent: bytes) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, 1, color=color)

    (request,) = handler.requests
    assert request.read() == b'{"color":' + sent + b"}"


@pytest.mark.parametrize(
    "color",
    ["palette", "red", "#FF0000FF", "FF0000FF", True, 1.0, [256, 0, 0]],
)
async def test_invalid_color_is_refused(connect: Connect, color: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="color"):
        await _set(clock, 1, color=color)

    assert handler.requests == []


@pytest.mark.parametrize("form", HSV_FORMS)
@pytest.mark.parametrize("hue", BOUNDS)
async def test_hue_at_a_bound_is_sent(
    connect: Connect, form: HsvForm, hue: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, 1, color=form(hue))

    (request,) = handler.requests
    assert request.read() == f'{{"color":["HSV",{hue},100,100]}}'.encode()


@pytest.mark.parametrize("form", HSV_FORMS)
@pytest.mark.parametrize("hue", BEYOND_BOUNDS)
async def test_hue_beyond_a_bound_is_refused(
    connect: Connect, form: HsvForm, hue: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The Hsv form raises when it is made, the list form when the method gets it.
    with pytest.raises(ValueError, match=HUE_ERROR):
        await _set(clock, 1, color=form(hue))

    assert handler.requests == []


@pytest.mark.parametrize(
    ("name", "key"), [("blink_ms", "blinkMs"), ("fade_ms", "fadeMs")]
)
@pytest.mark.parametrize(
    ("time", "milliseconds"),
    [
        (0, 0),
        (1, 1),
        (65535, 65535),
        (timedelta(0), 0),
        (timedelta(milliseconds=65535), 65535),
    ],
)
async def test_time_is_sent_as_milliseconds(
    connect: Connect, name: str, key: str, time: object, milliseconds: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set(clock, 1, **{name: time})

    (request,) = handler.requests
    assert request.read() == f'{{"{key}":{milliseconds}}}'.encode()


@pytest.mark.parametrize("name", ["blink_ms", "fade_ms"])
@pytest.mark.parametrize(
    "time",
    [
        -1,
        65536,
        timedelta(milliseconds=-1),
        timedelta(milliseconds=65536),
        timedelta(microseconds=500),
        True,
        1.5,
        500.0,
        "500",
        None,
    ],
)
async def test_invalid_time_is_refused(
    connect: Connect, name: str, time: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The error names the argument.
    with pytest.raises(ValueError, match=name):
        await _set(clock, 1, **{name: time})

    assert handler.requests == []


@pytest.mark.parametrize("arguments", [{}, dict.fromkeys(_ARGUMENTS, UNSET)])
async def test_setting_nothing_is_refused(
    connect: Connect, arguments: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="color, blink_ms and fade_ms"):
        await _set(clock, 1, **arguments)

    assert handler.requests == []


@pytest.mark.parametrize("indicator", _NO_INDICATORS)
async def test_setting_no_indicator_is_refused(
    connect: Connect, indicator: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="indicator"):
        await resolve(
            clock.client.indicators.set(
                indicator,  # type: ignore[arg-type]
                color="#FF0000",
                blink_ms=500,
            )
        )

    assert handler.requests == []


async def test_color_refused_by_the_clock_raises(connect: Connect) -> None:
    error = {"code": "validationFailed", "message": "reason", "field": "color"}
    clock = connect(_Clock(httpx.Response(422, json={"error": error})))

    with pytest.raises(InvalidValueError) as caught:
        await _set(clock, 1, color="#FF0000")

    assert caught.value.field == "color"


async def test_busy_clock_gets_the_same_body_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await _set(clock, 1, color="#f00", blink_ms=500, fade_ms=0)

    sent = [
        (request.method, request.headers["Content-Type"], request.read())
        for request in handler.requests
    ]
    assert sent == [("PUT", "application/json", _ALL_SENT)] * 2
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize("content", [b"", b"{}", b'{"ok":false}'])
async def test_invalid_answer_to_setting_raises(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _set(clock, 1, color="#FF0000")
