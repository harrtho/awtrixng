"""Tests for what the safe transport does with the restart and the sleep.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.answers import ESP32_CAPABILITIES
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
_BODIES = [None, b"", b"{}", b'{"durationMs":1000}']
_PATHS = [
    "/api/v1/device/reboot",
    "/api/v1/device/sleep",
    "/api/v1/device/reboot/",
    "/api/v1/device/sleep/",
    "/api/v1/device/factory-reset",
    "/api/v1/device/anything",
    "/api/v1/device/anything/deeper",
    "/api/v1/device/reboot?now=1",
    "/api/v1/device/sleep?durationMs=1000",
    "/api/v1/device/sleep?durationMs=",
]
_SPELLINGS = [
    "/API/V1/Device/Reboot",
    "/api/v1/DEVICE/SLEEP",
    "/api/v1/device/%72eboot",
    "/api/v1/device/re%62oot",
    "/api/v1/device/%73leep",
    "/api/v1/device/%2573leep",
    "/api/v1/device/%25%37%33leep",
    "/api/v1/device/%2572eboot",
    "/api/v1/%64evice/reboot",
    "/api/v1//device/reboot",
    "//api/v1/device/sleep",
    "/api/v1/device//sleep",
    "/api/v1/./device/reboot",
    "/api/v1/device/./sleep",
    "/api/v1/x/../device/reboot",
    "/api/v1/device/x/../sleep",
    "/api/v1/device/reboot/.",
    "/api/v1/device/sleep//",
    "/api/v1/device%2freboot",
    "/api/v1/device/sleep#fragment",
    "/api/v1/device/sleep?x=1#fragment",
    "/api/v1/device/Sleep/?DurationMs=1000",
]
_REASON = "the clock is never rebooted, put to sleep or reset"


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
def test_every_request_below_the_device_path_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST"])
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
        _check("GET", "/api/v1/device/sleep", writes=writes, headers={header: "POST"})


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

    for shown in (str(error.value), repr(error.value)):
        assert _MARK not in shown
        assert "/" not in shown
        assert "?" not in shown
        assert "v1" not in shown
        assert "durationms" not in shown.casefold()


# What the guard says to a path that is near the device path but not below it: the
# rule does not catch these, and the other rules decide.
_NEAR_THE_DEVICE = {
    "/api/v1/devices": "not a route to use",
    "/api/v1/devices/reboot": "it cannot be undone",
    "/api/v1/device-x": "not a route to use",
    "/api/v1/device-x/sleep": "not a route to use",
    "/api/v1/x/device": "not a route to use",
}


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(("path", "reason"), _NEAR_THE_DEVICE.items())
def test_the_paths_near_the_device_path_are_not_caught_by_the_rule(
    path: str, reason: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=reason) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


@pytest.mark.parametrize(
    "path", ["/api/v1/device", "/api/v1/device/", "/API/V1/Device"]
)
def test_the_state_of_the_clock_is_still_read(path: str) -> None:
    _check("GET", path, writes=False)
    _check("HEAD", path, writes=False)
    _check("GET", path, writes=True)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE"])
def test_the_state_of_the_clock_is_not_changed(method: str, writes: bool) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, "/api/v1/device", writes=writes)


def test_the_restart_and_the_sleep_are_refused_features_and_never_reads() -> None:
    assert {"F05", "F06"} <= REFUSED_FEATURES
    assert not {"F05", "F06"} & REVERSIBLE_FEATURES
    assert not {"F05", "F06"} & NEVER_READ_FEATURES
    assert not {"F05", "F06"} & {feature for _, _, feature in transport._WRITE_ROUTES}
    assert not any(
        pattern.fullmatch(path)
        for pattern in transport._READ_ROUTES
        for path in ("/api/v1/device/reboot", "/api/v1/device/sleep")
    )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", ["/api/v1/device/reboot", "/api/v1/device/sleep"])
def test_the_rule_holds_if_the_path_were_a_route_that_changes(
    monkeypatch: pytest.MonkeyPatch, path: str, writes: bool
) -> None:
    pattern = transport._template_pattern(path)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", (("POST", pattern, "F06"),))
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(
        transport, "REVERSIBLE_FEATURES", frozenset({"F05", "F06"}), raising=True
    )

    for method in ("POST", "GET"):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check(method, path, writes=writes, content=b'{"durationMs":1000}')


class _Recording(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers the capabilities of an ESP32 and keeps every request that it gets."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/api/v1/capabilities":
            return httpx.Response(200, json=ESP32_CAPABILITIES)
        raise AssertionError("a refused request reached the transport")

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


def _paths(inner: _Recording) -> list[str]:
    return [request.url.path for request in inner.requests]


@pytest.mark.parametrize("writes", [False, True])
def test_no_reboot_reaches_the_transport_below(writes: bool) -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON),
    ):
        client.device.reboot()

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
async def test_no_reboot_reaches_the_transport_below_with_the_async_client(
    writes: bool,
) -> None:
    inner = _Recording()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.device.reboot()

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
def test_a_sleep_reads_the_capabilities_and_is_then_refused(writes: bool) -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON),
    ):
        client.device.sleep(1000)

    assert _paths(inner) == ["/api/v1/capabilities"]


@pytest.mark.parametrize("writes", [False, True])
async def test_a_sleep_is_refused_with_the_async_client_too(writes: bool) -> None:
    inner = _Recording()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.device.sleep(1000)

    assert _paths(inner) == ["/api/v1/capabilities"]


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_call_shows_neither_path_nor_body(writes: bool) -> None:
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(_Recording(), writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError) as error,
    ):
        client.device.sleep(1000)

    for shown in (str(error.value), repr(error.value)):
        assert "/" not in shown
        assert "v1" not in shown
        assert "1000" not in shown
        assert "durationms" not in shown.casefold()
