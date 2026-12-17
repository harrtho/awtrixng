"""Tests for ``gamepad.remote``, the session of a phone for the length of a block.

The clock is a mock transport that answers the session with the port of a
receiver on the loopback address, and the client is made for 127.0.0.1, so that
the datagrams go there and nowhere else.
"""

import asyncio
import json
import logging
import pickle
import socket
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncGamepadSession,
    AuthenticationError,
    BadRequestError,
    GamepadControls,
    GamepadSendError,
    GamepadSession,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import LINUX_CAPABILITIES
from tests.clients import Connect, error_answer, resolve
from tests.discovery_fake import DatagramReceiver, datagram_receiver, record_sockets
from tests.gamepad_datagram import Receiver, decode
from tests.phone_clock import (
    CAPABILITIES,
    FLAG,
    REMOTE,
    TOKEN,
    PhoneClock,
    enter_session,
)

_REMOTE = REMOTE
_CAPABILITIES = CAPABILITIES
_TOKEN = TOKEN
_MARK = "MARKER-7714-pc"
_FLAG = FLAG
_LOOPBACK = "127.0.0.1"


async def _received(receiver: DatagramReceiver, count: int) -> list[bytes]:
    return await asyncio.to_thread(receiver.wait_for, count)


async def test_entering_posts_a_send_arrives_and_leaving_deletes_theenter_session(
    connect: Connect,
) -> None:
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port, session=12)
        clock = connect(handler, host=_LOOPBACK)

        async with enter_session(clock, "Probe", 2) as phone:
            assert handler.sent == [("POST", _REMOTE)]
            assert json.loads(handler.requests[1].content) == {
                "name": "Probe",
                "player": 2,
            }
            sequence = await resolve(phone.send(GamepadControls(buttons=["A"], dpad=2)))
            (data,) = await _received(receiver, 1)

        assert sequence == 1
        assert handler.sent == [("POST", _REMOTE), ("DELETE", f"{_REMOTE}/12")]
        assert handler.requests[-1].content == b""
    clock_side = Receiver(_TOKEN)
    assert clock_side.receive(data) is True
    decoded = decode(data)
    assert decoded is not None
    assert decoded[1].buttons == 1
    assert decoded[1].dpad == 2


async def test_the_session_has_the_answer_and_a_repr_without_the_token(
    connect: Connect,
) -> None:
    with datagram_receiver() as receiver:
        clock = connect(PhoneClock(receiver.port, session=3), host=_LOOPBACK)

        async with enter_session(clock) as phone:
            assert isinstance(phone, GamepadSession | AsyncGamepadSession)
            assert (phone.info.port, phone.info.player, phone.info.session) == (
                receiver.port,
                2,
                3,
            )
            assert phone.info.token.get_secret_value() == _TOKEN
            assert _TOKEN not in repr(phone)
            assert _TOKEN not in str(phone)
            assert _TOKEN not in repr(phone.info)
            with pytest.raises(TypeError, match="cannot be pickled or copied"):
                pickle.dumps(phone)


async def test_a_call_without_arguments_posts_without_a_body(
    connect: Connect,
) -> None:
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port)
        clock = connect(handler, host=_LOOPBACK)

        async with enter_session(clock):
            pass

    assert handler.requests[1].content == b""
    assert handler.sent == [("POST", _REMOTE), ("DELETE", f"{_REMOTE}/9")]


async def test_the_sender_is_closed_before_the_session_is_ended(
    connect: Connect,
) -> None:
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port)
        clock = connect(handler, host=_LOOPBACK)
        seen: list[bool] = []

        async with enter_session(clock) as phone:
            handler.on_end.append(lambda: seen.append(phone._sender._socket is None))

        assert seen == [True]
        with pytest.raises(GamepadSendError, match="closed"):
            await resolve(phone.send(GamepadControls()))


