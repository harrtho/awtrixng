"""Tests for deciding whether a clock offers what a request needs."""

import json
from typing import Any

import pytest

from awtrixng import Capabilities, UnsupportedFeatureError
from awtrixng._requests.base import Requirement
from awtrixng._requests.requirements import is_met, unsupported

_ESP_PLATFORMS = frozenset({"esp32", "esp32s3"})


def _clock(platform: str = "tc002", **answer: Any) -> Capabilities:
    return Capabilities.model_validate_json(
        json.dumps({"platform": {"id": platform}, **answer})
    )


def _needs(*flags: str, platforms: frozenset[str] = frozenset()) -> Requirement:
    return Requirement("a feature", platforms, frozenset(flags))


@pytest.mark.parametrize("platform", ["esp32", "esp32s3", "tc002", "linux", "new"])
def test_empty_requirement_is_met_everywhere(platform: str) -> None:
    assert is_met(_needs(), _clock(platform))


@pytest.mark.parametrize(
    ("platforms", "platform", "met"),
    [
        ({"tc002"}, "tc002", True),
        ({"tc002"}, "esp32", False),
        ({"tc002"}, "esp32s3", False),
        ({"tc002"}, "linux", False),
        (_ESP_PLATFORMS, "esp32", True),
        (_ESP_PLATFORMS, "esp32s3", True),
        (_ESP_PLATFORMS, "tc002", False),
        (_ESP_PLATFORMS, "linux", False),
        ({"esp32s3", "tc002"}, "esp32", False),
        ({"esp32s3", "tc002"}, "linux", False),
        ({"linux"}, "linux", True),
        # A platform that the library does not know is not excluded.
        ({"tc002"}, "esp32p4", True),
        (_ESP_PLATFORMS, "somethingNew", True),
        # Identifiers are compared exactly.
        ({"tc002"}, "TC002", True),
    ],
)
def test_platform_rule(
    platforms: frozenset[str] | set[str], platform: str, met: bool
) -> None:
    requirement = _needs(platforms=frozenset(platforms))

    assert is_met(requirement, _clock(platform)) is met


@pytest.mark.parametrize(
    ("flags", "answer", "met"),
    [
        (["gamepad"], {"gamepad": True}, True),
        (["gamepad"], {"gamepad": False}, False),
        (["gamepad"], {}, False),
        (["gamepad", "ble"], {"gamepad": True, "ble": True}, True),
        (["gamepad", "ble"], {"gamepad": True}, False),
        (["gamepad", "ble"], {"ble": True}, False),
        (["scriptUpdates"], {"scriptUpdates": True}, True),
        (["mqttTls"], {"mqttTls": True}, True),
        (["audio.clip"], {"audio": {"clip": True}}, True),
        (["audio.clip"], {"audio": {"clip": False}}, False),
        (["audio.clip"], {"audio": {}}, False),
        (["audio.clip"], {}, False),
        (["audio.clip"], {"clip": True}, False),
        (["sensors.light"], {"sensors": {"light": True}}, True),
        # Flags that the model does not know.
        (["newFlag"], {"newFlag": True}, True),
        (["newFlag"], {"newFlag": False}, False),
        (["newFlag"], {"newFlag": "true"}, False),
        (["newFlag"], {"newFlag": 1}, False),
        (["newFlag"], {}, False),
        (["audio.newSound"], {"audio": {"newSound": True}}, True),
        (["newPart.flag"], {"newPart": {"flag": True}}, True),
        (["newPart.flag"], {"newPart": True}, False),
        (["audio.clip.more"], {"audio": {"clip": True}}, False),
        # An object is no flag.
        (["audio"], {"audio": {"clip": True}}, False),
        # Names of the library are no names of flags.
        (["script_updates"], {"scriptUpdates": True}, False),
    ],
)
def test_flag_rule(flags: list[str], answer: dict[str, Any], met: bool) -> None:
    assert is_met(_needs(*flags), _clock(**answer)) is met


@pytest.mark.parametrize(
    ("platform", "gamepad", "met"),
    [
        ("tc002", True, True),
        ("tc002", False, False),
        ("esp32", True, False),
        ("linux", True, False),
        # The flags count also on an unknown platform.
        ("somethingNew", True, True),
        ("somethingNew", False, False),
    ],
)
def test_platform_and_flags_are_both_needed(
    platform: str, gamepad: bool, met: bool
) -> None:
    requirement = _needs("gamepad", platforms=frozenset({"tc002"}))

    assert is_met(requirement, _clock(platform, gamepad=gamepad)) is met


@pytest.mark.parametrize("platform", ["linux", "esp32"])
def test_flags_do_not_depend_on_a_platform(platform: str) -> None:
    assert is_met(_needs("scriptUpdates"), _clock(platform, scriptUpdates=True))


def test_exception_names_the_feature_and_the_platform() -> None:
    error = unsupported(_needs("gamepad"), _clock("esp32"))

    assert isinstance(error, UnsupportedFeatureError)
    assert (error.feature, error.platform) == ("a feature", "esp32")
