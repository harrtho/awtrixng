"""Tests that only read from a real clock.

They run with ``--hardware``, once for each clock that is configured, and
change nothing.

The expectations for the TC001 (the size of 32 by 8, the platform id, the three
indicators, the lists that are not empty) were verified on the owner's TC001 on
2026-12-07. They are still unverified on a TC002: the size of 52 by 16 comes
from the Linux container in ``docs/platforms.md``. A first failure may be a wrong expectation and
not a bug of the library, so look at what the clock answers before you change
the library.
"""

from tests.clients import resolve
from tests.hardware.config import DeviceSpec
from tests.hardware.conftest import Clock
from tests.hardware.guard import MINIMUM_VERSION, parse_version
from tests.unknown_fields import unknown_fields


async def test_the_state_is_read(clock: Clock) -> None:
    state = await resolve(clock.device.state())

    assert unknown_fields(state) == []
    assert parse_version(state.version) >= parse_version(MINIMUM_VERSION)
    assert state.indicators is not None
    # Verified on the owner's TC001 on 2026-12-07; still unverified on a TC002.
    assert len(state.indicators) == 3


async def test_the_version_is_new_enough(clock: Clock) -> None:
    version = await resolve(clock.device.version())

    assert parse_version(version) >= parse_version(MINIMUM_VERSION)


async def test_the_capabilities_are_those_of_the_model(
    clock: Clock, device_spec: DeviceSpec
) -> None:
    capabilities = await resolve(clock.device.capabilities())

    assert unknown_fields(capabilities) == []
    # Verified on the owner's TC001 on 2026-12-07 (platform id and size);
    # still unverified on a TC002.
    assert capabilities.platform.id == device_spec.platform
    assert capabilities.display is not None
    assert (capabilities.display.width, capabilities.display.height) == (
        device_spec.width,
        device_spec.height,
    )
    # Verified on the owner's TC001 on 2026-12-07; still unverified on a TC002.
    assert capabilities.fonts
    assert capabilities.overlays


async def test_the_display_state_is_read(clock: Clock) -> None:
    state = await resolve(clock.display.state())

    assert unknown_fields(state) == []
    assert isinstance(state.power, bool)


async def test_the_screen_has_the_size_of_the_display(
    clock: Clock, device_spec: DeviceSpec
) -> None:
    screen = await resolve(clock.display.screen())

    # Verified on the owner's TC001 on 2026-12-07; still unverified on a TC002.
    assert (screen.width, screen.height) == (device_spec.width, device_spec.height)
    assert len(screen.pixels) == screen.width * screen.height
    assert all(0 <= pixel <= 0xFFFFFF for pixel in screen.pixels)
    # Only a sanity check: the picture is whatever the clock draws right now.
    assert len(screen.to_png()) > 0
