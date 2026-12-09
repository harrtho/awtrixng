"""Tests of resetting the settings against awtrix-linux.

A reset restarts the program: awtrix-linux answers, and then its process ends.
Nothing is shared with the other tests of this folder for that reason. Each test
that resets starts a container of its own from the image of the harness, with
the restart policy ``unless-stopped``, as a container without one stays stopped.
It is published on a free port of the loopback address and removed afterwards,
also if the test fails. Docker may give the restarted container another port,
and its restart delay grows with every restart in a row, so a container is used
for one reset only. Every wait for the restart ends at a deadline of ``_LIMIT``
seconds, and so do the commands and requests inside of it.

The tests that reset carry the comment ``WRITE``, as a convention of this
folder: they change and restart a container that is not the one in
``AWTRIX_LINUX_URL``. All tests need the docker command and the image, and are
skipped without them, or if ``DOCKER_HOST`` names another computer. The test
without ``confirm`` uses a container of its own too, so that a restart that it
should not cause can be seen.

Everything that these tests show was observed on awtrix-linux, not seen on a
clock.
"""

import asyncio
import json
import os
import shutil
import subprocess
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    ConfirmationRequiredError,
    PushedApp,
    SettingsUpdate,
)
from tests.clients import resolve
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_DEFAULT_IMAGE = "awtrixng-awtrix-linux:local"
# The longest that a container may take to start, or to come back after a reset.
_LIMIT = 60.0
_NAME = "awtrixng-reset-test"


def _remaining(end: float) -> float:
    """Return the seconds until ``end``, which is a time of ``time.monotonic``."""
    left = end - time.monotonic()
    if left <= 0:
        raise AssertionError(f"the limit of {_LIMIT} seconds was reached")
    return left


def _docker(*arguments: str, end: float | None = None, check: bool = True) -> str:
    """Run the docker command, for at most 30 seconds and until ``end``."""
    limit = 30.0 if end is None else min(30.0, _remaining(end))
    result = subprocess.run(
        ["docker", *arguments],
        capture_output=True,
        text=True,
        timeout=limit,
        check=check,
    )
    return result.stdout.strip()


def _image() -> str:
    return os.environ.get("AWTRIX_LINUX_IMAGE") or _DEFAULT_IMAGE


def _docker_is_local() -> bool:
    """Tell whether DOCKER_HOST, if it is set, names this computer."""
    host = os.environ.get("DOCKER_HOST", "")
    if not host or host.startswith("unix://"):
        return True
    return httpx.URL(host.replace("tcp://", "http://", 1)).host in {
        "localhost",
        "127.0.0.1",
        "::1",
    }


class _Container:
    """A container of awtrix-linux that Docker starts again when it ends."""

    def __init__(self, name: str) -> None:
        self.name = name

    def url(self, end: float) -> str | None:
        """Return the address of the program, or None while there is none."""
        port = _docker("port", self.name, "8080/tcp", end=end, check=False)
        return f"http://{port.splitlines()[0]}" if port else None

    def restarts(self, end: float | None = None) -> int:
        """Return how often Docker started the program again.

        A failed inspect is tried again until ``end``, which is the limit from
        now if it is left out.
        """
        end = time.monotonic() + _LIMIT if end is None else end
        while True:
            try:
                return int(
                    _docker(
                        "inspect", "--format", "{{.RestartCount}}", self.name, end=end
                    )
                )
            except (
                subprocess.CalledProcessError,
                subprocess.TimeoutExpired,
                ValueError,
            ):
                _remaining(end)
                time.sleep(0.1)

    def wait_until_answering(self, end: float | None = None) -> str:
        """Return the address once the program answers, or fail at ``end``."""
        end = time.monotonic() + _LIMIT if end is None else end
        while True:
            url = self.url(end)
            if url is not None:
                try:
                    answer = httpx.get(
                        url + "/api/v1/version", timeout=min(2.0, _remaining(end))
                    )
                    if answer.status_code == 200:
                        return url
                except httpx.HTTPError:
                    pass
            _remaining(end)
            time.sleep(0.1)

    def wait_for_restart(self, restarts_before: int) -> str:
        """Return the address of the program after it was started again."""
        end = time.monotonic() + _LIMIT
        # The program may still answer for a moment after the reset, so the
        # restart itself is waited for first.
        while self.restarts(end) <= restarts_before:
            _remaining(end)
            time.sleep(0.05)
        return self.wait_until_answering(end)

    def remove(self) -> None:
        """Remove the container, and try once more if that took too long."""
        for _ in range(2):
            try:
                _docker("rm", "--force", self.name, check=False)
            except subprocess.TimeoutExpired:
                continue
            return


