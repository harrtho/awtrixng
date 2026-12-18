"""Tests that both clients refuse long durations for the clocks that cut them."""

import json
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    Layout,
    LayoutBox,
    LayoutRegion,
    Notification,
    PushedApp,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_CAPABILITIES = "/api/v1/capabilities"
_PUSHED = "/api/v1/apps/pushed/weather"
_NOTIFICATIONS = "/api/v1/notifications"
_LIMIT = 2147483647
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_NEWER = {**TC002_CAPABILITIES, "platform": {"id": "somethingNew"}}
# The platforms whose firmware keeps a duration in 32 bits, by its source.
_CUT_PLATFORMS = [ESP32_CAPABILITIES, _ESP32S3, TC002_CAPABILITIES]
_CUT_IDS = ["esp32", "esp32s3", "tc002"]
_OPEN_PLATFORMS = [LINUX_CAPABILITIES, _NEWER]
_OPEN_IDS = ["linux", "unknown"]
_FEATURE = "a duration_ms or lifetime_ms above 2147483647 ms"
_BOX = LayoutBox(x=0, y=0, width=4, height=4)
_LAYOUT = Layout(regions=[LayoutRegion(id="a", box=_BOX, progress=1)])


class _Clock:
    """A handler that answers the capabilities with a fixed answer.

    Everything else succeeds. The paths and the bodies of all requests are kept.
    """

    def __init__(self, capabilities: dict[str, Any] | None = None) -> None:
        self.capabilities = capabilities if capabilities is not None else {}
        self.paths: list[str] = []
        self.bodies: list[Any] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            return httpx.Response(200, json=self.capabilities)
        self.bodies.append(json.loads(request.content))
        return ok_answer()


async def _push(clock: Driver, **fields: Any) -> None:
    if "layout" not in fields:
        fields.setdefault("text", "a")
    await resolve(clock.client.apps.push("weather", PushedApp(**fields)))


async def _push_many(clock: Driver, **fields: Any) -> None:
    if "layout" not in fields:
        fields.setdefault("text", "b")
    apps = [PushedApp(text="a"), PushedApp(**fields)]
    await resolve(clock.client.apps.push_many("weather", apps))


async def _notify(clock: Driver, **fields: Any) -> None:
    if "layout" not in fields:
        fields.setdefault("text", "a")
    await resolve(clock.client.notifications.send(Notification(**fields)))


_Call = Callable[..., Any]

# Each call, a field of a duration that it takes, and the path of its request.
_CALLS: list[tuple[_Call, str, str]] = [
    (_push, "duration_ms", _PUSHED),
    (_push, "lifetime_ms", _PUSHED),
    (_push_many, "duration_ms", _PUSHED),
    (_push_many, "lifetime_ms", _PUSHED),
    (_notify, "duration_ms", _NOTIFICATIONS),
]
_IDS = [
    "push-duration",
    "push-lifetime",
    "push_many-duration",
    "push_many-lifetime",
    "notification-duration",
]

# Each call with a layout and a long duration, and the path of its request.
_LAYOUT_CALLS: list[tuple[_Call, str]] = [
    (_push, _PUSHED),
    (_push_many, _PUSHED),
    (_notify, _NOTIFICATIONS),
]
_LAYOUT_IDS = ["push", "push_many", "notification"]


@pytest.mark.parametrize(("call", "field", "path"), _CALLS, ids=_IDS)
@pytest.mark.parametrize("value", [0, _LIMIT, timedelta(milliseconds=_LIMIT)])
async def test_a_duration_up_to_the_limit_is_sent_without_capabilities(
    connect: Connect, call: _Call, field: str, path: str, value: Any
) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)

    await call(clock, **{field: value})

    assert handler.paths == [path]


@pytest.mark.parametrize("capabilities", _CUT_PLATFORMS, ids=_CUT_IDS)
@pytest.mark.parametrize(("call", "field", "path"), _CALLS, ids=_IDS)
@pytest.mark.parametrize("value", [_LIMIT + 1, timedelta(days=25)], ids=str)
async def test_a_duration_above_the_limit_is_refused_on_the_32_bit_platforms(
    connect: Connect,
    capabilities: dict[str, Any],
    call: _Call,
    field: str,
    path: str,
    value: Any,
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as error:
        await call(clock, **{field: value})

    assert handler.paths == [_CAPABILITIES]
    assert error.value.feature == _FEATURE
    assert error.value.platform == capabilities["platform"]["id"]


@pytest.mark.parametrize("capabilities", _OPEN_PLATFORMS, ids=_OPEN_IDS)
@pytest.mark.parametrize(("call", "field", "path"), _CALLS, ids=_IDS)
async def test_a_duration_above_the_limit_is_sent_to_the_other_platforms(
    connect: Connect, capabilities: dict[str, Any], call: _Call, field: str, path: str
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler)

    await call(clock, **{field: timedelta(days=25)})
    await call(clock, **{field: _LIMIT + 1})

    # The capabilities are read once and kept.
    assert handler.paths == [_CAPABILITIES, path, path]
    wire = "durationMs" if field == "duration_ms" else "lifetimeMs"
    sent = [body[-1] if isinstance(body, list) else body for body in handler.bodies]
    assert [body[wire] for body in sent] == [2160000000, _LIMIT + 1]


async def test_a_long_lifetime_of_the_second_app_of_a_list_is_refused(
    connect: Connect,
) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError):
        await _push_many(clock, lifetime_ms=timedelta(days=25))

    assert handler.paths == [_CAPABILITIES]


