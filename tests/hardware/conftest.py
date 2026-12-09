"""Fixtures of the tests that run against real clocks.

Every test of this folder is a hardware test. None runs without ``--hardware``,
and the clients that the fixtures make send through the safety transport, which
refuses what cannot be undone. A clock is used only after its platform and
firmware have been checked, and one that fails the check skips its tests only.
"""

from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field

import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, NotFoundError
from tests.clients import resolve
from tests.hardware.config import (
    SPECS,
    ConfigError,
    DeviceConfig,
    DeviceSpec,
    read_device,
)
from tests.hardware.guard import check_clock
from tests.hardware.transport import NAME_PREFIX, safe_async_transport, safe_transport

# Where to remember why a clock was refused, once for the whole run.
_GuardResults = dict[str, str | None]
Clock = AwtrixClient | AsyncAwtrixClient

# A clock that is busy or away is skipped soon, not waited for.
_GUARD_TIMEOUT = 3.0


def pytest_itemcollected(item: pytest.Item) -> None:
    """Mark every test of this folder, so that it is skipped without --hardware."""
    item.add_marker(pytest.mark.hardware)


@pytest.fixture(scope="session", autouse=True)
def _opted_in(pytestconfig: pytest.Config) -> None:
    """Skip every test of this folder unless ``--hardware`` was given.

    This is a fixture of its own, so that a test that replaces another fixture
    does not remove the check.
    """
    if not pytestconfig.getoption("--hardware", default=False):
        pytest.skip("needs --hardware")


@pytest.fixture(scope="session")
def writes_enabled(pytestconfig: pytest.Config) -> bool:
    """Return whether ``--hardware-writes`` was given."""
    return bool(pytestconfig.getoption("--hardware-writes", default=False))


@pytest.fixture
def writes(writes_enabled: bool) -> None:
    """Skip the test unless ``--hardware-writes`` was given."""
    if not writes_enabled:
        pytest.skip("needs --hardware-writes")


@pytest.fixture(scope="session")
def _guard_results() -> _GuardResults:
    return {}


def _guard(config: DeviceConfig) -> str | None:
    """Return why a clock must not be used, or ``None``.

    This is the only request that is sent before a test runs, and it only reads.
    """
    try:
        client = AwtrixClient(
            config.url,
            username=config.username,
            password=config.password,
            timeout=_GUARD_TIMEOUT,
            max_retries=0,
            transport=safe_transport(writes=False),
        )
    except (TypeError, ValueError):
        return "the address or the login is not valid"
    with client:
        return check_clock(client, config.spec)


@pytest.fixture(params=SPECS, ids=[spec.id for spec in SPECS])
def device_spec(request: pytest.FixtureRequest) -> DeviceSpec:
    """Return the model of clock that the test runs against."""
    spec: DeviceSpec = request.param
    return spec


@pytest.fixture
def device_config(
    device_spec: DeviceSpec, _guard_results: _GuardResults
) -> DeviceConfig:
    """Return the configuration of a clock that has passed the check.

    The test is skipped if the clock is not configured, or fails the check.
    """
    try:
        config = read_device(device_spec)
    except ConfigError as error:
        pytest.fail(str(error), pytrace=False)
    if config is None:
        pytest.skip(f"{device_spec.url_variable} is not set")
    if device_spec.id not in _guard_results:
        _guard_results[device_spec.id] = _guard(config)
    reason = _guard_results[device_spec.id]
    if reason is not None:
        pytest.skip(f"{device_spec.id}: {reason}")
    return config


@pytest.fixture(params=["sync", "async"])
async def clock(
    request: pytest.FixtureRequest, device_config: DeviceConfig, writes_enabled: bool
) -> AsyncIterator[Clock]:
    """Return a client of the clock, once of each kind.

    It sends through the safety transport, which lets it change the clock only
    with ``--hardware-writes``, and then only what can be undone.
    """
    if request.param == "sync":
        with AwtrixClient(
            device_config.url,
            username=device_config.username,
            password=device_config.password,
            transport=safe_transport(writes=writes_enabled),
        ) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(
            device_config.url,
            username=device_config.username,
            password=device_config.password,
            transport=safe_async_transport(writes=writes_enabled),
        ) as async_client:
            yield async_client


