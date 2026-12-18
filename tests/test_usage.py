"""Tests that the code checked by mypy also does what it says."""

import itertools
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from awtrixng import (
    UNSET,
    AsyncAwtrixClient,
    AwtrixClient,
    Color,
    ColorValue,
    DisplayState,
    Notification,
    PlacedIcon,
    SettingsUpdate,
    Unset,
    WeekdayBarUpdate,
)
from awtrixng.models.base import _wire_dump
from tests.answers import (
    APP_LIST,
    AUDIO_STATE,
    DISPLAY_STATE,
    ESP32_STATE,
    IDLE_AUDIO_STATE,
    LINUX_CAPABILITIES,
    PLAIN_DISPLAY_STATE,
    SETTINGS_LINUX,
    SETTINGS_T,
    screen_answer,
)
from tests.clients import ok_answer
from tests.images import gif_bytes
from tests.png import decode_rgb_png
from tests.typing import usage

_RED = "#FF0000"
_HSV_RED = ["HSV", 0, 100, 100]
# The method, path and body of each request.
_Sent = list[tuple[str, str, bytes]]

_INDICATORS_SET: _Sent = [
    ("PUT", "/api/v1/indicators/1", b'{"color":"#FF0000","blinkMs":500}'),
    ("PUT", "/api/v1/indicators/2", b'{"color":["HSV",120,100,100],"fadeMs":1000}'),
    ("PUT", "/api/v1/indicators/3", b'{"color":"#0000FF","blinkMs":0,"fadeMs":900}'),
    ("PUT", "/api/v1/indicators/3", b'{"color":null}'),
]
_INDICATORS_CLEARED: _Sent = [
    ("DELETE", f"/api/v1/indicators/{indicator}", b"") for indicator in (1, 2, 3)
]
# The color of the first indicator in the state is copied to the second one.
_INDICATOR_COLOR_COPIED: _Sent = [
    ("GET", "/api/v1/device", b""),
    ("PUT", "/api/v1/indicators/2", b'{"color":"#10A0F0"}'),
]
_DOORBELL: _Sent = [
    (
        "POST",
        "/api/v1/notifications",
        (
            b'{"text":"Doorbell","textColor":"#FF0000","icon":"1234",'
            b'"name":"doorbell","hold":true,'
            b'"sound":{"rtttl":"d:d=4,o=5,b=120:c,e,g"}}'
        ),
    ),
    ("DELETE", "/api/v1/notifications/doorbell", b""),
]
_NOTIFICATIONS_DISMISSED: _Sent = [
    ("DELETE", "/api/v1/notifications/active", b""),
    ("DELETE", "/api/v1/notifications/active", b""),
]
_WEATHER_PUSHED: _Sent = [
    (
        "PUT",
        "/api/v1/apps/pushed/weather",
        (
            b'{"text":"21 C","textColor":"#00FF00","icon":"1234",'
            b'"lifetimeMs":300000,"lifetimeExpiry":"mark"}'
        ),
    ),
    ("PUT", "/api/v1/apps/pushed/clouds", b'{"text":"Cloudy","lifetimeMs":60000}'),
    ("DELETE", "/api/v1/apps/weather", b""),
]
_APPS_SWITCHED: _Sent = [
    ("PUT", "/api/v1/apps/active", b'{"name":"weather","fast":false}'),
    ("PUT", "/api/v1/apps/active", b'{"name":"weather","fast":true}'),
    ("PUT", "/api/v1/apps/active", b'{"name":"Time","fast":true}'),
    ("POST", "/api/v1/apps/next", b""),
    ("POST", "/api/v1/apps/previous", b""),
]


def _patch(body: bytes) -> tuple[str, str, bytes]:
    return ("PATCH", "/api/v1/display", body)


_DISPLAY_SWITCHED: _Sent = [
    ("GET", "/api/v1/display", b""),
    _patch(b'{"power":true}'),
]
_OVERLAYS_SET: _Sent = [
    _patch(b'{"overlay":"storm"}'),
    _patch(b'{"overlay":"frost","overlaySettings":{"speed":2.0,"blend":false}}'),
    _patch(b'{"overlaySettings":{"speed":1.5}}'),
    _patch(b'{"overlay":null}'),
    _patch(b'{"overlay":"","overlaySettings":{"palette":null}}'),
]
_PALETTES_SET: _Sent = [
    _patch(b'{"overlaySettings":{"palette":' + palette + b"}}")
    for palette in (
        b'"Ocean"',
        b'["#102030","#405060"]',
        b'["#010203","#040506"]',
        b'["#102030","#405060"]',
        b'[["HSV",10,20,30],"#010203","#040506"]',
        b'[{"color":"#102030","pos":0}]',
        b'[{"color":"#102030","pos":0}]',
        b'[{"color":"#102030","pos":0},{"color":["HSV",1,2,3],"pos":100}]',
    )
]
# A state that was read, and what restoring its overlay sends.
_OVERLAYS_RESTORED: list[tuple[dict[str, Any], bytes]] = [
    (
        DISPLAY_STATE,
        (
            b'{"overlay":"thunder","overlaySettings":{"speed":1.75,'
            b'"palette":["#0A5C36","#C8A21E","#5B1E8F"],"blend":false}}'
        ),
    ),
    (
        PLAIN_DISPLAY_STATE,
        b'{"overlay":null,"overlaySettings":{"speed":1.0,"palette":null,"blend":true}}',
    ),
]
# A value for each argument of set_overlay and what is sent for it.
_OVERLAY_ARGUMENTS: dict[str, tuple[object, str]] = {
    "overlay": ("snow", '"snow"'),
    "speed": (3, "3.0"),
    "palette": (["#abc"], '["#AABBCC"]'),
    "blend": (False, "false"),
}
# Every choice of the arguments that are given, apart from none.
_CHOICES = [
    names
    for count in range(1, len(_OVERLAY_ARGUMENTS) + 1)
    for names in itertools.combinations(_OVERLAY_ARGUMENTS, count)
]
# Arguments that are None, and what is sent for them.
_NONE_ARGUMENTS: list[tuple[dict[str, Any], bytes]] = [
    ({"overlay": None}, b'{"overlay":null}'),
    ({"palette": None}, b'{"overlaySettings":{"palette":null}}'),
    (
        {"overlay": None, "palette": None},
        b'{"overlay":null,"overlaySettings":{"palette":null}}',
    ),
]


def _put_moodlight(body: bytes) -> tuple[str, str, bytes]:
    return ("PUT", "/api/v1/display/moodlight", body)


