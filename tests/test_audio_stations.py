"""Tests for ``audio.stations`` of both clients and for its place in the guard."""

import inspect
import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    ApiError,
    AudioStationsResource,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    RadioStation,
    UnavailableError,
    UnsupportedFeatureError,
)
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve
from tests.hardware import transport
from tests.hardware.transport import (
    READ_METHODS,
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    check_request,
)
from tests.routes import ROUTES

_CAPABILITIES = "/api/v1/capabilities"
_PATH = "/api/v1/audio/stations"
_ESP32S3 = {**ESP32_CAPABILITIES, "platform": {"id": "esp32s3"}}
_NEWER = {**TC002_CAPABILITIES, "platform": {"id": "somethingNew"}}
_REFUSED_PLATFORMS = [ESP32_CAPABILITIES]
_ALLOWED_PLATFORMS = [_ESP32S3, TC002_CAPABILITIES, LINUX_CAPABILITIES, _NEWER]
_ALLOWED_IDS = ["esp32s3", "tc002", "linux", "unknown"]
# Values that the model does not accept, put in without a check.
_NUMBER_NAME: dict[str, Any] = {"name": 5, "url": "http://a.example.invalid/"}
_LIST_URL: dict[str, Any] = {"name": "A", "url": ["x"]}
_ONE = RadioStation(name="Example One", url="http://one.example.invalid/stream")
_TWO = RadioStation(name="Example Two", url="https://two.example.invalid/live")
_LISTED = {
    "stations": [
        {"name": "Example One", "url": "http://one.example.invalid/stream"},
        {"name": "Example Two", "url": "https://two.example.invalid/live"},
    ]
}


class _Clock:
    """A handler that answers the capabilities and the stations.

    The capabilities are read in turn and the last one stays. Every other request
    is answered in turn too, and the last answer stays. All requests are kept.
    """

    def __init__(
        self,
        *answers: httpx.Response,
        capabilities: tuple[dict[str, Any], ...] = (LINUX_CAPABILITIES,),
    ) -> None:
        self.capabilities = list(capabilities)
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == _CAPABILITIES:
            current = self.capabilities
            return httpx.Response(
                200, json=current.pop(0) if len(current) > 1 else current[0]
            )
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def stations(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path == _PATH]


def _listed(*names: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "stations": [
                {"name": n, "url": f"http://{n}.example.invalid/"} for n in names
            ]
        },
    )


async def _get(clock: Driver) -> object:
    return await resolve(clock.client.audio.stations.get())


async def _replace(clock: Driver) -> object:
    return await resolve(clock.client.audio.stations.replace([_ONE]))


_Call = Callable[[Driver], Awaitable[object]]
_both_calls = pytest.mark.parametrize(
    ("call", "method"),
    [pytest.param(_get, "GET", id="get"), pytest.param(_replace, "PUT", id="replace")],
)


@pytest.mark.parametrize(
    "name", ["AudioStationsResource", "AsyncAudioStationsResource"]
)
def test_resource_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_resource_has_get_and_replace_only() -> None:
    methods = {
        name
        for name, member in inspect.getmembers(AudioStationsResource)
        if not name.startswith("_") and callable(member)
    }

    assert methods == {"get", "replace"}


async def test_the_stations_are_a_part_of_the_audio_resource(connect: Connect) -> None:
    clock = connect()

    assert type(clock.client.audio.stations).__name__.endswith("AudioStationsResource")


# Reading.


async def test_stations_are_read_in_the_order_of_the_clock(connect: Connect) -> None:
    handler = _Clock(_listed("zulu", "alpha"))
    clock = connect(handler, username="admin", password="pass-word")

    stations = await _get(clock)

    assert stations == [
        RadioStation(name="zulu", url="http://zulu.example.invalid/"),
        RadioStation(name="alpha", url="http://alpha.example.invalid/"),
    ]
    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.stations
    assert request.method == "GET"
    assert request.url.raw_path == b"/api/v1/audio/stations"
    assert request.read() == b""
    assert "Content-Type" not in request.headers
    assert request.headers["Authorization"].startswith("Basic ")


