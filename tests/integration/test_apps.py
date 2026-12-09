"""Tests of the pushed apps against awtrix-linux.

The order of the apps (I29) has no method in the library yet, so the tests change
it with raw requests. A test that needs the screen shows its app and marks it with
a background color that the idle clock does not draw.

Pushed apps stay in the memory of the program, which all tests of this folder
share, and an app that is left in the rotation changes what the notification
tests take for the idle clock. So every test starts and ends without a pushed
app. No test changes the brightness, the display switch or the mood light. The
active app can change, as a test may make its app active, and the clock ends in
a valid state, with the rotation back to its own apps. The timing of a lifetime is
never measured: the tests poll the list until the app has gone, or fail at a
generous deadline. The tests run one after the other.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest

from awtrixng import (
    AppInfo,
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    InsufficientStorageError,
    InvalidValueError,
    NotFoundError,
    PushedApp,
    Screen,
)
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient

_GREEN = Color(0, 170, 85)
_RED = Color(200, 0, 0)
_BLUE = Color(0, 0, 200)
_MARKED = 300
_DEADLINE = 8.0
_STEP = 0.2
# The clock holds no more pushed apps than this.
_LIMIT = 50
_APPS = "/api/v1/apps"
_PUSHED = f"{_APPS}/pushed"


def _raw(method: str, path: str, body: object = None) -> Operation[None]:
    """Return a request that the library does not build, or refuses to build."""
    return Operation(method=method, path=path, json_body=body, parse=parse_ok)


async def _entries(clock: _Clock) -> list[AppInfo]:
    return await resolve(clock.apps.list())


async def _pushed(clock: _Clock) -> list[str]:
    """Return the names of the pushed apps, in the order of the list."""
    return [a.name for a in await _entries(clock) if a.origin == "pushed"]


async def _entry(clock: _Clock, name: str) -> AppInfo | None:
    for entry in await _entries(clock):
        if entry.name == name:
            return entry
    return None


async def _wait_until(
    check: Callable[[], Any], what: str, *, deadline: float = _DEADLINE
) -> None:
    end = time.monotonic() + deadline
    while not await check():
        if time.monotonic() > end:
            pytest.fail(f"{what} did not happen within {deadline} s")
        await asyncio.sleep(_STEP)


async def _wait_until_gone(clock: _Clock, name: str) -> None:
    async def gone() -> bool:
        return await _entry(clock, name) is None

    await _wait_until(gone, f"the app {name!r} to go")


async def _delete_pushed(clock: _Clock) -> None:
    for _ in range(2):
        for name in await _pushed(clock):
            await resolve(clock.apps.delete(name))
    assert await _pushed(clock) == []


@pytest.fixture(autouse=True)
async def _no_pushed_apps(clock: _Clock) -> AsyncIterator[None]:
    """Start and end without a pushed app."""
    await _delete_pushed(clock)
    yield
    await _delete_pushed(clock)


def _app(**fields: Any) -> PushedApp:
    return PushedApp(text="a", **fields)


async def _screen(clock: _Clock) -> Screen:
    return await resolve(clock.display.screen())


def _count(screen: Screen, color: Color) -> int:
    return screen.pixels.count(color.r << 16 | color.g << 8 | color.b)


async def _wait_until_shown(clock: _Clock, color: Color) -> None:
    async def shows() -> bool:
        return _count(await _screen(clock), color) >= _MARKED

    await _wait_until(shows, f"the screen to show {color}")


async def _wait_until_current(clock: _Clock, name: str) -> None:
    async def current() -> bool:
        return (await resolve(clock.device.state())).current_app == name

    await _wait_until(current, f"the current app to be {name!r}")


async def _push_marked(clock: _Clock, colors: dict[str, Color]) -> None:
    for name, color in colors.items():
        await resolve(clock.apps.push(name, _app(background_color=color)))


async def test_a_pushed_app_is_listed_and_shown(clock: _Clock) -> None:
    await resolve(
        clock.apps.push("shown", PushedApp(text="a", background_color=_GREEN))
    )

    entry = await _entry(clock, "shown")
    assert entry is not None
    assert entry.origin == "pushed"
    assert entry.present is True
    await resolve(clock.apps.show("shown", fast=True))

    await _wait_until_shown(clock, _GREEN)


async def test_pushing_again_replaces_the_app_completely(clock: _Clock) -> None:
    await resolve(clock.apps.push("same", PushedApp(text="a", icon="1")))
    entry = await _entry(clock, "same")
    assert entry is not None
    assert entry.icon == "1"

    await resolve(clock.apps.push("same", PushedApp(text="b")))

    entry = await _entry(clock, "same")
    assert entry is not None
    assert entry.icon is None
    assert "icon" not in entry.model_fields_set
    assert await _pushed(clock) == ["same"]


async def test_pushed_apps_are_listed_in_the_order_they_were_pushed(
    clock: _Clock,
) -> None:
    await resolve(clock.apps.push("one", _app()))
    await resolve(clock.apps.push("two", _app()))

    assert await _pushed(clock) == ["one", "two"]


async def test_deleting_an_app_removes_it(clock: _Clock) -> None:
    await resolve(clock.apps.push("gone", _app()))

    await resolve(clock.apps.delete("gone"))

    assert await _entry(clock, "gone") is None


@pytest.mark.parametrize("name", ["never-pushed", "Battery", "Time"])
async def test_deleting_an_unknown_or_built_in_app_is_answered(
    clock: _Clock, name: str
) -> None:
    before = await _entries(clock)

    await resolve(clock.apps.delete(name))
    await resolve(clock.apps.delete(name))

    assert await _entries(clock) == before


async def test_a_pushed_app_takes_the_place_of_a_built_in_one(clock: _Clock) -> None:
    before = sorted(e.name for e in await _entries(clock))

    await resolve(clock.apps.push("Time", _app()))

    entry = await _entry(clock, "Time")
    assert entry is not None
    assert entry.origin == "pushed"
    # One entry of that name, not two. Its place in the list is not checked.
    assert sorted(e.name for e in await _entries(clock)) == before
    await resolve(clock.apps.delete("Time"))
    entry = await _entry(clock, "Time")
    assert entry is not None
    assert entry.origin == "builtin"


async def test_names_are_case_sensitive(clock: _Clock) -> None:
    await resolve(clock.apps.push("Weather", _app()))
    await resolve(clock.apps.push("weather", _app()))

    assert await _pushed(clock) == ["Weather", "weather"]


async def test_a_lifetime_removes_the_app(clock: _Clock) -> None:
    await resolve(clock.apps.push("short", _app(lifetime_ms=1500)))
    assert await _entry(clock, "short") is not None

    await _wait_until_gone(clock, "short")


async def test_a_lifetime_with_remove_removes_the_app(clock: _Clock) -> None:
    await resolve(
        clock.apps.push("short", _app(lifetime_ms=1000, lifetime_expiry="remove"))
    )

    await _wait_until_gone(clock, "short")


async def test_pushing_without_a_lifetime_keeps_the_app(clock: _Clock) -> None:
    await resolve(clock.apps.push("again", _app(lifetime_ms=3000)))
    await resolve(clock.apps.push("again", _app()))
    # The control goes with the same lifetime, so that the test fails if the
    # clock ignores lifetimes, and does not pass for that reason.
    await resolve(clock.apps.push("control", _app(lifetime_ms=3000)))

    await asyncio.sleep(3.5)

    assert await _entry(clock, "control") is None
    assert await _entry(clock, "again") is not None


async def test_a_lifetime_of_zero_or_a_large_one_keeps_the_app(clock: _Clock) -> None:
    # 2**32 + 2000 would be gone after 2 s if the clock wrapped it around.
    for name, lifetime_ms in [("zero", 0), ("wide", 2**32 + 2000), ("huge", 2**63 - 1)]:
        await resolve(clock.apps.push(name, _app(lifetime_ms=lifetime_ms)))
    # The control shows that lifetimes are carried out in this test.
    await resolve(clock.apps.push("control", _app(lifetime_ms=1000)))

    await asyncio.sleep(2.7)

    assert await _pushed(clock) == ["zero", "wide", "huge"]


async def test_a_marked_app_stays_in_the_list(clock: _Clock) -> None:
    await resolve(
        clock.apps.push("marked", _app(lifetime_ms=500, lifetime_expiry="mark"))
    )

    await asyncio.sleep(1.5)

    entry = await _entry(clock, "marked")
    assert entry is not None
    assert entry.present is True
    await resolve(clock.apps.delete("marked"))
    assert await _entry(clock, "marked") is None


async def test_push_many_names_the_apps_with_an_index(clock: _Clock) -> None:
    await resolve(
        clock.apps.push_many("list", [PushedApp(text=str(n)) for n in range(12)])
    )

    assert await _pushed(clock) == [f"list{n}" for n in range(12)]


async def test_push_many_with_one_app_makes_the_name_with_an_index(
    clock: _Clock,
) -> None:
    await resolve(clock.apps.push_many("solo", [_app()]))

    assert await _pushed(clock) == ["solo0"]


async def test_a_shorter_list_leaves_the_apps_of_a_longer_one(clock: _Clock) -> None:
    await resolve(clock.apps.push_many("w", [_app(), _app(), _app()]))

    await resolve(clock.apps.push_many("w", [_app(), _app()]))

    assert await _pushed(clock) == ["w0", "w1", "w2"]


async def test_a_child_is_deleted_by_its_name(clock: _Clock) -> None:
    await resolve(clock.apps.push_many("kid", [_app(), _app(), _app()]))

    await resolve(clock.apps.delete("kid1"))

    assert await _pushed(clock) == ["kid0", "kid2"]


async def test_deleting_the_base_name_removes_the_children(clock: _Clock) -> None:
    await resolve(clock.apps.push_many("base", [_app(), _app(), _app()]))
    await resolve(clock.apps.push("other", _app()))

    await resolve(clock.apps.delete("base"))

    assert await _pushed(clock) == ["other"]


async def test_deleting_the_base_name_leaves_apps_pushed_on_their_own(
    clock: _Clock,
) -> None:
    # As seen on awtrix-linux: apps that were pushed by the full name after the
    # list stay, also one that was a child of the list before it was deleted.
    await resolve(clock.apps.push_many("sk", [_app(), _app(), _app()]))
    await resolve(clock.apps.delete("sk1"))
    await resolve(clock.apps.push("sk3", _app()))
    await resolve(clock.apps.push("sk1", _app()))

    await resolve(clock.apps.delete("sk"))

    assert sorted(await _pushed(clock)) == ["sk1", "sk3"]


async def test_a_list_that_has_a_refused_app_stores_nothing(clock: _Clock) -> None:
    await resolve(clock.apps.push("before", _app()))
    body = [{"text": "a"}, {"text": "b", "effect": "no-such-effect"}, {"text": "c"}]

    with pytest.raises(InvalidValueError) as error:
        await resolve(clock._send(_raw("PUT", f"{_PUSHED}/bad", body)))

    assert error.value.status == 422
    assert error.value.field == "effect"
    assert await _pushed(clock) == ["before"]


async def test_the_clock_holds_fifty_pushed_apps(clock: _Clock) -> None:
    await resolve(clock.apps.push_many("cap", [_app() for _ in range(_LIMIT)]))

    with pytest.raises(InsufficientStorageError) as error:
        await resolve(clock.apps.push("over", _app()))
    assert error.value.status == 507
    assert await _entry(clock, "over") is None
    # An app that is there can still be replaced, and room is made by a delete.
    await resolve(clock.apps.push("cap0", PushedApp(text="b")))
    await resolve(clock.apps.delete("cap1"))
    await resolve(clock.apps.push("over", _app()))

    assert len(await _pushed(clock)) == _LIMIT


@pytest.mark.parametrize(
    "name",
    ["", "a.b", "a b", "a/b", "é", "x" * 33, "active", "next", "previous", "order"],
)
async def test_a_name_that_is_refused_is_not_sent(clock: _Clock, name: str) -> None:
    with pytest.raises(ValueError):
        await resolve(clock.apps.push(name, _app()))
    with pytest.raises(ValueError):
        await resolve(clock.apps.delete(name))
    with pytest.raises(ValueError):
        await resolve(clock.apps.push_many(name, [_app()]))

    assert await _pushed(clock) == []


async def test_an_app_with_nothing_to_show_is_not_sent(clock: _Clock) -> None:
    with pytest.raises(ValueError, match="something to show"):
        await resolve(clock.apps.push("blank", PushedApp(duration_ms=5000)))
    with pytest.raises(ValueError, match="app 1"):
        await resolve(clock.apps.push_many("blank", [_app(), PushedApp()]))

    assert await _pushed(clock) == []


async def test_a_list_with_too_long_names_is_not_sent(clock: _Clock) -> None:
    with pytest.raises(ValueError, match="too long"):
        await resolve(clock.apps.push_many("n" * 31, [_app() for _ in range(11)]))

    assert await _pushed(clock) == []


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"text": "a", "lifetimeExpiry": "Mark"}, "lifetimeExpiry"),
        ({"text": "a", "lifetimeExpiry": None}, "lifetimeExpiry"),
        ({"text": "a", "hold": True}, "hold"),
        ({"text": "a", "name": "x"}, "name"),
        ({"text": "a", "stack": True}, "stack"),
    ],
    ids=["case", "null", "hold", "name", "stack"],
)
async def test_the_clock_refuses_what_the_library_does_not_build(
    clock: _Clock, body: dict[str, Any], field: str
) -> None:
    with pytest.raises(InvalidValueError) as error:
        await resolve(clock._send(_raw("PUT", f"{_PUSHED}/raw", body)))

    assert error.value.status == 422
    assert error.value.field == field
    assert await _pushed(clock) == []


async def test_the_clock_refuses_an_empty_body(clock: _Clock) -> None:
    with pytest.raises(InvalidValueError) as error:
        await resolve(clock._send(_raw("PUT", f"{_PUSHED}/raw", {})))

    assert error.value.status == 422
    assert await _pushed(clock) == []


async def test_a_notification_with_a_wrong_expiry_is_refused(clock: _Clock) -> None:
    body = {"text": "a", "lifetimeExpiry": "bogus"}

    with pytest.raises(InvalidValueError) as error:
        await resolve(clock._send(_raw("POST", "/api/v1/notifications", body)))

    assert error.value.field == "lifetimeExpiry"
    assert await _pushed(clock) == []


async def _set_order(clock: _Clock, order: list[str]) -> None:
    # Raw until the order has a method: replaced by I29.
    body = {"disabled": [], "order": order}
    await resolve(clock._send(_raw("PUT", f"{_APPS}/order", body)))


@pytest.fixture
async def _order_reset(clock: _Clock) -> AsyncIterator[None]:
    await _set_order(clock, [])
    yield
    await _set_order(clock, [])


async def test_a_fresh_clock_lists_its_built_in_apps(clock: _Clock) -> None:
    entries = await _entries(clock)

    built_in = {e.name: e for e in entries if e.origin == "builtin"}
    assert {"Time", "Date"} <= built_in.keys()
    for entry in built_in.values():
        assert entry.present is True
        assert entry.slot is None


async def test_no_entry_has_a_field_the_library_does_not_know(clock: _Clock) -> None:
    await resolve(clock.apps.push("extra", _app(icon="1")))

    entries = await _entries(clock)

    assert entries
    assert [e.name for e in entries if e.model_extra] == []


async def test_a_pushed_app_has_an_icon_only_if_it_was_pushed_with_one(
    clock: _Clock,
) -> None:
    await resolve(clock.apps.push("with", _app(icon="1")))
    await resolve(clock.apps.push("without", _app()))

    with_icon = await _entry(clock, "with")
    without_icon = await _entry(clock, "without")

    assert with_icon is not None
    assert with_icon.origin == "pushed"
    assert with_icon.icon == "1"
    assert without_icon is not None
    assert without_icon.origin == "pushed"
    assert without_icon.icon is None
    assert "icon" not in without_icon.model_fields_set


async def test_the_names_of_the_entries_are_unique(clock: _Clock) -> None:
    await resolve(clock.apps.push("Time", _app()))
    await resolve(clock.apps.push("other", _app()))

    names = [e.name for e in await _entries(clock)]

    assert len(names) == len(set(names))


async def test_a_deleted_app_stays_in_the_order_as_absent(
    clock: _Clock, _order_reset: None
) -> None:
    await resolve(clock.apps.push("kept", _app()))
    await _set_order(clock, ["kept"])

    await resolve(clock.apps.delete("kept"))

    entry = await _entry(clock, "kept")
    assert entry is not None
    assert entry.present is False
    assert entry.origin is None
    assert entry.slot == 0


async def test_no_entry_of_awtrix_linux_has_script_or_module_fields(
    clock: _Clock,
) -> None:
    # Not seen on this platform: scripts and modules follow the upstream docs.
    await resolve(clock.apps.push("plain", _app()))

    for entry in await _entries(clock):
        assert entry.error is None
        assert entry.meta is None
        assert entry.import_name is None
        assert entry.skipped is None
        assert entry.headless is None
        assert entry.ondemand is None


async def test_an_order_is_listed_with_its_slots_first(
    clock: _Clock, _order_reset: None
) -> None:
    await resolve(clock.apps.push("p1", _app()))
    await resolve(clock.apps.push("p2", _app()))
    await _set_order(clock, ["p2", "ghost", "p1"])

    entries = await _entries(clock)

    assert [(e.name, e.slot) for e in entries[:3]] == [
        ("p2", 0),
        ("ghost", 1),
        ("p1", 2),
    ]
    assert all(e.slot is None for e in entries[3:])


@pytest.mark.parametrize("fast", [True, False])
async def test_showing_a_pushed_app_makes_the_screen_show_it(
    clock: _Clock, fast: bool
) -> None:
    await _push_marked(clock, {"first": _RED, "second": _BLUE})
    await resolve(clock.apps.show("first", fast=True))
    await _wait_until_shown(clock, _RED)

    await resolve(clock.apps.show("second", fast=fast))

    await _wait_until_shown(clock, _BLUE)
    await _wait_until_current(clock, "second")


@pytest.mark.parametrize("name", ["Time", "Date"])
async def test_showing_a_built_in_app_leaves_the_clock_valid(
    clock: _Clock, name: str
) -> None:
    await resolve(clock.apps.show(name, fast=True))

    await _wait_until_current(clock, name)
    present = {e.name: e.present for e in await _entries(clock)}
    assert present["Time"] is True
    assert present["Date"] is True


async def test_showing_an_unknown_app_is_refused_and_changes_nothing(
    clock: _Clock,
) -> None:
    await _push_marked(clock, {"shown": _GREEN})
    await resolve(clock.apps.show("shown", fast=True))
    await _wait_until_shown(clock, _GREEN)

    # Observed on awtrix-linux, not seen on a clock: 404 for an unknown name.
    with pytest.raises(NotFoundError) as error:
        await resolve(clock.apps.show("never-pushed", fast=True))

    assert error.value.status == 404
    assert (await resolve(clock.device.state())).current_app == "shown"
    assert _count(await _screen(clock), _GREEN) >= _MARKED


async def test_showing_a_deleted_app_is_refused(clock: _Clock) -> None:
    # Observed on awtrix-linux, not seen on a clock: 404 for a deleted app.
    await _push_marked(clock, {"gone": _GREEN})
    await resolve(clock.apps.delete("gone"))

    with pytest.raises(NotFoundError):
        await resolve(clock.apps.show("gone", fast=True))


async def test_next_and_previous_move_through_the_apps(clock: _Clock) -> None:
    await _push_marked(clock, {"one": _RED, "two": _BLUE})
    await resolve(clock.apps.show("one", fast=True))
    await _wait_until_shown(clock, _RED)

    await resolve(clock.apps.next())
    await _wait_until_shown(clock, _BLUE)
    await _wait_until_current(clock, "two")

    await resolve(clock.apps.previous())
    await _wait_until_shown(clock, _RED)
    await _wait_until_current(clock, "one")


async def test_next_and_previous_work_with_the_built_in_apps_only(
    clock: _Clock,
) -> None:
    # Observed on awtrix-linux, not seen on a clock: with the built-in apps only,
    # next and previous alternate between Time and Date.
    await resolve(clock.apps.show("Time", fast=True))
    await _wait_until_current(clock, "Time")

    await resolve(clock.apps.next())
    await _wait_until_current(clock, "Date")

    await resolve(clock.apps.previous())
    await _wait_until_current(clock, "Time")


@pytest.mark.parametrize(
    ("name", "fast"),
    [
        ("active", True),
        ("next", True),
        ("previous", False),
        ("order", True),
        ("", True),
    ],
)
async def test_showing_with_a_refused_name_is_not_sent(
    clock: _Clock, name: str, fast: bool
) -> None:
    await _push_marked(clock, {"shown": _GREEN})
    await resolve(clock.apps.show("shown", fast=True))
    await _wait_until_current(clock, "shown")

    with pytest.raises(ValueError):
        await resolve(clock.apps.show(name, fast=fast))

    # No app can have these names, so a request that was sent would also change
    # nothing (404 on awtrix-linux). This only shows that the clock is unharmed;
    # the exception is what shows that the library refused the name.
    assert (await resolve(clock.device.state())).current_app == "shown"


@pytest.mark.parametrize("fast", [1, 0, "true", None])
async def test_showing_with_a_fast_that_is_not_a_bool_is_not_sent(
    clock: _Clock, fast: Any
) -> None:
    await _push_marked(clock, {"shown": _GREEN, "other": _RED})
    await resolve(clock.apps.show("shown", fast=True))
    await _wait_until_current(clock, "shown")

    with pytest.raises(ValueError):
        await resolve(clock.apps.show("other", fast=fast))

    assert (await resolve(clock.device.state())).current_app == "shown"