async def test_a_404_when_the_block_ends_is_ignored(connect: Connect) -> None:
    with datagram_receiver() as receiver:
        body = {"error": {"code": "notFound", "message": "no such session"}}
        handler = PhoneClock(receiver.port, end=httpx.Response(404, json=body))
        clock = connect(handler, host=_LOOPBACK)

        async with enter_session(clock) as phone:
            await resolve(phone.send(GamepadControls()))

    assert handler.sent[-1] == ("DELETE", f"{_REMOTE}/9")


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (500, "internal", ApiError),
        (401, "unauthorized", AuthenticationError),
        (503, "unavailable", UnavailableError),
    ],
)
async def test_another_error_when_the_block_ends_is_raised(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port, end=error_answer(status, code))
        clock = connect(handler, host=_LOOPBACK)

        with pytest.raises(error) as caught:
            async with enter_session(clock):
                pass

    assert caught.value.status == status


async def test_an_exception_in_the_block_still_ends_theenter_session(
    connect: Connect,
) -> None:
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port, session=4)
        clock = connect(handler, host=_LOOPBACK)

        with pytest.raises(RuntimeError, match="inside"):
            async with enter_session(clock) as phone:
                await resolve(phone.send(GamepadControls()))
                raise RuntimeError("inside")

    assert handler.sent[-1] == ("DELETE", f"{_REMOTE}/4")


async def test_a_session_that_cannot_be_ended_does_not_hide_the_exception_of_the_block(
    connect: Connect,
) -> None:
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port, end=error_answer(404, "notFound"))
        clock = connect(handler, host=_LOOPBACK)

        with pytest.raises(RuntimeError, match="inside"):
            async with enter_session(clock):
                raise RuntimeError("inside")


async def test_a_sender_that_cannot_be_made_ends_the_session_and_raises(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    handler = PhoneClock(4214, session=6)
    clock = connect(handler, host="clock.invalid")

    async def refuse_async(*arguments: Any, **keywords: Any) -> Any:
        raise socket.gaierror(-2, f"{_MARK} {arguments[0]}")

    def refuse(*arguments: Any, **keywords: Any) -> Any:
        raise socket.gaierror(-2, f"{_MARK} {arguments[0]}")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", refuse_async)
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError) as caught:
        async with enter_session(clock):
            raise AssertionError("the block ran")

    assert str(caught.value) == "the host cannot be resolved: gaierror"
    assert _MARK not in repr(caught.value)
    assert handler.sent == [("POST", _REMOTE), ("DELETE", f"{_REMOTE}/6")]
    assert made == []


