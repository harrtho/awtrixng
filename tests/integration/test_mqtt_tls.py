"""Tests of the methods of ``mqtt_tls`` against awtrix-linux.

Only what was seen on awtrix-linux is asserted, not what a clock does: the
upstream pages mark the routes for the TC002, and nothing was seen on one. The
state is read from the shared program. Everything that changes the trust, or the
program, runs in a container of its own that is removed afterwards, and the
tests that upload carry the comment ``WRITE``, as a convention of this folder.
``delete_ca`` is called at the end of each of them, in a ``finally``.

What was seen: a state of ``{"ca": "public", "pending": null}`` that an upload
turned to ``"uploaded"``, that a second upload replaced, that a restart kept
and that a deletion, also a second one, turned back to ``"public"``; the files
of the program that hold the upload; 422 with the field ``certificate`` for what
is no certificate, which left the state and the stored file as they were; and
401, 415, 400 and 507 for a missing login, the content type, a body that is no
JSON and a folder that cannot be written. A stored file that cannot be read gave
``"unusable"`` after a restart, and a deletion removed it. A second container
that shares the network of the program, with an ``openssl s_server`` of the same
image and a certificate that it made itself, made the state show the SHA-256 of
that certificate as ``pending``, which went away after the fingerprint was set
as the pin and after the certificate was uploaded. The tests skip without Docker
or the image, and the peer skips if the image has no ``openssl``.

Not seen, and as the upstream description says: the routes on a TC002, that the
clock then trusts only the uploaded authority for a broker that it connects to,
and what a clock answers for a text that awtrix-linux took and a TC002 may not.
"""

import asyncio
import hashlib
import logging
import subprocess
import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from functools import partial
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    InsufficientStorageError,
    InvalidValueError,
    MqttTlsState,
    SystemUpdate,
    UnsupportedFeatureError,
)
from tests.clients import resolve
from tests.integration.containers import (
    LIMIT,
    FixedPortContainer,
    docker,
    image_or_skip,
    start_container_on_fixed_port,
)
from tests.integration.guard import check_target
from tests.pems import CA, OTHER_CA

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-mqtt-tls-test"
_PATH = "/api/v1/mqtt/tls"
_CA_PATH = "/api/v1/mqtt/tls/ca"
_FILE = "/data/tls/mqtt-ca.pem"
_USER = "mqtt-tls"
_PASSWORD = "mqtt-tls-made-up"
_PUBLIC = {"ca": "public", "pending": None}
_JSON = {"Content-Type": "application/json"}
# The longest that the program may take to show a refused broker, in seconds.
_PENDING_LIMIT = 90.0
_LOG = logging.getLogger(__name__)
_HEX = set("0123456789abcdef")


def _raw(url: str, method: str, path: str, **arguments: Any) -> httpx.Response:
    return httpx.request(method, url + path, timeout=10, **arguments)


def _put(url: str, certificate: object) -> httpx.Response:
    return _raw(url, "PUT", _CA_PATH, json={"certificate": certificate})


# What the shared program answers to the state.


async def test_the_state_is_the_public_authorities_and_no_pending_broker(
    clock: _Clock, linux_url: str
) -> None:
    state = await resolve(clock.mqtt_tls.state())

    assert isinstance(state, MqttTlsState)
    assert (state.ca, state.pending) == ("public", None)
    assert state.model_extra == {}
    answer = _raw(linux_url, "GET", _PATH)
    assert answer.headers["content-type"].startswith("application/json")
    assert answer.json() == _PUBLIC
    assert list(answer.json()) == ["ca", "pending"]
    assert answer.text == '{"ca":"public","pending":null}'


async def test_the_program_reports_the_flag_and_the_query_makes_no_difference(
    clock: _Clock, linux_url: str
) -> None:
    capabilities = await resolve(clock.device.capabilities())

    assert capabilities.mqtt_tls is True
    assert _raw(linux_url, "GET", _PATH + "?ca=uploaded&x=1").json() == _PUBLIC


