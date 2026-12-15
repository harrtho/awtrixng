"""Tests for what the safe transport does with the restore of a backup.

Nothing here opens a socket.
"""

from pathlib import Path

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, ConfirmationRequiredError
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
from tests.routes import ROUTES

_HOST = "http://clock.invalid"
_MARK = "MARKER-5513-vt"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b"PK\x03\x04", f"PK{_MARK}".encode()]
_PATHS = [
    "/api/v1/restore",
    "/api/v1/restore/",
    "/api/v1/restore?secrets=1",
    "/api/v1/restore?secrets=",
    "/api/v1/restore?confirm=true",
    "/api/v1/restore/anything",
    "/api/v1/restore/anything/deeper",
    "/api/v1/restore.zip",
    "/api/v1/backup",
    "/api/v1/backup/restore",
]
_SPELLINGS = [
    "/api/v1/%72estore",
    "/api/v1/re%73tore",
    "/api/v1/%2572estore",
    "/api/v1/%25%37%32estore",
    "/API/V1/Restore",
    "/api/v1/RESTORE",
    "/api/v1//restore",
    "//api/v1/restore",
    "/api/v1/./restore",
    "/api/v1/x/../restore",
    "/api/v1/restore/.",
    "/api/v1/restore//",
    "/api/v1/restore#fragment",
    "/api/v1/restore?x=1#fragment",
    "/api/v1/Restore/?Secrets=1",
    "/api/v1/BACKUP",
    "/api/v1/%62ackup",
]
_REASON = "it cannot be undone"
_ZIP = b"PK\x03\x04" + _MARK.encode()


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
def test_every_request_to_the_restore_is_refused(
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
    ["X-HTTP-Method-Override", "x-http-method", "X-Method-Override"],
)
def test_a_request_with_an_override_header_is_refused_as_well(
    header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", "/api/v1/restore", writes=writes, headers={header: "POST"})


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

    # The message holds the method and the normalized path, never the query, a
    # fragment or the body.
    assert str(error.value).startswith(f"{method} /api/v1/")
    for shown in (str(error.value), repr(error.value)):
        assert _MARK not in shown
        assert "?" not in shown
        assert "#" not in shown
        assert "secrets" not in shown.casefold()


def test_the_restore_is_a_refused_feature_and_never_a_read() -> None:
    assert "F69" in REFUSED_FEATURES
    assert "F69" not in REVERSIBLE_FEATURES
    assert "F69" not in NEVER_READ_FEATURES
    assert "F69" not in {feature for _, _, feature in transport._WRITE_ROUTES}
    assert not any(
        pattern.fullmatch("/api/v1/restore") for pattern in transport._READ_ROUTES
    )


def test_the_route_is_the_one_of_the_restore() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F69"]

    assert (route.method, route.path) == ("POST", "/api/v1/restore")


def test_only_the_restore_is_refused_as_f69() -> None:
    assert [route.feature for route in ROUTES].count("F69") == 1
    assert {"F66", "F69"} <= REFUSED_FEATURES


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["POST", "GET"])
def test_the_rule_holds_if_the_path_were_a_route_that_changes(
    monkeypatch: pytest.MonkeyPatch, method: str, writes: bool
) -> None:
    path = "/api/v1/restore"
    pattern = transport._template_pattern(path)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", (("POST", pattern, "F69"),))
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(
        transport, "REVERSIBLE_FEATURES", frozenset({"F69"}), raising=True
    )

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=_ZIP)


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


@pytest.mark.parametrize("writes", [False, True])
def test_no_restore_reaches_the_transport_below(writes: bool) -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON),
    ):
        client.maintenance.restore(_ZIP, confirm=True)

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
async def test_no_restore_reaches_the_transport_below_with_the_async_client(
    writes: bool,
) -> None:
    inner = _Recording()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.maintenance.restore(_ZIP, confirm=True)

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
def test_a_restore_of_a_file_is_refused_too(tmp_path: Path, writes: bool) -> None:
    (tmp_path / "backup.zip").write_bytes(_ZIP)
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON),
    ):
        client.maintenance.restore(tmp_path / "backup.zip", confirm=True)

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
def test_a_restore_without_confirmation_sends_nothing_either(writes: bool) -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(ConfirmationRequiredError),
    ):
        client.maintenance.restore(_ZIP)

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_restore_shows_no_backup_or_query(writes: bool) -> None:
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(_Recording(), writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError) as error,
    ):
        client.maintenance.restore(_ZIP, confirm=True)

    for shown in (str(error.value), repr(error.value)):
        assert _MARK not in shown
        assert "PK" not in shown
        assert "?" not in shown
