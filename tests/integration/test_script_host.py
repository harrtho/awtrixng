"""Tests of ``script_host.status`` against awtrix-linux.

Only what was seen on awtrix-linux is asserted, not what a clock does. Every
test starts a container of its own from the image of the harness, published on a
fixed port of the loopback address so that the address stays the same when the
program is restarted, and removes it afterwards, also if the test fails. Nothing
here writes to the program of ``AWTRIX_LINUX_URL``. The tests that change the
container carry the comment ``WRITE``, as a convention of this folder. All tests
need the docker command and the image, and are skipped without them.

The pairing is set with ``system.update`` and applies after a restart of the
program, as awtrix-linux makes the link at its start. The hosts are ``.invalid``
names, which never resolve, and the discard port of the loopback address, which
refuses the connection, so that nothing leaves the computer. The key is made up
for each run, and no test shows it: the tests compare the SHA-256 digest of what
the program holds with the one of the key, so that a failed comparison prints no
key. The states ``resolving`` and ``up`` and a list of offers that is not empty
come from the upstream description and are not seen here, as no script host runs.
"""

import hashlib
import secrets
import time
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    ScriptHostStatus,
    SystemUpdate,
)
from tests.clients import resolve
from tests.integration.containers import (
    LIMIT,
    FixedPortContainer,
    docker,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-script-host-test"
_PATH = "/api/v1/scripthost"
_NOT_FOUND = "host.invalid:9"
_REFUSED = "127.0.0.1:9"
_USER = "script-host"
_PASSWORD = "script-host-made-up"
# How long a link that is made at the start is waited for, in seconds.
_DEADLINE = 15.0


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _new_key() -> str:
    """Return a key of 64 lower case hex digits, made up for this run."""
    return secrets.token_hex(32)


class _Box:
    """A container of its own, and what the tests do with it."""

    def __init__(self, container: FixedPortContainer, url: str) -> None:
        self.container = container
        self.url = url

    def raw(self, query: str = "", **headers: str) -> httpx.Response:
        return httpx.get(self.url + _PATH + query, headers=headers, timeout=10)

    def status_of(self, method: str, path: str) -> int:
        """Send a request as it is, and return the status."""
        return httpx.request(method, self.url + path, timeout=10).status_code

    def put_system(
        self, body: dict[str, object], auth: tuple[str, str] | None = None
    ) -> int:
        return httpx.put(
            self.url + "/api/v1/system", json=body, auth=auth, timeout=10
        ).status_code

    def pair(self, host: str, key: str) -> None:
        answer = httpx.put(
            self.url + "/api/v1/system",
            json={"scriptHost": host, "scriptHostKey": key},
            timeout=10,
        )
        assert answer.status_code == 200

    def restart(self) -> None:
        docker("restart", self.container.name)
        self.url = self.container.wait_until_answering()

    def wait_for_link(self, wanted: str) -> dict[str, object]:
        """Return the answer once the link is the wanted one, or fail."""
        end = time.monotonic() + _DEADLINE
        while True:
            answer = self.raw()
            assert answer.status_code == 200
            body: dict[str, object] = answer.json()
            if body["link"] == wanted:
                return body
            assert time.monotonic() < end, f"the link was {body['link']!r}"
            time.sleep(0.25)


@pytest.fixture
def box() -> Iterator[_Box]:
    """Return a container of its own that answers, unpaired again after the test."""
    assert LIMIT > _DEADLINE
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer is written to.
        check_target(url, allow_remote=False)
        own = _Box(started, url)
        try:
            yield own
        finally:
            try:
                httpx.put(
                    own.url + "/api/v1/system", json={"scriptHost": ""}, timeout=5
                )
            except httpx.HTTPError:
                # The container is removed right after this.
                pass


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


@pytest.fixture
async def clock(kind: str, box: _Box) -> AsyncIterator[_Clock]:
    """Return a client of the container, once of each kind."""
    if kind == "sync":
        with AwtrixClient(box.url) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(box.url) as async_client:
            yield async_client


async def test_an_unpaired_clock_answers_off_with_nothing_else(
    box: _Box, clock: _Clock
) -> None:
    status = await resolve(clock.script_host.status())
    with_secrets = await resolve(clock.script_host.status(include_secrets=True))

    assert isinstance(status, ScriptHostStatus)
    assert (status.mode, status.host, status.link) == ("off", "", "off")
    assert status.key is None
    assert status.offers == []
    assert status.model_extra == {}
    assert with_secrets == status
    answer = box.raw()
    assert answer.headers["content-type"].startswith("application/json")
    assert list(answer.json()) == ["mode", "host", "link", "offers"]


def test_the_secrets_parameter_changes_nothing_while_unpaired(box: _Box) -> None:
    plain = box.raw().json()

    for query in ("?secrets=1", "?secrets=0", "?secrets=", "?SECRETS=1", "?secrets"):
        assert box.raw(query).json() == plain


async def test_a_pairing_shows_remote_with_the_link_off_until_a_restart(
    box: _Box, clock: _Clock
) -> None:
    # WRITE: pairs a container of its own.
    key = _new_key()
    box.pair(_NOT_FOUND, key)

    status = await resolve(clock.script_host.status())
    with_secrets = await resolve(clock.script_host.status(include_secrets=True))

    assert (status.mode, status.host, status.link) == ("remote", _NOT_FOUND, "off")
    assert status.key is None
    assert status.offers == []
    assert with_secrets.key is not None
    assert _digest(with_secrets.key.get_secret_value()) == _digest(key)


async def test_a_host_that_does_not_resolve_is_not_found_after_a_restart(
    box: _Box, clock: _Clock
) -> None:
    # WRITE: pairs and restarts a container of its own.
    key = _new_key()
    box.pair(_NOT_FOUND, key)
    box.restart()
    box.wait_for_link("notFound")

    status = await resolve(clock.script_host.status())
    with_secrets = await resolve(clock.script_host.status(include_secrets=True))

    assert (status.mode, status.host, status.link) == ("remote", _NOT_FOUND, "notFound")
    assert status.key is None
    assert status.offers == []
    assert with_secrets.key is not None
    assert _digest(with_secrets.key.get_secret_value()) == _digest(key)
    # The booleans are made first, so that a failed assertion shows no key.
    in_repr = key in repr(with_secrets)
    in_json = key in with_secrets.model_dump_json()
    assert not in_repr
    assert not in_json


async def test_a_host_that_refuses_the_connection_is_down_after_a_restart(
    box: _Box, clock: _Clock
) -> None:
    # WRITE: pairs and restarts a container of its own.
    box.pair(_REFUSED, _new_key())
    box.restart()
    box.wait_for_link("down")

    status = await resolve(clock.script_host.status())

    assert (status.mode, status.host, status.link) == ("remote", _REFUSED, "down")
    assert status.offers == []


async def test_a_host_without_a_port_is_read_as_it_was_set(
    box: _Box, clock: _Clock
) -> None:
    # WRITE: pairs and restarts a container of its own.
    box.pair("host.invalid", _new_key())
    box.restart()
    box.wait_for_link("notFound")

    status = await resolve(clock.script_host.status())

    assert (status.mode, status.host) == ("remote", "host.invalid")


def test_the_clock_gives_the_key_for_any_secrets_parameter_in_lower_case(
    box: _Box,
) -> None:
    # WRITE: pairs and restarts a container of its own.
    key = _new_key()
    box.pair(_NOT_FOUND, key)
    box.restart()
    box.wait_for_link("notFound")

    for query in ("?secrets=1", "?secrets=0", "?secrets=", "?secrets=true"):
        answer = box.raw(query).json()
        assert _digest(answer["key"]) == _digest(key)
    assert "key" not in box.raw("?SECRETS=1").json()
    assert "key" not in box.raw().json()


async def test_an_unpairing_takes_the_key_and_the_host_away(
    box: _Box, clock: _Clock
) -> None:
    # WRITE: pairs and unpairs a container of its own.
    box.pair(_NOT_FOUND, _new_key())
    await resolve(clock.system.update(SystemUpdate(script_host="")))

    status = await resolve(clock.script_host.status(include_secrets=True))

    assert (status.mode, status.host) == ("off", "")
    assert status.key is None
    assert status.offers == []


async def test_a_foreign_page_is_refused_the_key_and_not_the_plain_status(
    box: _Box, clock: _Clock
) -> None:
    # WRITE: pairs a container of its own.
    box.pair(_NOT_FOUND, _new_key())

    foreign = box.raw("?secrets=1", Origin="http://page.invalid")
    plain = box.raw(Origin="http://page.invalid")
    cross_site = box.raw("?secrets=1", **{"Sec-Fetch-Site": "cross-site"})
    own = box.raw("?secrets=1", **{"Sec-Fetch-Site": "same-origin"})

    assert foreign.status_code == 403
    assert foreign.json()["error"]["code"] == "forbiddenOrigin"
    assert cross_site.status_code == 403
    assert plain.status_code == 200
    assert "key" not in plain.json()
    assert own.status_code == 200
    assert "key" in own.json()
    # The library sends neither header, so it is not refused.
    status = await resolve(clock.script_host.status(include_secrets=True))
    assert status.key is not None


def test_other_methods_and_spellings_of_the_path_are_refused(box: _Box) -> None:
    for method in ("POST", "PUT", "DELETE", "HEAD", "PATCH"):
        assert box.status_of(method, _PATH) == 405
    assert box.status_of("GET", _PATH + "/") == 404
    assert box.status_of("GET", "/api/v1/ScriptHost") == 404


async def test_a_login_is_needed_and_the_status_is_read_with_it(
    box: _Box, kind: str
) -> None:
    # WRITE: switches the login of a container of its own on.
    assert (
        box.put_system({"authEnabled": True, "authUser": _USER, "authPass": _PASSWORD})
        == 200
    )
    plain: _Clock
    login: _Clock
    if kind == "sync":
        plain = AwtrixClient(box.url)
        login = AwtrixClient(box.url, username=_USER, password=_PASSWORD)
    else:
        plain = AsyncAwtrixClient(box.url)
        login = AsyncAwtrixClient(box.url, username=_USER, password=_PASSWORD)
    try:
        with pytest.raises(AuthenticationError):
            await resolve(plain.script_host.status())
        assert (await resolve(login.script_host.status())).mode == "off"
    finally:
        await _close(plain)
        await _close(login)
    assert box.put_system({"authEnabled": False}, auth=(_USER, _PASSWORD)) == 200