async def test_an_empty_list_is_read(connect: Connect) -> None:
    clock = connect(_Clock(httpx.Response(200, json={"stations": []})))

    assert await _get(clock) == []


async def test_unknown_keys_of_stations_are_kept(connect: Connect) -> None:
    answer = {"stations": [{"name": "A", "url": "http://a.invalid/", "genre": "x"}]}
    clock = connect(_Clock(httpx.Response(200, json=answer)))

    stations = await _get(clock)

    assert isinstance(stations, list)
    assert stations[0].model_extra == {"genre": "x"}


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<html></html>",
        b"[]",
        b"null",
        b"{}",
        b'{"ok":true}',
        b'{"stations":null}',
        b'{"stations":{}}',
        b'{"stations":"x"}',
        b'{"stations":[1]}',
        b'{"stations":["x"]}',
        b'{"stations":[{"name":[]}]}',
    ],
)
async def test_an_invalid_list_raises(connect: Connect, content: bytes) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await _get(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]


# Replacing.


def _station(
    index: int, name: str | None = None, url: str | None = None
) -> RadioStation:
    return RadioStation(
        name=name or f"S{index:02d}", url=url or f"http://s{index}.example.invalid/x"
    )


def _expected(stations: list[RadioStation]) -> bytes:
    return json.dumps(
        {"stations": [{"name": s.name, "url": s.url} for s in stations]},
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()


@pytest.mark.parametrize("count", [0, 1, 2, 32])
async def test_the_list_is_replaced_with_exactly_these_bodies(
    connect: Connect, count: int
) -> None:
    stations = [_station(i) for i in range(count)]
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await resolve(clock.client.audio.stations.replace(stations))  # type: ignore[func-returns-value]

    assert result is None
    assert handler.paths == [_CAPABILITIES, _PATH]
    (request,) = handler.stations
    assert (request.method, request.url.raw_path) == ("PUT", b"/api/v1/audio/stations")
    assert request.read() == _expected(stations)
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_an_empty_list_clears_the_stations(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.stations.replace([]))

    assert handler.stations[0].read() == b'{"stations":[]}'


async def test_a_tuple_is_replaced_as_well(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.stations.replace((_ONE, _TWO)))

    assert handler.stations[0].read() == _expected([_ONE, _TWO])


async def test_unknown_fields_of_a_station_are_not_sent(connect: Connect) -> None:
    station = RadioStation.model_validate(
        {"name": "A", "url": "http://a.example.invalid/", "genre": "x", "id": 4}
    )
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.stations.replace([station]))

    assert handler.stations[0].read() == (
        b'{"stations":[{"name":"A","url":"http://a.example.invalid/"}]}'
    )


async def test_a_change_after_the_call_is_not_seen(connect: Connect) -> None:
    stations = [_station(1), _station(2)]
    handler = _Clock()
    clock = connect(handler)
    expected = _expected(stations)

    await resolve(clock.client.audio.stations.replace(stations))
    stations[0].name = "changed"
    stations.append(_station(3))

    assert handler.stations[0].read() == expected


@pytest.mark.parametrize(
    "stations",
    [
        "stations",
        b"stations",
        {"name": "A", "url": "http://a.example.invalid/"},
        {"stations": []},
        None,
        5,
        {"x"},
        (s for s in [_ONE]),
        [None],
        [1],
        ["x"],
        [{"name": "A", "url": "http://a.example.invalid/"}],
        [_ONE, "x"],
        [RadioStation()],
        [RadioStation(name="A")],
        [RadioStation(url="http://a.example.invalid/")],
        [RadioStation.model_construct(**_NUMBER_NAME)],
        [RadioStation.model_construct(**_LIST_URL)],
    ],
)
async def test_what_is_not_a_list_of_stations_is_refused(
    connect: Connect, stations: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match="stations"):
        await resolve(clock.client.audio.stations.replace(stations))

    assert handler.requests == []


