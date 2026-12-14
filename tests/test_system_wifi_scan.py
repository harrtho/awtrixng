"""Tests for the Wi-Fi scan, with both clients and without a network."""

import asyncio
import math
from typing import Any, cast

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    RequestTimeout,
    UnavailableError,
    WifiNetwork,
)
from tests.answers import TC002_CAPABILITIES
from tests.clients import (
    AsyncDriver,
    Connect,
    FakeClock,
    Handler,
    error_answer,
    resolve,
)

_PATH = b"/api/v1/system/wifi-scan"
_SCANNING = httpx.Response(202, json={"scanning": True})
_NETWORKS = [
    {"ssid": "net-a", "rssi": -52, "enc": True},
    {"ssid": "net-b", "rssi": -78, "enc": False},
]
_FOUND = httpx.Response(200, json=_NETWORKS)
_EMPTY = httpx.Response(200, json=[])
_BUSY = error_answer(503, "serviceBusy", {"Retry-After": "30"})
_SLOW = httpx.ReadTimeout("slow")


class _Clock:
    """A handler that gives one outcome after the other and keeps the requests.

    An outcome is an answer or an error to raise. The last one is repeated. A
    request that times out takes as long as its timeout, as it would on a
    network, which moves the clock of the test.
    """

    def __init__(self, *outcomes: httpx.Response | Exception) -> None:
        self.outcomes = list(outcomes)
        self.requests: list[httpx.Request] = []
        self.timeouts: list[float] = []
        self.fake: FakeClock | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        timeout = request.extensions["timeout"]
        self.timeouts.append(timeout["read"])
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, httpx.TimeoutException) and self.fake is not None:
            self.fake.advance(timeout["read"])
        if isinstance(outcome, Exception):
            raise outcome
        # A new answer each time, as httpx reads the stream of an answer once.
        return httpx.Response(
            outcome.status_code, content=outcome.content, headers=outcome.headers
        )


def _connect_to(connect: Connect, handler: _Clock, **options: Any) -> Any:
    clock = connect(handler, **options)
    handler.fake = clock.clock
    return clock


async def test_a_list_at_once_is_returned_without_a_pause(connect: Connect) -> None:
    handler = _Clock(_FOUND)
    clock = _connect_to(connect, handler)

    networks = await resolve(clock.client.system.wifi_scan())

    assert networks == [WifiNetwork.model_validate(item) for item in _NETWORKS]
    assert all(isinstance(network, WifiNetwork) for network in networks)
    assert clock.sleeps == []
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == _PATH
    assert request.content == b""


async def test_the_request_is_a_get_without_a_query_or_a_body(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING, _FOUND)
    clock = _connect_to(connect, handler)

    await resolve(clock.client.system.wifi_scan())

    for request in handler.requests:
        assert request.method == "GET"
        assert request.url.raw_path == _PATH
        assert request.content == b""
        assert "content-type" not in request.headers


async def test_the_scan_asks_again_while_the_clock_is_scanning(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING, _SCANNING, _FOUND)
    clock = _connect_to(connect, handler)

    networks = await resolve(clock.client.system.wifi_scan(interval=0.5))

    assert len(networks) == 2
    assert len(handler.requests) == 3
    assert clock.sleeps == [0.5, 0.5]


async def test_the_interval_is_one_second_by_default(connect: Connect) -> None:
    handler = _Clock(_SCANNING, _FOUND)
    clock = _connect_to(connect, handler)

    await resolve(clock.client.system.wifi_scan())

    assert clock.sleeps == [1.0]


async def test_an_empty_list_is_returned_at_once(connect: Connect) -> None:
    handler = _Clock(_EMPTY, _FOUND)
    clock = _connect_to(connect, handler)

    assert await resolve(clock.client.system.wifi_scan()) == []

    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_an_empty_list_after_a_scan_is_returned(connect: Connect) -> None:
    handler = _Clock(_SCANNING, _EMPTY)
    clock = _connect_to(connect, handler)

    assert await resolve(clock.client.system.wifi_scan()) == []

    assert len(handler.requests) == 2