_MOODLIGHT_CLEARED = ("DELETE", "/api/v1/display/moodlight", b"")
_MOODLIGHTS_SET: _Sent = [
    _put_moodlight(b'{"color":"#2468AC"}'),
    _put_moodlight(b'{"color":"#A05010","brightness":70}'),
    _put_moodlight(b'{"color":["HSV",200,80,100]}'),
    _put_moodlight(b'{"color":"#10C040","brightness":0}'),
    _put_moodlight(b'{"color":"#123456"}'),
    _put_moodlight(b'{"kelvin":3500}'),
    _put_moodlight(b'{"kelvin":5200,"brightness":15}'),
    _put_moodlight(b'{"brightness":70}'),
    _MOODLIGHT_CLEARED,
]
# Forwarded arguments of set_moodlight, and the body that they send.
_MOODLIGHT_ARGUMENTS: list[tuple[dict[str, Any], bytes]] = [
    ({"color": "#abc"}, b'{"color":"#AABBCC"}'),
    ({"kelvin": 6100}, b'{"kelvin":6100}'),
    ({"brightness": 0}, b'{"brightness":0}'),
    ({"color": 0, "brightness": 15}, b'{"color":"#000000","brightness":15}'),
    ({"kelvin": 6100, "brightness": 15}, b'{"kelvin":6100,"brightness":15}'),
]
# A state that was read, and what restoring its mood light sends.
_MOODLIGHTS_RESTORED: list[tuple[dict[str, Any], tuple[str, str, bytes]]] = [
    (DISPLAY_STATE, _put_moodlight(b'{"color":"#1E90C8","brightness":45}')),
    (PLAIN_DISPLAY_STATE, _MOODLIGHT_CLEARED),
]
_BLINKING: list[tuple[ColorValue | Unset | None, bytes]] = [
    (UNSET, b'{"blinkMs":500}'),
    (None, b'{"color":null,"blinkMs":500}'),
    ("#F00", b'{"color":"#FF0000","blinkMs":500}'),
]


class _RecordingClock:
    """A handler that notes what is sent and answers with a state or success."""

    def __init__(self, state: dict[str, Any] = ESP32_STATE) -> None:
        self.state = state
        self.sent: _Sent = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((request.method, request.url.path, request.read()))
        if request.method == "GET":
            return httpx.Response(200, json=self.state)
        return ok_answer()


def _answer_device_reads(request: httpx.Request) -> httpx.Response:
    answers = {
        "/api/v1/device": ESP32_STATE,
        "/api/v1/version": {"version": "1.3.0"},
    }
    return httpx.Response(200, json=answers[request.url.path])


def test_client_can_be_opened() -> None:
    usage.open_clock()


def test_client_takes_all_options() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200))

    usage.open_clock_with_all_options(transport)


async def test_async_client_can_be_opened() -> None:
    await usage.open_async_clock()


async def test_async_client_takes_all_options() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200))

    await usage.open_async_clock_with_all_options(transport)


def test_current_app_is_read() -> None:
    transport = httpx.MockTransport(_answer_device_reads)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        assert usage.current_app(clock) == "Date"


async def test_current_app_is_read_with_the_async_client() -> None:
    transport = httpx.MockTransport(_answer_device_reads)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        assert await usage.current_app_of_async_clock(clock) == "Date"


