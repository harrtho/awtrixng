"""Tests of ``audio.mp3`` against awtrix-linux.

They list, upload, rename and delete MP3 files, and never play anything: no
route of the sound is used, and the audio state is compared before and after.

What these tests show was observed on awtrix-linux, not seen on a clock. A test
on the shared program uploads files whose names begin with ``it38`` and removes
every file and melody of that prefix in a ``finally`` block, so that none is
left. The tests that need a program of their own (an empty list, a restart, a
folder that cannot be written, a script with sounds) start a container, as they
restart it or change the rights of its folder. A test of a name that is taken
saves a melody and removes it again.

The tests that change the clock carry the comment ``WRITE``, as a convention of
this folder: they change the clock in ``AWTRIX_LINUX_URL`` and put it back, or
change a container of their own.
"""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncAwtrixClient,
    AwtrixClient,
    ConflictError,
    InsufficientStorageError,
    Mp3List,
    NotFoundError,
    PayloadTooLargeError,
)
from tests.clients import resolve
from tests.integration.containers import Container, docker, start_container
from tests.integration.guard import check_target
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_PATH = "/api/v1/audio/mp3"
_PREFIX = "it38"
_FRAME = b"\xff\xfb\x90\x00" + b"\x00" * 413
_DATA = _FRAME * 4
_MELODY = "d=4,o=5,b=100:e,c"
# What awtrix-linux refused with 413, and one file that it took.
_TAKEN = 4 * 1024 * 1024
_TOO_LARGE = 16 * 1024 * 1024


async def _list(clock: _Clock) -> Mp3List:
    return await resolve(clock.audio.mp3.list())


async def _files(clock: _Clock) -> dict[str, int | None]:
    return {f.name: f.size for f in (await _list(clock)).files if f.name is not None}


async def _used(clock: _Clock) -> int | None:
    return (await _list(clock)).used_bytes


async def _upload(clock: _Clock, source: Any, name: str | None = None) -> None:
    await resolve(clock.audio.mp3.upload(source, name))


async def _delete(clock: _Clock, name: str) -> None:
    await resolve(clock.audio.mp3.delete(name))


async def _rename(clock: _Clock, old: str, new: str) -> None:
    await resolve(clock.audio.mp3.rename(old, new))


async def _save_melody(clock: _Clock, name: str) -> bool:
    return await resolve(clock.audio.melodies.save(name, _MELODY))


def _http(method: str, url: str | httpx.URL, **options: Any) -> httpx.Response:
    """Send a request without the library."""
    return httpx.request(method, url, timeout=10, **options)


async def _remove_leftovers(clock: _Clock) -> None:
    """Remove every file and melody of the tests, and raise what failed."""
    errors: list[Exception] = []
    try:
        filenames = list(await _files(clock))
    except Exception as error:  # noqa: BLE001
        errors.append(error)
        filenames = []
    for filename in filenames:
        if filename.startswith(_PREFIX):
            try:
                await _delete(clock, filename.removesuffix(".mp3"))
            except Exception as error:  # noqa: BLE001
                errors.append(error)
    melodies = await resolve(clock.audio.melodies.list())
    for melody in melodies.melodies:
        if melody.name is not None and melody.name.startswith(_PREFIX):
            try:
                await resolve(clock.audio.melodies.delete(melody.name))
            except Exception as error:  # noqa: BLE001
                errors.append(error)
    if errors:
        raise ExceptionGroup("files were left on the clock", errors)


@pytest.fixture
async def mp3s(clock: _Clock) -> AsyncIterator[_Clock]:
    """Return the client, and remove every file and melody that the test left."""
    try:
        yield clock
    finally:
        await _remove_leftovers(clock)


@pytest.fixture(params=["sync", "async"])
async def own_clock(
    request: pytest.FixtureRequest,
) -> AsyncIterator[tuple[Container, _Clock]]:
    """Return a container of its own and a client of it."""
    with start_container("awtrixng-mp3-test") as container:
        url = container.wait_until_answering()
        check_target(url, allow_remote=False)
        if request.param == "sync":
            with AwtrixClient(url) as sync_client:
                yield container, sync_client
        else:
            async with AsyncAwtrixClient(url) as async_client:
                yield container, async_client


# Reading.


async def test_the_mp3_files_are_read(clock: _Clock) -> None:
    result = await _list(clock)

    assert isinstance(result, Mp3List)
    assert unknown_fields(result) == []
    assert isinstance(result.used_bytes, int)
    assert isinstance(result.total_bytes, int)
    assert result.total_bytes >= result.used_bytes
    assert isinstance(result.scripts, list)
    assert all(
        isinstance(f.name, str) and isinstance(f.size, int) for f in result.files
    )


