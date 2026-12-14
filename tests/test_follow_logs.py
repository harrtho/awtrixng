"""Tests for following the log with ``device.follow_logs``, on both clients.

A fake log with the semantics of the firmware stands in for the clock, and the
clients sleep on a clock of the test, so nothing waits. A test takes exactly the
lines that it needs, as an iterator that is asked for more would poll for ever.
"""

import asyncio
import inspect
import math
from collections.abc import Callable
from contextlib import aclosing, closing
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
    NotFoundError,
    RequestTimeout,
    UnavailableError,
)
from awtrixng._following import TOLERATED
from tests.clients import (
    AsyncDriver,
    Connect,
    FakeClock,
    Handler,
    SyncDriver,
    error_answer,
)
from tests.logs_device import FakeLog

_PATH = b"/api/v1/logs"

# What a request does apart from letting the log answer: it changes the log, or
# it answers with something else, or it raises an error.
Step = Callable[["_Device"], httpx.Response | Exception | None]


def nothing(device: "_Device") -> None:
    """A step that leaves the log as it is."""


def append(count: int) -> Step:
    """Return a step that adds lines to the log, and then lets it answer."""

    def step(device: "_Device") -> None:
        device.log.extend(count)

    return step


def restart(count: int = 0) -> Step:
    """Return a step that restarts the program, and then logs ``count`` lines."""

    def step(device: "_Device") -> None:
        device.log.restart()
        for index in range(count):
            device.log.append(f"boot {index + 1}")

    return step


def fail(outcome: Callable[[], httpx.Response | Exception]) -> Step:
    """Return a step that answers with something else than the log."""

    def step(device: "_Device") -> httpx.Response | Exception:
        return outcome()

    return step


def refuse() -> Step:
    return fail(lambda: httpx.ConnectError("refused"))


class _Device:
    """A clock whose log is a ``FakeLog``, and that follows a script.

    The step of a request, if there is one, runs before the log answers, and can
    change the log or put an answer or an error in its place.
    """

    def __init__(self, *script: Step, lines: int = 0) -> None:
        self.log = FakeLog()
        self.log.extend(lines)
        self.script = list(script)
        self.requests: list[httpx.Request] = []
        self.timeouts: list[float] = []
        self.fake: FakeClock | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        timeout = request.extensions["timeout"]["read"]
        self.timeouts.append(timeout)
        if self.script:
            result = self.script.pop(0)(self)
            if isinstance(result, httpx.TimeoutException) and self.fake is not None:
                # A request that times out takes as long as its timeout.
                self.fake.advance(timeout)
            if isinstance(result, Exception):
                raise result
            if result is not None:
                return result
        after = int(request.url.params.get("after", "0"))
        newest, lines = self.log.answer(after)
        return httpx.Response(200, json={"next": newest, "lines": lines})

    @property
    def afters(self) -> list[int]:
        """The ``after`` of every request."""
        return [int(request.url.params.get("after", "0")) for request in self.requests]


def _start(connect: Connect, device: _Device, **options: Any) -> Any:
    clock = connect(device, **options)
    device.fake = clock.clock
    return clock


async def _next(lines: Any) -> str:
    if hasattr(lines, "__anext__"):
        return cast("str", await lines.__anext__())
    try:
        return cast("str", next(lines))
    except StopIteration:
        # A coroutine cannot raise StopIteration.
        raise StopAsyncIteration from None


async def _take(lines: Any, count: int) -> list[str]:
    return [await _next(lines) for _ in range(count)]


async def _close(lines: Any) -> None:
    if hasattr(lines, "aclose"):
        await lines.aclose()
    else:
        lines.close()


async def _finished(lines: Any) -> bool:
    """Tell whether the iterator has ended, which is what follows an error."""
    try:
        await _next(lines)
    except StopAsyncIteration:
        return True
    return False


def _numbered(first: int, last: int) -> list[str]:
    return [f"line {number}" for number in range(first, last + 1)]


# The first request and the history.


