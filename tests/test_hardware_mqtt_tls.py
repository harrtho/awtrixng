"""Tests for what the safe transport does with the MQTT trust.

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
from tests.pems import CA
from tests.routes import ROUTES

_HOST = "http://clock.invalid"
_MARK = "MARKER-7731-qd"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b'{"certificate":"x"}']
_PATHS = [
    "/api/v1/mqtt",
    "/api/v1/mqtt/",
    "/api/v1/mqtt/tls",
    "/api/v1/mqtt/tls/",
    "/api/v1/mqtt/tls/ca",
    "/api/v1/mqtt/tls/ca/",
    "/api/v1/mqtt/anything/deeper",
    "/api/v1/mqtt?x=1",
    "/api/v1/mqtt/tls?x=1",
    "/api/v1/mqtt/tls/?x=1",
    "/api/v1/mqtt/tls/ca?x=1",
    "/api/v1/mqtt/tls/ca?certificate=x",
]
_SPELLINGS = [
    "/API/V1/Mqtt/Tls",
    "/api/v1/MQTT/TLS/CA",
    "/api/v1/%6dqtt/tls",
    "/api/v1/mqtt/%74ls/ca",
    "/api/v1/mq%74t/tls",
    "/api/v1/%256dqtt/tls",
    "/api/v1/%25%36%64qtt/tls",
    "/api/v1//mqtt/tls",
    "//api/v1/mqtt/tls",
    "/api/v1/./mqtt/tls",
    "/api/v1/x/../mqtt/tls",
    "/api/v1/mqtt/tls/.",
    "/api/v1/mqtt/tls/../tls",
    "/api/v1/mqtt//tls//ca",
    "/api/v1%2fmqtt/tls",
    "/api/v1/mqtt%2ftls",
    "/api/v1/mqtt/tls%2fca",
    "/api/v1/mqtt/tls?%78=1",
    "/api/v1/mqtt/tls?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/mqtt;a=b",
    "/api/v1/mqtt/tls;a=b?x=1",
    "/api/v1/mqtt.",
    "/api/v1/mqtt./tls",
    "/api/v1/mqtt%20",
    "/api/v1/mqtt%2e",
    "/api/v1/mqtts",
    "/api/v1/mqttx/tls",
    "/api/v1/mqtt-2",
]
_REASON = "the MQTT trust is never read or changed"
_CAPABILITIES = "/api/v1/capabilities"
_WITH_MQTT_TLS = {**LINUX_CAPABILITIES, "mqttTls": True}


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
def test_every_request_to_the_mqtt_trust_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "PUT", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_mqtt_trust_is_refused(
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
        _check("GET", "/api/v1/mqtt/tls", writes=writes, headers={header: "PUT"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_mqtt_trust_shows_the_path_the_query_or_the_body(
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
    assert "tls" not in message.casefold()
    assert "certificate" not in message.casefold()
    assert "?" not in message
    assert "v1" not in message


# What the guard says to a path that is near the MQTT trust but does not start like
# it: the rule of the MQTT trust does not catch these, and the table of routes
# decides.
@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", ["/api/v1/x/mqtt", "/api/v1/mq-tt/tls"])
def test_the_paths_near_the_mqtt_trust_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match="not a route to use") as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_mqtt_trust_is_refused_if_it_were_a_route_that_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern("/api/v1/mqtt/tls")
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    for writes in (False, True):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/mqtt/tls", writes=writes)
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/mqtt/tls?x=1", writes=writes)


def test_the_mqtt_trust_is_refused_if_it_were_a_route_that_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    routes = (
        ("PUT", transport._template_pattern("/api/v1/mqtt/tls/ca"), "F78"),
        ("DELETE", transport._template_pattern("/api/v1/mqtt/tls/ca"), "F79"),
    )
    monkeypatch.setattr(transport, "_WRITE_ROUTES", routes)
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("PUT", "/api/v1/mqtt/tls/ca", writes=True, content=b"{}")
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("DELETE", "/api/v1/mqtt/tls/ca", writes=True)


def test_the_state_is_decided_on_by_the_rule_of_the_mqtt_trust() -> None:
    assert "F77" in NEVER_READ_FEATURES
    assert "F77" not in REFUSED_FEATURES | REVERSIBLE_FEATURES


@pytest.mark.parametrize("feature", ["F78", "F79"])
def test_a_change_of_the_mqtt_trust_is_refused_with_every_option(
    feature: str,
) -> None:
    assert feature in REFUSED_FEATURES
    assert feature not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert feature not in {name for _, _, name in transport._WRITE_ROUTES}


def test_the_state_of_the_mqtt_trust_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F77"]

    assert [(route.method, route.path) for route in routes] == [
        ("GET", "/api/v1/mqtt/tls")
    ]


def test_uploading_the_authority_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F78"]

    assert [(route.method, route.path) for route in routes] == [
        ("PUT", "/api/v1/mqtt/tls/ca")
    ]


def test_deleting_the_authority_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F79"]

    assert [(route.method, route.path) for route in routes] == [
        ("DELETE", "/api/v1/mqtt/tls/ca")
    ]


def test_no_route_of_the_mqtt_trust_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch("/api/v1/mqtt/tls") is None
        assert pattern.fullmatch("/api/v1/mqtt/tls/ca") is None


class _OnlyCapabilities(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers the capabilities and fails the test for any other request."""

    def __init__(self) -> None:
        self.paths: list[str] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path != _CAPABILITIES:
            raise AssertionError("a refused request reached the transport")
        return httpx.Response(200, json=_WITH_MQTT_TLS)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


@pytest.mark.parametrize("writes", [False, True])
def test_no_mqtt_trust_state_call_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.mqtt_tls.state()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_mqtt_trust_state_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.mqtt_tls.state()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_no_upload_of_the_authority_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.mqtt_tls.set_ca(CA)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "BEGIN" not in str(error.value)
    assert "certificate" not in str(error.value).casefold()


@pytest.mark.parametrize("writes", [False, True])
async def test_no_upload_of_the_authority_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.mqtt_tls.set_ca(CA)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "BEGIN" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_no_deletion_of_the_authority_reaches_the_transport_below(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.mqtt_tls.delete_ca()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_deletion_of_the_authority_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.mqtt_tls.delete_ca()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)
