"""Tests for the sender of the datagrams of a virtual gamepad.

Every datagram goes to a receiver on the loopback address. The guard of the
tests refuses any other destination, also by connect and send.
"""

import copy
import logging
import pickle
import socket
import threading
from typing import Any

import pytest
from pydantic import SecretStr

from awtrixng import GamepadControls, GamepadSender, GamepadSendError
from awtrixng.exceptions import AwtrixError
from tests.discovery_fake import DatagramReceiver, datagram_receiver, record_sockets
from tests.gamepad_datagram import Receiver, decode

_TOKEN = "00112233445566778899aabbccddeeff"
_OTHER = "ffeeddccbbaa99887766554433221100"
_MARK = "MARKER-3317-lq"
_LOOPBACK = "127.0.0.1"
# After every _BATCH sends, each gamepad thread waits until at most _WINDOW of
# the datagrams up to its last sequence number are missing. Four threads then
# keep at most _WINDOW + 4 * _BATCH (64) datagrams in flight, which needs about
# 64 KiB of receive buffer on Linux. Each wait fails after _LIMIT seconds.
_BATCH = 8
_WINDOW = 32
_LIMIT = 10


def _sender(receiver: DatagramReceiver, token: Any = _TOKEN) -> GamepadSender:
    return GamepadSender(_LOOPBACK, receiver.port, token)


def _record_sendto(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    sent: list[tuple[Any, ...]] = []
    real = socket.socket.sendto

    def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
        sent.append(arguments)
        return real(self, data, *arguments)

    monkeypatch.setattr(socket.socket, "sendto", sendto)
    return sent


def test_the_error_is_a_library_error() -> None:
    assert issubclass(GamepadSendError, AwtrixError)


def test_a_datagram_of_32_bytes_that_decodes_to_what_was_sent_arrives() -> None:
    controls = GamepadControls(
        buttons=["A", "START"], dpad=2, lx=0, ly=255, rx=1, ry=2, lt=10, rt=255
    )
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        assert sender.send(controls) == 1

        (data,) = receiver.wait_for(1)

    assert len(data) == 32
    decoded = decode(data)
    assert decoded is not None
    token, got = decoded
    assert token == bytes.fromhex(_TOKEN)
    assert (got.sequence, got.buttons, got.dpad) == (1, 0x801, 2)
    assert (got.lx, got.ly, got.rx, got.ry, got.lt, got.rt) == (0, 255, 1, 2, 10, 255)


def test_the_sequence_counts_up_from_1_and_is_returned() -> None:
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        returned = [sender.send(GamepadControls()) for _ in range(5)]

        data = receiver.wait_for(5)

    assert returned == [1, 2, 3, 4, 5]
    sequences = [decoded[1].sequence for d in data if (decoded := decode(d))]
    assert sequences == [1, 2, 3, 4, 5]


def test_the_clock_would_accept_every_datagram_of_the_sender() -> None:
    clock = Receiver(_TOKEN)
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        for number in range(10):
            sender.send(GamepadControls(lt=number))

        data = receiver.wait_for(10)

    assert [clock.receive(d) for d in data] == [True] * 10
    assert [controls.lt for controls in clock.accepted] == list(range(10))


def test_a_datagram_of_another_token_is_ignored_by_the_decoder_of_the_clock() -> None:
    clock = Receiver(_OTHER)
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        sender.send(GamepadControls())

        (data,) = receiver.wait_for(1)

    assert clock.receive(data) is False


def test_the_token_can_be_given_as_a_secret_or_as_bytes() -> None:
    for token in (SecretStr(_TOKEN), bytes.fromhex(_TOKEN), _TOKEN.upper()):
        with datagram_receiver() as receiver, _sender(receiver, token) as sender:
            sender.send(GamepadControls())

            (data,) = receiver.wait_for(1)

        assert data[1:17] == bytes.fromhex(_TOKEN)


def test_release_sends_everything_released_and_returns_the_sequence() -> None:
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        sender.send(GamepadControls(buttons=["A"], dpad=3, lx=0, lt=200))
        assert sender.release() == 2

        first, second = receiver.wait_for(2)

    decoded = decode(second)
    assert decoded is not None
    released = decoded[1]
    assert (released.sequence, released.buttons, released.dpad) == (2, 0, -1)
    assert (released.lx, released.ly, released.rx, released.ry) == (128,) * 4
    assert (released.lt, released.rt) == (0, 0)
    assert first != second


def test_the_sequence_is_not_wrapped_after_4294967295() -> None:
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        sender._sequence = 2**32 - 3
        assert sender.send(GamepadControls()) == 2**32 - 2
        assert sender.send(GamepadControls()) == 2**32 - 1
        with pytest.raises(GamepadSendError, match="used up"):
            sender.send(GamepadControls())
        with pytest.raises(GamepadSendError, match="used up"):
            sender.release()

        data = receiver.wait_for(2)

    assert len(data) == 2
    assert [decoded[1].sequence for d in data if (decoded := decode(d))] == [
        2**32 - 2,
        2**32 - 1,
    ]


def test_a_sender_that_is_closed_raises_and_close_can_be_repeated() -> None:
    with datagram_receiver() as receiver:
        sender = _sender(receiver)
        sender.send(GamepadControls())
        sender.close()
        sender.close()

        with pytest.raises(GamepadSendError, match="closed"):
            sender.send(GamepadControls())
        with pytest.raises(GamepadSendError, match="closed"):
            sender.release()

        assert len(receiver.wait_for(1)) == 1


def test_the_context_manager_closes_the_sender_also_after_an_error() -> None:
    with datagram_receiver() as receiver:
        with pytest.raises(RuntimeError), _sender(receiver) as sender:
            raise RuntimeError("inside")

        with pytest.raises(GamepadSendError, match="closed"):
            sender.send(GamepadControls())
        assert repr(sender) == "<GamepadSender closed>"


def test_the_datagrams_go_only_to_the_resolved_address_with_sendto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = _record_sendto(monkeypatch)

    def refuse(*arguments: Any) -> Any:
        raise AssertionError("connect or send was used")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket.socket, "send", refuse)
    monkeypatch.setattr(socket.socket, "sendall", refuse)
    with (
        datagram_receiver() as receiver,
        GamepadSender("localhost", receiver.port, _TOKEN) as sender,
    ):
        for _ in range(3):
            sender.send(GamepadControls())

        receiver.wait_for(3)

    assert sent == [((_LOOPBACK, receiver.port),)] * 3


