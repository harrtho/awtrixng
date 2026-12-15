"""Tests for the checks of the Wi-Fi setup of a clock. Nothing is sent here."""

import json
from typing import Any

import pytest
from pydantic import SecretStr

from awtrixng import SystemUpdate
from awtrixng._requests.system import wifi_setup_update
from awtrixng.models.base import _wire_dump

_MARK = "MARKER-7731-xq"


def _body(update: SystemUpdate) -> str:
    return json.dumps(_wire_dump(update, reveal_secrets=True))


def test_the_update_sets_the_three_fields_in_a_fixed_order() -> None:
    update = wifi_setup_update("net-a", f"{_MARK}-wifi", "kitchen")

    assert _body(update) == (
        f'{{"wifiSsid": "net-a", "wifiPass": "{_MARK}-wifi", "hostname": "kitchen"}}'
    )


def test_a_password_of_none_leaves_the_field_out() -> None:
    update = wifi_setup_update("net-a", None, "kitchen")

    assert _body(update) == '{"wifiSsid": "net-a", "hostname": "kitchen"}'
    assert "wifi_pass" not in update.model_fields_set


def test_a_hostname_of_none_leaves_the_field_out() -> None:
    update = wifi_setup_update("net-a", f"{_MARK}-wifi", None)

    assert "hostname" not in update.model_fields_set
    assert _body(update) == f'{{"wifiSsid": "net-a", "wifiPass": "{_MARK}-wifi"}}'


def test_an_open_network_without_a_hostname_sets_only_the_name() -> None:
    assert _body(wifi_setup_update("net-a", None, None)) == '{"wifiSsid": "net-a"}'


def test_a_secret_str_is_taken_as_the_password() -> None:
    update = wifi_setup_update("net-a", SecretStr(f"{_MARK}-wifi"), None)

    assert _MARK not in repr(update)
    assert _MARK in _body(update)


@pytest.mark.parametrize("hostname", ["a", "k1", "my-clock", "A-b-9", "a" * 32])
def test_a_label_is_a_hostname(hostname: str) -> None:
    assert wifi_setup_update("net-a", None, hostname).hostname == hostname


@pytest.mark.parametrize("ssid", ["a", "ü" * 16, "a" * 32, "日本語" * 3 + "ab"])
def test_a_name_of_up_to_32_bytes_is_taken(ssid: str) -> None:
    assert wifi_setup_update(ssid, None, None).wifi_ssid == ssid


@pytest.mark.parametrize(
    ("ssid", "message"),
    [
        ("", "ssid must not be empty"),
        ("a" * 33, "ssid must have at most 32 bytes"),
        ("ü" * 16 + "a", "ssid must have at most 32 bytes"),
        (5, "ssid must be a str, not int"),
        (None, "ssid must be a str, not NoneType"),
        (b"net", "ssid must be a str, not bytes"),
        ("\ud800", "ssid must not hold a lone surrogate"),
        ("net-\udc00", "ssid must not hold a lone surrogate"),
    ],
)
def test_a_bad_ssid_is_refused(ssid: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message) as caught:
        wifi_setup_update(ssid, None, None)

    assert caught.value.__cause__ is None


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("", "password must not be empty: use None"),
        (SecretStr(""), "password must not be empty: use None"),
        ("**********", "password must not be the text of the mask"),
        (5, "password must be a str, a SecretStr or None, not int"),
        (b"x", "password must be a str, a SecretStr or None, not bytes"),
        ("pass\ud800", "password must not hold a lone surrogate"),
        (SecretStr("\udfff"), "password must not hold a lone surrogate"),
    ],
)
def test_a_bad_password_is_refused(password: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message) as caught:
        wifi_setup_update("net-a", password, None)

    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "hostname",
    [
        "",
        "a" * 33,
        "kitchen.local",
        "a.b",
        "-a",
        "a-",
        "a b",
        "küche",
        "a_b",
        "a\n",
        "a" * 40,
        "a\ud800",
    ],
)
def test_a_bad_hostname_is_refused(hostname: str) -> None:
    with pytest.raises(ValueError, match="hostname must be one name"):
        wifi_setup_update("net-a", None, hostname)


def test_the_messages_of_the_refusals_show_no_value() -> None:
    values = [
        (f"{_MARK}-" + "s" * 40, None, None),
        ("net-a", "**********", None),
        ("net-a", None, f"{_MARK}_x"),
    ]
    for ssid, password, hostname in values:
        with pytest.raises(ValueError) as caught:
            wifi_setup_update(ssid, password, hostname)
        assert _MARK not in str(caught.value)
        assert "**********" not in str(caught.value)


def test_a_hostname_that_is_no_text_is_refused() -> None:
    with pytest.raises(ValueError, match="hostname must be a str or None, not int"):
        wifi_setup_update("net-a", None, 5)  # type: ignore[arg-type]


def test_a_body_of_more_than_1024_bytes_is_refused_without_values() -> None:
    password = _MARK + "p" * 2000

    with pytest.raises(ValueError, match="at most 1024 bytes") as caught:
        wifi_setup_update("net-a", password, "kitchen")

    assert _MARK not in str(caught.value)
    assert "net-a" not in str(caught.value)


def test_the_body_is_measured_as_the_client_writes_it() -> None:
    # The compact body of this one is 1024 bytes, and the one of json.dumps with
    # its blanks is longer.
    fixed = len(b'{"wifiSsid":"n","wifiPass":""}')
    password = "p" * (1024 - fixed)

    update = wifi_setup_update("n", password, None)

    assert len(json.dumps(_wire_dump(update, reveal_secrets=True)).encode()) > 1024
    with pytest.raises(ValueError, match="at most 1024 bytes"):
        wifi_setup_update("n", password + "p", None)


def test_the_body_is_measured_in_bytes_not_characters() -> None:
    with pytest.raises(ValueError, match="at most 1024 bytes"):
        wifi_setup_update("n", "ü" * 600, None)
