"""Tests that change a real clock, and put it back.

They run only with ``--hardware-writes``. Each one changes what can be undone,
and a fixture undoes it in a ``finally``. Nothing here plays a sound, and the
apps and notifications are named ``awtrixng-hw-...``, so that they are seen for
what they are. Whether a picture looks right can only be judged by eye, so some
tests say what to look for, with ``-s`` or ``-rP``.

These tests passed on the owner's TC001 on 2026-12-07, run one by one for the
synchronous variants, and on the owner's TC002 on the same day (run details not
recorded here). The owner watched the clocks: the blink time that is read back,
the color of the mood light, the first overlay name that the clock accepts and
the icon of the example are verified there. A first failure on another clock may
be a wrong expectation and not a bug of the library: report it.

The test that shows an app and moves to the next and the previous one
(``test_an_app_is_shown_and_the_next_and_the_previous_are_shown``) passed on the
owner's TC001 and TC002 on 2026-12-09, and the ``LOOK`` lines matched what was
seen, according to the owner; run details are not recorded. What to look for is
printed with ``-s`` or ``-rP``, and a first failure may be a wrong expectation.

The test that switches an app off and on
(``test_an_app_is_switched_off_and_on_again``) passed on the owner's TC001 and
TC002 on 2026-12-09, and the ``LOOK`` lines matched what was seen, according to
the owner; run details are not recorded. What it expects follows the probes of
awtrix-linux and the upstream description. What to look for is printed with
``-s`` or ``-rP``, and a failure may be a wrong expectation.

The tests do not need the clock to be in a certain state. The color and the
brightness that the clock remembers for the mood light cannot be restored
exactly, as they cannot be read while the light is off.
"""

import asyncio

import pytest

from awtrixng import AppInfo, Color, Notification, PushedApp
from tests.clients import resolve
from tests.hardware.conftest import Clock, Names

_RED = Color(255, 0, 0)
_GREEN = Color(0, 255, 0)
_BLUE = Color(0, 0, 255)
# A change shows after a moment, and the owner needs time to see it.
_LOOK = 1.5
# A pushed app shows only when its turn comes in the rotation. The owner saw
# 7 s per app on a TC001 with only the Time app running. This is what was
# observed on one clock, not a verified general value. One Time turn plus one
# turn of the pushed app is about 16 s.
_ONE_APP_TURN = 16.0
# The same, with two pushed apps: one Time turn plus two turns, about 23 s.
_TWO_APPS_TURN = 23.0
# The pause after showing and moving, so that the owner can see the app. The
# owner saw about 7 s per app on a TC001 and chose 9 s for it; it is a choice,
# not a measured value. The app that is shown stays about that long before the
# rotation goes on.
_SHOWN_APP_TURN = 9.0

pytestmark = pytest.mark.usefixtures("restored")


def _look(what: str) -> None:
    """Say what the owner should see now."""
    print(f"LOOK: {what}")


async def _entry(clock: Clock, name: str) -> AppInfo:
    for entry in await resolve(clock.apps.list()):
        if entry.name == name:
            return entry
    pytest.fail(f"the clock does not list the app {name!r}")


async def _wait() -> None:
    await asyncio.sleep(_LOOK)


async def test_an_indicator_is_set_and_cleared(clock: Clock) -> None:
    await resolve(clock.indicators.set(1, color=_GREEN, blink_ms=500))
    state = await resolve(clock.device.state())
    assert state.indicators is not None
    assert state.indicators[0].on is True
    # Verified on the owner's TC001 and TC002 on 2026-12-07.
    assert state.indicators[0].blink_ms == 500
    # The owner's observation on a TC001: indicator 1 is the green arrow at the
    # right edge.
    _look("indicator 1, the arrow at the right edge, blinks green")
    await _wait()

    await resolve(clock.indicators.clear(1))

    state = await resolve(clock.device.state())
    assert state.indicators is not None
    assert state.indicators[0].on is False


async def test_a_notification_is_sent_and_dismissed(clock: Clock, names: Names) -> None:
    name = names.notification("note")

    await resolve(
        clock.notifications.send(
            Notification(text="awtrixng", text_color=_BLUE, hold=True, name=name)
        )
    )
    _look("the text 'awtrixng' in blue, held on the display")
    await _wait()

    await resolve(clock.notifications.dismiss(name))


async def test_the_example_of_the_specification_works(
    clock: Clock, names: Names
) -> None:
    # The example of section 3.3 of the specification, without its sound, as no
    # test makes a noise. Its name has the prefix of the tests.
    name = names.notification("doorbell")

    await resolve(
        clock.notifications.send(
            Notification(
                text="Doorbell",
                icon="1234",
                text_color="#FF0000",
                hold=True,
                name=name,
            )
        )
    )
    _look("'Doorbell' in red, held on the display")
    await _wait()

    await resolve(clock.notifications.dismiss(name))