@pytest.mark.parametrize(
    "path", [_PATH + "/", "/api/v1/MQTT/tls", "/api/v1/mqtt/TLS", "/api/v1/mqtt"]
)
def test_a_slash_at_the_end_another_case_and_the_prefix_are_answered_with_404(
    linux_url: str, path: str
) -> None:
    answer = _raw(linux_url, "GET", path)

    assert answer.status_code == 404
    assert answer.json() == {"error": {"code": "notFound", "message": "unknown route"}}


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH"])
def test_the_state_is_read_only(linux_url: str, method: str) -> None:
    answer = _raw(linux_url, method, _PATH)

    assert answer.status_code == 405
    assert answer.json()["error"] == {
        "code": "methodNotAllowed",
        "message": "allowed: GET",
    }


@pytest.mark.parametrize("method", ["GET", "POST", "PATCH"])
def test_the_authority_is_put_or_deleted_and_nothing_else(
    linux_url: str, method: str
) -> None:
    answer = _raw(linux_url, method, _CA_PATH)

    assert answer.status_code == 405
    assert answer.json()["error"] == {
        "code": "methodNotAllowed",
        "message": "allowed: PUT, DELETE",
    }


def test_options_are_answered_without_a_body(linux_url: str) -> None:
    for path in (_PATH, _CA_PATH):
        answer = _raw(linux_url, "OPTIONS", path)

        assert answer.status_code == 204
        assert answer.content == b""


# What needs a program of its own.


class _Box:
    """A container of its own, and what the tests do with it."""

    def __init__(self, container: FixedPortContainer, url: str) -> None:
        self.container = container
        self.url = url

    def put_system(
        self, body: dict[str, object], auth: tuple[str, str] | None = None
    ) -> int:
        return httpx.put(
            self.url + "/api/v1/system", json=body, auth=auth, timeout=10
        ).status_code

    def restart(self) -> None:
        docker("restart", self.container.name)
        self.url = self.container.wait_until_answering()

    def run(self, command: str) -> str:
        """Run a shell command in the container, as the program's user."""
        return docker("exec", self.container.name, "sh", "-c", command)

    def stored(self) -> str:
        """Return the checksum of the stored file, or an empty text if there is none."""
        return self.run(f"sha256sum {_FILE} 2>/dev/null | cut -c1-64")