@pytest.mark.parametrize("field", ["name", "url"])
async def test_a_lone_surrogate_is_refused_without_naming_the_value(
    connect: Connect, field: str
) -> None:
    values = {"name": "Name", "url": "http://a.example.invalid/"}
    values[field] = values[field] + "\ud800"
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=rf"stations\[0\]\.{field}") as caught:
        await resolve(clock.client.audio.stations.replace([RadioStation(**values)]))

    assert "example" not in str(caught.value)
    assert handler.requests == []


@pytest.mark.parametrize("char", ["\t", "\n", "\r", "\x00", "\x1b", "\x1f"])
@pytest.mark.parametrize("field", ["name", "url"])
async def test_a_control_character_is_refused_without_naming_the_value(
    connect: Connect, field: str, char: str
) -> None:
    secret = f"http://tok{char}en.example.invalid/"
    values = {"name": "Name", "url": "http://a.example.invalid/"}
    values[field] = secret if field == "url" else f"Na{char}me"
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=rf"stations\[1\]\.{field}") as caught:
        await resolve(
            clock.client.audio.stations.replace([_ONE, RadioStation(**values)])
        )

    assert "tok" not in str(caught.value)
    assert "Na" not in str(caught.value)
    assert "example" not in str(caught.value)
    assert handler.requests == []


@pytest.mark.parametrize(
    "station",
    [
        RadioStation(name="N" * 24, url="http://a.example.invalid/"),
        # The clock counts characters, not bytes.
        RadioStation(name="€" * 8, url="http://a.example.invalid/ä"),
        RadioStation(name="A\x7fB", url="http://a.example.invalid/"),
        RadioStation(name="  padded  ", url="http://a.example.invalid/a b"),
        # Left to the clock, which refuses them with a field.
        RadioStation(name="N" * 25, url="http://a.example.invalid/"),
        RadioStation(name="", url="http://a.example.invalid/"),
        RadioStation(name="A", url="ftp://a.example.invalid/"),
        RadioStation(name="A", url="HTTP://a.example.invalid/"),
        RadioStation(name="A", url="http://x.invalid/" + "x" * 300),
    ],
)
async def test_everything_else_is_left_to_the_clock(
    connect: Connect, station: RadioStation
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.stations.replace([station]))

    assert handler.stations[0].read() == _expected([station])


async def test_more_than_32_stations_and_a_duplicate_name_are_left_to_the_clock(
    connect: Connect,
) -> None:
    stations = [_station(i) for i in range(33)]
    handler = _Clock()
    clock = connect(handler)

    await resolve(clock.client.audio.stations.replace([_ONE, _ONE]))
    await resolve(clock.client.audio.stations.replace(stations))

    assert [r.read() for r in handler.stations] == [
        _expected([_ONE, _ONE]),
        _expected(stations),
    ]


