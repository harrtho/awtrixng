"""Tests of ``system.configure_wifi`` against awtrix-linux.

The method stores the Wi-Fi network with a ``PUT`` to the system and then asks for
a restart. awtrix-linux restarts its program on that request, and nothing is
shared with the other tests of this folder for that reason. Each test starts a
container of its own from the image of the harness, with the restart policy
``unless-stopped``, published on a fixed port of the loopback address so that the
address of the program stays the same after the restart. The helpers are in
``containers.py``. Never the program of ``AWTRIX_LINUX_URL`` is changed or asked
to restart. Docker delays the restarts of a container more and more, so a
container is used for one restart only, and every wait ends at a deadline of
``LIMIT`` seconds.

The tests that change or could restart the program carry the comment ``WRITE``,
as a convention of this folder. All tests need the docker command and the image,
and are skipped without them, or if ``DOCKER_HOST`` names another computer.

The password is a made-up marker text. A test compares what the program holds by
the SHA-256 digest of it, so that a failed comparison prints no text. awtrix-linux
has no setup mode and no Wi-Fi interface, so it only shows that the values are
stored and that the program restarts. The setup mode was not seen on a clock.
"""

import asyncio
import hashlib
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AuthenticationError, AwtrixClient
from tests.clients import resolve
from tests.integration.containers import (
    LIMIT,
    FixedPortContainer,
    docker,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-wifi-test"
_VERSION = "1.3.0"
_USER = "wifi"
_LOGIN_TEXT = "made-up-login-text"
_OLD = "made-up-old-wifi-text"
_NEW = "made-up-new-wifi-text"
# How long a restart that should not happen is waited for.
_QUIET = 1.5


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def container() -> Iterator[tuple[FixedPortContainer, str]]:
    """Return a container of its own that answers, and its address."""
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is changed.
        check_target(url, allow_remote=False)
        yield started, url


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


async def _open(
    kind: str, url: str, username: str | None = None, password: str | None = None
) -> _Clock:
    if kind == "sync":
        return AwtrixClient(url, username=username, password=password)
    return AsyncAwtrixClient(url, username=username, password=password)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


@pytest.fixture
async def clock(
    kind: str, container: tuple[FixedPortContainer, str]
) -> AsyncIterator[_Clock]:
    _, url = container
    opened = await _open(kind, url)
    try:
        yield opened
    finally:
        await _close(opened)


def _stored(url: str, auth: tuple[str, str] | None = None) -> dict[str, Any]:
    """Return the system with the secrets, as the program holds it."""
    answer = httpx.get(
        url + "/api/v1/system", params={"secrets": "1"}, auth=auth, timeout=5
    )
    assert answer.status_code == 200
    stored: dict[str, Any] = answer.json()
    return stored


def _put(url: str, body: dict[str, Any]) -> None:
    assert httpx.put(url + "/api/v1/system", json=body, timeout=5).status_code == 200


def _started_at(container: FixedPortContainer) -> str:
    return docker("inspect", "--format", "{{.State.StartedAt}}", container.name)


async def test_the_values_are_stored_without_a_restart(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: changes a container of its own.
    started, url = container
    restarts_before = started.restarts()

    await resolve(
        clock.system.configure_wifi("net-a", _NEW, hostname="kitchen", reboot=False)
    )
    await asyncio.sleep(_QUIET)

    stored = _stored(url)
    assert stored["wifiSsid"] == "net-a"
    assert stored["hostname"] == "kitchen"
    assert _digest(stored["wifiPass"]) == _digest(_NEW)
    assert started.restarts() == restarts_before


async def test_an_open_network_keeps_the_stored_password(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: changes a container of its own. A password of None leaves the field
    # out, and awtrix-linux kept the stored password.
    _, url = container
    _put(url, {"wifiSsid": "net-a", "wifiPass": _OLD})

    await resolve(clock.system.configure_wifi("net-b", None, reboot=False))

    stored = _stored(url)
    assert stored["wifiSsid"] == "net-b"
    assert _digest(stored["wifiPass"]) == _digest(_OLD)


async def test_the_hostname_stays_without_one(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: changes a container of its own.
    _, url = container
    _put(url, {"hostname": "before"})

    await resolve(clock.system.configure_wifi("net-b", _NEW, reboot=False))

    assert _stored(url)["hostname"] == "before"


async def test_the_program_restarts_once_and_keeps_the_values(
    kind: str, container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: restarts a container of its own.
    started, url = container
    restarts_before = started.restarts()
    started_before = _started_at(started)

    await resolve(clock.system.configure_wifi("net-a", _NEW, hostname="kitchen"))
    started.wait_for_restart(restarts_before)
    # A new client, as the setup of a real clock changes its address.
    fresh = await _open(kind, url)
    try:
        version = await resolve(
            fresh.device.wait_until_online(timeout=LIMIT, interval=0.05)
        )
    finally:
        await _close(fresh)

    stored = _stored(url)
    assert version == _VERSION
    assert started.restarts() == restarts_before + 1
    assert _started_at(started) != started_before
    assert (stored["wifiSsid"], stored["hostname"]) == ("net-a", "kitchen")
    assert _digest(stored["wifiPass"]) == _digest(_NEW)


async def test_a_wrong_login_raises_and_restarts_nothing(
    kind: str, container: tuple[FixedPortContainer, str]
) -> None:
    # WRITE: could restart a container of its own, and must not.
    started, url = container
    _put(url, {"authEnabled": True, "authUser": _USER, "authPass": _LOGIN_TEXT})
    restarts_before = started.restarts()
    started_before = _started_at(started)
    wrong = await _open(kind, url, username=_USER, password="wrong")
    try:
        with pytest.raises(AuthenticationError):
            await resolve(wrong.system.configure_wifi("net-a", _NEW))
    finally:
        await _close(wrong)
    await asyncio.sleep(_QUIET)

    right = _stored(url, auth=(_USER, _LOGIN_TEXT))
    assert right["wifiSsid"] != "net-a"
    assert started.restarts() == restarts_before
    assert _started_at(started) == started_before


_REFUSED: list[tuple[tuple[Any, ...], dict[str, Any]]] = [
    (("", _NEW), {}),
    (("a" * 33, _NEW), {}),
    (("net-a", ""), {}),
    (("net-a", "**********"), {}),
    (("net-a", _NEW), {"hostname": "kitchen.local"}),
    (("net-a", _NEW), {"hostname": ""}),
    (("net-a", _NEW), {"reboot": 1}),
    (("net-a", "p" * 1100), {}),
]


async def test_a_refused_argument_sends_nothing(
    container: tuple[FixedPortContainer, str], clock: _Clock
) -> None:
    # WRITE: could change and restart a container of its own, and must not. One
    # container serves all the arguments, as none of them may reach it.
    started, url = container
    restarts_before = started.restarts()
    started_before = _started_at(started)
    before = _stored(url)

    for arguments, keywords in _REFUSED:
        with pytest.raises(ValueError):
            await resolve(clock.system.configure_wifi(*arguments, **keywords))
    await asyncio.sleep(_QUIET)

    assert _stored(url) == before
    assert started.restarts() == restarts_before
    assert _started_at(started) == started_before