async def test_a_new_clock_has_no_mp3_files(
    own_clock: tuple[Container, _Clock],
) -> None:
    _, clock = own_clock

    result = await _list(clock)

    assert result.files == []
    assert result.scripts == []
    assert unknown_fields(result) == []


# Uploading, replacing and deleting.


async def test_a_file_is_uploaded_listed_replaced_and_deleted(mp3s: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    name = f"{_PREFIX}-main"
    audio_before = await resolve(mp3s.audio.state())
    used_before = await _used(mp3s)
    assert used_before is not None

    upload: Any = mp3s.audio.mp3.upload
    assert await resolve(upload(_DATA, name)) is None
    assert (await _files(mp3s))[f"{name}.mp3"] == len(_DATA)
    assert await _used(mp3s) == used_before + len(_DATA)

    await _upload(mp3s, _DATA * 2, name)
    assert (await _files(mp3s))[f"{name}.mp3"] == 2 * len(_DATA)
    assert await _used(mp3s) == used_before + 2 * len(_DATA)

    await _delete(mp3s, name)
    assert f"{name}.mp3" not in await _files(mp3s)
    assert await _used(mp3s) == used_before
    # Nothing was played.
    assert await resolve(mp3s.audio.state()) == audio_before


async def test_a_path_is_uploaded_under_its_stem_or_a_name(
    mp3s: _Clock, tmp_path: Path
) -> None:
    # WRITE: uploads files, which are removed afterwards.
    path = tmp_path / f"{_PREFIX}-path.mp3"
    path.write_bytes(_DATA)

    await _upload(mp3s, path)
    await _upload(mp3s, str(path), f"{_PREFIX}-named")

    files = await _files(mp3s)
    assert files[f"{_PREFIX}-path.mp3"] == len(_DATA)
    assert files[f"{_PREFIX}-named.mp3"] == len(_DATA)


async def test_bytes_like_data_is_uploaded(mp3s: _Clock) -> None:
    # WRITE: uploads files, which are removed afterwards.
    await _upload(mp3s, bytearray(_DATA), f"{_PREFIX}-array")
    await _upload(mp3s, memoryview(_DATA), f"{_PREFIX}-view")

    files = await _files(mp3s)
    assert files[f"{_PREFIX}-array.mp3"] == len(_DATA)
    assert files[f"{_PREFIX}-view.mp3"] == len(_DATA)


async def test_a_file_that_is_not_there_is_not_found(mp3s: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    name = f"{_PREFIX}-gone"
    await _upload(mp3s, _DATA, name)
    await _delete(mp3s, name)

    for unknown in (name, f"{_PREFIX}-nosuch"):
        with pytest.raises(NotFoundError) as caught:
            await _delete(mp3s, unknown)
        assert (caught.value.status, caught.value.code) == (404, "notFound")


async def test_a_name_of_the_longest_length_is_uploaded(mp3s: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    longest = _PREFIX + "x" * (32 - len(_PREFIX))
    assert len(longest) == 32

    await _upload(mp3s, _DATA, longest)

    assert f"{longest}.mp3" in await _files(mp3s)


async def test_names_are_case_sensitive(mp3s: _Clock) -> None:
    # WRITE: uploads files, which are removed afterwards.
    await _upload(mp3s, _DATA, f"{_PREFIX}-Case")
    await _upload(mp3s, _DATA * 2, f"{_PREFIX}-case")

    files = await _files(mp3s)
    assert files[f"{_PREFIX}-Case.mp3"] == len(_DATA)
    assert files[f"{_PREFIX}-case.mp3"] == 2 * len(_DATA)


@pytest.mark.parametrize("name", ["a" * 33, "a b", "a.b", "ä", "ding.mp3"])
async def test_a_name_that_the_library_refuses_is_refused_by_the_clock_too(
    mp3s: _Clock, linux_url: str, name: str
) -> None:
    before = await _files(mp3s)
    with pytest.raises(ValueError, match="name"):
        await _upload(mp3s, _DATA, name)

    # The clock agrees, whatever the name: it gets the file name as it is.
    answer = _http(
        "POST",
        f"{linux_url}{_PATH}",
        files={"file": (f"{name}.mp3", _DATA, "audio/mpeg")},
    )

    assert answer.status_code == 400
    assert answer.json()["error"]["code"] == "invalidName"
    assert await _files(mp3s) == before


# What is not an MP3.


@pytest.mark.parametrize(
    "data", [b"", b"garbage" * 40, b"hello\n", b"RIFF\x24\x00\x00\x00WAVEfmt " * 4]
)
async def test_data_that_is_no_mp3_is_refused_by_the_clock(
    mp3s: _Clock, data: bytes
) -> None:
    before = await _files(mp3s)

    with pytest.raises(ApiError) as caught:
        await _upload(mp3s, data, f"{_PREFIX}-bad")

    assert type(caught.value) is ApiError
    assert (caught.value.status, caught.value.code) == (415, "unsupportedMediaType")
    assert await _files(mp3s) == before


async def test_a_refused_replacement_keeps_the_old_file(mp3s: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    name = f"{_PREFIX}-keep"
    await _upload(mp3s, _DATA, name)

    with pytest.raises(ApiError):
        await _upload(mp3s, b"garbage", name)

    assert (await _files(mp3s))[f"{name}.mp3"] == len(_DATA)


# Size.


async def test_a_large_file_is_taken_and_a_larger_body_is_refused(
    mp3s: _Clock,
) -> None:
    # WRITE: uploads a large file, which is removed afterwards.
    name = f"{_PREFIX}-big"
    data = (_FRAME * (_TAKEN // len(_FRAME) + 1))[:_TAKEN]

    await _upload(mp3s, data, name)
    assert (await _files(mp3s))[f"{name}.mp3"] == _TAKEN
    await _delete(mp3s, name)

    large = (_FRAME * (_TOO_LARGE // len(_FRAME) + 1))[:_TOO_LARGE]
    with pytest.raises(PayloadTooLargeError) as caught:
        await _upload(mp3s, large, name)

    assert (caught.value.status, caught.value.code) == (413, "payloadTooLarge")
    assert "8388608" in str(caught.value)
    assert f"{name}.mp3" not in await _files(mp3s)
    # The clock still answers.
    assert isinstance(await _list(mp3s), Mp3List)


# Renaming.


async def test_a_file_is_renamed(mp3s: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    old, new = f"{_PREFIX}-old", f"{_PREFIX}-new"
    await _upload(mp3s, _DATA, old)

    rename: Any = mp3s.audio.mp3.rename
    assert await resolve(rename(old, new)) is None

    files = await _files(mp3s)
    assert f"{old}.mp3" not in files
    assert files[f"{new}.mp3"] == len(_DATA)


async def test_a_file_renamed_to_its_own_name_stays(mp3s: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    name = f"{_PREFIX}-same"
    await _upload(mp3s, _DATA, name)

    await _rename(mp3s, name, name)

    assert (await _files(mp3s))[f"{name}.mp3"] == len(_DATA)


async def test_an_unknown_file_cannot_be_renamed_not_even_to_its_own_name(
    mp3s: _Clock,
) -> None:
    for old, new in [
        (f"{_PREFIX}-nosuch", f"{_PREFIX}-other"),
        (f"{_PREFIX}-nosuch",) * 2,
    ]:
        with pytest.raises(NotFoundError) as caught:
            await _rename(mp3s, old, new)
        assert caught.value.status == 404


async def test_a_name_that_is_taken_cannot_be_the_new_name(mp3s: _Clock) -> None:
    # WRITE: uploads files and saves a melody, which are removed afterwards.
    first, second, melody = (f"{_PREFIX}-{kind}" for kind in ("a", "b", "mel"))
    await _upload(mp3s, _DATA, first)
    await _upload(mp3s, _DATA * 2, second)
    await _save_melody(mp3s, melody)

    for target in (second, melody):
        with pytest.raises(ConflictError) as caught:
            await _rename(mp3s, first, target)
        assert (caught.value.status, caught.value.code) == (409, "nameTaken")
        assert caught.value.field == "to"

    files = await _files(mp3s)
    assert files[f"{first}.mp3"] == len(_DATA)
    assert files[f"{second}.mp3"] == 2 * len(_DATA)


async def test_a_file_can_be_renamed_to_a_name_of_other_case(mp3s: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    await _upload(mp3s, _DATA, f"{_PREFIX}-lower")

    await _rename(mp3s, f"{_PREFIX}-lower", f"{_PREFIX}-LOWER")

    files = await _files(mp3s)
    assert f"{_PREFIX}-LOWER.mp3" in files
    assert f"{_PREFIX}-lower.mp3" not in files


# A name that a melody has.


async def test_an_upload_over_a_melody_is_a_conflict(mp3s: _Clock) -> None:
    # WRITE: saves a melody, which is removed afterwards.
    name = f"{_PREFIX}-melody"
    await _save_melody(mp3s, name)

    with pytest.raises(ConflictError) as caught:
        await _upload(mp3s, _DATA, name)

    assert (caught.value.status, caught.value.code) == (409, "nameTaken")
    assert f"{name}.mp3" not in await _files(mp3s)


async def test_a_melody_over_a_file_is_a_conflict(mp3s: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    name = f"{_PREFIX}-file"
    await _upload(mp3s, _DATA, name)

    with pytest.raises(ConflictError) as caught:
        await _save_melody(mp3s, name)

    assert (caught.value.status, caught.value.code) == (409, "nameTaken")
    melodies = await resolve(mp3s.audio.melodies.list())
    assert name not in [m.name for m in melodies.melodies]


# A program of its own.


async def test_the_files_survive_a_restart(
    own_clock: tuple[Container, _Clock],
) -> None:
    # WRITE: uploads files in a container of its own and restarts it.
    container, clock = own_clock
    await _upload(clock, _DATA, "keep")
    await _upload(clock, _DATA * 2, "keeptoo")
    before = await _files(clock)

    docker("restart", container.name)
    url = container.wait_until_answering()
    check_target(url, allow_remote=False)
    async with AsyncAwtrixClient(url) as restarted:
        after = {f.name: f.size for f in (await restarted.audio.mp3.list()).files}

    assert after == before
    assert after == {"keep.mp3": len(_DATA), "keeptoo.mp3": 2 * len(_DATA)}


async def test_an_mp3_folder_that_cannot_be_written_gives_507(
    own_clock: tuple[Container, _Clock],
) -> None:
    # WRITE: changes the rights of the MP3 folder of a container of its own.
    container, clock = own_clock
    await _upload(clock, _DATA, "seed")
    before = await _list(clock)
    docker("exec", container.name, "chmod", "555", "/data/MP3")
    try:
        with pytest.raises(InsufficientStorageError) as caught_new:
            await _upload(clock, _DATA, "fresh")
        with pytest.raises(InsufficientStorageError):
            await _upload(clock, _DATA * 2, "seed")
        # The clock answers a delete that it cannot carry out with 404, and a
        # rename with 500.
        with pytest.raises(NotFoundError):
            await _delete(clock, "seed")
        with pytest.raises(ApiError) as caught_rename:
            await _rename(clock, "seed", "moved")

        assert (caught_new.value.status, caught_new.value.code) == (
            507,
            "insufficientStorage",
        )
        assert type(caught_new.value) is InsufficientStorageError
        assert caught_rename.value.status == 500
        assert await _list(clock) == before
    finally:
        docker("exec", container.name, "chmod", "755", "/data/MP3")

    await _upload(clock, _DATA, "fresh")
    assert set(await _files(clock)) == {"seed.mp3", "fresh.mp3"}


async def test_a_name_of_one_character_is_uploaded(
    own_clock: tuple[Container, _Clock],
) -> None:
    # WRITE: uploads a file in a container of its own.
    _, clock = own_clock

    await _upload(clock, _DATA, "a")

    assert await _files(clock) == {"a.mp3": len(_DATA)}


async def test_the_sounds_of_a_script_are_listed_apart_from_the_files(
    own_clock: tuple[Container, _Clock],
) -> None:
    # WRITE: installs a script and uploads its sound in a container of its own.
    container, clock = own_clock
    base = container.wait_until_answering()
    installed = _http(
        "PUT",
        f"{base}/api/v1/apps/script/{_PREFIX}script",
        content=b"# @name IT38 Titled\n",
        headers={"Content-Type": "text/plain"},
    )
    assert installed.status_code == 200
    sound = _http(
        "POST",
        f"{base}/api/v1/apps/script/{_PREFIX}script/sounds",
        files={"file": ("boost.mp3", _DATA, "audio/mpeg")},
    )
    assert sound.status_code == 200
    await _upload(clock, _DATA, "own")

    result = await _list(clock)

    assert [f.name for f in result.files] == ["own.mp3"]
    assert result.scripts is not None
    (script,) = result.scripts
    assert (script.name, script.title, script.orphan) == (
        f"{_PREFIX}script",
        "IT38 Titled",
        False,
    )
    assert script.files is not None
    assert [(f.name, f.size) for f in script.files] == [("boost.mp3", len(_DATA))]
    assert unknown_fields(result) == []
