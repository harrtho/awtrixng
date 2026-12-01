"""Tests that both clients check a requirement before they send a request."""

from typing import Any

import httpx
import pytest

from awtrixng import (
    AuthenticationError,
    ConnectionFailed,
    InvalidResponseError,
    UnsupportedFeatureError,
)
from awtrixng._requests.base import Operation, Requirement, parse_ok
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, error_answer, ok_answer, resolve

_CAPABILITIES = "/api/v1/capabilities"
_REQUIREMENT = Requirement("the gamepad", frozenset({"tc002"}), frozenset({"gamepad"}))
# A request that needs a feature, which stands for those of later routes.
_GUARDED = Operation(
    method="POST", path="/guarded", parse=parse_ok, requires=_REQUIREMENT
)
_FREE = Operation(method="GET", path="/free", parse=parse_ok)

_ESP32 = ESP32_CAPABILITIES
_TC002 = TC002_CAPABILITIES
# A TC002 with scripts switched off.
_NO_GAMEPAD = {**TC002_CAPABILITIES, "gamepad": False}


class _Clock:
    """A handler that answers reads of the capabilities one after the other.

    Everything else succeeds. The paths of all requests are kept.
    """

    def __init__(self, *capabilities: dict[str, Any]) -> None:
        self.capabilities = list(capabilities)
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities.pop(0))
        return ok_answer()


async def test_capabilities_are_read_before_the_request(connect: Connect) -> None:
    handler = _Clock(_TC002)
    clock = connect(handler)

    await clock.send(_GUARDED)

    assert handler.paths == [_CAPABILITIES, "/guarded"]


async def test_cached_capabilities_are_used(connect: Connect) -> None:
    handler = _Clock(_TC002)
    clock = connect(handler)

    await clock.send(_GUARDED)
    await clock.send(_GUARDED)
    await resolve(clock.client.device.capabilities())

    assert handler.paths == [_CAPABILITIES, "/guarded", "/guarded"]


async def test_capabilities_read_by_the_user_are_used(connect: Connect) -> None:
    handler = _Clock(_TC002)
    clock = connect(handler)

    await resolve(clock.client.device.capabilities())
    await clock.send(_GUARDED)

    assert handler.paths == [_CAPABILITIES, "/guarded"]


async def test_request_without_a_requirement_reads_nothing(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await clock.send(_FREE)

    assert handler.paths == ["/free"]


@pytest.mark.parametrize(
    ("answer", "platform"), [(_ESP32, "esp32"), (_NO_GAMEPAD, "tc002")]
)
async def test_unsupported_request_is_not_sent(
    connect: Connect, answer: dict[str, Any], platform: str
) -> None:
    handler = _Clock(answer)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await clock.send(_GUARDED)

    assert (caught.value.feature, caught.value.platform) == ("the gamepad", platform)
    # The answer was just read, so it is not read again.
    assert handler.paths == [_CAPABILITIES]


async def test_requirement_is_checked_before_the_request_is_built(
    connect: Connect,
) -> None:
    handler = _Clock(_ESP32)
    clock = connect(handler)
    # Its body cannot be written, which is noticed when the request is built.
    unwritable = Operation(
        method="POST",
        path="/guarded",
        parse=parse_ok,
        json_body=float("nan"),
        requires=_REQUIREMENT,
    )

    with pytest.raises(UnsupportedFeatureError):
        await clock.send(unwritable)

    assert handler.paths == [_CAPABILITIES]


async def test_cached_capabilities_are_read_again_before_refusing(
    connect: Connect,
) -> None:
    handler = _Clock(_NO_GAMEPAD, _TC002)
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    await clock.send(_GUARDED)
    await clock.send(_GUARDED)

    assert handler.paths == [_CAPABILITIES, _CAPABILITIES, "/guarded", "/guarded"]


async def test_capabilities_are_read_again_only_once_per_request(
    connect: Connect,
) -> None:
    handler = _Clock(_NO_GAMEPAD, _ESP32, _NO_GAMEPAD)
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(UnsupportedFeatureError) as caught:
        await clock.send(_GUARDED)
    # The newer answer counts.
    assert caught.value.platform == "esp32"
    assert handler.paths == [_CAPABILITIES] * 2
    with pytest.raises(UnsupportedFeatureError):
        await clock.send(_GUARDED)

    assert handler.paths == [_CAPABILITIES] * 3


async def test_newer_capabilities_replace_the_cache(connect: Connect) -> None:
    handler = _Clock(_TC002, _ESP32)
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())
    other = Operation(
        method="GET",
        path="/other",
        parse=parse_ok,
        requires=Requirement("a sensor", flags=frozenset({"sensors.light"})),
    )

    await clock.send(other)

    cached = await resolve(clock.client.device.capabilities())
    assert cached.platform.id == "esp32"
    assert handler.paths == [_CAPABILITIES, _CAPABILITIES, "/other"]


async def test_unknown_platform_passes_the_platform_rule(connect: Connect) -> None:
    handler = _Clock({"platform": {"id": "somethingNew"}, "gamepad": True})
    clock = connect(handler)

    await clock.send(_GUARDED)

    assert handler.paths == [_CAPABILITIES, "/guarded"]


@pytest.mark.parametrize(
    ("status", "content", "error"),
    [
        (401, b"", AuthenticationError),
        (200, b"{}", InvalidResponseError),
    ],
)
async def test_unreadable_capabilities_stop_the_request(
    connect: Connect, status: int, content: bytes, error: type[Exception]
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(status, content=content)

    clock = connect(handler)

    with pytest.raises(error):
        await clock.send(_GUARDED)

    assert paths == [_CAPABILITIES]


async def test_unreachable_clock_stops_the_request(connect: Connect) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        raise httpx.ConnectError("refused", request=request)

    clock = connect(handler)

    with pytest.raises(ConnectionFailed):
        await clock.send(_GUARDED)

    assert paths == [_CAPABILITIES]


async def test_busy_clock_is_asked_again_for_both_requests(connect: Connect) -> None:
    answers = [
        error_answer(503, "serviceBusy", {"Retry-After": "3"}),
        httpx.Response(200, json=_TC002),
        error_answer(503, "serviceBusy", {"Retry-After": "4"}),
        ok_answer(),
    ]
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return answers.pop(0)

    clock = connect(handler, max_retries=1)

    await clock.send(_GUARDED)

    assert paths == [_CAPABILITIES, _CAPABILITIES, "/guarded", "/guarded"]
    assert clock.sleeps == [3.0, 4.0]


async def test_closed_client_reads_no_capabilities(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    await clock.close()

    with pytest.raises(RuntimeError, match="closed"):
        await clock.send(_GUARDED)

    assert handler.paths == []
