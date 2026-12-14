"""Tests for the model of the system configuration of the clock."""

import copy
import json
import pickle
from typing import Any

import pytest
from pydantic import Secret, SecretStr, ValidationError

from awtrixng import ResponseModel, SystemConfig
from tests.answers import SYSTEM_LINUX
from tests.unknown_fields import unknown_fields

# Texts that are no real secrets, and that no other value of a test contains.
_MARK = "MARKER-7731-xq"
_SECRETS = {
    "wifiPass": f"{_MARK}-wifi",
    "mqttPass": f"{_MARK}-mqtt",
    "authPass": f"{_MARK}-auth",
    "scriptHostKey": f"{_MARK}-key",
}

# The names in Python and on the wire, written out here so that this table is not
# a copy of the model.
_WIRE_NAMES = {
    "wifi_ssid": "wifiSsid",
    "wifi_pass": "wifiPass",
    "net_static": "netStatic",
    "ip": "ip",
    "gateway": "gateway",
    "subnet": "subnet",
    "dns1": "dns1",
    "dns2": "dns2",
    "wifi_connect_timeout": "wifiConnectTimeout",
    "wifi_roam_rssi": "wifiRoamRssi",
    "hostname": "hostname",
    "web_port": "webPort",
    "mqtt_enabled": "mqttEnabled",
    "mqtt_host": "mqttHost",
    "mqtt_port": "mqttPort",
    "mqtt_user": "mqttUser",
    "mqtt_pass": "mqttPass",
    "mqtt_prefix": "mqttPrefix",
    "mqtt_tls": "mqttTls",
    "mqtt_tls_pin": "mqttTlsPin",
    "ha_discovery": "haDiscovery",
    "ha_prefix": "haPrefix",
    "ntp_server": "ntpServer",
    "tz": "tz",
    "tz_name": "tzName",
    "auth_enabled": "authEnabled",
    "auth_user": "authUser",
    "auth_pass": "authPass",
    "temp_offset": "tempOffset",
    "hum_offset": "humOffset",
    "temp_decimals": "tempDecimals",
    "battery_divider_ratio": "batteryDividerRatio",
    "low_battery_threshold": "lowBatteryThreshold",
    "min_brightness": "minBrightness",
    "max_brightness": "maxBrightness",
    "brightness_smoothing": "brightnessSmoothing",
    "ldr_factor": "ldrFactor",
    "ldr_gamma": "ldrGamma",
    "ldr_on_ground": "ldrOnGround",
    "swap_buttons": "swapButtons",
    "button_callback": "buttonCallback",
    "dfplayer": "dfplayer",
    "artnet": "artnet",
    "rotate": "rotate",
    "mirror": "mirror",
    "mirror_share": "mirrorShare",
    "mirror_share_apps": "mirrorShareApps",
    "mirror_share_notifications": "mirrorShareNotifications",
    "mirror_from": "mirrorFrom",
    "mirror_from_apps": "mirrorFromApps",
    "mirror_from_notifications": "mirrorFromNotifications",
    "stats_interval": "statsInterval",
    "debug_mode": "debugMode",
    "scripting_enabled": "scriptingEnabled",
    "script_host": "scriptHost",
    "script_host_key": "scriptHostKey",
    "panel_width": "panelWidth",
    "panels": "panels",
    "panel_start": "panelStart",
    "panel_wiring": "panelWiring",
    "panel_color_order": "panelColorOrder",
    "panel_serpentine": "panelSerpentine",
    "panel_chain_reverse": "panelChainReverse",
    "panel_chain_serpentine": "panelChainSerpentine",
    "pin_matrix": "pinMatrix",
    "pin_btn_left": "pinBtnLeft",
    "pin_btn_select": "pinBtnSelect",
    "pin_btn_right": "pinBtnRight",
    "pin_battery": "pinBattery",
    "pin_ldr": "pinLdr",
    "pin_buzzer": "pinBuzzer",
    "pin_i2c_sda": "pinI2cSda",
    "pin_i2c_scl": "pinI2cScl",
    "pin_df_rx": "pinDfRx",
    "pin_df_tx": "pinDfTx",
    "pin_i2s_bclk": "pinI2sBclk",
    "pin_i2s_lrclk": "pinI2sLrclk",
    "pin_i2s_dout": "pinI2sDout",
    "pin_i2s_mclk": "pinI2sMclk",
    "pin_amp_enable": "pinAmpEnable",
}
_SECRET_FIELDS = ["wifi_pass", "mqtt_pass", "auth_pass", "script_host_key"]
_STRINGS = {
    "wifi_ssid", "ip", "gateway", "subnet", "dns1", "dns2", "hostname", "mqtt_host",
    "mqtt_user", "mqtt_prefix", "mqtt_tls_pin", "ha_prefix", "ntp_server", "tz",
    "tz_name", "auth_user", "button_callback", "mirror_share_apps", "mirror_from",
    "mirror_from_apps", "script_host", "panel_start", "panel_wiring",
    "panel_color_order",
}  # fmt: skip
_BOOLS = {
    "net_static", "mqtt_enabled", "mqtt_tls", "ha_discovery", "auth_enabled",
    "ldr_on_ground", "panel_serpentine", "panel_chain_reverse",
    "panel_chain_serpentine", "mirror", "rotate", "swap_buttons", "dfplayer",
    "artnet", "mirror_share", "mirror_share_notifications",
    "mirror_from_notifications", "debug_mode", "scripting_enabled",
}  # fmt: skip
_FLOATS = {
    "temp_offset", "hum_offset", "battery_divider_ratio", "ldr_factor", "ldr_gamma"
}  # fmt: skip
_INTS = set(_WIRE_NAMES) - _STRINGS - _BOOLS - _FLOATS - set(_SECRET_FIELDS)
_SAMPLES: dict[str, Any] = {
    **dict.fromkeys(_STRINGS, "text"),
    **dict.fromkeys(_BOOLS, True),
    **dict.fromkeys(_FLOATS, 1.5),
    **dict.fromkeys(_INTS, 7),
}