@pytest.mark.parametrize(
    ("function", "sent"),
    [
        (usage.set_indicators, _INDICATORS_SET),
        (usage.clear_indicators, _INDICATORS_CLEARED),
        (usage.copy_indicator_color, _INDICATOR_COLOR_COPIED),
    ],
)
def test_indicators_are_used(
    function: Callable[[AwtrixClient], None], sent: _Sent
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        function(clock)

    assert handler.sent == sent


@pytest.mark.parametrize(
    ("function", "sent"),
    [
        (usage.set_indicators_of_async_clock, _INDICATORS_SET),
        (usage.clear_indicators_of_async_clock, _INDICATORS_CLEARED),
        (usage.copy_indicator_color_of_async_clock, _INDICATOR_COLOR_COPIED),
    ],
)
async def test_indicators_are_used_with_the_async_client(
    function: Callable[[AsyncAwtrixClient], Awaitable[None]], sent: _Sent
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await function(clock)

    assert handler.sent == sent


@pytest.mark.parametrize(
    ("function", "sent"),
    [
        (usage.send_doorbell, _DOORBELL),
        (usage.dismiss_notifications, _NOTIFICATIONS_DISMISSED),
    ],
)
def test_notifications_are_used(
    function: Callable[[AwtrixClient], None], sent: _Sent
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        function(clock)

    assert handler.sent == sent


@pytest.mark.parametrize(
    ("function", "sent"),
    [
        (usage.send_doorbell_to_async_clock, _DOORBELL),
        (usage.dismiss_notifications_of_async_clock, _NOTIFICATIONS_DISMISSED),
    ],
)
async def test_notifications_are_used_with_the_async_client(
    function: Callable[[AsyncAwtrixClient], Awaitable[None]], sent: _Sent
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await function(clock)

    assert handler.sent == sent


def test_apps_are_used() -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.push_weather(clock)

    assert handler.sent == _WEATHER_PUSHED


async def test_apps_are_used_with_the_async_client() -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.push_weather_to_async_clock(clock)

    assert handler.sent == _WEATHER_PUSHED


def test_apps_are_switched() -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.switch_apps(clock)

    assert handler.sent == _APPS_SWITCHED


async def test_apps_are_switched_with_the_async_client() -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.switch_apps_of_async_clock(clock)

    assert handler.sent == _APPS_SWITCHED


def test_apps_are_listed() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=APP_LIST)

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(answer)) as clock:
        names = usage.list_apps(clock)

    assert names == [entry["name"] for entry in APP_LIST if entry.get("present")]


async def test_apps_are_listed_with_the_async_client() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=APP_LIST)

    transport = httpx.MockTransport(answer)
    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        names = await usage.list_apps_of_async_clock(clock)

    assert names == [entry["name"] for entry in APP_LIST if entry.get("present")]


def test_app_of_the_example_is_sent() -> None:
    assert _wire_dump(usage.weather_app()) == {
        "text": "21 C",
        "icon": "1234",
        "textColor": "#00FF00",
        "lifetimeMs": 300_000,
        "lifetimeExpiry": "mark",
    }


@pytest.mark.parametrize(("color", "body"), _BLINKING)
def test_forwarded_indicator_color_is_sent(
    color: ColorValue | Unset | None, body: bytes
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.blink(clock, color)

    assert handler.sent == [("PUT", "/api/v1/indicators/1", body)]


@pytest.mark.parametrize(("color", "body"), _BLINKING)
async def test_forwarded_indicator_color_is_sent_with_the_async_client(
    color: ColorValue | Unset | None, body: bytes
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.blink_on_async_clock(clock, color)

    assert handler.sent == [("PUT", "/api/v1/indicators/1", body)]


def test_notification_of_the_example_is_sent() -> None:
    assert _wire_dump(usage.doorbell()) == {
        "text": "Doorbell",
        "icon": "1234",
        "textColor": _RED,
        "name": "doorbell",
        "hold": True,
    }


def test_color_arguments_are_sent() -> None:
    sent = [_wire_dump(item)["textColor"] for item in usage.colors_as_arguments()]

    assert sent == [_RED] * 10 + [_HSV_RED] * 3 + ["palette"]


def test_colors_in_a_list_are_sent() -> None:
    assert _wire_dump(usage.colors_in_a_list()) == {
        "palette": [_RED, _RED, _RED, _HSV_RED, _RED, _RED, _HSV_RED]
    }


def test_assigned_color_is_sent() -> None:
    assert _wire_dump(usage.colors_by_assignment()) == {"textColor": _RED}


@pytest.mark.parametrize("notification", usage.durations())
def test_duration_is_sent(notification: Notification) -> None:
    assert _wire_dump(notification) == {"durationMs": 10_000}


@pytest.mark.parametrize("login", usage.logins())
def test_secret_is_sent(login: usage.Login) -> None:
    assert _wire_dump(login, reveal_secrets=True) == {"password": "secret"}


def test_response_color_is_read_and_reused() -> None:
    state = usage.State.model_validate({"textColor": "#FF0000"})

    assert usage.read_color(state) == _RED
    assert _wire_dump(usage.reuse_color(state)) == {"textColor": _RED}


def test_response_color_list_is_reused() -> None:
    state = usage.State.model_validate(
        {"textColor": 0, "paletteColors": ["#F00", 0xFF0000]}
    )

    assert _wire_dump(usage.reuse_color_list(state)) == {"palette": [_RED, _RED]}


def test_missing_response_color_list_stays_unset() -> None:
    state = usage.State.model_validate({"textColor": 0})

    assert _wire_dump(usage.reuse_color_list(state)) == {}


def test_names_are_sent() -> None:
    assert _wire_dump(usage.names("clock")) == {
        "app": "clock",
        "melody": "doorbell",
        "mp3": "chime",
    }


def test_name_can_be_checked_on_its_own() -> None:
    assert usage.checked_app_name("clock") == "clock"
    with pytest.raises(ValidationError):
        usage.checked_app_name("a b")


def _overlay_body(names: tuple[str, ...]) -> bytes:
    """Return the body of set_overlay for the arguments of these names."""
    parts = [f'"{name}":{_OVERLAY_ARGUMENTS[name][1]}' for name in names]
    body = [part for part in parts if part.startswith('"overlay":')]
    settings = [part for part in parts if part not in body]
    if settings:
        body.append('"overlaySettings":{' + ",".join(settings) + "}")
    return ("{" + ",".join(body) + "}").encode()


def _chosen(names: tuple[str, ...]) -> dict[str, Any]:
    return {name: _OVERLAY_ARGUMENTS[name][0] for name in names}


@pytest.mark.parametrize(
    ("answer", "station"), [(AUDIO_STATE, "Example One"), (IDLE_AUDIO_STATE, None)]
)
def test_the_audio_state_is_used(answer: dict[str, Any], station: str | None) -> None:
    handler = _RecordingClock(answer)

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        found = usage.read_the_audio_state(clock)

    assert found == station
    assert handler.sent == [("GET", "/api/v1/audio", b"")]


@pytest.mark.parametrize(
    ("answer", "station"), [(AUDIO_STATE, "Example One"), (IDLE_AUDIO_STATE, None)]
)
async def test_the_audio_state_is_used_with_the_async_client(
    answer: dict[str, Any], station: str | None
) -> None:
    handler = _RecordingClock(answer)
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        found = await usage.read_the_audio_state_of_async_clock(clock)

    assert found == station
    assert handler.sent == [("GET", "/api/v1/audio", b"")]


@pytest.mark.parametrize(
    ("answer", "names"),
    [(AUDIO_STATE, ["Example One", "Example Two"]), (IDLE_AUDIO_STATE, [])],
)
def test_the_names_of_the_stations_are_listed(
    answer: dict[str, Any], names: list[str]
) -> None:
    handler = _RecordingClock(answer)

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        assert usage.list_the_names_of_the_stations(clock) == names


_STATIONS_ANSWER = {
    "stations": [{"name": "Example One", "url": "http://one.example.invalid/stream"}]
}


class _StationsClock:
    """A handler that notes what is sent and answers like a clock with a radio."""

    def __init__(self) -> None:
        self.sent: _Sent = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((request.method, request.url.path, request.read()))
        if request.url.path == "/api/v1/capabilities":
            return httpx.Response(200, json=LINUX_CAPABILITIES)
        if request.method == "GET":
            return httpx.Response(200, json=_STATIONS_ANSWER)
        return ok_answer()


_STATIONS_READ: _Sent = [
    ("GET", "/api/v1/capabilities", b""),
    ("GET", "/api/v1/audio/stations", b""),
]
_STATION_ADDED: _Sent = [
    *_STATIONS_READ,
    (
        "PUT",
        "/api/v1/audio/stations",
        (
            b'{"stations":[{"name":"Example One",'
            b'"url":"http://one.example.invalid/stream"},'
            b'{"name":"Example","url":"http://radio.example.invalid/"}]}'
        ),
    ),
    (
        "PUT",
        "/api/v1/audio/stations",
        b'{"stations":[{"name":"One","url":"http://one.invalid/"}]}',
    ),
]


def test_the_stations_are_used() -> None:
    handler = _StationsClock()

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        assert [s.name for s in usage.read_the_stations(clock)] == ["Example One"]
        handler.sent.clear()
        usage.add_a_station(clock)

    # The capabilities were read by the first call and are cached.
    assert handler.sent == _STATION_ADDED[1:]


async def test_the_stations_are_used_with_the_async_client() -> None:
    handler = _StationsClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        stations = await usage.read_the_stations_of_async_clock(clock)
        await usage.clear_the_stations_of_async_clock(clock)

    assert [s.name for s in stations] == ["Example One"]
    assert handler.sent[2:] == [
        ("PUT", "/api/v1/audio/stations", b'{"stations":[]}'),
        ("GET", "/api/v1/audio/stations", b""),
        (
            "PUT",
            "/api/v1/audio/stations",
            (
                b'{"stations":[{"name":"Example One",'
                b'"url":"http://one.example.invalid/stream"}]}'
            ),
        ),
    ]


@pytest.mark.parametrize(
    "call",
    [usage.replace_the_stations_with_a_text, usage.replace_the_stations_with_a_dict],
)
def test_stations_that_mypy_refuses_are_refused_at_runtime(
    call: Callable[[AwtrixClient], None],
) -> None:
    handler = _StationsClock()

    transport = httpx.MockTransport(handler)
    with (
        AwtrixClient("clock.invalid", transport=transport) as clock,
        pytest.raises(ValueError, match="stations"),
    ):
        call(clock)

    assert handler.sent == []


_MELODIES = "/api/v1/audio/melodies"
_MELODIES_ANSWER = {
    "melodies": [
        {"name": "doorbell", "rtttl": "doorbell:d=4,o=5,b=100:e,c", "bytes": 26},
        {"name": "chime", "bytes": 12},
    ],
    "usedBytes": 41216,
    "totalBytes": 1048576,
}


class _MelodiesClock:
    """A handler that notes what is sent and answers like a clock with melodies."""

    def __init__(self) -> None:
        self.sent: _Sent = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((request.method, request.url.path, request.read()))
        if request.method == "GET":
            return httpx.Response(200, json=_MELODIES_ANSWER)
        return httpx.Response(
            201 if request.method == "PUT" else 200, json={"ok": True}
        )


_MELODY_SAVED_AND_DELETED: _Sent = [
    ("PUT", f"{_MELODIES}/doorbell", b'{"rtttl":"d=4,o=5,b=100:e,c"}'),
    ("DELETE", f"{_MELODIES}/doorbell", b""),
]


def test_the_melodies_are_used() -> None:
    handler = _MelodiesClock()

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        names = usage.list_the_melodies(clock)
        created = usage.save_and_delete_a_melody(clock)

    assert names == ["doorbell", "chime"]
    assert created is True
    assert handler.sent == [("GET", _MELODIES, b""), *_MELODY_SAVED_AND_DELETED]


async def test_the_melodies_are_used_with_the_async_client() -> None:
    handler = _MelodiesClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        size = await usage.list_the_melodies_of_async_clock(clock)
        created = await usage.save_and_delete_a_melody_of_async_clock(clock)

    assert size == 26
    assert created is True
    assert handler.sent == [("GET", _MELODIES, b""), *_MELODY_SAVED_AND_DELETED]


@pytest.mark.parametrize(
    "call",
    [
        usage.save_a_melody_with_a_number_as_its_name,
        usage.save_a_melody_with_a_list_as_its_text,
        usage.delete_a_melody_without_a_name,
    ],
)
def test_melodies_that_mypy_refuses_are_refused_at_runtime(
    call: Callable[[AwtrixClient], None],
) -> None:
    handler = _MelodiesClock()

    transport = httpx.MockTransport(handler)
    with (
        AwtrixClient("clock.invalid", transport=transport) as clock,
        pytest.raises(ValueError),
    ):
        call(clock)

    assert handler.sent == []


_MP3 = "/api/v1/audio/mp3"
_MP3_ANSWER = {
    "files": [{"name": "ding.mp3", "size": 417}, {"size": 3}],
    "scripts": [],
    "usedBytes": 16,
    "totalBytes": 8388608,
}


class _Mp3Clock:
    """A handler that notes what is sent and answers like a clock with MP3 files."""

    def __init__(self) -> None:
        self.sent: _Sent = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((request.method, request.url.path, request.read()))
        if request.method == "GET":
            return httpx.Response(200, json=_MP3_ANSWER)
        return ok_answer()


def _without_uploads(sent: _Sent) -> list[tuple[str, str]]:
    # A multipart body holds a random boundary, so only method and path are kept.
    return [(method, path) for method, path, _ in sent]


_MP3_CHANGES: list[tuple[str, str]] = [
    ("POST", _MP3),
    ("POST", _MP3),
    ("POST", _MP3),
    ("POST", _MP3),
    ("POST", _MP3),
    ("POST", f"{_MP3}/rename"),
    ("DELETE", f"{_MP3}/bell"),
]


def test_the_mp3_files_are_used(tmp_path: Path) -> None:
    (tmp_path / "ding.mp3").write_bytes(b"\xff\xfb\x90\x00")
    handler = _Mp3Clock()

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        names = usage.list_the_mp3_files(clock)
        usage.upload_rename_and_delete_an_mp3_file(clock, tmp_path)

    assert names == ["ding.mp3"]
    assert _without_uploads(handler.sent) == [("GET", _MP3), *_MP3_CHANGES]
    assert handler.sent[-2][2] == b'{"from":"ding","to":"bell"}'


async def test_the_mp3_files_are_used_with_the_async_client(tmp_path: Path) -> None:
    (tmp_path / "ding.mp3").write_bytes(b"\xff\xfb\x90\x00")
    handler = _Mp3Clock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        total = await usage.list_the_mp3_files_of_async_clock(clock)
        await usage.upload_rename_and_delete_an_mp3_file_of_async_clock(clock, tmp_path)

    assert total == 8388608
    assert _without_uploads(handler.sent) == [
        ("GET", _MP3),
        ("POST", _MP3),
        ("POST", _MP3),
        ("POST", f"{_MP3}/rename"),
        ("DELETE", f"{_MP3}/bell"),
    ]


@pytest.mark.parametrize(
    "call",
    [
        usage.upload_an_mp3_file_from_a_number,
        usage.delete_an_mp3_file_with_a_number_as_its_name,
    ],
)
def test_mp3_calls_that_mypy_refuses_are_refused_at_runtime(
    call: Callable[[AwtrixClient], None],
) -> None:
    handler = _Mp3Clock()

    transport = httpx.MockTransport(handler)
    with (
        AwtrixClient("clock.invalid", transport=transport) as clock,
        pytest.raises(ValueError),
    ):
        call(clock)

    assert handler.sent == []


_FILES = "/api/v1/files"
_FILES_ANSWER = {
    "files": [{"name": "tune.txt", "size": 30}, {"size": 3}],
    "usedBytes": 16,
    "totalBytes": 8388608,
}


class _FilesClock:
    """A handler that notes what is sent and answers like a clock with files."""

    def __init__(self) -> None:
        self.sent: _Sent = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.sent.append(
            (request.method, request.url.raw_path.decode(), request.read())
        )
        if request.method == "GET":
            return httpx.Response(200, json=_FILES_ANSWER)
        return ok_answer()


def _without_bodies(sent: _Sent) -> list[tuple[str, str]]:
    # A multipart body holds a random boundary, so only method and path are kept.
    return [(method, path) for method, path, _ in sent]


_FILE_CHANGES: list[tuple[str, str]] = [
    ("POST", f"{_FILES}?dir=%2FICONS"),
    ("POST", f"{_FILES}?dir=%2FPALETTES"),
    ("POST", f"{_FILES}?dir=%2FICONS"),
    ("POST", f"{_FILES}?dir=%2FICONS"),
    ("POST", f"{_FILES}?dir=%2FMP3"),
    ("DELETE", f"{_FILES}?path=%2FICONS%2Fa.gif"),
]


def test_the_files_are_used(tmp_path: Path) -> None:
    (tmp_path / "a.gif").write_bytes(b"GIF89a")
    handler = _FilesClock()

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        names = usage.list_the_files(clock)
        usage.upload_and_delete_files(clock, tmp_path)

    assert names == ["tune.txt"]
    assert _without_bodies(handler.sent) == [
        ("GET", f"{_FILES}?dir=%2FMELODIES"),
        ("GET", f"{_FILES}?dir=%2FICONS"),
        *_FILE_CHANGES,
    ]
    assert handler.sent[-1][2] == b""


async def test_the_files_are_used_with_the_async_client(tmp_path: Path) -> None:
    (tmp_path / "a.gif").write_bytes(b"GIF89a")
    handler = _FilesClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        total = await usage.list_the_files_of_async_clock(clock)
        await usage.upload_and_delete_files_of_async_clock(clock, tmp_path)

    assert total == 8388608
    assert _without_bodies(handler.sent) == [
        ("GET", f"{_FILES}?dir=%2FICONS"),
        ("POST", f"{_FILES}?dir=%2FICONS"),
        ("POST", f"{_FILES}?dir=%2FICONS"),
        ("DELETE", f"{_FILES}?path=%2FICONS%2Fa.gif"),
    ]


@pytest.mark.parametrize(
    "call",
    [
        usage.upload_a_file_from_a_number,
        usage.delete_a_file_with_a_number_as_its_path,
    ],
)
def test_file_calls_that_mypy_refuses_are_refused_at_runtime(
    call: Callable[[AwtrixClient], None],
) -> None:
    handler = _FilesClock()

    transport = httpx.MockTransport(handler)
    with (
        AwtrixClient("clock.invalid", transport=transport) as clock,
        pytest.raises(ValueError),
    ):
        call(clock)

    assert handler.sent == []


_PLAY = "/api/v1/audio/play"
_STOP = "/api/v1/audio/stop"


def test_sounds_are_played_and_stopped() -> None:
    handler = _RecordingClock({})

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        usage.play_sounds(clock)
        usage.stop_sounds(clock)

    assert handler.sent == [
        ("POST", _PLAY, b'"ding"'),
        ("POST", _PLAY, b'{"rtttl":"d:d=4,o=5,b=120:c,e,g","loop":true}'),
        ("POST", _PLAY, b'{"station":"Example"}'),
        ("POST", _PLAY, b'["ding",{"track":1}]'),
        ("POST", _PLAY, b'["ding",{"speech":"hello"}]'),
        ("POST", _PLAY, b'["ding"]'),
        ("POST", _STOP, b"{}"),
        ("POST", _STOP, b"{}"),
        ("POST", _STOP, b'{"group":"alert"}'),
        ("POST", _STOP, b'{"group":"radio"}'),
    ]


async def test_sounds_are_played_and_stopped_with_the_async_client() -> None:
    handler = _RecordingClock({})
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.play_sounds_on_async_clock(clock)
        await usage.stop_sounds_on_async_clock(clock)

    assert handler.sent == [
        ("POST", _PLAY, b'"ding"'),
        ("POST", _PLAY, b'[{"file":"ding"},"chime"]'),
        ("POST", _STOP, b"{}"),
        ("POST", _STOP, b'{"group":"app"}'),
    ]


@pytest.mark.parametrize(
    "call",
    [
        usage.play_nothing,
        usage.play_a_number,
        usage.stop_a_group_that_is_unknown,
        usage.stop_with_a_bool,
    ],
)
def test_audio_arguments_that_mypy_refuses_are_refused_at_runtime(
    call: Callable[[AwtrixClient], None],
) -> None:
    handler = _RecordingClock({})

    transport = httpx.MockTransport(handler)
    with (
        AwtrixClient("clock.invalid", transport=transport) as clock,
        pytest.raises(ValueError),
    ):
        call(clock)

    assert handler.sent == []


@pytest.mark.parametrize(
    ("function", "sent"),
    [
        (usage.switch_display, _DISPLAY_SWITCHED),
        (usage.set_overlays, _OVERLAYS_SET),
        (usage.set_palettes, _PALETTES_SET),
        (usage.set_moodlights, _MOODLIGHTS_SET),
    ],
)
def test_display_is_used(function: Callable[[AwtrixClient], None], sent: _Sent) -> None:
    # This display is off, so switching it only turns it on.
    handler = _RecordingClock(DISPLAY_STATE)
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        function(clock)

    assert handler.sent == sent


@pytest.mark.parametrize(
    ("function", "sent"),
    [
        (usage.switch_display_of_async_clock, _DISPLAY_SWITCHED),
        (usage.set_overlays_of_async_clock, _OVERLAYS_SET),
        (usage.set_palettes_of_async_clock, _PALETTES_SET),
        (usage.set_moodlights_of_async_clock, _MOODLIGHTS_SET),
    ],
)
async def test_display_is_used_with_the_async_client(
    function: Callable[[AsyncAwtrixClient], Awaitable[None]], sent: _Sent
) -> None:
    handler = _RecordingClock(DISPLAY_STATE)
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await function(clock)

    assert handler.sent == sent


def test_display_that_is_on_is_switched_off_and_on() -> None:
    handler = _RecordingClock(PLAIN_DISPLAY_STATE)
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.switch_display(clock)

    assert handler.sent == [
        ("GET", "/api/v1/display", b""),
        _patch(b'{"power":false}'),
        _patch(b'{"power":true}'),
    ]


@pytest.mark.parametrize(("state", "body"), _OVERLAYS_RESTORED)
def test_read_overlay_is_passed_back(state: dict[str, Any], body: bytes) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.restore_overlay(clock, DisplayState.model_validate(state))

    assert handler.sent == [_patch(body)]


@pytest.mark.parametrize(("state", "body"), _OVERLAYS_RESTORED)
async def test_read_overlay_is_passed_back_with_the_async_client(
    state: dict[str, Any], body: bytes
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.restore_overlay_of_async_clock(
            clock, DisplayState.model_validate(state)
        )

    assert handler.sent == [_patch(body)]


def test_state_without_settings_restores_nothing() -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.restore_overlay(clock, DisplayState(power=True))

    assert handler.sent == []


@pytest.mark.parametrize(
    ("arguments", "body"),
    [(_chosen(names), _overlay_body(names)) for names in _CHOICES] + _NONE_ARGUMENTS,
)
def test_forwarded_overlay_arguments_are_sent(
    arguments: dict[str, Any], body: bytes
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.change_overlay(clock, **arguments)

    assert handler.sent == [_patch(body)]


@pytest.mark.parametrize(
    ("arguments", "body"),
    [(_chosen(names), _overlay_body(names)) for names in _CHOICES] + _NONE_ARGUMENTS,
)
async def test_forwarded_overlay_arguments_are_sent_with_the_async_client(
    arguments: dict[str, Any], body: bytes
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.change_overlay_of_async_clock(clock, **arguments)

    assert handler.sent == [_patch(body)]


def test_forwarding_no_overlay_argument_is_refused() -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with (
        AwtrixClient("clock.invalid", transport=transport) as clock,
        pytest.raises(ValueError, match="at least one"),
    ):
        usage.change_overlay(clock)

    assert handler.sent == []


async def test_forwarding_no_overlay_argument_is_refused_by_the_async_client() -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        with pytest.raises(ValueError, match="at least one"):
            await usage.change_overlay_of_async_clock(clock)

    assert handler.sent == []


@pytest.mark.parametrize(("arguments", "body"), _MOODLIGHT_ARGUMENTS)
def test_forwarded_moodlight_arguments_are_sent(
    arguments: dict[str, Any], body: bytes
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.change_moodlight(clock, **arguments)

    assert handler.sent == [_put_moodlight(body)]


@pytest.mark.parametrize(("arguments", "body"), _MOODLIGHT_ARGUMENTS)
async def test_forwarded_moodlight_arguments_are_sent_with_the_async_client(
    arguments: dict[str, Any], body: bytes
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.change_moodlight_of_async_clock(clock, **arguments)

    assert handler.sent == [_put_moodlight(body)]


def test_forwarding_no_moodlight_argument_is_refused() -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with (
        AwtrixClient("clock.invalid", transport=transport) as clock,
        pytest.raises(ValueError, match="at least one"),
    ):
        usage.change_moodlight(clock)

    assert handler.sent == []


async def test_forwarding_no_moodlight_argument_is_refused_by_the_async_client() -> (
    None
):
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        with pytest.raises(ValueError, match="at least one"):
            await usage.change_moodlight_of_async_clock(clock)

    assert handler.sent == []


@pytest.mark.parametrize(("state", "sent"), _MOODLIGHTS_RESTORED)
def test_read_moodlight_is_passed_back(
    state: dict[str, Any], sent: tuple[str, str, bytes]
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        usage.restore_moodlight(clock, DisplayState.model_validate(state))

    assert handler.sent == [sent]


@pytest.mark.parametrize(("state", "sent"), _MOODLIGHTS_RESTORED)
async def test_read_moodlight_is_passed_back_with_the_async_client(
    state: dict[str, Any], sent: tuple[str, str, bytes]
) -> None:
    handler = _RecordingClock()
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.restore_moodlight_of_async_clock(
            clock, DisplayState.model_validate(state)
        )

    assert handler.sent == [sent]


_SCREEN_SENT: _Sent = [("GET", "/api/v1/display/screen", b"")]


def _check_screen_use(
    result: tuple[Color, list[list[Color]], bytes], handler: _RecordingClock
) -> None:
    corner, rows, picture = result
    answer = screen_answer(3, 2)
    assert handler.sent == _SCREEN_SENT
    assert corner == Color.from_int(answer["pixels"][0])
    assert [color for row in rows for color in row] == [
        Color.from_int(value) for value in answer["pixels"]
    ]
    assert decode_rgb_png(picture)[:2] == (24, 16)


def test_screen_is_used() -> None:
    handler = _RecordingClock(screen_answer(3, 2))
    transport = httpx.MockTransport(handler)

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        result = usage.read_screen(clock)

    _check_screen_use(result, handler)


async def test_screen_is_used_with_the_async_client() -> None:
    handler = _RecordingClock(screen_answer(3, 2))
    transport = httpx.MockTransport(handler)

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        result = await usage.read_screen_of_async_clock(clock)

    _check_screen_use(result, handler)


def test_payload_texts_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_texts()]

    two_fragments = [{"text": "Temp ", "color": "#888888"}, {"text": "19"}]
    assert sent == [
        {"text": "Door"},
        {"text": two_fragments},
        {"text": two_fragments},
        {"text": two_fragments},
        {"text": [{"text": "a", "color": "#010203"}, {"text": "b"}]},
        {"text": []},
    ]


def test_payload_words_are_sent() -> None:
    first, second = usage.payload_words()

    assert _wire_dump(first) == {
        "textCase": "asTyped",
        "textAlign": "start",
        "scroll": "loop",
    }
    assert _wire_dump(second) == {
        "textCase": "upper",
        "textAlign": "end",
        "scroll": "bounce",
    }


def test_payload_numbers_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_numbers()]

    assert sent == [
        {"textBlinkMs": 600},
        {"textFadeMs": 1000},
        {"textOffsetX": 3, "textInFront": False, "font": "large"},
        {"textBlinkMs": 400, "textOffsetX": -2, "textInFront": True},
    ]


def test_payload_timing_is_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_timing()]

    assert sent == [
        {"durationMs": 5000, "repeat": 2},
        {"durationMs": 10000, "repeat": 3},
        {"durationMs": 2000, "repeat": 1},
    ]


def test_payload_colors_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_colors()]

    assert sent == [
        {"text": "Door", "textColor": "#FF8800"},
        {"text": "Door", "textColor": ["HSV", 10, 100, 100]},
        {"text": "Door", "textColor": "#010203"},
        {"textColor": "palette"},
    ]


def test_payload_scrolls_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_scrolls()]

    assert sent == [
        {
            "scroll": {
                "mode": "loop",
                "direction": "right",
                "entry": "offscreen",
                "whenFits": "scroll",
                "speed": 50,
                "gap": 4,
                "holdMs": 0,
            }
        },
        {"scroll": {"holdMs": 1500}},
        {"scroll": {"speed": 60}},
    ]


def test_payload_icons_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_icons()]

    assert sent == [
        {"icon": "1234", "iconMode": "push", "iconOffsetX": -2, "iconGap": 0},
        {"icon": "1234", "iconMode": "pushOnce"},
        {"icons": [{"icon": "lamp", "x": 0, "y": 0}, {"icon": "lamp", "x": 16}]},
        {"icons": [{"icon": "lamp", "y": 2}]},
        {"icons": [{"icon": "door"}]},
        {"icons": []},
        {
            "icon": "1234",
            "iconMode": "fixed",
            "iconOffsetX": 2,
            "iconGap": 1,
            "icons": [{"icon": "lamp", "x": 3}],
        },
    ]
    assert list(sent[-1]) == ["icon", "iconMode", "iconOffsetX", "iconGap", "icons"]


def test_payload_data_urls_are_sent(tmp_path: Path) -> None:
    file = tmp_path / "lamp.gif"
    file.write_bytes(gif_bytes(8, 8))
    data = gif_bytes(2, 2)

    sent = [_wire_dump(payload) for payload in usage.payload_data_url(file, data)]

    url = "data:image/gif;base64,"
    assert sent[0]["icon"].startswith(url)
    assert sent[1]["icon"].startswith(url)
    assert sent[1]["icon"] != sent[0]["icon"]
    assert sent[2]["icons"][0]["icon"] == sent[1]["icon"]
    assert sent[2]["icons"][0]["x"] == 1


def test_forwarded_icons_leave_out_what_is_not_given() -> None:
    assert _wire_dump(usage.payload_icons_forwarded()) == {}
    assert _wire_dump(
        usage.payload_icons_forwarded(
            icon="lamp", icon_mode="fixed", icons=[PlacedIcon(icon="door")]
        )
    ) == {"icon": "lamp", "iconMode": "fixed", "icons": [{"icon": "door"}]}


def test_payload_layout_is_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_layout()]

    assert sent[0]["durationMs"] == 3000
    assert sent[0]["repeat"] == 2
    assert sent[0]["layout"] == sent[1]["layout"]
    assert sent[1]["layout"]["version"] == 1
    assert [r["id"] for r in sent[1]["layout"]["regions"]] == ["title", "chart"]
    assert sent[1]["layout"]["regions"][1]["chart"] == {
        "values": [1, 2, 3],
        "type": "bar",
        "min": 0,
        "max": 5,
    }


def test_layout_region_periods_are_sent() -> None:
    sent = [_wire_dump(region) for region in usage.layout_region_periods()]

    assert sent == [
        {"id": "blink", "box": [0, 0, 32, 8], "text": "Hi", "textBlinkMs": 400},
        {"id": "fade", "box": [0, 0, 32, 8], "text": "Hi", "textFadeMs": 1000},
    ]


def test_payload_charts_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_charts()]

    assert sent == [
        {"barChart": [1, 2, 3], "chartAutoscale": True},
        {"lineChart": [1, 2, 3], "chartColor": "palette"},
        {"barChart": [], "chartColor": "#010203"},
        {"chartColor": "palette"},
        {
            "barChart": [1, -2],
            "lineChart": [3, 4],
            "chartAutoscale": False,
            "chartColor": "#FFFFFF",
        },
    ]


def test_payload_progress_is_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_progress()]

    assert sent == [
        {"progress": 40, "progressColor": "palette", "progressTrackColor": "#102030"},
        {"progress": -1},
        {"progressColor": "palette", "progressTrackColor": "#010203"},
        {
            "progress": 100,
            "progressColor": ["HSV", 10, 20, 30],
            "progressTrackColor": "#010203",
        },
    ]


