"""Tests of ``device.logs`` and ``device.follow_logs`` against awtrix-linux.

A fresh program has an empty log, and in the probes only a few things wrote to it:
an MQTT client that is switched on, whose two lines are written when the program
starts, and the output of a script. So every test starts a container of its own,
switches MQTT on with a host that does not exist and restarts the program once,
which leaves two lines in the log. The restart test restarts it a second time.
Docker delays the restarts of a container more and more, so a container is used for
two restarts at most, and every wait ends at a deadline of ``LIMIT`` seconds.

Only what the probes saw is asserted: the shape of a page, that its lines are the
newest ones with consecutive numbers, and what ``after`` does. What the lines say
is not asserted, as they can hold the host of the broker. Nothing here was seen on
a hardware clock. All tests need the docker command and the image, and are skipped
without them, or if ``DOCKER_HOST`` names another computer.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.clients import resolve
from tests.integration.containers import (
    LIMIT,
    FixedPortContainer,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-logs-test"


def _reboot_and_wait(container: FixedPortContainer, url: str) -> None:
    restarts_before = container.restarts()
    assert httpx.post(url + "/api/v1/device/reboot", timeout=5).status_code == 200
    container.wait_for_restart(restarts_before)


@pytest.fixture
def container() -> Iterator[tuple[FixedPortContainer, str]]:
    """Return a container of its own whose log holds the lines of a new start."""
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is restarted.
        check_target(url, allow_remote=False)
        answer = httpx.put(
            url + "/api/v1/system",
            json={"mqttEnabled": True, "mqttHost": "broker.invalid", "mqttPort": 1883},
            timeout=5,
        )
        assert answer.status_code == 200
        # WRITE: restarts a container of its own, which writes the first lines.
        _reboot_and_wait(started, url)
        yield started, url


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
async def clock(
    kind: str, container: tuple[FixedPortContainer, str]
) -> AsyncIterator[_Clock]:
    _, url = container
    if kind == "sync":
        sync = AwtrixClient(url)
        yield sync
        sync.close()
    else:
        asynchronous = AsyncAwtrixClient(url)
        yield asynchronous
        await asynchronous.aclose()


def _limit_the_wait(clock: _Clock) -> None:
    """Make the clock fail at the deadline instead of waiting for ever."""
    end = time.monotonic() + LIMIT
    if isinstance(clock, AwtrixClient):
        sleep = clock._sleep

        def limited(delay: float) -> None:
            assert time.monotonic() < end, "the lines did not come in time"
            sleep(delay)

        clock._sleep = limited
    else:
        async_sleep = clock._sleep

        async def async_limited(delay: float) -> None:
            assert time.monotonic() < end, "the lines did not come in time"
            await async_sleep(delay)

        clock._sleep = async_limited


async def _next(lines: Any) -> str:
    if hasattr(lines, "__anext__"):
        return str(await lines.__anext__())
    return str(next(lines))


async def _take(lines: Any, count: int) -> list[str]:
    return [await _next(lines) for _ in range(count)]


async def _close(lines: Any) -> None:
    if hasattr(lines, "aclose"):
        await lines.aclose()
    else:
        lines.close()


async def test_a_page_has_the_newest_lines_with_consecutive_numbers(
    clock: _Clock,
) -> None:
    page = await resolve(clock.device.logs())

    assert page.next >= len(page.lines) > 0
    assert page.first == page.next - len(page.lines) + 1
    assert all(isinstance(line, str) for line in page.lines)


async def test_after_gives_the_lines_above_it(clock: _Clock) -> None:
    page = await resolve(clock.device.logs())
    assert len(page.lines) >= 2
    assert page.first is not None

    later = await resolve(clock.device.logs(after=page.first))

    # The log can grow, so only what stays is compared.
    assert later.next >= page.next
    assert later.first == page.first + 1
    assert later.lines[: len(page.lines) - 1] == page.lines[1:]


async def test_after_the_newest_number_gives_no_lines(clock: _Clock) -> None:
    page = await resolve(clock.device.logs())

    again = await resolve(clock.device.logs(after=page.next))

    assert again.lines == [] or again.next > page.next
    assert again.first is None or again.first > page.next


async def test_an_after_beyond_the_newest_number_does_not_raise_it(
    clock: _Clock,
) -> None:
    page = await resolve(clock.device.logs())

    beyond = await resolve(clock.device.logs(after=page.next + 100))

    assert beyond.lines == []
    assert beyond.next >= page.next
    assert beyond.next < page.next + 100


async def test_the_largest_after_gives_no_lines(clock: _Clock) -> None:
    page = await resolve(clock.device.logs(after=2**32 - 1))

    assert page.lines == []
    assert 0 < page.next < 2**32 - 1


async def test_following_gives_the_history_first(clock: _Clock) -> None:
    _limit_the_wait(clock)
    page = await resolve(clock.device.logs())
    lines = clock.device.follow_logs(interval=0.05)

    seen = await _take(lines, len(page.lines))
    await _close(lines)

    assert seen == page.lines[: len(seen)]


async def test_following_goes_on_after_a_restart_without_repeating_lines(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    started, _ = container
    _limit_the_wait(clock)
    old = await resolve(clock.device.logs())
    lines = clock.device.follow_logs(interval=0.05, reconnect_timeout=LIMIT)
    first = await _take(lines, len(old.lines))
    assert first == old.lines
    # The time of day is part of every line, so the new lines differ from the old.
    await asyncio.sleep(1.1)

    # WRITE: restarts a container of its own.
    restarts_before = started.restarts()
    await resolve(clock.device.reboot())
    started.wait_for_restart(restarts_before)
    second = await _take(lines, len(old.lines))
    await _close(lines)

    assert len(second) == len(old.lines)
    assert not set(first) & set(second)
