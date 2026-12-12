"""Tests of the round trip of files, icons, MP3 files and melodies on awtrix-linux.

They store a file by one route and read it by another: ``files.upload`` and
``audio.mp3.upload`` into ``/MP3``, ``audio.melodies.save`` into ``/MELODIES``,
``icons.rename`` for an icon, and ``files.list``, ``files.download``,
``audio.mp3.list`` and ``audio.melodies.list`` to read them. They never play
anything: no route of the sound is used, and the audio state is compared before
and after. Only what was seen on awtrix-linux is asserted, not what a clock does.

A test uploads files whose names begin with ``it42`` and removes every file of
that prefix from ``/ICONS``, ``/MELODIES`` and ``/MP3`` before and after the
test, so that none is left. The name of an MP3 file and the name of a melody
differ, as the same name is answered with 409.

The tests that change the clock carry the comment ``WRITE``, as a convention of
this folder: they change the clock in ``AWTRIX_LINUX_URL`` and put it back.
"""

from collections.abc import AsyncIterator

import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, NotFoundError
from tests.clients import resolve
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "it42"
_FOLDERS = ("/ICONS", "/MELODIES", "/MP3")
_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00"
    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)
_FRAME = b"\xff\xfb\x90\x00" + b"\x00" * 413
_MP3 = _FRAME * 4
_RTTTL = "d=4,o=5,b=100:e,c"


async def _files(clock: _Clock, folder: str) -> dict[str, int | None]:
    """Return the files of the tests in a folder: others may be there."""
    listing = await resolve(clock.files.list(folder))
    return {
        f.name: f.size
        for f in listing.files
        if f.name is not None and f.name.startswith(_PREFIX)
    }


async def _mp3s(clock: _Clock) -> dict[str, int | None]:
    """Return the MP3 files of the tests that ``audio.mp3.list`` reports."""
    listing = await resolve(clock.audio.mp3.list())
    assert unknown_fields(listing) == []
    return {
        f.name: f.size
        for f in listing.files
        if f.name is not None and f.name.startswith(_PREFIX)
    }


async def _used(clock: _Clock) -> int | None:
    return (await resolve(clock.files.list("/ICONS"))).used_bytes


async def _download(clock: _Clock, path: str) -> bytes:
    return await resolve(clock.files.download(path))


async def _remove_leftovers(clock: _Clock) -> None:
    """Remove every file of the tests from the three folders, and raise failures."""
    errors: list[Exception] = []
    for folder in _FOLDERS:
        try:
            names = list(await _files(clock, folder))
        except Exception as error:  # noqa: BLE001
            errors.append(error)
            continue
        for name in names:
            try:
                await resolve(clock.files.delete(f"{folder}/{name}"))
            except NotFoundError:
                pass
            except Exception as error:  # noqa: BLE001
                errors.append(error)
    if errors:
        raise ExceptionGroup("files were left on the clock", errors)


@pytest.fixture
async def stored(clock: _Clock) -> AsyncIterator[_Clock]:
    """Return the client, and remove every file of the tests before and after.

    What an earlier run that crashed left is removed before the test as well.
    """
    await _remove_leftovers(clock)
    try:
        yield clock
    finally:
        await _remove_leftovers(clock)


async def test_an_icon_is_uploaded_renamed_downloaded_and_deleted(
    stored: _Clock,
) -> None:
    # WRITE: uploads, renames and deletes an icon of the tests.
    old, new = f"{_PREFIX}-old.gif", f"{_PREFIX}-new.gif"
    used_before = await _used(stored)

    await resolve(stored.files.upload(_GIF, "/ICONS", old))
    assert await _files(stored, "/ICONS") == {old: len(_GIF)}
    assert await _download(stored, f"/ICONS/{old}") == _GIF

    await resolve(stored.icons.rename(old, new))
    assert await _files(stored, "/ICONS") == {new: len(_GIF)}
    assert await _download(stored, f"/ICONS/{new}") == _GIF
    with pytest.raises(NotFoundError) as caught:
        await _download(stored, f"/ICONS/{old}")
    assert (caught.value.status, caught.value.code) == (404, "notFound")

    await resolve(stored.files.delete(f"/ICONS/{new}"))
    assert await _files(stored, "/ICONS") == {}
    assert await _used(stored) == used_before


