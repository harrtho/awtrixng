"""Tests for what the safe transport does with the sounds of a script.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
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
_SECRET = "SECRET-SCRIPT-7731"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_REASON = "the scripts are never read or changed"
_DATA = b"ID3\x03\x00\x00\x00\x00\x00\x00"
_SOUND_PATHS = [
    "/api/v1/apps/script/clock/sounds",
    "/api/v1/apps/script/clock/sounds/",
    "/api/v1/apps/script/clock/sounds/boost",
    "/api/v1/apps/script/clock/sounds/boost.mp3",
    "/api/v1/apps/script/awtrixng-hw-clock/sounds",
    "/api/v1/apps/script/awtrixng-hw-clock/sounds/awtrixng-hw-boost",
    f"/api/v1/apps/script/{_SECRET}/sounds/{_SECRET}",
    "/api/v1/apps/script/clock/sounds?x=1",
]
_SPELLINGS = [
    "/API/V1/Apps/Script/clock/Sounds",
    "/api/v1/apps/SCRIPT/clock/sounds/boost",
    "/api/v1/apps/%73cript/clock/sounds",
    "/api/v1/apps/script/clock/%73ounds/boost",
    "/api/v1/apps/script/clock/sounds/%62oost",
    "/api/v1/apps/script/clock%2Fsounds",
    "/api/v1/apps/script/clock/sounds//boost",
    "/api/v1/apps/script/clock/sounds/./boost",
    "/api/v1/apps/script/clock/sounds/../sounds",
    "/api/v1//apps/script/clock/sounds",
    "/api/v1/apps/script//clock/sounds",
    "/api/v1/apps/%2573cript/clock/sounds",
]
_FEATURES = ["F60", "F61", "F62", "F63"]


def _check(
    method: str, path: str, *, writes: bool, content: bytes | None = None
) -> None:
    check_request(
        httpx.Request(method, f"{_HOST}{path}", content=content), writes=writes
    )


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


class _Recording(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers every request with success and keeps what it was asked."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, str]] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append((request.method, request.url.path))
        return httpx.Response(200, json={"ok": True})

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self.handle_request(request)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", _SOUND_PATHS)
def test_every_request_to_the_sounds_of_a_script_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=_DATA)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_sounds_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=_DATA)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_SOUND_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_sounds_shows_the_path_or_a_name(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(method, path.replace("clock", _SECRET), writes=writes, content=_DATA)

    assert _SECRET not in str(error.value)
    assert "/" not in str(error.value)
    assert "sound" not in str(error.value)


def test_the_routes_of_the_sounds_are_decided_on() -> None:
    by_feature = {
        route.feature: route for route in ROUTES if route.feature in _FEATURES
    }

    assert [(r.method, r.path) for r in by_feature.values()] == [
        ("GET", "/api/v1/apps/script/{name}/sounds"),
        ("POST", "/api/v1/apps/script/{name}/sounds"),
        ("DELETE", "/api/v1/apps/script/{name}/sounds/{sound}"),
        ("DELETE", "/api/v1/apps/script/{name}/sounds"),
    ]
    assert {"F61", "F62", "F63"} <= REFUSED_FEATURES
    assert not {"F61", "F62", "F63"} & REVERSIBLE_FEATURES
    assert "F60" in NEVER_READ_FEATURES
    assert not {"F60"} & (REFUSED_FEATURES | REVERSIBLE_FEATURES)


def test_the_list_of_the_sounds_is_not_among_the_routes_that_are_read() -> None:
    from tests.hardware import transport

    path = "/api/v1/apps/script/awtrixng-hw-x/sounds"

    assert not any(pattern.fullmatch(path) for pattern in transport._READ_ROUTES)


def test_the_routes_of_the_sounds_that_are_made_reversible_are_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.hardware import transport

    rows = tuple(
        (
            route.method,
            transport._template_pattern(
                route.path.replace("{sound}", f"{transport.NAME_PREFIX}x")
            ),
            route.feature,
        )
        for route in ROUTES
        if route.feature in {"F61", "F62", "F63"}
    )
    monkeypatch.setattr(transport, "_WRITE_ROUTES", rows)
    monkeypatch.setattr(
        transport,
        "_READ_ROUTES",
        (transport._template_pattern("/api/v1/apps/script/{name}/sounds"),),
    )

    for method, path in (
        ("GET", "/api/v1/apps/script/awtrixng-hw-x/sounds"),
        ("POST", "/api/v1/apps/script/awtrixng-hw-x/sounds"),
        ("DELETE", "/api/v1/apps/script/awtrixng-hw-x/sounds"),
        ("DELETE", "/api/v1/apps/script/awtrixng-hw-x/sounds/awtrixng-hw-x"),
    ):
        for writes in (False, True):
            with pytest.raises(RefusedRequestError, match=_REASON):
                _check(method, path, writes=writes, content=_DATA)


@pytest.mark.parametrize("writes", [False, True])
def test_no_call_for_the_sounds_reaches_the_transport_below(writes: bool) -> None:
    inner = _NeverCalled()
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=writes)
    ) as client:
        for name in ("clock", "awtrixng-hw-clock"):
            with pytest.raises(RefusedRequestError, match=_REASON):
                client.scripts.sounds.list(name)
            with pytest.raises(RefusedRequestError, match=_REASON):
                client.scripts.sounds.upload(name, _DATA, "boost")
            with pytest.raises(RefusedRequestError, match=_REASON):
                client.scripts.sounds.delete(name, "boost")
            with pytest.raises(RefusedRequestError, match=_REASON):
                client.scripts.sounds.delete_all(name)

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
async def test_no_call_for_the_sounds_reaches_the_transport_with_async(
    writes: bool,
) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        for name in ("clock", "awtrixng-hw-clock"):
            with pytest.raises(RefusedRequestError, match=_REASON):
                await client.scripts.sounds.list(name)
            with pytest.raises(RefusedRequestError, match=_REASON):
                await client.scripts.sounds.upload(name, _DATA, "boost")
            with pytest.raises(RefusedRequestError, match=_REASON):
                await client.scripts.sounds.delete(name, "boost")
            with pytest.raises(RefusedRequestError, match=_REASON):
                await client.scripts.sounds.delete_all(name)

    assert inner.calls == 0


@pytest.mark.parametrize("writes", [False, True])
def test_the_refusal_of_a_sounds_call_shows_neither_the_name_nor_the_data(
    writes: bool,
) -> None:
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(_NeverCalled(), writes=writes)
    ) as client:
        errors = []
        for call in (
            lambda: client.scripts.sounds.list(_SECRET),
            lambda: client.scripts.sounds.upload(_SECRET, _DATA, "boost"),
            lambda: client.scripts.sounds.delete(_SECRET, "boost"),
            lambda: client.scripts.sounds.delete_all(_SECRET),
        ):
            with pytest.raises(RefusedRequestError) as error:
                call()
            errors.append(error.value)

    for refusal in errors:
        assert _SECRET not in str(refusal)
        assert "/" not in str(refusal)


# A remove sends two requests, and only the first can pass the guard: the request
# that deletes the app of a name with the prefix of the tests is allowed with
# writes, while every request under /api/v1/apps/script is refused. A remove can
# be half done there, which is why no hardware test calls it.


def test_a_remove_with_writes_is_half_done_and_the_second_request_is_refused() -> None:
    inner = _Recording()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=True)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON),
    ):
        client.scripts.remove("awtrixng-hw-x")

    assert inner.requests == [("DELETE", "/api/v1/apps/awtrixng-hw-x")]


async def test_a_remove_with_writes_is_half_done_with_the_async_client() -> None:
    inner = _Recording()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=True)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON):
            await client.scripts.remove("awtrixng-hw-x")

    assert inner.requests == [("DELETE", "/api/v1/apps/awtrixng-hw-x")]


def test_a_remove_without_the_sounds_is_one_request_that_passes_with_writes() -> None:
    inner = _Recording()
    with AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=True)
    ) as client:
        client.scripts.remove("awtrixng-hw-x", sounds=False)

    assert inner.requests == [("DELETE", "/api/v1/apps/awtrixng-hw-x")]


@pytest.mark.parametrize("sounds", [True, False])
def test_a_remove_without_writes_sends_nothing(sounds: bool) -> None:
    inner = _NeverCalled()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=False)
        ) as client,
        pytest.raises(RefusedRequestError),
    ):
        client.scripts.remove("awtrixng-hw-x", sounds=sounds)

    assert inner.calls == 0


@pytest.mark.parametrize("sounds", [True, False])
async def test_a_remove_without_writes_sends_nothing_with_async(sounds: bool) -> None:
    inner = _NeverCalled()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=False)
    ) as client:
        with pytest.raises(RefusedRequestError):
            await client.scripts.remove("awtrixng-hw-x", sounds=sounds)

    assert inner.calls == 0


@pytest.mark.parametrize("name", ["clock", "Time", "awtrixng-hw"])
@pytest.mark.parametrize("sounds", [True, False])
def test_a_remove_of_a_name_without_the_prefix_sends_nothing(
    name: str, sounds: bool
) -> None:
    inner = _NeverCalled()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=True)
        ) as client,
        pytest.raises(RefusedRequestError),
    ):
        client.scripts.remove(name, sounds=sounds)

    assert inner.calls == 0