async def test_the_order_and_the_duplicates_are_kept(connect: Connect) -> None:
    items = [
        {"ssid": "net-b", "rssi": -80, "enc": True},
        {"ssid": "net-a", "rssi": -40, "enc": False},
        {"ssid": "net-b", "rssi": -80, "enc": True},
    ]
    handler = _Clock(httpx.Response(200, json=items))
    clock = _connect_to(connect, handler)

    networks = await resolve(clock.client.system.wifi_scan())

    assert [network.model_dump() for network in networks] == items


async def test_an_entry_with_more_keys_keeps_them(connect: Connect) -> None:
    item = {"ssid": "net-a", "rssi": -52, "enc": True, "channel": 6}
    clock = _connect_to(connect, _Clock(httpx.Response(200, json=[item])))

    (network,) = await resolve(clock.client.system.wifi_scan())

    assert network.model_extra == {"channel": 6}


async def test_a_scan_that_never_ends_raises_request_timeout(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout) as error:
        await resolve(clock.client.system.wifi_scan(timeout=3.0, interval=1.0))

    assert "the Wi-Fi scan did not finish within 3 seconds" in str(error.value)
    assert "kept answering that it was scanning" in str(error.value)
    assert error.value.__cause__ is None
    assert clock.sleeps == [1.0, 1.0]
    # No request is sent once the time is up, and no sleep leads to nothing.
    assert len(handler.requests) == 3
    assert clock.clock.now == 1002.0


async def test_the_time_of_a_request_counts_against_the_timeout(
    connect: Connect,
) -> None:
    handler = _Clock(_SLOW)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout):
        await resolve(clock.client.system.wifi_scan(timeout=12.0, interval=1.0))

    assert handler.timeouts == [5.0, 5.0]
    assert clock.sleeps == [1.0]
    assert clock.clock.now == 1011.0


async def test_a_request_never_waits_longer_than_five_seconds(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING, _FOUND)
    clock = _connect_to(connect, handler, timeout=60.0)

    await resolve(clock.client.system.wifi_scan(timeout=100.0))

    assert handler.timeouts == [5.0, 5.0]


async def test_a_request_never_waits_longer_than_the_timeout_of_the_client(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING, _FOUND)
    clock = _connect_to(connect, handler, timeout=2.0)

    await resolve(clock.client.system.wifi_scan(timeout=100.0))

    assert handler.timeouts == [2.0, 2.0]


async def test_the_timeout_of_a_request_shrinks_near_the_deadline(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout):
        await resolve(clock.client.system.wifi_scan(timeout=7.0, interval=3.0))

    assert handler.timeouts == [5.0, 4.0, 1.0]
    assert clock.sleeps == [3.0, 3.0]


@pytest.mark.parametrize("error", [_SLOW, httpx.ConnectTimeout("slow")])
async def test_a_request_that_times_out_is_put_up_with(
    connect: Connect, error: Exception
) -> None:
    handler = _Clock(error, error, _FOUND)
    clock = _connect_to(connect, handler)

    networks = await resolve(clock.client.system.wifi_scan())

    assert len(networks) == 2
    assert len(handler.requests) == 3
    assert clock.sleeps == [1.0, 1.0]


async def test_a_busy_clock_is_put_up_with_and_asked_once_per_attempt(
    connect: Connect,
) -> None:
    handler = _Clock(_BUSY, _BUSY, _FOUND)
    clock = _connect_to(connect, handler, max_retries=3)

    networks = await resolve(clock.client.system.wifi_scan(interval=1.5))

    assert len(networks) == 2
    assert len(handler.requests) == 3
    # The Retry-After header of 30 seconds is not used.
    assert clock.sleeps == [1.5, 1.5]


async def test_an_unavailable_clock_is_put_up_with(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "starting"), _FOUND)
    clock = _connect_to(connect, handler)

    assert len(await resolve(clock.client.system.wifi_scan())) == 2


async def test_the_last_error_that_was_put_up_with_is_the_cause(
    connect: Connect,
) -> None:
    handler = _Clock(_BUSY, _SLOW)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout) as error:
        await resolve(clock.client.system.wifi_scan(timeout=4.0, interval=1.0))

    assert isinstance(error.value.__cause__, RequestTimeout)
    assert "kept answering" not in str(error.value)


async def test_a_scan_after_an_error_that_runs_out_of_time_has_no_cause(
    connect: Connect,
) -> None:
    handler = _Clock(_SLOW, _SCANNING)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout) as error:
        await resolve(clock.client.system.wifi_scan(timeout=8.0, interval=1.0))

    assert error.value.__cause__ is None
    assert "kept answering that it was scanning" in str(error.value)


