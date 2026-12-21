"""Tests of what a pushed app keeper remembers, on both clients."""

from typing import cast

import pytest

from awtrixng import PushedApp
from tests.clients import Connect, resolve
from tests.keeper_clock import (
    APPS,
    PUSHED,
    Clock,
    keeper_of,
    lose_the_connection,
    refuse,
)

_NAME = "MARKER-NAME-4408"


def _app(text: str = "Hi") -> PushedApp:
    return PushedApp(text=text)


async def test_push_sends_what_the_client_sends(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)

    await resolve(keeper.push("weather", _app("21 C")))

    (request,) = clock.requests
    assert request.method == "PUT"
    assert request.url.path == f"{PUSHED}weather"
    assert clock.pushed() == [("weather", {"text": "21 C"})]


async def test_an_app_is_remembered_once_the_clock_took_it(connect: Connect) -> None:
    keeper = keeper_of(connect(Clock()))

    await resolve(keeper.push("weather", _app()))

    assert keeper.names() == ("weather",)


@pytest.mark.parametrize(
    "name_and_app",
    [
        ("", _app()),
        ("active", _app()),
        ("a/b", _app()),
        ("weather", PushedApp()),
        ("weather", "21 C"),
        ("weather", None),
    ],
)
async def test_a_refused_argument_sends_and_remembers_nothing(
    connect: Connect, name_and_app: tuple[str, object]
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    name, app = name_and_app

    with pytest.raises(ValueError, match=r"."):
        await resolve(keeper.push(name, app))  # type: ignore[arg-type]

    assert clock.requests == []
    assert keeper.names() == ()


@pytest.mark.parametrize("status", [400, 404, 422, 500, 503, 507])
async def test_an_error_answer_remembers_nothing(connect: Connect, status: int) -> None:
    clock = Clock({f"{PUSHED}weather": refuse(status, "someCode")})
    keeper = keeper_of(connect(clock, max_retries=0))

    with pytest.raises(Exception, match=r"HTTP"):
        await resolve(keeper.push("weather", _app()))

    assert keeper.names() == ()


async def test_a_lost_connection_remembers_nothing(connect: Connect) -> None:
    clock = Clock({f"{PUSHED}weather": lose_the_connection})
    keeper = keeper_of(connect(clock, max_retries=0))

    with pytest.raises(Exception, match=r"."):
        await resolve(keeper.push("weather", _app()))

    assert keeper.names() == ()


async def test_a_name_that_is_pushed_again_keeps_its_place(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("a", _app("first")))
    await resolve(keeper.push("b", _app("b")))
    await resolve(keeper.push("a", _app("second")))
    clock.forget()

    await resolve(keeper.repush())

    assert keeper.names() == ("a", "b")
    assert clock.pushed() == [("a", {"text": "second"}), ("b", {"text": "b"})]


async def test_a_list_is_one_entry(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))

    await resolve(keeper.push_many("stocks", [_app("A"), _app("B")]))
    clock.forget()
    result = await resolve(keeper.repush())

    assert keeper.names() == ("stocks",)
    assert result.pushed == 1
    assert clock.pushed() == [("stocks", [{"text": "A"}, {"text": "B"}])]


@pytest.mark.parametrize("apps", [[], "AB", _app(), None, [_app(), "B"]])
async def test_a_refused_list_sends_and_remembers_nothing(
    connect: Connect, apps: object
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))

    with pytest.raises(ValueError, match=r"."):
        await resolve(keeper.push_many("stocks", apps))  # type: ignore[arg-type]

    assert clock.requests == []
    assert keeper.names() == ()


async def test_a_list_and_an_app_of_one_name_are_two_entries(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("stocks", _app("one")))
    await resolve(keeper.push_many("stocks", [_app("A")]))
    clock.forget()

    result = await resolve(keeper.repush())

    assert keeper.names() == ("stocks",)
    assert result.pushed == 2
    assert clock.pushed() == [("stocks", {"text": "one"}), ("stocks", [{"text": "A"}])]


async def test_delete_sends_and_forgets_what_was_pushed_under_the_name(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("stocks", _app()))
    await resolve(keeper.push_many("stocks", [_app("A")]))
    await resolve(keeper.push("other", _app()))

    await resolve(keeper.delete("stocks"))

    last = clock.requests[-1]
    assert (last.method, last.url.path) == ("DELETE", f"{APPS}/stocks")
    assert keeper.names() == ("other",)


