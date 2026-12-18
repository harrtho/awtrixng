"""Tests for the helpers of the fake clock that pick UDP ports.

The helpers only bind sockets and send nothing.
"""

import socket

import pytest

from tests.discovery_fake import free_udp_ports, record_sockets


@pytest.fixture
def sockets(monkeypatch: pytest.MonkeyPatch) -> list[socket.socket]:
    """Record the sockets that are made while the test runs."""
    return record_sockets(monkeypatch)


def test_the_free_ports_come_from_sockets_bound_at_once(
    sockets: list[socket.socket],
) -> None:
    ports = free_udp_ports(50)

    assert len(sockets) == 50
    assert all(made.fileno() == -1 for made in sockets)
    assert len(set(ports)) == 50