def test_payload_effects_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_effects()]

    assert sent == [
        {"effect": "Plasma", "effectSpeed": 2.5},
        {"effectSpeed": 2.0, "overlay": ""},
        {"backgroundColor": "#010203", "overlay": "plasma"},
        {"effect": "Fade", "effectSpeed": 0.1, "overlay": "rain"},
        {"backgroundColor": "#000000"},
    ]


def test_payload_palette_of_colors_and_stops_is_refused_at_runtime() -> None:
    with pytest.raises(ValidationError, match="cannot be mixed"):
        usage.payload_palette_mixed()


def test_payload_palette_of_a_dict_stop_is_refused_at_runtime() -> None:
    with pytest.raises(ValidationError, match="not a color"):
        usage.payload_palette_dict_stop()


def test_payload_palettes_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_palettes()]

    assert sent == [
        {"palette": "Ocean", "paletteBlend": True},
        {
            "palette": [{"color": "#102030", "pos": 0}],
            "paletteSpan": 0,
            "paletteSpeed": 1.5,
        },
        {"palette": ["#010203", "#040506"]},
        {"palette": ["#102030", "#405060"]},
        {"palette": [["HSV", 1, 2, 3], "#040506"]},
        {"palette": None},
        {
            "palette": [{"color": "#102030", "pos": 0}],
            "paletteBlend": False,
            "paletteSpan": 12,
            "paletteSpeed": 3.0,
        },
    ]


