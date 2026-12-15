"""Tests of ``maintenance.update_firmware`` against awtrix-linux.

awtrix-linux is no clock that installs a firmware: by the upstream description it
answers the upload with 501, and these tests only check what it did when they
were written. The success path, the confirmation, a TC002 and a dropped
connection cannot be seen here, and are covered by the mock tests.

A firmware upload is something that the harness must never do to a program that
is shared, so each test starts a container of its own from the image of the
harness, published on a free port of the loopback address and removed afterwards,
and never uploads into the program of ``AWTRIX_LINUX_URL``. The images are made
up and hold nothing of a firmware. The helpers are in ``containers.py``.

The tests that upload carry the comment ``WRITE``, as a convention of this folder.
All tests need the docker command and the image, and are skipped without them, or
if ``DOCKER_HOST`` names another computer.

Nothing here was seen on a hardware clock.
"""

import logging
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest

from awtrixng import (
    ApiError,
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    ConfirmationRequiredError,
    PayloadTooLargeError,
)
from tests.clients import resolve
from tests.integration.containers import Container, start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_NAME = "awtrixng-firmware-test"
_MARK = "FIRMWAREMARK-2290-xs"
_IMAGE = b"\x7fIMG" + _MARK.encode() + b"\x00" * 64
_USER = "firmware"
_PASSWORD = "firmware-password"


