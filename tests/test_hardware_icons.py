"""Tests for what the safe transport does with the icons of a clock.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.hardware.transport import (
    READ_METHODS,
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
    check_request,
)
from tests.routes import ROUTES

_HOST = "http://clock.invalid"
_SECRET = "SECRET-ICON-7731"
_BODIES = [None, b"", b"{}", b"null", b'{"name":"a.gif"}']
_CHANGING_PATHS = [
    "/api/v1/icons/rename",
    "/api/v1/icons/origins",
    "/api/v1/icons/origins?name=a.gif",
    "/api/v1/icons/origins?",
    "/api/v1/icons",
    "/api/v1/icons/",
    f"/api/v1/icons/{_SECRET}",
    "/API/V1/Icons/Rename",
    "/api/v1/%69cons/origins",
    "/api/v1/icon%73/rename",
    "/api/v1//icons/origins",
    "/api/v1/icons//origins",
    "/api/v1/icons/origins/",
    "/api/v1/./icons/origins",
    "/api/v1/audio/../icons/origins",
    "/api/v1/icons/%2e%2e/icons/origins",
    "/api/v1/icons%2forigins",
    "/api/v1/icons/origins%2f",
]
_NOT_THE_LINKS = [
    "/api/v1/icons",
    "/api/v1/icons/",
    "/api/v1/icons/rename",
    "/API/V1/Icons/Rename",
    "/api/v1/icons/rename?from=a.gif&to=b.gif",
    "/api/v1/icons/other",
    f"/api/v1/icons/{_SECRET}",
    "/api/v1/icons/origins/x",
    "/api/v1/icons/origins/..%2frename",
    "/api/v1/icons/origins%3Fname=a.gif",
]
_OTHER_SPELLINGS_OF_THE_LINKS = [
    "/API/V1/Icons/Origins",
    "/api/v1/Icons/origins",
    "/api/v1/%69cons/origins",
    "/api/v1/icons/%6frigins",
    "/api/v1//icons/origins",
    "/api/v1/icons//origins",
    "/api/v1/icons/origins/",
    "/api/v1%2ficons/origins",
    "/api/v1/icons%2forigins",
    "/api/v1/icons/origins%2f",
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
@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE", "OPTIONS"])
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _CHANGING_PATHS)
def test_changing_the_icons_is_refused_with_every_option(
    path: str, method: str, content: bytes | None, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match="the icons are never changed"):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", _CHANGING_PATHS)
def test_a_head_is_refused_as_well(path: str, writes: bool) -> None:
    with pytest.raises(RefusedRequestError, match="the icons are never changed"):
        _check("HEAD", path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("override", ["PUT", "DELETE"])
def test_a_read_of_the_links_with_an_override_header_is_refused(
    header: str, override: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(
            "GET",
            "/api/v1/icons/origins",
            writes=writes,
            headers={header: override},
        )


@pytest.mark.parametrize("writes", [False, True])
def test_the_links_are_read_with_a_get_that_has_no_query_and_no_body(
    writes: bool,
) -> None:
    _check("GET", "/api/v1/icons/origins", writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", _OTHER_SPELLINGS_OF_THE_LINKS)
def test_another_spelling_of_the_path_of_the_links_is_refused(
    path: str, writes: bool
) -> None:
    with pytest.raises(
        RefusedRequestError, match=r"written as they are|only the links"
    ):
        _check("GET", path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "query",
    ["?", "?name=a.gif", "?name=", "?x=1", "?name=a.gif&name=b.gif", "?%6eame=a.gif"],
)
def test_a_read_of_the_links_with_a_query_is_refused(query: str, writes: bool) -> None:
    with pytest.raises(RefusedRequestError, match="without a query"):
        _check("GET", "/api/v1/icons/origins" + query, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("content", [b"{}", b"null", b'{"name":"a.gif"}', b"x"])
def test_a_read_of_the_links_with_a_body_is_refused(
    content: bytes, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match="a read has a body"):
        _check("GET", "/api/v1/icons/origins", writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", _NOT_THE_LINKS)
def test_nothing_but_the_links_may_be_read(path: str, writes: bool) -> None:
    with pytest.raises(RefusedRequestError, match="only the links"):
        _check("GET", path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path",
    [*_CHANGING_PATHS, *_NOT_THE_LINKS, f"/api/v1/icons/origins?name={_SECRET}.gif"],
)
@pytest.mark.parametrize("method", ["GET", "PUT", "POST", "DELETE", "HEAD"])
def test_no_refusal_under_the_icons_shows_the_path_or_a_name(
    method: str, path: str, writes: bool
) -> None:
    try:
        _check(
            method,
            path,
            writes=writes,
            content=f'{{"name":"{_SECRET}.gif"}}'.encode(),
        )
    except RefusedRequestError as error:
        assert _SECRET not in str(error)
        assert "/" not in str(error)


def test_the_routes_of_the_icons_are_decided_on() -> None:
    by_feature = {route.feature: route for route in ROUTES if "/icons/" in route.path}

    assert sorted(by_feature) == ["F49", "F50", "F51", "F52"]
    assert {"F49", "F51", "F52"} <= REFUSED_FEATURES
    assert not {"F49", "F50", "F51", "F52"} & REVERSIBLE_FEATURES
    assert "F50" not in REFUSED_FEATURES
    assert by_feature["F50"].method in READ_METHODS


def test_a_feature_of_the_icons_that_is_made_reversible_is_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.hardware import transport

    monkeypatch.setattr(
        transport,
        "_WRITE_ROUTES",
        tuple(
            (route.method, transport._template_pattern(route.path), route.feature)
            for route in ROUTES
            if route.feature in {"F49", "F51", "F52"}
        ),
    )

    for method, path in [
        ("POST", "/api/v1/icons/rename"),
        ("PUT", "/api/v1/icons/origins"),
        ("DELETE", "/api/v1/icons/origins?name=a.gif"),
    ]:
        with pytest.raises(RefusedRequestError, match="the icons are never changed"):
            _check(method, path, writes=True, content=b"{}")


class _NeverCalled(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Fails the test if it is used."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("a refused request reached the transport")

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("a refused request reached the transport")


class _Recorder(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers every request and notes it."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(200, json={"icons": []})

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self.handle_request(request)


@pytest.mark.parametrize("writes", [False, True])
def test_the_changes_of_the_icons_send_nothing_with_the_client(writes: bool) -> None:
    transport = SafeTransport(_NeverCalled(), writes=writes)
    with AwtrixClient("clock.invalid", transport=transport) as client:
        with pytest.raises(RefusedRequestError):
            client.icons.rename(f"{_SECRET}.gif", "b.gif")
        with pytest.raises(RefusedRequestError):
            client.icons.set_origin(f"{_SECRET}.gif", "https://h/icons/", "a", "0" * 64)
        with pytest.raises(RefusedRequestError):
            client.icons.delete_origin(f"{_SECRET}.gif")


@pytest.mark.parametrize("writes", [False, True])
async def test_the_changes_of_the_icons_send_nothing_with_the_async_client(
    writes: bool,
) -> None:
    transport = SafeAsyncTransport(_NeverCalled(), writes=writes)
    async with AsyncAwtrixClient("clock.invalid", transport=transport) as client:
        with pytest.raises(RefusedRequestError):
            await client.icons.rename(f"{_SECRET}.gif", "b.gif")
        with pytest.raises(RefusedRequestError):
            await client.icons.set_origin(
                f"{_SECRET}.gif", "https://h/icons/", "a", "0" * 64
            )
        with pytest.raises(RefusedRequestError):
            await client.icons.delete_origin(f"{_SECRET}.gif")


@pytest.mark.parametrize("writes", [False, True])
def test_the_links_are_read_with_the_client(writes: bool) -> None:
    inner = _Recorder()
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=writes)
    ) as client:
        assert client.icons.origins() == []

    (request,) = inner.requests
    assert (request.method, request.url.raw_path) == ("GET", b"/api/v1/icons/origins")


@pytest.mark.parametrize("writes", [False, True])
async def test_the_links_are_read_with_the_async_client(writes: bool) -> None:
    inner = _Recorder()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        assert await client.icons.origins() == []

    (request,) = inner.requests
    assert (request.method, request.url.raw_path) == ("GET", b"/api/v1/icons/origins")
