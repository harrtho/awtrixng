"""Tests for the asynchronous sender of the datagrams of a virtual gamepad.

Every datagram goes to a receiver on the loopback address. The guard of the
tests refuses any other destination, also by connect and send.
"""

import asyncio
import copy
import logging
import pickle
import socket
from typing import Any

import pytest
from pydantic import SecretStr

from awtrixng import (
    AsyncGamepadSender,
    GamepadControls,
    GamepadSendError,
)
from awtrixng.exceptions import AwtrixError
from tests.discovery_fake import DatagramReceiver, datagram_receiver, record_sockets
from tests.gamepad_datagram import Receiver, decode

_TOKEN = "00112233445566778899aabbccddeeff"
_OTHER = "ffeeddccbbaa99887766554433221100"
_MARK = "MARKER-9921-fz"
_LOOPBACK = "127.0.0.1"


def _sender(receiver: DatagramReceiver, token: Any = _TOKEN) -> AsyncGamepadSender:
    return AsyncGamepadSender(_LOOPBACK, receiver.port, token)


def _record_sendto(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    sent: list[tuple[Any, ...]] = []
    real = socket.socket.sendto

    def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
        sent.append(arguments)
        return real(self, data, *arguments)

    monkeypatch.setattr(socket.socket, "sendto", sendto)
    return sent


async def test_a_datagram_of_32_bytes_that_decodes_to_what_was_sent_arrives() -> None:
    controls = GamepadControls(
        buttons=["A", "START"], dpad=2, lx=0, ly=255, rx=1, ry=2, lt=10, rt=255
    )
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            assert await sender.send(controls) == 1

            (data,) = await asyncio.to_thread(receiver.wait_for, 1)

    assert len(data) == 32
    decoded = decode(data)
    assert decoded is not None
    token, got = decoded
    assert token == bytes.fromhex(_TOKEN)
    assert (got.sequence, got.buttons, got.dpad) == (1, 0x801, 2)
    assert (got.lx, got.ly, got.rx, got.ry, got.lt, got.rt) == (0, 255, 1, 2, 10, 255)


async def test_the_sequence_counts_up_from_1_and_the_clock_would_accept_it() -> None:
    clock = Receiver(_TOKEN)
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            returned = [await sender.send(GamepadControls(lt=n)) for n in range(5)]

            data = await asyncio.to_thread(receiver.wait_for, 5)

    assert returned == [1, 2, 3, 4, 5]
    assert [clock.receive(d) for d in data] == [True] * 5
    assert [controls.lt for controls in clock.accepted] == [0, 1, 2, 3, 4]


async def test_a_datagram_of_another_token_is_ignored_by_the_clock() -> None:
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            await sender.send(GamepadControls())

            (data,) = await asyncio.to_thread(receiver.wait_for, 1)

    assert Receiver(_OTHER).receive(data) is False


async def test_the_token_can_be_given_as_a_secret_or_as_bytes() -> None:
    for token in (SecretStr(_TOKEN), bytes.fromhex(_TOKEN), _TOKEN.upper()):
        with datagram_receiver() as receiver:
            async with _sender(receiver, token) as sender:
                await sender.send(GamepadControls())

                (data,) = await asyncio.to_thread(receiver.wait_for, 1)

        assert data[1:17] == bytes.fromhex(_TOKEN)


async def test_release_sends_everything_released_and_returns_the_sequence() -> None:
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            await sender.send(GamepadControls(buttons=["A"], dpad=3, lt=200))
            assert await sender.release() == 2

            _, second = await asyncio.to_thread(receiver.wait_for, 2)

    decoded = decode(second)
    assert decoded is not None
    released = decoded[1]
    assert (released.sequence, released.buttons, released.dpad) == (2, 0, -1)
    assert (released.lx, released.ly, released.rx, released.ry) == (128,) * 4
    assert (released.lt, released.rt) == (0, 0)


async def test_the_sequence_is_not_wrapped_after_4294967295() -> None:
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            sender._sequence = 2**32 - 2
            assert await sender.send(GamepadControls()) == 2**32 - 1
            with pytest.raises(GamepadSendError, match="used up"):
                await sender.send(GamepadControls())
            with pytest.raises(GamepadSendError, match="used up"):
                await sender.release()

            data = await asyncio.to_thread(receiver.wait_for, 1)

    assert len(data) == 1


async def test_nothing_is_resolved_or_opened_before_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = record_sockets(monkeypatch)
    loop = asyncio.get_running_loop()
    asked: list[Any] = []
    real = loop.getaddrinfo

    async def counting(*arguments: Any, **keywords: Any) -> Any:
        asked.append((arguments, keywords))
        return await real(*arguments, **keywords)

    monkeypatch.setattr(loop, "getaddrinfo", counting)

    sender = AsyncGamepadSender(_LOOPBACK, 4214, _TOKEN)

    assert made == []
    assert asked == []
    assert repr(sender) == "<AsyncGamepadSender not open>"
    with pytest.raises(GamepadSendError, match="not open"):
        await sender.send(GamepadControls())

    await sender.open()
    await sender.open()

    assert len(made) == 1
    assert len(asked) == 1
    assert asked[0][1]["family"] == socket.AF_INET
    assert asked[0][1]["type"] == socket.SOCK_DGRAM
    await sender.close()


async def test_the_socket_is_not_blocking() -> None:
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            udp = sender._socket

            assert udp is not None
            assert udp.getblocking() is False


async def test_a_sender_that_is_closed_raises_and_close_can_be_repeated() -> None:
    with datagram_receiver() as receiver:
        sender = await _sender(receiver).open()
        await sender.send(GamepadControls())
        await sender.close()
        await sender.close()

        with pytest.raises(GamepadSendError, match="closed"):
            await sender.send(GamepadControls())
        with pytest.raises(GamepadSendError, match="closed"):
            await sender.release()
        with pytest.raises(GamepadSendError, match="closed"):
            await sender.open()
        assert repr(sender) == "<AsyncGamepadSender closed>"

        assert len(await asyncio.to_thread(receiver.wait_for, 1)) == 1


async def test_the_context_manager_closes_the_sender_also_after_an_error() -> None:
    with datagram_receiver() as receiver:
        with pytest.raises(RuntimeError):
            async with _sender(receiver) as sender:
                raise RuntimeError("inside")

        with pytest.raises(GamepadSendError, match="closed"):
            await sender.send(GamepadControls())


async def test_the_datagrams_go_only_to_the_resolved_address_with_sendto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = _record_sendto(monkeypatch)
    # The loop uses send on its own sockets, so only the sender's socket is watched.
    watched: list[socket.socket] = []

    def refuse_for(name: str) -> Any:
        real = getattr(socket.socket, name)

        def call(self: socket.socket, *arguments: Any) -> Any:
            if any(self is udp for udp in watched):
                raise AssertionError(f"{name} was used")
            return real(self, *arguments)

        return call

    for name in ("connect", "connect_ex", "send", "sendall"):
        monkeypatch.setattr(socket.socket, name, refuse_for(name))
    with datagram_receiver() as receiver:
        async with AsyncGamepadSender("localhost", receiver.port, _TOKEN) as sender:
            assert sender._socket is not None
            watched.append(sender._socket)
            for _ in range(3):
                await sender.send(GamepadControls())

            await asyncio.to_thread(receiver.wait_for, 3)

    assert sent == [((_LOOPBACK, receiver.port),)] * 3


async def test_the_host_is_resolved_through_the_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def blocking(*arguments: Any, **keywords: Any) -> Any:
        raise AssertionError("socket.getaddrinfo blocks the loop")

    monkeypatch.setattr(socket, "getaddrinfo", blocking)
    loop = asyncio.get_running_loop()
    seen: list[tuple[Any, ...]] = []

    async def through_the_loop(*arguments: Any, **keywords: Any) -> Any:
        seen.append(arguments)
        return [(socket.AF_INET, socket.SOCK_DGRAM, 17, "", (_LOOPBACK, arguments[1]))]

    monkeypatch.setattr(loop, "getaddrinfo", through_the_loop)
    with datagram_receiver() as receiver:
        async with AsyncGamepadSender("clock.invalid", receiver.port, _TOKEN) as s:
            await s.send(GamepadControls())

            assert len(await asyncio.to_thread(receiver.wait_for, 1)) == 1

    assert seen == [("clock.invalid", receiver.port)]


def _answers(address: str, family: int = socket.AF_INET) -> Any:
    async def getaddrinfo(*arguments: Any, **keywords: Any) -> Any:
        port = arguments[1]
        if family == socket.AF_INET6:
            return [(family, socket.SOCK_DGRAM, 17, "", (address, port, 0, 0))]
        return [(family, socket.SOCK_DGRAM, 17, "", (address, port))]

    return getaddrinfo


@pytest.mark.parametrize(
    "address",
    ["224.0.0.1", "224.0.0.251", "239.255.255.250", "255.255.255.255", "0.0.0.0"],
)
async def test_an_address_of_many_hosts_or_of_none_is_refused_before_a_socket_opens(
    monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", _answers(address))
    made = record_sockets(monkeypatch)
    sender = AsyncGamepadSender("clock.invalid", 4214, _TOKEN)

    with pytest.raises(GamepadSendError, match="not the address of one host") as caught:
        await sender.open()

    assert made == []
    assert address not in str(caught.value)
    assert caught.value.__context__ is None
    assert repr(sender) == "<AsyncGamepadSender not open>"


async def test_an_address_that_is_no_ipv4_address_is_refused_before_a_socket_opens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        asyncio.get_running_loop(), "getaddrinfo", _answers("::1", socket.AF_INET6)
    )
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError, match="no IPv4 address"):
        await AsyncGamepadSender("clock.invalid", 4214, _TOKEN).open()

    assert made == []


