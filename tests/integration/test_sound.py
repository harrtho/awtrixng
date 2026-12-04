"""Tests of the sound of a request against awtrix-linux.

awtrix-linux has no audio output, so nothing is played, and only the checks of
the body can be seen. A body that passes them is answered with 503, as no sound
can be played, and a body that does not is answered with 422. The tests send
sounds to ``audio/play``, which changes nothing on the clock. What a clock does
with a sound that it can play is not looked at, and it is for the hardware
checks.
"""

from typing import Any

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    InvalidValueError,
    RequestModel,
    Sound,
    SoundInput,
    UnavailableError,
)
from awtrixng._requests.base import Operation, parse_ok
from awtrixng.models.base import _wire_dump
from tests.clients import resolve


class _Play(RequestModel):
    """Stand-in for the body of ``audio/play``, which the library does not have yet."""

    sound: SoundInput


def _play(body: object) -> Operation[None]:
    return Operation(
        method="POST", path="/api/v1/audio/play", json_body=body, parse=parse_ok
    )


def _sent(sound: SoundInput) -> object:
    return _wire_dump(_Play(sound=sound))["sound"]


async def _is_unavailable(
    clock: AwtrixClient | AsyncAwtrixClient, body: object
) -> None:
    with pytest.raises(UnavailableError) as error:
        await resolve(clock._send(_play(body)))
    assert error.value.status == 503


async def _is_refused(
    clock: AwtrixClient | AsyncAwtrixClient, body: object
) -> InvalidValueError:
    with pytest.raises(InvalidValueError) as error:
        await resolve(clock._send(_play(body)))
    return error.value


@pytest.mark.parametrize(
    "sound",
    [
        "ding",
        "Script/name",
        Sound.file("ding"),
        Sound.file("ding", loop=True),
        Sound.file("ding", loop=False),
        Sound.rtttl("a:d=4,o=5,b=100:c"),
        Sound.rtttl("a:d=4,o=5,b=100:c", loop=True),
        Sound.song("x"),
        Sound.speech("Hello"),
        Sound.track(1),
        Sound.track(2999),
        Sound.station("jazz"),
        Sound.station(0),
        ["a", "b"],
        ("a", Sound.file("b"), Sound.track(2), Sound.speech("c")),
        [Sound.file("a", loop=True)],
    ],
)
async def test_a_valid_sound_passes_the_check_of_the_body(
    clock: AwtrixClient | AsyncAwtrixClient, sound: SoundInput
) -> None:
    await _is_unavailable(clock, _sent(sound))


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ([], None),
        (["a", "b", "c", "d", "e"], None),
        ([["a"]], "[0]"),
        ([5], "[0]"),
        ([{"station": "x"}], "[0].station"),
        (["a", {"station": "x"}], "[1].station"),
        ({"track": True}, "track"),
        ({"track": 0}, "track"),
        ({"file": 5}, "file"),
        ({"rtttl": 5}, "rtttl"),
        ({"station": True}, "station"),
        ({"station": "x", "loop": True}, "loop"),
        ({"file": "a", "loop": 1}, "loop"),
        ({"file": "a", "rtttl": "b"}, "file"),
        ({"nextBar": True}, None),
        (5, None),
        (None, None),
    ],
)
async def test_a_sound_that_is_refused_here_is_refused_by_the_clock(
    clock: AwtrixClient | AsyncAwtrixClient, body: Any, field: str | None
) -> None:
    error = await _is_refused(clock, body)

    assert error.field == field


@pytest.mark.parametrize(
    "sound",
    [Sound.track(0), Sound.track(3000), Sound.track(4294967297), Sound.station(-1)],
)
async def test_a_number_that_is_left_to_the_clock_is_refused_by_it(
    clock: AwtrixClient | AsyncAwtrixClient, sound: Sound
) -> None:
    error = await _is_refused(clock, _sent(sound))

    assert error.field in {"track", "station"}


@pytest.mark.parametrize(
    "sound",
    [
        Sound.file(""),
        Sound.file("a b"),
        Sound.file("a" * 33),
        "",
        Sound.speech(""),
        Sound.speech("a" * 513),
        Sound.rtttl("a" * 513),
        Sound.station(""),
        ["a", ""],
    ],
)
async def test_a_text_that_is_left_to_the_clock_is_refused_by_it(
    clock: AwtrixClient | AsyncAwtrixClient, sound: SoundInput
) -> None:
    await _is_refused(clock, _sent(sound))
