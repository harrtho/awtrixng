"""Tests of ``repush(only_missing=True)`` of the pushed app keepers."""

import json
from typing import Any

import httpx
import pytest

from awtrixng import Notification, PushedApp, RepushError
from tests.clients import Connect, resolve
from tests.keeper_clock import APPS, PUSHED, Clock, keeper_of, refuse


def _info(name: str, **fields: Any) -> dict[str, Any]:
    return {
        "name": name,
        "enabled": True,
        "inLoop": True,
        "slot": None,
        "present": True,
        "origin": "pushed",
        **fields,
    }


class Listing(Clock):
    """A clock that lists the apps that it was given, and keeps the rest."""

    def __init__(self, *listed: dict[str, Any]) -> None:
        super().__init__()
        self.listed = list(listed)
        self.reads = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == APPS:
            self.requests.append(request)
            self.reads += 1
            if APPS in self.fail:
                return self.fail[APPS](request)
            return httpx.Response(200, content=json.dumps(self.listed).encode())
        return super().__call__(request)


async def _filled(clock: Listing, connect: Connect) -> Any:
    keeper = keeper_of(connect(clock))
    for name in ("a", "b", "c"):
        await resolve(keeper.push(name, PushedApp(text=name.upper())))
    clock.forget()
    clock.reads = 0
    return keeper


async def test_only_the_apps_that_the_clock_lacks_are_pushed(connect: Connect) -> None:
    clock = Listing(_info("Time", origin="builtin"), _info("a"), _info("c"))
    keeper = await _filled(clock, connect)

    result = await resolve(keeper.repush(only_missing=True))

    assert clock.reads == 1
    assert clock.pushed() == [("b", {"text": "B"})]
    assert (result.pushed, result.skipped, result.failed) == (1, 2, 0)


async def test_an_app_that_is_marked_absent_counts_as_missing(connect: Connect) -> None:
    clock = Listing(_info("a", present=False, origin=None), _info("b"), _info("c"))
    keeper = await _filled(clock, connect)

    result = await resolve(keeper.repush(only_missing=True))

    assert clock.pushed_names() == ["a"]
    assert (result.pushed, result.skipped) == (1, 2)


async def test_an_entry_without_a_present_field_counts_as_there(
    connect: Connect,
) -> None:
    clock = Listing(*({"name": name} for name in ("a", "b", "c")))
    keeper = await _filled(clock, connect)

    result = await resolve(keeper.repush(only_missing=True))

    assert clock.pushed() == []
    assert (result.pushed, result.skipped) == (0, 3)


async def test_a_list_is_there_only_if_all_its_apps_are(connect: Connect) -> None:
    clock = Listing(_info("g0"), _info("g1"))
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push_many("g", [PushedApp(text="A"), PushedApp(text="B")]))
    await resolve(keeper.push_many("h", [PushedApp(text="C"), PushedApp(text="D")]))
    clock.forget()
    clock.listed.append(_info("h0"))

    result = await resolve(keeper.repush(only_missing=True))

    assert clock.pushed_names() == ["h"]
    assert (result.pushed, result.skipped) == (1, 1)


async def test_the_name_of_the_base_does_not_stand_for_a_list(connect: Connect) -> None:
    clock = Listing(_info("g"))
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push_many("g", [PushedApp(text="A")]))
    clock.forget()

    result = await resolve(keeper.repush(only_missing=True))

    assert (result.pushed, result.skipped) == (1, 0)


async def test_nothing_is_sent_when_the_clock_has_everything(connect: Connect) -> None:
    clock = Listing(_info("a"), _info("b"), _info("c"))
    keeper = await _filled(clock, connect)

    result = await resolve(keeper.repush(only_missing=True))

    assert [r.method for r in clock.requests] == ["GET"]
    assert (result.pushed, result.skipped) == (0, 3)


async def test_a_held_notification_is_not_sent_and_is_skipped(connect: Connect) -> None:
    clock = Listing()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.send(Notification(text="Door", hold=True, name="door")))
    clock.forget()

    result = await resolve(keeper.repush(only_missing=True))

    assert clock.notified() == []
    assert (result.pushed, result.skipped) == (0, 1)


async def test_the_default_reads_no_list_and_pushes_everything(
    connect: Connect,
) -> None:
    clock = Listing(_info("a"), _info("b"), _info("c"))
    keeper = await _filled(clock, connect)

    result = await resolve(keeper.repush())

    assert clock.reads == 0
    assert clock.pushed_names() == ["a", "b", "c"]
    assert (result.pushed, result.skipped) == (3, 0)


async def test_the_expired_are_dropped_before_the_list_is_compared(
    connect: Connect,
) -> None:
    clock = Listing()
    driver = connect(clock)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=1000)))
    clock.forget()
    driver.clock.advance(5)

    result = await resolve(keeper.repush(only_missing=True))

    assert (result.pushed, result.expired, result.skipped) == (0, 1, 0)
    assert keeper.names() == ()


async def test_a_refused_entry_is_counted_as_with_the_default(connect: Connect) -> None:
    clock = Listing(_info("b"))
    keeper = await _filled(clock, connect)
    clock.fail[f"{PUSHED}c"] = refuse(422, "validationFailed")

    with pytest.raises(RepushError) as caught:
        await resolve(keeper.repush(only_missing=True))

    result = caught.value.result
    assert (result.pushed, result.failed, result.skipped) == (1, 1, 1)
    assert result.failed_names == ("c",)


async def test_an_error_of_the_list_is_raised_as_it_is_and_nothing_is_sent(
    connect: Connect,
) -> None:
    clock = Listing()
    keeper = keeper_of(connect(clock, max_retries=0))
    await resolve(keeper.push("a", PushedApp(text="A")))
    clock.forget()
    clock.fail[APPS] = refuse(500, "boom")

    with pytest.raises(Exception, match=r"HTTP 500") as caught:
        await resolve(keeper.repush(only_missing=True))

    assert not isinstance(caught.value, RepushError)
    assert clock.pushed() == []
    assert keeper.names() == ("a",)


async def test_an_error_of_the_list_leaves_the_expired_entries_in_the_memory(
    connect: Connect,
) -> None:
    clock = Listing()
    driver = connect(clock, max_retries=0)
    keeper = keeper_of(driver)
    await resolve(keeper.push("a", PushedApp(text="A", lifetime_ms=1000)))
    await resolve(keeper.push("b", PushedApp(text="B")))
    clock.forget()
    clock.fail[APPS] = refuse(500, "boom")
    driver.clock.advance(5)

    with pytest.raises(Exception, match=r"HTTP 500"):
        await resolve(keeper.repush(only_missing=True))
    assert keeper.names() == ("a", "b")

    clock.fail.clear()
    result = await resolve(keeper.repush(only_missing=True))
    assert (result.expired, keeper.names()) == (1, ("b",))


@pytest.mark.parametrize("value", [1, 0, "yes", None, 1.0])
async def test_only_missing_must_be_a_bool(connect: Connect, value: object) -> None:
    clock = Listing()
    keeper = keeper_of(connect(clock))

    with pytest.raises(ValueError, match=r"only_missing must be a bool"):
        await resolve(keeper.repush(only_missing=value))  # type: ignore[arg-type]

    assert clock.requests == []


async def test_only_missing_is_a_keyword(connect: Connect) -> None:
    keeper = keeper_of(connect(Listing()))

    with pytest.raises(TypeError):
        await resolve(keeper.repush(True))  # type: ignore[call-arg]