@pytest.mark.parametrize("host", ["::1", "fe80::1", "2001:db8::1"])
async def test_an_ipv6_literal_is_refused_before_a_socket_opens(
    monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError, match="cannot be resolved") as caught:
        await AsyncGamepadSender(host, 4214, _TOKEN).open()

    assert made == []
    assert host not in str(caught.value)


@pytest.mark.parametrize(
    "host",
    ["a" * 70 + ".x", "..", f"{_MARK}\ud800", "\ud800", "a\x00b"],
    ids=["long-label", "empty-labels", "surrogate-text", "surrogate", "null"],
)
async def test_a_host_that_no_codec_takes_is_refused_without_the_host(
    monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError, match="cannot be resolved") as caught:
        await AsyncGamepadSender(host, 4214, _TOKEN).open()

    assert made == []
    assert _MARK not in repr(caught.value)
    assert host not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


async def test_a_failed_resolution_names_the_class_of_the_cause_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def getaddrinfo(*arguments: Any, **keywords: Any) -> Any:
        raise socket.gaierror(-2, f"{_MARK} {arguments[0]}")

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", getaddrinfo)
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError) as caught:
        await AsyncGamepadSender("clock.invalid", 4214, _TOKEN).open()

    assert str(caught.value) == "the host cannot be resolved: gaierror"
    assert _MARK not in repr(caught.value)
    assert "clock.invalid" not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert made == []