async def test_a_session_that_cannot_be_ended_after_a_failed_sender_keeps_the_cause(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    handler = PhoneClock(4214, end=error_answer(500, "internal"))
    clock = connect(handler, host="clock.invalid")

    async def refuse_async(*arguments: Any, **keywords: Any) -> Any:
        raise socket.gaierror(-2, "refused")

    def refuse(*arguments: Any, **keywords: Any) -> Any:
        raise socket.gaierror(-2, "refused")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", refuse_async)

    with pytest.raises(GamepadSendError):
        async with enter_session(clock):
            raise AssertionError("the block ran")

    assert handler.sent[-1][0] == "DELETE"


async def test_port_replaces_the_port_of_the_answer(connect: Connect) -> None:
    with datagram_receiver() as receiver:
        # The answer names a port where nothing listens, as a container does.
        handler = PhoneClock(4214)
        clock = connect(handler, host=_LOOPBACK)

        async with enter_session(clock, port=receiver.port) as phone:
            assert phone.info.port == 4214
            await resolve(phone.send(GamepadControls()))
            (data,) = await _received(receiver, 1)

    assert len(data) == 32


@pytest.mark.parametrize("port", [0, 65536, -1])
async def test_a_port_out_of_its_range_raises_before_any_request(
    connect: Connect, port: int
) -> None:
    handler = PhoneClock(4214)
    clock = connect(handler, host=_LOOPBACK)

    with pytest.raises(ValueError, match="port must be between 1 and 65535") as caught:
        async with enter_session(clock, port=port):
            pass

    assert handler.requests == []
    assert str(port) not in str(caught.value)


@pytest.mark.parametrize("port", [True, 1.0, "4214"])
async def test_a_port_of_another_type_raises_before_any_request(
    connect: Connect, port: Any
) -> None:
    handler = PhoneClock(4214)
    clock = connect(handler, host=_LOOPBACK)

    with pytest.raises(ValueError, match="port must be an int or None"):
        async with enter_session(clock, port=port):
            pass

    assert handler.requests == []


async def test_a_clock_without_the_flag_gets_no_request_but_the_capabilities(
    connect: Connect,
) -> None:
    handler = PhoneClock(
        4214, capabilities={**LINUX_CAPABILITIES, "gamepadRemote": False}
    )
    clock = connect(handler, host=_LOOPBACK)

    with pytest.raises(UnsupportedFeatureError):
        async with enter_session(clock):
            pass

    assert [r.url.path for r in handler.requests] == [_CAPABILITIES]


async def test_a_wrong_name_or_player_raises_before_any_request(
    connect: Connect,
) -> None:
    handler = PhoneClock(4214)
    clock = connect(handler, host=_LOOPBACK)

    with pytest.raises(ValueError, match="name must"):
        async with enter_session(clock, "x" * 33):
            pass
    with pytest.raises(ValueError, match="player must"):
        async with enter_session(clock, player=3):
            pass

    assert handler.requests == []


async def test_a_refused_start_opens_no_socket_and_sends_no_delete(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = record_sockets(monkeypatch)
    body = {"error": {"code": "invalidPlayer", "message": "must be 1..2"}}
    handler = PhoneClock(4214, start=httpx.Response(400, json=body))
    clock = connect(handler, host=_LOOPBACK)

    with pytest.raises(BadRequestError) as caught:
        async with enter_session(clock, player=2):
            pass

    assert caught.value.code == "invalidPlayer"
    assert handler.sent == [("POST", _REMOTE)]
    assert made == []


async def test_an_unavailable_start_is_not_asked_again_and_ends_nothing(
    connect: Connect,
) -> None:
    handler = PhoneClock(4214, start=error_answer(503, "unavailable"))
    clock = connect(handler, host=_LOOPBACK)

    with pytest.raises(UnavailableError):
        async with enter_session(clock):
            pass

    assert handler.sent == [("POST", _REMOTE)]
    assert clock.sleeps == []


async def test_the_datagrams_go_to_the_host_of_the_client_and_not_to_the_port_of_it(
    connect: Connect, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[Any] = []
    real = socket.socket.sendto

    def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
        sent.append(arguments)
        return real(self, data, *arguments)

    monkeypatch.setattr(socket.socket, "sendto", sendto)
    with datagram_receiver() as receiver:
        clock = connect(PhoneClock(receiver.port), host=f"{_LOOPBACK}:8123")

        async with enter_session(clock) as phone:
            await resolve(phone.send(GamepadControls()))
            await _received(receiver, 1)

    assert sent == [((_LOOPBACK, receiver.port),)]


async def test_nothing_is_sent_in_the_background(connect: Connect) -> None:
    with datagram_receiver() as receiver:
        clock = connect(PhoneClock(receiver.port), host=_LOOPBACK)

        async with enter_session(clock) as phone:
            await resolve(phone.send(GamepadControls()))
            await asyncio.sleep(0.3)

        assert len(receiver.datagrams) == 1


async def test_the_token_is_neither_logged_nor_shown_in_an_error(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    for name in ("awtrixng", "httpx", "httpcore"):
        caplog.set_level(logging.DEBUG, logger=name)
    with datagram_receiver() as receiver:
        handler = PhoneClock(receiver.port, end=error_answer(500, "internal"))
        clock = connect(handler, host=_LOOPBACK)

        with pytest.raises(ApiError) as caught:
            async with enter_session(clock) as phone:
                await resolve(phone.send(GamepadControls()))

    assert caplog.records
    assert _TOKEN not in caplog.text
    assert _TOKEN not in str(caught.value)
    assert _TOKEN not in repr(caught.value)
    assert _TOKEN not in repr(handler.requests)