def test_payload_drawings_are_sent() -> None:
    sent = [_wire_dump(payload) for payload in usage.payload_drawings()]

    assert sent == [
        {"draw": [["rectFill", 0, 0, 8, 8, "#102030"], ["text", 1, 1, "Hi"]]},
        {
            "draw": [
                ["rectFill", 0, 0, 8, 8, "#102030"],
                ["text", 1, 1, "Hi"],
                ["circle", 4, 4, 2, "#010203"],
                ["pixel", 1, 1],
            ]
        },
        {"draw": [["rect", 0, 0, 2, 2]]},
        {"draw": [["pixel", 1, 2], ["line", 0, 0, 3, 3, "#FF0000"]]},
        {"draw": [["circle", 4, 4, 2], ["text", 0, 1, "Hi"]]},
        {"draw": [["pixel", 1, 2], ["rect", 0, 0, 1, 1]]},
        {"draw": [["pixel", 1, 2], ["text", 0, 0, "A"]]},
        {"draw": []},
        {"draw": []},
        {
            "draw": [
                ["pixel", 1, 2],
                ["line", 0, 0, 3, 3, "#FF0000"],
                ["bitmap", 0, 0, 1, 1, "AQID"],
            ]
        },
        {"draw": [["bitmap", 0, 0, 2, 1, ["#FF0000", "#00FF00"]]]},
        {"draw": [["pixels", None, 1, 2, 3, 4]]},
    ]