class _Recording(httpx.HTTPTransport, httpx.AsyncBaseTransport):
    """The usual transport, which keeps the method and the path of every request."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[tuple[str, str]] = []
        self._asynchronous = httpx.AsyncHTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((request.method, request.url.path))
        return super().handle_request(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((request.method, request.url.path))
        return await self._asynchronous.handle_async_request(request)

    async def aclose(self) -> None:
        await self._asynchronous.aclose()


@pytest.fixture
def box() -> Iterator[tuple[Container, str]]:
    """Return a container of its own that answers, and its address."""
    with start_container(_NAME) as started:
        url = started.wait_until_answering()
        # Only a program of this computer, which is a Linux one, is uploaded into.
        check_target(url, allow_remote=False)
        yield started, url


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def _open(
    kind: str,
    url: str,
    transport: _Recording,
    username: str | None = None,
    password: str | None = None,
) -> _Clock:
    if kind == "sync":
        return AwtrixClient(
            url, username=username, password=password, transport=transport
        )
    return AsyncAwtrixClient(
        url, username=username, password=password, transport=transport
    )


async def _close(clock: _Clock) -> None:
    if isinstance(clock, AwtrixClient):
        clock.close()
    else:
        await clock.aclose()


@pytest.fixture
def transport() -> _Recording:
    return _Recording()


@pytest.fixture
async def clock(
    kind: str, box: tuple[Container, str], transport: _Recording
) -> AsyncIterator[_Clock]:
    _, url = box
    opened = _open(kind, url, transport)
    try:
        yield opened
    finally:
        await _close(opened)


def _enable_login(url: str) -> None:
    answer = httpx.put(
        url + "/api/v1/system",
        json={"authEnabled": True, "authUser": _USER, "authPass": _PASSWORD},
        timeout=5,
    )
    assert answer.status_code == 200


async def _snapshot(clock: _Clock) -> tuple[str, int | None]:
    """Return what an upload that changed nothing leaves alone."""
    state = await resolve(clock.device.state())
    settings = await resolve(clock.settings.get())
    return state.version, settings.brightness


def _uploads(transport: _Recording) -> list[tuple[str, str]]:
    return [sent for sent in transport.sent if sent[1] == "/update"]


async def test_the_state_names_no_image_and_has_no_update_object(
    clock: _Clock,
) -> None:
    state = await resolve(clock.device.state())

    assert state.update_image == ""
    assert state.update is None


async def test_the_upload_is_answered_with_501_not_supported(
    clock: _Clock, transport: _Recording
) -> None:
    # WRITE: uploads an image into a container of its own, which does not take it.
    with pytest.raises(ApiError) as caught:
        await resolve(clock.maintenance.update_firmware(_IMAGE, confirm=True))

    assert type(caught.value) is ApiError
    assert caught.value.status == 501
    assert caught.value.code == "notSupported"
    assert _uploads(transport) == [("POST", "/update")]


async def test_the_upload_is_sent_once_and_the_state_is_not_polled(
    clock: _Clock, transport: _Recording
) -> None:
    # WRITE: uploads an image into a container of its own, which does not take it.
    with pytest.raises(ApiError):
        await resolve(clock.maintenance.update_firmware(_IMAGE, confirm=True))

    assert transport.sent == [("GET", "/api/v1/device"), ("POST", "/update")]


async def test_nothing_changed_after_the_refused_upload(clock: _Clock) -> None:
    # WRITE: uploads an image into a container of its own, which does not take it.
    before = await _snapshot(clock)

    with pytest.raises(ApiError):
        await resolve(clock.maintenance.update_firmware(_IMAGE, confirm=True))

    assert await _snapshot(clock) == before


async def test_any_name_is_sent_as_the_clock_names_no_image(
    clock: _Clock, transport: _Recording
) -> None:
    # WRITE: uploads an image into a container of its own, which does not take it.
    with pytest.raises(ApiError) as caught:
        await resolve(
            clock.maintenance.update_firmware(
                _IMAGE, filename="any-name.bin", confirm=True
            )
        )

    # The name is no ValueError here, and the clock answers as for any other name.
    assert caught.value.status == 501
    assert len(_uploads(transport)) == 1


async def test_an_image_of_9_mib_is_answered_by_the_clock_with_413(
    clock: _Clock, transport: _Recording
) -> None:
    # WRITE: uploads an image into a container of its own, which does not take it.
    with pytest.raises(PayloadTooLargeError) as caught:
        await resolve(
            clock.maintenance.update_firmware(b"\x00" * (9 << 20), confirm=True)
        )

    # The library has no limit for this platform, so it is the clock that answered.
    assert caught.value.status == 413
    assert caught.value.code == "payloadTooLarge"
    assert len(_uploads(transport)) == 1
    # The clock closed that connection, and the client goes on with a new one.
    assert (await resolve(clock.device.state())).update is None


async def test_the_capabilities_are_read_again_after_the_upload(
    clock: _Clock, transport: _Recording
) -> None:
    # WRITE: uploads an image into a container of its own, which does not take it.
    await resolve(clock.device.capabilities())
    assert [sent[1] for sent in transport.sent].count("/api/v1/capabilities") == 1

    with pytest.raises(ApiError):
        await resolve(clock.maintenance.update_firmware(_IMAGE, confirm=True))
    await resolve(clock.device.capabilities())

    assert [sent[1] for sent in transport.sent].count("/api/v1/capabilities") == 2


async def test_without_confirmation_nothing_is_sent(
    clock: _Clock, transport: _Recording
) -> None:
    before = await _snapshot(clock)
    sent = len(transport.sent)

    with pytest.raises(ConfirmationRequiredError):
        await resolve(clock.maintenance.update_firmware(_IMAGE))
    with pytest.raises(ConfirmationRequiredError):
        await resolve(clock.maintenance.update_firmware(_IMAGE, confirm=False))

    assert len(transport.sent) == sent
    assert await _snapshot(clock) == before


async def test_a_wrong_login_stops_at_the_read_of_the_state(
    kind: str, box: tuple[Container, str], transport: _Recording
) -> None:
    # WRITE: switches the login of a container of its own on, and uploads into it.
    _, url = box
    _enable_login(url)
    wrong = _open(kind, url, transport, _USER, "wrong-password")
    right = _open(kind, url, transport, _USER, _PASSWORD)
    try:
        with pytest.raises(AuthenticationError):
            await resolve(wrong.maintenance.update_firmware(_IMAGE, confirm=True))
        assert _uploads(transport) == []

        with pytest.raises(ApiError) as caught:
            await resolve(right.maintenance.update_firmware(_IMAGE, confirm=True))
        assert caught.value.status == 501
        assert len(_uploads(transport)) == 1
    finally:
        await _close(wrong)
        await _close(right)


async def test_nothing_of_the_image_or_the_login_is_logged_or_shown(
    clock: _Clock, caplog: pytest.LogCaptureFixture
) -> None:
    # WRITE: uploads an image into a container of its own, which does not take it.
    with caplog.at_level(logging.DEBUG), pytest.raises(ApiError) as caught:
        await resolve(clock.maintenance.update_firmware(_IMAGE, confirm=True))

    for shown in (caplog.text, str(caught.value), repr(caught.value)):
        assert _MARK not in shown
        assert _PASSWORD not in shown