@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_an_invalid_answer_to_replacing_raises(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _replace(clock)


# Errors of both calls.


@_both_calls
@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (405, "methodNotAllowed", ApiError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (507, "insufficientStorage", InsufficientStorageError),
        (500, "internalError", ApiError),
    ],
)
async def test_error_answer_raises(
    connect: Connect,
    call: _Call,
    method: str,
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
    assert [r.method for r in handler.stations] == [method]


async def test_a_refused_entry_names_its_field(connect: Connect) -> None:
    body = {
        "error": {
            "code": "validationFailed",
            "message": "must not be empty",
            "field": "stations[1].name",
        }
    }
    clock = connect(_Clock(httpx.Response(422, json=body)))

    with pytest.raises(InvalidValueError) as caught:
        await _replace(clock)

    assert caught.value.field == "stations[1].name"


async def test_a_list_that_is_applied_but_not_saved_is_reported_once(
    connect: Connect,
) -> None:
    body = {
        "error": {"code": "insufficientStorage", "message": "applied, not saved yet"}
    }
    handler = _Clock(httpx.Response(507, json=body))
    clock = connect(handler)

    with pytest.raises(NotPersistedError):
        await _replace(clock)

    assert len(handler.stations) == 1


@_both_calls
async def test_a_busy_clock_is_retried_and_then_given_up_on(
    connect: Connect, call: _Call, method: str
) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    if method == "GET":
        retried = _Clock(error_answer(503, "serviceBusy"), _listed("a"))
    clock = connect(retried)

    await call(clock)

    assert len(retried.stations) == 2
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await call(other)
    assert len(busy.stations) == 3


@_both_calls
async def test_a_404_stays_a_not_found_error(
    connect: Connect, call: _Call, method: str
) -> None:
    handler = _Clock(error_answer(404, "notFound"))
    clock = connect(handler)

    with pytest.raises(NotFoundError):
        await call(clock)

    # The platform decides, so the capabilities are not read again.
    assert handler.paths == [_CAPABILITIES, _PATH]


# The platform.


@_both_calls
@pytest.mark.parametrize("answer", _REFUSED_PLATFORMS, ids=["esp32"])
async def test_the_esp32_is_refused_with_the_request_for_the_capabilities_only(
    connect: Connect, call: _Call, method: str, answer: dict[str, Any]
) -> None:
    handler = _Clock(capabilities=(answer,))
    clock = connect(handler)

    with pytest.raises(UnsupportedFeatureError) as caught:
        await call(clock)

    assert handler.paths == [_CAPABILITIES]
    assert (caught.value.feature, caught.value.platform) == (
        "the radio station list",
        "esp32",
    )
    assert (
        str(caught.value) == "the radio station list is not supported on platform esp32"
    )


@_both_calls
@pytest.mark.parametrize("answer", _ALLOWED_PLATFORMS, ids=_ALLOWED_IDS)
async def test_the_other_platforms_are_sent_to(
    connect: Connect, call: _Call, method: str, answer: dict[str, Any]
) -> None:
    handler = _Clock(
        _listed("a") if method == "GET" else ok_answer(), capabilities=(answer,)
    )
    clock = connect(handler)

    await call(clock)

    assert handler.paths == [_CAPABILITIES, _PATH]
    assert [r.method for r in handler.stations] == [method]


@_both_calls
async def test_met_capabilities_in_the_cache_cost_no_request(
    connect: Connect, call: _Call, method: str
) -> None:
    handler = _Clock(_listed("a") if method == "GET" else ok_answer())
    clock = connect(handler)

    await call(clock)
    await call(clock)

    assert handler.paths == [_CAPABILITIES, _PATH, _PATH]


@_both_calls
async def test_unmet_capabilities_in_the_cache_are_read_once_more(
    connect: Connect, call: _Call, method: str
) -> None:
    handler = _Clock(
        _listed("a") if method == "GET" else ok_answer(),
        capabilities=(ESP32_CAPABILITIES, LINUX_CAPABILITIES),
    )
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    await call(clock)

    assert handler.paths == [_CAPABILITIES, _CAPABILITIES, _PATH]


# The size of the body.


def _long_stations() -> list[RadioStation]:
    return [
        RadioStation(
            name=f"{i:02d}" + "N" * 22, url="http://a.example.invalid/" + "x" * 230
        )
        for i in range(32)
    ]


async def test_32_long_stations_are_too_large_for_the_esp32s3(connect: Connect) -> None:
    stations = _long_stations()
    handler = _Clock(capabilities=(_ESP32S3,))
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError) as caught:
        await resolve(clock.client.audio.stations.replace(stations))

    assert handler.paths == [_CAPABILITIES]
    assert "example" not in str(caught.value)
    assert "8192" in str(caught.value)


@pytest.mark.parametrize(
    "answer", [TC002_CAPABILITIES, LINUX_CAPABILITIES], ids=["tc002", "linux"]
)
async def test_32_long_stations_are_sent_to_the_larger_clocks(
    connect: Connect, answer: dict[str, Any]
) -> None:
    stations = _long_stations()
    handler = _Clock(capabilities=(answer,))
    clock = connect(handler)

    await resolve(clock.client.audio.stations.replace(stations))

    assert len(_expected(stations)) > 8192
    assert handler.stations[0].read() == _expected(stations)


# The guard of the hardware tests.