def _holds_marker(value: object) -> bool:
    """Tell whether ``value`` shows the marker, and say nothing if it does."""
    return _MARK in str(value)


def test_is_a_response_model() -> None:
    assert issubclass(SystemConfig, ResponseModel)


def test_fields_and_wire_names_are_the_ones_written_here() -> None:
    assert list(SystemConfig.model_fields) == list(_WIRE_NAMES)
    for name, wire in _WIRE_NAMES.items():
        assert SystemConfig.model_fields[name].alias == wire, name


def test_every_key_is_read_by_its_wire_name_and_by_its_field_name() -> None:
    by_wire = {_WIRE_NAMES[name]: value for name, value in _SAMPLES.items()}

    from_wire = SystemConfig.model_validate(by_wire)
    from_names = SystemConfig.model_validate(_SAMPLES)

    for name, value in _SAMPLES.items():
        assert getattr(from_wire, name) == value, name
        assert getattr(from_names, name) == value, name
    assert unknown_fields(from_wire) == []


def test_answer_of_awtrix_linux_is_read_without_unknown_keys() -> None:
    config = SystemConfig.model_validate_json(json.dumps(SYSTEM_LINUX))

    assert unknown_fields(config) == []
    assert config.model_fields_set == {
        name for name, wire in _WIRE_NAMES.items() if wire in SYSTEM_LINUX
    }
    assert config.wifi_ssid == "net-a"
    assert config.mqtt_port == 8883
    assert config.temp_offset == -1.5
    assert config.hum_offset == 2
    assert isinstance(config.hum_offset, float)
    assert config.mqtt_tls is True
    assert config.wifi_pass is None
    assert "wifi_pass" not in config.model_fields_set


def test_empty_object_sets_nothing() -> None:
    config = SystemConfig.model_validate_json("{}")

    assert config.model_fields_set == set()
    assert all(getattr(config, name) is None for name in _WIRE_NAMES)
    assert config.model_extra == {}


def test_null_is_none_and_is_told_apart_from_a_key_that_was_not_sent() -> None:
    config = SystemConfig.model_validate_json('{"hostname": null, "mqttPass": null}')

    assert config.hostname is None
    assert config.mqtt_pass is None
    assert config.model_fields_set == {"hostname", "mqtt_pass"}


def test_unknown_keys_stay_in_model_extra() -> None:
    config = SystemConfig.model_validate_json(
        '{"madeUp": 1, "other": "x", "nested": {"a": [1]}}'
    )

    assert config.model_extra == {"madeUp": 1, "other": "x", "nested": {"a": [1]}}
    assert unknown_fields(config) == ["madeUp", "other", "nested"]


def test_pin_keys_with_another_spelling_are_unknown() -> None:
    config = SystemConfig.model_validate_json('{"pinI2CSda": 4}')

    assert config.pin_i2c_sda is None
    assert config.model_extra == {"pinI2CSda": 4}


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_secret_fields_are_secrets_that_reveal_on_request(name: str) -> None:
    wire = _WIRE_NAMES[name]
    config = SystemConfig.model_validate({wire: _SECRETS[wire]})

    secret = getattr(config, name)
    assert isinstance(secret, SecretStr)
    assert secret.get_secret_value() == _SECRETS[wire]
    assert config.model_fields_set == {name}


def test_empty_secret_is_a_secret_of_nothing() -> None:
    config = SystemConfig.model_validate_json('{"wifiPass": ""}')

    assert isinstance(config.wifi_pass, SecretStr)
    assert config.wifi_pass.get_secret_value() == ""


@pytest.mark.parametrize(
    ("key", "masked"),
    [
        ("apiToken", True),
        ("newPass", True),
        ("sharedSecret", True),
        ("licenceKey", True),
        ("PASSWORD", True),
        ("hostName2", False),
        ("madeUp", False),
    ],
)
def test_unknown_key_that_looks_like_a_secret_is_masked(key: str, masked: bool) -> None:
    config = SystemConfig.model_validate_json(json.dumps({key: _SECRETS["wifiPass"]}))

    assert config.model_extra is not None
    value = config.model_extra[key]
    assert isinstance(value, SecretStr) is masked
    assert _holds_marker(repr(config)) is not masked