@pytest.mark.parametrize(("call", "path"), _LAYOUT_CALLS, ids=_LAYOUT_IDS)
async def test_a_layout_with_a_long_duration_names_layouts_on_esp32(
    connect: Connect, call: _Call, path: str
) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as error:
        await call(clock, layout=_LAYOUT, duration_ms=_LIMIT + 1)

    assert error.value.feature == "layouts"
    assert handler.paths == [_CAPABILITIES]


@pytest.mark.parametrize(("call", "path"), _LAYOUT_CALLS, ids=_LAYOUT_IDS)
async def test_a_layout_with_a_long_duration_names_the_duration_on_tc002(
    connect: Connect, call: _Call, path: str
) -> None:
    handler = _Clock(TC002_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as error:
        await call(clock, layout=_LAYOUT, duration_ms=_LIMIT + 1)

    assert error.value.feature == _FEATURE
    assert error.value.platform == "tc002"
    assert handler.paths == [_CAPABILITIES]


async def test_a_layout_with_a_long_lifetime_is_refused_on_tc002(
    connect: Connect,
) -> None:
    handler = _Clock(TC002_CAPABILITIES)
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as error:
        await _push(clock, layout=_LAYOUT, lifetime_ms=_LIMIT + 1)

    assert error.value.feature == _FEATURE
    assert handler.paths == [_CAPABILITIES]


async def test_cached_capabilities_that_meet_only_layouts_are_read_again(
    connect: Connect,
) -> None:
    handler = _Clock(TC002_CAPABILITIES)
    clock = connect(handler)
    await _push(clock, layout=_LAYOUT)

    with pytest.raises(UnsupportedFeatureError) as error:
        await _push(clock, layout=_LAYOUT, duration_ms=_LIMIT + 1)

    # The cached answer meets layouts but not the duration, so it is read once
    # more, and the second app is not sent.
    assert handler.paths == [_CAPABILITIES, _PUSHED, _CAPABILITIES]
    assert error.value.feature == _FEATURE
    assert str(error.value) == (
        "a duration_ms or lifetime_ms above 2147483647 ms"
        " is not supported on platform tc002"
    )


async def test_cached_capabilities_of_an_esp32_are_read_again_for_linux(
    connect: Connect,
) -> None:
    handler = _Clock(ESP32_CAPABILITIES)
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())
    handler.capabilities = LINUX_CAPABILITIES

    await _push(clock, duration_ms=_LIMIT + 1)

    assert handler.paths == [_CAPABILITIES, _CAPABILITIES, _PUSHED]
    assert handler.bodies == [{"text": "a", "durationMs": _LIMIT + 1}]


@pytest.mark.parametrize("capabilities", _OPEN_PLATFORMS, ids=_OPEN_IDS)
@pytest.mark.parametrize(("call", "path"), _LAYOUT_CALLS, ids=_LAYOUT_IDS)
async def test_a_layout_with_a_long_duration_is_sent_to_the_other_platforms(
    connect: Connect, capabilities: dict[str, Any], call: _Call, path: str
) -> None:
    handler = _Clock(capabilities)
    clock = connect(handler)

    await call(clock, layout=_LAYOUT, duration_ms=_LIMIT + 1)
    await call(clock, layout=_LAYOUT, duration_ms=_LIMIT + 1)

    # Both rules are met by the same capabilities, which are read once.
    assert handler.paths == [_CAPABILITIES, path, path]


@pytest.mark.parametrize(("call", "field", "path"), _CALLS, ids=_IDS)
async def test_a_failure_to_read_the_capabilities_is_raised(
    connect: Connect, call: _Call, field: str, path: str
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == _CAPABILITIES:
            return error_answer(500, "internalError")
        return ok_answer()

    clock = connect(handler)

    with pytest.raises(ApiError) as error:
        await call(clock, **{field: _LIMIT + 1})

    assert error.value.status == 500
    assert paths == [_CAPABILITIES]