def test_a_forwarded_draw_leaves_out_what_is_not_given() -> None:
    assert _wire_dump(usage.payload_draw_forwarded()) == {}
    assert _wire_dump(usage.payload_draw_forwarded([])) == {"draw": []}


def test_payload_draw_of_strings_is_refused_at_runtime() -> None:
    with pytest.raises(ValidationError):
        usage.payload_draw_of_strings()


def test_payload_draw_of_a_dict_command_is_refused_at_runtime() -> None:
    with pytest.raises(ValidationError):
        usage.payload_draw_of_a_dict_command()


def test_forwarded_visuals_leave_out_what_is_not_given() -> None:
    assert _wire_dump(usage.payload_visuals_forwarded()) == {}
    assert _wire_dump(
        usage.payload_visuals_forwarded(
            bar_chart=[1],
            chart_color="palette",
            progress=0,
            progress_track_color="#fff",
            effect="Fade",
            effect_speed=1.0,
            palette=["#fff"],
            palette_speed=0,
        )
    ) == {
        "barChart": [1],
        "chartColor": "palette",
        "progress": 0,
        "progressTrackColor": "#FFFFFF",
        "effect": "Fade",
        "effectSpeed": 1.0,
        "palette": ["#FFFFFF"],
        "paletteSpeed": 0.0,
    }


