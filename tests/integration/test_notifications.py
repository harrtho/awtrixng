"""Tests of the notification routes against awtrix-linux.

A notification is seen on the screen, so the tests mark theirs with a background
color that the idle clock does not draw, and read the capture of the screen. The
captures are polled coarsely, and no test asserts how long a notification
stays, beyond that a held one is still there after the time of a plain one.

The queue is memory of the program that all tests of this folder share, and a
held notification stays until it is dismissed. So the display is switched on and
the mood light off before and after each test, and the queue is emptied. The
requests that queue a notification are counted, so that a test that queued a few
needs only as many dismissals; one that queued many dismisses them all, and one
that queued none dismisses nothing if the clock is seen idle. The tests run one
after the other.

No test sends a sound that the clock could play: awtrix-linux has no audio, so
playback cannot be seen, and it is left to the checks on a clock. The empty
notifications that the library refuses are sent as raw requests, to see what the
clock does with them.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from typing import Any
from urllib.parse import quote

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    InsufficientStorageError,
    NotFoundError,
    Notification,
    Screen,
)
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient

# Colors that the idle clock, which shows the time or the date, does not draw.
_GREEN = Color(0, 170, 85)
_BLUE = Color(0, 85, 170)
_MARKED = 300

_DEADLINE = 8.0
_STEP = 0.25
# A notification that is not held goes after about seven seconds.
_LONGER_THAN_A_PLAIN_ONE = 10.0
# The queue holds 32 notifications, the one that is shown included, by the
# documentation of the firmware.
_QUEUE = 32
# More than the queue holds, so that every notification is dismissed.
_DRAIN_ATTEMPTS = _QUEUE + 8
# A test that queued more than this dismisses as many as the queue can hold.
_FEW = 4
_NOTIFICATIONS = "/api/v1/notifications"


def _packed(color: Color) -> int:
    return color.r << 16 | color.g << 8 | color.b


def _count(screen: Screen, color: Color) -> int:
    return screen.pixels.count(_packed(color))


def _shows(color: Color) -> Callable[[Screen], bool]:
    return lambda screen: _count(screen, color) >= _MARKED


def _is_idle(screen: Screen) -> bool:
    """Tell whether the screen shows the idle clock: something lit, no marker."""
    return (
        any(screen.pixels)
        and _count(screen, _GREEN) < _MARKED
        and _count(screen, _BLUE) < _MARKED
    )


def _is_blank(screen: Screen) -> bool:
    return not any(screen.pixels)


async def _capture(clock: _Clock) -> Screen:
    return await resolve(clock.display.screen())


async def _wait_for(
    clock: _Clock,
    wanted: Callable[[Screen], bool],
    what: str,
    *,
    consecutive: int = 1,
    step: float = _STEP,
) -> Screen:
    """Return a capture that is as wanted, or fail at the deadline.

    With ``consecutive`` above 1, that many captures in a row must be as wanted,
    so that a picture seen for a moment does not count.
    """
    end = time.monotonic() + _DEADLINE
    seen = 0
    while True:
        screen = await _capture(clock)
        seen = seen + 1 if wanted(screen) else 0
        if seen >= consecutive:
            return screen
        if time.monotonic() > end:
            pytest.fail(f"the screen did not show {what} within {_DEADLINE} s")
        await asyncio.sleep(step)


async def _wait_until_idle(clock: _Clock, *, step: float = _STEP) -> None:
    await _wait_for(clock, _is_idle, "the idle clock", consecutive=2, step=step)


async def _wait_until_blank(clock: _Clock) -> None:
    await _wait_for(clock, _is_blank, "a blank screen", consecutive=2)


class _Queued:
    """The number of requests that queued a notification since the last drain."""

    def __init__(self) -> None:
        self.count = 0


_queued = _Queued()


_DRAIN_STEP = 0.1


class _Ended:
    """Tell whether the last drain ended with the clock seen idle."""

    def __init__(self) -> None:
        self.clean = False


_ended = _Ended()


async def _drain(clock: _Clock, *, everything: bool = False) -> None:
    """Dismiss the notifications that were queued, and wait for the clock.

    Each dismissal removes the one that is shown, so one for each queued request
    is enough. With ``everything``, or after many requests, as many are made as
    the queue can hold, and the clock is looked at again after a moment, in case
    a notification was still on its way. Nothing is dismissed when no request
    queued one, and the clock is idle.
    """
    _ended.clean = False
    many = everything or _queued.count > _FEW
    attempts = _DRAIN_ATTEMPTS if many else _queued.count
    _queued.count = 0
    if attempts == 0 and _is_idle(await _capture(clock)):
        _ended.clean = True
        return
    for _ in range(max(attempts, 1)):
        await resolve(clock.notifications.dismiss())
    await _wait_until_idle(clock, step=_DRAIN_STEP)
    if many:
        await asyncio.sleep(0.5)
        await resolve(clock.notifications.dismiss())
        await _wait_until_idle(clock, step=_DRAIN_STEP)
    _ended.clean = True


@pytest.fixture(autouse=True)
async def _empty_queue(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[None]:
    """Start and end with an empty queue, the display on and the mood light off.

    Every request that queues a notification is counted, also one that is made
    by hand with ``_send``, and the count tells how much is left to dismiss. The
    queue is emptied at the first test, and after any test only when the last
    drain did not end with the clock seen idle.
    """
    send = clock._send

    def counting_send(operation: Operation[Any]) -> Any:
        if operation.method == "POST" and operation.path == _NOTIFICATIONS:
            _queued.count += 1
        return send(operation)

    monkeypatch.setattr(clock, "_send", counting_send)
    await resolve(clock.display.on())
    await resolve(clock.display.clear_moodlight())
    if not _ended.clean:
        await _drain(clock, everything=True)
    yield
    await resolve(clock.display.on())
    await resolve(clock.display.clear_moodlight())
    await _drain(clock)


def _notification(color: Color = _GREEN, **fields: Any) -> Notification:
    """Return a notification that covers the screen with ``color``."""
    return Notification(text="a", background_color=color, **fields)


def _raw(method: str, path: str, body: object = None) -> Operation[None]:
    """Return a request that the library does not build, or refuses to build."""
    return Operation(method=method, path=path, json_body=body, parse=parse_ok)


async def _send_raw(clock: _Clock, body: object) -> None:
    await resolve(clock._send(_raw("POST", _NOTIFICATIONS, body)))


async def test_a_notification_is_sent_and_dismissed_by_its_name(clock: _Clock) -> None:
    await resolve(clock.notifications.send(_notification(hold=True, name="door")))
    await _wait_for(clock, _shows(_GREEN), "the notification")

    await resolve(clock.notifications.dismiss("door"))

    await _wait_until_idle(clock)


async def test_a_name_that_is_dismissed_is_unknown_afterwards(clock: _Clock) -> None:
    await resolve(clock.notifications.send(_notification(hold=True, name="door")))
    await resolve(clock.notifications.dismiss("door"))

    with pytest.raises(NotFoundError) as error:
        await resolve(clock.notifications.dismiss("door"))

    assert error.value.status == 404


async def test_a_name_that_was_never_sent_is_unknown(clock: _Clock) -> None:
    with pytest.raises(NotFoundError):
        await resolve(clock.notifications.dismiss("never-sent"))


async def test_dismissing_the_shown_one_with_nothing_shown_is_answered(
    clock: _Clock,
) -> None:
    await resolve(clock.notifications.dismiss())
    await resolve(clock.notifications.dismiss())

    await _wait_until_idle(clock)


async def test_dismissing_the_shown_one_removes_it(clock: _Clock) -> None:
    await resolve(clock.notifications.send(_notification(hold=True)))
    await _wait_for(clock, _shows(_GREEN), "the notification")

    await resolve(clock.notifications.dismiss())

    await _wait_until_idle(clock)


async def test_a_waiting_notification_is_dismissed_by_its_name(clock: _Clock) -> None:
    await resolve(clock.notifications.send(_notification(_GREEN, hold=True, name="a")))
    await resolve(clock.notifications.send(_notification(_BLUE, hold=True, name="b")))
    await _wait_for(clock, _shows(_GREEN), "the first notification")

    await resolve(clock.notifications.dismiss("b"))

    # The one that is shown stays.
    assert _shows(_GREEN)(await _capture(clock))
    await resolve(clock.notifications.dismiss("a"))

    # Nothing is left behind it to be shown.
    await _wait_until_idle(clock)
    await asyncio.sleep(1)
    await _wait_until_idle(clock)


async def test_a_waiting_notification_is_shown_after_the_one_before(
    clock: _Clock,
) -> None:
    await resolve(clock.notifications.send(_notification(_GREEN, hold=True)))
    await resolve(clock.notifications.send(_notification(_BLUE, hold=True)))
    await _wait_for(clock, _shows(_GREEN), "the first notification")
    assert _count(await _capture(clock), _BLUE) < _MARKED

    await resolve(clock.notifications.dismiss())

    await _wait_for(clock, _shows(_BLUE), "the second notification")


async def test_a_held_notification_stays_until_it_is_dismissed(clock: _Clock) -> None:
    await resolve(clock.notifications.send(_notification(hold=True)))
    await _wait_for(clock, _shows(_GREEN), "the notification")

    await asyncio.sleep(_LONGER_THAN_A_PLAIN_ONE)

    assert _shows(_GREEN)(await _capture(clock))
    await resolve(clock.notifications.dismiss())
    await _wait_until_idle(clock)


async def test_a_notification_without_hold_goes_by_itself(clock: _Clock) -> None:
    await resolve(clock.notifications.send(_notification(duration_ms=1000)))
    await _wait_for(clock, _shows(_GREEN), "the notification")

    await _wait_until_idle(clock)


async def test_a_notification_without_stack_replaces_the_one_that_is_shown(
    clock: _Clock,
) -> None:
    await resolve(clock.notifications.send(_notification(_GREEN, hold=True)))
    await _wait_for(clock, _shows(_GREEN), "the first notification")

    await resolve(
        clock.notifications.send(_notification(_BLUE, hold=True, stack=False))
    )
    await _wait_for(clock, _shows(_BLUE), "the second notification")
    await resolve(clock.notifications.dismiss())

    # The first one was replaced, not queued behind.
    await _wait_until_idle(clock)
    await asyncio.sleep(1)
    await _wait_until_idle(clock)


async def test_a_full_queue_refuses_a_notification_unless_it_does_not_stack(
    clock: _Clock,
) -> None:
    try:
        for number in range(_QUEUE):
            await resolve(
                clock.notifications.send(
                    Notification(text="a", hold=True, name=f"n{number}")
                )
            )

        with pytest.raises(InsufficientStorageError) as error:
            await resolve(
                clock.notifications.send(Notification(text="a", hold=True, name="over"))
            )
        assert type(error.value) is InsufficientStorageError
        assert error.value.status == 507
        assert "storage full" in str(error.value)
        assert "not saved" not in str(error.value)

        # Without stack, it takes the place of the one that is shown.
        await resolve(
            clock.notifications.send(
                Notification(text="a", hold=True, name="replaces", stack=False)
            )
        )
        with pytest.raises(NotFoundError):
            await resolve(clock.notifications.dismiss("n0"))
        await resolve(clock.notifications.dismiss("replaces"))
        with pytest.raises(NotFoundError):
            await resolve(clock.notifications.dismiss("over"))
    finally:
        await _drain(clock, everything=True)

    for number in range(_QUEUE):
        with pytest.raises(NotFoundError):
            await resolve(clock.notifications.dismiss(f"n{number}"))


@pytest.mark.parametrize("sound", [None, ""], ids=["null", "empty"])
async def test_a_notification_without_a_sound_is_accepted(
    clock: _Clock, sound: str | None
) -> None:
    await resolve(clock.notifications.send(_notification(hold=True, sound=sound)))

    await _wait_for(clock, _shows(_GREEN), "the notification")


@pytest.mark.parametrize("duration_ms", [0, 1, 1500, 2**31 - 1, 2**31, 2**63 - 1])
async def test_a_duration_that_is_allowed_is_accepted(
    clock: _Clock, duration_ms: int
) -> None:
    # A duration of 1 ms is over before the screen is read, so only the answer
    # is looked at.
    await resolve(clock.notifications.send(_notification(duration_ms=duration_ms)))


@pytest.mark.parametrize("repeat", [0, 1, 2, 2**31 - 1])
async def test_a_repeat_that_is_allowed_is_accepted(clock: _Clock, repeat: int) -> None:
    await resolve(clock.notifications.send(_notification(hold=True, repeat=repeat)))

    await _wait_for(clock, _shows(_GREEN), "the notification")


@pytest.mark.parametrize(
    "body",
    [{}, {"text": ""}, {"name": "empty"}, {"hold": True}, {"icons": []}],
    ids=["nothing", "empty-text", "name-only", "hold-only", "empty-icons"],
)
async def test_the_clock_queues_a_notification_with_nothing_to_show(
    clock: _Clock, body: dict[str, Any]
) -> None:
    # The library refuses these bodies, as the clock takes them and shows a
    # blank screen.
    await _send_raw(clock, body)

    await _wait_until_blank(clock)


async def test_the_library_does_not_send_a_notification_with_nothing_to_show(
    clock: _Clock,
) -> None:
    with pytest.raises(ValueError, match="must hold something to show or play"):
        await resolve(clock.notifications.send(Notification(hold=True, name="empty")))

    await asyncio.sleep(1)
    await _wait_until_idle(clock)


async def test_a_black_background_is_content_that_shows_nothing(clock: _Clock) -> None:
    await resolve(
        clock.notifications.send(Notification(background_color=Color(0, 0, 0)))
    )

    await _wait_until_blank(clock)


@pytest.mark.parametrize(
    "name",
    ["a b", " ", " door ", "100%", "a%20b", "café ☃", "what? #1\\", "a\tb"],
)
async def test_a_name_with_special_characters_is_dismissed_by_the_name(
    clock: _Clock, name: str
) -> None:
    await resolve(clock.notifications.send(_notification(hold=True, name=name)))
    await _wait_for(clock, _shows(_GREEN), "the notification")

    await resolve(clock.notifications.dismiss(name))

    await _wait_until_idle(clock)
    with pytest.raises(NotFoundError):
        await resolve(clock.notifications.dismiss(name))


@pytest.mark.parametrize("name", ["a\nb", "a\rb", "ab\n"])
async def test_a_name_with_a_line_break_cannot_be_dismissed_by_name(
    clock: _Clock, name: str
) -> None:
    # The library refuses such a name, so the requests are made by hand.
    with pytest.raises(ValueError, match="line break"):
        Notification(text="a", name=name)
    with pytest.raises(ValueError, match="line break"):
        await resolve(clock.notifications.dismiss(name))
    await _send_raw(
        clock,
        {"text": "a", "backgroundColor": "#00AA55", "hold": True, "name": name},
    )
    await _wait_for(clock, _shows(_GREEN), "the notification")
    path = "/api/v1/notifications/" + quote(name, safe="")

    with pytest.raises(NotFoundError):
        await resolve(clock._send(_raw("DELETE", path)))

    assert _shows(_GREEN)(await _capture(clock))
