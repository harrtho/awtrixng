"""Tests for ``maintenance.update_firmware`` on both clients."""

import asyncio
import errno
import inspect
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AsyncMaintenanceResource,
    AuthenticationError,
    AwtrixClient,
    BadRequestError,
    ConfirmationRequiredError,
    ConflictError,
    ConnectionFailed,
    DeviceBusyError,
    FirmwareUpdateError,
    FirmwareUpdateResult,
    ForbiddenError,
    InvalidResponseError,
    MaintenanceResource,
    PayloadTooLargeError,
    RequestTimeout,
)
from awtrixng._resources.maintenance import FirmwareSource
from awtrixng.exceptions import ApiError
from awtrixng.models.capabilities import Capabilities
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, Handler, error_answer, resolve
from tests.windows_folders import open_folders_as_on_windows

_PATH = "/update"
_DEVICE = "/api/v1/device"
_CAPABILITIES = "/api/v1/capabilities"
_NAME = "firmware-awtrix-ng.bin"
_LOGIN = {"username": "admin", "password": "pass-word"}
# A text that is no real value, and that no other value of a test holds.
_MARK = "FIRMWARETEST-8842-rj"
_IMAGE = b"\x7fIMG" + _MARK.encode() + b"\x00\x01"
_LIMIT = 8 * 1024 * 1024


def _body(
    version: str = "1.2.0",
    uptime: int | None = 500,
    update: dict[str, str] | None = None,
    update_image: str | None = _NAME,
) -> dict[str, Any]:
    body: dict[str, Any] = {"version": version, "uid": "u"}
    if uptime is not None:
        body["uptimeSeconds"] = uptime
    if update is not None:
        body["update"] = update
    if update_image is not None:
        body["updateImage"] = update_image
    return body


def _state(**changes: Any) -> Handler:
    """Return a handler that answers a state of the clock."""
    return lambda request: httpx.Response(200, json=_body(**changes))


def _accepted(request: httpx.Request | None = None) -> httpx.Response:
    return httpx.Response(200, json={"ok": True})


def _applying(request: httpx.Request | None = None) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "applying": True})


def _raise(error: type[httpx.RequestError], text: str = "x") -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error(text, request=request)

    return handler


_refused = _raise(httpx.ConnectError, "refused")
_connect_late = _raise(httpx.ConnectTimeout, "late")
_no_connection = _raise(httpx.PoolTimeout, "busy")
_late = _raise(httpx.ReadTimeout, "late")
_dropped = _raise(httpx.RemoteProtocolError, "closed")
_cut = _raise(httpx.ReadError, "cut")
_broken = _raise(httpx.WriteError, "broken")


def _answer(status: int, code: str) -> Handler:
    return lambda request: error_answer(status, code)


def _garbage(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=b"<html>")


def _busy(request: httpx.Request) -> httpx.Response:
    return error_answer(503, "serviceBusy")


class _Device:
    """A clock that is scripted by what it answers to each kind of request.

    ``before`` answers the first read of the state. After the upload, ``polls``
    answer in turn, and the last one answers all later reads. ``upload`` answers
    the POST. Every request is kept.
    """

    def __init__(
        self,
        *,
        before: Handler | None = None,
        upload: Handler = _accepted,
        polls: tuple[Handler, ...] = (),
        capabilities: dict[str, Any] = ESP32_CAPABILITIES,
        capabilities_answer: Handler | None = None,
    ) -> None:
        self.before = before or _state()
        self.upload = upload
        self.polls = list(polls) or [_state(version="1.3.0", uptime=4)]
        self.capabilities = capabilities
        self.capabilities_answer = capabilities_answer
        self.requests: list[httpx.Request] = []
        self.uploaded = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == _CAPABILITIES:
            if self.capabilities_answer is not None:
                return self.capabilities_answer(request)
            return httpx.Response(200, json=self.capabilities)
        if path == _PATH:
            self.uploaded = True
            return self.upload(request)
        assert path == _DEVICE, path
        if not self.uploaded:
            return self.before(request)
        step = self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]
        return step(request)

    def again(self) -> None:
        """Make the clock answer the next read of the state as before the upload."""
        self.uploaded = False

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]

    @property
    def uploads(self) -> list[httpx.Request]:
        return [request for request in self.requests if request.url.path == _PATH]

    @property
    def polled(self) -> int:
        """Return how many times the state was read after the upload."""
        index = self.paths.index(_PATH)
        return self.paths[index + 1 :].count(_DEVICE)


async def _update(
    clock: Driver, image: Any = _IMAGE, **options: Any
) -> FirmwareUpdateResult:
    options.setdefault("confirm", True)
    return await resolve(clock.client.maintenance.update_firmware(image, **options))


def _boundary(request: httpx.Request) -> str:
    content_type = request.headers["Content-Type"]
    assert content_type.startswith("multipart/form-data; boundary=")
    return content_type.partition("boundary=")[2]


