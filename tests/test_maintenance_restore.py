"""Tests for ``maintenance.restore`` on both clients."""

import asyncio
import errno
import inspect
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

import awtrixng
from awtrixng import (
    AsyncAwtrixClient,
    AsyncMaintenanceResource,
    AuthenticationError,
    AwtrixClient,
    BadRequestError,
    ConfirmationRequiredError,
    ConnectionFailed,
    DeviceBusyError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    MaintenanceResource,
    NotPersistedError,
    PayloadTooLargeError,
    RequestTimeout,
    RestoreApplied,
    RestoreRejectedError,
    RestoreResult,
)
from awtrixng._resources.maintenance import RestoreSource
from awtrixng.exceptions import ApiError
from tests.answers import ESP32_CAPABILITIES, TC002_CAPABILITIES
from tests.clients import Connect, Driver, Handler, error_answer, resolve
from tests.hardware.transport import REFUSED_FEATURES, REVERSIBLE_FEATURES
from tests.routes import ROUTES
from tests.windows_folders import open_folders_as_on_windows

_PATH = "/api/v1/restore"
_CAPABILITIES = "/api/v1/capabilities"
_LOGIN = {"username": "admin", "password": "pass-word"}
# A text that is no real value, and that no other value of a test holds.
_MARK = "RESTORETEST-6204-kc"
_ZIP = b"PK\x03\x04" + _MARK.encode() + b"\x00\x01"
_APPLIED = {
    "wifi": 0,
    "system": 1,
    "settings": 1,
    "appLoop": 1,
    "radioStations": 0,
    "icons": 2,
    "iconOrigins": 0,
    "melodies": 0,
    "palettes": 0,
    "mp3": 0,
    "scripts": 0,
    "skipped": 1,
}
_WARNING = f"skipped unknown entry '{_MARK}.bin'"


def _success(request: httpx.Request | None = None) -> httpx.Response:
    return httpx.Response(
        200, json={"ok": True, "applied": _APPLIED, "warnings": [_WARNING]}
    )


def _rejected(request: httpx.Request | None = None) -> httpx.Response:
    return httpx.Response(
        400,
        json={
            "ok": False,
            "error": "truncated archive",
            "applied": _APPLIED,
            "warnings": [_WARNING],
        },
    )