async def test_a_socket_that_cannot_be_opened_is_an_error_without_the_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*arguments: Any, **keywords: Any) -> Any:
        raise OSError(24, f"{_MARK} too many open files")

    monkeypatch.setattr(socket, "socket", refuse)

    with pytest.raises(GamepadSendError) as caught:
        await AsyncGamepadSender(_LOOPBACK, 4214, _TOKEN).open()

    assert str(caught.value) == "a socket cannot be opened: OSError"
    assert _MARK not in repr(caught.value)
    assert caught.value.__context__ is None


async def test_a_datagram_that_the_system_refuses_is_an_error_and_is_not_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            real = socket.socket.sendto
            fail = [True]

            def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
                if fail:
                    fail.clear()
                    raise OSError(65, f"{_MARK} no route to {arguments[-1][0]}")
                return real(self, data, *arguments)

            monkeypatch.setattr(socket.socket, "sendto", sendto)

            with pytest.raises(GamepadSendError) as caught:
                await sender.send(GamepadControls())
            assert str(caught.value) == "the datagram cannot be sent: OSError"
            assert _MARK not in repr(caught.value)
            assert _LOOPBACK not in repr(caught.value)
            assert caught.value.__cause__ is None
            assert caught.value.__context__ is None
            assert await sender.send(GamepadControls()) == 1

            (data,) = await asyncio.to_thread(receiver.wait_for, 1)

    decoded = decode(data)
    assert decoded is not None
    assert decoded[1].sequence == 1


