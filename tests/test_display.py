"""Tests for the display methods of both clients."""

import base64
import inspect
import math
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    UNSET,
    ApiError,
    AuthenticationError,
    BadRequestError,
    Color,
    ConnectionFailed,
    DeviceBusyError,
    DisplayResource,
    DisplayState,
    ForbiddenError,
    Hsv,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    PaletteStop,
    RequestModel,
    RequestTimeout,
    Screen,
    UnavailableError,
)
from awtrixng._requests.display import (
    _DisplayUpdate,
    _MoodlightUpdate,
    _OverlaySettingsUpdate,
)
from tests.answers import DISPLAY_STATE, PLAIN_DISPLAY_STATE, screen_answer
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve
from tests.hues import BEYOND_BOUNDS, BOUNDS, HSV_FORMS, HUE_ERROR, HsvForm

_LOGIN = {"username": "admin", "password": "pass-word"}
_BASIC = base64.b64encode(b"admin:pass-word").decode()


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


# A method of either client, called with the driver.
_Call = Callable[[Driver], Awaitable[None]]


async def _state(clock: Driver) -> None:
    await resolve(clock.client.display.state())


async def _on(clock: Driver) -> None:
    await resolve(clock.client.display.on())


async def _off(clock: Driver) -> None:
    await resolve(clock.client.display.off())


async def _screen(clock: Driver) -> None:
    await resolve(clock.client.display.screen())


async def _set_overlay(clock: Driver, *arguments: Any, **keywords: Any) -> None:
    await resolve(clock.client.display.set_overlay(*arguments, **keywords))


async def _set_rain(clock: Driver) -> None:
    await _set_overlay(clock, "rain")


async def _set_moodlight(clock: Driver, *arguments: Any, **keywords: Any) -> None:
    await resolve(clock.client.display.set_moodlight(*arguments, **keywords))


async def _clear_moodlight(clock: Driver) -> None:
    await resolve(clock.client.display.clear_moodlight())


async def _set_warm_light(clock: Driver) -> None:
    await _set_moodlight(clock, kelvin=3500)


_DISPLAY_PATH = b"/api/v1/display"
_MOODLIGHT_PATH = b"/api/v1/display/moodlight"
_SCREEN_PATH = b"/api/v1/display/screen"

# Each method that sends a request, with the method and the path of that request.
_all_calls = pytest.mark.parametrize(
    ("call", "method", "path"),
    [
        pytest.param(_state, "GET", _DISPLAY_PATH, id="state"),
        pytest.param(_on, "PATCH", _DISPLAY_PATH, id="on"),
        pytest.param(_off, "PATCH", _DISPLAY_PATH, id="off"),
        pytest.param(_set_rain, "PATCH", _DISPLAY_PATH, id="set_overlay"),
        pytest.param(_set_warm_light, "PUT", _MOODLIGHT_PATH, id="set_moodlight"),
        pytest.param(_clear_moodlight, "DELETE", _MOODLIGHT_PATH, id="clear_moodlight"),
        pytest.param(_screen, "GET", _SCREEN_PATH, id="screen"),
    ],
)


def test_every_method_of_the_resource_is_in_the_error_tables() -> None:
    methods = {
        name
        for name, member in inspect.getmembers(DisplayResource)
        if not name.startswith("_") and callable(member)
    }
    tabled = {parameter.id for parameter in _all_calls.args[1]}

    assert tabled == methods


# Each method that switches the display, with the body that it sends.
_switch_calls = pytest.mark.parametrize(
    ("call", "body"),
    [
        pytest.param(_on, b'{"power":true}', id="on"),
        pytest.param(_off, b'{"power":false}', id="off"),
    ],
)


def _sent(requests: list[httpx.Request]) -> list[tuple[str, bytes]]:
    """Return the method and the path of each request."""
    return [(request.method, request.url.raw_path) for request in requests]


@pytest.mark.parametrize("name", ["DisplayResource", "AsyncDisplayResource"])
def test_resource_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