def _multipart(boundary: str, name: str, data: bytes) -> bytes:
    return (
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="firmware"; filename="{name}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
        + data
        + f"\r\n--{boundary}--\r\n".encode()
    )


# The request.


async def test_an_update_sends_exactly_this_upload(connect: Connect) -> None:
    device = _Device()
    clock = connect(device, **_LOGIN)

    await _update(clock)

    (request,) = device.uploads
    assert request.method == "POST"
    assert request.url.raw_path == b"/update"
    assert request.read() == _multipart(_boundary(request), _NAME, _IMAGE)
    assert request.headers["Authorization"].startswith("Basic ")


async def test_the_state_is_read_before_and_after_the_upload(
    connect: Connect,
) -> None:
    device = _Device()
    clock = connect(device)

    await _update(clock)

    assert device.paths == [_DEVICE, _PATH, _DEVICE]


async def test_the_result_holds_both_versions(connect: Connect) -> None:
    clock = connect(_Device())

    result = await _update(clock)

    assert result == FirmwareUpdateResult(previous_version="1.2.0", version="1.3.0")


async def test_the_upload_has_the_timeout_of_an_upload_and_the_reads_that_of_the_client(
    connect: Connect,
) -> None:
    device = _Device()
    clock = connect(device, timeout=3.0, upload_timeout=77.0)

    await _update(clock)

    def read_timeout(request: httpx.Request) -> float:
        return float(request.extensions["timeout"]["read"])

    before, upload, poll = device.requests
    assert read_timeout(before) == 3.0
    assert read_timeout(upload) == 77.0
    assert read_timeout(poll) == 3.0


@pytest.mark.parametrize(
    ("client_timeout", "expected"), [(30.0, 5.0), (2.0, 2.0), (5.0, 5.0)]
)
async def test_a_poll_takes_at_most_five_seconds(
    connect: Connect, client_timeout: float, expected: float
) -> None:
    device = _Device()
    clock = connect(device, timeout=client_timeout)

    await _update(clock)

    assert device.requests[-1].extensions["timeout"]["read"] == expected


async def test_a_poll_takes_no_more_than_the_time_left(connect: Connect) -> None:
    device = _Device(polls=(_state(version="1.2.0"), _state(version="1.3.0")))
    clock = connect(device, timeout=30.0)

    await _update(clock, timeout=5.5, interval=2.0)

    reads = [
        request.extensions["timeout"]["read"]
        for request in device.requests
        if request.url.path == _DEVICE
    ]
    # The read before the upload, then two polls with 5.5 and 3.5 seconds left.
    assert reads == [30.0, 5.0, 3.5]


async def test_no_request_for_the_capabilities_is_sent_for_a_small_image(
    connect: Connect,
) -> None:
    device = _Device()
    clock = connect(device)

    await _update(clock)

    assert _CAPABILITIES not in device.paths


# The confirmation.


async def test_an_esp32_that_drops_the_connection_and_comes_back_is_confirmed(
    connect: Connect,
) -> None:
    device = _Device(
        upload=_dropped,
        polls=(
            _refused,
            _late,
            _refused,
            _state(version="1.3.0", uptime=3),
        ),
    )
    clock = connect(device)

    result = await _update(clock, interval=2.0)

    assert result == FirmwareUpdateResult("1.2.0", "1.3.0")
    assert device.polled == 4
    assert clock.sleeps == [2.0, 2.0, 2.0]


async def test_a_tc002_that_applies_and_then_runs_the_new_version_is_confirmed(
    connect: Connect,
) -> None:
    device = _Device(
        before=_state(update={"state": "idle", "release": "1.2.0", "error": ""}),
        upload=_applying,
        polls=(
            _state(update={"state": "applying", "release": "1.3.0", "error": ""}),
            _refused,
            _state(
                version="1.3.0",
                uptime=2,
                update={"state": "boot-pending", "release": "1.3.0", "error": ""},
            ),
        ),
        capabilities=TC002_CAPABILITIES,
    )
    clock = connect(device)

    result = await _update(clock)

    assert result == FirmwareUpdateResult("1.2.0", "1.3.0")
    assert device.polled == 3


async def test_the_first_poll_is_sent_without_a_pause(connect: Connect) -> None:
    clock = connect(_Device())

    await _update(clock, interval=9.0)

    assert clock.sleeps == []


async def test_the_same_version_is_confirmed_by_a_lower_uptime(
    connect: Connect,
) -> None:
    device = _Device(
        before=_state(version="1.2.0", uptime=900),
        polls=(_state(version="1.2.0", uptime=905), _state(version="1.2.0", uptime=6)),
    )
    clock = connect(device)

    result = await _update(clock)

    assert result == FirmwareUpdateResult("1.2.0", "1.2.0")
    assert device.polled == 2


