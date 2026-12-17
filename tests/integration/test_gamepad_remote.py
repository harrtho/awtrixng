"""Tests of the virtual gamepad of a phone against awtrix-linux.

Only what was seen on awtrix-linux is asserted, not what a clock does. The program
reports ``gamepadRemote`` while its scripting is on, which the module needs and
checks first: without the flag every test is skipped. A real clock is never
reached, and the datagrams only go to a container of this computer, to a UDP port
of the loopback address that Docker publishes for it.

The checks that need no datagram run against the program of the harness. They
cover the answer of the start (the port 4214, a token of 32 hexadecimal digits, a
player of 1 or 2 and a session), the name and the player in ``remotes``, a second
phone of the same player that replaces the first, the end of a session and the 404
for a session that is gone or was never there, and the two answers 400 that the
library prevents, which are sent here without the library.

The checks that need datagrams run in a container of their own, started with the
UDP port 4214 published to the loopback address only. They are skipped if the
datagrams do not reach the program, as is the case where Docker does not publish
UDP: a probe sends datagrams for a moment and looks whether the session stays
listed. What was seen: a session that gets a datagram at least every 100 ms stays
listed, it is gone about a second after the last valid datagram, a datagram of
another token does not extend it, and the program ends the session on its own, so
that ending it by hand answers 404 afterwards.

What these tests cannot show, and what is the upstream description only: the 503
``unavailable`` of a clock that cannot make a token or open its socket, the effect
of a button, a stick or a trigger on the player (the tests read only ``remotes``,
and no script of the clock reads the state of a player), that the token of a phone
that was replaced stops working, and everything on a TC002. The tests that change
a program, by the scripting that is switched off and the restart that follows,
carry the comment ``WRITE``. They start a container of their own and remove it
afterwards.
"""

import asyncio
import re
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    GamepadControls,
    GamepadRemoteSession,
    GamepadSender,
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

_NAME = "awtrixng-remote-test"
_PATH = "/api/v1/gamepad"
_REMOTE = "/api/v1/gamepad/remote"
_CAPABILITIES = "/api/v1/capabilities"
_LOOPBACK = "127.0.0.1"
_OTHER_TOKEN = "ffeeddccbbaa99887766554433221100"
_HEX = re.compile(r"[0-9a-fA-F]{32}")
# How often a phone is registered again if its session ended before the read.
_ATTEMPTS = 5


@pytest.fixture(scope="module", autouse=True)
def _reports_the_flag(linux_url: str) -> None:
    """Skip the module unless the target reports ``gamepadRemote``."""
    try:
        answer = httpx.get(f"{linux_url}{_CAPABILITIES}", timeout=10).json()
    except (httpx.HTTPError, ValueError):
        pytest.fail("the capabilities of the target cannot be read")
    if not (isinstance(answer, dict) and answer.get("gamepadRemote") is True):
        pytest.skip("the target does not report the flag gamepadRemote")


def _wait_until_no_remotes(url: str) -> None:
    """Wait until the sessions of an earlier test ended, so that a test sees its own."""
    end = time.monotonic() + 10
    while httpx.get(f"{url}{_PATH}", timeout=10).json().get("remotes"):
        assert time.monotonic() < end, "the sessions of an earlier test did not end"
        time.sleep(0.1)


@pytest.fixture(autouse=True)
def _no_phones(linux_url: str) -> None:
    _wait_until_no_remotes(linux_url)


def _raw(url: str, method: str, path: str, **arguments: Any) -> httpx.Response:
    return httpx.request(method, url + path, timeout=10, **arguments)


@asynccontextmanager
async def _enter(clock: _Clock, *arguments: Any, **keywords: Any) -> AsyncIterator[Any]:
    """Enter ``gamepad.remote`` of either client, with ``with`` or ``async with``."""
    if isinstance(clock, AwtrixClient):
        with clock.gamepad.remote(*arguments, **keywords) as phone:
            yield phone
    else:
        async with clock.gamepad.remote(*arguments, **keywords) as phone:
            yield phone


async def _remotes(clock: _Clock) -> list[tuple[int, str, int]]:
    state = await resolve(clock.gamepad.state())
    return [(r.session, r.name, r.player) for r in state.remotes]


# What the program answers to the start and to the end, without a datagram.


async def test_the_start_gives_a_port_a_token_a_player_and_a_session(
    clock: _Clock,
) -> None:
    session = await resolve(clock.gamepad.start_remote())

    assert isinstance(session, GamepadRemoteSession)
    assert session.port == 4214
    assert _HEX.fullmatch(session.token.get_secret_value())
    assert session.player in (1, 2)
    assert session.session >= 1
    assert session.model_extra == {}
    assert session.token.get_secret_value() not in repr(session)
    await resolve(clock.gamepad.stop_remote(session.session))