_HOST = "http://clock.invalid"
_STATIONS_PATHS = [
    "/api/v1/audio/stations",
    "/api/v1/audio/stations/",
    "/API/V1/Audio/Stations",
    "/api/v1/%61udio/stations",
    "/api/v1/audio/%73tations",
    "/api/v1/audio//stations",
    "/api/v1//audio/stations",
    "/api/v1/./audio/stations",
    "/api/v1/audio/x/../stations",
    "/api/v1/audio/stations?x=1",
    "/api/v1/audio%2fstations",
    "/api/v1/%2561udio/stations",
]
_WRITE_BODIES = [
    None,
    b"",
    b"{}",
    b'{"stations":[]}',
    b'{"stations":[{"name":"A","url":"http://a.example.invalid/"}]}',
    b'[{"name":"A","url":"http://a.example.invalid/"}]',
    b"null",
]


def _check(
    method: str,
    path: str,
    *,
    writes: bool,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> None:
    check_request(
        httpx.Request(method, f"{_HOST}{path}", content=content, headers=headers),
        writes=writes,
    )


def test_the_change_of_the_stations_is_decided_on() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F44"]

    assert (route.method, route.path) == ("PUT", "/api/v1/audio/stations")
    assert "F44" in REFUSED_FEATURES
    assert "F44" not in REVERSIBLE_FEATURES
    assert "F43" not in REFUSED_FEATURES | REVERSIBLE_FEATURES


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE", "OPTIONS"])
@pytest.mark.parametrize("content", _WRITE_BODIES)
@pytest.mark.parametrize("path", _STATIONS_PATHS)
def test_replacing_the_stations_is_refused_with_every_option(
    path: str, method: str, content: bytes | None, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_replacing_the_stations_is_refused_with_an_override_header(
    method: str, header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(
            method,
            _PATH,
            writes=writes,
            content=b'{"stations":[]}',
            headers={header: "PUT"},
        )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("path", _STATIONS_PATHS[:6])
def test_the_stations_may_be_read(method: str, path: str, writes: bool) -> None:
    _check(method, path, writes=writes)


@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("content", [b"x", b"{}", b'{"stations":[]}'])
def test_a_read_of_the_stations_with_a_body_is_refused(
    method: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, _PATH, writes=False, content=content)


def _made_reversible(monkeypatch: pytest.MonkeyPatch) -> None:
    """Put the routes that change the audio into the table of allowed changes."""
    pattern = transport._template_pattern(_PATH)
    mistaken = [
        ("PUT", pattern, "F44"),
        ("POST", transport._template_pattern("/api/v1/audio"), "F99"),
        ("POST", transport._template_pattern("/api/v1/audio/play"), "F33"),
        ("POST", transport._template_pattern("/api/v1/audio/stop"), "F34"),
    ]
    monkeypatch.setattr(
        transport, "_WRITE_ROUTES", (*transport._WRITE_ROUTES, *mistaken)
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PUT", "/api/v1/audio/stations"),
        ("PUT", "/API/V1/%41udio/Stations/"),
        ("POST", "/api/v1/audio"),
        ("POST", "/api/v1/audio/play"),
        ("POST", "/api/v1/audio/stop"),
    ],
)
def test_a_change_of_the_audio_stays_refused_even_if_it_were_reversible(
    monkeypatch: pytest.MonkeyPatch, method: str, path: str
) -> None:
    _made_reversible(monkeypatch)

    with pytest.raises(RefusedRequestError, match="never changed"):
        _check(method, path, writes=True, content=b"{}")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PUT", "/api/v1/audio/stations"),
        ("POST", "/api/v1/audio"),
        ("POST", "/api/v1/audio/play"),
        ("POST", "/api/v1/audio/stop"),
    ],
)
def test_it_is_the_rule_of_the_audio_that_refuses_them(
    monkeypatch: pytest.MonkeyPatch, method: str, path: str
) -> None:
    # Without the rule, the mistaken table would let these through.
    _made_reversible(monkeypatch)
    monkeypatch.setattr(transport, "_AUDIO_PATH", "/api/v1/nothing-here")

    _check(method, path, writes=True, content=b"{}")
