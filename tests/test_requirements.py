"""Tests for deciding whether a clock offers what a request needs."""

import json
from datetime import timedelta
from typing import Any

import pytest

from awtrixng import (
    Capabilities,
    Layout,
    LayoutBox,
    LayoutRegion,
    Notification,
    PushedApp,
    UnsupportedFeatureError,
)
from awtrixng._requests.apps import push_app, push_apps
from awtrixng._requests.base import Operation, Requirement, parse_ok
from awtrixng._requests.notifications import send_notification
from awtrixng._requests.requirements import (
    LAYOUTS,
    LONG_DURATIONS,
    duration_requirements,
    is_met,
    unsupported,
)
from awtrixng.models.base import _wire_dump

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


_LIMIT = 2147483647


@pytest.mark.parametrize("field", ["duration_ms", "lifetime_ms"])
@pytest.mark.parametrize("value", [0, 1, _LIMIT, timedelta(milliseconds=_LIMIT)])
def test_a_duration_up_to_the_limit_needs_nothing(field: str, value: Any) -> None:
    body = _wire_dump(PushedApp(text="a", **{field: value}))

    assert duration_requirements(body) == ()


@pytest.mark.parametrize("field", ["duration_ms", "lifetime_ms"])
@pytest.mark.parametrize(
    "value", [_LIMIT + 1, 2**32, 2**63, timedelta(days=25)], ids=str
)
def test_a_duration_above_the_limit_needs_long_durations(
    field: str, value: Any
) -> None:
    body = _wire_dump(PushedApp(text="a", **{field: value}))

    assert duration_requirements(body) == (LONG_DURATIONS,)


def test_a_notification_with_a_long_duration_needs_long_durations() -> None:
    body = _wire_dump(Notification(text="a", duration_ms=_LIMIT + 1))

    assert duration_requirements(body) == (LONG_DURATIONS,)


def test_a_body_without_a_duration_needs_nothing() -> None:
    assert duration_requirements(_wire_dump(PushedApp(text="a"))) == ()
    assert duration_requirements() == ()


@pytest.mark.parametrize(
    "body",
    [None, _LIMIT + 1, "durationMs", [{"durationMs": _LIMIT + 1}]],
    ids=["none", "int", "str", "list"],
)
def test_a_body_that_is_no_dict_needs_nothing(body: object) -> None:
    assert duration_requirements(body) == ()


@pytest.mark.parametrize("value", [str(_LIMIT + 1), float(_LIMIT + 1), None])
def test_a_duration_that_is_no_int_needs_nothing(value: object) -> None:
    assert duration_requirements({"durationMs": value, "lifetimeMs": value}) == ()


@pytest.mark.parametrize("index", [0, 1, 2])
def test_each_body_of_a_list_is_looked_at(index: int) -> None:
    bodies = [_wire_dump(PushedApp(text="a", lifetime_ms=_LIMIT)) for _ in range(3)]
    bodies[index]["lifetimeMs"] = _LIMIT + 1

    assert duration_requirements(*bodies) == (LONG_DURATIONS,)


@pytest.mark.parametrize(
    ("platform", "met"),
    [
        ("esp32", False),
        ("esp32s3", False),
        ("tc002", False),
        ("linux", True),
        # A platform that the library does not know is not excluded.
        ("somethingNew", True),
    ],
)
def test_long_durations_are_refused_on_the_platforms_with_a_32_bit_long(
    platform: str, met: bool
) -> None:
    assert is_met(LONG_DURATIONS, _clock(platform)) is met


def test_an_operation_lists_its_requirements_in_order() -> None:
    first = _needs(platforms=frozenset({"tc002"}))
    second = _needs("gamepad")

    def operation(**options: Any) -> Operation[None]:
        return Operation(method="GET", path="/a", parse=parse_ok, **options)

    assert operation().requirements == ()
    assert operation(requires=first).requirements == (first,)
    assert operation(also_requires=(second,)).requirements == (second,)
    both = operation(requires=first, also_requires=(second, first))
    assert both.requirements == (first, second, first)


_BOX = LayoutBox(x=0, y=0, width=4, height=4)
_LAYOUT = Layout(regions=[LayoutRegion(id="a", box=_BOX, progress=1)])


# The two rules differ for tc002, so neither may hide the other.
@pytest.mark.parametrize(
    "operation",
    [
        lambda: push_app("a", PushedApp(layout=_LAYOUT, lifetime_ms=_LIMIT + 1)),
        lambda: push_apps(
            "a", [PushedApp(text="a"), PushedApp(layout=_LAYOUT, duration_ms=2**31)]
        ),
        lambda: send_notification(Notification(layout=_LAYOUT, duration_ms=2**31)),
    ],
    ids=["push_app", "push_apps", "send_notification"],
)
def test_a_layout_and_a_long_duration_need_both_rules_in_order(
    operation: Any,
) -> None:
    assert operation().requirements == (LAYOUTS, LONG_DURATIONS)


@pytest.mark.parametrize(
    "operation",
    [
        lambda: push_app("a", PushedApp(text="a", duration_ms=_LIMIT)),
        lambda: push_apps("a", [PushedApp(text="a", lifetime_ms=_LIMIT)]),
        lambda: send_notification(Notification(text="a", duration_ms=_LIMIT)),
    ],
    ids=["push_app", "push_apps", "send_notification"],
)
def test_a_duration_at_the_limit_needs_no_rule(operation: Any) -> None:
    assert operation().requirements == ()