@pytest.fixture
def box() -> Iterator[_Box]:
    """Return a container of its own that answers."""
    with start_container_on_fixed_port(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer is written to.
        check_target(url, allow_remote=False)
        yield _Box(started, url)


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
async def own(box: _Box, kind: str) -> AsyncIterator[_Clock]:
    """Return a client of the container of its own, and delete its CA at the end."""
    client: _Clock = (
        AwtrixClient(box.url) if kind == "sync" else AsyncAwtrixClient(box.url)
    )
    try:
        yield client
    finally:
        # Best effort: the container is removed by the fixture of the box, and a
        # failed cleanup must not hide the error of the test. It is logged, as a
        # warning would be an error under the settings of pytest.
        try:
            await resolve(client.mqtt_tls.delete_ca())
        except Exception:  # noqa: BLE001
            _LOG.warning(
                "the CA could not be deleted at the end of the test", exc_info=True
            )
        try:
            await _close(client)
        except Exception:  # noqa: BLE001
            _LOG.warning(
                "the client could not be closed at the end of the test", exc_info=True
            )


def _calls(clock: _Clock) -> list[Callable[[], object]]:
    """Return the three calls of ``mqtt_tls``, each without an argument."""
    return [
        clock.mqtt_tls.state,
        partial(clock.mqtt_tls.set_ca, CA),
        clock.mqtt_tls.delete_ca,
    ]


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


async def test_an_upload_is_replaced_kept_over_a_restart_and_deleted(
    box: _Box, own: _Clock
) -> None:
    # WRITE: uploads and deletes the CA of a container of its own.
    state = await resolve(own.mqtt_tls.set_ca(CA))

    assert (state.ca, state.pending) == ("uploaded", None)
    first = box.stored()
    assert first
    assert (await resolve(own.mqtt_tls.state())).ca == "uploaded"
    assert (await resolve(own.mqtt_tls.set_ca(OTHER_CA))).ca == "uploaded"
    second = box.stored()
    assert second
    assert second != first
    assert (await resolve(own.mqtt_tls.set_ca(OTHER_CA))).ca == "uploaded"
    assert box.stored() == second

    box.restart()
    assert (await resolve(own.mqtt_tls.state())).ca == "uploaded"
    assert box.stored() == second

    assert (await resolve(own.mqtt_tls.delete_ca())).model_dump() == _PUBLIC
    assert box.stored() == ""
    assert (await resolve(own.mqtt_tls.delete_ca())).model_dump() == _PUBLIC
    box.restart()
    assert (await resolve(own.mqtt_tls.state())).model_dump() == _PUBLIC


async def test_a_bundle_text_around_a_block_and_other_line_ends_are_taken(
    box: _Box, own: _Clock
) -> None:
    # WRITE: uploads the CA of a container of its own.
    for pem in (
        CA + OTHER_CA,
        "# a comment\nsubject=x\n" + CA,
        CA + "\ntrailing text\n",
        CA.replace("\n", "\r\n"),
        CA.replace("CERTIFICATE", "X509 CERTIFICATE"),
        CA.rstrip("\n"),
    ):
        assert (await resolve(own.mqtt_tls.set_ca(pem))).ca == "uploaded"
        assert box.stored()


async def test_the_clock_sees_the_text_as_it_was_sent_and_the_size_is_counted_in_bytes(
    box: _Box, own: _Clock
) -> None:
    # WRITE: uploads the CA of a container of its own.
    at_the_limit = CA + "\n" * (65536 - len(CA))

    assert (await resolve(own.mqtt_tls.set_ca(at_the_limit))).ca == "uploaded"
    kept = box.stored()
    assert kept
    over = _put(box.url, CA + "\n" * (65537 - len(CA)))
    assert over.status_code == 422
    assert over.json()["error"] == {
        "code": "validationFailed",
        "message": "at most 65536 bytes",
        "field": "certificate",
    }
    # 65536 characters, of which one has two bytes.
    wide = _put(box.url, CA + "ä" + "\n" * (65536 - len(CA) - 1))
    assert wide.status_code == 422
    assert wide.json()["error"]["message"] == "at most 65536 bytes"
    assert box.stored() == kept
    assert (await resolve(own.mqtt_tls.state())).ca == "uploaded"


@pytest.mark.parametrize(
    ("certificate", "message"),
    [
        ("", "expected a PEM string"),
        (None, "expected a PEM string"),
        (5, "expected a PEM string"),
        ([CA], "expected a PEM string"),
        ({"pem": CA}, "expected a PEM string"),
        ("  \n\t ", "invalid certificate"),
        ("hello", "invalid certificate"),
        ("-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n", "invalid"),
        ("-----BEGIN CERTIFICATE-----\n-----END CERTIFICATE-----\n", "invalid"),
        (CA.split("-----END")[0], "invalid certificate"),
        (CA.replace("CERTIFICATE", "TRUSTED CERTIFICATE"), "invalid certificate"),
        (CA.replace("\n", ""), "invalid certificate"),
        (CA.replace("\n", " "), "invalid certificate"),
        ("x" + CA, "invalid certificate"),
        (CA.replace("-----END", "x-----END"), "invalid certificate"),
        (CA.replace("-----END C", "-----END X509 C"), "invalid certificate"),
        (CA.replace("-----BEGIN C", "-----BEGIN X509 C"), "invalid certificate"),
        ("-----BEGIN CERTIFICATE-----\n\n\n-----END CERTIFICATE-----\n", "invalid"),
        (CA.replace("MIIBfTCC", "MIIBf!CC"), "invalid certificate"),
        (CA.replace("CERTIFICATE-----\nMII", "CERTIFICATE-----MII"), "invalid"),
        ("-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n", "invalid"),
    ],
)
def test_what_the_clock_refuses_leaves_the_state_and_the_stored_file_as_they_were(
    box: _Box, certificate: object, message: str
) -> None:
    # WRITE: uploads the CA of a container of its own, which is deleted at the end.
    assert _put(box.url, CA).status_code == 200
    try:
        kept = box.stored()

        answer = _put(box.url, certificate)

        assert answer.status_code == 422
        error = answer.json()["error"]
        assert error["code"] == "validationFailed"
        assert error["field"] == "certificate"
        assert error["message"].startswith(message.split()[0])
        assert box.stored() == kept
        assert _raw(box.url, "GET", _PATH).json() == {
            "ca": "uploaded",
            "pending": None,
        }
    finally:
        assert _raw(box.url, "DELETE", _CA_PATH).status_code == 200


def test_a_body_that_is_no_json_or_has_the_wrong_content_type_is_refused(
    box: _Box,
) -> None:
    # WRITE: sends texts that the program refuses, to a container of its own.
    body = b'{"certificate": "x"}'
    cases: list[tuple[int, str, dict[str, Any]]] = [
        (400, "invalidJson", {"content": b"{not json", "headers": _JSON}),
        (400, "invalidJson", {"content": b"", "headers": _JSON}),
        (400, "invalidJson", {"headers": _JSON}),
        (
            415,
            "unsupportedMediaType",
            {"content": body, "headers": {"Content-Type": "text/plain"}},
        ),
        (
            415,
            "unsupportedMediaType",
            {
                "content": body,
                "headers": {"Content-Type": "application/x-www-form-urlencoded"},
            },
        ),
    ]
    for status, code, arguments in cases:
        answer = _raw(box.url, "PUT", _CA_PATH, **arguments)

        assert (answer.status_code, answer.json()["error"]["code"]) == (status, code)
    assert _raw(box.url, "GET", _PATH).json() == _PUBLIC


async def test_a_library_that_refuses_a_text_sends_nothing(
    box: _Box, own: _Clock
) -> None:
    # WRITE: nothing is sent to the container of its own, which is checked.
    before = box.stored()

    for bad in ("", "hello", CA.replace("\n", ""), CA + "-----BEGIN PRIVATE KEY-----"):
        with pytest.raises(ValueError, match="pem"):
            await resolve(own.mqtt_tls.set_ca(bad))

    assert box.stored() == before == ""


async def test_a_422_of_the_clock_is_an_invalid_value_with_the_field(
    box: _Box, own: _Clock
) -> None:
    # WRITE: sends a text to a container of its own that the program refuses.
    block = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"

    with pytest.raises(InvalidValueError) as error:
        await resolve(own.mqtt_tls.set_ca(block))

    assert error.value.status == 422
    assert error.value.field == "certificate"
    assert (await resolve(own.mqtt_tls.state())).model_dump() == _PUBLIC


async def test_a_login_is_needed_and_the_state_is_read_with_it(
    box: _Box, kind: str
) -> None:
    # WRITE: switches the login of a container of its own on, and uploads a CA.
    assert (
        box.put_system({"authEnabled": True, "authUser": _USER, "authPass": _PASSWORD})
        == 200
    )
    auth = (_USER, _PASSWORD)
    plain: _Clock
    login: _Clock
    if kind == "sync":
        plain = AwtrixClient(box.url)
        login = AwtrixClient(box.url, username=_USER, password=_PASSWORD)
    else:
        plain = AsyncAwtrixClient(box.url)
        login = AsyncAwtrixClient(box.url, username=_USER, password=_PASSWORD)
    try:
        for call in _calls(plain):
            with pytest.raises(AuthenticationError):
                await resolve(call())
        assert (await resolve(login.mqtt_tls.set_ca(CA))).ca == "uploaded"
        assert (await resolve(login.mqtt_tls.state())).ca == "uploaded"
    finally:
        assert (await resolve(login.mqtt_tls.delete_ca())).ca == "public"
        await _close(plain)
        await _close(login)
    for method, path in (("GET", _PATH), ("PUT", _CA_PATH), ("DELETE", _CA_PATH)):
        for wrong in (None, (_USER, "wrong")):
            answer = _raw(box.url, method, path, auth=wrong, json={"certificate": CA})
            assert answer.status_code == 401
            assert answer.headers["www-authenticate"].startswith("Basic")
    assert _raw(box.url, "GET", _PATH, auth=auth).json() == _PUBLIC


async def test_a_stored_file_that_cannot_be_read_is_unusable_until_it_is_deleted(
    box: _Box, own: _Clock
) -> None:
    # WRITE: damages the CA file of a container of its own and restarts it.
    assert (await resolve(own.mqtt_tls.set_ca(CA))).ca == "uploaded"
    box.run(f"printf 'not a certificate\\n' > {_FILE}")
    box.restart()

    state = await resolve(own.mqtt_tls.state())
    assert (state.ca, state.pending) == ("unusable", None)
    assert (await resolve(own.mqtt_tls.delete_ca())).model_dump() == _PUBLIC
    assert box.stored() == ""
    box.run(f": > {_FILE}")
    box.restart()
    assert (await resolve(own.mqtt_tls.state())).ca == "unusable"
    assert (await resolve(own.mqtt_tls.set_ca(CA))).ca == "uploaded"
    box.restart()
    assert (await resolve(own.mqtt_tls.state())).ca == "uploaded"


async def test_a_folder_that_cannot_be_written_is_a_507_and_changes_nothing(
    box: _Box, own: _Clock
) -> None:
    # WRITE: makes the folder of the CA of a container of its own read-only.
    assert (await resolve(own.mqtt_tls.set_ca(CA))).ca == "uploaded"
    kept = box.stored()
    box.run("chmod 500 /data/tls")
    try:
        with pytest.raises(InsufficientStorageError) as upload:
            await resolve(own.mqtt_tls.set_ca(OTHER_CA))
        with pytest.raises(InsufficientStorageError) as deletion:
            await resolve(own.mqtt_tls.delete_ca())
    finally:
        box.run("chmod 700 /data/tls")

    for error in (upload, deletion):
        assert error.value.status == 507
        assert error.value.code == "insufficientStorage"
        assert "not saved" in str(error.value)
    assert box.stored() == kept
    assert (await resolve(own.mqtt_tls.state())).ca == "uploaded"


async def test_the_flag_stays_with_the_scripting_off_and_the_route_works(
    box: _Box, kind: str
) -> None:
    # WRITE: switches the scripting of a container of its own off and restarts it.
    assert box.put_system({"scriptingEnabled": False}) == 200
    box.restart()
    clock: _Clock = (
        AwtrixClient(box.url) if kind == "sync" else AsyncAwtrixClient(box.url)
    )
    try:
        capabilities = await resolve(clock.device.capabilities())
        assert capabilities.mqtt_tls is True
        assert capabilities.gamepad is False
        assert (await resolve(clock.mqtt_tls.state())).model_dump() == _PUBLIC
    finally:
        await _close(clock)
        assert box.put_system({"scriptingEnabled": True}) == 200


async def test_a_pin_and_an_upload_do_not_change_the_other_state(
    box: _Box, own: _Clock
) -> None:
    # WRITE: sets the pin and uploads a CA in a container of its own.
    pin = "ab" * 32
    assert box.put_system({"mqttTlsPin": pin}) == 200
    assert (await resolve(own.mqtt_tls.state())).model_dump() == _PUBLIC
    assert (await resolve(own.mqtt_tls.set_ca(CA))).ca == "uploaded"
    config = _raw(box.url, "GET", "/api/v1/system").json()
    assert config["mqttTlsPin"] == pin
    assert config["mqttTls"] is False


# A peer that shows a certificate which no authority vouched for.

_PEER_COMMAND = (
    "openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes "
    "-keyout /tmp/key.pem -out /tmp/cert.pem -days 2 -subj /CN=localhost "
    "-addext subjectAltName=DNS:localhost 2>/dev/null "
    "&& exec openssl s_server -accept 127.0.0.1:8883 -cert /tmp/cert.pem "
    "-key /tmp/key.pem -quiet -no_ign_eof"
)


class _Peer:
    """A TLS server in a container that shares the network of the program."""

    def __init__(self, name: str) -> None:
        self.name = name

    def certificate(self) -> str:
        """Return the PEM of the certificate that the server shows."""
        return docker("exec", self.name, "cat", "/tmp/cert.pem")

    def fingerprint(self) -> str:
        """Return the SHA-256 of that certificate, as 64 lower case digits."""
        der = subprocess.run(
            [
                "docker",
                "exec",
                self.name,
                "openssl",
                "x509",
                "-in",
                "/tmp/cert.pem",
                "-outform",
                "der",
            ],
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout
        return hashlib.sha256(der).hexdigest()


@contextmanager
def _start_peer(box: _Box) -> Iterator[_Peer]:
    """Start a TLS server that the program of ``box`` reaches as ``localhost``.

    The server shares the network of the container, which a restart of the
    container replaces, so it is started after the last restart.
    """
    image = image_or_skip()
    has_openssl = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--entrypoint",
            "sh",
            image,
            "-c",
            "command -v openssl",
        ],
        capture_output=True,
        check=False,
        timeout=60,
    )
    if has_openssl.returncode:
        pytest.skip(f"the image {image} has no openssl for a TLS peer")
    name = f"{_NAME}-peer-{uuid.uuid4().hex[:8]}"
    try:
        docker(
            "run",
            "--detach",
            "--pull",
            "never",
            "--name",
            name,
            "--network",
            f"container:{box.container.name}",
            "--entrypoint",
            "sh",
            image,
            "-c",
            _PEER_COMMAND,
        )
        end = time.monotonic() + LIMIT
        while "BEGIN CERTIFICATE" not in docker(
            "exec", name, "cat", "/tmp/cert.pem", check=False
        ):
            assert time.monotonic() < end, "the peer made no certificate"
            time.sleep(0.2)
        yield _Peer(name)
    finally:
        docker("rm", "--force", name, check=False)


