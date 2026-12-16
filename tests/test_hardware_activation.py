"""Tests for what the safe transport does with the activation answer.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.answers import TC002_CAPABILITIES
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
_MARK = "MARKER-4172-ac"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b"--boundary\r\nContent-Disposition: form-data\r\n"]
_PATHS = [
    "/api/v1/activation",
    "/api/v1/activation/",
    "/api/v1/activation/anything",
    "/api/v1/activation/consent",
    "/api/v1/activation/deeper/still",
    "/api/v1/activation?x=1",
    "/api/v1/activation/?x=1",
]
_SPELLINGS = [
    "/API/V1/Activation",
    "/api/v1/%61ctivation",
    "/api/v1/activ%61tion",
    "/api/v1/%2561ctivation",
    "/api/v1//activation",
    "//api/v1/activation",
    "/api/v1/./activation",
    "/api/v1/x/../activation",
    "/api/v1/activation/.",
    "/api/v1/activation//",
    "/api/v1%2factivation",
    "/api/v1/activation?%78=1",
    "/api/v1/activation?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/activation;a=b",
    "/api/v1/activation.",
    "/api/v1/activation%20",
    "/api/v1/activation%2e",
    "/api/v1/activationx",
    "/api/v1/activation-2",
]
_PATH = "/api/v1/activation"
_CAPABILITIES = "/api/v1/capabilities"
_REASON = "the activation answer is never read or changed"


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
def test_every_request_to_the_activation_answer_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "PUT", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_activation_answer_is_refused(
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
        _check("GET", _PATH, writes=writes, headers={header: "PUT"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("body", [b'{"consent":true}', b'{"consent":false}'])
def test_neither_answer_to_the_question_is_let_by(body: bytes, writes: bool) -> None:
    headers = {"Content-Type": "application/json"}

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("PUT", _PATH, writes=writes, content=body, headers=headers)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_activation_answer_shows_the_path_the_query_or_the_body(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(
            method,
            f"{path}&{_MARK}=1" if "?" in path else path,
            writes=writes,
            content=_MARK.encode(),
        )

    message = str(error.value)
    assert _MARK not in message
    assert "/" not in message
    assert "?" not in message
    assert "v1" not in message


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path", ["/api/v1/x/activation", "/api/v1/activatio", "/api/v1/activate"]
)
def test_the_paths_near_the_activation_answer_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_activation_answer_is_refused_if_it_were_a_route_that_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern(_PATH)
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    for writes in (False, True):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", _PATH, writes=writes)
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", f"{_PATH}?x=1", writes=writes)


@pytest.mark.parametrize("method", ["PUT", "POST", "DELETE"])
def test_the_activation_answer_is_refused_if_it_were_a_route_that_changes(
    method: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    routes = ((method, transport._template_pattern(_PATH), "F87"),)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", routes)
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, _PATH, writes=True, content=b'{"consent":false}')


def test_no_route_of_the_activation_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch(_PATH) is None


def test_the_read_is_decided_on_by_the_rule_of_the_activation() -> None:
    assert "F86" in NEVER_READ_FEATURES
    assert "F86" not in REFUSED_FEATURES | REVERSIBLE_FEATURES
    assert "F86" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_read_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F86"]

    assert [(route.method, route.path) for route in routes] == [("GET", _PATH)]


def test_the_answer_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F87" in REFUSED_FEATURES
    assert "F87" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F87" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_answer_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F87"]

    assert [(route.method, route.path) for route in routes] == [("PUT", _PATH)]


class _OnlyCapabilities(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers the capabilities and fails the test for any other request."""

    def __init__(self) -> None:
        self.paths: list[str] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path != _CAPABILITIES:
            raise AssertionError("a refused request reached the transport")
        return httpx.Response(200, json=TC002_CAPABILITIES)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


@pytest.mark.parametrize("writes", [False, True])
def test_no_activation_read_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.activation.get()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_activation_read_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.activation.get()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("consent", [True, False])
@pytest.mark.parametrize("writes", [False, True])
def test_no_activation_answer_reaches_the_transport_below(
    writes: bool, consent: bool
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.activation.set(consent)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("consent", [True, False])
@pytest.mark.parametrize("writes", [False, True])
async def test_no_activation_answer_reaches_the_transport_with_the_async_client(
    writes: bool, consent: bool
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.activation.set(consent)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)