@pytest.mark.parametrize(
    ("model", "names"),
    [
        (
            _DisplayUpdate,
            {
                "power": "power",
                "overlay": "overlay",
                "overlay_settings": "overlaySettings",
            },
        ),
        (
            _OverlaySettingsUpdate,
            {"speed": "speed", "palette": "palette", "blend": "blend"},
        ),
        (
            _MoodlightUpdate,
            {"color": "color", "kelvin": "kelvin", "brightness": "brightness"},
        ),
    ],
)
def test_wire_names_of_requests(
    model: type[RequestModel], names: dict[str, str]
) -> None:
    assert {name: field.alias for name, field in model.model_fields.items()} == names


@pytest.mark.parametrize("answer", [DISPLAY_STATE, PLAIN_DISPLAY_STATE])
async def test_state_is_read(connect: Connect, answer: dict[str, Any]) -> None:
    handler = _Clock(httpx.Response(200, json=answer))
    clock = connect(handler, **_LOGIN)

    state = await resolve(clock.client.display.state())

    assert state == DisplayState.model_validate(answer)
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/display"
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"{}",
        b'{"ok":true}',
        b'{"power":true,"overlaySettings":[]}',
        b'{"power":true,"moodlight":5}',
        b'{"power":true,"overlaySettings":{"palette":5}}',
    ],
)
async def test_invalid_answer_to_reading_raises(
    connect: Connect, content: bytes
) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await resolve(clock.client.display.state())

    assert len(handler.requests) == 1


@_switch_calls
async def test_display_is_switched(connect: Connect, call: _Call, body: bytes) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await call(clock)

    (request,) = handler.requests
    assert request.method == "PATCH"
    assert request.url.raw_path == b"/api/v1/display"
    assert request.url.query == b""
    assert request.read() == body
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_switching_returns_nothing(connect: Connect) -> None:
    clock = connect()

    # mypy objects to using the results, which are checked here.
    on = await resolve(clock.client.display.on())  # type: ignore[func-returns-value]
    off = await resolve(
        clock.client.display.off()  # type: ignore[func-returns-value]
    )

    assert (on, off) == (None, None)


@_switch_calls
@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_invalid_answer_to_switching_raises(
    connect: Connect, call: _Call, body: bytes, content: bytes
) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await call(clock)

    assert [request.read() for request in handler.requests] == [body]