async def _pending(clock: _Clock, wanted: bool) -> MqttTlsState:
    """Return the state once ``pending`` is set, or is none, as ``wanted`` says."""
    end = time.monotonic() + _PENDING_LIMIT
    while True:
        state = await resolve(clock.mqtt_tls.state())
        if (state.pending is not None) == wanted:
            return state
        assert time.monotonic() < end, f"pending did not become {wanted}: {state}"
        await asyncio.sleep(0.5)


async def test_a_refused_broker_is_pending_until_it_is_pinned_or_uploaded(
    box: _Box, own: _Clock
) -> None:
    # WRITE: points a container of its own at a peer that it shares the network with.
    update = SystemUpdate(
        mqtt_enabled=True, mqtt_tls=True, mqtt_host="localhost", mqtt_port=8883
    )
    await resolve(own.system.update(update))
    box.restart()
    with _start_peer(box) as peer:
        fingerprint = peer.fingerprint()
        assert len(fingerprint) == 64
        assert set(fingerprint) <= _HEX

        state = await _pending(own, wanted=True)
        assert state.ca == "public"
        assert state.pending == fingerprint

        await resolve(own.system.update(SystemUpdate(mqtt_tls_pin=fingerprint)))
        assert (await _pending(own, wanted=False)).ca == "public"

        await resolve(own.system.update(SystemUpdate(mqtt_tls_pin="")))
        assert (await _pending(own, wanted=True)).pending == fingerprint

        uploaded = await resolve(own.mqtt_tls.set_ca(peer.certificate()))
        assert (uploaded.ca, uploaded.pending) == ("uploaded", None)
        assert (await _pending(own, wanted=False)).ca == "uploaded"


