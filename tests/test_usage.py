"""Tests that the code checked by mypy also does what it says."""

from collections.abc import Awaitable, Callable

import httpx
import pytest
from pydantic import ValidationError

from awtrixng import UNSET, AsyncAwtrixClient, AwtrixClient, ColorValue, Unset
from awtrixng.models.base import _wire_dump
from tests.answers import ESP32_STATE
from tests.clients import ok_answer
from tests.typing import usage

_RED = "#FF0000"
_HSV_RED = ["HSV", 0, 100, 100]
# The method, path and body of each request.
_Sent = list[tuple[str, str, bytes]]

_INDICATORS_SET: _Sent = [
    ("PUT", "/api/v1/indicators/1", b'{"color":"#FF0000","blinkMs":500}'),
    ("PUT", "/api/v1/indicators/2", b'{"color":["HSV",120,100,100],"fadeMs":1000}'),
    ("PUT", "/api/v1/indicators/3", b'{"color":"#0000FF","blinkMs":0,"fadeMs":900}'),
    ("PUT", "/api/v1/indicators/3", b'{"color":null}'),
]
_INDICATORS_CLEARED: _Sent = [
    ("DELETE", f"/api/v1/indicators/{indicator}", b"") for indicator in (1, 2, 3)
]
# The color of the first indicator in the state is copied to the second one.
_INDICATOR_COLOR_COPIED: _Sent = [
    ("GET", "/api/v1/device", b""),
    ("PUT", "/api/v1/indicators/2", b'{"color":"#10A0F0"}'),
]
_BLINKING: list[tuple[ColorValue | Unset | None, bytes]] = [
    (UNSET, b'{"blinkMs":500}'),
    (None, b'{"color":null,"blinkMs":500}'),
    ("#F00", b'{"color":"#FF0000","blinkMs":500}'),
]


class _IndicatorClock:
    """A handler that notes what is sent and answers with the state or success."""

    def __init__(self) -> None:
        self.sent: _Sent = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((request.method, request.url.path, request.read()))
        if request.method == "GET":
            return httpx.Response(200, json=ESP32_STATE)
        return ok_answer()


def _answer_device_reads(request: httpx.Request) -> httpx.Response:
    answers = {
        "/api/v1/device": ESP32_STATE,
        "/api/v1/version": {"version": "1.3.0"},
    }
    return httpx.Response(200, json=answers[request.url.path])


def test_client_can_be_opened() -> None:
    usage.open_clock()


def test_client_takes_all_options() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200))

    usage.open_clock_with_all_options(transport)


async def test_async_client_can_be_opened() -> None:
    await usage.open_async_clock()


async def test_async_client_takes_all_options() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200))

    await usage.open_async_clock_with_all_options(transport)


def test_current_app_is_read() -> None:
    transport = httpx.MockTransport(_answer_device_reads)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        assert usage.current_app(clock) == "Date"


async def test_current_app_is_read_with_the_async_client() -> None:
    transport = httpx.MockTransport(_answer_device_reads)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        assert await usage.current_app_of_async_clock(clock) == "Date"


@pytest.mark.parametrize(
    ("function", "sent"),
    [
        (usage.set_indicators, _INDICATORS_SET),
        (usage.clear_indicators, _INDICATORS_CLEARED),
        (usage.copy_indicator_color, _INDICATOR_COLOR_COPIED),
    ],
)
def test_indicators_are_used(
    function: Callable[[AwtrixClient], None], sent: _Sent
) -> None:
    handler = _IndicatorClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        function(clock)

    assert handler.sent == sent


@pytest.mark.parametrize(
    ("function", "sent"),
    [
        (usage.set_indicators_of_async_clock, _INDICATORS_SET),
        (usage.clear_indicators_of_async_clock, _INDICATORS_CLEARED),
        (usage.copy_indicator_color_of_async_clock, _INDICATOR_COLOR_COPIED),
    ],
)
async def test_indicators_are_used_with_the_async_client(
    function: Callable[[AsyncAwtrixClient], Awaitable[None]], sent: _Sent
) -> None:
    handler = _IndicatorClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await function(clock)

    assert handler.sent == sent


@pytest.mark.parametrize(("color", "body"), _BLINKING)
def test_forwarded_indicator_color_is_sent(
    color: ColorValue | Unset | None, body: bytes
) -> None:
    handler = _IndicatorClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.blink(clock, color)

    assert handler.sent == [("PUT", "/api/v1/indicators/1", body)]


@pytest.mark.parametrize(("color", "body"), _BLINKING)
async def test_forwarded_indicator_color_is_sent_with_the_async_client(
    color: ColorValue | Unset | None, body: bytes
) -> None:
    handler = _IndicatorClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.blink_on_async_clock(clock, color)

    assert handler.sent == [("PUT", "/api/v1/indicators/1", body)]


def test_notification_of_the_example_is_sent() -> None:
    assert _wire_dump(usage.doorbell()) == {
        "text": "Doorbell",
        "icon": "1234",
        "textColor": _RED,
        "hold": True,
        "name": "doorbell",
    }


def test_color_arguments_are_sent() -> None:
    sent = [_wire_dump(item)["textColor"] for item in usage.colors_as_arguments()]

    assert sent == [_RED] * 10 + [_HSV_RED] * 3 + ["palette"]


def test_colors_in_a_list_are_sent() -> None:
    assert _wire_dump(usage.colors_in_a_list()) == {
        "chartColors": [_RED, _RED, _RED, _HSV_RED, _RED, _RED, _HSV_RED]
    }


def test_assigned_color_is_sent() -> None:
    assert _wire_dump(usage.colors_by_assignment()) == {"textColor": _RED}


@pytest.mark.parametrize("notification", usage.durations())
def test_duration_is_sent(notification: usage.Notification) -> None:
    assert _wire_dump(notification) == {"durationMs": 10_000}


@pytest.mark.parametrize("login", usage.logins())
def test_secret_is_sent(login: usage.Login) -> None:
    assert _wire_dump(login, reveal_secrets=True) == {"password": "secret"}


def test_response_color_is_read_and_reused() -> None:
    state = usage.State.model_validate({"textColor": "#FF0000"})

    assert usage.read_color(state) == _RED
    assert _wire_dump(usage.reuse_color(state)) == {"textColor": _RED}


def test_response_color_list_is_reused() -> None:
    state = usage.State.model_validate(
        {"textColor": 0, "chartColors": ["#F00", 0xFF0000]}
    )

    assert _wire_dump(usage.reuse_color_list(state)) == {"chartColors": [_RED, _RED]}


def test_missing_response_color_list_stays_unset() -> None:
    state = usage.State.model_validate({"textColor": 0})

    assert _wire_dump(usage.reuse_color_list(state)) == {}


def test_names_are_sent() -> None:
    assert _wire_dump(usage.names("clock")) == {
        "app": "clock",
        "melody": "doorbell",
        "mp3": "chime",
    }


def test_name_can_be_checked_on_its_own() -> None:
    assert usage.checked_app_name("clock") == "clock"
    with pytest.raises(ValidationError):
        usage.checked_app_name("a b")