async def test_the_first_request_asks_for_every_line_and_gives_the_history(
    connect: Connect,
) -> None:
    device = _Device(lines=3)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 3) == _numbered(1, 3)

    (request,) = device.requests
    assert request.method == "GET"
    assert request.url.raw_path == _PATH
    assert request.content == b""
    await _close(lines)


async def test_nothing_is_sent_before_the_first_line_is_asked_for(
    connect: Connect,
) -> None:
    device = _Device(lines=3)
    clock = _start(connect, device)

    lines = clock.client.device.follow_logs()

    assert device.requests == []
    await _close(lines)
    assert device.requests == []
    assert clock.sleeps == []


async def test_there_is_no_pause_before_the_first_request(connect: Connect) -> None:
    device = _Device(lines=2)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(interval=7.0)

    await _take(lines, 2)

    assert clock.sleeps == []
    assert clock.clock.now == 1000.0
    await _close(lines)


async def test_the_iterator_is_a_generator_of_the_kind_of_the_client(
    connect: Connect,
) -> None:
    clock = _start(connect, _Device())
    lines = clock.client.device.follow_logs()

    if isinstance(clock, SyncDriver):
        assert inspect.isgenerator(lines)
        assert not inspect.iscoroutine(lines)
    else:
        assert inspect.isasyncgen(lines)
        assert not inspect.iscoroutine(lines)
    await _close(lines)


async def test_without_history_the_first_lines_are_not_given(
    connect: Connect,
) -> None:
    device = _Device(nothing, append(2), lines=5)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(history=False)

    assert await _take(lines, 2) == ["line 6", "line 7"]

    assert device.afters == [0, 0]
    assert clock.sleeps == [1.0]
    await _close(lines)


async def test_without_history_of_an_empty_log_the_first_lines_come(
    connect: Connect,
) -> None:
    device = _Device(nothing, append(2))
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(history=False)

    assert await _take(lines, 2) == ["line 1", "line 2"]

    assert device.afters == [0, 0]
    await _close(lines)


async def test_with_history_the_lines_of_the_first_answer_come_first(
    connect: Connect,
) -> None:
    device = _Device(nothing, append(2), lines=5)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(history=True)

    assert await _take(lines, 7) == _numbered(1, 7)
    await _close(lines)


# Pauses and requests.


@pytest.mark.parametrize("interval", [1.0, 0.25, 30])
async def test_the_pause_after_a_round_is_the_interval(
    connect: Connect, interval: float
) -> None:
    device = _Device(nothing, nothing, append(1), lines=1)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(interval)

    assert await _take(lines, 2) == ["line 1", "line 2"]

    assert clock.sleeps == [interval, interval]
    assert len(device.requests) == 3
    await _close(lines)


async def test_the_interval_is_a_keyword_as_well(connect: Connect) -> None:
    device = _Device(nothing, append(1), lines=1)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(interval=3.0)

    await _take(lines, 2)

    assert clock.sleeps == [3.0]
    await _close(lines)


async def test_the_lines_of_a_page_are_given_before_the_next_request(
    connect: Connect,
) -> None:
    device = _Device(lines=5)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    await _take(lines, 4)

    assert len(device.requests) == 1
    assert clock.sleeps == []
    await _close(lines)


async def test_an_unchanged_log_gives_nothing_and_asks_for_the_overlap(
    connect: Connect,
) -> None:
    device = _Device(nothing, nothing, append(1), lines=20)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 21) == _numbered(1, 21)

    assert device.afters == [0, 12, 12]
    await _close(lines)


async def test_a_log_that_is_empty_is_asked_from_the_start(connect: Connect) -> None:
    device = _Device(nothing, nothing, append(1))
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 1) == ["line 1"]

    assert device.afters == [0, 0, 0]
    await _close(lines)


async def test_identical_lines_are_not_taken_for_one(connect: Connect) -> None:
    def more(device: _Device) -> None:
        device.log.append("same")
        device.log.append("same")

    device = _Device(nothing, more)
    for _ in range(3):
        device.log.append("same")
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 5) == ["same"] * 5
    await _close(lines)