async def test_a_clock_that_changes_nothing_is_not_confirmed(connect: Connect) -> None:
    device = _Device(polls=(_state(version="1.2.0", uptime=900),))
    clock = connect(device)

    with pytest.raises(FirmwareUpdateError) as caught:
        await _update(clock, timeout=5.0, interval=2.0)

    error = caught.value
    assert error.reason == "not_confirmed"
    assert error.previous_version == "1.2.0"
    assert error.version == "1.2.0"
    assert error.__cause__ is None
    # At 0, 2 and 4 seconds, and then nothing is left of the 5 seconds.
    assert device.polled == 3
    assert clock.sleeps == [2.0, 2.0, 1.0]


async def test_a_clock_that_stays_away_is_not_confirmed_and_the_cause_is_kept(
    connect: Connect,
) -> None:
    device = _Device(upload=_dropped, polls=(_refused, _late))
    clock = connect(device)

    with pytest.raises(FirmwareUpdateError) as caught:
        await _update(clock, timeout=4.0, interval=1.0)

    error = caught.value
    assert error.reason == "not_confirmed"
    assert error.version is None
    assert isinstance(error.__cause__, RequestTimeout)
    assert device.polled == 4


async def test_the_deadline_counts_from_the_end_of_the_upload(
    connect: Connect,
) -> None:
    def slow_upload(request: httpx.Request) -> httpx.Response:
        clock.clock.advance(250.0)
        return _accepted()

    device = _Device(upload=slow_upload, polls=(_state(version="1.2.0", uptime=900),))
    clock = connect(device)

    with pytest.raises(FirmwareUpdateError):
        await _update(clock, timeout=10.0, interval=5.0)

    # The upload took 250 seconds, which the 10 seconds do not count.
    assert device.polled == 2
    assert clock.sleeps == [5.0, 5.0]


async def test_a_failed_update_is_raised_with_what_the_clock_says(
    connect: Connect,
) -> None:
    device = _Device(
        upload=_applying,
        polls=(
            _state(update={"state": "applying", "release": "1.3.0", "error": ""}),
            _state(update={"state": "failed", "release": "1.3.0", "error": _MARK}),
        ),
        capabilities=TC002_CAPABILITIES,
    )
    clock = connect(device)

    with pytest.raises(FirmwareUpdateError) as caught:
        await _update(clock)

    error = caught.value
    assert error.reason == "failed"
    assert error.previous_version == "1.2.0"
    assert error.version == "1.2.0"
    assert error.update_error == _MARK
    assert _MARK not in str(error)
    assert _MARK not in repr(error)
    assert device.polled == 2


async def test_a_failed_state_that_was_there_before_is_no_failure(
    connect: Connect,
) -> None:
    stale = {"state": "failed", "release": "1.1.0", "error": "old"}
    device = _Device(
        before=_state(update=stale),
        polls=(
            _state(update=stale),
            _state(update=stale),
            _state(version="1.3.0", uptime=3, update={"state": "confirmed"}),
        ),
    )
    clock = connect(device)

    result = await _update(clock)

    assert result.version == "1.3.0"
    assert device.polled == 3


async def test_a_failed_state_counts_after_the_clock_was_gone(
    connect: Connect,
) -> None:
    stale = {"state": "failed", "release": "1.1.0", "error": "old"}
    device = _Device(
        before=_state(update=stale),
        upload=_dropped,
        polls=(_state(update=stale),),
    )
    clock = connect(device)

    with pytest.raises(FirmwareUpdateError) as caught:
        await _update(clock)

    assert caught.value.reason == "failed"
    assert isinstance(caught.value.__cause__, ConnectionFailed)


async def test_a_failure_wins_over_a_new_version(connect: Connect) -> None:
    device = _Device(
        polls=(_state(version="1.3.0", uptime=3, update={"state": "failed"}),)
    )
    clock = connect(device)

    with pytest.raises(FirmwareUpdateError) as caught:
        await _update(clock)

    assert caught.value.reason == "failed"
    assert caught.value.version == "1.3.0"


@pytest.mark.parametrize(
    "step", [_refused, _late, _busy, _garbage, _answer(503, "other")]
)
async def test_these_errors_while_asking_keep_the_confirmation_going(
    connect: Connect, step: Handler
) -> None:
    device = _Device(polls=(step, _state(version="1.3.0", uptime=3)))
    clock = connect(device)

    result = await _update(clock)

    assert result.version == "1.3.0"
    assert device.polled == 2


@pytest.mark.parametrize(
    ("step", "error"),
    [
        (_answer(401, "unauthorized"), AuthenticationError),
        (_answer(403, "forbiddenOrigin"), ForbiddenError),
        (_answer(500, "internal"), ApiError),
        (_answer(404, "notFound"), ApiError),
    ],
)
async def test_other_errors_while_asking_are_raised_at_once(
    connect: Connect, step: Handler, error: type[Exception]
) -> None:
    device = _Device(polls=(step, _state(version="1.3.0", uptime=3)))
    clock = connect(device)

    with pytest.raises(error):
        await _update(clock)

    assert device.polled == 1
    assert clock.sleeps == []