def test_the_host_is_resolved_once_when_the_sender_is_made(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[Any, ...]] = []
    real = socket.getaddrinfo

    def counting(*arguments: Any) -> Any:
        calls.append(arguments)
        return real(*arguments)

    monkeypatch.setattr(socket, "getaddrinfo", counting)
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        for _ in range(4):
            sender.send(GamepadControls())

        receiver.wait_for(4)

    assert len(calls) == 1
    assert calls[0][2:4] == (socket.AF_INET, socket.SOCK_DGRAM)


def _answers(address: str, family: int = socket.AF_INET) -> Any:
    def getaddrinfo(*arguments: Any) -> Any:
        port = arguments[1]
        if family == socket.AF_INET6:
            return [(family, socket.SOCK_DGRAM, 17, "", (address, port, 0, 0))]
        return [(family, socket.SOCK_DGRAM, 17, "", (address, port))]

    return getaddrinfo


@pytest.mark.parametrize(
    "address",
    [
        "224.0.0.1",
        "224.0.0.251",
        "239.255.255.250",
        "255.255.255.255",
        "0.0.0.0",
    ],
)
def test_an_address_of_many_hosts_or_of_none_is_refused_before_a_socket_opens(
    monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _answers(address))
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError, match="not the address of one host") as caught:
        GamepadSender("clock.invalid", 4214, _TOKEN)

    assert made == []
    assert address not in str(caught.value)
    assert "clock.invalid" not in str(caught.value)
    assert caught.value.__context__ is None