async def test_a_huge_page_is_given_completely(connect: Connect) -> None:
    device = _Device(nothing, append(1))
    device.log = FakeLog(capacity=5000)
    device.log.extend(5000)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 5001) == _numbered(1, 5001)

    assert device.afters == [0, 4992]
    await _close(lines)


# A restart of the clock.


async def test_a_restart_to_lower_numbers_gives_the_new_lines_at_once(
    connect: Connect,
) -> None:
    device = _Device(nothing, restart(2), lines=20)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 22) == [*_numbered(1, 20), "boot 1", "boot 2"]

    assert device.afters == [0, 12, 0]
    assert clock.sleeps == [1.0]
    await _close(lines)


async def test_a_restart_to_higher_numbers_gives_all_the_new_lines(
    connect: Connect,
) -> None:
    device = _Device(nothing, restart(12), lines=5)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    boot = [f"boot {number}" for number in range(1, 13)]
    assert await _take(lines, 17) == [*_numbered(1, 5), *boot]

    assert device.afters == [0, 0, 0]
    assert clock.sleeps == [1.0]
    await _close(lines)


async def test_a_restart_to_an_empty_log_goes_on(connect: Connect) -> None:
    device = _Device(nothing, restart(0), nothing, append(2), lines=20)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 22) == [*_numbered(1, 20), "line 1", "line 2"]

    assert device.afters == [0, 12, 0, 0]
    assert clock.sleeps == [1.0, 1.0]
    await _close(lines)


async def test_a_restart_gives_the_new_lines_without_history_as_well(
    connect: Connect,
) -> None:
    device = _Device(nothing, restart(3), lines=20)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(history=False)

    assert await _take(lines, 3) == ["boot 1", "boot 2", "boot 3"]
    await _close(lines)


async def test_a_wrap_of_the_numbers_is_a_restart(connect: Connect) -> None:
    def wrap(device: _Device) -> None:
        device.log.newest = 1
        device.log.lines = ["wrapped"]

    device = _Device(nothing, wrap)
    device.log.newest = 2**32 - 1
    device.log.lines = ["x", "y", "z"]
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 4) == ["x", "y", "z", "wrapped"]

    assert device.afters == [0, 2**32 - 4, 0]
    await _close(lines)


async def test_a_retry_during_a_restart_asks_for_all_lines_again(
    connect: Connect,
) -> None:
    device = _Device(nothing, restart(2), refuse(), lines=20)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 22) == [*_numbered(1, 20), "boot 1", "boot 2"]

    assert device.afters == [0, 12, 0, 0]
    assert clock.sleeps == [1.0, 1.0]
    await _close(lines)


# Lines that the clock dropped.


async def test_lines_that_the_ring_dropped_are_not_invented(connect: Connect) -> None:
    device = _Device(nothing, append(100), lines=10)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 44) == [*_numbered(1, 10), *_numbered(77, 110)]

    assert device.afters == [0, 2]
    await _close(lines)


async def test_a_page_that_still_overlaps_a_little_gives_no_line_twice(
    connect: Connect,
) -> None:
    device = _Device(nothing, append(30), lines=40)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 64) == _numbered(7, 70)
    await _close(lines)


# Errors that are put up with.


@pytest.mark.parametrize(
    "outcome",
    [
        lambda: httpx.ConnectError("refused"),
        lambda: httpx.ReadTimeout("slow"),
        lambda: error_answer(503, "serviceBusy", {"Retry-After": "30"}),
        lambda: error_answer(503, "unavailable"),
    ],
    ids=["connection", "timeout", "busy", "unavailable"],
)
async def test_an_error_that_is_put_up_with_is_retried_after_the_interval(
    connect: Connect, outcome: Callable[[], httpx.Response | Exception]
) -> None:
    device = _Device(nothing, fail(outcome), fail(outcome), append(1), lines=1)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(interval=2.0)

    assert await _take(lines, 2) == ["line 1", "line 2"]

    # A busy clock is not asked again within a request: one request per round.
    assert len(device.requests) == 4
    assert clock.sleeps == [2.0, 2.0, 2.0]
    await _close(lines)


