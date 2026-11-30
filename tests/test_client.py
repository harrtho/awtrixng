"""Tests for the synchronous client."""

import base64
import logging
import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

import awtrixng
from awtrixng import (
    ApiError,
    AwtrixClient,
    AwtrixError,
    ConnectionFailed,
    DeviceBusyError,
    InvalidResponseError,
    NotFoundError,
    RequestTimeout,
    UnavailableError,
)
from awtrixng._requests.base import (
    BasicAuth,
    Operation,
    RawContent,
    parse_ok,
    parse_text,
)

_Handler = Callable[[httpx.Request], httpx.Response]

_PASSWORD = "pass-hunter2"
_BASIC = base64.b64encode(f"admin:{_PASSWORD}".encode()).decode()
_SENT = "sent-hunter3"
_RECEIVED = "received-hunter4"
_SENT_BODY = {"key": _SENT}
_SECRETS = (_PASSWORD, _BASIC, _SENT, _RECEIVED)
_OPERATION = Operation(method="GET", path="/api/v1/device", parse=parse_ok)


def _ok(request: httpx.Request | None = None) -> httpx.Response:
    return httpx.Response(200, json={"ok": True})


def _error(
    status: int, code: str, headers: dict[str, str] | None = None
) -> httpx.Response:
    body = {"error": {"code": code, "message": "reason", "field": "name"}}
    return httpx.Response(status, json=body, headers=headers)