@_switch_calls
async def test_switching_is_retried_while_the_clock_is_busy(
    connect: Connect, call: _Call, body: bytes
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await call(clock)

    sent = [
        (request.method, request.headers["Content-Type"], request.read())
        for request in handler.requests
    ]
    assert sent == [("PATCH", "application/json", body)] * 2
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("overlay", "body"),
    [
        ("drizzle", b'{"overlay":"drizzle"}'),
        (None, b'{"overlay":null}'),
        ("", b'{"overlay":""}'),
        # The clock checks the name, whose case is sent unchanged.
        ("ThunDer", b'{"overlay":"ThunDer"}'),
        ("a new one", b'{"overlay":"a new one"}'),
    ],
)
async def test_overlay_is_sent(
    connect: Connect, overlay: str | None, body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.display.set_overlay(overlay)  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "PATCH"
    assert request.url.raw_path == b"/api/v1/display"
    assert request.url.query == b""
    assert request.read() == body
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_overlay_can_be_given_by_name(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_overlay(clock, overlay="rain")

    (request,) = handler.requests
    assert request.read() == b'{"overlay":"rain"}'


@pytest.mark.parametrize("overlay", [0, 5, True, False, b"rain", ["rain"]])
async def test_overlay_that_is_no_text_is_refused(
    connect: Connect, overlay: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="overlay"):
        await _set_overlay(clock, overlay)

    assert handler.requests == []


@pytest.mark.parametrize(
    ("arguments", "keywords"),
    [
        ((), {}),
        ((UNSET,), {}),
        ((), {"overlay": UNSET}),
        (
            (),
            {"overlay": UNSET, "speed": UNSET, "palette": UNSET, "blend": UNSET},
        ),
    ],
    ids=["nothing", "positional", "keyword", "all-unset"],
)
async def test_setting_no_overlay_argument_is_refused(
    connect: Connect, arguments: tuple[object, ...], keywords: dict[str, object]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="overlay, speed, palette and blend"):
        await _set_overlay(clock, *arguments, **keywords)

    assert handler.requests == []


@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_invalid_answer_to_setting_raises(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _set_overlay(clock, "rain")


async def test_busy_clock_gets_the_same_overlay_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await _set_overlay(clock, "storm")

    sent = [
        (request.method, request.headers["Content-Type"], request.read())
        for request in handler.requests
    ]
    assert sent == [("PATCH", "application/json", b'{"overlay":"storm"}')] * 2
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    ("speed", "sent"),
    [(0.1, b"0.1"), (1, b"1.0"), (2.5, b"2.5"), (10, b"10.0"), (10.0, b"10.0")],
)
async def test_speed_is_sent(connect: Connect, speed: float, sent: bytes) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_overlay(clock, speed=speed)

    (request,) = handler.requests
    assert request.read() == b'{"overlaySettings":{"speed":' + sent + b"}}"


@pytest.mark.parametrize(
    "speed",
    [
        0,
        0.099,
        10.01,
        # The closest numbers outside the limits.
        math.nextafter(0.1, 0),
        math.nextafter(10, math.inf),
        -1,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
        "2",
        None,
    ],
)
async def test_invalid_speed_is_refused(connect: Connect, speed: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The error names the argument.
    with pytest.raises(ValueError, match="speed"):
        await _set_overlay(clock, "rain", speed=speed)

    assert handler.requests == []


@pytest.mark.parametrize(
    ("blend", "body"),
    [
        (True, b'{"overlaySettings":{"blend":true}}'),
        (False, b'{"overlaySettings":{"blend":false}}'),
    ],
)
async def test_blend_is_sent(connect: Connect, blend: bool, body: bytes) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_overlay(clock, blend=blend)

    (request,) = handler.requests
    assert request.read() == body


@pytest.mark.parametrize("blend", [0, 1, "false", None])
async def test_invalid_blend_is_refused(connect: Connect, blend: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="blend"):
        await _set_overlay(clock, "rain", blend=blend)

    assert handler.requests == []


@pytest.mark.parametrize(
    ("arguments", "body"),
    [
        ({"overlay": "rain"}, b'{"overlay":"rain"}'),
        (
            {"overlay": "rain", "speed": 3},
            b'{"overlay":"rain","overlaySettings":{"speed":3.0}}',
        ),
        (
            {"overlay": "rain", "blend": False},
            b'{"overlay":"rain","overlaySettings":{"blend":false}}',
        ),
        # The order of the keys does not follow that of the arguments.
        (
            {"blend": True, "speed": 4.5, "overlay": "frost"},
            b'{"overlay":"frost","overlaySettings":{"speed":4.5,"blend":true}}',
        ),
        (
            {"overlay": UNSET, "speed": 4.5, "blend": UNSET},
            b'{"overlaySettings":{"speed":4.5}}',
        ),
        (
            {"overlay": "snow", "speed": UNSET, "blend": UNSET},
            b'{"overlay":"snow"}',
        ),
    ],
)
async def test_only_given_settings_are_sent(
    connect: Connect, arguments: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_overlay(clock, **arguments)

    (request,) = handler.requests
    assert request.read() == body


# The clock applies settings that come with a removal, so none are refused.
@pytest.mark.parametrize(("overlay", "sent"), [(None, b"null"), ("", b'""')])
@pytest.mark.parametrize(
    ("settings", "sent_settings"),
    [
        ({"speed": 2}, b'{"speed":2.0}'),
        ({"blend": False}, b'{"blend":false}'),
        ({"speed": 2, "blend": True}, b'{"speed":2.0,"blend":true}'),
        ({"palette": None}, b'{"palette":null}'),
        ({"palette": "Ocean"}, b'{"palette":"Ocean"}'),
        (
            {"speed": 2, "palette": ["#123"], "blend": False},
            b'{"speed":2.0,"palette":["#112233"],"blend":false}',
        ),
    ],
)
async def test_settings_can_come_with_a_removal(
    connect: Connect,
    overlay: str | None,
    sent: bytes,
    settings: dict[str, Any],
    sent_settings: bytes,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_overlay(clock, overlay, **settings)

    (request,) = handler.requests
    assert request.read() == (
        b'{"overlay":' + sent + b',"overlaySettings":' + sent_settings + b"}"
    )


@pytest.mark.parametrize(
    ("palette", "sent"),
    [
        ("Ocean", b'"Ocean"'),
        ("fff", b'"fff"'),
        ("", b'""'),
        (None, b"null"),
        ([Color(1, 2, 3), "#abc"], b'["#010203","#AABBCC"]'),
        ((Hsv(10, 20, 30), 0x102030), b'[["HSV",10,20,30],"#102030"]'),
        ([(255, 0, 0)], b'["#FF0000"]'),
        # Three packed colors, not one red color.
        ((255, 0, 0), b'["#0000FF","#000000","#000000"]'),
        ([PaletteStop(color="#abc", pos=0)], b'[{"color":"#AABBCC","pos":0}]'),
        (
            (PaletteStop(color=Hsv(1, 2, 3), pos=100), PaletteStop(color="f00", pos=5)),
            b'[{"color":["HSV",1,2,3],"pos":100},{"color":"#FF0000","pos":5}]',
        ),
        ([], b"[]"),
        (["#000"] * 17, b"[" + b",".join([b'"#000000"'] * 17) + b"]"),
    ],
)
async def test_palette_is_sent(connect: Connect, palette: object, sent: bytes) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_overlay(clock, palette=palette)

    (request,) = handler.requests
    assert request.read() == b'{"overlaySettings":{"palette":' + sent + b"}}"


async def test_all_four_arguments_are_sent_together(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await _set_overlay(
        clock,
        "storm",
        blend=False,
        palette=["#FF0000", Hsv(120, 100, 100)],
        speed=2.5,
    )

    (request,) = handler.requests
    assert request.method == "PATCH"
    assert request.url.raw_path == b"/api/v1/display"
    assert request.read() == (
        b'{"overlay":"storm","overlaySettings":{"speed":2.5,'
        b'"palette":["#FF0000",["HSV",120,100,100]],"blend":false}}'
    )


@pytest.mark.parametrize(
    "palette",
    [
        b"Ocean",
        5,
        {"#102030"},
        Color(1, 2, 3),
        ["red"],
        ["HSV", 0, 100, 100],
        [{"color": "#102030", "pos": 5}],
        ["#102030", PaletteStop(color="#102030", pos=5)],
        [PaletteStop(color="#102030", pos=5), "#102030"],
    ],
)
async def test_invalid_palette_is_refused(connect: Connect, palette: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="palette"):
        await _set_overlay(clock, "rain", palette=palette)

    assert handler.requests == []


@pytest.mark.parametrize("form", HSV_FORMS)
@pytest.mark.parametrize("hue", BOUNDS)
async def test_palette_hue_at_a_bound_is_sent(
    connect: Connect, form: HsvForm, hue: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_overlay(clock, palette=["#000", form(hue)])

    (request,) = handler.requests
    assert request.read() == (
        b'{"overlaySettings":{"palette":["#000000",'
        + f'["HSV",{hue},100,100]'.encode()
        + b"]}}"
    )


@pytest.mark.parametrize("form", HSV_FORMS)
@pytest.mark.parametrize("hue", BEYOND_BOUNDS)
async def test_palette_hue_beyond_a_bound_is_refused(
    connect: Connect, form: HsvForm, hue: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The Hsv form raises when it is made, the list form when the method gets it.
    with pytest.raises(ValueError, match=HUE_ERROR):
        await _set_overlay(clock, "rain", palette=["#000", form(hue)])

    assert handler.requests == []


@pytest.mark.parametrize(
    ("arguments", "body"),
    [
        ({"color": "#2468AC"}, b'{"color":"#2468AC"}'),
        (
            {"color": Hsv(200, 80, 100), "brightness": 70},
            b'{"color":["HSV",200,80,100],"brightness":70}',
        ),
        ({"kelvin": 3500}, b'{"kelvin":3500}'),
        ({"kelvin": 5200, "brightness": 15}, b'{"kelvin":5200,"brightness":15}'),
        ({"brightness": 70}, b'{"brightness":70}'),
    ],
)
async def test_moodlight_is_sent(
    connect: Connect, arguments: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.display.set_moodlight(  # type: ignore[func-returns-value]
            **arguments
        )
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "PUT"
    assert request.url.raw_path == b"/api/v1/display/moodlight"
    assert request.url.query == b""
    assert request.read() == body
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    ("color", "sent"),
    [
        ("#abc", b'"#AABBCC"'),
        ("10c040", b'"#10C040"'),
        (0x2468AC, b'"#2468AC"'),
        (Color(160, 80, 16), b'"#A05010"'),
        (Hsv(40, 90, 60), b'["HSV",40,90,60]'),
        ((18, 52, 86), b'"#123456"'),
        ([16, 192, 64], b'"#10C040"'),
        (["HSV", -30, 60, 90], b'["HSV",-30,60,90]'),
    ],
    ids=["short", "no-hash", "packed", "color", "hsv", "tuple", "list", "hsv-list"],
)
async def test_moodlight_color_is_sent(
    connect: Connect, color: object, sent: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_moodlight(clock, color=color)

    (request,) = handler.requests
    assert request.read() == b'{"color":' + sent + b"}"


@pytest.mark.parametrize(
    ("arguments", "body"),
    [
        # Zero is a value like any other, not a missing one.
        ({"color": 0}, b'{"color":"#000000"}'),
        ({"brightness": 0}, b'{"brightness":0}'),
        ({"brightness": 255}, b'{"brightness":255}'),
        ({"kelvin": 1000}, b'{"kelvin":1000}'),
        ({"kelvin": 40000}, b'{"kelvin":40000}'),
        ({"color": 0, "brightness": 0}, b'{"color":"#000000","brightness":0}'),
    ],
)
async def test_moodlight_values_at_the_limits_are_sent(
    connect: Connect, arguments: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_moodlight(clock, **arguments)

    (request,) = handler.requests
    assert request.read() == body


@pytest.mark.parametrize(
    ("arguments", "body"),
    [
        (
            {"color": "#2468AC", "kelvin": None, "brightness": None},
            b'{"color":"#2468AC"}',
        ),
        ({"color": None, "kelvin": 3500}, b'{"kelvin":3500}'),
        (
            {"color": None, "kelvin": None, "brightness": 15},
            b'{"brightness":15}',
        ),
        # The order of the keys does not follow that of the arguments.
        ({"brightness": 15, "kelvin": 5200}, b'{"kelvin":5200,"brightness":15}'),
        (
            {"brightness": 70, "color": "#123456"},
            b'{"color":"#123456","brightness":70}',
        ),
    ],
)
async def test_only_given_moodlight_values_are_sent(
    connect: Connect, arguments: dict[str, Any], body: bytes
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_moodlight(clock, **arguments)

    (request,) = handler.requests
    assert request.read() == body


@pytest.mark.parametrize(
    "arguments",
    [("#2468AC",), (None, 3500), ("#2468AC", None, 70)],
)
async def test_moodlight_values_are_only_taken_by_name(
    connect: Connect, arguments: tuple[object, ...]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(TypeError):
        await _set_moodlight(clock, *arguments)

    assert handler.requests == []


@pytest.mark.parametrize(
    "arguments",
    [{}, {"color": None, "kelvin": None, "brightness": None}, {"brightness": None}],
    ids=["nothing", "all-none", "one-none"],
)
async def test_setting_no_moodlight_value_is_refused(
    connect: Connect, arguments: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="at least one"):
        await _set_moodlight(clock, **arguments)

    assert handler.requests == []


@pytest.mark.parametrize(
    "arguments",
    [
        {"color": "#2468AC", "kelvin": 3500},
        {"color": 0, "kelvin": 3500},
        {"color": Hsv(40, 90, 60), "kelvin": 5200, "brightness": 15},
    ],
)
async def test_color_with_kelvin_is_refused(
    connect: Connect, arguments: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="not both"):
        await _set_moodlight(clock, **arguments)

    assert handler.requests == []


@pytest.mark.parametrize("brightness", [-1, 256, 10**30, 12.0, 12.5, True, False, "50"])
async def test_invalid_moodlight_brightness_is_refused(
    connect: Connect, brightness: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The error names the argument.
    with pytest.raises(ValueError, match="brightness"):
        await _set_moodlight(clock, color="#2468AC", brightness=brightness)

    assert handler.requests == []


@pytest.mark.parametrize("kelvin", [999, 40001, 0, -1, 3500.0, True, "3500"])
async def test_invalid_kelvin_is_refused(connect: Connect, kelvin: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="kelvin"):
        await _set_moodlight(clock, kelvin=kelvin, brightness=70)

    assert handler.requests == []


@pytest.mark.parametrize(
    "color",
    [
        "teal",
        "#2468ACFF",
        (36, 104),
        (36, 104, 256),
        True,
        1.5,
        "palette",
        -1,
        0x1000000,
        UNSET,
    ],
)
async def test_invalid_moodlight_color_is_refused(
    connect: Connect, color: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="color"):
        await _set_moodlight(clock, color=color, brightness=70)

    assert handler.requests == []


@pytest.mark.parametrize("form", HSV_FORMS)
@pytest.mark.parametrize("hue", BOUNDS)
async def test_moodlight_hue_at_a_bound_is_sent(
    connect: Connect, form: HsvForm, hue: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _set_moodlight(clock, color=form(hue))

    (request,) = handler.requests
    assert request.read() == f'{{"color":["HSV",{hue},100,100]}}'.encode()


@pytest.mark.parametrize("form", HSV_FORMS)
@pytest.mark.parametrize("hue", BEYOND_BOUNDS)
async def test_moodlight_hue_beyond_a_bound_is_refused(
    connect: Connect, form: HsvForm, hue: int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The Hsv form raises when it is made, the list form when the method gets it.
    with pytest.raises(ValueError, match=HUE_ERROR):
        await _set_moodlight(clock, color=form(hue), brightness=70)

    assert handler.requests == []


async def test_busy_clock_gets_the_same_moodlight_again(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await _set_moodlight(clock, kelvin=5200, brightness=15)

    sent = [
        (request.method, request.headers["Content-Type"], request.read())
        for request in handler.requests
    ]
    assert sent == [("PUT", "application/json", b'{"kelvin":5200,"brightness":15}')] * 2
    assert len(clock.sleeps) == 1


async def test_moodlight_is_cleared(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    # mypy objects to using the result, which is checked here.
    result = await resolve(
        clock.client.display.clear_moodlight()  # type: ignore[func-returns-value]
    )

    assert result is None
    (request,) = handler.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == b"/api/v1/display/moodlight"
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_clearing_is_retried_while_the_clock_is_busy(connect: Connect) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(handler)

    await _clear_moodlight(clock)

    sent = [
        (request.method, request.url.raw_path, request.read())
        for request in handler.requests
    ]
    assert sent == [("DELETE", b"/api/v1/display/moodlight", b"")] * 2
    assert len(clock.sleeps) == 1


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(_set_warm_light, id="set_moodlight"),
        pytest.param(_clear_moodlight, id="clear_moodlight"),
    ],
)
@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_invalid_answer_about_the_moodlight_raises(
    connect: Connect, call: _Call, content: bytes
) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await call(clock)

    assert len(handler.requests) == 1


@_all_calls
@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        # Not followed by a read of the capabilities.
        (404, "notFound", NotFoundError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (500, "internalError", ApiError),
        (501, "notImplemented", ApiError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
async def test_error_answer_raises(
    connect: Connect,
    call: _Call,
    method: str,
    path: bytes,
    status: int,
    code: str,
    expected: type[ApiError],
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await call(clock)

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert _sent(handler.requests) == [(method, path)]


@_all_calls
async def test_busy_clock_is_given_up_on(
    connect: Connect, call: _Call, method: str, path: bytes
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy"))
    clock = connect(handler, max_retries=2)

    with pytest.raises(DeviceBusyError):
        await call(clock)

    assert _sent(handler.requests) == [(method, path)] * 3


@_all_calls
@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (httpx.ConnectError, ConnectionFailed),
        (httpx.ReadTimeout, RequestTimeout),
    ],
)
async def test_network_failure_is_not_retried(
    connect: Connect,
    call: _Call,
    method: str,
    path: bytes,
    failure: type[httpx.TransportError],
    expected: type[Exception],
) -> None:
    requests: list[httpx.Request] = []

    def fail(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise failure("no connection in this test")

    clock = connect(fail)

    with pytest.raises(expected):
        await call(clock)

    assert _sent(requests) == [(method, path)]


@pytest.mark.parametrize("field", ["overlay", "overlaySettings.palette"])
async def test_name_refused_by_the_clock_raises(connect: Connect, field: str) -> None:
    error = {"code": "validationFailed", "message": "reason", "field": field}
    clock = connect(_Clock(httpx.Response(422, json={"error": error})))

    with pytest.raises(InvalidValueError) as caught:
        await _set_overlay(clock, "fog", palette="Dusk")

    assert caught.value.field == field


async def test_color_refused_by_the_clock_raises(connect: Connect) -> None:
    error = {"code": "validationFailed", "message": "reason", "field": "color"}
    handler = _Clock(httpx.Response(422, json={"error": error}))
    clock = connect(handler)

    with pytest.raises(InvalidValueError) as caught:
        await _set_moodlight(clock, color="#2468AC")

    assert (caught.value.code, caught.value.field) == ("validationFailed", "color")
    assert len(handler.requests) == 1


@pytest.mark.parametrize(("width", "height"), [(32, 8), (52, 16)])
async def test_screen_is_read(connect: Connect, width: int, height: int) -> None:
    answer = screen_answer(width, height)
    handler = _Clock(httpx.Response(200, json=answer))
    clock = connect(handler, **_LOGIN)

    screen = await resolve(clock.client.display.screen())

    assert isinstance(screen, Screen)
    assert screen == Screen.model_validate(answer)
    assert len(screen.pixels) == width * height
    (request,) = handler.requests
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/display/screen"
    assert request.url.query == b""
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"] == f"Basic {_BASIC}"


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"{}",
        b'{"ok":true}',
        b'{"width":2,"height":1,"pixels":[1]}',
        b'{"width":2,"height":1,"pixels":[1,2,3]}',
        b'{"width":2,"height":1,"pixels":[1,2.0]}',
        b'{"width":0,"height":1,"pixels":[]}',
        b'{"width":2,"height":1,"pixels":[1,16777216]}',
        b'{"width":2,"height":1}',
    ],
)
async def test_invalid_answer_to_reading_the_screen_raises(
    connect: Connect, content: bytes
) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await resolve(clock.client.display.screen())

    assert len(handler.requests) == 1


async def test_reading_the_screen_is_retried_while_the_clock_is_busy(
    connect: Connect,
) -> None:
    answer = screen_answer(32, 8)
    handler = _Clock(error_answer(503, "serviceBusy"), httpx.Response(200, json=answer))
    clock = connect(handler)

    screen = await resolve(clock.client.display.screen())

    assert screen.pixels == answer["pixels"]
    assert _sent(handler.requests) == [("GET", _SCREEN_PATH)] * 2
    assert len(clock.sleeps) == 1