async def test_each_kind_of_error_is_put_up_with_in_turn(connect: Connect) -> None:
    device = _Device(
        refuse(),
        fail(lambda: httpx.ReadTimeout("slow")),
        fail(lambda: error_answer(503, "serviceBusy")),
        append(2),
    )
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    assert await _take(lines, 2) == ["line 1", "line 2"]

    assert clock.sleeps == [1.0, 1.0, 1.0]
    await _close(lines)


async def test_the_outage_that_lasts_too_long_raises_a_timeout(
    connect: Connect,
) -> None:
    device = _Device(nothing, *[refuse() for _ in range(20)], lines=1)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(reconnect_timeout=5.0)
    assert await _take(lines, 1) == ["line 1"]

    with pytest.raises(RequestTimeout) as caught:
        await _next(lines)

    assert isinstance(caught.value.__cause__, ConnectionFailed)
    assert str(caught.value) == "the clock could not be reached for 5 seconds"
    # The first failure starts the time: it fails at once and four times more.
    assert len(device.requests) == 6
    assert clock.sleeps == [1.0] * 5
    assert await _finished(lines)
    assert len(device.requests) == 6
    await _close(lines)


async def test_the_cause_of_the_timeout_is_the_last_error(connect: Connect) -> None:
    device = _Device(
        nothing,
        refuse(),
        fail(lambda: error_answer(503, "serviceBusy")),
        fail(lambda: error_answer(503, "serviceBusy")),
        lines=1,
    )
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(reconnect_timeout=3.0)
    await _take(lines, 1)

    with pytest.raises(RequestTimeout) as caught:
        await _next(lines)

    assert isinstance(caught.value.__cause__, DeviceBusyError)
    await _close(lines)


async def test_an_answer_ends_the_outage_and_the_next_one_starts_again(
    connect: Connect,
) -> None:
    device = _Device(
        nothing,
        refuse(),
        refuse(),
        nothing,
        refuse(),
        refuse(),
        append(1),
        lines=1,
    )
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(reconnect_timeout=3.0)

    assert await _take(lines, 2) == ["line 1", "line 2"]
    await _close(lines)


async def test_without_a_limit_the_iterator_waits_for_ever(connect: Connect) -> None:
    device = _Device(nothing, *[refuse() for _ in range(500)], append(1), lines=1)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(reconnect_timeout=None)

    assert await _take(lines, 2) == ["line 1", "line 2"]

    assert len(device.requests) == 502
    await _close(lines)


async def test_the_timeout_of_a_request_is_short_and_shrinks_with_the_outage(
    connect: Connect,
) -> None:
    device = _Device(nothing, refuse(), append(1), lines=1)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs(reconnect_timeout=3.0)

    await _take(lines, 2)

    assert device.timeouts == [5.0, 5.0, 2.0]
    await _close(lines)


async def test_the_timeout_of_the_client_limits_the_timeout_of_a_request(
    connect: Connect,
) -> None:
    device = _Device(nothing, append(1), lines=1)
    clock = _start(connect, device, timeout=2.0)
    lines = clock.client.device.follow_logs()

    await _take(lines, 2)

    assert device.timeouts == [2.0, 2.0]
    await _close(lines)


# Errors that end the iterator.


