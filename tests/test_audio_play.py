"""Tests for ``audio.play`` of both clients."""

import json
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    DeviceBusyError,
    ForbiddenError,
    InvalidResponseError,
    InvalidValueError,
    NotFoundError,
    PayloadTooLargeError,
    Sound,
    UnavailableError,
)
from tests.answers import TC002_CAPABILITIES
from tests.clients import Connect, Driver, error_answer, ok_answer, resolve

_PATH = "/api/v1/audio/play"
_SECRET = "SECRET-VALUE-7731"
_MELODY = "two:d=4,o=5,b=100:16e6"


class _Clock:
    """A handler that answers every request in turn, and the last one stays."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [ok_answer()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def _body(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


async def _play(clock: Driver, sound: Any) -> object:
    return await resolve(clock.client.audio.play(sound))


# What is sent.


async def test_a_sound_is_sent_with_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, username="admin", password="pass-word")

    result = await _play(clock, Sound.file("ding", loop=True))

    assert result is None
    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == b"/api/v1/audio/play"
    assert request.read() == b'{"file":"ding","loop":true}'
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["Authorization"].startswith("Basic ")


async def test_no_capabilities_are_read_before_a_play(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _play(clock, "ding")

    assert [r.url.path for r in handler.requests] == [_PATH]


async def test_a_name_is_sent_as_the_text_it_is(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _play(clock, "ding")

    assert handler.requests[0].read() == b'"ding"'


_KINDS = [
    ("file", lambda loop: Sound.file("ding", loop=loop), "ding"),
    ("rtttl", lambda loop: Sound.rtttl(_MELODY, loop=loop), _MELODY),
    ("song", lambda loop: Sound.song("do re mi", loop=loop), "do re mi"),
    ("speech", lambda loop: Sound.speech("hello", loop=loop), "hello"),
    ("track", lambda loop: Sound.track(7, loop=loop), 7),
]


@pytest.mark.parametrize("loop", [None, True, False])
@pytest.mark.parametrize(("key", "make", "value"), _KINDS, ids=[k[0] for k in _KINDS])
async def test_every_kind_is_sent_with_its_loop(
    connect: Connect, key: str, make: Any, value: object, loop: bool | None
) -> None:
    handler = _Clock()
    clock = connect(handler)
    expected: dict[str, object] = {key: value}
    if loop is not None:
        expected["loop"] = loop

    await _play(clock, make(loop))

    assert handler.requests[0].read() == _body(expected)


@pytest.mark.parametrize(
    ("station", "expected"),
    [(Sound.station("Radio One"), "Radio One"), (Sound.station(0), 0)],
    ids=["name", "position"],
)
async def test_a_station_is_sent_alone_without_loop(
    connect: Connect, station: Sound, expected: object
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _play(clock, station)

    assert handler.requests[0].read() == _body({"station": expected})


@pytest.mark.parametrize("name", ["Radio One", 0, 3])
async def test_a_bare_station_is_sent_as_a_station_object(
    connect: Connect, name: str | int
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _play(clock, Sound.station(name))

    assert handler.requests[0].read() == _body({"station": name})


_LISTS = [
    (["ding"], ["ding"]),
    (["ding", Sound.rtttl(_MELODY)], ["ding", {"rtttl": _MELODY}]),
    (
        ["a", Sound.track(1, loop=True), Sound.speech("hi"), "d"],
        ["a", {"track": 1, "loop": True}, {"speech": "hi"}, "d"],
    ),
    (("a", Sound.song("x")), ["a", {"song": "x"}]),
    ((Sound.file("a"),), [{"file": "a"}]),
]


@pytest.mark.parametrize(("sounds", "expected"), _LISTS)
async def test_a_list_is_sent_as_a_list(
    connect: Connect, sounds: Any, expected: list[object]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _play(clock, sounds)

    assert handler.requests[0].read() == _body(expected)


async def test_a_play_of_a_list_with_four_kinds_sends_one_request(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _play(clock, [Sound.file("a"), Sound.rtttl(_MELODY), "b", Sound.track(2)])

    assert len(handler.requests) == 1


# What is refused before anything is sent.

_REFUSED = [
    ("none", None),
    ("empty text", ""),
    ("empty list", []),
    ("empty tuple", ()),
    ("five entries", [_SECRET] * 5),
    ("nested list", [_SECRET, [_SECRET]]),
    ("number entry", [_SECRET, 5]),
    ("number", 5),
    ("bool", True),
    ("bytes", _SECRET.encode()),
    ("mapping", {"file": _SECRET}),
    ("none entry", [None]),
    ("station in a list", [_SECRET, Sound.station(_SECRET)]),
    ("station first in a list", [Sound.station(0), "a"]),
    ("set", {_SECRET}),
]


@pytest.mark.parametrize(("label", "sound"), _REFUSED, ids=[r[0] for r in _REFUSED])
async def test_a_bad_sound_is_refused_and_nothing_is_sent(
    connect: Connect, label: str, sound: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError) as caught:
        await _play(clock, sound)

    assert handler.requests == []
    assert _SECRET not in str(caught.value)


async def test_the_refusal_of_nothing_has_its_own_message(connect: Connect) -> None:
    clock = connect(_Clock())

    for nothing in (None, ""):
        with pytest.raises(ValueError) as caught:
            await _play(clock, nothing)
        assert str(caught.value) == "a sound to play is needed"


async def test_a_list_that_was_changed_in_place_is_checked_again(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    sounds: list[Any] = ["a", "b"]
    sounds.extend(["c", "d", "e"])

    with pytest.raises(ValueError, match="1 to 4"):
        await _play(clock, sounds)
    sounds.append(Sound.station("x"))
    del sounds[3:5]
    with pytest.raises(ValueError, match="station"):
        await _play(clock, sounds)

    assert handler.requests == []


async def test_a_list_that_is_changed_after_the_call_is_not_seen(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    sounds: list[Any] = ["a", Sound.file("b")]

    await _play(clock, sounds)
    sounds.append("c")
    sounds[0] = "changed"

    assert handler.requests[0].read() == _body(["a", {"file": "b"}])
    assert sounds == ["changed", Sound.file("b"), "c"]


async def test_a_list_that_is_changed_before_the_call_is_seen(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)
    sounds: list[Any] = ["a"]
    sounds.append("b")

    await _play(clock, sounds)

    assert handler.requests[0].read() == _body(["a", "b"])


# Errors of the clock.


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidJson", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (415, "unsupportedMediaType", ApiError),
        (422, "validationFailed", InvalidValueError),
        (503, "unavailable", UnavailableError),
        (500, "internalError", ApiError),
    ],
)
async def test_an_error_answer_raises_and_is_sent_once(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    handler = _Clock(error_answer(status, code))
    clock = connect(handler)

    with pytest.raises(expected) as caught:
        await _play(clock, "ding")

    assert type(caught.value) is expected
    assert (caught.value.status, caught.value.code) == (status, code)
    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_refused_field_of_an_entry_is_named(connect: Connect) -> None:
    body = {
        "error": {
            "code": "validationFailed",
            "message": "invalid name",
            "field": "[1].file",
        }
    }
    clock = connect(_Clock(httpx.Response(422, json=body)))

    with pytest.raises(InvalidValueError) as caught:
        await _play(clock, ["a", ""])

    assert caught.value.field == "[1].file"


async def test_a_clock_without_audio_is_not_retried(connect: Connect) -> None:
    body = {"error": {"code": "unavailable", "message": "no sound output"}}
    handler = _Clock(httpx.Response(503, json=body))
    clock = connect(handler)

    with pytest.raises(UnavailableError):
        await _play(clock, "ding")

    assert len(handler.requests) == 1
    assert clock.sleeps == []


async def test_a_busy_clock_is_retried_and_then_given_up_on(connect: Connect) -> None:
    retried = _Clock(error_answer(503, "serviceBusy"), ok_answer())
    clock = connect(retried)

    await _play(clock, "ding")

    assert len(retried.requests) == 2
    assert len(clock.sleeps) == 1

    busy = _Clock(error_answer(503, "serviceBusy"))
    other = connect(busy, max_retries=2)
    with pytest.raises(DeviceBusyError):
        await _play(other, "ding")
    assert len(busy.requests) == 3


@pytest.mark.parametrize(
    "content",
    [b"", b"<html></html>", b"[]", b"{}", b'{"ok":false}', b'{"ok":1}'],
)
async def test_an_invalid_answer_raises(connect: Connect, content: bytes) -> None:
    handler = _Clock(httpx.Response(200, content=content))
    clock = connect(handler)

    with pytest.raises(InvalidResponseError):
        await _play(clock, "ding")

    assert len(handler.requests) == 1


async def test_a_body_of_more_than_2_mib_is_refused_before_it_is_sent(
    connect: Connect,
) -> None:
    handler = _Clock(httpx.Response(200, json=TC002_CAPABILITIES), ok_answer())
    clock = connect(handler)

    with pytest.raises(PayloadTooLargeError):
        await _play(clock, "a" * (2 * 1024 * 1024 + 1))

    assert [r.url.path for r in handler.requests] == ["/api/v1/capabilities"]