@dataclass
class Names:
    """Hands out the names of the apps and notifications of a test.

    They start with ``NAME_PREFIX`` of the safety transport, which refuses to
    change any other name.

    What was handed out is deleted or dismissed when the test ends. An app that
    a test switched off is switched on again before it is deleted, as a switch
    off is kept for an app that is deleted and pushed again.
    """

    apps: list[str] = field(default_factory=list)
    switched: list[str] = field(default_factory=list)
    notifications: list[str] = field(default_factory=list)

    def app(self, suffix: str) -> str:
        """Return the name of an app, which is deleted afterwards."""
        name = f"{NAME_PREFIX}{suffix}"
        self.apps.append(name)
        return name

    def switched_app(self, suffix: str) -> str:
        """Return the name of an app that is switched off, and on afterwards.

        The app is deleted afterwards too.
        """
        name = self.app(suffix)
        self.switched.append(name)
        return name

    def notification(self, suffix: str) -> str:
        """Return the name of a notification, which is dismissed afterwards."""
        name = f"{NAME_PREFIX}{suffix}"
        self.notifications.append(name)
        return name


class _Attempts:
    """Runs steps one after the other, and keeps going if one of them fails."""

    def __init__(self) -> None:
        self._errors: list[Exception] = []

    @contextmanager
    def step(self) -> Iterator[None]:
        try:
            yield
        except Exception as error:  # noqa: BLE001
            self._errors.append(error)

    def raise_first(self) -> None:
        """Raise the first error of the steps, if there was one."""
        if self._errors:
            raise self._errors[0]


async def remove_names(clock: Clock, handed_out: Names) -> None:
    """Dismiss, switch on and delete what was made under the names of a test.

    Each name is handled on its own, so that one that fails does not leave the
    others on the clock. The first error is raised at the end.
    """
    attempts = _Attempts()
    for name in handed_out.notifications:
        with attempts.step(), suppress(NotFoundError):
            await resolve(clock.notifications.dismiss(name))
    for name in handed_out.switched:
        # The clock answers success for a name that it does not have.
        with attempts.step():
            await resolve(clock.apps.set_enabled(name, True))
    for name in handed_out.apps:
        # A test may have deleted its app already.
        with attempts.step(), suppress(NotFoundError):
            await resolve(clock.apps.delete(name))
    attempts.raise_first()


@pytest.fixture
async def names(clock: Clock, writes: None) -> AsyncIterator[Names]:
    """Return the names for a test, and remove what was made under them."""
    handed_out = Names()
    try:
        yield handed_out
    finally:
        await remove_names(clock, handed_out)


@pytest.fixture
async def restored(clock: Clock, writes: None) -> AsyncIterator[None]:
    """Put back what a test changes on the display and the indicators.

    The power switch, the overlay with its settings, the mood light and the
    indicators are read first and set again in a ``finally``, also if the test
    fails. The color and the brightness that the clock remembers for a mood
    light that is off cannot be read, so they are not restored exactly.
    """
    display = await resolve(clock.display.state())
    device = await resolve(clock.device.state())
    settings = display.overlay_settings
    light = display.moodlight
    try:
        yield
    finally:
        attempts = _Attempts()
        for number, indicator in enumerate(device.indicators or [], start=1):
            with attempts.step():
                if indicator.on and indicator.color is not None:
                    await resolve(
                        clock.indicators.set(
                            number,
                            color=indicator.color,
                            blink_ms=indicator.blink_ms or 0,
                            fade_ms=indicator.fade_ms or 0,
                        )
                    )
                else:
                    await resolve(clock.indicators.clear(number))
        with attempts.step():
            if light is None or (light.color is None and light.brightness is None):
                await resolve(clock.display.clear_moodlight())
            else:
                await resolve(
                    clock.display.set_moodlight(
                        color=light.color, brightness=light.brightness
                    )
                )
        with attempts.step():
            if (
                settings is not None
                and settings.speed is not None
                and settings.blend is not None
            ):
                await resolve(
                    clock.display.set_overlay(
                        display.overlay,
                        speed=settings.speed,
                        palette=settings.palette,
                        blend=settings.blend,
                    )
                )
            else:
                await resolve(clock.display.set_overlay(display.overlay))
        with attempts.step():
            await resolve(clock.display.on() if display.power else clock.display.off())
        attempts.raise_first()