@contextmanager
def _container() -> Iterator[_Container]:
    if shutil.which("docker") is None:
        pytest.skip("the docker command was not found")
    if not _docker_is_local():
        pytest.skip("DOCKER_HOST does not name this computer")
    image = _image()
    if subprocess.run(
        ["docker", "image", "inspect", image],
        capture_output=True,
        check=False,
        timeout=30,
    ).returncode:
        pytest.skip(f"the image {image} does not exist")
    container = _Container(f"{_NAME}-{os.getpid()}-{uuid.uuid4().hex[:8]}")
    try:
        _docker(
            "run",
            "--detach",
            "--pull",
            "never",
            "--restart",
            "unless-stopped",
            "--name",
            container.name,
            "--publish",
            "127.0.0.1::8080",
            image,
        )
        yield container
    finally:
        container.remove()


@pytest.fixture(params=["sync", "async"])
async def reset_clock(
    request: pytest.FixtureRequest,
) -> AsyncIterator[tuple[_Container, _Clock, str]]:
    """Return a container of its own, a client of it and its address."""
    with _container() as container:
        url = container.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is reset.
        check_target(url, allow_remote=False)
        if request.param == "sync":
            with AwtrixClient(url) as sync_client:
                yield container, sync_client, url
        else:
            async with AsyncAwtrixClient(url) as async_client:
                yield container, async_client, url


def _raw_settings(url: str) -> bytes:
    answer = httpx.get(url + "/api/v1/settings", timeout=5)
    assert answer.status_code == 200
    return answer.content


def _get(url: str, path: str) -> httpx.Response:
    answer = httpx.get(url + path, timeout=5)
    assert answer.status_code == 200
    return answer


def _put(url: str, path: str, body: object) -> None:
    assert httpx.put(url + path, json=body, timeout=5).status_code == 200


def _changes() -> SettingsUpdate:
    return SettingsUpdate(brightness=33, text_color="#112233", uppercase=False)


async def test_a_reset_without_confirmation_sends_nothing(
    reset_clock: tuple[_Container, _Clock, str],
) -> None:
    container, clock, url = reset_clock
    before = _raw_settings(url)
    uid = _get(url, "/api/v1/device").json()["uid"]
    restarts = container.restarts()

    with pytest.raises(ConfirmationRequiredError):
        await resolve(clock.settings.reset())
    with pytest.raises(ConfirmationRequiredError):
        await resolve(clock.settings.reset(confirm=False))

    # A reset would end the program about 0.1 seconds after its answer, so this
    # is long enough to see one.
    await asyncio.sleep(1.0)
    assert container.restarts() == restarts
    assert _raw_settings(url) == before
    assert _get(url, "/api/v1/device").json()["uid"] == uid


async def test_a_reset_brings_back_the_defaults(
    reset_clock: tuple[_Container, _Clock, str],
) -> None:
    # WRITE: changes and restarts a container of its own.
    container, clock, url = reset_clock
    defaults = _raw_settings(url)
    await resolve(clock.settings.update(_changes()))
    changed = _raw_settings(url)
    assert changed != defaults
    restarts = container.restarts()

    # The method of either client, so the result is not known to be None.
    reset: Any = clock.settings.reset
    assert await resolve(reset(confirm=True)) is None

    new_url = container.wait_for_restart(restarts)
    assert _raw_settings(new_url) == defaults
    assert container.restarts() == restarts + 1


async def test_a_reset_keeps_the_system_configuration_and_drops_pushed_apps(
    reset_clock: tuple[_Container, _Clock, str],
) -> None:
    # WRITE: changes and restarts a container of its own.
    container, clock, url = reset_clock
    _put(url, "/api/v1/system", {"hostname": "reset-test"})
    system = _get(url, "/api/v1/system").content
    assert json.loads(system)["hostname"] == "reset-test"
    await resolve(clock.apps.push("resettest", PushedApp(text="x")))
    assert "resettest" in [app.name for app in await resolve(clock.apps.list())]
    restarts = container.restarts()

    await resolve(clock.settings.reset(confirm=True))
    new_url = container.wait_for_restart(restarts)

    assert _get(new_url, "/api/v1/system").content == system
    # A pushed app lives in memory only. awtrix-linux listed one that was named
    # in the order lists as present: false after a restart, so absent or not
    # present both mean that it is gone.
    apps = {app["name"]: app for app in _get(new_url, "/api/v1/apps").json()}
    assert "resettest" not in apps or apps["resettest"]["present"] is False