async def test_no_call_of_either_client_is_sent_for_a_clock_without_the_flag(
    box: _Box, kind: str
) -> None:
    # WRITE: the container of its own is asked, with the flag read as false.
    capabilities = _raw(box.url, "GET", "/api/v1/capabilities").json()
    capabilities["mqttTls"] = False

    class _Sync(httpx.BaseTransport):
        def __init__(self) -> None:
            self.sent: list[str] = []
            self.inner = httpx.HTTPTransport()

        def handle_request(self, request: httpx.Request) -> httpx.Response:
            self.sent.append(request.url.path)
            if request.url.path == "/api/v1/capabilities":
                return httpx.Response(200, json=capabilities)
            return self.inner.handle_request(request)

    class _Async(httpx.AsyncBaseTransport):
        def __init__(self) -> None:
            self.sent: list[str] = []
            self.inner = httpx.AsyncHTTPTransport()

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            self.sent.append(request.url.path)
            if request.url.path == "/api/v1/capabilities":
                return httpx.Response(200, json=capabilities)
            return await self.inner.handle_async_request(request)

    sync = _Sync()
    asynchronous = _Async()
    clock: _Clock = (
        AwtrixClient(box.url, transport=sync)
        if kind == "sync"
        else AsyncAwtrixClient(box.url, transport=asynchronous)
    )
    sent = sync.sent if kind == "sync" else asynchronous.sent
    try:
        for call in _calls(clock):
            with pytest.raises(UnsupportedFeatureError):
                await resolve(call())
    finally:
        await _close(clock)
    assert [path for path in sent if path.startswith(_PATH)] == []
