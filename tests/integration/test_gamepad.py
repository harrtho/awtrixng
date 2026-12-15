"""Tests of the methods of ``gamepad`` against awtrix-linux.

Only what was seen on awtrix-linux is asserted, not what a clock does. The program
runs without Bluetooth: it reports ``gamepad`` and ``gamepadRemote`` and no ``ble``,
and a controller needs a real device, so the slots stay unpaired. The module fails
before any test if the target reports ``ble`` as true, so that nothing here can
search for, pair or forget a real controller. A real clock is never reached.

What was seen: the state with two unpaired slots, empty names and addresses, no
player and an empty list of remotes; the other methods answered 405, and the
login was checked. A phone that registers through ``POST /api/v1/gamepad/remote``
is listed for about a second, with the name ``Phone`` if it gave none, and a
second phone of the same player replaces the first. With the scripting switched
off and the program restarted, the flags vanished and the route answered 404.
The routes to pair and to forget were answered with 404 for every id, as the
router has them only with ``ble``. To see that, the tests read the answer to the
capabilities with ``ble`` set to true, as the tests of the audio clip do it for
their flag. Nothing else of the traffic is changed.

What needs Bluetooth, that is the states ``pairing``, ``waiting``, ``connecting``
and ``ready``, a name, an address and a player, the answer of a pairing, 409
``gamepadsFull``, 503 ``unavailable``, and the answer of forgetting a slot, is the
upstream description and was not seen here.

The tests that change a program, by a login or by the scripting that is switched
off and the restart that follows, carry the comment ``WRITE``, as a convention of
this folder. They start a container of their own and remove it afterwards.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    GamepadState,
    NotFoundError,
    UnsupportedFeatureError,
)
from tests.clients import resolve
from tests.integration.containers import (
    LIMIT,
    FixedPortContainer,
    docker,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-gamepad-test"
_PATH = "/api/v1/gamepad"
_PAIR = "/api/v1/gamepad/pair"
_REMOTE = "/api/v1/gamepad/remote"
_CAPABILITIES = "/api/v1/capabilities"
_USER = "gamepad"
_PASSWORD = "gamepad-made-up"
_EMPTY = {"state": "unpaired", "name": "", "address": "", "player": None}
_UNPAIRED = {
    "devices": [{"id": 1, **_EMPTY}, {"id": 2, **_EMPTY}],
    "remotes": [],
}
_JSON = {"Content-Type": "application/json"}
# How often a phone is registered again if its session ended before the read.
_ATTEMPTS = 5


def _reports_ble(url: str) -> bool:
    """Return whether the program at ``url`` reports ``ble`` as anything but false."""
    try:
        answer = httpx.get(f"{url}{_CAPABILITIES}", timeout=10).json()
    except (httpx.HTTPError, ValueError):
        pytest.fail("the capabilities of the target cannot be read")
    return isinstance(answer, dict) and answer.get("ble", False) is not False


@pytest.fixture(scope="module", autouse=True)
def _has_no_bluetooth(linux_url: str) -> None:
    """Fail unless the target reports no Bluetooth, as a second guard.

    The platform check in ``check_target`` carries the safety: it refuses every
    target that is not awtrix-linux, and that program has no Bluetooth. This
    fixture only guards against a program of that platform that reports ``ble``.
    """
    if _reports_ble(linux_url):
        pytest.fail("the target has Bluetooth, so no controller is paired or forgotten")


@pytest.fixture(autouse=True)
def _no_phones(linux_url: str) -> None:
    """Wait until the sessions of an earlier test ended, so that a test sees its own."""
    end = time.monotonic() + 10
    while httpx.get(f"{linux_url}{_PATH}", timeout=10).json().get("remotes"):
        assert time.monotonic() < end, "the sessions of an earlier test did not end"
        time.sleep(0.1)


def _with_ble(answer: httpx.Response) -> httpx.Response:
    """Return the answer to the capabilities with ``ble`` set to true."""
    capabilities = answer.json()
    capabilities["ble"] = True
    return httpx.Response(200, json=capabilities)


class _SyncTransport(httpx.BaseTransport):
    def __init__(self, sent: list[tuple[str, str]]) -> None:
        self._inner = httpx.HTTPTransport()
        self._sent = sent

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self._sent.append((request.method, request.url.path))
        answer = self._inner.handle_request(request)
        if request.url.path != _CAPABILITIES:
            return answer
        answer.read()
        return _with_ble(answer)

    def close(self) -> None:
        self._inner.close()


class _AsyncTransport(httpx.AsyncBaseTransport):
    def __init__(self, sent: list[tuple[str, str]]) -> None:
        self._inner = httpx.AsyncHTTPTransport()
        self._sent = sent

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self._sent.append((request.method, request.url.path))
        answer = await self._inner.handle_async_request(request)
        if request.url.path != _CAPABILITIES:
            return answer
        await answer.aread()
        return _with_ble(answer)

    async def aclose(self) -> None:
        await self._inner.aclose()


class _Sent:
    """The clock under test, with the requests that it sent."""

    def __init__(self, clock: _Clock, sent: list[tuple[str, str]]) -> None:
        self.clock = clock
        self.sent = sent

    def requests_to(self, path: str) -> list[str]:
        """Return the methods of the requests to a path that start with it."""
        return [method for method, sent in self.sent if sent.startswith(path)]


@pytest.fixture(params=["sync", "async"])
async def flagged(
    request: pytest.FixtureRequest, linux_url: str
) -> AsyncIterator[_Sent]:
    """Return a client that reads ``ble`` as true, once of each kind."""
    sent: list[tuple[str, str]] = []
    if request.param == "sync":
        with AwtrixClient(linux_url, transport=_SyncTransport(sent)) as sync_client:
            yield _Sent(sync_client, sent)
    else:
        async with AsyncAwtrixClient(
            linux_url, transport=_AsyncTransport(sent)
        ) as async_client:
            yield _Sent(async_client, sent)


def _raw(url: str, method: str, path: str, **arguments: Any) -> httpx.Response:
    return httpx.request(method, url + path, timeout=10, **arguments)


# What the program answers to the state.


async def test_the_state_is_two_unpaired_slots_and_no_remotes(
    clock: _Clock, linux_url: str
) -> None:
    state = await resolve(clock.gamepad.state())

    assert isinstance(state, GamepadState)
    assert [device.id for device in state.devices] == [1, 2]
    for device in state.devices:
        assert (device.state, device.name, device.address, device.player) == (
            "unpaired",
            "",
            "",
            None,
        )
    assert state.remotes == []
    assert state.model_extra == {}
    assert all(device.model_extra == {} for device in state.devices)
    answer = _raw(linux_url, "GET", _PATH)
    assert answer.headers["content-type"].startswith("application/json")
    assert answer.json() == _UNPAIRED
    assert list(answer.json()) == ["devices", "remotes"]
    assert list(answer.json()["devices"][0]) == [
        "id",
        "state",
        "name",
        "address",
        "player",
    ]


async def test_the_capabilities_name_the_gamepad_and_the_remotes_but_not_ble(
    clock: _Clock,
) -> None:
    capabilities = await resolve(clock.device.capabilities())

    assert capabilities.gamepad is True
    assert capabilities.gamepad_remote is True
    assert capabilities.ble is False


def test_a_query_changes_nothing(linux_url: str) -> None:
    for query in ("?x=1", "?player=2", "?secrets=1", "?"):
        assert _raw(linux_url, "GET", _PATH + query).json() == _UNPAIRED


def test_other_methods_and_spellings_of_the_path_are_refused(linux_url: str) -> None:
    for method in ("POST", "PUT", "PATCH", "DELETE", "HEAD"):
        answer = _raw(linux_url, method, _PATH)
        assert answer.status_code == 405
        if method != "HEAD":
            assert answer.json()["error"] == {
                "code": "methodNotAllowed",
                "message": "allowed: GET",
            }
    assert _raw(linux_url, "GET", _PATH + "/").status_code == 404
    assert _raw(linux_url, "GET", "/api/v1/Gamepad").status_code == 404


# How the program answers a request to pair or to forget when it has no Bluetooth.


async def test_pairing_and_forgetting_are_refused_before_a_request(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []
    original = clock._http.request

    def counting(*args: object, **kwargs: object) -> object:
        sent.append(str(kwargs.get("url")))
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(clock._http, "request", counting)

    with pytest.raises(UnsupportedFeatureError) as pairing:
        await resolve(clock.gamepad.pair())
    with pytest.raises(UnsupportedFeatureError) as forgetting:
        await resolve(clock.gamepad.forget(1))

    assert (pairing.value.feature, pairing.value.platform) == (
        "pairing a gamepad",
        "linux",
    )
    assert (forgetting.value.feature, forgetting.value.platform) == (
        "forgetting a gamepad",
        "linux",
    )
    assert [url for url in sent if _PATH in url] == []


def test_the_router_has_no_route_to_pair_or_to_forget_without_ble(
    linux_url: str,
) -> None:
    for method, path in (
        ("POST", _PAIR),
        ("GET", _PAIR),
        ("DELETE", f"{_PATH}/1"),
        ("DELETE", f"{_PATH}/2"),
        ("DELETE", f"{_PATH}/3"),
        ("DELETE", f"{_PATH}/abc"),
    ):
        answer = _raw(linux_url, method, path)

        assert answer.status_code == 404, (method, path)
        assert answer.json()["error"] == {
            "code": "notFound",
            "message": "unknown route",
        }
    assert _raw(linux_url, "GET", _PATH).json() == _UNPAIRED


async def test_pairing_with_the_flag_forced_on_is_a_not_found_error(
    flagged: _Sent,
) -> None:
    with pytest.raises(NotFoundError) as error:
        await resolve(flagged.clock.gamepad.pair())

    assert (error.value.status, error.value.code) == (404, "notFound")
    assert flagged.requests_to(_PAIR) == ["POST"]


@pytest.mark.parametrize("slot", [1, 2])
async def test_forgetting_with_the_flag_forced_on_is_a_not_found_error(
    flagged: _Sent, slot: int
) -> None:
    with pytest.raises(NotFoundError) as error:
        await resolve(flagged.clock.gamepad.forget(slot))

    assert (error.value.status, error.value.code) == (404, "notFound")
    assert flagged.requests_to(_PATH) == ["DELETE"]


@pytest.mark.parametrize("slot", [0, 3, True, "1", None])
async def test_a_slot_that_is_wrong_is_not_sent(flagged: _Sent, slot: object) -> None:
    with pytest.raises(ValueError, match="slot must be"):
        await resolve(flagged.clock.gamepad.forget(slot))  # type: ignore[arg-type]

    assert flagged.requests_to(_PATH) == []


async def test_the_state_is_the_same_after_the_refused_requests(
    flagged: _Sent, linux_url: str
) -> None:
    with pytest.raises(NotFoundError):
        await resolve(flagged.clock.gamepad.pair())
    with pytest.raises(NotFoundError):
        await resolve(flagged.clock.gamepad.forget(2))

    assert _raw(linux_url, "GET", _PATH).json() == _UNPAIRED


# The phones that play through the clock, which need no Bluetooth.


def _register(url: str, name: str | None, player: int) -> int:
    body: dict[str, object] = {"player": player}
    if name is not None:
        body["name"] = name
    answer = _raw(url, "POST", _REMOTE, json=body)
    assert answer.status_code == 200
    session = answer.json()["session"]
    assert isinstance(session, int)
    return session


async def test_a_phone_is_listed_with_its_name_and_player(
    clock: _Clock, linux_url: str
) -> None:
    # The session ends after about a second without a datagram, so the phone is
    # registered again if it was gone before the read.
    for _ in range(_ATTEMPTS):
        session = _register(linux_url, "Probe", 2)
        state = await resolve(clock.gamepad.state())
        if state.remotes:
            break
    else:
        pytest.fail("a registered phone was never listed")

    remote = next(remote for remote in state.remotes if remote.name == "Probe")
    assert (remote.name, remote.player) == ("Probe", 2)
    assert isinstance(remote.session, int)
    assert session >= 1
    assert [device.state for device in state.devices] == ["unpaired", "unpaired"]
    assert [device.player for device in state.devices] == [None, None]


async def test_a_phone_without_a_name_is_called_phone(
    clock: _Clock, linux_url: str
) -> None:
    for _ in range(_ATTEMPTS):
        _register(linux_url, None, 1)
        state = await resolve(clock.gamepad.state())
        if state.remotes:
            break
    else:
        pytest.fail("a registered phone was never listed")

    assert [(remote.name, remote.player) for remote in state.remotes] == [("Phone", 1)]


async def test_a_second_phone_of_the_same_player_replaces_the_first(
    clock: _Clock, linux_url: str
) -> None:
    for _ in range(_ATTEMPTS):
        _register(linux_url, "First", 1)
        _register(linux_url, "Second", 1)
        state = await resolve(clock.gamepad.state())
        if state.remotes:
            break
    else:
        pytest.fail("a registered phone was never listed")

    assert [(remote.name, remote.player) for remote in state.remotes] == [("Second", 1)]


async def test_the_phones_are_gone_after_their_session_ended(
    clock: _Clock, linux_url: str
) -> None:
    _register(linux_url, "Probe", 2)
    end = time.monotonic() + 10
    while (await resolve(clock.gamepad.state())).remotes:
        assert time.monotonic() < end, "the session did not end"
        await asyncio.sleep(0.25)

    assert _raw(linux_url, "GET", _PATH).json() == _UNPAIRED


# What needs a program of its own.


class _Box:
    """A container of its own, and what the tests do with it."""

    def __init__(self, container: FixedPortContainer, url: str) -> None:
        self.container = container
        self.url = url

    def put_system(
        self, body: dict[str, object], auth: tuple[str, str] | None = None
    ) -> int:
        return httpx.put(
            self.url + "/api/v1/system", json=body, auth=auth, timeout=10
        ).status_code

    def restart(self) -> None:
        docker("restart", self.container.name)
        self.url = self.container.wait_until_answering()


@pytest.fixture
def box() -> Iterator[_Box]:
    """Return a container of its own that answers, with no Bluetooth."""
    assert LIMIT > 0
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer is written to, and one without ble.
        check_target(url, allow_remote=False)
        if _reports_ble(url):
            pytest.fail("the container has Bluetooth, so no controller is touched")
        yield _Box(started, url)


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


async def test_a_login_is_needed_and_the_state_is_read_with_it(
    box: _Box, kind: str
) -> None:
    # WRITE: switches the login of a container of its own on.
    assert (
        box.put_system({"authEnabled": True, "authUser": _USER, "authPass": _PASSWORD})
        == 200
    )
    plain: _Clock
    login: _Clock
    if kind == "sync":
        plain = AwtrixClient(box.url)
        login = AwtrixClient(box.url, username=_USER, password=_PASSWORD)
    else:
        plain = AsyncAwtrixClient(box.url)
        login = AsyncAwtrixClient(box.url, username=_USER, password=_PASSWORD)
    try:
        with pytest.raises(AuthenticationError):
            await resolve(plain.gamepad.state())
        assert (await resolve(login.gamepad.state())).remotes == []
    finally:
        await _close(plain)
        await _close(login)
    assert _raw(box.url, "GET", _PATH).status_code == 401
    assert _raw(box.url, "GET", _PATH, auth=(_USER, "wrong")).status_code == 401
    assert _raw(box.url, "GET", _PATH, auth=(_USER, _PASSWORD)).json() == _UNPAIRED


async def test_with_the_scripting_off_the_flags_vanish_and_the_route_is_gone(
    box: _Box, kind: str
) -> None:
    # WRITE: switches the scripting of a container of its own off and restarts it.
    assert box.put_system({"scriptingEnabled": False}) == 200
    box.restart()
    clock: _Clock = (
        AwtrixClient(box.url) if kind == "sync" else AsyncAwtrixClient(box.url)
    )
    try:
        capabilities = await resolve(clock.device.capabilities())
        assert capabilities.gamepad is False
        assert capabilities.gamepad_remote is False
        assert _raw(box.url, "GET", _PATH).status_code == 404
        assert _raw(box.url, "POST", _REMOTE, json={"player": 1}).status_code == 404

        sent: list[str] = []
        original = clock._http.request

        def counting(*args: object, **kwargs: object) -> object:
            sent.append(str(kwargs.get("url")))
            return original(*args, **kwargs)  # type: ignore[arg-type]

        clock._http.request = counting  # type: ignore[method-assign, assignment]
        with pytest.raises(UnsupportedFeatureError) as error:
            await resolve(clock.gamepad.state())

        assert error.value.feature == "the gamepad state"
        assert [url for url in sent if url.endswith(_PATH)] == []
    finally:
        await _close(clock)
        # The container is removed right after this, but a program that is kept
        # must not stay without its scripting.
        assert box.put_system({"scriptingEnabled": True}) == 200
