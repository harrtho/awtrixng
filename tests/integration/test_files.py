"""Tests of ``files`` against awtrix-linux.

They list, upload and delete icons, melodies, palettes and MP3 files, and never
play anything: no route of the sound is used. Only what was seen on awtrix-linux
is asserted, not what a clock does.

A test on the shared program uploads files whose names begin with ``it39`` into
the four asset folders only, as the library cannot name another folder, and
removes every file of that prefix in all four folders in a ``finally`` block, so
that none is left. The test of a login starts a container of its own, as it
changes the system settings.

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
    AuthenticationError,
    AwtrixClient,
    BadRequestError,
    ConflictError,
    FileList,
    NotFoundError,
    PayloadTooLargeError,
)
from tests.clients import resolve
from tests.integration.containers import start_container
from tests.integration.guard import check_target
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "it39"
_FOLDERS = ("/ICONS", "/MELODIES", "/PALETTES", "/MP3")
_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00"
    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)
_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
_RTTTL = b"it39:d=4,o=5,b=100:8c6,8e6,8g6"
_MELODY = "d=4,o=5,b=100:e,c"
_PALETTE = b"FF0000\n00FF00\n0000FF\n"
_MP3 = (b"\xff\xfb\x90\x00" + b"\x00" * 413) * 4
# What awtrix-linux refused with 413: a body of 8 MiB and above.
_TOO_LARGE = 16 * 1024 * 1024

_CASES = [
    pytest.param("/ICONS", f"{_PREFIX}-icon.gif", _GIF, _GIF * 2, id="icon"),
    pytest.param("/MELODIES", f"{_PREFIX}-tune", _RTTTL, _RTTTL + b",8c6", id="melody"),
    pytest.param(
        "/PALETTES", f"{_PREFIX}-palette", _PALETTE, _PALETTE * 2, id="palette"
    ),
    pytest.param("/MP3", f"{_PREFIX}-ding.mp3", _MP3, _MP3 * 2, id="mp3"),
]


async def _list(clock: _Clock, folder: str | None = None) -> FileList:
    if folder is None:
        return await resolve(clock.files.list())
    return await resolve(clock.files.list(folder))


async def _sizes(clock: _Clock, folder: str) -> dict[str, int | None]:
    return {f.name: f.size for f in (await _list(clock, folder)).files if f.name}


async def _upload(clock: _Clock, source: Any, folder: str, name: str | None) -> None:
    await resolve(clock.files.upload(source, folder, name))


async def _delete(clock: _Clock, path: str) -> None:
    await resolve(clock.files.delete(path))


def _http(method: str, url: str, **options: Any) -> httpx.Response:
    """Send a request without the library."""
    return httpx.request(method, url, timeout=30, **options)


async def _remove_leftovers(clock: _Clock) -> None:
    """Remove every file of the tests from the four folders, and raise failures."""
    errors: list[Exception] = []
    for folder in _FOLDERS:
        try:
            names = list(await _sizes(clock, folder))
        except Exception as error:  # noqa: BLE001
            errors.append(error)
            continue
        for name in names:
            if name.startswith(_PREFIX):
                try:
                    await _delete(clock, f"{folder}/{name}")
                except Exception as error:  # noqa: BLE001
                    errors.append(error)
    if errors:
        raise ExceptionGroup("files were left on the clock", errors)


@pytest.fixture
async def files(clock: _Clock) -> AsyncIterator[_Clock]:
    """Return the client, and remove every file that the test left."""
    try:
        yield clock
    finally:
        await _remove_leftovers(clock)


@pytest.fixture(params=["sync", "async"])
async def own_clock(
    request: pytest.FixtureRequest,
) -> AsyncIterator[tuple[str, _Clock]]:
    """Return the address of a container of its own and a client with a login."""
    with start_container("awtrixng-files-test") as container:
        url = container.wait_until_answering()
        check_target(url, allow_remote=False)
        answer = _http(
            "PUT",
            f"{url}/api/v1/system",
            json={"authEnabled": True, "authUser": "it39", "authPass": "it39-pass"},
        )
        assert answer.status_code == 200
        login: Any = {"username": "it39", "password": "it39-pass"}
        if request.param == "sync":
            with AwtrixClient(url, **login) as sync_client:
                yield url, sync_client
        else:
            async with AsyncAwtrixClient(url, **login) as async_client:
                yield url, async_client


# Reading.


@pytest.mark.parametrize("folder", _FOLDERS)
async def test_the_files_of_a_folder_are_read(clock: _Clock, folder: str) -> None:
    result = await _list(clock, folder)

    assert isinstance(result, FileList)
    assert unknown_fields(result) == []
    assert isinstance(result.used_bytes, int)
    assert isinstance(result.total_bytes, int)
    assert result.total_bytes >= result.used_bytes
    assert all(
        isinstance(f.name, str) and isinstance(f.size, int) for f in result.files
    )


async def test_a_folder_that_does_not_exist_has_no_files(clock: _Clock) -> None:
    result = await _list(clock, f"/{_PREFIX}-missing")

    assert result.files == []
    assert unknown_fields(result) == []


async def test_the_icons_are_listed_without_a_folder(files: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    await _upload(files, _GIF, "/ICONS", f"{_PREFIX}-default.gif")

    default = {f.name for f in (await _list(files)).files}
    assert f"{_PREFIX}-default.gif" in default
    assert default == set(await _sizes(files, "/ICONS"))


async def test_a_folder_is_listed_with_and_without_its_slashes(files: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    await _upload(files, _GIF, "/ICONS", f"{_PREFIX}-slash.gif")

    names = [set(await _sizes(files, f)) for f in ("/ICONS", "/ICONS/", "ICONS")]

    assert all(f"{_PREFIX}-slash.gif" in found for found in names)
    assert names[0] == names[1] == names[2]


# Uploading, replacing and deleting.


@pytest.mark.parametrize(("folder", "name", "data", "other"), _CASES)
async def test_a_file_is_uploaded_listed_replaced_and_deleted(
    files: _Clock, folder: str, name: str, data: bytes, other: bytes
) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    upload: Any = files.files.upload
    assert await resolve(upload(data, folder, name)) is None
    assert (await _sizes(files, folder))[name] == len(data)

    await _upload(files, other, folder, name)
    assert (await _sizes(files, folder))[name] == len(other)

    await _delete(files, f"{folder}/{name}")
    assert name not in await _sizes(files, folder)
    with pytest.raises(NotFoundError) as caught:
        await _delete(files, f"{folder}/{name}")
    assert (caught.value.status, caught.value.code) == (404, "notFound")


async def test_a_path_is_uploaded_under_its_name_or_a_filename(
    files: _Clock, tmp_path: Path
) -> None:
    # WRITE: uploads files, which are removed afterwards.
    path = tmp_path / f"{_PREFIX}-path.gif"
    path.write_bytes(_GIF)

    await resolve(files.files.upload(path))
    await resolve(files.files.upload(str(path), "/ICONS", f"{_PREFIX}-named.gif"))

    found = await _sizes(files, "/ICONS")
    assert found[f"{_PREFIX}-path.gif"] == len(_GIF)
    assert found[f"{_PREFIX}-named.gif"] == len(_GIF)


async def test_the_type_of_a_file_does_not_depend_on_its_ending(files: _Clock) -> None:
    # WRITE: uploads files, which are removed afterwards.
    await _upload(files, _GIF, "/ICONS", f"{_PREFIX}-noending")
    await _upload(files, _GIF, "/ICONS", f"{_PREFIX}-upper.GIF")

    found = await _sizes(files, "/ICONS")

    assert found[f"{_PREFIX}-noending"] == len(_GIF)
    assert found[f"{_PREFIX}-upper.GIF"] == len(_GIF)


async def test_a_file_of_the_mp3_folder_is_listed_by_audio_mp3(files: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    await _upload(files, _MP3, "/MP3", f"{_PREFIX}-seen.mp3")

    listed = await resolve(files.audio.mp3.list())

    assert {f.name: f.size for f in listed.files}[f"{_PREFIX}-seen.mp3"] == len(_MP3)


async def test_a_melody_of_audio_is_a_txt_file_of_the_melodies_folder(
    files: _Clock,
) -> None:
    # WRITE: saves a melody, which is removed afterwards.
    await resolve(files.audio.melodies.save(f"{_PREFIX}-saved", _MELODY))

    found = await _sizes(files, "/MELODIES")

    assert f"{_PREFIX}-saved.txt" in found
    assert f"{_PREFIX}-saved" not in found


# What the clock refuses.


async def test_a_name_with_a_colon_is_an_invalid_path(files: _Clock) -> None:
    # WRITE: tries an upload that is refused.
    with pytest.raises(BadRequestError) as caught:
        await _upload(files, _GIF, "/ICONS", f"{_PREFIX}:x.gif")

    assert (caught.value.status, caught.value.code) == (400, "invalidPath")
    assert f"{_PREFIX}:x.gif" not in await _sizes(files, "/ICONS")


async def test_a_folder_with_a_colon_is_an_invalid_path(clock: _Clock) -> None:
    with pytest.raises(BadRequestError) as caught:
        await _list(clock, "/IC:ONS")

    assert (caught.value.status, caught.value.code) == (400, "invalidPath")


async def test_a_name_in_the_mp3_folder_of_33_characters_is_an_invalid_name(
    files: _Clock, linux_url: str
) -> None:
    # WRITE: tries an upload that is refused, which the library does not send.
    stem = _PREFIX + "x" * 29
    kept = stem[:32] + ".mp3"
    refused = stem + ".mp3"
    assert len(refused) - len(".mp3") == 33

    answer = _http(
        "POST",
        f"{linux_url}/api/v1/files",
        params={"dir": "/MP3"},
        files={"file": (refused, _MP3, "application/octet-stream")},
    )
    await _upload(files, _MP3, "/MP3", kept)

    assert answer.status_code == 400
    assert answer.json()["error"]["code"] == "invalidName"
    found = await _sizes(files, "/MP3")
    assert refused not in found
    assert found[kept] == len(_MP3)


@pytest.mark.parametrize(
    ("folder", "name", "data"),
    [
        ("/ICONS", f"{_PREFIX}-empty.gif", b""),
        ("/ICONS", f"{_PREFIX}-png.gif", _PNG),
        ("/ICONS", f"{_PREFIX}-text.gif", b"hello world"),
        ("/MELODIES", f"{_PREFIX}-bad", b"hello world, not a melody"),
        ("/PALETTES", f"{_PREFIX}-bad", b"hello\n"),
        ("/MP3", f"{_PREFIX}-empty.mp3", b""),
        ("/MP3", f"{_PREFIX}-text.mp3", b"hello world\n"),
    ],
)
async def test_content_that_does_not_fit_the_folder_gives_415(
    files: _Clock, folder: str, name: str, data: bytes
) -> None:
    # WRITE: tries an upload that is refused.
    with pytest.raises(ApiError) as caught:
        await _upload(files, data, folder, name)

    assert type(caught.value) is ApiError
    assert (caught.value.status, caught.value.code) == (415, "unsupportedMediaType")
    assert name not in await _sizes(files, folder)


async def test_a_refused_replacement_keeps_the_old_file(files: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    name = f"{_PREFIX}-keep.gif"
    await _upload(files, _GIF, "/ICONS", name)

    with pytest.raises(ApiError):
        await _upload(files, _PNG, "/ICONS", name)

    assert (await _sizes(files, "/ICONS"))[name] == len(_GIF)


async def test_an_mp3_file_over_a_melody_is_a_conflict(files: _Clock) -> None:
    # WRITE: saves a melody and tries an upload, which is refused.
    name = f"{_PREFIX}-melody"
    await resolve(files.audio.melodies.save(name, _MELODY))

    with pytest.raises(ConflictError) as caught:
        await _upload(files, _MP3, "/MP3", f"{name}.mp3")

    assert (caught.value.status, caught.value.code) == (409, "nameTaken")
    assert f"{name}.mp3" not in await _sizes(files, "/MP3")


async def test_a_melody_file_over_an_mp3_file_is_a_conflict(files: _Clock) -> None:
    # WRITE: uploads a file and tries an upload, which is refused.
    name = f"{_PREFIX}-sound"
    await _upload(files, _MP3, "/MP3", f"{name}.mp3")

    with pytest.raises(ConflictError) as caught:
        await _upload(files, _RTTTL, "/MELODIES", f"{name}.txt")
    with pytest.raises(ConflictError):
        await resolve(files.audio.melodies.save(name, _MELODY))

    assert (caught.value.status, caught.value.code) == (409, "nameTaken")
    assert f"{name}.txt" not in await _sizes(files, "/MELODIES")


async def test_a_melody_file_without_txt_does_not_take_the_name_of_an_mp3_file(
    files: _Clock,
) -> None:
    # WRITE: uploads two files, which are removed afterwards.
    name = f"{_PREFIX}-plain"
    await _upload(files, _MP3, "/MP3", f"{name}.mp3")

    await _upload(files, _RTTTL, "/MELODIES", name)

    assert (await _sizes(files, "/MELODIES"))[name] == len(_RTTTL)


async def test_a_body_of_16_mib_gives_413_and_stores_nothing(files: _Clock) -> None:
    # WRITE: tries an upload that is refused.
    # A clock that closes the connection early could end this as a connection
    # error instead; awtrix-linux answered 413 cleanly.
    name = f"{_PREFIX}-large.gif"

    with pytest.raises(PayloadTooLargeError) as caught:
        await _upload(files, _GIF + b"\x00" * _TOO_LARGE, "/ICONS", name)

    assert (caught.value.status, caught.value.code) == (413, "payloadTooLarge")
    assert name not in await _sizes(files, "/ICONS")


# A clock with a login.


async def test_a_login_is_needed_for_every_call(
    own_clock: tuple[str, _Clock],
) -> None:
    # WRITE: sets a login on a container of its own.
    url, clock = own_clock
    name = f"{_PREFIX}-login.gif"
    await _upload(clock, _GIF, "/ICONS", name)
    anonymous: Any = None
    try:
        if isinstance(clock, AwtrixClient):
            anonymous = AwtrixClient(url)
        else:
            anonymous = AsyncAwtrixClient(url)
        with pytest.raises(AuthenticationError) as caught_list:
            await _list(anonymous)
        with pytest.raises(AuthenticationError):
            await _upload(anonymous, _GIF, "/ICONS", f"{_PREFIX}-anonymous.gif")
        with pytest.raises(AuthenticationError):
            await _delete(anonymous, f"/ICONS/{name}")
    finally:
        if isinstance(anonymous, AwtrixClient):
            anonymous.close()
        elif anonymous is not None:
            await anonymous.aclose()

    assert (caught_list.value.status, caught_list.value.code) == (401, "unauthorized")
    assert set(await _sizes(clock, "/ICONS")) == {name}
    await _delete(clock, f"/ICONS/{name}")
    assert await _sizes(clock, "/ICONS") == {}