async def test_a_busy_clock_is_not_asked_again_within_one_attempt(
    connect: Connect,
) -> None:
    device = _Device(polls=(_busy, _state(version="1.3.0", uptime=3)))
    clock = connect(device, max_retries=5)

    await _update(clock, interval=1.0)

    assert device.polled == 2
    assert clock.sleeps == [1.0]


# The upload.


async def test_an_answer_that_does_not_say_ok_raises_and_nothing_is_asked(
    connect: Connect,
) -> None:
    device = _Device(upload=lambda request: httpx.Response(200, json={"ok": False}))
    clock = connect(device)

    with pytest.raises(InvalidResponseError):
        await _update(clock)

    assert device.polled == 0


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "wrongChip", BadRequestError),
        (400, "invalidPackage", BadRequestError),
        (400, "wrongTarget", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbiddenOrigin", ForbiddenError),
        (409, "notNewer", ConflictError),
        (409, "updateBusy", ConflictError),
        (409, "insufficientStorage", ConflictError),
        (413, "payloadTooLarge", PayloadTooLargeError),
        (413, "insufficientMemory", PayloadTooLargeError),
        (500, "internal", ApiError),
        (501, "notSupported", ApiError),
    ],
)
async def test_an_error_of_the_clock_is_raised_as_usual_and_nothing_is_asked(
    connect: Connect, status: int, code: str, error: type[ApiError]
) -> None:
    device = _Device(upload=_answer(status, code))
    clock = connect(device)

    with pytest.raises(error) as caught:
        await _update(clock)

    assert type(caught.value) is error
    assert caught.value.status == status
    assert caught.value.code == code
    assert device.paths == [_DEVICE, _PATH]


async def test_a_busy_clock_is_not_asked_again_with_the_upload(
    connect: Connect,
) -> None:
    device = _Device(upload=_busy)
    clock = connect(device, max_retries=5)

    with pytest.raises(DeviceBusyError):
        await _update(clock)

    assert len(device.uploads) == 1
    assert clock.sleeps == []
    assert device.polled == 0


@pytest.mark.parametrize("outcome", [_late, _dropped, _cut, _broken])
async def test_a_connection_lost_during_the_upload_goes_on_to_the_confirmation(
    connect: Connect, outcome: Handler
) -> None:
    device = _Device(upload=outcome)
    clock = connect(device)

    result = await _update(clock)

    assert result.version == "1.3.0"
    assert len(device.uploads) == 1


@pytest.mark.parametrize("outcome", [_late, _dropped, _cut])
async def test_the_lost_connection_is_the_cause_if_nothing_is_confirmed(
    connect: Connect, outcome: Handler
) -> None:
    device = _Device(upload=outcome, polls=(_state(version="1.2.0", uptime=900),))
    clock = connect(device)

    with pytest.raises(FirmwareUpdateError) as caught:
        await _update(clock, timeout=3.0)

    assert isinstance(caught.value.__cause__, ConnectionFailed | RequestTimeout)
    assert len(device.uploads) == 1


@pytest.mark.parametrize(
    ("outcome", "error"),
    [
        (_refused, ConnectionFailed),
        (_connect_late, RequestTimeout),
        (_no_connection, RequestTimeout),
    ],
)
async def test_a_connection_that_was_never_made_is_raised_and_nothing_is_asked(
    connect: Connect, outcome: Handler, error: type[Exception]
) -> None:
    device = _Device(upload=outcome)
    clock = connect(device)

    with pytest.raises(error):
        await _update(clock)

    assert len(device.uploads) == 1
    assert device.polled == 0
    assert clock.sleeps == []


# The checks before anything is sent.


@pytest.mark.parametrize("options", [{}, {"confirm": False}], ids=["left out", "False"])
async def test_an_update_without_confirmation_sends_nothing(
    connect: Connect, options: dict[str, Any]
) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(ConfirmationRequiredError):
        await _update(clock, confirm=options.get("confirm", False))

    assert device.requests == []


@pytest.mark.parametrize("confirm", [None, 1, "yes", "True", [True], 1.0, object(), {}])
async def test_only_true_confirms(connect: Connect, confirm: object) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(ConfirmationRequiredError):
        await _update(clock, confirm=confirm)

    assert device.requests == []


async def test_the_refusal_names_the_action_and_the_way_out(connect: Connect) -> None:
    clock = connect(_Device(), host="clock.invalid", **_LOGIN)

    with pytest.raises(ConfirmationRequiredError) as caught:
        await _update(clock, confirm=False)

    text = str(caught.value)
    assert "Installing a firmware" in text
    assert "confirm=True" in text
    assert "clock.invalid" not in text
    assert _LOGIN["password"] not in text


