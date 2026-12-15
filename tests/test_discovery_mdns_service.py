"""Tests for the conversion of a resolved mDNS service to clocks."""

import pytest

from awtrixng import DiscoveredClock
from awtrixng.discovery import MDNS_SERVICE, _clock_from_service

INSTANCE = f"clock.{MDNS_SERVICE}"
SERVER = "clock.example.local."
TXT: dict[bytes, bytes | None] = {
    b"id": b"0123456789ab",
    b"name": b"clock.example",
    b"type": b"awtrixng",
}


def convert(
    port: object = 80,
    addresses: list[str] | None = None,
    txt: dict[bytes, bytes | None] | None = None,
    server: str | None = SERVER,
    instance: str = INSTANCE,
) -> list[DiscoveredClock]:
    return _clock_from_service(
        port,
        ["192.0.2.10"] if addresses is None else addresses,
        TXT if txt is None else txt,
        server,
        instance,
    )


def test_a_service_with_the_whole_text_record_gives_a_clock() -> None:
    assert convert(8080) == [
        DiscoveredClock("clock.example", "192.0.2.10", 8080, "0123456789ab")
    ]


def test_the_service_name_is_the_fixed_one() -> None:
    assert MDNS_SERVICE == "_awtrixng._tcp.local."


def test_the_type_entry_is_not_read() -> None:
    other = {**TXT, b"type": b"something-else"}

    assert convert(txt=other) == convert()


def test_without_an_id_the_id_is_none() -> None:
    (clock,) = convert(txt={b"name": b"clock.example"})

    assert clock.id is None
    assert clock.hostname == "clock.example"


def test_without_a_name_the_target_of_the_service_gives_the_hostname() -> None:
    (clock,) = convert(txt={b"id": b"0123456789ab"}, server="other.local.")

    assert clock.hostname == "other"


def test_without_a_name_and_target_the_instance_label_gives_the_hostname() -> None:
    (clock,) = convert(txt={}, server=None, instance=f"label.{MDNS_SERVICE}")

    assert clock.hostname == "label"


@pytest.mark.parametrize(
    "txt",
    [
        {b"name": None, b"id": None},
        {b"name": b"\xff\xfe", b"id": b"\xff"},
        {b"name": b"", b"id": b""},
        {b"name": b"bad:name"},
        {b"name": b"bad\x00name"},
        {b"name": b"bad\nname"},
        {b"name": b"x" * 64},
    ],
)
def test_an_unusable_text_record_falls_back_to_the_target(
    txt: dict[bytes, bytes | None],
) -> None:
    (clock,) = convert(txt=txt)

    assert clock.hostname == "clock.example"
    assert clock.id is None


def test_a_name_is_taken_up_to_63_characters() -> None:
    (clock,) = convert(txt={b"name": b"x" * 63})

    assert clock.hostname == "x" * 63


def test_the_name_is_stripped() -> None:
    (clock,) = convert(txt={b"name": b"  clock.example  "})

    assert clock.hostname == "clock.example"


def test_no_usable_hostname_gives_no_clock() -> None:
    assert convert(txt={b"name": b"a:b"}, server="x:y.local.", instance="a:b.x") == []


@pytest.mark.parametrize(
    "device_id", [b"", b"x" * 33, b"\xc3\xa4", b"a\x00b", b"a\nb", b"\xff"]
)
def test_an_unusable_id_is_none(device_id: bytes) -> None:
    (clock,) = convert(txt={b"name": b"clock.example", b"id": device_id})

    assert clock.id is None


def test_an_id_of_32_printable_characters_is_kept() -> None:
    (clock,) = convert(txt={b"id": b"x" * 32})

    assert clock.id == "x" * 32


@pytest.mark.parametrize("port", [0, -1, 65536, None, True, "80", 80.0, b"80"])
def test_a_port_that_is_not_an_integer_from_1_to_65535_gives_no_clock(
    port: object,
) -> None:
    assert convert(port) == []


@pytest.mark.parametrize("port", [1, 65535])
def test_the_edge_ports_are_kept(port: int) -> None:
    assert [clock.port for clock in convert(port)] == [port]


def test_several_addresses_give_several_clocks_in_order() -> None:
    clocks = convert(addresses=["192.0.2.11", "192.0.2.10"])

    assert [clock.address for clock in clocks] == ["192.0.2.11", "192.0.2.10"]
    assert {clock.hostname for clock in clocks} == {"clock.example"}


@pytest.mark.parametrize(
    "address",
    [
        "2001:db8::1",
        "fe80::1",
        "::ffff:192.0.2.10",
        "",
        "clock.example",
        "192.0.2",
        "192.0.2.010",
        "0.0.0.0",
        "224.0.0.251",
        "239.255.255.250",
        "127.0.0.1",
        "127.1.2.3",
        "255.255.255.255",
        b"192.0.2.99",
        3232235786,
        None,
    ],
)
def test_an_address_that_is_not_a_unicast_ipv4_address_is_dropped(
    address: str,
) -> None:
    assert convert(addresses=[address, "192.0.2.10"]) == convert()


def test_a_service_without_an_address_gives_no_clock() -> None:
    assert convert(addresses=[]) == []


@pytest.mark.parametrize("name", [b".", b"...", b" . "])
def test_a_name_of_only_dots_falls_back_to_the_target(name: bytes) -> None:
    (clock,) = convert(txt={b"name": name})

    assert clock.hostname == "clock.example"


def test_no_hostname_but_dots_gives_no_clock() -> None:
    assert convert(txt={b"name": b"."}, server=".", instance=f"..{MDNS_SERVICE}") == []


def test_the_keys_of_the_text_record_are_matched_as_lowercase_only() -> None:
    (clock,) = convert(txt={b"NAME": b"upper", b"ID": b"0123"})

    assert clock.hostname == "clock.example"
    assert clock.id is None


@pytest.mark.parametrize("server", ["Other.LOCAL.", "Other.Local", "Other.local."])
def test_the_local_suffix_of_the_target_is_removed_whatever_its_case(
    server: str,
) -> None:
    (clock,) = convert(txt={}, server=server)

    assert clock.hostname == "Other"


def test_the_instance_name_is_used_whole_and_stripped() -> None:
    (clock,) = convert(txt={}, server=None, instance=f" my.clock .{MDNS_SERVICE}")

    assert clock.hostname == "my.clock"
