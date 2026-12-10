"""Tests of ``audio.melodies`` against awtrix-linux.

They list, save and delete melodies, and never play anything: no route of the
sound is used, and the audio state is compared before and after.

What these tests show was observed on awtrix-linux, not seen on a clock. A test
on the shared program saves melodies whose names begin with ``it37`` and removes
every melody that was not there before, in a ``finally`` block, so that none is
left. The tests that need a program of their own (an empty list, a restart, a
folder that cannot be written) start a container, as they restart it or change
the rights of its folder. The test of a name that is taken uploads an MP3 and
removes it again.

The tests that change the clock carry the comment ``WRITE``, as a convention of
this folder: they change the clock in ``AWTRIX_LINUX_URL`` and put it back, or
change a container of their own.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    ConflictError,
    InsufficientStorageError,
    InvalidValueError,
    MelodyList,
    NotFoundError,
)
from tests.clients import resolve
from tests.integration.containers import Container, docker, start_container
from tests.integration.guard import check_target
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/audio/melodies"
_TEXT = "d=4,o=5,b=100:e,c"
_PREFIX = "it37"


async def _list(clock: _Clock) -> MelodyList:
    return await resolve(clock.audio.melodies.list())


async def _names(clock: _Clock) -> list[str]:
    return [m.name for m in (await _list(clock)).melodies if m.name is not None]


async def _stored(clock: _Clock, name: str) -> str | None:
    for melody in (await _list(clock)).melodies:
        if melody.name == name:
            return melody.rtttl
    return None


async def _save(clock: _Clock, name: str, rtttl: str = _TEXT) -> bool:
    return await resolve(clock.audio.melodies.save(name, rtttl))


async def _delete(clock: _Clock, name: str) -> None:
    await resolve(clock.audio.melodies.delete(name))


def _http(method: str, url: str | httpx.URL, **options: Any) -> httpx.Response:
    """Send a request without the library."""
    return httpx.request(method, url, timeout=10, **options)


@pytest.fixture
async def melodies(clock: _Clock) -> AsyncIterator[_Clock]:
    """Return the client, and remove every melody that the test left."""
    before = set(await _names(clock))
    try:
        yield clock
    finally:
        # A delete that fails does not stop the others; the errors are raised at
        # the end.
        errors: list[Exception] = []
        for name in await _names(clock):
            if name not in before:
                try:
                    await _delete(clock, name)
                except Exception as error:  # noqa: BLE001
                    errors.append(error)
        if errors:
            raise ExceptionGroup("melodies were left on the clock", errors)


@pytest.fixture(params=["sync", "async"])
async def own_clock(
    request: pytest.FixtureRequest,
) -> AsyncIterator[tuple[Container, _Clock]]:
    """Return a container of its own and a client of it."""
    with start_container("awtrixng-melodies-test") as container:
        url = container.wait_until_answering()
        check_target(url, allow_remote=False)
        if request.param == "sync":
            with AwtrixClient(url) as sync_client:
                yield container, sync_client
        else:
            async with AsyncAwtrixClient(url) as async_client:
                yield container, async_client


# Reading.


async def test_the_melodies_are_read(clock: _Clock) -> None:
    result = await _list(clock)

    assert isinstance(result, MelodyList)
    assert unknown_fields(result) == []
    assert isinstance(result.used_bytes, int)
    assert isinstance(result.total_bytes, int)
    assert result.total_bytes >= result.used_bytes
    assert all(isinstance(m.rtttl, str) and m.valid for m in result.melodies)


async def test_a_new_clock_has_no_melodies(
    own_clock: tuple[Container, _Clock],
) -> None:
    _, clock = own_clock

    result = await _list(clock)

    assert result.melodies == []
    assert unknown_fields(result) == []
    assert isinstance(result.used_bytes, int)
    assert isinstance(result.total_bytes, int)


# Saving and deleting.


async def test_a_melody_is_saved_listed_replaced_and_deleted(
    melodies: _Clock,
) -> None:
    # WRITE: saves a melody, which is removed afterwards.
    name = f"{_PREFIX}-main"
    audio_before = await resolve(melodies.audio.state())
    used_before = (await _list(melodies)).used_bytes

    assert await _save(melodies, name) is True
    listed = [m for m in (await _list(melodies)).melodies if m.name == name]
    assert len(listed) == 1
    (melody,) = listed
    assert melody.rtttl == f"{name}:{_TEXT}"
    assert melody.size_bytes == len(f"{name}:{_TEXT}")
    assert melody.notes == 2
    assert melody.duration_ms == 1200
    assert melody.valid is True
    assert melody.error is None
    assert melody.index is None
    assert unknown_fields(melody) == []

    assert await _save(melodies, name, "d=8,o=6,b=120:g") is False
    assert await _stored(melodies, name) == f"{name}:d=8,o=6,b=120:g"
    assert (await _names(melodies)).count(name) == 1

    await _delete(melodies, name)
    assert name not in await _names(melodies)
    assert (await _list(melodies)).used_bytes == used_before
    # Nothing was played.
    assert await resolve(melodies.audio.state()) == audio_before


@pytest.mark.parametrize(
    ("text", "stored"),
    [
        ("d=4,o=5,b=100:e,c", "{n}:d=4,o=5,b=100:e,c"),
        ("title:d=4,o=5,b=100:e,c", "{n}:d=4,o=5,b=100:e,c"),
        (":d=4,o=5,b=100:e,c", "{n}:d=4,o=5,b=100:e,c"),
    ],
    ids=["two-part", "three-part", "empty-title"],
)
async def test_the_name_becomes_the_title(
    melodies: _Clock, text: str, stored: str
) -> None:
    # WRITE: saves a melody, which is removed afterwards.
    name = f"{_PREFIX}-title"

    await _save(melodies, name, text)

    assert await _stored(melodies, name) == stored.format(n=name)


async def test_whitespace_in_the_notes_keeps_the_list_readable(
    melodies: _Clock,
) -> None:
    # WRITE: saves melodies, which are removed afterwards.
    await _save(melodies, f"{_PREFIX}-tab", "d=4,o=5,b=100:e,\tc")
    await _save(melodies, f"{_PREFIX}-lf", "d=4,o=5,b=100:e,\nc")

    result = await _list(melodies)

    stored = {m.name: m for m in result.melodies}
    assert stored[f"{_PREFIX}-tab"].rtttl == f"{_PREFIX}-tab:d=4,o=5,b=100:e,\tc"
    assert stored[f"{_PREFIX}-lf"].rtttl == f"{_PREFIX}-lf:d=4,o=5,b=100:e,\nc"
    assert stored[f"{_PREFIX}-tab"].valid is True
    assert stored[f"{_PREFIX}-lf"].valid is True


async def test_a_melody_that_is_not_there_is_not_found(melodies: _Clock) -> None:
    # WRITE: saves a melody, which is removed afterwards.
    name = f"{_PREFIX}-gone"
    await _save(melodies, name)
    await _delete(melodies, name)

    for unknown in (name, f"{_PREFIX}-nosuch"):
        with pytest.raises(NotFoundError) as caught:
            await _delete(melodies, unknown)
        assert (caught.value.status, caught.value.code) == (404, "notFound")


async def test_a_name_of_the_longest_length_is_saved(
    melodies: _Clock,
) -> None:
    # WRITE: saves melodies, which are removed afterwards.
    longest = _PREFIX + "x" * (24 - len(_PREFIX))
    assert len(longest) == 24

    await _save(melodies, longest)

    assert longest in await _names(melodies)
    assert await _stored(melodies, longest) == f"{longest}:{_TEXT}"


async def test_names_are_case_sensitive(melodies: _Clock) -> None:
    # WRITE: saves melodies, which are removed afterwards.
    await _save(melodies, f"{_PREFIX}-Case")
    assert await _save(melodies, f"{_PREFIX}-case") is True

    assert {f"{_PREFIX}-Case", f"{_PREFIX}-case"} <= set(await _names(melodies))


@pytest.mark.parametrize("name", ["a" * 25, "a b", "a.b", "ä"])
async def test_a_name_that_the_library_refuses_is_refused_by_the_clock_too(
    melodies: _Clock, linux_url: str, name: str
) -> None:
    with pytest.raises(ValueError, match="name"):
        await _save(melodies, name)

    # The clock agrees. The name is put into the path as it is encoded.
    encoded = httpx.URL(f"{linux_url}{_PATH}/").join(name.replace(" ", "%20"))
    answer = _http("PUT", encoded, json={"rtttl": _TEXT})

    assert answer.status_code == 422
    assert answer.json()["error"]["field"] == "name"
    assert name not in await _names(melodies)


async def test_an_empty_name_is_not_a_melody(melodies: _Clock, linux_url: str) -> None:
    with pytest.raises(ValueError, match="name"):
        await _save(melodies, "")

    answer = _http("PUT", f"{linux_url}{_PATH}/", json={"rtttl": _TEXT})

    assert answer.status_code == 422
    assert answer.json()["error"]["field"] == "name"


@pytest.mark.parametrize("text", ["", "hello", "d=4,o=5,b=100:zz", "d=99:e"])
async def test_a_text_that_is_no_rtttl_is_refused_by_the_clock(
    melodies: _Clock, text: str
) -> None:
    before = await _names(melodies)

    with pytest.raises(InvalidValueError) as caught:
        await _save(melodies, f"{_PREFIX}-bad", text)

    assert (caught.value.status, caught.value.field) == (422, "rtttl")
    assert await _names(melodies) == before


async def test_the_limit_of_512_characters_counts_the_stored_text(
    melodies: _Clock,
) -> None:
    # WRITE: saves a melody, which is removed afterwards.
    name = f"{_PREFIX}-limit"
    head = f"{name}:d=4,o=5,b=100:e"
    remaining = 512 - len(head)
    fits = head + ",e" * (remaining // 2 - 1) + (",e" if remaining % 2 == 0 else ",4e")
    assert len(fits) == 512

    await _save(melodies, name, fits)
    assert await _stored(melodies, name) == fits

    with pytest.raises(InvalidValueError) as caught:
        await _save(melodies, name, fits + ",e")
    assert caught.value.field == "rtttl"
    assert "512" in str(caught.value)
    # The refused text did not replace the stored one.
    assert await _stored(melodies, name) == fits


async def test_a_lone_surrogate_is_refused_before_it_is_sent(
    melodies: _Clock,
) -> None:
    before = await _names(melodies)

    with pytest.raises(ValueError, match="rtttl"):
        await _save(melodies, f"{_PREFIX}-sur", "d=4:e\ud800")

    assert await _names(melodies) == before


async def test_the_body_of_a_save_must_be_json(
    melodies: _Clock, linux_url: str
) -> None:
    before = await _names(melodies)
    url = f"{linux_url}{_PATH}/{_PREFIX}-raw"

    invalid = _http(
        "PUT", url, content=b"{nope", headers={"Content-Type": "application/json"}
    )
    plain = _http(
        "PUT",
        url,
        content=b'{"rtttl":"d=4:e"}',
        headers={"Content-Type": "text/plain"},
    )
    missing = _http("PUT", url, json={})

    assert (invalid.status_code, invalid.json()["error"]["code"]) == (
        400,
        "invalidJson",
    )
    assert plain.status_code == 415
    assert (missing.status_code, missing.json()["error"]["field"]) == (422, "rtttl")
    assert await _names(melodies) == before


# A name that is taken.


async def test_a_name_that_an_mp3_has_is_taken(
    melodies: _Clock, linux_url: str
) -> None:
    # WRITE: uploads an MP3, which is deleted afterwards.
    name = f"{_PREFIX}-mp3"
    frame = b"\xff\xfb\x90\x00" + b"\x00" * 413
    try:
        uploaded = _http(
            "POST",
            f"{linux_url}/api/v1/audio/mp3",
            files={"file": (f"{name}.mp3", frame * 4, "audio/mpeg")},
        )
        assert uploaded.status_code == 200

        with pytest.raises(ConflictError) as caught:
            await _save(melodies, name)

        assert (caught.value.status, caught.value.code) == (409, "nameTaken")
        assert name not in await _names(melodies)
    finally:
        _http("DELETE", f"{linux_url}/api/v1/audio/mp3/{name}")

    assert await _save(melodies, name) is True


# A program of its own.


async def test_a_name_of_one_character_is_saved(
    own_clock: tuple[Container, _Clock],
) -> None:
    # WRITE: saves a melody in a container of its own.
    _, clock = own_clock

    assert await _save(clock, "a") is True

    assert await _stored(clock, "a") == f"a:{_TEXT}"


async def test_the_melodies_survive_a_restart(
    own_clock: tuple[Container, _Clock],
) -> None:
    # WRITE: saves melodies in a container of its own and restarts it.
    container, clock = own_clock
    await _save(clock, "keep", "d=4,o=5,b=100:e,c")
    await _save(clock, "keeptoo", "x:d=8,o=6,b=120:g")
    before = {m.name: m.rtttl for m in (await _list(clock)).melodies}

    docker("restart", container.name)
    url = container.wait_until_answering()
    check_target(url, allow_remote=False)
    async with AsyncAwtrixClient(url) as restarted:
        after = {
            m.name: m.rtttl for m in (await restarted.audio.melodies.list()).melodies
        }

    assert after == before
    assert after == {
        "keep": "keep:d=4,o=5,b=100:e,c",
        "keeptoo": "keeptoo:d=8,o=6,b=120:g",
    }


async def test_a_melody_folder_that_cannot_be_written_gives_507(
    own_clock: tuple[Container, _Clock],
) -> None:
    # WRITE: changes the rights of the melody folder of a container of its own.
    container, clock = own_clock
    await _save(clock, "seed")
    await _save(clock, "seed2")
    before = await _list(clock)
    docker("exec", container.name, "chmod", "555", "/data/MELODIES")
    try:
        with pytest.raises(InsufficientStorageError) as caught_new:
            await _save(clock, "fresh")
        with pytest.raises(InsufficientStorageError):
            await _save(clock, "seed", "x:d=8,o=6,b=120:g")
        # The clock answers a delete that it cannot carry out with 404.
        with pytest.raises(NotFoundError):
            await _delete(clock, "seed2")

        assert (caught_new.value.status, caught_new.value.code) == (
            507,
            "insufficientStorage",
        )
        assert type(caught_new.value) is InsufficientStorageError
        assert await _list(clock) == before
    finally:
        # The folder gets 755 back. It had 700 before, which only matters to the
        # container of this test, as it is removed afterwards.
        docker("exec", container.name, "chmod", "755", "/data/MELODIES")

    assert await _save(clock, "fresh") is True
    await _delete(clock, "seed2")
    assert set(await _names(clock)) == {"seed", "fresh"}


async def test_a_data_folder_that_cannot_be_written_alone_gives_no_507(
    own_clock: tuple[Container, _Clock],
) -> None:
    # WRITE: changes the rights of the data folder of a container of its own.
    container, clock = own_clock
    docker("exec", container.name, "chmod", "555", "/data")
    try:
        assert await _save(clock, "fresh") is True
        await _delete(clock, "fresh")
    finally:
        docker("exec", container.name, "chmod", "755", "/data")