async def test_a_busy_clock_at_the_end_is_the_cause(connect: Connect) -> None:
    handler = _Clock(_BUSY)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout) as error:
        await resolve(clock.client.system.wifi_scan(timeout=2.5, interval=1.0))

    cause = error.value.__cause__
    assert isinstance(cause, DeviceBusyError)
    assert isinstance(cause, UnavailableError)


async def test_a_scan_that_is_followed_by_an_error_keeps_asking(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING, _BUSY, _SCANNING, _FOUND)
    clock = _connect_to(connect, handler)

    assert len(await resolve(clock.client.system.wifi_scan())) == 2
    assert len(handler.requests) == 4


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "badRequest", ApiError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", ApiError),
        (405, "methodNotAllowed", ApiError),
        (500, "internal", ApiError),
        (502, "badGateway", ApiError),
        (504, "gatewayTimeout", ApiError),
    ],
)
async def test_other_answers_end_the_scan_with_their_error(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code), _FOUND)
    clock = _connect_to(connect, handler)

    with pytest.raises(error) as raised:
        await resolve(clock.client.system.wifi_scan())

    assert raised.value.status == status
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_failed_connection_ends_the_scan(connect: Connect) -> None:
    handler = _Clock(httpx.ConnectError("refused"), _FOUND)
    clock = _connect_to(connect, handler)

    with pytest.raises(ConnectionFailed):
        await resolve(clock.client.system.wifi_scan())

    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_an_error_after_a_scan_ends_the_scan(connect: Connect) -> None:
    handler = _Clock(_SCANNING, error_answer(401, "unauthorized"), _FOUND)
    clock = _connect_to(connect, handler)

    with pytest.raises(AuthenticationError):
        await resolve(clock.client.system.wifi_scan())

    assert len(handler.requests) == 2


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(202, json={"scanning": False}),
        httpx.Response(202, json={}),
        httpx.Response(202, json={"scanning": 1}),
        httpx.Response(202, json=[]),
        httpx.Response(202, json=None),
        httpx.Response(202, content=b""),
        httpx.Response(202, content=b"not json"),
        httpx.Response(200, json={"scanning": True}),
        httpx.Response(200, json=None),
        httpx.Response(200, json="net-secret"),
        httpx.Response(200, content=b""),
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, json=[{"ssid": "net-secret", "rssi": -50, "enc": 1}]),
        httpx.Response(200, json=[{"ssid": "net-secret", "rssi": "x", "enc": True}]),
        httpx.Response(200, json=["net-secret"]),
        httpx.Response(200, json=[None]),
    ],
)
async def test_an_answer_that_is_not_valid_raises_invalid_response_error(
    connect: Connect, answer: httpx.Response
) -> None:
    handler = _Clock(answer, _FOUND)
    clock = _connect_to(connect, handler)

    with pytest.raises(InvalidResponseError) as error:
        await resolve(clock.client.system.wifi_scan())

    assert "net-secret" not in str(error.value)
    assert "net-secret" not in repr(error.value)
    assert len(handler.requests) == 1


async def test_an_entry_without_signal_and_encryption_is_kept(
    connect: Connect,
) -> None:
    items = [{"ssid": "net-a"}, {"ssid": "net-b", "rssi": -60, "enc": False}]
    clock = _connect_to(connect, _Clock(httpx.Response(200, json=items)))

    networks = await resolve(clock.client.system.wifi_scan())

    assert [network.ssid for network in networks] == ["net-a", "net-b"]
    assert networks[0].rssi is None
    assert networks[0].enc is None


async def test_one_malformed_entry_fails_the_whole_list_without_a_retry(
    connect: Connect,
) -> None:
    items = [
        {"ssid": "net-secret", "rssi": -50, "enc": True},
        {"ssid": "net-secret", "rssi": "weak", "enc": True},
    ]
    handler = _Clock(httpx.Response(200, json=items), _FOUND)
    clock = _connect_to(connect, handler)

    with pytest.raises(InvalidResponseError) as error:
        await resolve(clock.client.system.wifi_scan())

    assert "net-secret" not in str(error.value)
    # A new request would start a new scan, so none is sent.
    assert len(handler.requests) == 1