def test_an_address_that_is_no_ipv4_address_is_refused_before_a_socket_opens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _answers("::1", socket.AF_INET6))
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError, match="no IPv4 address") as caught:
        GamepadSender("clock.invalid", 4214, _TOKEN)

    assert made == []
    assert caught.value.__context__ is None


@pytest.mark.parametrize("host", ["::1", "fe80::1", "2001:db8::1", "[::1]"])
def test_an_ipv6_literal_is_refused_before_a_socket_opens(
    monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError, match="cannot be resolved") as caught:
        GamepadSender(host, 4214, _TOKEN)

    assert made == []
    assert host not in str(caught.value)


@pytest.mark.parametrize(
    "host",
    ["a" * 70 + ".x", "..", f"{_MARK}\ud800", "\ud800", "a\x00b", ".example"],
    ids=["long-label", "empty-labels", "surrogate-text", "surrogate", "null", "dot"],
)
def test_a_host_that_no_codec_takes_is_refused_without_the_host(
    monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError, match="cannot be resolved") as caught:
        GamepadSender(host, 4214, _TOKEN)

    assert made == []
    assert _MARK not in repr(caught.value)
    assert host not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_the_request_for_the_addresses_asks_for_ipv4_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[Any] = []

    def getaddrinfo(*arguments: Any) -> Any:
        asked.append(arguments)
        return []

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)

    with pytest.raises(GamepadSendError, match="no IPv4 address"):
        GamepadSender("clock.invalid", 4214, _TOKEN)

    assert asked[0][2] == socket.AF_INET


def test_a_failed_resolution_names_the_class_of_the_cause_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def getaddrinfo(*arguments: Any) -> Any:
        raise socket.gaierror(-2, f"{_MARK} {arguments[0]}")

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    made = record_sockets(monkeypatch)

    with pytest.raises(GamepadSendError) as caught:
        GamepadSender("clock.invalid", 4214, _TOKEN)

    assert str(caught.value) == "the host cannot be resolved: gaierror"
    assert _MARK not in repr(caught.value)
    assert "clock.invalid" not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert made == []


def test_a_socket_that_cannot_be_opened_is_an_error_without_the_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*arguments: Any, **keywords: Any) -> Any:
        raise OSError(24, f"{_MARK} too many open files")

    monkeypatch.setattr(socket, "socket", refuse)

    with pytest.raises(GamepadSendError) as caught:
        GamepadSender(_LOOPBACK, 4214, _TOKEN)

    assert str(caught.value) == "a socket cannot be opened: OSError"
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_a_datagram_that_the_system_refuses_is_an_error_and_is_not_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        real = socket.socket.sendto
        fail = [True]

        def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
            if fail:
                fail.clear()
                raise OSError(65, f"{_MARK} no route to {arguments[-1][0]}")
            return real(self, data, *arguments)

        monkeypatch.setattr(socket.socket, "sendto", sendto)

        with pytest.raises(GamepadSendError) as caught:
            sender.send(GamepadControls())
        assert str(caught.value) == "the datagram cannot be sent: OSError"
        assert _MARK not in repr(caught.value)
        assert _LOOPBACK not in repr(caught.value)
        assert caught.value.__cause__ is None
        assert caught.value.__context__ is None
        # The number of the datagram that did not go is used by the next one.
        assert sender.send(GamepadControls()) == 1

        (data,) = receiver.wait_for(1)

    decoded = decode(data)
    assert decoded is not None
    assert decoded[1].sequence == 1


@pytest.mark.parametrize("host", [1, None, b"x", ["x"]])
def test_a_host_that_is_no_str_is_refused(host: Any) -> None:
    with pytest.raises(ValueError, match="host must be a str"):
        GamepadSender(host, 4214, _TOKEN)


