"""Tests of the audio state and the radio stations against awtrix-linux.

They read the audio state and the list of stations, and replace the list. Every
test that changes the list reads it first and puts it back in a ``finally``
block, also if the list has become unreadable. The tests never play or stop
anything: no route of the sound is used.

What these tests show was observed on awtrix-linux, not seen on a clock. The
quirks (a plain array and a missing content type are accepted, a control
character makes the list unreadable) are those of the probes of I35. The test of
a folder that cannot be written starts a container of its own, as it changes the
rights of the folder of the program (its restart policy is harmless here, as
nothing restarts it).

The tests that change the list carry the comment ``WRITE``, as a convention of
this folder: they change the list of the clock in ``AWTRIX_LINUX_URL`` and put it
back, or change a container of their own.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AudioState,
    AwtrixClient,
    InvalidResponseError,
    InvalidValueError,
    NotPersistedError,
    RadioStation,
)
from tests.clients import resolve
from tests.integration.containers import docker, start_container
from tests.integration.guard import check_target
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/audio/stations"
_JSON = {"Content-Type": "application/json"}


def _station(name: str, url: str | None = None) -> RadioStation:
    return RadioStation(
        name=name, url=url or f"http://{name.lower()}.example.invalid/s"
    )


def _raw_put(url: str, **options: Any) -> httpx.Response:
    """Send a PUT to the stations without the library."""
    return httpx.put(url + _PATH, timeout=5, **options)


def _pairs(stations: list[RadioStation]) -> list[tuple[str | None, str | None]]:
    return [(station.name, station.url) for station in stations]


async def _stations(clock: _Clock) -> list[RadioStation]:
    return await resolve(clock.audio.stations.get())


async def _replace(clock: _Clock, stations: list[RadioStation]) -> None:
    await resolve(clock.audio.stations.replace(stations))


@pytest.fixture
async def snapshot(clock: _Clock) -> AsyncIterator[list[RadioStation]]:
    """Return the stations that the clock has, and put them back afterwards.

    The list is replaced by what was read, whatever the test left. If the list
    cannot be read at the start (a control character in it makes it invalid
    JSON), it is taken as empty and replaced by an empty one at the end. Only the
    name and the URL are put back: a field of a station that the library does not
    send is not restored, and a restore that the clock refuses raises its error.
    """
    try:
        before = await _stations(clock)
    except InvalidResponseError:
        before = []
    try:
        yield before
    finally:
        await _replace(clock, before)


async def test_the_audio_state_is_read(clock: _Clock) -> None:
    state = await resolve(clock.audio.state())

    assert isinstance(state, AudioState)
    assert unknown_fields(state) == []
    assert state.radio is not None
    assert isinstance(state.radio.playing, bool)
    assert isinstance(state.radio.station, str)
    assert isinstance(state.radio.underruns, int)
    assert isinstance(state.radio.buffer_bytes, int)
    assert state.app is not None
    assert isinstance(state.app.playing, bool)
    assert state.alert is not None
    assert isinstance(state.alert.error, str)
    assert state.stations is not None


async def test_the_stations_are_read(clock: _Clock) -> None:
    stations = await _stations(clock)
    state = await resolve(clock.audio.state())

    assert unknown_fields(stations) == []
    assert all(isinstance(station, RadioStation) for station in stations)
    assert state.stations == stations


async def test_the_stations_are_replaced_and_read_back(
    clock: _Clock, snapshot: list[RadioStation]
) -> None:
    # WRITE: replaces the stations of the clock, which are put back afterwards.
    wanted = [_station("Alpha"), _station("Beta", "https://beta.example.invalid/s")]

    await _replace(clock, wanted)

    assert _pairs(await _stations(clock)) == _pairs(wanted)
    state = await resolve(clock.audio.state())
    assert state.stations == await _stations(clock)


async def test_the_whole_list_is_replaced(
    clock: _Clock, snapshot: list[RadioStation]
) -> None:
    # WRITE: see above.
    await _replace(clock, [_station("One"), _station("Two")])

    await _replace(clock, [_station("Three")])

    assert [station.name for station in await _stations(clock)] == ["Three"]


async def test_an_empty_list_clears_the_stations(
    clock: _Clock, snapshot: list[RadioStation]
) -> None:
    # WRITE: see above.
    await _replace(clock, [_station("One")])

    await _replace(clock, [])
    assert await _stations(clock) == []
    # Clearing an empty list is no error.
    await _replace(clock, [])

    assert (await resolve(clock.audio.state())).stations == []


async def test_the_clock_lists_the_stations_in_alphabetical_order(
    clock: _Clock, snapshot: list[RadioStation]
) -> None:
    # WRITE: see above.
    names = ["Zulu", "alpha", "Mike", "Beta", "10", "9", "_x"]

    await _replace(clock, [_station(name) for name in names])

    # Seen on awtrix-linux: not case-sensitive, numbers in their natural numeric
    # order (9 before 10), and the underscore before the letters.
    assert [station.name for station in await _stations(clock)] == [
        "9",
        "10",
        "_x",
        "alpha",
        "Beta",
        "Mike",
        "Zulu",
    ]


async def test_what_the_clock_accepts_is_read_back_unchanged(
    clock: _Clock, snapshot: list[RadioStation]
) -> None:
    # WRITE: see above.
    wanted = [
        _station("N" * 24, "http://a.example.invalid/" + "x" * 230),
        _station("€" * 8, "http://a.example.invalid/ä?token=a&b=c#f"),
        _station("  padded  ", "https://user:pw@a.example.invalid:8000/a b"),
        # DEL is no control character for JSON, and was read back unchanged.
        _station("A\x7fB"),
    ]

    await _replace(clock, wanted)

    assert sorted(_pairs(await _stations(clock))) == sorted(_pairs(wanted))


async def test_32_stations_are_taken_and_33_are_not(
    clock: _Clock, snapshot: list[RadioStation]
) -> None:
    # WRITE: see above.
    stations = [_station(f"S{number:02d}") for number in range(33)]

    await _replace(clock, stations[:32])
    with pytest.raises(InvalidValueError) as caught:
        await _replace(clock, stations)

    assert caught.value.field == "stations"
    assert len(await _stations(clock)) == 32


@pytest.mark.parametrize(
    ("bad", "field"),
    [
        (RadioStation(name="N" * 25, url="http://a.example.invalid/"), "name"),
        (RadioStation(name="", url="http://a.example.invalid/"), "name"),
        (RadioStation(name="A", url="ftp://a.example.invalid/"), "url"),
        (RadioStation(name="A", url="HTTP://a.example.invalid/"), "url"),
        (RadioStation(name="A", url="http://a.example.invalid/" + "x" * 240), "url"),
        (RadioStation(name="A", url=""), "url"),
        (RadioStation(name="A", url=" http://a.example.invalid/"), "url"),
    ],
    ids=[
        "long-name",
        "empty-name",
        "ftp",
        "upper-scheme",
        "long-url",
        "empty-url",
        "leading-space-url",
    ],
)
async def test_a_refused_entry_names_its_field_and_changes_nothing(
    clock: _Clock, snapshot: list[RadioStation], bad: RadioStation, field: str
) -> None:
    # WRITE: see above.
    good = [_station("Good")]
    await _replace(clock, good)

    with pytest.raises(InvalidValueError) as caught:
        await _replace(clock, [_station("First"), bad])

    assert caught.value.field == f"stations[1].{field}"
    assert _pairs(await _stations(clock)) == _pairs(good)


async def test_a_name_that_is_used_twice_is_refused(
    clock: _Clock, snapshot: list[RadioStation]
) -> None:
    # WRITE: see above.
    with pytest.raises(InvalidValueError) as caught:
        await _replace(clock, [_station("A"), _station("A", "http://b.invalid/s")])

    assert caught.value.field == "stations[1].name"
    # Names that differ in case only, and urls that are the same, are taken.
    await _replace(
        clock,
        [_station("A", "http://a.invalid/s"), _station("a", "http://a.invalid/s")],
    )
    assert len(await _stations(clock)) == 2


@pytest.mark.parametrize("field", ["name", "url"])
async def test_a_control_character_is_refused_before_it_is_sent(
    clock: _Clock, snapshot: list[RadioStation], field: str
) -> None:
    # WRITE: see above. The clock accepts a tab in a name and in a URL, and then
    # answers with a list that is no JSON, see the test of the raw request below.
    before = await _stations(clock)
    values = {"name": "AB", "url": "http://a.invalid/s"}
    values[field] = values[field][:1] + "\t" + values[field][1:]

    with pytest.raises(ValueError, match=rf"stations\[0\]\.{field}"):
        await _replace(clock, [RadioStation(**values)])

    assert await _stations(clock) == before


_SECRET = "token-1234"


@pytest.mark.parametrize(
    "station",
    [
        # The URL is secret and the name is refused by the clock.
        RadioStation(name="N" * 25, url=f"http://{_SECRET}.example.invalid/s"),
        # The name is secret and the URL is refused by the clock.
        RadioStation(name=_SECRET, url=f"ftp://{_SECRET}.example.invalid/s"),
        # Refused by the library before anything is sent.
        RadioStation(name=_SECRET, url=f"http://{_SECRET}.invalid/\ts"),
    ],
    ids=["secret-url", "secret-name", "local"],
)
async def test_a_message_names_no_station(
    clock: _Clock, snapshot: list[RadioStation], station: RadioStation
) -> None:
    # WRITE: see above.
    with pytest.raises((InvalidValueError, ValueError)) as caught:
        await _replace(clock, [station])

    error = caught.value
    for text in (str(error), repr(error), repr(error.args), str(vars(error))):
        assert _SECRET not in text


# Quirks of awtrix-linux, sent without the library. They were seen in the probes
# of I35 and are tested so that a change of the program is noticed.


async def test_a_plain_array_and_a_missing_content_type_are_accepted(
    clock: _Clock, snapshot: list[RadioStation], linux_url: str
) -> None:
    # WRITE: see above.
    plain = _raw_put(
        linux_url,
        json=[{"name": "Plain", "url": "http://plain.invalid/s"}],
    )
    assert plain.status_code == 200
    assert [s.name for s in await _stations(clock)] == ["Plain"]

    untyped = _raw_put(
        linux_url,
        content=b'{"stations":[{"name":"Untyped","url":"http://untyped.invalid/s"}]}',
    )
    assert untyped.status_code == 200
    assert [s.name for s in await _stations(clock)] == ["Untyped"]


async def test_a_control_character_makes_the_list_unreadable_until_it_is_replaced(
    clock: _Clock, snapshot: list[RadioStation], linux_url: str
) -> None:
    # WRITE: see above. The library refuses such a name, so it is sent raw.
    answer = _raw_put(
        linux_url,
        json={"stations": [{"name": "A\tB", "url": "http://a.invalid/s"}]},
        headers=_JSON,
    )
    assert answer.status_code == 200

    with pytest.raises(InvalidResponseError):
        await _stations(clock)
    with pytest.raises(InvalidResponseError):
        await resolve(clock.audio.state())

    # Replacing the list repairs it.
    await _replace(clock, [])
    assert await _stations(clock) == []


# A folder that cannot be written, in a container of its own.


@pytest.fixture(params=["sync", "async"])
async def read_only_clock(
    request: pytest.FixtureRequest,
) -> AsyncIterator[tuple[str, _Clock]]:
    """Return the name of a container of its own and a client of it."""
    with start_container("awtrixng-audio-test") as container:
        url = container.wait_until_answering()
        check_target(url, allow_remote=False)
        if request.param == "sync":
            with AwtrixClient(url) as sync_client:
                yield container.name, sync_client
        else:
            async with AsyncAwtrixClient(url) as async_client:
                yield container.name, async_client


async def test_a_list_that_cannot_be_saved_is_applied_and_reported(
    read_only_clock: tuple[str, _Clock],
) -> None:
    # WRITE: changes the rights of the data folder of a container of its own.
    name, clock = read_only_clock
    wanted = [_station("Kept")]
    docker("exec", name, "chmod", "555", "/data")
    try:
        with pytest.raises(NotPersistedError) as caught:
            await _replace(clock, wanted)
        assert (caught.value.status, caught.value.code) == (507, "insufficientStorage")
        # The change is applied anyway.
        assert _pairs(await _stations(clock)) == _pairs(wanted)
        with pytest.raises(InvalidValueError):
            # A refused entry is still refused first.
            await _replace(clock, [RadioStation(name="", url="http://a.invalid/s")])
    finally:
        docker("exec", name, "chmod", "755", "/data")

    await _replace(clock, wanted)
    assert _pairs(await _stations(clock)) == _pairs(wanted)