async def test_nothing_is_read_without_confirmation(
    connect: Connect, tmp_path: Path
) -> None:
    device = _Device()
    clock = connect(device)

    # The file is missing, the type and the timeout are wrong, but the
    # confirmation comes first.
    with pytest.raises(ConfirmationRequiredError):
        await _update(clock, tmp_path / "missing.bin", confirm=False)
    with pytest.raises(ConfirmationRequiredError):
        await _update(clock, 5, confirm=1, timeout="x")

    assert device.requests == []


async def test_confirm_can_only_be_given_by_keyword(connect: Connect) -> None:
    clock = connect(_Device())
    update: Any = clock.client.maintenance.update_firmware

    with pytest.raises(TypeError):
        await resolve(update(_IMAGE, None, True))
    with pytest.raises(TypeError):
        await resolve(update(_IMAGE, confirm=True, other=1))


@pytest.mark.parametrize("name", ["timeout", "interval"])
@pytest.mark.parametrize(
    ("value", "error"),
    [
        (True, TypeError),
        ("1", TypeError),
        (None, TypeError),
        (0, ValueError),
        (-1, ValueError),
        (float("nan"), ValueError),
        (float("inf"), ValueError),
    ],
)
async def test_an_argument_that_cannot_be_used_sends_nothing(
    connect: Connect, name: str, value: Any, error: type[Exception]
) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(error, match=name):
        await _update(clock, **{name: value})

    assert device.requests == []


@pytest.mark.parametrize("image", [None, 5, 1.5, ["a"], {"a": 1}, object()])
async def test_an_image_of_another_type_is_refused(
    connect: Connect, image: Any
) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(ValueError, match=r"image must be a path or bytes"):
        await _update(clock, image)

    assert device.requests == []


async def test_a_path_like_object_of_bytes_is_refused(connect: Connect) -> None:
    class BytesPath:
        def __fspath__(self) -> bytes:
            return b"a.bin"

    device = _Device()
    clock = connect(device)

    with pytest.raises(ValueError, match=r"image must be a path or bytes"):
        await _update(clock, BytesPath())

    assert device.requests == []


@pytest.mark.parametrize("path", ["", "/", "."])
async def test_a_path_without_a_name_is_refused(connect: Connect, path: str) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(ValueError, match=r"file name"):
        await _update(clock, path)

    assert device.requests == []


@pytest.mark.parametrize(
    "filename", ["", 'a"b', "a\nb", "a\\b", "a\x00b", "\ud800", 5, b"x", ["a"]]
)
async def test_a_name_that_cannot_be_sent_is_refused(
    connect: Connect, filename: Any
) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(ValueError, match=r"file name|filename must be a str"):
        await _update(clock, filename=filename)

    assert device.requests == []


async def test_a_name_that_cannot_be_sent_is_found_before_the_file_is_read(
    connect: Connect, tmp_path: Path
) -> None:
    device = _Device()
    clock = connect(device)

    # The file is missing, but the name decides first.
    with pytest.raises(ValueError, match=r"file name"):
        await _update(clock, tmp_path / 'a"b.bin')

    assert device.requests == []


async def test_a_missing_file_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(FileNotFoundError):
        await _update(clock, tmp_path / _NAME)

    assert device.paths == [_DEVICE]


async def test_a_str_is_a_path_and_never_the_content(connect: Connect) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(FileNotFoundError):
        await _update(clock, "firmware-awtrix-ng.bin")

    assert device.uploads == []


async def test_a_directory_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    (tmp_path / _NAME).mkdir()
    device = _Device()
    clock = connect(device)

    with pytest.raises(IsADirectoryError):
        await _update(clock, tmp_path / _NAME)

    assert device.uploads == []


