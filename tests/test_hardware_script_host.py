"""Tests for what the safe transport does with the script host.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.answers import LINUX_CAPABILITIES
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
from tests.routes import ROUTES

_HOST = "http://clock.invalid"
_MARK = "MARKER-5519-zk"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b'{"key":"x"}']
_PATHS = [
    "/api/v1/scripthost",
    "/api/v1/scripthost/",
    "/api/v1/scripthost/act",
    "/api/v1/scripthost/act/",
    "/api/v1/scripthost/anything/deeper",
    "/api/v1/scripthost?secrets=1",
    "/api/v1/scripthost?secrets=0",
    "/api/v1/scripthost?secrets",
    "/api/v1/scripthost?secrets=",
    "/api/v1/scripthost?SECRETS=1",
    "/api/v1/scripthost?secrets=1&secrets=0",
    "/api/v1/scripthost?secrets=0&secrets=1",
    "/api/v1/scripthost?x=1",
    "/api/v1/scripthost/?secrets=1",
    "/api/v1/scripthost/act?secrets=1",
]
_SPELLINGS = [
    "/API/V1/ScriptHost",
    "/api/v1/SCRIPTHOST?secrets=1",
    "/api/v1/%73cripthost",
    "/api/v1/%73cripthost?secrets=1",
    "/api/v1/script%68ost",
    "/api/v1/%2573cripthost",
    "/api/v1/%25%37%33cripthost",
    # U+017F, the long s, which case folding turns into an s.
    "/api/v1/%C5%BFcripthost",
    "/api/v1//scripthost",
    "//api/v1/scripthost",
    "/api/v1/./scripthost",
    "/api/v1/x/../scripthost",
    "/api/v1/scripthost/.",
    "/api/v1/scripthost/../scripthost",
    "/api/v1/scripthost//",
    "/api/v1%2fscripthost",
    "/api/v1/scripthost%2fact",
    "/api/v1/ScriptHost/Act?Secrets=1",
    "/api/v1/scripthost?%73ecrets=1",
    "/api/v1/scripthost?secrets=%31",
    "/api/v1/scripthost?secrets=1#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/scripthost;a=b",
    "/api/v1/scripthost;a=b?secrets=1",
    "/api/v1/scripthost.",
    "/api/v1/scripthost./act",
    "/api/v1/scripthost%20",
    "/api/v1/scripthost%20?secrets=1",
    "/api/v1/scripthost%2e",
    "/api/v1/scripthosts",
    "/api/v1/scripthostx",
    "/api/v1/scripthost-2",
]
_REASON = "the script host is never read or changed"
_CAPABILITIES = "/api/v1/capabilities"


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
def test_every_request_to_the_script_host_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_script_host_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
def test_a_read_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", "/api/v1/scripthost", writes=writes, headers={header: "POST"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_script_host_shows_the_path_or_the_query(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(method, f"{path}&{_MARK}=1" if "?" in path else path, writes=writes)

    message = str(error.value)
    assert _MARK not in message
    assert "/" not in message
    assert "secrets" not in message.casefold()
    assert "scripthost" not in message.casefold()
    assert "?" not in message
    assert "v1" not in message


@pytest.mark.parametrize("writes", [False, True])
def test_a_request_with_a_body_does_not_show_it_either(writes: bool) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("POST", "/api/v1/scripthost/act", writes=writes, content=_MARK.encode())

    assert _MARK not in str(error.value)


# What the guard says to a path that is near the script host but does not start
# like it: the rule of the script host does not catch these, and the words that
# are refused in a path decide.
@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", ["/api/v1/x/scripthost", "/api/v1/script-host"])
def test_the_paths_near_the_script_host_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match="it cannot be undone") as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_script_host_is_decided_on_by_its_own_rule() -> None:
    assert "F70" in NEVER_READ_FEATURES
    assert "F70" not in REFUSED_FEATURES | REVERSIBLE_FEATURES


def test_the_status_of_the_script_host_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F70"]

    assert [(route.method, route.path) for route in routes] == [
        ("GET", "/api/v1/scripthost")
    ]


def test_no_route_of_the_script_host_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch("/api/v1/scripthost") is None
        assert pattern.fullmatch("/api/v1/scripthost/act") is None
    assert not any(
        route.feature == "F70" for route in ROUTES if route.method not in {"GET"}
    )


def test_the_script_host_is_refused_if_it_were_a_route_that_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern("/api/v1/scripthost")
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    for writes in (False, True):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/scripthost", writes=writes)
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/scripthost?secrets=1", writes=writes)


def test_the_script_host_is_refused_if_it_were_a_route_that_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern("/api/v1/scripthost/act")
    monkeypatch.setattr(transport, "_WRITE_ROUTES", (("POST", pattern, "F71"),))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("POST", "/api/v1/scripthost/act", writes=True, content=b"{}")


class _OnlyCapabilities(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers the capabilities and fails the test for any other request."""

    def __init__(self) -> None:
        self.paths: list[str] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path != _CAPABILITIES:
            raise AssertionError("a refused request reached the transport")
        return httpx.Response(200, json=LINUX_CAPABILITIES)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("include_secrets", [False, True])
def test_no_script_host_call_reaches_the_transport_below(
    include_secrets: bool, writes: bool
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.script_host.status(include_secrets=include_secrets)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "secrets" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("include_secrets", [False, True])
async def test_no_script_host_call_reaches_the_transport_below_with_the_async_client(
    include_secrets: bool, writes: bool
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.script_host.status(include_secrets=include_secrets)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "secrets" not in str(error.value)
    assert "?" not in str(error.value)
