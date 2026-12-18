"""Tests for the guard that keeps every test from sending beyond the loopback network.

The guard refuses before anything is sent, so nothing here leaves the computer.
"""

import socket

import pytest

from tests.discovery_fake import datagram_receiver

_sendmsg = pytest.mark.skipif(
    not hasattr(socket.socket, "sendmsg"), reason="Windows has no sendmsg"
)


@pytest.mark.parametrize(
    "destination",
    [
        ("255.255.255.255", 4210),
        ("192.0.2.255", 4210),
        ("192.0.2.10", 9),
        ("224.0.0.251", 5353),
        ("localhost", 4214),
        ("127.example.com", 4214),
    ],
)
def test_a_datagram_beyond_the_loopback_network_is_refused(
    refused_datagrams: list[object], destination: tuple[str, int]
) -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
        pytest.raises(OSError, match="loopback"),
    ):
        sender.sendto(b"x", destination)

    assert refused_datagrams == [destination]
    refused_datagrams.clear()


def test_a_datagram_to_the_loopback_network_is_sent(
    refused_datagrams: list[object],
) -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
    ):
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(2)
        sender.sendto(b"x", receiver.getsockname())

        assert receiver.recv(10) == b"x"

    assert refused_datagrams == []


@pytest.mark.parametrize(
    "destination",
    [
        ("255.255.255.255", 4214),
        ("192.0.2.10", 4214),
        ("224.0.0.251", 4214),
        ("localhost", 4214),
        ("0.0.0.0", 4214),
    ],
)
def test_connecting_a_udp_socket_beyond_the_loopback_network_is_refused(
    refused_datagrams: list[object], destination: tuple[str, int]
) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        with pytest.raises(OSError, match="loopback"):
            sender.connect(destination)
        with pytest.raises(OSError, match="loopback"):
            sender.connect_ex(destination)

    assert refused_datagrams == [destination, destination]
    refused_datagrams.clear()


def test_connecting_a_udp_socket_over_ipv6_is_refused(
    refused_datagrams: list[object],
) -> None:
    destination = ("::1", 4214, 0, 0)
    with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as sender:
        with pytest.raises(OSError, match="loopback"):
            sender.connect(destination)
        with pytest.raises(OSError, match="loopback"):
            sender.sendto(b"x", destination)

    assert refused_datagrams == [destination, destination]
    refused_datagrams.clear()


def test_sending_on_a_udp_socket_that_is_connected_to_the_loopback_network() -> None:
    with (
        datagram_receiver() as receiver,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
    ):
        sender.connect(("127.0.0.1", receiver.port))
        sender.send(b"one")
        sender.sendall(b"two")

        assert receiver.wait_for(2) == [b"one", b"two"]


def test_sending_on_a_socket_that_is_not_connected_fails_by_itself(
    refused_datagrams: list[object],
) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        with pytest.raises(OSError):
            sender.send(b"x")
        with pytest.raises(OSError):
            sender.sendall(b"x")

    assert refused_datagrams == []


def test_the_sockets_of_tcp_are_not_touched_by_the_guard(
    refused_datagrams: list[object],
) -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server,
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client,
    ):
        server.bind(("127.0.0.1", 0))
        server.listen()
        client.connect(server.getsockname())
        client.sendall(b"x")

    assert refused_datagrams == []


def test_the_fake_receiver_keeps_what_arrives_in_order() -> None:
    with (
        datagram_receiver() as receiver,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
    ):
        for number in range(3):
            sender.sendto(bytes([number]), ("127.0.0.1", receiver.port))

        assert receiver.wait_for(3) == [b"\x00", b"\x01", b"\x02"]


def test_the_fake_receiver_fails_if_too_few_datagrams_arrive() -> None:
    with datagram_receiver() as receiver, pytest.raises(AssertionError, match="0 data"):
        receiver.wait_for(1, limit=0.1)


@_sendmsg
@pytest.mark.parametrize(
    "destination",
    [("192.0.2.10", 9), ("255.255.255.255", 4210), ("224.0.0.251", 5353)],
)
def test_a_message_to_an_address_beyond_the_loopback_network_is_refused(
    refused_datagrams: list[object], destination: tuple[str, int]
) -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
        pytest.raises(OSError, match="loopback"),
    ):
        sender.sendmsg([b"x"], [], 0, destination)

    assert refused_datagrams == [destination]
    refused_datagrams.clear()


@_sendmsg
def test_a_message_to_the_loopback_network_is_sent() -> None:
    with (
        datagram_receiver() as receiver,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
    ):
        sender.sendmsg([b"one"], [], 0, ("127.0.0.1", receiver.port))
        sender.connect(("127.0.0.1", receiver.port))
        sender.sendmsg([b"two"])

        assert receiver.wait_for(2) == [b"one", b"two"]


@_sendmsg
def test_a_message_without_an_address_on_an_unconnected_socket_fails() -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
        pytest.raises(OSError),
    ):
        sender.sendmsg([b"x"])
