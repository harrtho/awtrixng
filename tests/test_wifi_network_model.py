"""Tests for the model of a Wi-Fi network that a scan found."""

import json
import logging
from typing import Any

import pytest
from pydantic import ValidationError

from awtrixng import ResponseModel, WifiNetwork
from tests.unknown_fields import unknown_fields

# A text that is no real network name, and that no other value of a test holds.
_MARK = "NETMARK-5527-zk"


def _entry(**changes: Any) -> dict[str, Any]:
    return {"ssid": _MARK, "rssi": -52, "enc": True, **changes}


def test_reads_the_three_fields() -> None:
    network = WifiNetwork.model_validate(_entry())

    assert network.ssid == _MARK
    assert network.rssi == -52
    assert network.enc is True


def test_is_a_response_model() -> None:
    assert issubclass(WifiNetwork, ResponseModel)


def test_reads_an_open_network() -> None:
    assert WifiNetwork.model_validate(_entry(enc=False)).enc is False


def test_keeps_an_empty_name() -> None:
    assert WifiNetwork.model_validate(_entry(ssid="")).ssid == ""


def test_a_missing_name_is_an_error() -> None:
    data = _entry()
    del data["ssid"]

    with pytest.raises(ValidationError):
        WifiNetwork.model_validate(data)


@pytest.mark.parametrize("missing", ["rssi", "enc"])
def test_a_missing_signal_or_encryption_is_none(missing: str) -> None:
    data = _entry()
    del data[missing]

    network = WifiNetwork.model_validate(data)

    assert getattr(network, missing) is None
    assert missing not in network.model_fields_set
    assert network.ssid == _MARK


@pytest.mark.parametrize(
    "changes",
    [
        {"ssid": 5},
        {"ssid": None},
        {"rssi": "-52"},
        {"rssi": -52.5},
        {"rssi": True},
        {"enc": 1},
        {"enc": "true"},
        {"enc": "maybe"},
    ],
)
def test_a_wrong_type_is_an_error(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        WifiNetwork.model_validate(_entry(**changes))


def test_a_null_signal_or_encryption_is_none() -> None:
    network = WifiNetwork.model_validate(_entry(rssi=None, enc=None))

    assert network.rssi is None
    assert network.enc is None
    assert {"rssi", "enc"} <= network.model_fields_set


def test_strict_types_hold_when_reading_json() -> None:
    with pytest.raises(ValidationError):
        WifiNetwork.model_validate_json(json.dumps(_entry(enc=1)))


def test_unknown_fields_are_kept() -> None:
    network = WifiNetwork.model_validate(_entry(channel=6))

    assert network.model_extra == {"channel": 6}
    assert unknown_fields(network) == ["channel"]


def test_known_fields_are_not_unknown() -> None:
    assert unknown_fields(WifiNetwork.model_validate(_entry())) == []


def test_repr_and_str_show_no_name() -> None:
    network = WifiNetwork.model_validate(_entry())

    assert _MARK not in repr(network)
    assert _MARK not in str(network)
    assert "rssi=-52" in repr(network)


def test_unknown_keys_are_kept_but_not_in_repr_or_str() -> None:
    network = WifiNetwork.model_validate(_entry(bssid=f"{_MARK}-bssid", channel=6))

    assert network.model_extra == {"bssid": f"{_MARK}-bssid", "channel": 6}
    for shown in (repr(network), str(network), repr([network])):
        assert _MARK not in shown
        assert "bssid" not in shown
        assert "channel" not in shown
        assert "rssi=-52" in shown
    assert network.model_dump()["bssid"] == f"{_MARK}-bssid"


def test_repr_of_a_list_shows_no_name() -> None:
    networks = [WifiNetwork.model_validate(_entry()) for _ in range(2)]

    assert _MARK not in repr(networks)
    assert _MARK not in str(networks)


def test_errors_show_no_name() -> None:
    with pytest.raises(ValidationError) as caught:
        WifiNetwork.model_validate(_entry(rssi="weak"))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value.errors())
    assert _MARK not in caught.value.json()


def test_an_error_in_the_name_shows_no_value() -> None:
    with pytest.raises(ValidationError) as caught:
        WifiNetwork.model_validate(_entry(ssid=[_MARK]))

    assert _MARK not in str(caught.value)


def test_the_name_is_in_the_dumps_and_in_the_comparison() -> None:
    network = WifiNetwork.model_validate(_entry())

    assert network.model_dump()["ssid"] == _MARK
    assert json.loads(network.model_dump_json())["ssid"] == _MARK
    assert network == WifiNetwork.model_validate(_entry())
    assert network != WifiNetwork.model_validate(_entry(ssid="other"))


def test_validating_logs_no_name(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        WifiNetwork.model_validate(_entry())

    assert _MARK not in caplog.text


def test_the_wire_names_are_those_of_the_fields() -> None:
    assert sorted(WifiNetwork.model_fields) == ["enc", "rssi", "ssid"]
    assert sorted(WifiNetwork.model_validate(_entry()).model_dump()) == [
        "enc",
        "rssi",
        "ssid",
    ]
