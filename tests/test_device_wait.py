"""Tests for waiting until the clock is online, with both clients."""

import asyncio
import base64
import json
import logging
import math
from typing import Any, cast

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    RequestTimeout,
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

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()
_VERSION = httpx.Response(200, content=b"1.3.0", headers={"Content-Type": "text/plain"})
_REFUSED = httpx.ConnectError("refused")
_SLOW = httpx.ConnectTimeout("slow")
_BUSY = error_answer(503, "serviceBusy", {"Retry-After": "30"})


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


async def test_the_first_answer_ends_the_wait(connect: Connect) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler, **_LOGIN)

    version = await resolve(clock.client.device.wait_until_online())

    assert version == "1.3.0"
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/version"
    assert clock.sleeps == []


async def test_the_request_carries_the_login(connect: Connect) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("Authorization") != f"Basic {_BASIC}":
            return error_answer(401, "unauthorized")
        return httpx.Response(200, content=b"1.3.0")

    clock = connect(handler, **_LOGIN)

    assert await resolve(clock.client.device.wait_until_online()) == "1.3.0"


async def test_a_wrong_password_ends_the_wait_after_one_request(
    connect: Connect,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.headers.get("Authorization") != f"Basic {_BASIC}":
            return error_answer(401, "unauthorized")
        return httpx.Response(200, content=b"1.3.0")

    clock = connect(handler, username="admin", password="wrong")

    with pytest.raises(AuthenticationError):
        await resolve(clock.client.device.wait_until_online())

    assert len(requests) == 1
    assert clock.sleeps == []


async def test_the_version_is_returned_as_it_was_sent(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, content=b"1.3.0\n"))
    clock = _connect_to(connect, handler)

    assert await resolve(clock.client.device.wait_until_online()) == "1.3.0\n"


@pytest.mark.parametrize("error", [_REFUSED, _SLOW], ids=["refused", "timeout"])
async def test_a_failed_attempt_is_followed_by_another(
    connect: Connect, error: Exception
) -> None:
    handler = _Clock(error, error, _VERSION)
    clock = _connect_to(connect, handler)

    version = await resolve(clock.client.device.wait_until_online(interval=2.0))

    assert version == "1.3.0"
    assert len(handler.requests) == 3
    assert clock.sleeps == [2.0, 2.0]


async def test_a_protocol_error_counts_as_a_failed_connection(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.RemoteProtocolError("disconnected"), _VERSION)
    clock = _connect_to(connect, handler)

    assert await resolve(clock.client.device.wait_until_online()) == "1.3.0"
    assert clock.sleeps == [1.0]


async def test_a_busy_clock_is_asked_once_per_attempt(connect: Connect) -> None:
    handler = _Clock(_BUSY, _BUSY, _VERSION)
    clock = _connect_to(connect, handler, max_retries=3)

    version = await resolve(clock.client.device.wait_until_online(interval=1.5))

    assert version == "1.3.0"
    assert len(handler.requests) == 3
    # The Retry-After header of 30 seconds is not used.
    assert clock.sleeps == [1.5, 1.5]


async def test_an_unavailable_clock_is_asked_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "starting"), _VERSION)
    clock = _connect_to(connect, handler)

    assert await resolve(clock.client.device.wait_until_online()) == "1.3.0"
    assert len(handler.requests) == 2


async def test_an_empty_answer_is_not_a_version(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, content=b""), _VERSION)
    clock = _connect_to(connect, handler)

    assert await resolve(clock.client.device.wait_until_online()) == "1.3.0"
    assert clock.sleeps == [1.0]


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "badRequest", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (500, "internal", ApiError),
        (502, "badGateway", ApiError),
        (504, "gatewayTimeout", ApiError),
    ],
)
async def test_other_answers_end_the_wait_with_their_error(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = _connect_to(connect, handler)

    with pytest.raises(error) as raised:
        await resolve(clock.client.device.wait_until_online())

    assert raised.value.status == status
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_an_answer_that_is_not_text_ends_the_wait(connect: Connect) -> None:
    handler = _Clock(httpx.Response(200, content=b"\xff"))
    clock = _connect_to(connect, handler)

    with pytest.raises(InvalidResponseError):
        await resolve(clock.client.device.wait_until_online())

    assert len(handler.requests) == 1


async def test_a_clock_that_stays_away_raises_a_timeout(connect: Connect) -> None:
    handler = _Clock(_REFUSED)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout) as raised:
        await resolve(clock.client.device.wait_until_online(timeout=5.0))

    assert str(raised.value) == "the clock did not come online within 5 seconds"
    assert type(raised.value.__cause__) is ConnectionFailed
    assert len(handler.requests) == 5
    assert clock.sleeps == [1.0] * 5


