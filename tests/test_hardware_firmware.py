"""Tests for what the safe transport does with the upload of a firmware.

Nothing here opens a socket.
"""

from pathlib import Path

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, ConfirmationRequiredError
from tests.answers import ESP32_CAPABILITIES, ESP32_STATE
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
_MARK = "MARKER-7731-fw"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b"\x7fELF", f"\x7fIMG{_MARK}".encode()]
_PATHS = [
    "/update",
    "/update/",
    "/update?x=1",
    "/update?confirm=true",
    "/update/anything",
    "/update.bin",
    "/api/v1/update",
    "/api/v1/firmware",
    "/api/v1/device/update",
    "/api/v1/ota",
    "/firmware",
    "/ota",
]
_SPELLINGS = [
    "/%75pdate",
    "/up%64ate",
    "/%2575pdate",
    "/%25%37%35pdate",
    "/UPDATE",
    "/Update/",
    "//update",
    "/./update",
    "/x/../update",
    "/update/.",
    "/update//",
    "/update#fragment",
    "/update?x=1#fragment",
    "/Update/?X=1",
    "/api/v1/UPDATE",
    "/api/v1/%75pdate",
    "/api/v1/FIRMWARE",
]
_REFUSED = (
    r"refused, (not a path of the API|it cannot be undone"
    r"|the clock is never rebooted, put to sleep or reset)"
)
_IMAGE = b"\x7fIMG" + _MARK.encode()
_NAME = "firmware-awtrix-ng.bin"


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
def test_every_request_to_the_upload_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REFUSED):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REFUSED):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "header",
    ["X-HTTP-Method-Override", "x-http-method", "X-Method-Override"],
)
def test_a_request_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REFUSED):
        _check("GET", "/update", writes=writes, headers={header: "POST"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_shows_the_query_a_fragment_or_the_body(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(
            method,
            f"{path}&{_MARK}=1" if "?" in path else path,
            writes=writes,
            content=_MARK.encode(),
        )

    # The message holds the method, and the normalized path only where the path is
    # one of the API, never the query, a fragment or the body.
    assert str(error.value).startswith(method)
    for shown in (str(error.value), repr(error.value)):
        assert _MARK not in shown
        assert "?" not in shown
        assert "#" not in shown


def test_the_upload_is_a_refused_feature_and_never_a_read() -> None:
    assert "F68" in REFUSED_FEATURES
    assert "F68" not in REVERSIBLE_FEATURES
    assert "F68" not in NEVER_READ_FEATURES
    assert "F68" not in {feature for _, _, feature in transport._WRITE_ROUTES}
    assert not any(pattern.fullmatch("/update") for pattern in transport._READ_ROUTES)


def test_the_route_is_the_one_of_the_upload() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F68"]

    assert (route.method, route.path) == ("POST", "/update")


def test_only_the_upload_is_refused_as_f68() -> None:
    assert [route.feature for route in ROUTES].count("F68") == 1
    assert {"F66", "F68", "F69"} <= REFUSED_FEATURES


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["POST", "GET"])
def test_the_rule_holds_if_the_path_were_a_route_that_changes(
    monkeypatch: pytest.MonkeyPatch, method: str, writes: bool
) -> None:
    path = "/update"
    pattern = transport._template_pattern(path)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", (("POST", pattern, "F68"),))
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(
        transport, "REVERSIBLE_FEATURES", frozenset({"F68"}), raising=True
    )

    with pytest.raises(RefusedRequestError):
        _check(method, path, writes=writes, content=_IMAGE)


class _Recording(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers a read of the state and keeps every request that it gets."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/api/v1/capabilities":
            return httpx.Response(200, json=ESP32_CAPABILITIES)
        if request.url.path == "/api/v1/device":
            return httpx.Response(200, json=ESP32_STATE)
        raise AssertionError("a refused request reached the transport")

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]


@pytest.mark.parametrize("writes", [False, True])
def test_no_upload_reaches_the_transport_below(writes: bool) -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REFUSED),
    ):
        client.maintenance.update_firmware(_IMAGE, confirm=True)

    # The state is a read of the library, which the guard lets through.
    assert inner.paths == ["/api/v1/device"]


@pytest.mark.parametrize("writes", [False, True])
async def test_no_upload_reaches_the_transport_below_with_the_async_client(
    writes: bool,
) -> None:
    inner = _Recording()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REFUSED):
            await client.maintenance.update_firmware(_IMAGE, confirm=True)

    assert inner.paths == ["/api/v1/device"]


@pytest.mark.parametrize("writes", [False, True])
def test_an_upload_of_a_file_is_refused_too(tmp_path: Path, writes: bool) -> None:
    (tmp_path / _NAME).write_bytes(_IMAGE)
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REFUSED),
    ):
        client.maintenance.update_firmware(tmp_path / _NAME, confirm=True)

    assert "/update" not in inner.paths


@pytest.mark.parametrize("writes", [False, True])
def test_an_upload_without_confirmation_sends_nothing_either(writes: bool) -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(ConfirmationRequiredError),
    ):
        client.maintenance.update_firmware(_IMAGE)

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_an_upload_shows_no_image_or_query(writes: bool) -> None:
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(_Recording(), writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError) as error,
    ):
        client.maintenance.update_firmware(_IMAGE, confirm=True)

    for shown in (str(error.value), repr(error.value)):
        assert _MARK not in shown
        assert "IMG" not in shown
        assert "?" not in shown