async def test_a_phone_is_listed_with_its_name_and_player(clock: _Clock) -> None:
    for _ in range(_ATTEMPTS):
        session = await resolve(clock.gamepad.start_remote("Probe", 2))
        remotes = await _remotes(clock)
        if remotes:
            break
    else:
        pytest.fail("a registered phone was never listed")

    assert remotes == [(session.session, "Probe", 2)]
    assert session.player == 2
    await resolve(clock.gamepad.stop_remote(session.session))


async def test_a_phone_without_a_name_is_called_phone(clock: _Clock) -> None:
    session = await resolve(clock.gamepad.start_remote(player=1))

    assert await _remotes(clock) == [(session.session, "Phone", 1)]
    await resolve(clock.gamepad.stop_remote(session.session))


async def test_a_name_of_32_characters_is_taken_also_if_it_is_no_ascii(
    clock: _Clock,
) -> None:
    for name in ("a" * 32, "ä" * 32, "\U0001f600" * 32):
        session = await resolve(clock.gamepad.start_remote(name, 1))

        assert await _remotes(clock) == [(session.session, name, 1)]
        await resolve(clock.gamepad.stop_remote(session.session))


async def test_a_name_of_33_characters_is_refused_by_the_library_and_by_the_program(
    clock: _Clock, linux_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []
    original = clock._http.request

    def counting(*arguments: object, **keywords: object) -> object:
        sent.append(str(keywords.get("url")))
        return original(*arguments, **keywords)  # type: ignore[arg-type]

    monkeypatch.setattr(clock._http, "request", counting)
    with pytest.raises(ValueError, match="at most 32 characters"):
        await resolve(clock.gamepad.start_remote("a" * 33))
    assert [url for url in sent if url.endswith(_REMOTE)] == []

    # The program answered 400 to such a name and to a wrong player, which the
    # library never sends: they are read here without it.
    for body, code, field in (
        ({"name": "a" * 33}, "invalidName", "name"),
        ({"name": 5}, "invalidName", "name"),
        ({"player": 3}, "invalidPlayer", "player"),
        ({"player": "1"}, "invalidPlayer", "player"),
        ({"player": True}, "invalidPlayer", "player"),
    ):
        answer = _raw(linux_url, "POST", _REMOTE, json=body)

        assert answer.status_code == 400
        assert answer.json()["error"]["code"] == code
        assert answer.json()["error"]["field"] == field


async def test_a_second_phone_of_the_same_player_replaces_the_first(
    clock: _Clock,
) -> None:
    for _ in range(_ATTEMPTS):
        await resolve(clock.gamepad.start_remote("First", 1))
        second = await resolve(clock.gamepad.start_remote("Second", 1))
        remotes = await _remotes(clock)
        if remotes:
            break
    else:
        pytest.fail("a registered phone was never listed")

    assert remotes == [(second.session, "Second", 1)]
    await resolve(clock.gamepad.stop_remote(second.session))


async def test_a_session_that_is_ended_is_gone_and_ending_it_again_is_a_404(
    clock: _Clock,
) -> None:
    session = await resolve(clock.gamepad.start_remote("Probe", 1))

    await resolve(clock.gamepad.stop_remote(session.session))

    assert await _remotes(clock) == []
    with pytest.raises(NotFoundError) as caught:
        await resolve(clock.gamepad.stop_remote(session.session))
    assert (caught.value.status, caught.value.code) == (404, "notFound")
    assert "no such session" in str(caught.value)


@pytest.mark.parametrize("session", [1, 7, 4294967295])
async def test_a_session_that_never_was_is_a_not_found_error(
    clock: _Clock, session: int
) -> None:
    with pytest.raises(NotFoundError) as caught:
        await resolve(clock.gamepad.stop_remote(session))

    assert caught.value.status == 404


async def test_the_other_methods_of_the_routes_are_refused(linux_url: str) -> None:
    for method in ("GET", "PUT", "PATCH", "DELETE"):
        answer = _raw(linux_url, method, _REMOTE)
        assert answer.status_code == 405
        assert answer.json()["error"]["message"] == "allowed: POST"
    for method in ("GET", "POST", "PUT", "PATCH"):
        answer = _raw(linux_url, method, f"{_REMOTE}/5")
        assert answer.status_code == 405
        assert answer.json()["error"]["message"] == "allowed: DELETE"
    # The 404 comes before the 405 for a session that is no number.
    assert _raw(linux_url, "POST", f"{_REMOTE}/abc").status_code == 404


async def test_the_block_of_remote_starts_and_ends_the_session_without_a_datagram(
    clock: _Clock,
) -> None:
    async with _enter(clock, "Probe", 1) as phone:
        assert await _remotes(clock) == [
            (phone.info.session, "Probe", 1),
        ]

    assert await _remotes(clock) == []
    with pytest.raises(NotFoundError):
        await resolve(clock.gamepad.stop_remote(phone.info.session))


# What needs a program of its own, and its UDP port.


def _start_raw(url: str, name: str, player: int) -> dict[str, Any]:
    answer = _raw(url, "POST", _REMOTE, json={"name": name, "player": player})
    assert answer.status_code == 200
    return dict(answer.json())


def _listed(url: str, session: int) -> bool:
    remotes = httpx.get(f"{url}{_PATH}", timeout=10).json()["remotes"]
    return any(remote["session"] == session for remote in remotes)


def _udp_reaches_the_program(url: str, udp_port: int) -> bool:
    """Send datagrams for a moment and tell whether the session stays listed."""
    session = _start_raw(url, "Probe", 1)
    with GamepadSender(_LOOPBACK, udp_port, session["token"]) as sender:
        end = time.monotonic() + 1.6
        while time.monotonic() < end:
            sender.send(GamepadControls())
            time.sleep(0.1)
        reached = _listed(url, session["session"])
    _raw(url, "DELETE", f"{_REMOTE}/{session['session']}")
    return reached


@pytest.fixture(scope="module")
def udp_box() -> Iterator[tuple[str, int]]:
    """Return the address of a container of its own and its UDP port on this host."""
    assert LIMIT > 0
    with start_container_on_fixed_port(_NAME, udp=True) as started:
        url = started.wait_until_answering()
        # Only a program of this computer is written to, and datagrams go to it.
        check_target(url, allow_remote=False)
        assert started.udp_port is not None
        if not _udp_reaches_the_program(url, started.udp_port):
            pytest.skip("the datagrams do not reach the program through the UDP port")
        _wait_until_no_remotes(url)
        yield url, started.udp_port


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@asynccontextmanager
async def _open(kind: str, url: str) -> AsyncIterator[_Clock]:
    if kind == "sync":
        with AwtrixClient(url) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(url) as async_client:
            yield async_client


async def _wait_until_gone(clock: _Clock, session: int, limit: float) -> float | None:
    """Return the seconds until the session is not listed, or None after ``limit``."""
    start = time.monotonic()
    while time.monotonic() - start < limit:
        if session not in [number for number, _, _ in await _remotes(clock)]:
            return time.monotonic() - start
        await asyncio.sleep(0.05)
    return None


async def test_datagrams_every_100_ms_keep_the_session_listed_and_the_block_ends_it(
    udp_box: tuple[str, int], kind: str
) -> None:
    url, udp_port = udp_box
    async with _open(kind, url) as clock:
        async with _enter(clock, "Probe", 2, port=udp_port) as phone:
            start = time.monotonic()
            while time.monotonic() - start < 2.0:
                await resolve(phone.send(GamepadControls(buttons=["A"], dpad=2)))
                await asyncio.sleep(0.1)
                if time.monotonic() - start > 1.5:
                    assert await _remotes(clock) == [(phone.info.session, "Probe", 2)]

        assert await _remotes(clock) == []
        with pytest.raises(NotFoundError):
            await resolve(clock.gamepad.stop_remote(phone.info.session))


async def test_the_session_is_gone_about_a_second_after_the_last_datagram(
    udp_box: tuple[str, int], kind: str
) -> None:
    url, udp_port = udp_box
    async with _open(kind, url) as clock:
        session = await resolve(clock.gamepad.start_remote("Probe", 1))
        with GamepadSender(_LOOPBACK, udp_port, session.token) as sender:
            for _ in range(10):
                sender.send(GamepadControls())
                await asyncio.sleep(0.1)
            assert await _remotes(clock) == [(session.session, "Probe", 1)]

            gone = await _wait_until_gone(clock, session.session, 3.0)

        assert gone is not None
        # By the upstream description it is a second, and it was about a second.
        assert gone < 2.5
        with pytest.raises(NotFoundError):
            await resolve(clock.gamepad.stop_remote(session.session))


async def test_a_datagram_of_another_token_does_not_extend_the_session(
    udp_box: tuple[str, int], kind: str
) -> None:
    url, udp_port = udp_box
    async with _open(kind, url) as clock:
        session = await resolve(clock.gamepad.start_remote("Probe", 1))
        with (
            GamepadSender(_LOOPBACK, udp_port, session.token) as own,
            GamepadSender(_LOOPBACK, udp_port, _OTHER_TOKEN) as foreign,
        ):
            own.send(GamepadControls())
            end = time.monotonic() + 2.5
            gone: float | None = None
            while time.monotonic() < end:
                foreign.send(GamepadControls(buttons=["A"]))
                await asyncio.sleep(0.1)
                if session.session not in [n for n, _, _ in await _remotes(clock)]:
                    gone = end - time.monotonic()
                    break

        assert gone is not None, "the datagrams of another token kept the session"


async def test_a_sequence_that_is_not_higher_does_not_extend_the_session(
    udp_box: tuple[str, int], kind: str
) -> None:
    url, udp_port = udp_box
    async with _open(kind, url) as clock:
        session = await resolve(clock.gamepad.start_remote("Probe", 1))
        with GamepadSender(_LOOPBACK, udp_port, session.token) as sender:
            for _ in range(3):
                sender.send(GamepadControls())
            # The same sequence, sent again by hand, is not accepted.
            sender._sequence = 1
            end = time.monotonic() + 2.5
            gone = False
            while time.monotonic() < end:
                sender._sequence = 1
                sender.send(GamepadControls())
                await asyncio.sleep(0.1)
                if session.session not in [n for n, _, _ in await _remotes(clock)]:
                    gone = True
                    break

        assert gone, "datagrams with a sequence that was not higher kept the session"


async def test_keepalive_keeps_the_session_while_the_block_sends_once(
    udp_box: tuple[str, int], kind: str
) -> None:
    url, udp_port = udp_box
    async with _open(kind, url) as clock:
        async with _enter(clock, "Probe", 1, port=udp_port, keepalive=True) as phone:
            await resolve(phone.send(GamepadControls(buttons=["B"])))
            await asyncio.sleep(2.0)

            assert await _remotes(clock) == [(phone.info.session, "Probe", 1)]

        assert await _remotes(clock) == []


async def test_a_phone_that_is_replaced_is_not_listed_when_its_datagrams_go_on(
    udp_box: tuple[str, int], kind: str
) -> None:
    url, udp_port = udp_box
    async with _open(kind, url) as clock:
        first = await resolve(clock.gamepad.start_remote("First", 1))
        second = await resolve(clock.gamepad.start_remote("Second", 1))
        with (
            GamepadSender(_LOOPBACK, udp_port, first.token) as old,
            GamepadSender(_LOOPBACK, udp_port, second.token) as new,
        ):
            for _ in range(8):
                old.send(GamepadControls())
                new.send(GamepadControls())
                await asyncio.sleep(0.1)
                assert await _remotes(clock) == [(second.session, "Second", 1)]

        await resolve(clock.gamepad.stop_remote(second.session))


# What needs a program with the scripting switched off.


@pytest.fixture
def box() -> Iterator[FixedPortContainer]:
    """Return a container of its own that answers, with the scripting switched on."""
    assert LIMIT > 0
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        check_target(url, allow_remote=False)
        yield started


async def test_with_the_scripting_off_the_flag_vanishes_and_no_request_is_sent(
    box: FixedPortContainer, kind: str
) -> None:
    # WRITE: switches the scripting of a container of its own off and restarts it.
    url = box.url(time.monotonic() + LIMIT)
    assert url is not None
    off = _raw(url, "PUT", "/api/v1/system", json={"scriptingEnabled": False})
    assert off.status_code == 200
    docker("restart", box.name)
    url = box.wait_until_answering()
    assert _raw(url, "POST", _REMOTE, json={"player": 1}).status_code == 404

    async with _open(kind, url) as clock:
        capabilities = await resolve(clock.device.capabilities())
        assert capabilities.gamepad_remote is False

        sent: list[str] = []
        original = clock._http.request

        def counting(*arguments: object, **keywords: object) -> object:
            sent.append(str(keywords.get("url")))
            return original(*arguments, **keywords)  # type: ignore[arg-type]

        clock._http.request = counting  # type: ignore[method-assign, assignment]
        with pytest.raises(UnsupportedFeatureError) as error:
            await resolve(clock.gamepad.start_remote("Probe", 1))
        with pytest.raises(UnsupportedFeatureError):
            await resolve(clock.gamepad.stop_remote(1))
        with pytest.raises(UnsupportedFeatureError):
            async with _enter(clock, "Probe", 1):
                pass

        assert error.value.feature == "the virtual gamepad"
        assert [url for url in sent if _REMOTE in url] == []
