"""Tests of ``files.download`` against awtrix-linux.

They upload files, download them and compare the bytes, and never play anything:
no route of the sound is used. Only what was seen on awtrix-linux is asserted.
The content of ``/radio.json`` and ``/apploop.json`` is never compared: only that
the answer is ``bytes`` that parse as a JSON object, after the list of stations
was replaced by an empty one and an order of apps was set on the program of the
tests. Afterwards the stations are the list that was read before (an empty one on
a program that never had any) and the order is cleared. The two files stay on the
program, so a program that had none, and answered 404, does not answer 404 again.

A test on the shared program uploads files whose names begin with ``it40`` into
the four asset folders, or into a folder of its own below ``/ICONS`` by a request
without the library, and removes the files in a ``finally`` block, so that none
is left. The folder below ``/ICONS`` stays on the disk of the program, empty (seen). The test of a login starts a container of its own, as it changes the
system settings.

The tests that change the clock carry the comment ``WRITE``, as a convention of
this folder.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    NotFoundError,
)
from tests.clients import resolve
from tests.integration.containers import start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "it40"
_FOLDERS = ("/ICONS", "/MELODIES", "/PALETTES", "/MP3")
_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00"
    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)
_RTTTL = b"it40:d=4,o=5,b=100:8c6,8e6,8g6"
_PALETTE = b"FF0000\n00FF00\n0000FF\n"
_MP3 = (b"\xff\xfb\x90\x00" + b"\x00" * 413) * 4

_CASES = [
    pytest.param("/ICONS", f"{_PREFIX}-icon.gif", _GIF, id="icon"),
    pytest.param("/MELODIES", f"{_PREFIX}-tune.txt", _RTTTL, id="melody"),
    pytest.param("/PALETTES", f"{_PREFIX}-palette.txt", _PALETTE, id="palette"),
    pytest.param("/MP3", f"{_PREFIX}-ding.mp3", _MP3, id="mp3"),
]


async def _download(clock: _Clock, path: Any) -> bytes:
    return await resolve(clock.files.download(path))


async def _upload(clock: _Clock, data: bytes, folder: str, name: str) -> None:
    await resolve(clock.files.upload(data, folder, name))


def _http(method: str, url: str, **options: Any) -> httpx.Response:
    """Send a request without the library."""
    return httpx.request(method, url, timeout=30, **options)


async def _remove_leftovers(clock: _Clock) -> None:
    """Remove every file of the tests from the four folders, and raise failures."""
    errors: list[Exception] = []
    for folder in _FOLDERS:
        try:
            names = [f.name for f in (await resolve(clock.files.list(folder))).files]
        except Exception as error:  # noqa: BLE001
            errors.append(error)
            continue
        for name in names:
            if name and name.startswith(_PREFIX):
                try:
                    await resolve(clock.files.delete(f"{folder}/{name}"))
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
    with start_container("awtrixng-files-download-test") as container:
        url = container.wait_until_answering()
        check_target(url, allow_remote=False)
        answer = _http(
            "PUT",
            f"{url}/api/v1/system",
            json={"authEnabled": True, "authUser": "it40", "authPass": "it40-pass"},
        )
        assert answer.status_code == 200
        login: Any = {"username": "it40", "password": "it40-pass"}
        if request.param == "sync":
            with AwtrixClient(url, **login) as sync_client:
                yield url, sync_client
        else:
            async with AsyncAwtrixClient(url, **login) as async_client:
                yield url, async_client


# The files of the four folders.


@pytest.mark.parametrize(("folder", "name", "data"), _CASES)
async def test_an_uploaded_file_is_downloaded_unchanged(
    files: _Clock, folder: str, name: str, data: bytes
) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    await _upload(files, data, folder, name)

    downloaded = await _download(files, f"{folder}/{name}")

    assert type(downloaded) is bytes
    assert downloaded == data


async def test_a_file_that_is_replaced_is_downloaded_as_the_new_one(
    files: _Clock,
) -> None:
    # WRITE: uploads a file twice, which is removed afterwards.
    name = f"{_PREFIX}-twice.gif"
    await _upload(files, _GIF, "/ICONS", name)
    await _upload(files, _GIF + b"\x00" * 10, "/ICONS", name)

    assert await _download(files, f"/ICONS/{name}") == _GIF + b"\x00" * 10


async def test_a_name_with_characters_that_need_encoding_is_downloaded(
    files: _Clock,
) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    name = f"{_PREFIX} a+b.gif"
    await _upload(files, _GIF, "/ICONS", name)

    assert await _download(files, f"/ICONS/{name}") == _GIF


async def test_a_file_below_a_folder_of_its_own_is_downloaded(
    files: _Clock, linux_url: str
) -> None:
    # WRITE: uploads a file into a folder of its own below /ICONS by a request
    # without the library, as the library cannot name one. The file is removed
    # in the end and the folder stays, empty (seen on awtrix-linux).
    folder = f"/ICONS/{_PREFIX}dir"
    path = f"{folder}/{_PREFIX}-in.gif"
    try:
        answer = _http(
            "POST",
            f"{linux_url}/api/v1/files",
            params={"dir": folder},
            files={"file": (f"{_PREFIX}-in.gif", _GIF, "application/octet-stream")},
        )
        assert answer.status_code == 200

        assert await _download(files, path) == _GIF
    finally:
        _http("DELETE", f"{linux_url}/api/v1/files", params={"path": path})
    assert (await resolve(files.files.list(folder))).files == []


# Files that do not exist and paths that are not sent.


@pytest.mark.parametrize(
    "path",
    [
        f"/ICONS/{_PREFIX}-missing.gif",
        f"/MELODIES/{_PREFIX}-missing.txt",
        f"/PALETTES/{_PREFIX}-missing.txt",
        f"/MP3/{_PREFIX}-missing.mp3",
        f"/SCRIPTS/{_PREFIX}-missing.mp3",
    ],
)
async def test_a_file_that_does_not_exist_is_not_found(
    clock: _Clock, path: str
) -> None:
    with pytest.raises(NotFoundError) as caught:
        await _download(clock, path)

    assert (caught.value.status, caught.value.code) == (404, "notFound")


async def test_a_file_name_in_another_case_is_not_found(files: _Clock) -> None:
    # WRITE: uploads a file, which is removed afterwards.
    name = f"{_PREFIX}-case.gif"
    await _upload(files, _GIF, "/ICONS", name)

    with pytest.raises(NotFoundError):
        await _download(files, f"/ICONS/{name.upper()}")


@pytest.mark.parametrize(
    "path",
    [
        "/ICONS",
        "/ICONS/",
        "/icons/a.gif",
        "/ICONS//a.gif",
        "/ICONS/../a.gif",
        "/device.json",
        "/api/v1/files",
    ],
)
async def test_a_refused_path_sends_nothing(
    clock: _Clock, path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[httpx.Request] = []
    real_sync = httpx.Client.send
    real_async = httpx.AsyncClient.send

    def spy(self: httpx.Client, request: httpx.Request, **kwargs: Any) -> Any:
        sent.append(request)
        return real_sync(self, request, **kwargs)

    async def async_spy(
        self: httpx.AsyncClient, request: httpx.Request, **kwargs: Any
    ) -> Any:
        sent.append(request)
        return await real_async(self, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", spy)
    monkeypatch.setattr(httpx.AsyncClient, "send", async_spy)

    with pytest.raises(ValueError, match=r"."):
        await _download(clock, path)

    assert sent == []


# The list of the stations and the order of the apps.


async def test_the_station_list_is_bytes_that_parse_as_json(clock: _Clock) -> None:
    # WRITE: replaces the stations with an empty list and puts back the list that
    # was read before. The file /radio.json stays, with that list.
    before = await resolve(clock.audio.stations.get())
    try:
        await resolve(clock.audio.stations.replace([]))

        downloaded = await _download(clock, "/radio.json")

        assert type(downloaded) is bytes
        assert isinstance(json.loads(downloaded), dict)
    finally:
        await resolve(clock.audio.stations.replace(before))


async def test_the_order_of_the_apps_is_bytes_that_parse_as_json(
    clock: _Clock,
) -> None:
    # WRITE: sets the order of the apps and clears it afterwards. The file
    # /apploop.json stays, with the cleared order.
    try:
        await resolve(clock.apps.set_order([], ["Date", "Time"]))

        downloaded = await _download(clock, "/apploop.json")

        assert type(downloaded) is bytes
        assert isinstance(json.loads(downloaded), dict)
    finally:
        await resolve(clock.apps.set_order([], []))


# A script and its sound.


async def test_the_sound_of_a_script_is_downloaded(
    clock: _Clock, linux_url: str
) -> None:
    # WRITE: installs a script and a sound by requests without the library,
    # which are removed in the end. Skipped if the program has no scripts.
    name = f"{_PREFIX}script"
    sound = f"{_PREFIX}snd"
    installed = _http(
        "PUT",
        f"{linux_url}/api/v1/apps/script/{name}",
        content=b"# @name IT40\nx=1\n",
        headers={"Content-Type": "text/plain"},
    )
    if installed.status_code != 200:
        pytest.skip("this program does not install scripts")
    stored = False
    try:
        answer = _http(
            "POST",
            f"{linux_url}/api/v1/apps/script/{name}/sounds",
            files={"file": (f"{sound}.mp3", _MP3, "audio/mpeg")},
        )
        assert answer.status_code == 200
        stored = True

        assert await _download(clock, f"/SCRIPTS/{name}/{sound}.mp3") == _MP3
        assert type(await _download(clock, f"/SCRIPTS/{name}.ax")) is bytes
    finally:
        # Seen on awtrix-linux: the sound is removed by its own route, and the
        # script by the route of every app, which leaves no file behind.
        if stored:
            removed = _http(
                "DELETE", f"{linux_url}/api/v1/apps/script/{name}/sounds/{sound}"
            )
            assert removed.status_code == 200
        removed = _http("DELETE", f"{linux_url}/api/v1/apps/{name}")
        assert removed.status_code == 200


# A clock with a login.


async def test_a_login_is_needed_to_download(own_clock: tuple[str, _Clock]) -> None:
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
        with pytest.raises(AuthenticationError) as caught:
            await _download(anonymous, f"/ICONS/{name}")
        with pytest.raises(AuthenticationError):
            await _download(anonymous, f"/ICONS/{_PREFIX}-missing.gif")
        with pytest.raises(AuthenticationError):
            await _download(anonymous, "/radio.json")
    finally:
        if isinstance(anonymous, AwtrixClient):
            anonymous.close()
        elif anonymous is not None:
            await anonymous.aclose()

    assert (caught.value.status, caught.value.code) == (401, "unauthorized")
    assert await _download(clock, f"/ICONS/{name}") == _GIF
    with pytest.raises(NotFoundError):
        await _download(clock, f"/ICONS/{_PREFIX}-missing.gif")