async def test_a_deleted_app_that_is_pushed_again_goes_to_the_end(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("a", _app()))
    await resolve(keeper.push("b", _app()))
    await resolve(keeper.delete("a"))
    await resolve(keeper.push("a", _app()))

    assert keeper.names() == ("b", "a")


async def test_a_delete_that_fails_forgets_nothing(connect: Connect) -> None:
    clock = Clock({f"{APPS}/weather": refuse(500, "boom")})
    keeper = keeper_of(connect(clock, max_retries=0))
    await resolve(keeper.push("weather", _app()))

    with pytest.raises(Exception, match=r"HTTP 500"):
        await resolve(keeper.delete("weather"))

    assert keeper.names() == ("weather",)


async def test_delete_refuses_a_bad_name_before_sending(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))

    with pytest.raises(ValueError, match=r"."):
        await resolve(keeper.delete(""))

    assert clock.requests == []


async def test_forget_and_clear_send_nothing(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("a", _app()))
    await resolve(keeper.push("b", _app()))
    await resolve(keeper.push_many("c", [_app()]))
    clock.forget()

    keeper.forget("a")
    keeper.forget("unknown")
    assert keeper.names() == ("b", "c")
    keeper.clear()

    assert keeper.names() == ()
    assert clock.requests == []


async def test_a_later_change_of_an_app_does_not_reach_the_memory(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    app = PushedApp(text="Hi", bar_chart=[1, 2])
    await resolve(keeper.push("a", app))
    apps = [PushedApp(text="A", bar_chart=[1])]
    await resolve(keeper.push_many("g", apps))

    app.text = "Changed"
    cast("list[int]", app.bar_chart).append(3)
    apps[0].text = "Changed"
    apps.append(PushedApp(text="Added"))
    clock.forget()
    await resolve(keeper.repush())

    assert clock.pushed() == [
        ("a", {"text": "Hi", "barChart": [1, 2]}),
        ("g", [{"text": "A", "barChart": [1]}]),
    ]


async def test_repush_sends_the_entries_in_order_and_counts_them(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    for name in ("c", "a", "b"):
        await resolve(keeper.push(name, _app(name)))
    clock.forget()

    result = await resolve(keeper.repush())

    assert clock.pushed_names() == ["c", "a", "b"]
    assert (result.pushed, result.failed, result.aborted) == (3, 0, False)
    assert result.failed_names == ()
    assert keeper.names() == ("c", "a", "b")


async def test_repush_of_an_empty_memory_sends_nothing(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))

    result = await resolve(keeper.repush())

    assert clock.requests == []
    assert (result.pushed, result.failed, result.aborted) == (0, 0, False)


async def test_a_second_repush_pushes_the_same_again(connect: Connect) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push("a", _app()))
    clock.forget()

    await resolve(keeper.repush())
    await resolve(keeper.repush())

    assert clock.pushed_names() == ["a", "a"]


async def test_the_keeper_works_beside_the_client(connect: Connect) -> None:
    clock = Clock()
    driver = connect(clock)
    keeper = keeper_of(driver)

    await resolve(driver.client.apps.push("direct", _app()))

    assert keeper.names() == ()
    assert clock.pushed_names() == ["direct"]


async def test_the_names_of_a_list_are_not_reconciled_with_other_pushes(
    connect: Connect,
) -> None:
    clock = Clock()
    keeper = keeper_of(connect(clock))
    await resolve(keeper.push_many("x", [_app("A"), _app("B"), _app("C")]))
    # On the clock this replaces the second app of the list, the memory keeps both.
    await resolve(keeper.push("x1", _app("single")))
    clock.forget()
    await resolve(keeper.repush())
    assert clock.pushed_names() == ["x", "x1"]

    # A shorter list replaces the entry: nothing remembers that x2 is on the clock.
    await resolve(keeper.push_many("x", [_app("A")]))
    clock.forget()
    await resolve(keeper.repush())

    assert clock.pushed() == [("x", [{"text": "A"}]), ("x1", {"text": "single"})]
    assert keeper.names() == ("x", "x1")