class _Script:
    """A handler that gives one answer after the other and keeps the requests."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if self.answers else _ok()


def _client(
    handler: _Handler = _ok, host: str = "clock.invalid", **options: Any
) -> AwtrixClient:
    client = AwtrixClient(host, transport=httpx.MockTransport(handler), **options)
    # No test waits for real.
    client._sleep = lambda delay: None
    return client


def _failing(
    error: type[httpx.RequestError], calls: list[str], reason: str = "failed"
) -> _Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        raise error(reason, request=request)

    return handler


def _everything_about(error: BaseException) -> str:
    """Return the texts and attributes of an error and of those behind it."""
    texts: list[str] = []
    pending = [error]
    while pending:
        current = pending.pop()
        texts += [str(current), repr(current), repr(vars(current))]
        if isinstance(current, httpx.RequestError):
            # A request holds the credentials and the body.
            with pytest.raises(RuntimeError):
                _ = current.request
        pending += [
            other for other in (current.__cause__, current.__context__) if other
        ]
    return " ".join(texts)


def _send_in_thread(client: AwtrixClient, operation: Operation[None]) -> Future[None]:
    """Send an operation in a thread of its own.

    A request that never ends fails the test, but does not keep it waiting: the
    thread is a daemon, unlike those of an executor.
    """
    result: Future[None] = Future()

    def send() -> None:
        try:
            client._send(operation)
        except AwtrixError as error:
            result.set_exception(error)
        else:
            result.set_result(None)

    threading.Thread(target=send, daemon=True).start()
    return result


def test_client_name_is_exported() -> None:
    assert "AwtrixClient" in awtrixng.__all__


@pytest.mark.parametrize(
    ("host", "port", "url"),
    [
        ("clock.invalid", None, "http://clock.invalid/api/v1/device"),
        ("clock.invalid", 8080, "http://clock.invalid:8080/api/v1/device"),
        ("clock.invalid:8080", None, "http://clock.invalid:8080/api/v1/device"),
        ("http://clock.invalid", None, "http://clock.invalid/api/v1/device"),
        ("192.168.1.20:81", None, "http://192.168.1.20:81/api/v1/device"),
        ("[::1]", None, "http://[::1]/api/v1/device"),
        ("http://[::1]:8080", None, "http://[::1]:8080/api/v1/device"),
    ],
)
def test_request_goes_to_the_host(host: str, port: int | None, url: str) -> None:
    script = _Script()
    with _client(script, host, port=port) as client:
        client._send(_OPERATION)

    assert str(script.requests[0].url) == url


@pytest.mark.parametrize(
    "options",
    [
        {"host": "https://clock.invalid"},
        {"host": "clock.invalid/api"},
        {"host": "clock.invalid:80", "port": 80},
        {"username": "admin"},
        {"password": _PASSWORD},
    ],
)
def test_invalid_arguments_are_rejected(options: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _client(**options)


@pytest.mark.parametrize("password", [_PASSWORD, SecretStr(_PASSWORD)])
def test_credentials_are_sent(password: str | SecretStr) -> None:
    script = _Script()
    with _client(script, username="admin", password=password) as client:
        client._send(_OPERATION)

    assert script.requests[0].headers["Authorization"] == f"Basic {_BASIC}"


def test_no_credentials_are_sent_without_a_login() -> None:
    script = _Script()
    with _client(script) as client:
        client._send(_OPERATION)

    assert "Authorization" not in script.requests[0].headers


@pytest.mark.parametrize("options", [{}, {"username": "admin", "password": "a"}])
def test_operation_can_replace_the_credentials(options: dict[str, Any]) -> None:
    script = _Script()
    operation = Operation(
        method="GET",
        path="/a",
        parse=parse_ok,
        auth=BasicAuth("admin", SecretStr(_PASSWORD)),
    )
    with _client(script, **options) as client:
        client._send(operation)

    assert script.requests[0].headers["Authorization"] == f"Basic {_BASIC}"


def test_request_is_sent_as_described() -> None:
    script = _Script()
    operation = Operation(
        method="PUT",
        path="/api/v1/apps/a%2Fb%3F%23%20%25%2E",
        parse=parse_ok,
        query={"dir": "/ICONS", "name": "a b&c"},
        json_body={"text": "ä", "list": [1, None]},
        headers={"X-Extra": "1"},
    )
    with _client(script) as client:
        client._send(operation)

    request = script.requests[0]
    assert request.method == "PUT"
    path = request.url.raw_path.partition(b"?")[0]
    assert path == b"/api/v1/apps/a%2Fb%3F%23%20%25%2E"
    # Versions of httpx differ in how they encode a space in the query.
    assert dict(request.url.params) == {"dir": "/ICONS", "name": "a b&c"}
    assert request.headers["Content-Type"] == "application/json"
    assert request.headers["X-Extra"] == "1"
    assert request.read() == b'{"text":"\xc3\xa4","list":[1,null]}'


@pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
def test_request_without_a_body(method: str) -> None:
    script = _Script()
    with _client(script) as client:
        client._send(Operation(method=method, path="/a", parse=parse_ok))

    request = script.requests[0]
    assert request.method == method
    assert request.url.raw_path == b"/a"
    assert "Content-Type" not in request.headers
    assert request.read() == b""


@pytest.mark.parametrize(("body", "sent"), [(True, b"true"), (False, b"false")])
def test_bare_boolean_can_be_the_body(body: bool, sent: bytes) -> None:
    script = _Script()
    operation = Operation(method="PUT", path="/a", parse=parse_ok, json_body=body)
    with _client(script) as client:
        client._send(operation)

    assert script.requests[0].read() == sent


def test_raw_body_is_sent_as_it_is() -> None:
    script = _Script()
    content = RawContent("# ä\n".encode(), "text/plain; charset=utf-8")
    operation = Operation(method="PUT", path="/a", parse=parse_ok, content=content)
    with _client(script) as client:
        client._send(operation)

    request = script.requests[0]
    assert request.headers["Content-Type"] == "text/plain; charset=utf-8"
    assert request.read() == "# ä\n".encode()


def test_invalid_body_is_not_sent() -> None:
    script = _Script()
    operation = Operation(
        method="PUT", path="/a", parse=parse_ok, json_body=float("nan")
    )
    with _client(script) as client, pytest.raises(ValueError, match="JSON"):
        client._send(operation)

    assert script.requests == []


@pytest.mark.parametrize(
    ("options", "override", "seconds"),
    [
        ({}, None, 10.0),
        ({"timeout": 1.5}, None, 1.5),
        ({}, 0.5, 0.5),
        ({"timeout": 1.5}, 60.0, 60.0),
    ],
)
def test_request_has_a_timeout(
    options: dict[str, Any], override: float | None, seconds: float
) -> None:
    script = _Script()
    operation = Operation(method="GET", path="/a", parse=parse_ok, timeout=override)
    with _client(script, **options) as client:
        client._send(operation)

    assert script.requests[0].extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), seconds
    )


def test_answer_is_parsed() -> None:
    script = _Script(httpx.Response(200, text="1.3.0"))
    operation = Operation(method="GET", path="/version", parse=parse_text)
    with _client(script) as client:
        assert client._send(operation) == "1.3.0"


def test_error_answer_raises() -> None:
    script = _Script(_error(404, "notFound"))
    with _client(script) as client, pytest.raises(NotFoundError) as caught:
        client._send(_OPERATION)

    assert (caught.value.code, caught.value.message, caught.value.field) == (
        "notFound",
        "reason",
        "name",
    )
    assert len(script.requests) == 1


def test_unreadable_answer_raises() -> None:
    script = _Script(httpx.Response(200, text="<html></html>"))
    with _client(script) as client, pytest.raises(InvalidResponseError):
        client._send(_OPERATION)


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("location", ["http://other.invalid/", "/other"])
def test_redirect_is_not_followed(status: int, location: str) -> None:
    script = _Script(httpx.Response(status, headers={"Location": location}))
    client = _client(script, username="admin", password=_PASSWORD)
    with client, pytest.raises(ApiError) as caught:
        client._send(_OPERATION)

    assert caught.value.status == status
    assert len(script.requests) == 1


def test_environment_is_not_trusted(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(variable, "http://proxy.invalid:3128")

    with AwtrixClient("clock.invalid") as client:
        assert client._http.trust_env is False
        # httpx mounts a transport for each proxy it uses.
        assert client._http._mounts == {}


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
def test_busy_clock_is_asked_again(method: str) -> None:
    script = _Script(_error(503, "serviceBusy", {"Retry-After": "5"}))
    sleeps: list[float] = []
    operation = Operation(
        method=method, path="/a", parse=parse_ok, json_body=_SENT_BODY
    )
    with _client(script) as client:
        client._sleep = sleeps.append
        client._send(operation)

    assert sleeps == [5.0]
    assert [request.method for request in script.requests] == [method, method]
    assert script.requests[0].read() == script.requests[1].read()
    assert script.requests[0].headers == script.requests[1].headers


def test_waiting_time_follows_each_answer() -> None:
    script = _Script(
        _error(503, "serviceBusy"),
        _error(503, "serviceBusy", {"retry-after": "120"}),
        _error(503, "serviceBusy", {"Retry-After": "1"}),
    )
    sleeps: list[float] = []
    with _client(script) as client:
        client._sleep = sleeps.append
        client._send(_OPERATION)

    assert sleeps == [2.0, 30.0, 1.0]
    assert len(script.requests) == 4


@pytest.mark.parametrize(
    ("options", "attempts"),
    [({}, 4), ({"max_retries": 0}, 1), ({"max_retries": 1}, 2)],
)
def test_clock_that_stays_busy_raises(options: dict[str, Any], attempts: int) -> None:
    script = _Script(*(_error(503, "serviceBusy") for _ in range(10)))
    sleeps: list[float] = []
    with _client(script, **options) as client:
        client._sleep = sleeps.append
        with pytest.raises(DeviceBusyError):
            client._send(_OPERATION)

    assert len(script.requests) == attempts
    assert len(sleeps) == attempts - 1


def test_every_request_has_its_own_retries() -> None:
    script = _Script(*(_error(503, "serviceBusy") for _ in range(2)))
    with _client(script, max_retries=1) as client:
        with pytest.raises(DeviceBusyError):
            client._send(_OPERATION)
        script.answers = [_error(503, "serviceBusy")]
        client._send(_OPERATION)

    assert len(script.requests) == 4


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (503, "unavailable", UnavailableError),
        (500, "internalError", ApiError),
        (507, "insufficientStorage", ApiError),
        (409, "updateBusy", ApiError),
    ],
)
def test_other_errors_are_not_retried(
    status: int, code: str, expected: type[ApiError]
) -> None:
    script = _Script(_error(status, code, {"Retry-After": "1"}))
    with _client(script) as client, pytest.raises(expected):
        client._send(_OPERATION)

    assert len(script.requests) == 1


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ConnectTimeout, RequestTimeout),
        (httpx.ReadTimeout, RequestTimeout),
        (httpx.WriteTimeout, RequestTimeout),
        (httpx.ConnectError, ConnectionFailed),
        (httpx.ReadError, ConnectionFailed),
        (httpx.RemoteProtocolError, ConnectionFailed),
        (httpx.DecodingError, InvalidResponseError),
    ],
)
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_failed_request_raises_and_is_not_retried(
    error: type[httpx.RequestError],
    expected: type[Exception],
    method: str,
) -> None:
    calls: list[str] = []
    operation = Operation(method=method, path="/a", parse=parse_ok)
    with _client(_failing(error, calls)) as client, pytest.raises(expected) as caught:
        client._send(operation)

    assert calls == ["/a"]
    assert type(caught.value.__cause__) is error
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "answer",
    [
        _failing(httpx.ConnectError, []),
        _failing(httpx.ReadTimeout, []),
        # The text of such an error quotes what was received.
        _failing(httpx.RemoteProtocolError, [], f"illegal line: {_RECEIVED}"),
        lambda request: httpx.Response(200, text=_RECEIVED),
        lambda request: httpx.Response(200, json={"ok": _RECEIVED}),
        lambda request: httpx.Response(401, text=_RECEIVED),
        lambda request: httpx.Response(500, json={"echo": _RECEIVED}),
    ],
)
def test_errors_do_not_hold_secrets_or_bodies(answer: _Handler) -> None:
    operation = Operation(method="PUT", path="/a", parse=parse_ok, json_body=_SENT_BODY)
    client = _client(answer, username="admin", password=_PASSWORD)
    with client, pytest.raises(AwtrixError) as caught:
        client._send(operation)

    about = _everything_about(caught.value)
    for secret in _SECRETS:
        assert secret not in about


def test_only_method_path_and_status_are_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    script = _Script(_error(503, "serviceBusy"), httpx.Response(200, text=_RECEIVED))
    operation = Operation(
        method="PUT",
        path="/a",
        parse=parse_text,
        query={"key": _SENT},
        json_body=_SENT_BODY,
        headers={"X-Key": _SENT},
    )
    with _client(script, username="admin", password=_PASSWORD) as client:
        client._send(operation)

    own = [record for record in caplog.records if record.name == "awtrixng"]
    assert [record.getMessage() for record in own] == [
        "PUT /a answered 503",
        "PUT /a answered 200",
    ]
    assert {record.levelno for record in own} == {logging.DEBUG}
    # httpx logs the URL, with the query, but no headers or bodies.
    for secret in (_PASSWORD, _BASIC, _RECEIVED):
        assert secret not in caplog.text
    assert all(_SENT not in record.getMessage() for record in own)


def test_client_does_not_show_the_password() -> None:
    with _client(username="admin", password=_PASSWORD) as client:
        shown = repr(client) + str(client) + repr(vars(client))
        shown += repr(client._config)

    assert _PASSWORD not in shown
    assert _BASIC not in shown


def test_client_can_be_used_after_a_failure() -> None:
    answers = [httpx.ConnectError("refused"), None]

    def handler(request: httpx.Request) -> httpx.Response:
        error = answers.pop(0)
        if error is not None:
            raise error
        return _ok()

    with _client(handler) as client:
        with pytest.raises(ConnectionFailed):
            client._send(_OPERATION)
        client._send(_OPERATION)


def test_leaving_the_context_closes_the_client() -> None:
    with _client() as client:
        assert not client._http.is_closed

    assert client._http.is_closed


def test_context_closes_the_client_after_an_error() -> None:
    client = _client()

    with pytest.raises(KeyError), client:
        raise KeyError

    assert client._http.is_closed


def test_client_can_be_closed_more_than_once() -> None:
    client = _client()

    client.close()
    client.close()

    assert client._http.is_closed


def test_closed_client_sends_nothing() -> None:
    script = _Script()
    client = _client(script)
    client.close()

    with pytest.raises(RuntimeError, match="closed"):
        client._send(_OPERATION)

    assert script.requests == []


def test_only_one_request_is_in_flight() -> None:
    first_arrived = threading.Event()
    second_arrived = threading.Event()
    release = threading.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/first":
            first_arrived.set()
            release.wait(5)
        else:
            second_arrived.set()
        return _ok()

    first = Operation(method="GET", path="/first", parse=parse_ok)
    second = Operation(method="GET", path="/second", parse=parse_ok)
    with _client(handler) as client:
        first_result = _send_in_thread(client, first)
        assert first_arrived.wait(5)
        second_result = _send_in_thread(client, second)
        # The second request has to wait for the first one.
        arrived_early = second_arrived.wait(0.2)
        release.set()
        first_result.result(5)
        second_result.result(5)

    assert not arrived_early
    assert second_arrived.is_set()


def test_failed_request_lets_the_next_thread_send() -> None:
    calls: list[str] = []
    with _client(_failing(httpx.ConnectError, calls)) as client:
        results = [_send_in_thread(client, _OPERATION) for _ in range(2)]
        errors = [result.exception(5) for result in results]

    assert [type(error) for error in errors] == [ConnectionFailed] * 2
    assert len(calls) == 2


def test_other_requests_are_sent_while_waiting_to_retry() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if paths == ["/busy"]:
            return _error(503, "serviceBusy")
        return _ok()

    busy = Operation(method="GET", path="/busy", parse=parse_ok)
    other = Operation(method="GET", path="/other", parse=parse_ok)
    with _client(handler) as client:

        def sleep(delay: float) -> None:
            _send_in_thread(client, other).result(5)

        client._sleep = sleep
        _send_in_thread(client, busy).result(10)

    assert paths == ["/busy", "/other", "/busy"]


def test_unavailable_answer_without_error_object_is_not_retried() -> None:
    script = _Script(httpx.Response(503, text="Service Unavailable"))
    with _client(script) as client, pytest.raises(UnavailableError):
        client._send(_OPERATION)

    assert len(script.requests) == 1
