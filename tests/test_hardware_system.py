"""Tests for what the safe transport does with the configuration of the system.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, SystemUpdate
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
_MARK = "MARKER-7731-xq"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b'{"wifiPass":"x"}']
_PATHS = [
    "/api/v1/system",
    "/api/v1/system/",
    "/api/v1/system/anything",
    "/api/v1/system/anything/deeper",
    "/api/v1/system?secrets=1",
    "/api/v1/system?secrets=0",
    "/api/v1/system?secrets",
    "/api/v1/system?secrets=",
    "/api/v1/system?SECRETS=1",
    "/api/v1/system?secrets=1&secrets=0",
    "/api/v1/system?secrets=0&secrets=1",
    "/api/v1/system?x=1",
    "/api/v1/system/?secrets=1",
]
_SPELLINGS = [
    "/API/V1/System",
    "/api/v1/SYSTEM?secrets=1",
    "/api/v1/%73ystem",
    "/api/v1/%73ystem?secrets=1",
    "/api/v1/syst%65m",
    "/api/v1/%2573ystem",
    "/api/v1/%25%37%33ystem",
    # U+017F, the long s, which case folding turns into an s.
    "/api/v1/%C5%BFystem",
    "/api/v1//system",
    "//api/v1/system",
    "/api/v1/./system",
    "/api/v1/x/../system",
    "/api/v1/system/.",
    "/api/v1/system/../system",
    "/api/v1/system//",
    "/api/v1%2fsystem",
    "/api/v1/system%2fsub",
    "/api/v1/System/?Secrets=1",
    "/api/v1/%73ecrets/../system?%73ecrets=1",
    "/api/v1/system?%73ecrets=1",
    "/api/v1/system?secrets=%31",
    "/api/v1/system?secrets=1#fragment",
]
_REASON = "the configuration of the system is never read or changed"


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
def test_every_request_to_the_system_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "PUT"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_system_is_refused(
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
        _check("GET", "/api/v1/system", writes=writes, headers={header: "PUT"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_system_shows_the_path_or_the_query(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(method, f"{path}&{_MARK}=1" if "?" in path else path, writes=writes)

    message = str(error.value)
    assert _MARK not in message
    assert "/" not in message
    assert "secrets" not in message.casefold()
    assert "?" not in message
    assert "v1" not in message


@pytest.mark.parametrize("writes", [False, True])
def test_a_request_with_a_body_does_not_show_it_either(writes: bool) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("PUT", "/api/v1/system", writes=writes, content=_MARK.encode())

    assert _MARK not in str(error.value)


# What the guard says to a path that is near the system but not on it or below
# it: the rule of the system does not catch these, and the other rules decide.
_NEAR_THE_SYSTEM = {
    "/api/v1/systemx": "it cannot be undone",
    "/api/v1/x/system": "it cannot be undone",
    "/api/v1/settings": None,
    "/api/v1/device": None,
}


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(("path", "reason"), _NEAR_THE_SYSTEM.items())
def test_the_paths_near_the_system_are_not_caught_by_the_rule(
    path: str, reason: str | None, writes: bool
) -> None:
    if reason is None:
        _check("GET", path, writes=writes)
        return
    with pytest.raises(RefusedRequestError, match=reason) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_system_is_decided_on_by_its_own_rule() -> None:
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
    assert "F65" not in REFUSED_FEATURES | REVERSIBLE_FEATURES
    assert "F67" not in REFUSED_FEATURES | REVERSIBLE_FEATURES


def test_the_change_of_the_system_is_a_refused_feature_and_never_a_read() -> None:
    assert "F66" in REFUSED_FEATURES
    assert "F66" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES


def test_the_system_is_refused_if_it_were_a_route_that_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern("/api/v1/system")
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(transport, "_SETTINGS_READ_PATH", "/api/v1/system")

    for writes in (False, True):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/system", writes=writes)
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/system?secrets=1", writes=writes)


def test_the_system_is_refused_if_it_were_a_route_that_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern("/api/v1/system")
    monkeypatch.setattr(transport, "_WRITE_ROUTES", (("PUT", pattern, "F66"),))
    monkeypatch.setattr(transport, "_SETTINGS_READ_PATH", "/api/v1/system")

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("PUT", "/api/v1/system", writes=True, content=b"{}")


class _NeverCalled(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Fails the test if it is used."""

    def __init__(self) -> None:
        self.calls = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        raise AssertionError("a refused request reached the transport")

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        raise AssertionError("a refused request reached the transport")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("include_secrets", [False, True])
def test_no_system_call_reaches_the_transport_below(
    include_secrets: bool, writes: bool
) -> None:
    inner = _NeverCalled()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON),
    ):
        client.system.get(include_secrets=include_secrets)

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("include_secrets", [False, True])
async def test_no_system_call_reaches_the_transport_below_with_the_async_client(
    include_secrets: bool, writes: bool
) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.system.get(include_secrets=include_secrets)

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_system_call_shows_neither_path_nor_query(
    writes: bool,
) -> None:
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(_NeverCalled(), writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError) as error,
    ):
        client.system.get(include_secrets=True)

    assert "/" not in str(error.value)
    assert "secrets" not in str(error.value)
    assert "?" not in str(error.value)