async def test_a_directory_is_not_sent_as_on_windows(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / _NAME
    folder.mkdir()
    open_folders_as_on_windows(monkeypatch)
    device = _Device()
    clock = connect(device)

    with pytest.raises(IsADirectoryError) as caught:
        await _update(clock, folder)

    assert f"[Errno {errno.EISDIR}]" in str(caught.value)
    assert repr(str(folder)) in str(caught.value)
    assert device.uploads == []


@pytest.mark.parametrize(
    ("before", "error"),
    [
        (_late, RequestTimeout),
        (_refused, ConnectionFailed),
        (_answer(500, "internal"), ApiError),
        (_answer(401, "unauthorized"), AuthenticationError),
        (_garbage, InvalidResponseError),
    ],
)
async def test_the_state_that_cannot_be_read_stops_the_update(
    connect: Connect, before: Handler, error: type[Exception]
) -> None:
    device = _Device(before=before)
    clock = connect(device)

    with pytest.raises(error):
        await _update(clock)

    assert device.uploads == []


# The name.


async def test_a_path_is_sent_under_the_name_of_its_file(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / _NAME).write_bytes(_IMAGE)
    device = _Device()
    clock = connect(device)

    await _update(clock, tmp_path / _NAME)
    device.again()
    await _update(clock, str(tmp_path / _NAME))

    first, second = device.uploads
    assert first.read() == _multipart(_boundary(first), _NAME, _IMAGE)
    assert f'filename="{_NAME}"'.encode() in second.read()


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_bytes_are_sent_under_the_update_image_of_the_clock(
    connect: Connect, kind: Any
) -> None:
    device = _Device(before=_state(update_image="awtrix-ng-tc002.awup"))
    clock = connect(device)

    await _update(clock, kind(_IMAGE))

    (request,) = device.uploads
    assert request.read() == _multipart(
        _boundary(request), "awtrix-ng-tc002.awup", _IMAGE
    )


async def test_bytes_are_sent_under_a_default_name_if_the_clock_names_none(
    connect: Connect,
) -> None:
    for update_image in (None, ""):
        device = _Device(before=_state(update_image=update_image))
        clock = connect(device)

        await _update(clock)

        (request,) = device.uploads
        assert request.read() == _multipart(_boundary(request), "firmware.bin", _IMAGE)


async def test_a_file_name_that_is_not_the_update_image_is_refused(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "other.bin").write_bytes(_IMAGE)
    device = _Device()
    clock = connect(device)

    with pytest.raises(ValueError, match=r"updateImage") as caught:
        await _update(clock, tmp_path / "other.bin")

    assert device.paths == [_DEVICE]
    assert "other.bin" not in str(caught.value)
    assert str(tmp_path) not in str(caught.value)


async def test_an_explicit_name_that_is_not_the_update_image_is_refused(
    connect: Connect,
) -> None:
    device = _Device()
    clock = connect(device)

    with pytest.raises(ValueError, match=r"updateImage") as caught:
        await _update(clock, filename=_MARK + ".bin")

    assert device.paths == [_DEVICE]
    assert _MARK not in str(caught.value)


async def test_an_explicit_name_replaces_the_name_of_the_file(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "download (1).bin").write_bytes(_IMAGE)
    device = _Device()
    clock = connect(device)

    await _update(clock, tmp_path / "download (1).bin", filename=_NAME)

    (request,) = device.uploads
    assert f'filename="{_NAME}"'.encode() in request.read()


async def test_any_name_is_sent_if_the_clock_names_no_update_image(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "anything.bin").write_bytes(_IMAGE)
    device = _Device(before=_state(update_image=None))
    clock = connect(device)

    await _update(clock, tmp_path / "anything.bin")
    device.again()
    await _update(clock, _IMAGE, filename="other.bin")

    first, second = device.uploads
    assert b'filename="anything.bin"' in first.read()
    assert b'filename="other.bin"' in second.read()


# The size.


async def test_an_image_of_more_than_8_mib_is_not_sent_to_a_tc002(
    connect: Connect,
) -> None:
    device = _Device(capabilities=TC002_CAPABILITIES)
    clock = connect(device)

    with pytest.raises(PayloadTooLargeError) as caught:
        await _update(clock, b"\x00" * (_LIMIT + 1))

    assert device.uploads == []
    assert str(_LIMIT + 1) in str(caught.value)
    assert caught.value.status == 413


async def test_an_image_of_exactly_8_mib_is_sent_to_a_tc002(connect: Connect) -> None:
    device = _Device(capabilities=TC002_CAPABILITIES)
    clock = connect(device)

    await _update(clock, b"\x00" * _LIMIT)

    assert len(device.uploads) == 1


async def test_a_large_image_is_sent_to_another_platform(connect: Connect) -> None:
    device = _Device(capabilities=ESP32_CAPABILITIES)
    clock = connect(device)

    await _update(clock, b"\x00" * (_LIMIT + 1))

    assert len(device.uploads) == 1


async def test_a_large_image_is_sent_if_the_capabilities_cannot_be_read(
    connect: Connect,
) -> None:
    for answer in (_answer(500, "internal"), _garbage):
        device = _Device(capabilities_answer=answer)
        clock = connect(device)

        await _update(clock, b"\x00" * (_LIMIT + 1))

        assert len(device.uploads) == 1


async def test_a_large_image_is_not_sent_if_the_capabilities_cannot_be_reached(
    connect: Connect,
) -> None:
    device = _Device(capabilities_answer=_refused)
    clock = connect(device)

    with pytest.raises(ConnectionFailed):
        await _update(clock, b"\x00" * (_LIMIT + 1))

    assert device.uploads == []


async def test_the_size_of_a_memoryview_counts_in_bytes(connect: Connect) -> None:
    device = _Device(capabilities=TC002_CAPABILITIES)
    clock = connect(device)
    # 2 Mi items of 4 bytes are 8 MiB, and one item more is over the limit.
    fits = memoryview(bytearray(_LIMIT)).cast("I")
    over = memoryview(bytearray(_LIMIT + 4)).cast("I")
    assert len(fits) < _LIMIT and len(over) < _LIMIT

    await _update(clock, fits)
    with pytest.raises(PayloadTooLargeError) as caught:
        await _update(clock, over)

    assert str(_LIMIT + 4) in str(caught.value)
    assert len(device.uploads) == 1


async def test_the_size_message_holds_sizes_only(connect: Connect) -> None:
    device = _Device(capabilities=TC002_CAPABILITIES)
    clock = connect(device, **_LOGIN)

    with pytest.raises(PayloadTooLargeError) as caught:
        await _update(clock, b"\x00" * (_LIMIT + 1))

    assert _LOGIN["password"] not in str(caught.value)
    assert "tc002" in str(caught.value)


# The cached capabilities.


class _Restarting(_Device):
    """A clock that is an ESP32 until it has been given an upload, then a TC002."""

    def __init__(self, upload: Handler = _accepted) -> None:
        super().__init__(upload=upload)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == _PATH:
            self.capabilities = TC002_CAPABILITIES
        return super().__call__(request)


@pytest.mark.parametrize(
    "upload",
    [
        _accepted,
        _applying,
        _answer(409, "notNewer"),
        _answer(400, "wrongChip"),
        _answer(500, "internal"),
        _answer(401, "unauthorized"),
        _answer(413, "payloadTooLarge"),
        _busy,
        lambda request: httpx.Response(200, content=b"?"),
        _dropped,
        _late,
        _refused,
    ],
    ids=[
        "200",
        "applying",
        "409",
        "400",
        "500",
        "401",
        "413",
        "503",
        "InvalidResponseError",
        "ConnectionFailed after start",
        "RequestTimeout after start",
        "ConnectionFailed",
    ],
)
async def test_the_capabilities_are_dropped_after_the_upload_was_sent(
    connect: Connect, upload: Handler
) -> None:
    device = _Restarting(upload)
    clock = connect(device)
    first = await resolve(clock.client.device.capabilities())

    try:
        await _update(clock, timeout=2.0)
    except (
        ApiError,
        ConnectionFailed,
        RequestTimeout,
        FirmwareUpdateError,
        InvalidResponseError,
    ):
        pass
    second = await resolve(clock.client.device.capabilities())

    assert first.model_dump() != second.model_dump()
    assert device.paths.count(_CAPABILITIES) == 2


async def test_the_capabilities_are_dropped_again_when_the_confirmation_ends(
    connect: Connect,
) -> None:
    device = _Device()
    clock = connect(device)
    cache = clock.client._capability_cache

    def fill_the_cache(request: httpx.Request) -> httpx.Response:
        # What another call during the confirmation would have left in the cache.
        cache.keeper()(Capabilities.model_validate(ESP32_CAPABILITIES))
        return httpx.Response(200, json=_body(version="1.3.0", uptime=3))

    device.polls = [fill_the_cache]

    await _update(clock)

    assert cache.value is None


async def test_the_capabilities_are_dropped_when_the_confirmation_fails(
    connect: Connect,
) -> None:
    device = _Device(polls=(_state(update={"state": "failed"}),))
    clock = connect(device)
    cache = clock.client._capability_cache
    cache.keeper()(Capabilities.model_validate(ESP32_CAPABILITIES))

    with pytest.raises(FirmwareUpdateError):
        await _update(clock)

    assert cache.value is None


@pytest.mark.parametrize("options", [{"confirm": False}, {"timeout": 0}])
async def test_the_capabilities_are_kept_when_nothing_was_sent(
    connect: Connect, options: dict[str, Any]
) -> None:
    device = _Device()
    clock = connect(device)
    await resolve(clock.client.device.capabilities())

    with pytest.raises((ConfirmationRequiredError, ValueError)):
        await _update(clock, **options)
    await resolve(clock.client.device.capabilities())

    assert device.paths == [_CAPABILITIES]


# Nothing private is shown or logged.


async def test_nothing_of_the_image_or_the_answers_is_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    path = tmp_path / _NAME
    path.write_bytes(_IMAGE)
    device = _Device(
        upload=_dropped,
        polls=(
            _refused,
            _state(
                version="1.3.0", uptime=3, update={"state": "confirmed", "error": _MARK}
            ),
        ),
    )
    clock = connect(device, **_LOGIN)

    with caplog.at_level(logging.DEBUG):
        result = await _update(clock, path)

    for shown in (caplog.text, repr(result), str(result)):
        assert _MARK not in shown
        assert str(tmp_path) not in shown
        assert _LOGIN["password"] not in shown


async def test_nothing_private_is_in_the_errors_or_the_log_of_a_failed_update(
    connect: Connect, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    path = tmp_path / _NAME
    path.write_bytes(_IMAGE)
    device = _Device(
        upload=_dropped,
        polls=(_refused, _state(update={"state": "failed", "error": _MARK})),
    )
    clock = connect(device, **_LOGIN)

    with caplog.at_level(logging.DEBUG), pytest.raises(FirmwareUpdateError) as caught:
        await _update(clock, path)

    error = caught.value
    assert error.update_error == _MARK
    chain = [error, error.__cause__]
    for shown in (caplog.text, *(f"{e!s} {e!r}" for e in chain)):
        assert _MARK not in shown
        assert str(tmp_path) not in shown
        assert _LOGIN["password"] not in shown


async def test_the_errors_of_the_checks_show_no_value(
    connect: Connect, tmp_path: Path
) -> None:
    clock = connect(_Device(), **_LOGIN)
    attempts: list[Callable[[], Any]] = [
        lambda: _update(clock, tmp_path / (_MARK + ".bin")),
        lambda: _update(clock, _IMAGE, filename=_MARK + "\n"),
        lambda: _update(clock, {_MARK: 1}),
        lambda: _update(clock, _IMAGE, filename=_MARK + ".bin"),
        lambda: _update(clock, _IMAGE, timeout=_MARK),
    ]

    for attempt in attempts:
        with pytest.raises((ValueError, TypeError, FileNotFoundError)) as caught:
            await attempt()
        if isinstance(caught.value, FileNotFoundError):
            continue
        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)
        assert str(tmp_path) not in str(caught.value)


async def test_the_error_of_a_failed_upload_shows_no_image_or_password(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    for outcome in (_busy, _answer(500, "x"), _refused):
        clock = connect(_Device(upload=outcome), **_LOGIN)
        with caplog.at_level(logging.DEBUG), pytest.raises(Exception) as caught:
            await _update(clock)
        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)
        assert _LOGIN["password"] not in str(caught.value)
    assert _MARK not in caplog.text
    assert _LOGIN["password"] not in caplog.text


# The asynchronous client.


async def test_the_synchronous_client_reads_without_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / _NAME).write_bytes(_IMAGE)
    called: list[object] = []

    async def to_thread(function: Callable[..., Any], *args: Any) -> Any:
        called.append(function)
        return function(*args)

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    device = _Device()

    with AwtrixClient("clock.invalid", transport=httpx.MockTransport(device)) as client:
        client._sleep = lambda seconds: None
        client.maintenance.update_firmware(tmp_path / _NAME, confirm=True)

    assert called == []
    assert len(device.uploads) == 1


