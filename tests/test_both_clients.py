"""Tests that both clients pass."""

import base64
import logging
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

import awtrixng
from awtrixng import (
    ApiError,
    AsyncAwtrixClient,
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
from tests.clients import Connect, Handler, error_answer, ok_answer

_PASSWORD = "pass-hunter2"
_BASIC = base64.b64encode(f"admin:{_PASSWORD}".encode()).decode()
_SENT = "sent-hunter3"
_RECEIVED = "received-hunter4"
_SENT_BODY = {"key": _SENT}
_SECRETS = (_PASSWORD, _BASIC, _SENT, _RECEIVED)
_OPERATION = Operation(method="GET", path="/api/v1/device", parse=parse_ok)


class _Script:
    """A handler that gives one answer after the other and keeps the requests."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0) if self.answers else ok_answer()


def _failing(
    error: type[httpx.RequestError], calls: list[str], reason: str = "failed"
) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        raise error(reason, request=request)

    return handler


class _OwnError(httpx.ConnectError):
    """An error of a transport that cannot be created from a text alone."""

    def __init__(self, *, request: httpx.Request) -> None:
        super().__init__("refused", request=request)


def _raise_own_error(request: httpx.Request) -> httpx.Response:
    raise _OwnError(request=request)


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


@pytest.mark.parametrize("name", ["AwtrixClient", "AsyncAwtrixClient"])
def test_client_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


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
async def test_request_goes_to_the_host(
    connect: Connect, host: str, port: int | None, url: str
) -> None:
    script = _Script()
    clock = connect(script, host, port=port)
    await clock.send(_OPERATION)

    assert str(script.requests[0].url) == url


@pytest.mark.parametrize(
    "options",
    [
        {"host": "https://clock.invalid"},
        {"host": "clock.invalid/api"},
        {"host": "clock.invalid:80", "port": 80},
        {"host": "a..b"},
        {"username": "admin"},
        {"password": _PASSWORD},
        {"username": "ad:min", "password": _PASSWORD},
        {"timeout": 0},
        {"upload_timeout": float("inf")},
        {"max_retries": -1},
    ],
)
async def test_invalid_arguments_are_rejected(
    connect: Connect, options: dict[str, Any]
) -> None:
    with pytest.raises(ValueError):
        connect(**options)


@pytest.mark.parametrize(
    "options",
    [
        {"port": "80"},
        {"timeout": None},
        {"upload_timeout": "1"},
        {"max_retries": 1.5},
        {"username": 1, "password": _PASSWORD},
        {"username": "admin", "password": b"a"},
    ],
)
async def test_arguments_of_a_wrong_type_are_rejected(
    connect: Connect, options: dict[str, Any]
) -> None:
    with pytest.raises(TypeError):
        connect(**options)


@pytest.mark.parametrize("password", [_PASSWORD, SecretStr(_PASSWORD)])
async def test_credentials_are_sent(
    connect: Connect, password: str | SecretStr
) -> None:
    script = _Script()
    clock = connect(script, username="admin", password=password)
    await clock.send(_OPERATION)

    assert script.requests[0].headers["Authorization"] == f"Basic {_BASIC}"


async def test_credentials_are_sent_again_after_a_busy_answer(
    connect: Connect,
) -> None:
    script = _Script(error_answer(503, "serviceBusy"))
    clock = connect(script, username="admin", password=_PASSWORD)
    await clock.send(_OPERATION)
    await clock.send(_OPERATION)

    assert len(script.requests) == 3
    for request in script.requests:
        assert request.headers["Authorization"] == f"Basic {_BASIC}"


async def test_web_ui_operation_keeps_the_credentials(connect: Connect) -> None:
    script = _Script()
    operation = Operation(
        method="POST", path="/a", parse=parse_ok, web_ui_header="X-Awtrix-Header"
    )
    clock = connect(
        script, username="admin", password=_PASSWORD, allow_web_ui_routes=True
    )
    await clock.send(operation)

    assert script.requests[0].headers["Authorization"] == f"Basic {_BASIC}"
    assert script.requests[0].headers["X-Awtrix-Header"] == "1"


async def test_no_credentials_are_sent_without_a_login(connect: Connect) -> None:
    script = _Script()
    clock = connect(script)
    await clock.send(_OPERATION)

    assert "Authorization" not in script.requests[0].headers


@pytest.mark.parametrize("options", [{}, {"username": "admin", "password": "a"}])
async def test_operation_can_replace_the_credentials(
    connect: Connect, options: dict[str, Any]
) -> None:
    script = _Script()
    operation = Operation(
        method="GET",
        path="/a",
        parse=parse_ok,
        auth=BasicAuth("admin", SecretStr(_PASSWORD)),
    )
    clock = connect(script, **options)
    await clock.send(operation)

    assert script.requests[0].headers["Authorization"] == f"Basic {_BASIC}"


async def test_request_is_sent_as_described(connect: Connect) -> None:
    script = _Script()
    operation = Operation(
        method="PUT",
        path="/api/v1/apps/a%2Fb%3F%23%20%25%2E",
        parse=parse_ok,
        query={"dir": "/ICONS", "name": "a b&c"},
        json_body={"text": "ä", "list": [1, None]},
        headers={"X-Extra": "1"},
    )
    clock = connect(script)
    await clock.send(operation)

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
async def test_request_without_a_body(connect: Connect, method: str) -> None:
    script = _Script()
    clock = connect(script)
    await clock.send(Operation(method=method, path="/a", parse=parse_ok))

    request = script.requests[0]
    assert request.method == method
    assert request.url.raw_path == b"/a"
    assert "Content-Type" not in request.headers
    assert request.read() == b""


@pytest.mark.parametrize(("body", "sent"), [(True, b"true"), (False, b"false")])
async def test_bare_boolean_can_be_the_body(
    connect: Connect, body: bool, sent: bytes
) -> None:
    script = _Script()
    operation = Operation(method="PUT", path="/a", parse=parse_ok, json_body=body)
    clock = connect(script)
    await clock.send(operation)

    assert script.requests[0].read() == sent


async def test_raw_body_is_sent_as_it_is(connect: Connect) -> None:
    script = _Script()
    content = RawContent("# ä\n".encode(), "text/plain; charset=utf-8")
    operation = Operation(method="PUT", path="/a", parse=parse_ok, content=content)
    clock = connect(script)
    await clock.send(operation)

    request = script.requests[0]
    assert request.headers["Content-Type"] == "text/plain; charset=utf-8"
    assert request.read() == "# ä\n".encode()


async def test_invalid_body_is_not_sent(connect: Connect) -> None:
    script = _Script()
    operation = Operation(
        method="PUT", path="/a", parse=parse_ok, json_body=float("nan")
    )
    clock = connect(script)
    with pytest.raises(ValueError, match="JSON"):
        await clock.send(operation)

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
async def test_request_has_a_timeout(
    connect: Connect, options: dict[str, Any], override: float | None, seconds: float
) -> None:
    script = _Script()
    operation = Operation(method="GET", path="/a", parse=parse_ok, timeout=override)
    clock = connect(script, **options)
    await clock.send(operation)

    assert script.requests[0].extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), seconds
    )


async def test_answer_is_parsed(connect: Connect) -> None:
    script = _Script(httpx.Response(200, text="1.3.0"))
    operation = Operation(method="GET", path="/version", parse=parse_text)
    clock = connect(script)
    assert await clock.send(operation) == "1.3.0"


async def test_error_answer_raises(connect: Connect) -> None:
    script = _Script(error_answer(404, "notFound"))
    clock = connect(script)
    with pytest.raises(NotFoundError) as caught:
        await clock.send(_OPERATION)

    assert (caught.value.code, caught.value.message, caught.value.field) == (
        "notFound",
        "reason",
        "name",
    )
    assert len(script.requests) == 1


async def test_unreadable_answer_raises(connect: Connect) -> None:
    script = _Script(httpx.Response(200, text="<html></html>"))
    clock = connect(script)
    with pytest.raises(InvalidResponseError):
        await clock.send(_OPERATION)


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize(
    "location",
    [
        "http://other.invalid/",
        "/other",
        # Targets that httpx cannot read.
        "http://xn--zz/",
        "http://other.invalid:port/",
        "//[::1",
        "http://[",
        "\x00",
        "",
    ],
)
async def test_redirect_is_not_followed(
    connect: Connect, status: int, location: str
) -> None:
    script = _Script(httpx.Response(status, headers={"Location": location}))
    clock = connect(script, username="admin", password=_PASSWORD)
    with pytest.raises(ApiError) as caught:
        await clock.send(_OPERATION)

    assert type(caught.value) is ApiError
    assert caught.value.status == status
    assert len(script.requests) == 1


@pytest.mark.parametrize("host", ["clock.invalid", "clock", "192.168.1.20"])
async def test_cookies_are_ignored(connect: Connect, host: str) -> None:
    cookie = {"Set-Cookie": "session=1; Path=/"}
    script = _Script(*(httpx.Response(200, json={"ok": True}, headers=cookie),) * 2)
    clock = connect(script, host)
    await clock.send(_OPERATION)
    await clock.send(_OPERATION)

    assert "Cookie" not in script.requests[1].headers
    assert list(clock.client._http.cookies.jar) == []


@pytest.mark.parametrize("client_type", [AwtrixClient, AsyncAwtrixClient])
def test_environment_is_not_trusted(
    client_type: type[AwtrixClient | AsyncAwtrixClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for variable in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(variable, "http://proxy.invalid:3128")

    # No request is sent, so the connections need no closing.
    client = client_type("clock.invalid")

    assert client._http.trust_env is False
    # httpx mounts a transport for each proxy it uses.
    assert client._http._mounts == {}


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
async def test_busy_clock_is_asked_again(connect: Connect, method: str) -> None:
    script = _Script(error_answer(503, "serviceBusy", {"Retry-After": "5"}))
    operation = Operation(
        method=method, path="/a", parse=parse_ok, json_body=_SENT_BODY
    )
    clock = connect(script)
    await clock.send(operation)

    assert clock.sleeps == [5.0]
    assert [request.method for request in script.requests] == [method, method]
    assert script.requests[0].read() == script.requests[1].read()
    assert script.requests[0].headers == script.requests[1].headers


async def test_waiting_time_follows_each_answer(connect: Connect) -> None:
    script = _Script(
        error_answer(503, "serviceBusy"),
        error_answer(503, "serviceBusy", {"retry-after": "120"}),
        error_answer(503, "serviceBusy", {"Retry-After": "1"}),
    )
    clock = connect(script)
    await clock.send(_OPERATION)

    assert clock.sleeps == [2.0, 30.0, 1.0]
    assert len(script.requests) == 4


@pytest.mark.parametrize(
    ("options", "attempts"),
    [({}, 4), ({"max_retries": 0}, 1), ({"max_retries": 1}, 2)],
)
async def test_clock_that_stays_busy_raises(
    connect: Connect, options: dict[str, Any], attempts: int
) -> None:
    script = _Script(*(error_answer(503, "serviceBusy") for _ in range(10)))
    clock = connect(script, **options)
    with pytest.raises(DeviceBusyError):
        await clock.send(_OPERATION)

    assert len(script.requests) == attempts
    assert len(clock.sleeps) == attempts - 1


async def test_every_request_has_its_own_retries(connect: Connect) -> None:
    script = _Script(*(error_answer(503, "serviceBusy") for _ in range(2)))
    clock = connect(script, max_retries=1)
    with pytest.raises(DeviceBusyError):
        await clock.send(_OPERATION)
    script.answers = [error_answer(503, "serviceBusy")]
    await clock.send(_OPERATION)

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
async def test_other_errors_are_not_retried(
    connect: Connect, status: int, code: str, expected: type[ApiError]
) -> None:
    script = _Script(error_answer(status, code, {"Retry-After": "1"}))
    clock = connect(script)
    with pytest.raises(expected):
        await clock.send(_OPERATION)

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
async def test_failed_request_raises_and_is_not_retried(
    connect: Connect,
    error: type[httpx.RequestError],
    expected: type[Exception],
    method: str,
) -> None:
    calls: list[str] = []
    operation = Operation(method=method, path="/a", parse=parse_ok)
    clock = connect(_failing(error, calls))
    with pytest.raises(expected) as caught:
        await clock.send(operation)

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
        _raise_own_error,
    ],
)
async def test_errors_do_not_hold_secrets_or_bodies(
    connect: Connect, answer: Handler
) -> None:
    operation = Operation(method="PUT", path="/a", parse=parse_ok, json_body=_SENT_BODY)
    clock = connect(answer, username="admin", password=_PASSWORD)
    with pytest.raises(AwtrixError) as caught:
        await clock.send(operation)

    about = _everything_about(caught.value)
    for secret in _SECRETS:
        assert secret not in about


@pytest.mark.parametrize(
    "operation",
    [
        Operation(
            method="PUT",
            path="/a",
            parse=parse_ok,
            headers={"X-Key": f"{_SENT}-ü"},
        ),
        Operation(
            method="PUT",
            path="/a",
            parse=parse_ok,
            headers={f"X-{_SENT}-ü": "a"},
        ),
        Operation(
            method="PUT",
            path="/a",
            parse=parse_ok,
            query={"key": f"{_SENT}\ud800"},
        ),
        Operation(
            method="PUT",
            path="/a",
            parse=parse_ok,
            json_body={"key": f"{_SENT}\ud800"},
        ),
    ],
)
async def test_request_that_cannot_be_built_does_not_show_secrets(
    connect: Connect, operation: Operation[None]
) -> None:
    script = _Script()
    clock = connect(script, username="admin", password=_PASSWORD)
    with pytest.raises(ValueError) as caught:
        await clock.send(operation)

    # Not a UnicodeError, which holds the text that it could not encode.
    assert type(caught.value) is ValueError
    about = _everything_about(caught.value)
    for secret in _SECRETS:
        assert secret not in about
    assert script.requests == []


async def test_answer_is_logged_without_holding_up_other_requests(
    connect: Connect,
) -> None:
    clock = connect()
    locked: list[bool] = []

    class Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            locked.append(clock.client._lock.locked())

    logger = logging.getLogger("awtrixng")
    handler = Handler()
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    try:
        await clock.send(_OPERATION)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)

    assert locked == [False]


async def test_only_method_path_and_status_are_logged(
    connect: Connect,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    script = _Script(
        error_answer(503, "serviceBusy"), httpx.Response(200, text=_RECEIVED)
    )
    operation = Operation(
        method="PUT",
        path="/a",
        parse=parse_text,
        query={"key": _SENT},
        json_body=_SENT_BODY,
        headers={"X-Key": _SENT},
    )
    clock = connect(script, username="admin", password=_PASSWORD)
    await clock.send(operation)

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


async def test_client_does_not_show_the_password(connect: Connect) -> None:
    client = connect(username="admin", password=_PASSWORD).client
    shown = repr(client) + str(client) + repr(vars(client)) + repr(client._config)

    assert _PASSWORD not in shown
    assert _BASIC not in shown


async def test_client_keeps_no_encoded_password(connect: Connect) -> None:
    script = _Script()
    clock = connect(script, username="admin", password=_PASSWORD)
    await clock.send(_OPERATION)
    config = clock.client._config
    assert config.auth is not None
    stored = list(vars(config).values()) + list(vars(config.auth).values())
    shown = repr(stored)

    assert not any(isinstance(value, httpx.BasicAuth) for value in stored)
    assert "Basic " not in shown
    assert _BASIC not in shown
    assert _PASSWORD not in shown
    assert script.requests[0].headers["Authorization"] == f"Basic {_BASIC}"


async def test_client_can_be_used_after_a_failure(connect: Connect) -> None:
    answers = [httpx.ConnectError("refused"), None]

    def handler(request: httpx.Request) -> httpx.Response:
        error = answers.pop(0)
        if error is not None:
            raise error
        return ok_answer()

    clock = connect(handler)
    with pytest.raises(ConnectionFailed):
        await clock.send(_OPERATION)
    await clock.send(_OPERATION)


async def test_client_can_be_closed_more_than_once(connect: Connect) -> None:
    clock = connect()

    await clock.close()
    await clock.close()

    assert clock.client._http.is_closed


async def test_closed_client_sends_nothing(connect: Connect) -> None:
    script = _Script()
    clock = connect(script)
    await clock.close()

    with pytest.raises(RuntimeError, match="closed"):
        await clock.send(_OPERATION)

    assert script.requests == []


async def test_unavailable_answer_without_error_object_is_not_retried(
    connect: Connect,
) -> None:
    script = _Script(httpx.Response(503, text="Service Unavailable"))
    clock = connect(script)
    with pytest.raises(UnavailableError):
        await clock.send(_OPERATION)

    assert len(script.requests) == 1