async def test_an_app_is_pushed_and_deleted(clock: Clock, names: Names) -> None:
    name = names.app("one")

    await resolve(clock.apps.push(name, PushedApp(text="one", text_color=_GREEN)))
    _look(
        "after the clock has shown the Time app for its turn, the app 'one' in "
        f"green shows for a few seconds (waiting {_ONE_APP_TURN:.0f} s)"
    )
    await asyncio.sleep(_ONE_APP_TURN)

    await resolve(clock.apps.delete(name))


async def test_several_apps_are_pushed_and_deleted(clock: Clock, names: Names) -> None:
    name = names.app("many")

    await resolve(
        clock.apps.push_many(
            name,
            [
                PushedApp(text="a", text_color=_RED),
                PushedApp(text="b", text_color=_BLUE),
            ],
        )
    )
    _look(
        "after the clock has shown the Time app for its turn, the app 'a' in "
        "red and then the app 'b' in blue show for a few seconds each "
        f"(waiting {_TWO_APPS_TURN:.0f} s)"
    )
    await asyncio.sleep(_TWO_APPS_TURN)

    await resolve(clock.apps.delete(name))


async def test_the_display_is_switched_off_and_on(clock: Clock) -> None:
    await resolve(clock.display.off())
    assert (await resolve(clock.display.state())).power is False
    _look("the display is dark")
    await _wait()

    await resolve(clock.display.on())

    assert (await resolve(clock.display.state())).power is True


async def test_an_overlay_is_set_and_removed(clock: Clock) -> None:
    capabilities = await resolve(clock.device.capabilities())
    assert capabilities.overlays
    overlay = capabilities.overlays[0]

    await resolve(clock.display.set_overlay(overlay))
    assert (await resolve(clock.display.state())).overlay is not None
    _look(f"the overlay {overlay!r} over the apps")
    await _wait()

    await resolve(clock.display.set_overlay(None))

    assert (await resolve(clock.display.state())).overlay is None


async def test_the_mood_light_is_set_and_cleared(clock: Clock) -> None:
    await resolve(clock.display.set_moodlight(color=_BLUE, brightness=40))
    light = (await resolve(clock.display.state())).moodlight
    assert light is not None
    # Verified on the owner's TC001 and TC002 on 2026-12-07.
    assert light.color == _BLUE
    _look("the whole display is dim blue")
    await _wait()

    await resolve(clock.display.clear_moodlight())

    assert (await resolve(clock.display.state())).moodlight is None


async def test_an_app_is_shown_and_the_next_and_the_previous_are_shown(
    clock: Clock, names: Names
) -> None:
    name = names.app("shown")
    await resolve(clock.apps.push(name, PushedApp(text="shown", text_color=_RED)))

    await resolve(clock.apps.show(name, fast=True))
    _look(
        "the app 'shown' in red is on the display at once, without waiting for "
        f"its turn (waiting {_SHOWN_APP_TURN:.0f} s)"
    )
    await asyncio.sleep(_SHOWN_APP_TURN)

    await resolve(clock.apps.next())
    await resolve(clock.apps.previous())
    _look(
        "the display moved to whatever app is next (Time, Date or an app of the "
        "owner, as next is not limited to the apps of the tests) and went back, "
        f"so 'shown' in red is on the display again (waiting {_SHOWN_APP_TURN:.0f} s)"
    )
    await asyncio.sleep(_SHOWN_APP_TURN)

    await resolve(clock.apps.delete(name))


async def test_an_app_is_switched_off_and_on_again(clock: Clock, names: Names) -> None:
    name = names.switched_app("switch")
    await resolve(clock.apps.push(name, PushedApp(text="switch", text_color=_BLUE)))
    entry = await _entry(clock, name)
    assert (entry.enabled, entry.in_loop) == (True, True)

    await resolve(clock.apps.set_enabled(name, False))
    entry = await _entry(clock, name)
    assert (entry.enabled, entry.in_loop) == (False, False)
    _look(
        "the app 'switch' in blue is not in the rotation: it does not show "
        f"(waiting {_ONE_APP_TURN:.0f} s)"
    )
    await asyncio.sleep(_ONE_APP_TURN)

    await resolve(clock.apps.set_enabled(name, True))
    entry = await _entry(clock, name)
    assert (entry.enabled, entry.in_loop) == (True, True)
    _look(
        "after the clock has shown the Time app for its turn, the app 'switch' in "
        f"blue shows for a few seconds again (waiting {_ONE_APP_TURN:.0f} s)"
    )
    await asyncio.sleep(_ONE_APP_TURN)