@pytest.mark.parametrize(
    "key",
    ["apiToken", "newKey", "userPwd", "wifiPsk", "cloudCred", "authMode", "bearer"],
)
@pytest.mark.parametrize(
    "value",
    [5, 1.5, True, [_MARK, {"a": _MARK}], {"a": _MARK, "b": [_MARK]}, "", _MARK],
    ids=["int", "float", "bool", "list", "dict", "empty-text", "text"],
)
def test_unknown_key_that_looks_like_a_secret_is_masked_for_any_value(
    key: str, value: Any
) -> None:
    config = SystemConfig.model_validate_json(json.dumps({key: value}))

    assert config.model_extra is not None
    hidden = config.model_extra[key]
    assert isinstance(hidden, SecretStr | Secret)
    assert hidden.get_secret_value() == value
    assert not _holds_marker(repr(config))
    assert not _holds_marker(str(config))
    assert not _holds_marker(config.model_dump())
    assert not _holds_marker(config.model_dump(mode="json"))
    assert not _holds_marker(config.model_dump_json())
    assert unknown_fields(config) == [key]


def test_unknown_key_that_looks_like_a_secret_keeps_null() -> None:
    config = SystemConfig.model_validate_json('{"apiToken": null, "newKey": null}')

    assert config.model_extra == {"apiToken": None, "newKey": None}


def test_masked_extras_survive_copies_dumps_and_a_second_validation() -> None:
    config = SystemConfig.model_validate_json(
        json.dumps({"apiToken": [_MARK], "other": 1})
    )

    for other in (
        config.model_copy(deep=True),
        copy.deepcopy(config),
        pickle.loads(pickle.dumps(config)),
        SystemConfig.model_validate(config.model_dump()),
    ):
        assert other == config
        assert not _holds_marker(repr(other))
        assert not _holds_marker(other.model_dump_json())


def test_known_key_is_not_taken_for_an_unknown_secret() -> None:
    config = SystemConfig.model_validate_json('{"mqttTlsPin": "aa:bb"}')

    assert config.mqtt_tls_pin == "aa:bb"
    assert config.model_extra == {}


def _with_secrets() -> SystemConfig:
    return SystemConfig.model_validate(
        {**SYSTEM_LINUX, **_SECRETS, "apiToken": f"{_MARK}-token"}
    )


def test_secrets_are_masked_in_repr_and_str() -> None:
    config = _with_secrets()

    assert not _holds_marker(repr(config))
    assert not _holds_marker(str(config))
    assert not _holds_marker(repr(config.wifi_pass))
    assert not _holds_marker(str(config.script_host_key))


def test_secrets_are_masked_in_dumps() -> None:
    config = _with_secrets()

    assert not _holds_marker(config.model_dump(mode="json"))
    assert not _holds_marker(config.model_dump_json())
    assert not _holds_marker(config.model_dump_json(by_alias=True))
    assert not _holds_marker(config.model_dump())
    assert not _holds_marker(config.model_dump(by_alias=True, exclude_unset=True))


def test_dump_in_python_mode_keeps_the_secrets_as_secrets() -> None:
    dumped = _with_secrets().model_dump()

    assert all(isinstance(dumped[name], SecretStr) for name in _SECRET_FIELDS)
    assert isinstance(dumped["apiToken"], SecretStr)


def test_copies_keep_the_secret_and_the_mask() -> None:
    config = _with_secrets()

    for other in (
        config.model_copy(),
        config.model_copy(deep=True),
        copy.copy(config),
        copy.deepcopy(config),
        pickle.loads(pickle.dumps(config)),
    ):
        assert other == config
        assert not _holds_marker(repr(other))
        assert not _holds_marker(other.model_dump_json())
        assert other.wifi_pass is not None
        assert other.wifi_pass.get_secret_value() == _SECRETS["wifiPass"]


@pytest.mark.parametrize(
    ("body", "name"),
    [
        ({"mqttPort": "not a number"}, "mqttPort"),
        ({"mqttEnabled": "maybe"}, "mqttEnabled"),
        ({"tempOffset": []}, "tempOffset"),
        ({"hostname": 5}, "hostname"),
        ({"wifiPass": 5}, "wifiPass"),
        ({"wifiPass": {"a": 1}}, "wifiPass"),
    ],
)
def test_value_of_the_wrong_type_is_an_error_that_shows_no_value(
    body: dict[str, Any], name: str
) -> None:
    secret_body = {**body, "mqttPass": _SECRETS["mqttPass"]}

    with pytest.raises(ValidationError) as caught:
        SystemConfig.model_validate_json(json.dumps(secret_body))

    assert name in str(caught.value)
    assert not _holds_marker(caught.value)
    assert not _holds_marker(caught.value.errors())


def test_wrong_type_of_a_secret_does_not_show_the_other_secrets() -> None:
    body = {**_SECRETS, "wifiPass": 5}

    with pytest.raises(ValidationError) as caught:
        SystemConfig.model_validate(body)

    assert not _holds_marker(caught.value)
    assert not _holds_marker(repr(caught.value.errors(include_input=True)))
