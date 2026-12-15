"""Tests of layouts against awtrix-linux.

Only what was seen on awtrix-linux is asserted, not what a clock does. A layout
is seen on the screen, so each test marks its content with a color that the idle
clock does not draw, and reads the capture of the screen. The captures are
polled coarsely, and the tests count the pixels of a color and never compare a
whole picture. No test sends a sound.

Every test starts a container of its own, which is removed afterwards, as a
layout fills the memory budget of the program and an app stays until it is
deleted. The tests that change the clock carry the comment ``WRITE``, as a
convention of this folder: they change the container of the test only.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    Drawing,
    InvalidValueError,
    Layout,
    LayoutBox,
    LayoutChart,
    LayoutRegion,
    Notification,
    PushedApp,
    Screen,
    TextFragment,
)
from tests.clients import resolve
from tests.images import gif_bytes
from tests.integration.containers import start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_GREEN = Color(0, 170, 85)
_BLUE = Color(0, 85, 170)
_RED = Color(255, 0, 0)
_DEADLINE = 10.0
_STEP = 0.25
_FULL = LayoutBox(x=0, y=0, width=52, height=16)


@pytest.fixture
def url() -> Iterator[str]:
    """Return the address of a container of its own."""
    with start_container("awtrixng-layouts") as started:
        address = started.wait_until_answering()
        check_target(address, allow_remote=False)
        yield address


@pytest.fixture(params=["sync", "async"])
async def clock(request: pytest.FixtureRequest, url: str) -> AsyncIterator[_Clock]:
    """Return a client of the container, once of each kind."""
    if request.param == "sync":
        with AwtrixClient(url) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(url) as async_client:
            yield async_client


def _count(screen: Screen, color: Color) -> int:
    return screen.pixels.count(color.r << 16 | color.g << 8 | color.b)


async def _wait_until(
    clock: _Clock, wanted: Callable[[Screen], bool], what: str
) -> Screen:
    end = time.monotonic() + _DEADLINE
    while True:
        screen = await resolve(clock.display.screen())
        if wanted(screen):
            return screen
        if time.monotonic() > end:
            pytest.fail(f"the screen did not show {what} within {_DEADLINE} s")
        await asyncio.sleep(_STEP)


async def _shows(clock: _Clock, color: Color, at_least: int, what: str) -> Screen:
    return await _wait_until(clock, lambda s: _count(s, color) >= at_least, what)


async def _show(clock: _Clock, name: str) -> None:
    await resolve(clock.apps.show(name, fast=True))


async def _pushed(clock: _Clock) -> list[str]:
    entries = await resolve(clock.apps.list())
    return [entry.name for entry in entries if entry.origin == "pushed"]


def _layout(*regions: LayoutRegion, **settings: Any) -> Layout:
    return Layout(regions=list(regions), **settings)


def _region(id: str, box: LayoutBox = _FULL, **content: Any) -> LayoutRegion:
    return LayoutRegion(id=id, box=box, **content)


def _box(x: int, y: int, width: int, height: int) -> LayoutBox:
    return LayoutBox(x=x, y=y, width=width, height=height)


async def _upload_icon(clock: _Clock, name: str, color: tuple[int, int, int]) -> None:
    await resolve(clock.files.upload(gif_bytes(8, 8, color), "/ICONS", name))


# The capabilities.


async def test_the_capabilities_hold_the_limits_of_layouts(clock: _Clock) -> None:
    capabilities = await resolve(clock.device.capabilities())

    # Observed on awtrix-linux: not read from a clock.
    assert capabilities.layout is True
    assert capabilities.layouts is not None
    assert capabilities.layouts.version == 1
    limits = capabilities.layouts.limits
    assert limits is not None
    assert (limits.regions, limits.scrollers, limits.assets) == (16, 8, 4)
    assert (limits.chart_points, limits.text_bytes) == (128, 8192)
    assert limits.prepared_bytes == 262144


@pytest.fixture
def small_url() -> Iterator[str]:
    """Return the address of a container with a display of 32 by 8 pixels."""
    with start_container(
        "awtrixng-layouts-small", "--width", "32", "--height", "8"
    ) as started:
        address = started.wait_until_answering()
        check_target(address, allow_remote=False)
        yield address


async def test_a_smaller_display_has_no_layouts(small_url: str) -> None:
    # WRITE: pushes an app to the container of this test.
    async with AsyncAwtrixClient(small_url) as clock:
        capabilities = await clock.device.capabilities()
        layout = _layout(_region("a", _box(0, 0, 32, 8), progress=50))

        assert capabilities.display is not None
        assert (capabilities.display.width, capabilities.display.height) == (32, 8)
        assert capabilities.layouts is None
        assert capabilities.layout is False
        with pytest.raises(InvalidValueError) as caught:
            await clock.apps.push("small", PushedApp(layout=layout))

    assert caught.value.status == 422
    assert caught.value.field == "layout"
    assert caught.value.message == "unknown field"


# The content.


async def test_each_kind_of_content_is_shown(clock: _Clock) -> None:
    # WRITE: pushes apps to the container of this test.
    await _upload_icon(clock, "lay61.gif", (255, 0, 0))
    half = _box(0, 0, 26, 16)
    cases: list[tuple[str, Layout, Color, int]] = [
        ("text", _layout(_region("t", text="Hi", color=_GREEN)), _GREEN, 8),
        (
            "fragments",
            _layout(
                _region(
                    "f",
                    text=[TextFragment(text="H", color=_GREEN), TextFragment(text="i")],
                )
            ),
            _GREEN,
            4,
        ),
        ("icon", _layout(_region("i", _box(0, 0, 8, 8), icon="lay61")), _RED, 30),
        (
            "line",
            _layout(
                _region(
                    "c",
                    chart=LayoutChart(values=[1, 5, 2, 8], type="line"),
                    color=_GREEN,
                )
            ),
            _GREEN,
            20,
        ),
        (
            "bar",
            _layout(
                _region(
                    "c",
                    chart=LayoutChart(values=[1, 5, 2, 8], type="bar"),
                    color=_GREEN,
                )
            ),
            _GREEN,
            100,
        ),
        ("progress", _layout(_region("p", progress=50, color=_GREEN)), _GREEN, 100),
        (
            "draw",
            _layout(_region("d", draw=Drawing().rect(0, 0, 6, 6, _GREEN))),
            _GREEN,
            10,
        ),
        (
            "mixed",
            _layout(
                _region("t", half, text="A", color=_BLUE),
                _region("p", _box(26, 0, 26, 8), progress=100, color=_GREEN),
                background_color="#101010",
            ),
            _GREEN,
            100,
        ),
    ]

    for name, layout, color, at_least in cases:
        await resolve(clock.apps.push(f"lay-{name}", PushedApp(layout=layout)))
        await _show(clock, f"lay-{name}")
        await _shows(clock, color, at_least, f"the {name} of a layout")

    assert await _pushed(clock) == [f"lay-{name}" for name, *_ in cases]


async def test_a_notification_with_a_layout_is_shown_and_ends(clock: _Clock) -> None:
    # WRITE: queues a notification in the container of this test.
    layout = _layout(_region("p", progress=100, color=_GREEN))

    await resolve(
        clock.notifications.send(Notification(layout=layout, duration_ms=1500))
    )

    await _shows(clock, _GREEN, 300, "the layout of a notification")
    await _wait_until(
        clock, lambda s: _count(s, _GREEN) < 300, "the end of the notification"
    )


# Updating.


async def test_a_push_in_another_region_order_keeps_the_place_of_the_app(
    clock: _Clock,
) -> None:
    # WRITE: pushes apps to the container of this test.
    first = _region("s", _box(0, 0, 52, 8), text="a long text that scrolls")
    second = _region("p", _box(0, 8, 52, 8), progress=30, color=_GREEN)
    await resolve(clock.apps.push("first", PushedApp(text="a")))
    await resolve(clock.apps.push("layout", PushedApp(layout=_layout(first, second))))
    await resolve(clock.apps.push("last", PushedApp(text="b")))
    assert await _pushed(clock) == ["first", "layout", "last"]

    await resolve(clock.apps.push("layout", PushedApp(layout=_layout(second, first))))

    assert await _pushed(clock) == ["first", "layout", "last"]
    await _show(clock, "layout")
    await _shows(clock, _GREEN, 100, "the progress bar of the layout")


async def test_a_push_without_a_layout_replaces_it_and_a_delete_removes_it(
    clock: _Clock,
) -> None:
    # WRITE: pushes and deletes an app in the container of this test.
    layout = _layout(_region("p", progress=100, color=_GREEN))
    await resolve(clock.apps.push("swap", PushedApp(layout=layout)))
    await _show(clock, "swap")
    await _shows(clock, _GREEN, 300, "the layout")

    await resolve(clock.apps.push("swap", PushedApp(text="Hi", duration_ms=0)))

    await _wait_until(clock, lambda s: _count(s, _GREEN) == 0, "the text instead")
    assert await _pushed(clock) == ["swap"]
    await resolve(clock.apps.push("swap", PushedApp(layout=layout)))
    await _shows(clock, _GREEN, 300, "the layout again")
    await resolve(clock.apps.delete("swap"))
    assert await _pushed(clock) == []


# Refusals.


async def test_a_refusal_of_the_library_sends_nothing(clock: _Clock) -> None:
    same = _region("a", _box(0, 0, 4, 4), progress=1)

    with pytest.raises(ValueError, match="the ids of the regions must differ"):
        _layout(same, same)
    with pytest.raises(ValueError, match="exactly one of"):
        _region("a", _box(0, 0, 4, 4))
    with pytest.raises(ValueError, match="layout cannot be set together"):
        PushedApp(layout=_layout(same), text="x")

    assert await _pushed(clock) == []


_REFUSED: list[tuple[str, dict[str, Any], str, str]] = [
    (
        "outside the display",
        {"box": _box(0, 8, 52, 16), "progress": 5},
        "box",
        "outside the display",
    ),
    (
        "unknown font",
        {"box": _FULL, "text": "x", "font": "no-such-font"},
        "font",
        "unknown font",
    ),
    (
        "unknown icon",
        {"box": _box(0, 0, 8, 8), "icon": "no-such-icon"},
        "icon",
        "unknown or too large",
    ),
    (
        "unknown palette",
        {"box": _FULL, "text": "x", "palette": "no-such"},
        "palette",
        "unknown palette",
    ),
]


@pytest.mark.parametrize(
    ("fields", "name", "message"),
    [pytest.param(f, n, m, id=i) for i, f, n, m in _REFUSED],
)
async def test_a_refusal_of_the_clock_keeps_the_field_and_the_content(
    clock: _Clock, fields: dict[str, Any], name: str, message: str
) -> None:
    # WRITE: pushes apps to the container of this test.
    good = _layout(_region("p", progress=100, color=_GREEN))
    await resolve(clock.apps.push("keep", PushedApp(layout=good)))
    await _show(clock, "keep")
    await _shows(clock, _GREEN, 300, "the layout")

    with pytest.raises(InvalidValueError) as caught:
        await resolve(
            clock.apps.push("keep", PushedApp(layout=_layout(_region("a", **fields))))
        )

    assert caught.value.status == 422
    assert caught.value.code == "validationFailed"
    assert caught.value.field == f"layout.regions.a.{name}"
    assert caught.value.message == message
    assert await _pushed(clock) == ["keep"]
    assert _count(await resolve(clock.display.screen()), _GREEN) >= 300


async def test_the_memory_of_layouts_runs_out_with_a_422(clock: _Clock) -> None:
    # WRITE: pushes many apps to the container of this test.
    heavy = _layout(_region("t", text="w" * 8000))
    pushed = 0

    with pytest.raises(InvalidValueError) as caught:
        for index in range(50):
            await resolve(clock.apps.push(f"mem{index}", PushedApp(layout=heavy)))
            pushed += 1

    # Observed on awtrix-linux: 26 apps of this size were taken.
    assert 10 < pushed < 50
    assert caught.value.status == 422
    assert caught.value.field == "layout"
    assert caught.value.message == "layout memory full"
    # An app without a layout is still taken.
    await resolve(clock.apps.push("small", PushedApp(text="x")))