def test_forwarded_payload_leaves_out_what_is_not_given() -> None:
    assert _wire_dump(usage.payload_forwarded()) == {}
    assert _wire_dump(
        usage.payload_forwarded(
            text="Door", text_color="palette", scroll="wrap", blink=600
        )
    ) == {
        "text": "Door",
        "textColor": "palette",
        "scroll": "wrap",
        "textBlinkMs": 600,
    }


def test_notification_sounds_are_sent() -> None:
    sent = [_wire_dump(item) for item in usage.notification_sounds()]

    assert sent == [
        {"sound": "ding"},
        {"sound": ""},
        {"sound": None},
        {"sound": {"file": "ding", "loop": True}},
        {"sound": {"rtttl": "a:d=4,o=5,b=100:c"}},
        {"sound": {"song": "x"}},
        {"sound": {"speech": "Hello", "loop": False}},
        {"sound": {"track": 3}},
        {"sound": {"file": "ding", "loop": True}},
        {"sound": ["ding", "dong"]},
        {"sound": ["ding", {"rtttl": "a:d=4,o=5,b=100:c", "loop": True}]},
        {"sound": [{"file": "ding"}, {"track": 3}]},
        {"sound": ["ding", "dong"]},
        {"sound": [{"file": "a"}, "b"]},
        {"sound": [{"song": "x"}, "ding"]},
        {"sound": None},
    ]