@pytest.mark.parametrize(
    ("outcome", "error"),
    [
        (lambda: error_answer(401, "unauthorized"), AuthenticationError),
        (lambda: error_answer(403, "forbidden"), ForbiddenError),
        (lambda: error_answer(404, "notFound"), NotFoundError),
        (lambda: error_answer(500, "internal"), ApiError),
        (lambda: httpx.Response(200, content=b"not json"), InvalidResponseError),
        (
            lambda: httpx.Response(200, json={"next": 1, "lines": ["a", "b"]}),
            InvalidResponseError,
        ),
    ],
    ids=["401", "403", "404", "500", "not JSON", "more lines than the number"],
)
async def test_any_other_error_is_raised_at_once(
    connect: Connect,
    outcome: Callable[[], httpx.Response | Exception],
    error: type[Exception],
) -> None:
    device = _Device(nothing, fail(outcome), lines=1)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()
    await _take(lines, 1)

    with pytest.raises(error):
        await _next(lines)

    assert len(device.requests) == 2
    assert clock.sleeps == [1.0]
    assert await _finished(lines)
    assert len(device.requests) == 2
    await _close(lines)


async def test_an_error_on_the_first_request_is_raised_without_a_pause(
    connect: Connect,
) -> None:
    device = _Device(fail(lambda: error_answer(401, "unauthorized")))
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()

    with pytest.raises(AuthenticationError):
        await _next(lines)

    assert clock.sleeps == []
    await _close(lines)


@pytest.mark.parametrize(
    "error", [ConnectionFailed, RequestTimeout, UnavailableError, DeviceBusyError]
)
def test_the_errors_that_are_put_up_with_are_those_of_the_clock(
    error: type[Exception],
) -> None:
    assert issubclass(error, TOLERATED)


async def test_the_client_is_usable_after_an_error(connect: Connect) -> None:
    device = _Device(fail(lambda: error_answer(401, "unauthorized")), lines=2)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()
    with pytest.raises(AuthenticationError):
        await _next(lines)

    again = clock.client.device.follow_logs()

    assert await _take(again, 2) == ["line 1", "line 2"]
    await _close(again)


async def test_the_client_is_usable_while_the_iterator_waits_for_its_consumer(
    connect: Connect,
) -> None:
    device = _Device(lines=3)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()
    await _take(lines, 1)

    logs: Any = clock.client.device.logs
    page = logs()
    if inspect.isawaitable(page):
        page = await page

    assert page.next == 3
    await _close(lines)


# The arguments.


_BAD_NUMBERS: list[tuple[Any, type[Exception]]] = [
    (True, TypeError),
    ("1", TypeError),
    ([1], TypeError),
    (b"1", TypeError),
    (0, ValueError),
    (-1, ValueError),
    (math.nan, ValueError),
    (math.inf, ValueError),
    (-math.inf, ValueError),
    (1e100, ValueError),
]


@pytest.mark.parametrize(("value", "error"), _BAD_NUMBERS)
async def test_a_bad_interval_raises_at_the_call_and_sends_nothing(
    connect: Connect, value: Any, error: type[Exception]
) -> None:
    device = _Device()
    clock = _start(connect, device)

    with pytest.raises(error, match="interval"):
        clock.client.device.follow_logs(value)

    assert device.requests == []


@pytest.mark.parametrize(("value", "error"), [*_BAD_NUMBERS])
async def test_a_bad_reconnect_timeout_raises_at_the_call_and_sends_nothing(
    connect: Connect, value: Any, error: type[Exception]
) -> None:
    device = _Device()
    clock = _start(connect, device)

    with pytest.raises(error, match="reconnect_timeout"):
        clock.client.device.follow_logs(reconnect_timeout=value)

    assert device.requests == []


@pytest.mark.parametrize("value", [1, 0, "yes", None, [True]])
async def test_a_history_that_is_no_bool_raises_at_the_call(
    connect: Connect, value: Any
) -> None:
    device = _Device()
    clock = _start(connect, device)

    with pytest.raises(TypeError, match="history"):
        clock.client.device.follow_logs(history=value)

    assert device.requests == []


@pytest.mark.parametrize("value", [-987654.5, 4.5e300])
async def test_the_messages_show_no_value(connect: Connect, value: float) -> None:
    clock = _start(connect, _Device())

    for arguments in ({"interval": value}, {"reconnect_timeout": value}):
        with pytest.raises(ValueError, match="must be") as caught:
            clock.client.device.follow_logs(**arguments)

        assert str(value) not in str(caught.value)