async def test_the_asynchronous_client_reads_a_file_in_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / _NAME
    path.write_bytes(_IMAGE)
    called: list[Callable[..., Any]] = []
    real = asyncio.to_thread

    async def to_thread(function: Callable[..., Any], *args: Any) -> Any:
        called.append(function)
        return await real(function, *args)

    async def no_sleep(seconds: float) -> None:
        pass

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    device = _Device()

    async with AsyncAwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(device)
    ) as client:
        client._sleep = no_sleep
        await client.maintenance.update_firmware(path, confirm=True)
        device.again()
        await client.maintenance.update_firmware(_IMAGE, confirm=True)

    assert [function.__name__ for function in called] == ["read_file"]
    assert len(device.uploads) == 2


async def test_a_cancelled_update_is_not_swallowed_and_the_client_stays_usable() -> (
    None
):
    device = _Device(polls=(_state(version="1.2.0", uptime=900),))
    entered = asyncio.Event()

    async def sleep(seconds: float) -> None:
        entered.set()
        await asyncio.Event().wait()

    async with AsyncAwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(device)
    ) as client:
        client._sleep = sleep
        task = asyncio.create_task(
            client.maintenance.update_firmware(_IMAGE, confirm=True)
        )
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        client._sleep = asyncio.sleep
        state = await client.device.state()

    assert state.version == "1.2.0"
    assert len(device.uploads) == 1