class _Clock:
    """A handler that gives its answers in turn and keeps the requests.

    The last answer is given to all further requests.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers) or [_success()]
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


async def _restore(clock: Driver, backup: Any = _ZIP, **options: Any) -> RestoreResult:
    return await resolve(clock.client.maintenance.restore(backup, **options))


def _boundary(request: httpx.Request) -> str:
    content_type = request.headers["Content-Type"]
    assert content_type.startswith("multipart/form-data; boundary=")
    return content_type.partition("boundary=")[2]


def _multipart(boundary: str, name: str, data: bytes) -> bytes:
    return (
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: application/zip\r\n\r\n"
        ).encode()
        + data
        + f"\r\n--{boundary}--\r\n".encode()
    )


# The request.


async def test_a_restore_sends_exactly_this_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, **_LOGIN)

    await _restore(clock, confirm=True)

    (request,) = handler.requests
    assert request.method == "POST"
    assert request.url.raw_path == _PATH.encode()
    assert request.url.query == b""
    assert request.read() == _multipart(_boundary(request), "backup.zip", _ZIP)
    assert request.headers["Authorization"].startswith("Basic ")


async def test_the_result_is_read(connect: Connect) -> None:
    clock = connect(_Clock())

    result = await _restore(clock, confirm=True)

    assert isinstance(result, RestoreResult)
    assert isinstance(result.applied, RestoreApplied)
    assert result.ok is True
    assert result.error is None
    assert result.applied.icons == 2
    assert result.applied.app_loop == 1
    assert result.applied.skipped == 1
    assert result.warnings == [_WARNING]


async def test_each_confirmed_call_sends_one_request(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _restore(clock, confirm=True)
    await _restore(clock, confirm=True)

    assert len(handler.requests) == 2


async def test_no_request_for_the_capabilities_is_sent_first(
    connect: Connect,
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _restore(clock, confirm=True)

    assert [request.url.path for request in handler.requests] == [_PATH]


async def test_a_restore_has_the_timeout_of_an_upload(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler, timeout=3.0, upload_timeout=77.0)

    await _restore(clock, confirm=True)

    assert handler.requests[0].extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), 77.0
    )


async def test_a_large_backup_has_no_local_limit(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)
    size = 3 * 1024 * 1024

    await _restore(clock, b"\x00" * size, confirm=True)

    (request,) = handler.requests
    assert len(request.read()) > size


# Where the data comes from.


async def test_a_path_is_read_and_named_by_its_name(
    connect: Connect, tmp_path: Path
) -> None:
    (tmp_path / "my backup.zip").write_bytes(_ZIP)
    handler = _Clock()
    clock = connect(handler)

    await _restore(clock, tmp_path / "my backup.zip", confirm=True)
    await _restore(clock, str(tmp_path / "my backup.zip"), confirm=True)

    first, second = handler.requests
    assert first.read() == _multipart(_boundary(first), "my backup.zip", _ZIP)
    assert b'filename="my backup.zip"' in second.read()


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
async def test_bytes_like_data_is_sent_as_backup_zip(
    connect: Connect, kind: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    await _restore(clock, kind(_ZIP), confirm=True)

    (request,) = handler.requests
    assert request.read() == _multipart(_boundary(request), "backup.zip", _ZIP)


async def test_a_file_is_read_completely_when_it_is_restored(
    connect: Connect, tmp_path: Path
) -> None:
    path = tmp_path / "a.zip"
    path.write_bytes(_ZIP)
    handler = _Clock()
    clock = connect(handler)
    await _restore(clock, path, confirm=True)
    path.write_bytes(b"changed afterwards")

    assert _ZIP in handler.requests[0].read()
    # Nothing keeps the file open, so it can be removed at once.
    path.unlink()


async def test_empty_data_is_sent_and_left_to_the_clock(connect: Connect) -> None:
    handler = _Clock(
        httpx.Response(
            400,
            json={"ok": False, "error": "no manifest.json", "applied": {}},
        )
    )
    clock = connect(handler)

    with pytest.raises(RestoreRejectedError) as caught:
        await _restore(clock, b"", confirm=True)

    assert len(handler.requests) == 1
    assert caught.value.result.error == "no manifest.json"


async def test_a_str_is_a_path_and_never_the_content(connect: Connect) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _restore(clock, "PK-content-of-a-zip", confirm=True)

    assert handler.requests == []


async def test_a_missing_file_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(FileNotFoundError):
        await _restore(clock, tmp_path / "missing.zip", confirm=True)

    assert handler.requests == []


async def test_a_directory_is_not_sent(connect: Connect, tmp_path: Path) -> None:
    (tmp_path / "backup.zip").mkdir()
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError):
        await _restore(clock, tmp_path / "backup.zip", confirm=True)

    assert handler.requests == []


async def test_a_directory_is_not_sent_as_on_windows(
    connect: Connect, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "backup.zip"
    folder.mkdir()
    open_folders_as_on_windows(monkeypatch)
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(IsADirectoryError) as caught:
        await _restore(clock, folder, confirm=True)

    assert f"[Errno {errno.EISDIR}]" in str(caught.value)
    assert repr(str(folder)) in str(caught.value)
    assert handler.requests == []


def test_the_synchronous_client_reads_without_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.zip").write_bytes(_ZIP)
    called: list[object] = []

    async def to_thread(function: Callable[..., Any], *args: Any) -> Any:
        called.append(function)
        return function(*args)

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    handler = _Clock()

    with AwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        client.maintenance.restore(tmp_path / "a.zip", confirm=True)

    assert called == []
    assert len(handler.requests) == 1


async def test_the_asynchronous_client_reads_a_file_in_a_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "a.zip"
    path.write_bytes(_ZIP)
    called: list[Callable[..., Any]] = []
    real = asyncio.to_thread

    async def to_thread(function: Callable[..., Any], *args: Any) -> Any:
        called.append(function)
        return await real(function, *args)

    monkeypatch.setattr(asyncio, "to_thread", to_thread)
    handler = _Clock()

    async with AsyncAwtrixClient(
        "clock.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        await client.maintenance.restore(path, confirm=True)
        await client.maintenance.restore(_ZIP, confirm=True)

    # Only the path is read, and the read is that of the file.
    assert [function.__name__ for function in called] == ["read_file"]
    assert len(handler.requests) == 2


# The confirmation.


@pytest.mark.parametrize("options", [{}, {"confirm": False}], ids=["left out", "False"])
async def test_a_restore_without_confirmation_sends_nothing(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ConfirmationRequiredError):
        await _restore(clock, **options)

    assert handler.requests == []


@pytest.mark.parametrize("confirm", [None, 1, "yes", "True", [True], 1.0, object(), {}])
async def test_only_true_confirms(connect: Connect, confirm: object) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ConfirmationRequiredError):
        await _restore(clock, confirm=confirm)

    assert handler.requests == []


async def test_the_refusal_names_the_action_and_the_way_out(
    connect: Connect,
) -> None:
    clock = connect(_Clock(), host="clock.invalid", **_LOGIN)

    with pytest.raises(ConfirmationRequiredError) as caught:
        await _restore(clock)

    text = str(caught.value)
    assert "Restoring a backup" in text
    assert "confirm=True" in text
    assert "clock.invalid" not in text
    assert _LOGIN["password"] not in text


async def test_no_file_is_read_without_confirmation(
    connect: Connect, tmp_path: Path
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The file is missing and the type is wrong, but the confirmation comes first.
    with pytest.raises(ConfirmationRequiredError):
        await _restore(clock, tmp_path / "missing.zip")
    with pytest.raises(ConfirmationRequiredError):
        await _restore(clock, 5, confirm=1)

    assert handler.requests == []


async def test_confirm_can_only_be_given_by_keyword(connect: Connect) -> None:
    clock = connect(_Clock())
    restore: Any = clock.client.maintenance.restore

    with pytest.raises(TypeError):
        await resolve(restore(_ZIP, True))
    with pytest.raises(TypeError):
        await resolve(restore(_ZIP, confirm=True, other=1))


# What is refused before anything is sent.


@pytest.mark.parametrize("backup", [None, 5, 1.5, ["a"], {"a": 1}, object()])
async def test_a_backup_of_another_type_is_refused(
    connect: Connect, backup: Any
) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"backup must be a path or bytes"):
        await _restore(clock, backup, confirm=True)

    assert handler.requests == []


async def test_a_path_like_object_of_bytes_is_refused(connect: Connect) -> None:
    class BytesPath:
        def __fspath__(self) -> bytes:
            return b"a.zip"

    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"backup must be a path or bytes"):
        await _restore(clock, BytesPath(), confirm=True)

    assert handler.requests == []


@pytest.mark.parametrize("path", ["", "/", "."])
async def test_a_path_without_a_name_is_refused(connect: Connect, path: str) -> None:
    handler = _Clock()
    clock = connect(handler)

    with pytest.raises(ValueError, match=r"file part"):
        await _restore(clock, path, confirm=True)

    assert handler.requests == []


async def test_a_name_that_cannot_be_sent_is_found_before_the_file_is_read(
    connect: Connect, tmp_path: Path
) -> None:
    handler = _Clock()
    clock = connect(handler)

    # The file is missing, but the name decides first.
    with pytest.raises(ValueError, match=r"file part"):
        await _restore(clock, tmp_path / 'a"b.zip', confirm=True)

    assert handler.requests == []


async def test_no_refusal_shows_a_value(connect: Connect, tmp_path: Path) -> None:
    clock = connect(_Clock())
    attempts: list[Callable[[], Any]] = [
        lambda: _restore(clock, _MARK + "\n", confirm=True),
        lambda: _restore(clock, tmp_path / ('"' + _MARK), confirm=True),
        lambda: _restore(clock, {_MARK: 1}, confirm=True),
        lambda: _restore(clock, [_MARK], confirm=True),
    ]

    for attempt in attempts:
        with pytest.raises(ValueError, match=r".") as caught:
            await attempt()
        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)


# What the clock answers.


@pytest.mark.parametrize(
    "content",
    [b"", b"?", b"[]", b'{"applied":{}}', b'{"ok":false}', b'{"ok":1}'],
)
async def test_an_answer_that_is_not_a_success_is_not_valid(
    connect: Connect, content: bytes
) -> None:
    clock = connect(_Clock(httpx.Response(200, content=content)))

    with pytest.raises(InvalidResponseError):
        await _restore(clock, confirm=True)


async def test_a_rejected_backup_raises_with_the_result(connect: Connect) -> None:
    clock = connect(_Clock(_rejected()))

    with pytest.raises(RestoreRejectedError) as caught:
        await _restore(clock, confirm=True)

    error = caught.value
    assert isinstance(error, BadRequestError)
    assert error.status == 400
    assert error.message == "truncated archive"
    assert error.result.ok is False
    assert error.result.applied.settings == 1
    assert error.result.applied.icons == 2
    assert error.result.warnings == [_WARNING]


async def test_another_bad_request_stays_a_bad_request(connect: Connect) -> None:
    clock = connect(
        _Clock(error_answer(400, "badRequest")),
    )

    with pytest.raises(BadRequestError) as caught:
        await _restore(clock, confirm=True)

    assert type(caught.value) is BadRequestError
    assert caught.value.code == "badRequest"


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (lambda: error_answer(401, "unauthorized"), AuthenticationError),
        (lambda: error_answer(403, "forbiddenOrigin"), ForbiddenError),
        (lambda: error_answer(413, "payloadTooLarge"), PayloadTooLargeError),
        (lambda: error_answer(404, "notFound"), ApiError),
        (lambda: error_answer(405, "methodNotAllowed"), ApiError),
        (lambda: error_answer(500, "internal"), ApiError),
        (lambda: error_answer(507, "insufficientStorage"), InsufficientStorageError),
        (
            lambda: httpx.Response(
                507,
                json={
                    "error": {
                        "code": "insufficientStorage",
                        "message": "restored, not saved yet",
                    }
                },
            ),
            NotPersistedError,
        ),
    ],
)
async def test_an_error_answer_is_mapped_as_usual(
    connect: Connect, answer: Callable[[], httpx.Response], error: type[ApiError]
) -> None:
    response = answer()
    clock = connect(_Clock(response))

    with pytest.raises(error) as caught:
        await _restore(clock, confirm=True)

    assert not isinstance(caught.value, RestoreRejectedError)
    assert caught.value.status == response.status_code


async def test_a_busy_clock_is_asked_again_with_the_same_bytes(
    connect: Connect,
) -> None:
    handler = _Clock(error_answer(503, "serviceBusy", {"Retry-After": "1"}), _success())
    clock = connect(handler)

    result = await _restore(clock, confirm=True)

    first, second = handler.requests
    assert result.ok is True
    assert first.read() == second.read()
    assert len(clock.sleeps) == 1


async def test_a_busy_clock_is_given_up_on(connect: Connect) -> None:
    clock = connect(_Clock(error_answer(503, "serviceBusy")))

    with pytest.raises(DeviceBusyError):
        await _restore(clock, confirm=True)


def _time_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("late", request=request)


def _disconnect(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError("closed", request=request)


def _read_error(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadError("cut", request=request)


def _refuse_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


@pytest.mark.parametrize(
    ("outcome", "error"),
    [
        (_time_out, RequestTimeout),
        (_disconnect, ConnectionFailed),
        (_read_error, ConnectionFailed),
        (_refuse_connection, ConnectionFailed),
    ],
)
async def test_a_lost_connection_raises_and_is_not_retried(
    connect: Connect, outcome: Handler, error: type[Exception]
) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return outcome(request)

    clock = connect(handler)

    with pytest.raises(error):
        await _restore(clock, confirm=True)

    assert paths == [_PATH]
    assert clock.sleeps == []


# The cached capabilities.


class _Restarting:
    """A clock that is an ESP32 until it has been restored, and then a TC002.

    ``outcome`` gives its answer to the restore.
    """

    def __init__(self, outcome: Handler = _success) -> None:
        self.outcome = outcome
        self.capabilities = ESP32_CAPABILITIES
        self.paths: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path == _PATH:
            self.capabilities = TC002_CAPABILITIES
            return self.outcome(request)
        return httpx.Response(200, json=self.capabilities)


@pytest.mark.parametrize(
    "outcome",
    [
        _success,
        _rejected,
        lambda request: error_answer(500, "internal"),
        lambda request: error_answer(401, "unauthorized"),
        lambda request: error_answer(413, "payloadTooLarge"),
        lambda request: httpx.Response(
            507, json={"error": {"code": "x", "message": "restored, not saved yet"}}
        ),
        lambda request: httpx.Response(200, content=b"?"),
        lambda request: error_answer(503, "serviceBusy"),
        _disconnect,
        _time_out,
    ],
    ids=[
        "200",
        "rejected",
        "500",
        "401",
        "413",
        "not persisted",
        "InvalidResponseError",
        "503 after retries",
        "ConnectionFailed",
        "RequestTimeout",
    ],
)
async def test_the_capabilities_are_dropped_after_the_request_was_sent(
    connect: Connect, outcome: Handler
) -> None:
    handler = _Restarting(outcome)
    clock = connect(handler)
    first = await resolve(clock.client.device.capabilities())

    try:
        await _restore(clock, confirm=True)
    except (ApiError, InvalidResponseError, ConnectionFailed, RequestTimeout):
        pass
    second = await resolve(clock.client.device.capabilities())

    assert first.model_dump() != second.model_dump()
    # A busy clock is asked again, so there can be more than one restore.
    assert handler.paths[0] == handler.paths[-1] == _CAPABILITIES
    assert set(handler.paths[1:-1]) == {_PATH}


@pytest.mark.parametrize("options", [{}, {"confirm": False}, {"confirm": 1}])
async def test_the_capabilities_are_kept_when_nothing_was_sent(
    connect: Connect, options: dict[str, Any]
) -> None:
    handler = _Restarting()
    clock = connect(handler)
    await resolve(clock.client.device.capabilities())

    with pytest.raises(ConfirmationRequiredError):
        await _restore(clock, **options)
    with pytest.raises(FileNotFoundError):
        await _restore(clock, "missing.zip", confirm=True)
    with pytest.raises(ValueError, match=r"backup"):
        await _restore(clock, 5, confirm=True)
    await resolve(clock.client.device.capabilities())

    assert handler.paths == [_CAPABILITIES]


# Nothing private is shown or logged.


async def test_nothing_of_the_backup_or_the_answer_is_logged(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(), **_LOGIN)

    with caplog.at_level(logging.DEBUG):
        result = await _restore(clock, confirm=True)
        with pytest.raises(ConfirmationRequiredError):
            await _restore(clock)

    for shown in (caplog.text, repr(result), str(result), repr(result.applied)):
        assert _MARK not in shown
        assert _LOGIN["password"] not in shown


async def test_nothing_of_a_rejection_is_logged_or_shown(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    clock = connect(_Clock(_rejected()), **_LOGIN)

    with caplog.at_level(logging.DEBUG), pytest.raises(RestoreRejectedError) as caught:
        await _restore(clock, confirm=True)

    error = caught.value
    for shown in (
        caplog.text,
        str(error),
        repr(error),
        repr(error.result),
        str(error.args),
    ):
        assert _MARK not in shown
        assert _LOGIN["password"] not in shown


async def test_the_failed_requests_show_no_backup_or_password(
    connect: Connect, caplog: pytest.LogCaptureFixture
) -> None:
    for outcome in (_time_out, _disconnect, lambda r: error_answer(500, "x")):
        clock = connect(outcome, **_LOGIN)
        with caplog.at_level(logging.DEBUG), pytest.raises(Exception) as caught:
            await _restore(clock, confirm=True)
        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)
        assert _LOGIN["password"] not in str(caught.value)
    assert _MARK not in caplog.text
    assert _LOGIN["password"] not in caplog.text


# The resource.


@pytest.mark.parametrize(
    "name", ["RestoreResult", "RestoreApplied", "RestoreRejectedError"]
)
def test_the_new_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__
    assert hasattr(awtrixng, name)


def test_the_result_models_are_those_of_the_models_module() -> None:
    assert awtrixng.RestoreResult.__module__ == "awtrixng.models.restore"
    assert awtrixng.RestoreApplied.__module__ == "awtrixng.models.restore"


def test_the_restore_is_a_method_of_the_resources() -> None:
    assert inspect.iscoroutinefunction(AsyncMaintenanceResource.restore)
    assert not inspect.iscoroutinefunction(MaintenanceResource.restore)


def test_the_signature_has_a_keyword_only_confirm_that_defaults_to_false() -> None:
    parameters = inspect.signature(MaintenanceResource.restore).parameters

    assert list(parameters) == ["self", "backup", "confirm"]
    assert parameters["confirm"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["confirm"].default is False
    assert parameters["backup"].default is inspect.Parameter.empty


def test_both_clients_have_the_same_signature() -> None:
    sync = inspect.signature(MaintenanceResource.restore, eval_str=True)
    asynchronous = inspect.signature(AsyncMaintenanceResource.restore, eval_str=True)

    assert sync == asynchronous
    assert sync.return_annotation is RestoreResult
    assert sync.parameters["backup"].annotation == RestoreSource


def test_both_docstrings_say_the_same() -> None:
    assert (
        MaintenanceResource.restore.__doc__ == AsyncMaintenanceResource.restore.__doc__
    )


def test_the_route_is_listed_as_refused_for_the_hardware_tests() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F69"]

    assert (route.method, route.path) == ("POST", _PATH)
    assert "F69" in REFUSED_FEATURES
    assert "F69" not in REVERSIBLE_FEATURES
