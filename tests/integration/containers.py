"""Containers of awtrix-linux that the integration tests start for themselves.

A test that needs a program of its own, because it restarts it or changes the
rights of its folder, starts a container from the image of the harness. The
container is published on a free port of the loopback address and removed
afterwards, also if the test fails. Docker is asked for the restart policy
``unless-stopped``: a container without one stays stopped after a reset, and the
policy does no harm to a test that does not restart. Every wait ends at a
deadline of ``LIMIT`` seconds, and so do the commands and requests inside of it.
All tests that use a container are skipped without the docker command or the
image, or if ``DOCKER_HOST`` names another computer. A test that needs the address
of the program to stay the same after a restart starts its container with
``start_container_on_fixed_port``, which publishes a port that was picked first.
"""

import os
import shutil
import socket
import subprocess
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
import pytest

_DEFAULT_IMAGE = "awtrixng-awtrix-linux:local"
# The longest that a container may take to start, or to come back after a reset.
LIMIT = 60.0


def _remaining(end: float) -> float:
    """Return the seconds until ``end``, which is a time of ``time.monotonic``."""
    left = end - time.monotonic()
    if left <= 0:
        raise AssertionError(f"the limit of {LIMIT} seconds was reached")
    return left


def docker(*arguments: str, end: float | None = None, check: bool = True) -> str:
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


class Container:
    """A container of awtrix-linux that Docker starts again when it ends."""

    def __init__(self, name: str) -> None:
        self.name = name

    def url(self, end: float) -> str | None:
        """Return the address of the program, or None while there is none."""
        port = docker("port", self.name, "8080/tcp", end=end, check=False)
        return f"http://{port.splitlines()[0]}" if port else None

    def restarts(self, end: float | None = None) -> int:
        """Return how often Docker started the program again.

        A failed inspect is tried again until ``end``, which is the limit from
        now if it is left out.
        """
        end = time.monotonic() + LIMIT if end is None else end
        while True:
            try:
                return int(
                    docker(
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
        end = time.monotonic() + LIMIT if end is None else end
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
        end = time.monotonic() + LIMIT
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
                docker("rm", "--force", self.name, check=False)
            except subprocess.TimeoutExpired:
                continue
            return


@contextmanager
def start_container(prefix: str, *arguments: str) -> Iterator[Container]:
    """Start a container whose name begins with ``prefix`` and remove it after.

    ``arguments`` are given to the program, after the ones that the image sets.
    """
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
    container = Container(f"{prefix}-{os.getpid()}-{uuid.uuid4().hex[:8]}")
    try:
        docker(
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
            *arguments,
        )
        yield container
    finally:
        container.remove()


def image_or_skip() -> str:
    """Return the image, or skip the test if a container cannot be started."""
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
    return image


def free_port() -> int:
    """Return a port of the loopback address that nothing listens on now."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def free_udp_port() -> int:
    """Return a UDP port of the loopback address that nothing uses now."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class FixedPortContainer(Container):
    """A container whose program stays on one host port, also after a restart.

    A container with a random host port can get another one when Docker starts
    it again, which a client that waits for the restart cannot follow.
    ``udp_port`` is the port of the loopback address to which the UDP port 4214
    of the program is published, if it is.
    """

    def __init__(self, name: str, port: int, udp_port: int | None = None) -> None:
        super().__init__(name)
        self.port = port
        self.udp_port = udp_port

    def url(self, end: float) -> str | None:
        """Return the address of the program, which never changes."""
        return f"http://127.0.0.1:{self.port}"


@contextmanager
def start_container_on_fixed_port(
    prefix: str, *, udp: bool = False
) -> Iterator[FixedPortContainer]:
    """Start a container like ``start_container`` does, on a port that is fixed.

    The port is a free one of the loopback address that is picked first. It stays
    the one of the container for as long as it exists. If another program takes
    the port in between, Docker refuses to start the container, and a new port is
    picked, up to five times. With ``udp`` the UDP port 4214 of the program is
    published as well, to a free UDP port of the loopback address and to nothing
    else, which the container tells as ``udp_port``.
    """
    image = image_or_skip()
    name = f"{prefix}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    attempts = 5
    while True:
        port = free_port()
        udp_port = free_udp_port() if udp else None
        container = FixedPortContainer(name, port, udp_port)
        published = ["--publish", f"127.0.0.1:{udp_port}:4214/udp"] if udp_port else []
        try:
            docker(
                "run",
                "--detach",
                "--pull",
                "never",
                "--restart",
                "unless-stopped",
                "--name",
                name,
                "--publish",
                f"127.0.0.1:{port}:8080",
                *published,
                image,
            )
            break
        except subprocess.CalledProcessError:
            # Another program may have taken the port since it was picked.
            container.remove()
            attempts -= 1
            if attempts == 0:
                raise
    try:
        yield container
    finally:
        container.remove()