def test_a_forwarded_sound_leaves_out_what_is_not_given() -> None:
    assert _wire_dump(usage.notification_sound_forwarded()) == {}
    assert _wire_dump(usage.notification_sound_forwarded("")) == {"sound": ""}


@pytest.mark.parametrize(
    "build",
    [
        usage.notification_sound_of_a_number,
        usage.notification_sound_of_a_dict,
        usage.notification_sound_of_a_list_of_numbers,
        usage.notification_sound_without_a_value,
        usage.sound_of_a_station_with_loop,
        usage.notification_sound_of_a_station,
        usage.notification_sound_of_a_station_by_position,
        usage.notification_sound_of_a_station_in_a_list,
    ],
)
def test_sounds_that_mypy_refuses_are_refused_at_runtime(
    build: Callable[[], object],
) -> None:
    with pytest.raises((ValidationError, TypeError)):
        build()


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (SETTINGS_LINUX, "still"),
        ({**SETTINGS_T, "autoTransition": True}, "rotating"),
        ({"brightness": 5}, "unknown"),
    ],
)
def test_the_settings_are_read(answer: dict[str, Any], expected: str) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=answer))

    with AwtrixClient("clock.invalid", transport=transport) as clock:
        assert usage.read_the_settings(clock) == expected


@pytest.mark.parametrize(
    ("answer", "expected"),
    [(SETTINGS_LINUX, False), ({"autoTransition": True}, True), ({}, None)],
)
async def test_the_settings_are_read_with_the_async_client(
    answer: dict[str, Any], expected: bool | None
) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=answer))

    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        assert await usage.read_the_settings_of_async_clock(clock) is expected


def test_the_settings_are_changed() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=SETTINGS_LINUX)

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        answer = usage.change_the_settings(clock)
        assert answer.brightness == SETTINGS_LINUX["brightness"]

    (request,) = requests
    assert (request.method, request.url.path) == ("PATCH", "/api/v1/settings")
    assert json.loads(request.read()) == {
        "brightness": 120,
        "gamma": 2.0,
        "textColor": "#00FF00",
        "scroll": {"mode": "bounce", "speed": 50, "holdMs": 1000},
        "appDurationMs": 7000,
        "transitionDirection": "reverse",
        "transitionDurationMs": 500,
        "calendarHeaderColor": "#FF0000",
        "calendarTextColor": ["HSV", 0, 100, 100],
        "calendarBodyColor": "#FFFFFF",
        "timeColor": None,
        "colorTint": "#010203",
        "dateOrder": "yearMonthDay",
        "weekdayBar": {
            "show": True,
            "weekendDays": ["saturday", "sunday"],
            "activeColor": "#FFFFFF",
        },
        "dateWeekdayBar": {"startOnMonday": False},
    }


async def test_the_settings_are_changed_with_the_async_client() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=SETTINGS_LINUX)

    transport = httpx.MockTransport(handler)
    async with AsyncAwtrixClient("clock.invalid", transport=transport) as clock:
        await usage.change_the_settings_of_async_clock(clock)

    assert requests[0].read() == b'{"uppercase":false,"scroll":{"speed":80}}'


def test_the_settings_that_were_read_are_changed() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=SETTINGS_LINUX)

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler)) as clock:
        usage.change_the_settings_that_were_read(clock)

    get, patch = requests
    assert (get.method, patch.method) == ("GET", "PATCH")
    assert json.loads(patch.read()) == {
        **SETTINGS_LINUX,
        "autoTransition": not SETTINGS_LINUX["autoTransition"],
    }


@pytest.mark.parametrize(
    "build",
    [
        lambda: SettingsUpdate(brightness="5"),  # type: ignore[arg-type]
        lambda: SettingsUpdate(scroll="LOOP"),  # type: ignore[arg-type]
        lambda: SettingsUpdate(date_order="DayMonthYear"),  # type: ignore[arg-type]
        lambda: SettingsUpdate(text_color=None),
        lambda: WeekdayBarUpdate(weekend_days="sunday"),  # type: ignore[arg-type]
        lambda: WeekdayBarUpdate(weekend_days=["someday"]),  # type: ignore[list-item]
    ],
)
def test_changes_that_mypy_refuses_are_refused_at_runtime(
    build: Callable[[], object],
) -> None:
    with pytest.raises(ValidationError):
        build()
