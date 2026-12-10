"""Tests of ``audio.play`` and ``audio.stop`` against awtrix-linux.

awtrix-linux has no audio output and reports every audio flag as false, so no
sound is played or heard. Only what the program answers was seen: a sound that
passes the checks is answered with 503, and the message names what is missing.
The messages were seen on awtrix-linux 1.3.0, not on a clock. A play that a real
clock could carry out is never sent: the module fails before any test if the
target reports an audio flag as true.

The program answered 503 and not 404 for a file and a station that do not exist,
so no test here expects a 404. No answer to a content type that is not JSON was
a 415 either.

Nothing here changes the clock: ``audio/play`` is refused and ``audio/stop``
stops nothing, and the audio state is read before and after.
"""

from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    InvalidValueError,
    Sound,
    SoundInput,
    UnavailableError,
)
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient


@pytest.fixture(scope="module", autouse=True)
def _has_no_audio(linux_url: str) -> None:
    """Fail unless the target reports every audio flag as false.

    A target with audio would make a noise, so no test of this module runs then.
    """
    try:
        flags = (
            httpx.get(f"{linux_url}/api/v1/capabilities", timeout=10)
            .json()
            .get("audio")
        )
    except (httpx.HTTPError, ValueError, AttributeError):
        pytest.fail(
            "the capabilities of the target cannot be read, so nothing is played"
        )
    if not isinstance(flags, dict) or not flags:
        pytest.fail("the target reports no audio flags, so nothing is played")
    on = sorted(name for name, value in flags.items() if value is not False)
    if on:
        pytest.fail(f"the target has audio, so nothing is played: {on}")


def _count_requests(clock: _Clock, monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Return a list that gets one entry for every request that the clock sends."""
    sent: list[object] = []
    original = clock._http.request

    def counting(*args: Any, **kwargs: Any) -> Any:
        sent.append(kwargs.get("url"))
        return original(*args, **kwargs)

    monkeypatch.setattr(clock._http, "request", counting)
    return sent


async def _unavailable(clock: _Clock, sound: SoundInput) -> UnavailableError:
    with pytest.raises(UnavailableError) as error:
        await resolve(clock.audio.play(sound))
    return error.value


@pytest.mark.parametrize(
    ("sound", "message"),
    [
        ("ding", "no sound output"),
        (Sound.file("ding"), "no sound output"),
        (Sound.file("ding", loop=True), "no sound output"),
        (Sound.file("doesnotexist"), "no sound output"),
        (Sound.file("Script/ding"), "no MP3 output"),
        (Sound.file("http://x.invalid/a.mp3"), "no URL playback"),
        ("http://x.invalid/a.mp3", "no URL playback"),
        (Sound.rtttl("two:d=4,o=5,b=100:16e6"), "no melody output"),
        (Sound.rtttl("two:d=4,o=5,b=100:16e6", loop=True), "no melody output"),
        (Sound.song("do re mi"), "no synthesizer"),
        (Sound.speech("hello"), "no text-to-speech"),
        (Sound.track(1), "no DFPlayer"),
        (Sound.station("Nope"), "no audio output"),
        (Sound.station(0), "no audio output"),
        (Sound.station(99), "no audio output"),
        (["ding"], "no sound output"),
        (["ding", Sound.rtttl("two:d=4,o=5,b=100:16e6")], "nothing playable"),
        (["a", "b", "c", "d"], "nothing playable"),
    ],
)
async def test_a_sound_is_answered_with_what_the_clock_lacks(
    clock: _Clock, sound: SoundInput, message: str
) -> None:
    error = await _unavailable(clock, sound)

    assert (error.status, error.code, error.message) == (503, "unavailable", message)


@pytest.mark.parametrize(
    ("sound", "field"),
    [
        (["a", Sound.file("")], "[1].file"),
        ([Sound.file("")], "[0].file"),
        (["a", ""], "[1].file"),
        (["a", Sound.file("a b")], "[1].file"),
        (["a", Sound.speech("")], "[1].speech"),
        (["a", Sound.track(0)], "[1].track"),
    ],
)
async def test_a_sound_that_the_clock_refuses_names_the_field(
    clock: _Clock, sound: SoundInput, field: str
) -> None:
    with pytest.raises(InvalidValueError) as error:
        await resolve(clock.audio.play(sound))

    assert error.value.field == field


@pytest.mark.parametrize("nothing", [None, "", [], ["a"] * 5, [["a"]], 5, True])
async def test_a_play_that_the_library_refuses_sends_nothing(
    clock: _Clock, nothing: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = await resolve(clock.audio.state())
    sent = _count_requests(clock, monkeypatch)

    with pytest.raises(ValueError):
        await resolve(clock.audio.play(nothing))  # type: ignore[arg-type]

    assert sent == []
    assert await resolve(clock.audio.state()) == before


async def test_the_audio_state_is_the_same_after_a_play_and_a_stop(
    clock: _Clock,
) -> None:
    before = await resolve(clock.audio.state())

    await _unavailable(clock, Sound.rtttl("two:d=4,o=5,b=100:16e6", loop=True))
    for group in (None, "alert", "app", "radio"):
        await resolve(clock.audio.stop(group))

    assert await resolve(clock.audio.state()) == before
    assert before.alert is not None
    assert (before.alert.playing, before.alert.name, before.alert.error) == (
        False,
        "",
        "",
    )


@pytest.mark.parametrize("group", [None, "alert", "app", "radio"])
async def test_a_stop_is_answered_with_success(
    clock: _Clock, group: str | None
) -> None:
    assert await resolve(clock.audio.stop(group)) is None  # type: ignore[func-returns-value,arg-type]
