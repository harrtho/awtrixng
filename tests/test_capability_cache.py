"""Tests for reading the capabilities of a clock and keeping them."""

import json

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    Capabilities,
    InvalidResponseError,
)
from awtrixng._requests.capabilities import CapabilityCache
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, error_answer, resolve

_ESP32 = Capabilities.model_validate_json(json.dumps(ESP32_CAPABILITIES))
_TC002 = Capabilities.model_validate_json(json.dumps(TC002_CAPABILITIES))


class _Clock:
    """A handler that gives one answer after the other and keeps the requests."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0)


def _esp32() -> httpx.Response:
    return httpx.Response(200, json=ESP32_CAPABILITIES)


def _tc002() -> httpx.Response:
    return httpx.Response(200, json=TC002_CAPABILITIES)


def test_new_cache_is_empty() -> None:
    assert CapabilityCache().value is None


def test_cache_keeps_an_answer() -> None:
    cache = CapabilityCache()
    cache.keeper()(_ESP32)

    assert cache.value is _ESP32


def test_later_answer_replaces_the_cached_one() -> None:
    cache = CapabilityCache()
    cache.keeper()(_ESP32)
    cache.keeper()(_TC002)

    assert cache.value is _TC002


def test_dropped_cache_is_empty() -> None:
    cache = CapabilityCache()
    cache.keeper()(_ESP32)
    cache.drop()

    assert cache.value is None


def test_answer_to_a_request_from_before_a_drop_is_not_cached() -> None:
    cache = CapabilityCache()
    keep = cache.keeper()
    cache.drop()
    keep(_ESP32)

    assert cache.value is None


def test_answer_to_a_request_from_after_a_drop_is_cached() -> None:
    cache = CapabilityCache()
    cache.drop()
    cache.keeper()(_ESP32)

    assert cache.value is _ESP32


async def test_capabilities_are_read(connect: Connect) -> None:
    handler = _Clock(_tc002())
    clock = connect(handler)

    capabilities = await resolve(clock.client.device.capabilities())

    assert capabilities == _TC002
    (request,) = handler.requests
    assert request.method == "GET"
    # The raw path would also show a query.
    assert request.url.raw_path == b"/api/v1/capabilities"
    assert "Content-Type" not in request.headers
    assert request.read() == b""


async def test_capabilities_are_read_with_the_login(connect: Connect) -> None:
    handler = _Clock(_tc002())
    clock = connect(handler, username="admin", password="pass-word")

    await resolve(clock.client.device.capabilities())

    assert handler.requests[0].headers["Authorization"].startswith("Basic ")


async def test_capabilities_are_read_once(connect: Connect) -> None:
    handler = _Clock(_esp32())
    clock = connect(handler)

    first = await resolve(clock.client.device.capabilities())
    second = await resolve(clock.client.device.capabilities())

    assert first == second == _ESP32
    assert len(handler.requests) == 1


async def test_capabilities_can_be_read_again(connect: Connect) -> None:
    handler = _Clock(_esp32(), _tc002())
    clock = connect(handler)

    await resolve(clock.client.device.capabilities())
    refreshed = await resolve(clock.client.device.capabilities(refresh=True))
    cached = await resolve(clock.client.device.capabilities())

    assert refreshed == cached == _TC002
    assert len(handler.requests) == 2


async def test_first_read_can_ask_for_a_refresh(connect: Connect) -> None:
    handler = _Clock(_esp32())
    clock = connect(handler)

    await resolve(clock.client.device.capabilities(refresh=True))
    await resolve(clock.client.device.capabilities())

    assert len(handler.requests) == 1


async def test_changing_the_result_does_not_change_the_cache(
    connect: Connect,
) -> None:
    clock = connect(_Clock(_esp32()))

    first = await resolve(clock.client.device.capabilities())
    first.platform.id = "changed"
    first.audio.rtttl = False
    assert first.effects is not None
    first.effects.clear()
    second = await resolve(clock.client.device.capabilities())
    second.platform.id = "changed"

    assert await resolve(clock.client.device.capabilities()) == _ESP32


async def test_every_client_has_its_own_cache(connect: Connect) -> None:
    first = connect(_Clock(_esp32()))
    second = connect(_Clock(_tc002()))

    assert await resolve(first.client.device.capabilities()) == _ESP32
    assert await resolve(second.client.device.capabilities()) == _TC002


@pytest.mark.parametrize(
    ("status", "content", "error"),
    [
        (401, b"", AuthenticationError),
        (405, b"", ApiError),
        (200, b"{}", InvalidResponseError),
        (200, b"<html></html>", InvalidResponseError),
    ],
)
async def test_failed_read_caches_nothing(
    connect: Connect, status: int, content: bytes, error: type[Exception]
) -> None:
    handler = _Clock(httpx.Response(status, content=content), _esp32())
    clock = connect(handler)

    with pytest.raises(error):
        await resolve(clock.client.device.capabilities())

    assert await resolve(clock.client.device.capabilities()) == _ESP32
    assert len(handler.requests) == 2


async def test_failed_refresh_keeps_the_cache(connect: Connect) -> None:
    handler = _Clock(_esp32(), error_answer(500, "internalError"))
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(ApiError):
        await resolve(clock.client.device.capabilities(refresh=True))

    assert await resolve(clock.client.device.capabilities()) == _ESP32
    assert len(handler.requests) == 2


async def test_busy_clock_is_asked_for_its_capabilities_again(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), _esp32())
    clock = connect(handler)

    assert await resolve(clock.client.device.capabilities()) == _ESP32
    assert clock.sleeps == [2.0]
