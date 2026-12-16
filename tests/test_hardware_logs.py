"""Tests for what the safe transport does with the log of the clock.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.hardware import transport
from tests.hardware.transport import (
    NEVER_READ_FEATURES,
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
    check_request,
)

_HOST = "http://clock.invalid"
_MARK = "MARKER-5521-lg"
_REASON = "the log is never read"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b'{"after":1}']
_PATHS = [
    "/api/v1/logs",
    "/api/v1/logs/",
    "/api/v1/logs?after=0",
    "/api/v1/logs?after=",
    "/api/v1/logs?after=4294967295",
    "/api/v1/logs?after=1&after=2",
    "/api/v1/logs/anything",
    "/api/v1/logs/anything/deeper",
    "/api/v1/logs/?after=1",
    "/api/v1/logs.",
    "/api/v1/logs;a=b",
    "/api/v1/logs%20",
    "/api/v1/logs-x",
    "/api/v1/logsx/y",
    "/api/v1/logs.json",
]
_SPELLINGS = [
    "/API/V1/LOGS",
    "/api/v1/Logs",
    "/api/v1/%6Cogs",
    "/api/v1/lo%67s",
    "/api/v1/%256Cogs",
    "/api/v1/%25%36Cogs",
    "/api/%76%31/logs",
    "/api/v1//logs",
    "//api/v1/logs",
    "/api/v1/./logs",
    "/api/v1/x/../logs",
    "/api/v1/logs/.",
    "/api/v1/logs//",
    "/api/v1/logs/x/..",
    "/api/v1/logs%2fx",
    "/api/v1\\logs",
]


def _check(
    method: str,
    path: str,
    *,
    writes: bool,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> None:
    check_request(
        httpx.Request(method, f"{_HOST}{path}", content=content, headers=headers),
        writes=writes,
    )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _PATHS)
def test_every_request_to_the_log_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "header",
    [
        "X-HTTP-Method-Override",
        "x-http-method",
        "X-Method-Override",
        "x-original-method",
    ],
)
def test_a_request_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", "/api/v1/logs", writes=writes, headers={header: "POST"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_shows_the_path_the_query_or_the_body(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(
            method,
            f"{path}&{_MARK}=1" if "?" in path else path,
            writes=writes,
            content=_MARK.encode(),
        )

    assert _REASON in str(error.value)
    for shown in (str(error.value), repr(error.value)):
        assert _MARK not in shown
        assert "/" not in shown
        assert "?" not in shown
        assert "v1" not in shown
        assert "after" not in shown.casefold()


# What the guard says to a path that is near the log but not below it: the rule does
# not catch these, and the other rules decide.
_NEAR_THE_LOG = [
    "/api/v1/log",
    "/api/v1/x/logs",
    "/api/v1/logging",
]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", _NEAR_THE_LOG)
def test_the_paths_near_the_log_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match="not a route to use") as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_log_is_a_feature_that_is_never_read() -> None:
    assert NEVER_READ_FEATURES == {
        "F08",
        "F56",
        "F58",
        "F60",
        "F64",
        "F65",
        "F67",
        "F70",
        "F72",
        "F77",
        "F80",
        "F83",
        "F86",
        "F88",
        "F89",
        "F94",
        "F95",
    }
    assert "F08" not in REFUSED_FEATURES | REVERSIBLE_FEATURES
    assert "F08" not in {feature for _, _, feature in transport._WRITE_ROUTES}
    assert not any(
        pattern.fullmatch("/api/v1/logs") for pattern in transport._READ_ROUTES
    )


@pytest.mark.parametrize("writes", [False, True])
def test_the_rule_holds_if_the_log_were_a_route_that_is_read_or_changed(
    monkeypatch: pytest.MonkeyPatch, writes: bool
) -> None:
    pattern = transport._template_pattern("/api/v1/logs")
    monkeypatch.setattr(transport, "_WRITE_ROUTES", (("POST", pattern, "F08"),))
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(
        transport, "REVERSIBLE_FEATURES", frozenset({"F08"}), raising=True
    )
    monkeypatch.setattr(transport, "NEVER_READ_FEATURES", frozenset(), raising=True)

    for method in ("POST", "GET"):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check(method, "/api/v1/logs", writes=writes, content=b"{}")


class _Recording(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Keeps every request that it gets, and answers none of them."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        raise AssertionError("a refused request reached the transport")

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("after", [0, 5])
def test_no_read_of_the_log_reaches_the_transport_below(
    writes: bool, after: int
) -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON),
    ):
        client.device.logs(after)

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
async def test_no_read_of_the_log_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _Recording()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.device.logs()

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
def test_following_the_log_is_refused_at_once_and_sends_nothing(writes: bool) -> None:
    inner = _Recording()
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=writes)
    ) as client:
        lines = client.device.follow_logs()
        with pytest.raises(RefusedRequestError, match=_REASON):
            next(lines)

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
async def test_following_the_log_is_refused_with_the_async_client_too(
    writes: bool,
) -> None:
    inner = _Recording()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        lines = client.device.follow_logs()
        with pytest.raises(RefusedRequestError, match=_REASON):
            await anext(lines)
        await lines.aclose()

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_call_shows_neither_path_nor_query(writes: bool) -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError) as error,
    ):
        client.device.logs(41)

    for shown in (str(error.value), repr(error.value)):
        assert "/" not in shown
        assert "after" not in shown
        assert "41" not in shown