def _update() -> SystemUpdate:
    return SystemUpdate(wifi_pass=f"{_MARK}-wifi", hostname=f"{_MARK}-host")


@pytest.mark.parametrize("writes", [False, True])
def test_no_system_update_reaches_the_transport_below(writes: bool) -> None:
    inner = _NeverCalled()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.system.update(_update())

    assert inner.calls == 0
    assert _MARK not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_system_update_reaches_the_transport_below_with_the_async_client(
    writes: bool,
) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.system.update(_update())

    assert inner.calls == 0
    assert _MARK not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_system_update_shows_no_path_query_or_body(
    writes: bool,
) -> None:
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(_NeverCalled(), writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError) as error,
    ):
        client.system.update(_update())

    for shown in (str(error.value), repr(error.value)):
        assert "/" not in shown
        assert "?" not in shown
        assert "v1" not in shown
        assert "wifi" not in shown.casefold()
        assert "hostname" not in shown.casefold()


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", ["/api/v1/system", "/api/v1/system/"])
def test_a_put_with_a_password_in_the_body_is_refused_by_the_rule(
    path: str, writes: bool
) -> None:
    body = b'{"wifiPass":"' + _MARK.encode() + b'"}'

    with pytest.raises(RefusedRequestError, match=_REASON) as error:
        _check(
            "PUT",
            path,
            writes=writes,
            content=body,
            headers={"Content-Type": "application/json"},
        )

    assert _MARK not in str(error.value)


_SCAN_PATHS = [
    "/api/v1/system/wifi-scan",
    "/api/v1/system/wifi-scan/",
    "/api/v1/system/wifi-scan?x=1",
    "/api/v1/system/wifi-scan?scan=1&secrets=1",
    "/API/V1/System/WiFi-Scan",
    "/api/v1/%73ystem/wifi-scan",
    "/api/v1/system/wifi%2Dscan",
    "/api/v1/system/%77ifi-scan",
    "/api/v1//system/wifi-scan",
    "/api/v1/x/../system/wifi-scan",
    "/api/v1/system/./wifi-scan",
]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", _SCAN_PATHS)
def test_every_request_to_the_wifi_scan_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON) as error:
        _check(method, path, writes=writes)

    assert "wifi" not in str(error.value).casefold()
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_the_wifi_scan_is_refused_if_it_were_a_route_that_is_read(
    monkeypatch: pytest.MonkeyPatch, writes: bool
) -> None:
    pattern = transport._template_pattern("/api/v1/system/wifi-scan")
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", "/api/v1/system/wifi-scan", writes=writes)


def test_the_wifi_scan_is_never_a_route_that_is_read() -> None:
    assert "F67" in NEVER_READ_FEATURES
    assert not any(
        pattern.fullmatch("/api/v1/system/wifi-scan")
        for pattern in transport._READ_ROUTES
    )


@pytest.mark.parametrize("writes", [False, True])
def test_no_wifi_scan_reaches_the_transport_below(writes: bool) -> None:
    inner = _NeverCalled()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.system.wifi_scan(timeout=1.0)

    assert inner.calls == 0
    for shown in (str(error.value), repr(error.value)):
        assert "wifi" not in shown.casefold()
        assert "/" not in shown
        assert "v1" not in shown


@pytest.mark.parametrize("writes", [False, True])
async def test_no_wifi_scan_reaches_the_transport_below_with_the_async_client(
    writes: bool,
) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.system.wifi_scan(timeout=1.0)

    assert inner.calls == 0
    assert "wifi" not in str(error.value).casefold()