async def test_a_full_buffer_drops_the_datagram_without_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            real = socket.socket.sendto
            full = [True]

            def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
                if full:
                    full.clear()
                    raise BlockingIOError(11, "buffer is full")
                return real(self, data, *arguments)

            monkeypatch.setattr(socket.socket, "sendto", sendto)

            dropped = await sender.send(GamepadControls())
            sent = await sender.send(GamepadControls())

            (data,) = await asyncio.to_thread(receiver.wait_for, 1)

    # The number of the dropped datagram is used, as for a datagram that is lost.
    assert (dropped, sent) == (1, 2)
    decoded = decode(data)
    assert decoded is not None
    assert decoded[1].sequence == 2


async def test_a_task_that_is_cancelled_before_it_runs_uses_no_sequence() -> None:
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            task = asyncio.ensure_future(sender.send(GamepadControls()))
            task.cancel()

            with pytest.raises(asyncio.CancelledError):
                await task

            assert await sender.send(GamepadControls()) == 1

            (data,) = await asyncio.to_thread(receiver.wait_for, 1)

    assert len(data) == 32


async def test_a_sender_that_is_closed_while_the_host_is_resolved_stays_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate = asyncio.Event()

    async def slow(*arguments: Any, **keywords: Any) -> Any:
        await gate.wait()
        return await _answers(_LOOPBACK)(*arguments, **keywords)

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", slow)
    sender = AsyncGamepadSender("clock.invalid", 4214, _TOKEN)
    opening = asyncio.ensure_future(sender.open())
    await asyncio.sleep(0)
    await sender.close()
    gate.set()

    with pytest.raises(GamepadSendError, match="closed"):
        await opening

    assert repr(sender) == "<AsyncGamepadSender closed>"


async def test_two_tasks_that_open_the_sender_open_one_socket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = record_sockets(monkeypatch)
    sender = AsyncGamepadSender(_LOOPBACK, 4214, _TOKEN)

    await asyncio.gather(sender.open(), sender.open())

    assert len([udp for udp in made if udp.fileno() != -1]) == 1
    await sender.close()


@pytest.mark.parametrize("host", [1, None, b"x"])
async def test_a_host_that_is_no_str_is_refused(host: Any) -> None:
    with pytest.raises(ValueError, match="host must be a str"):
        AsyncGamepadSender(host, 4214, _TOKEN)


async def test_an_empty_host_a_wrong_port_and_a_wrong_token_are_refused() -> None:
    with pytest.raises(ValueError, match="host must not be empty"):
        AsyncGamepadSender("", 4214, _TOKEN)
    with pytest.raises(ValueError, match="port must be an int"):
        AsyncGamepadSender(_LOOPBACK, True, _TOKEN)
    with pytest.raises(ValueError, match="port must be between 1 and 65535") as port:
        AsyncGamepadSender(_LOOPBACK, 65536, _TOKEN)
    with pytest.raises(ValueError, match="token must be") as token:
        AsyncGamepadSender(_LOOPBACK, 4214, f"{_MARK}")

    assert "65536" not in str(port.value)
    assert _MARK not in str(token.value)


async def test_a_wrong_argument_of_send_raises_and_does_not_count() -> None:
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            with pytest.raises(ValueError, match="controls must be GamepadControls"):
                await sender.send(None)  # type: ignore[arg-type]

            assert await sender.send(GamepadControls()) == 1


async def test_repr_pickle_copy_and_log_show_no_token_host_or_address(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    with datagram_receiver() as receiver:
        async with _sender(receiver) as sender:
            await sender.send(GamepadControls())
            shown = f"{sender!r} {sender!s}"

            assert shown == "<AsyncGamepadSender open> <AsyncGamepadSender open>"
            assert _TOKEN not in shown
            assert str(receiver.port) not in shown
            assert not hasattr(sender, "__dict__")
            for call in (
                lambda: pickle.dumps(sender),
                lambda: copy.copy(sender),
                lambda: copy.deepcopy(sender),
            ):
                with pytest.raises(TypeError, match="cannot be pickled or copied"):
                    call()

    assert _TOKEN not in caplog.text


def test_the_error_is_the_one_of_the_synchronous_sender() -> None:
    assert issubclass(GamepadSendError, AwtrixError)