async def test_the_cause_is_the_last_error(connect: Connect) -> None:
    handler = _Clock(_REFUSED, _BUSY)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout) as raised:
        await resolve(clock.client.device.wait_until_online(timeout=3.0))

    assert type(raised.value.__cause__) is DeviceBusyError


async def test_the_last_pause_ends_at_the_deadline(connect: Connect) -> None:
    handler = _Clock(_REFUSED)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout):
        await resolve(clock.client.device.wait_until_online(timeout=2.5))

    assert clock.sleeps == [1.0, 1.0, 0.5]
    assert clock.clock.now == 1002.5


async def test_attempts_that_time_out_use_the_time_left(connect: Connect) -> None:
    handler = _Clock(_SLOW)
    clock = _connect_to(connect, handler)

    with pytest.raises(RequestTimeout) as raised:
        await resolve(clock.client.device.wait_until_online(timeout=13.0))

    assert type(raised.value.__cause__) is RequestTimeout
    assert handler.timeouts == [5.0, 5.0, 1.0]
    assert clock.sleeps == [1.0, 1.0]
    assert clock.clock.now == 1013.0


@pytest.mark.parametrize(
    ("client_timeout", "timeout", "expected"),
    [(10.0, 120.0, 5.0), (2.0, 120.0, 2.0), (10.0, 3.0, 3.0), (0.5, 0.25, 0.25)],
)
async def test_an_attempt_is_limited_in_every_phase(
    connect: Connect, client_timeout: float, timeout: float, expected: float
) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler, timeout=client_timeout)

    await resolve(clock.client.device.wait_until_online(timeout=timeout))

    (request,) = handler.requests
    assert request.extensions["timeout"] == {
        "connect": expected,
        "read": expected,
        "write": expected,
        "pool": expected,
    }


async def test_a_clock_that_never_goes_away_is_waited_for(connect: Connect) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler)

    version = await resolve(clock.client.device.wait_until_online(wait_for_offline=3.0))

    assert version == "1.3.0"
    assert len(handler.requests) == 4
    assert clock.sleeps == [1.0, 1.0, 1.0]
    assert clock.clock.now == 1003.0


async def test_a_clock_that_goes_away_and_returns_ends_the_wait(
    connect: Connect,
) -> None:
    handler = _Clock(_VERSION, _VERSION, _REFUSED, _REFUSED, _VERSION)
    clock = _connect_to(connect, handler)

    version = await resolve(
        clock.client.device.wait_until_online(wait_for_offline=10.0)
    )

    assert version == "1.3.0"
    assert len(handler.requests) == 5
    assert clock.sleeps == [1.0] * 4


async def test_the_first_answer_after_the_clock_went_away_ends_the_wait(
    connect: Connect,
) -> None:
    handler = _Clock(_SLOW, _VERSION)
    clock = _connect_to(connect, handler)

    await resolve(clock.client.device.wait_until_online(wait_for_offline=10.0))

    assert len(handler.requests) == 2


async def test_a_busy_answer_does_not_count_as_gone(connect: Connect) -> None:
    handler = _Clock(_BUSY, _VERSION)
    clock = _connect_to(connect, handler)

    await resolve(clock.client.device.wait_until_online(wait_for_offline=5.0))

    # The answers before the end of the first phase were ignored.
    assert len(handler.requests) == 6
    assert clock.clock.now == 1005.0


async def test_the_first_phase_counts_for_the_deadline(connect: Connect) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler)

    await resolve(
        clock.client.device.wait_until_online(timeout=4.0, wait_for_offline=3.5)
    )

    assert clock.sleeps == [1.0, 1.0, 1.0, 0.5]


@pytest.mark.parametrize("name", ["timeout", "interval", "wait_for_offline"])
@pytest.mark.parametrize("value", [True, "1", None])
async def test_an_argument_of_the_wrong_type_is_refused(
    connect: Connect, name: str, value: object
) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler)

    with pytest.raises(TypeError, match=name):
        await resolve(clock.client.device.wait_until_online(**{name: value}))

    assert handler.requests == []


