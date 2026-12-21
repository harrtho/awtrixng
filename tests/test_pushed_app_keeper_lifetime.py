"""Tests of the lifetime of apps that a pushed app keeper pushes again.

The time is the monotonic clock of the client, which a test moves by hand.
"""

from datetime import timedelta
from typing import Any

import httpx
import pytest

from awtrixng import PushedApp, RepushError
from tests.clients import Connect, resolve
from tests.keeper_clock import (
    PUSHED,
    Clock,
    Restarting,
    keeper_of,
    lose_the_connection,
)


def _body(clock: Clock) -> Any:
    ((_, body),) = clock.pushed()
    return body


async def test_an_app_comes_back_with_the_lifetime_that_is_left(
    connect: Connect,
) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=60_000)))
    clock.forget()
    driver.clock.advance(20)

    result = await resolve(keeper.repush())

    assert (result.pushed, result.expired) == (1, 0)
    assert _body(clock) == {"text": "A", "lifetimeMs": 40_000}


async def test_the_deadline_stays_the_one_of_the_first_push(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=60_000)))
    driver.clock.advance(20)
    await resolve(keeper.repush())
    clock.forget()
    driver.clock.advance(20)

    await resolve(keeper.repush())

    assert _body(clock)["lifetimeMs"] == 20_000


async def test_the_lifetime_is_at_least_one_millisecond(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=60_000)))
    clock.forget()
    driver.clock.advance(59.9999)

    await resolve(keeper.repush())

    assert _body(clock)["lifetimeMs"] == 1


async def test_an_app_whose_lifetime_is_over_is_dropped(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=60_000)))
    await resolve(keeper.push("b", PushedApp(text="B")))
    clock.forget()
    driver.clock.advance(60)

    result = await resolve(keeper.repush())

    assert (result.pushed, result.failed, result.expired) == (1, 0, 1)
    assert clock.pushed() == [("b", {"text": "B"})]
    assert keeper.names() == ("b",)


async def test_an_app_that_is_marked_when_it_ends_stays_with_one_millisecond(
    connect: Connect,
) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(
        keeper.push("a", PushedApp(text="A", lifetime_ms=1000, lifetime_expiry="mark"))
    )
    await resolve(keeper.push("b", PushedApp(text="B", lifetime_ms=1000)))
    clock.forget()
    driver.clock.advance(1)

    result = await resolve(keeper.repush())

    assert (result.pushed, result.expired) == (1, 1)
    assert clock.pushed() == [
        ("a", {"text": "A", "lifetimeMs": 1, "lifetimeExpiry": "mark"})
    ]
    assert keeper.names() == ("a",)
    # It stays in the memory, so the next push again sends it again.
    clock.forget()
    driver.clock.advance(100)
    assert (await resolve(keeper.repush())).pushed == 1
    assert clock.pushed_names() == ["a"]


async def test_the_expiry_is_kept_for_an_app_that_has_time_left(
    connect: Connect,
) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(
        keeper.push(
            "a",
            PushedApp(
                text="A", lifetime_ms=timedelta(seconds=10), lifetime_expiry="mark"
            ),
        )
    )
    clock.forget()
    driver.clock.advance(4)

    await resolve(keeper.repush())

    assert _body(clock) == {
        "text": "A",
        "lifetimeMs": 6000,
        "lifetimeExpiry": "mark",
    }


async def test_an_app_without_a_limit_is_pushed_as_it_was(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(keeper.push("none", PushedApp(text="A")))
    await resolve(keeper.push("zero", PushedApp(text="B", lifetime_ms=0)))
    clock.forget()
    driver.clock.advance(100_000)

    result = await resolve(keeper.repush())

    assert (result.pushed, result.expired) == (2, 0)
    assert clock.pushed() == [
        ("none", {"text": "A"}),
        ("zero", {"text": "B", "lifetimeMs": 0}),
    ]


async def test_the_memory_keeps_the_app_as_it_was_pushed(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    app = PushedApp(text="A", lifetime_ms=60_000)
    await resolve(keeper.push("a", app))
    driver.clock.advance(20)
    await resolve(keeper.repush())

    assert app.lifetime_ms == 60_000


async def test_a_list_keeps_the_names_of_its_apps(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    apps = [
        PushedApp(text="A", lifetime_ms=1000),
        PushedApp(text="B", lifetime_ms=30_000),
        PushedApp(text="C"),
    ]
    await resolve(keeper.push_many("g", apps))
    clock.forget()
    driver.clock.advance(10)

    result = await resolve(keeper.repush())

    assert (result.pushed, result.expired) == (1, 0)
    assert _body(clock) == [
        {"text": "A", "lifetimeMs": 1},
        {"text": "B", "lifetimeMs": 20_000},
        {"text": "C"},
    ]


async def test_a_list_with_a_marked_app_is_kept(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(
        keeper.push_many(
            "g",
            [
                PushedApp(text="A", lifetime_ms=1000),
                PushedApp(text="B", lifetime_ms=1000, lifetime_expiry="mark"),
            ],
        )
    )
    clock.forget()
    driver.clock.advance(3)

    result = await resolve(keeper.repush())

    assert (result.pushed, result.expired) == (1, 0)
    assert keeper.names() == ("g",)


async def test_a_list_is_dropped_when_none_of_its_apps_has_time_left(
    connect: Connect,
) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(
        keeper.push_many(
            "g",
            [
                PushedApp(text="A", lifetime_ms=1000),
                PushedApp(text="B", lifetime_ms=2000),
            ],
        )
    )
    clock.forget()
    driver.clock.advance(3)

    result = await resolve(keeper.repush())

    assert (result.pushed, result.expired) == (0, 1)
    assert clock.requests == []
    assert keeper.names() == ()


async def test_the_time_is_counted_from_the_start_of_the_push(
    connect: Connect,
) -> None:
    class Slow(Clock):
        """A clock that takes two seconds to answer a push."""

        def __call__(self, request: httpx.Request) -> httpx.Response:
            driver.clock.advance(2)
            return super().__call__(request)

    clock = Slow()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=10_000)))
    clock.forget()

    await resolve(keeper.repush())

    # The repush takes two seconds as well, but the lifetime is read before it.
    assert _body(clock)["lifetimeMs"] == 8000


async def test_a_restart_counts_the_time_that_the_wait_took(connect: Connect) -> None:
    clock = Restarting()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=60_000)))
    await resolve(keeper.push("b", PushedApp(text="B", lifetime_ms=3000)))
    clock.requests.clear()
    clock.log.clear()

    # The clock keeps answering, so the wait lasts the 5 seconds of wait_for_offline.
    result = await resolve(keeper.reboot())

    assert (result.pushed, result.expired) == (1, 1)
    assert clock.pushed() == [("a", {"text": "A", "lifetimeMs": 55_000})]


async def test_an_expired_entry_is_dropped_also_when_the_push_again_stops(
    connect: Connect,
) -> None:
    clock = Clock()
    driver = connect(clock, max_retries=0)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=1000)))
    await resolve(keeper.push("b", PushedApp(text="B")))
    clock.forget()
    clock.fail[f"{PUSHED}b"] = lose_the_connection
    driver.clock.advance(5)

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.repush())

    assert caught.value.result.expired == 1
    assert keeper.names() == ("b",)