# The resource.


def test_the_update_is_a_method_of_the_resources() -> None:
    assert inspect.iscoroutinefunction(AsyncMaintenanceResource.update_firmware)
    assert not inspect.iscoroutinefunction(MaintenanceResource.update_firmware)


def test_the_signature_has_keyword_only_options_with_their_defaults() -> None:
    parameters = inspect.signature(MaintenanceResource.update_firmware).parameters

    assert list(parameters) == [
        "self",
        "image",
        "filename",
        "confirm",
        "timeout",
        "interval",
    ]
    for name in ("filename", "confirm", "timeout", "interval"):
        assert parameters[name].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["filename"].default is None
    assert parameters["confirm"].default is False
    assert parameters["timeout"].default == 300.0
    assert parameters["interval"].default == 1.0
    assert parameters["image"].default is inspect.Parameter.empty


def test_both_clients_have_the_same_signature() -> None:
    sync = inspect.signature(MaintenanceResource.update_firmware, eval_str=True)
    asynchronous = inspect.signature(
        AsyncMaintenanceResource.update_firmware, eval_str=True
    )

    assert sync == asynchronous
    assert sync.return_annotation is FirmwareUpdateResult
    assert sync.parameters["image"].annotation == FirmwareSource


def test_both_docstrings_say_the_same() -> None:
    assert (
        MaintenanceResource.update_firmware.__doc__
        == AsyncMaintenanceResource.update_firmware.__doc__
    )
