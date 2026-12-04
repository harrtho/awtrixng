"""Tests that change a real clock, and put it back.

They run only with ``--hardware-writes``. Each one changes what can be undone,
and a fixture undoes it in a ``finally``. Nothing here plays a sound, and the
apps and notifications are named ``awtrixng-hw-...``, so that they are seen for
what they are. Whether a picture looks right can only be judged by eye, so some
tests say what to look for, with ``-s`` or ``-rP``.

None of them has ever run on a real clock, so every expectation is unverified on
a real clock: the blink time that is read back, the color of the mood light, a
first overlay name that the clock accepts, and the icon of the example. A first
failure may be a wrong expectation and not a bug of the library: report it.

The tests do not need the clock to be in a certain state. The color and the
brightness that the clock remembers for the mood light cannot be restored
exactly, as they cannot be read while the light is off.
"""

import asyncio

import pytest

from awtrixng import Color, Notification, PushedApp
from tests.clients import resolve
from tests.hardware.conftest import Clock, Names

_RED = Color(255, 0, 0)
_GREEN = Color(0, 255, 0)
_BLUE = Color(0, 0, 255)
# A change shows after a moment, and the owner needs time to see it.
_LOOK = 1.5

pytestmark = pytest.mark.usefixtures("restored")


def _look(what: str) -> None:
    """Say what the owner should see now."""
    print(f"LOOK: {what}")


async def _wait() -> None:
    await asyncio.sleep(_LOOK)


async def test_an_indicator_is_set_and_cleared(clock: Clock) -> None:
    await resolve(clock.indicators.set(1, color=_GREEN, blink_ms=500))
    state = await resolve(clock.device.state())
    assert state.indicators is not None
    assert state.indicators[0].on is True
    # Unverified on a real clock.
    assert state.indicators[0].blink_ms == 500
    _look("the top indicator blinks green")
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
    _look("an app 'one' in green is among the apps")
    await _wait()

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
    _look("two apps, 'a' in red and 'b' in blue, are among the apps")
    await _wait()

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
    # Unverified on a real clock.
    assert light.color == _BLUE
    _look("the whole display is dim blue")
    await _wait()

    await resolve(clock.display.clear_moodlight())

    assert (await resolve(clock.display.state())).moodlight is None