def test_an_empty_host_is_refused() -> None:
    with pytest.raises(ValueError, match="host must not be empty"):
        GamepadSender("", 4214, _TOKEN)


@pytest.mark.parametrize("port", [True, 4214.0, "4214", None])
def test_a_port_of_another_type_is_refused(port: Any) -> None:
    with pytest.raises(ValueError, match="port must be an int"):
        GamepadSender(_LOOPBACK, port, _TOKEN)


@pytest.mark.parametrize("port", [0, -1, 65536, 2**31])
def test_a_port_out_of_its_range_is_refused_without_the_value(port: int) -> None:
    with pytest.raises(ValueError, match="port must be between 1 and 65535") as caught:
        GamepadSender(_LOOPBACK, port, _TOKEN)

    assert str(port) not in str(caught.value)


@pytest.mark.parametrize("token", [_TOKEN[:-1], _TOKEN + "0", f"{_MARK}", b"x" * 15])
def test_a_wrong_token_is_refused_before_anything_is_resolved(
    monkeypatch: pytest.MonkeyPatch, token: Any
) -> None:
    def getaddrinfo(*arguments: Any) -> Any:
        raise AssertionError("resolved")

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)

    with pytest.raises(ValueError, match="token must be") as caught:
        GamepadSender(_LOOPBACK, 4214, token)

    assert _MARK not in str(caught.value)


def test_a_wrong_argument_of_send_raises_and_does_not_count() -> None:
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        with pytest.raises(ValueError, match="controls must be GamepadControls"):
            sender.send(None)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            sender.send({"dpad": 1})  # type: ignore[arg-type]

        assert sender.send(GamepadControls()) == 1


def test_repr_shows_neither_the_token_nor_the_host_nor_the_address() -> None:
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        shown = f"{sender!r} {sender!s}"

        assert _TOKEN not in shown
        assert _LOOPBACK not in shown
        assert str(receiver.port) not in shown
        assert shown == "<GamepadSender open> <GamepadSender open>"
        assert not hasattr(sender, "__dict__")


def test_a_pickle_and_a_copy_are_refused() -> None:
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        for call in (
            lambda: pickle.dumps(sender),
            lambda: pickle.dumps(sender, protocol=0),
            lambda: copy.copy(sender),
            lambda: copy.deepcopy(sender),
        ):
            with pytest.raises(
                TypeError, match="cannot be pickled or copied"
            ) as caught:
                call()

            assert _TOKEN not in str(caught.value)


def test_nothing_is_logged_with_the_token(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    with datagram_receiver() as receiver, _sender(receiver) as sender:
        sender.send(GamepadControls())
        with pytest.raises(GamepadSendError):
            sender.close()
            sender.send(GamepadControls())

    assert _TOKEN not in caplog.text
    assert _TOKEN not in str(caplog.records)


def test_four_threads_send_unique_and_increasing_sequences() -> None:
    returned: list[list[int]] = [[] for _ in range(4)]
    errors: list[BaseException] = []
    with datagram_receiver() as receiver, _sender(receiver) as sender:

        def work(index: int) -> None:
            try:
                for count in range(1, 101):
                    returned[index].append(sender.send(GamepadControls()))
                    if count % _BATCH == 0:
                        receiver.wait_for(
                            max(0, returned[index][-1] - _WINDOW), limit=_LIMIT
                        )
            except BaseException as error:  # noqa: BLE001
                errors.append(error)

        threads = [threading.Thread(target=work, args=(i,)) for i in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=_LIMIT + 5)

        assert not errors, errors
        for thread in threads:
            assert not thread.is_alive(), "a worker thread hung"
        data = receiver.wait_for(400)

    everything = sorted(number for part in returned for number in part)
    assert everything == list(range(1, 401))
    for part in returned:
        assert part == sorted(part)
    # The lock covers the count and the send, so the datagrams arrive in order.
    sequences = [decoded[1].sequence for d in data if (decoded := decode(d))]
    assert sequences == list(range(1, 401)), "the datagrams arrived out of order"