async def test_the_cached_capabilities_are_neither_asked_for_nor_dropped(
    connect: Connect,
) -> None:
    requests: list[httpx.Request] = []
    answers = [_SCANNING, _BUSY, _FOUND]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/v1/capabilities":
            return httpx.Response(200, json=TC002_CAPABILITIES)
        answer = answers.pop(0)
        return httpx.Response(
            answer.status_code, content=answer.content, headers=answer.headers
        )

    clock = connect(handler)
    first = await resolve(clock.client.device.capabilities())
    cached = clock.client._capability_cache.value
    assert cached is not None

    await resolve(clock.client.system.wifi_scan())

    assert clock.client._capability_cache.value is cached
    assert first == cached
    paths = [request.url.path for request in requests]
    assert paths.count("/api/v1/capabilities") == 1
    assert paths.count("/api/v1/system/wifi-scan") == 3


async def test_no_capabilities_are_asked_for_with_an_empty_cache(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING, _FOUND)
    clock = _connect_to(connect, handler)

    await resolve(clock.client.system.wifi_scan())

    assert {request.url.path.encode() for request in handler.requests} == {_PATH}
    assert clock.client._capability_cache.value is None


_BAD_ARGUMENTS = [
    ("timeout", True, TypeError),
    ("timeout", "30", TypeError),
    ("timeout", None, TypeError),
    ("timeout", 0, ValueError),
    ("timeout", -1.0, ValueError),
    ("timeout", math.nan, ValueError),
    ("timeout", math.inf, ValueError),
    ("interval", True, TypeError),
    ("interval", "1", TypeError),
    ("interval", 0, ValueError),
    ("interval", -0.5, ValueError),
    ("interval", math.nan, ValueError),
    ("interval", math.inf, ValueError),
]


@pytest.mark.parametrize(("name", "value", "error"), _BAD_ARGUMENTS)
async def test_an_argument_that_cannot_be_used_is_refused_before_a_request(
    connect: Connect, name: str, value: object, error: type[Exception]
) -> None:
    handler = _Clock(_FOUND)
    clock = _connect_to(connect, handler)

    with pytest.raises(error, match=name):
        await resolve(clock.client.system.wifi_scan(**{name: value}))

    assert handler.requests == []
    assert clock.sleeps == []


async def test_the_arguments_can_only_be_given_by_keyword(connect: Connect) -> None:
    clock = connect(_Clock(_FOUND))

    with pytest.raises(TypeError):
        await resolve(clock.client.system.wifi_scan(30.0))  # type: ignore[call-arg]


async def test_a_closed_client_raises_runtime_error(connect: Connect) -> None:
    handler = _Clock(_FOUND)
    clock = _connect_to(connect, handler)
    await clock.close()

    with pytest.raises(RuntimeError):
        await resolve(clock.client.system.wifi_scan())

    assert handler.requests == []


async def test_two_scans_one_after_the_other_each_send_their_requests(
    connect: Connect,
) -> None:
    handler = _Clock(_SCANNING, _FOUND, _SCANNING, _EMPTY)
    clock = _connect_to(connect, handler)

    first = await resolve(clock.client.system.wifi_scan())
    second = await resolve(clock.client.system.wifi_scan())

    assert len(first) == 2
    assert second == []
    assert len(handler.requests) == 4


async def test_a_scan_that_is_cancelled_during_a_pause_is_cancelled() -> None:
    blocked = asyncio.Event()
    never = asyncio.Event()
    clock = AsyncDriver(_Clock(_SCANNING), "clock.invalid")

    async def sleep(delay: float) -> None:
        blocked.set()
        await never.wait()

    clock.client._sleep = sleep
    try:
        task = asyncio.create_task(clock.client.system.wifi_scan())
        await blocked.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        await clock.close()


async def test_a_scan_that_is_cancelled_during_a_request_is_cancelled() -> None:
    entered = asyncio.Event()
    never = asyncio.Event()
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        entered.set()
        await never.wait()
        return _FOUND

    clock = AsyncDriver(cast("Handler", handler), "clock.invalid")
    try:
        task = asyncio.create_task(clock.client.system.wifi_scan())
        await entered.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        await clock.close()

    # No request is sent to clean up after the cancellation.
    assert len(requests) == 1