async def test_an_mp3_file_is_stored_by_both_routes_and_listed_by_both(
    stored: _Clock,
) -> None:
    # WRITE: uploads and renames MP3 files of the tests, and deletes them.
    by_files, by_audio, renamed = (
        f"{_PREFIX}-{kind}" for kind in ("files", "audio", "moved")
    )
    used_before = await _used(stored)

    await resolve(stored.files.upload(_MP3, "/MP3", f"{by_files}.mp3"))
    await resolve(stored.audio.mp3.upload(_MP3 * 2, by_audio))

    assert await _mp3s(stored) == {
        f"{by_files}.mp3": len(_MP3),
        f"{by_audio}.mp3": 2 * len(_MP3),
    }
    assert await _files(stored, "/MP3") == {
        f"{by_files}.mp3": len(_MP3),
        f"{by_audio}.mp3": 2 * len(_MP3),
    }
    assert await _download(stored, f"/MP3/{by_files}.mp3") == _MP3
    assert await _download(stored, f"/MP3/{by_audio}.mp3") == _MP3 * 2

    await resolve(stored.audio.mp3.rename(by_audio, renamed))
    moved = {f"{by_files}.mp3", f"{renamed}.mp3"}
    assert set(await _mp3s(stored)) == moved
    assert set(await _files(stored, "/MP3")) == moved
    assert await _download(stored, f"/MP3/{renamed}.mp3") == _MP3 * 2
    with pytest.raises(NotFoundError):
        await _download(stored, f"/MP3/{by_audio}.mp3")

    await resolve(stored.audio.mp3.delete(renamed))
    await resolve(stored.files.delete(f"/MP3/{by_files}.mp3"))
    assert await _mp3s(stored) == {}
    assert await _files(stored, "/MP3") == {}
    assert await _used(stored) == used_before


async def test_a_melody_is_listed_by_the_melodies_and_by_the_files(
    stored: _Clock,
) -> None:
    # WRITE: saves a melody of the tests, and deletes it.
    name = f"{_PREFIX}-tune"
    used_before = await _used(stored)

    assert await resolve(stored.audio.melodies.save(name, _RTTTL)) is True

    melodies = await resolve(stored.audio.melodies.list())
    assert unknown_fields(melodies) == []
    (melody,) = (m for m in melodies.melodies if m.name == name)
    text = f"{name}:{_RTTTL}"
    assert melody.rtttl == text
    assert await _files(stored, "/MELODIES") == {f"{name}.txt": len(text)}
    assert await _download(stored, f"/MELODIES/{name}.txt") == text.encode()

    await resolve(stored.audio.melodies.delete(name))
    assert await _files(stored, "/MELODIES") == {}
    assert await _used(stored) == used_before


async def test_nothing_is_played_by_storing_files(stored: _Clock) -> None:
    # WRITE: uploads files and saves a melody of the tests, and deletes them.
    state_before = await resolve(stored.audio.state())
    name = f"{_PREFIX}-quiet"

    await resolve(stored.audio.mp3.upload(_MP3, name))
    await resolve(stored.audio.melodies.save(f"{name}-tune", _RTTTL))
    await resolve(stored.files.upload(_GIF, "/ICONS", f"{name}.gif"))
    await resolve(stored.icons.rename(f"{name}.gif", f"{name}-b.gif"))

    assert await resolve(stored.audio.state()) == state_before
    await _remove_leftovers(stored)
    assert await resolve(stored.audio.state()) == state_before