async def test_the_options_after_the_interval_are_keywords_only(
    connect: Connect,
) -> None:
    clock = _start(connect, _Device())

    with pytest.raises(TypeError):
        clock.client.device.follow_logs(1.0, 120.0)


# Stopping.


async def test_a_closed_iterator_sends_nothing_more(connect: Connect) -> None:
    device = _Device(lines=3)
    clock = _start(connect, device)
    lines = clock.client.device.follow_logs()
    assert await _take(lines, 1) == ["line 1"]

    await _close(lines)

    assert await _finished(lines)
    assert len(device.requests) == 1
    assert clock.sleeps == []


async def test_a_break_leaves_no_state_behind(connect: Connect) -> None:
    device = _Device(lines=5)
    clock = _start(connect, device)
    first = clock.client.device.follow_logs()
    await _take(first, 2)
    await _close(first)

    second = clock.client.device.follow_logs()

    assert await _take(second, 5) == _numbered(1, 5)
    await _close(second)


async def test_the_iterator_closes_with_a_context_manager(connect: Connect) -> None:
    device = _Device(lines=5)
    clock = _start(connect, device)
    seen: list[str] = []

    if isinstance(clock, SyncDriver):
        with closing(clock.client.device.follow_logs()) as lines:
            for line in lines:
                seen.append(line)
                if len(seen) == 3:
                    break
    else:
        async with aclosing(clock.client.device.follow_logs()) as lines:
            async for line in lines:
                seen.append(line)
                if len(seen) == 3:
                    break

    assert seen == _numbered(1, 3)
    assert len(device.requests) == 1


# Cancelling a task that follows the log, which only the asynchronous client has.


async def test_cancelling_during_a_pause_is_not_swallowed() -> None:
    device = _Device(lines=2)
    blocked = asyncio.Event()
    never = asyncio.Event()
    clock = AsyncDriver(device, "clock.invalid")

    async def sleep(delay: float) -> None:
        blocked.set()
        await never.wait()

    clock.client._sleep = sleep
    seen: list[str] = []
    lines = clock.client.device.follow_logs()

    async def consume() -> None:
        async for line in lines:
            seen.append(line)

    try:
        task = asyncio.create_task(consume())
        await blocked.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        await lines.aclose()
        await clock.close()

    assert seen == ["line 1", "line 2"]
    assert len(device.requests) == 1


async def test_cancelling_during_a_request_is_not_swallowed() -> None:
    entered = asyncio.Event()
    release = asyncio.Event()
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            entered.set()
            await release.wait()
        return httpx.Response(200, json={"next": 1, "lines": ["only"]})

    clock = AsyncDriver(cast("Handler", handler), "clock.invalid")
    lines = clock.client.device.follow_logs()

    async def consume() -> None:
        async for _ in lines:
            pass

    try:
        task = asyncio.create_task(consume())
        await entered.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
        # The exchange that was under way ends, and then the lock is free.
        release.set()
        page = await clock.client.device.logs()
    finally:
        await lines.aclose()
        await clock.close()

    assert page.lines == ["only"]
    # Nothing was sent to clean up after the cancellation.
    assert len(requests) == 2


async def test_a_cancelled_iterator_sends_nothing_more() -> None:
    device = _Device(lines=1)
    blocked = asyncio.Event()
    never = asyncio.Event()
    clock = AsyncDriver(device, "clock.invalid")

    async def sleep(delay: float) -> None:
        blocked.set()
        await never.wait()

    clock.client._sleep = sleep
    lines = clock.client.device.follow_logs()

    async def consume() -> None:
        async for _ in lines:
            pass

    try:
        task = asyncio.create_task(consume())
        await blocked.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        for _ in range(5):
            await asyncio.sleep(0)
    finally:
        await lines.aclose()
        await clock.close()

    assert len(device.requests) == 1