@pytest.mark.parametrize("name", ["timeout", "interval"])
@pytest.mark.parametrize("value", [0, -1, math.nan, math.inf])
async def test_a_duration_that_cannot_be_used_is_refused(
    connect: Connect, name: str, value: float
) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler)

    with pytest.raises(ValueError, match=name):
        await resolve(clock.client.device.wait_until_online(**{name: value}))

    assert handler.requests == []


@pytest.mark.parametrize("value", [-1, math.nan, math.inf, 5, 6])
async def test_a_wait_for_offline_that_cannot_be_used_is_refused(
    connect: Connect, value: float
) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler)

    with pytest.raises(ValueError, match="wait_for_offline"):
        await resolve(
            clock.client.device.wait_until_online(timeout=5.0, wait_for_offline=value)
        )

    assert handler.requests == []


async def test_the_arguments_are_keyword_only(connect: Connect) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler)

    with pytest.raises(TypeError):
        await resolve(clock.client.device.wait_until_online(5.0))

    assert handler.requests == []


class _Capabilities(_Clock):
    """A clock that also answers the request for the capabilities."""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/capabilities":
            self.requests.append(request)
            return httpx.Response(200, json=TC002_CAPABILITIES)
        return super().__call__(request)

    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]


async def test_the_capabilities_are_read_again_after_the_wait(
    connect: Connect,
) -> None:
    handler = _Capabilities(_VERSION)
    clock = _connect_to(connect, handler)
    await resolve(clock.client.device.capabilities())
    await resolve(clock.client.device.capabilities())

    await resolve(clock.client.device.wait_until_online())
    await resolve(clock.client.device.capabilities())

    assert handler.paths() == [
        "/api/v1/capabilities",
        "/version",
        "/api/v1/capabilities",
    ]


async def test_the_capabilities_are_kept_if_the_wait_fails(connect: Connect) -> None:
    handler = _Capabilities(_REFUSED)
    clock = _connect_to(connect, handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(RequestTimeout):
        await resolve(clock.client.device.wait_until_online(timeout=2.0))
    await resolve(clock.client.device.capabilities())

    assert handler.paths().count("/api/v1/capabilities") == 1


async def test_a_failed_attempt_is_logged_without_details(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    handler = _Clock(_REFUSED, _BUSY, _VERSION)
    clock = _connect_to(connect, handler, host="secret-clock.invalid", **_LOGIN)

    with caplog.at_level(logging.DEBUG, logger="awtrixng"):
        await resolve(clock.client.device.wait_until_online())

    messages = [record.getMessage() for record in caplog.records]
    assert "waiting for the clock: attempt 1 failed (ConnectionFailed)" in messages
    assert "waiting for the clock: attempt 2 failed (DeviceBusyError)" in messages
    text = json.dumps(messages) + json.dumps(
        [record.args for record in caplog.records], default=str
    )
    for secret in ("secret-clock", "pass-word", "admin", "refused", "Retry-After"):
        assert secret not in text


async def test_a_closed_client_raises_runtime_error(connect: Connect) -> None:
    handler = _Clock(_VERSION)
    clock = _connect_to(connect, handler)
    await clock.close()

    with pytest.raises(RuntimeError):
        await resolve(clock.client.device.wait_until_online())

    assert handler.requests == []


async def test_a_cancelled_wait_is_cancelled() -> None:
    blocked = asyncio.Event()
    never = asyncio.Event()
    clock = AsyncDriver(_Clock(_REFUSED), "clock.invalid")

    async def sleep(delay: float) -> None:
        blocked.set()
        await never.wait()

    clock.client._sleep = sleep
    try:
        task = asyncio.create_task(clock.client.device.wait_until_online())
        await blocked.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        await clock.close()


async def test_a_wait_that_is_cancelled_during_a_request_is_cancelled() -> None:
    entered = asyncio.Event()
    never = asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        entered.set()
        await never.wait()
        return httpx.Response(200, content=b"1.3.0")

    clock = AsyncDriver(cast("Handler", handler), "clock.invalid")
    try:
        task = asyncio.create_task(clock.client.device.wait_until_online())
        await entered.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        await clock.close()
