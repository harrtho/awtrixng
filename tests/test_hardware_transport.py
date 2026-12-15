"""Tests for the transport that keeps the hardware tests from doing harm.

Nothing here opens a socket. The transport below the safety transport either
records what it is given or fails the test if it is called at all.
"""

import json
import logging
from collections.abc import Callable

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    Layout,
    LayoutBox,
    LayoutRegion,
    Notification,
    PushedApp,
)
from awtrixng._requests.apps import push_app, push_apps
from awtrixng._requests.base import Operation, encode_json
from awtrixng._requests.notifications import send_notification
from tests.hardware.transport import (
    NEVER_READ_FEATURES,
    READ_METHODS,
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
    check_request,
    normalize_path,
    safe_async_transport,
    safe_transport,
)
from tests.routes import ROUTES

_HOST = "http://clock.invalid"


def _concrete(path: str) -> str:
    """Return a path of a route with names of the tests and indicator 1."""
    return (
        path.replace("{id}", "1")
        .replace("{name}", "awtrixng-hw-test")
        .replace("{sound}", "awtrixng-hw-sound")
        .replace("/*", "/a.gif")
    )


_WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
# What can be undone, once for every route that the library has.
_WRITES = sorted(
    {
        (route.method, _concrete(route.path))
        for route in ROUTES
        if route.method not in READ_METHODS and route.feature in REVERSIBLE_FEATURES
    }
)
_READS = [
    "/api/v1/device",
    "/api/v1/version",
    "/version",
    "/api/v1/capabilities",
    "/api/v1/display",
    "/api/v1/display/screen",
    "/api/v1/apps",
    "/api/v1/settings",
    "/api/v1/settings/",
]
# Never allowed, whatever the options.
_REFUSED_PATHS = [
    "/api/v1/reboot",
    "/api/v1/system/reboot",
    "/api/v1/factory-reset",
    "/api/v1/factoryReset",
    "/api/v1/firmware",
    "/api/v1/firmware/upload",
    "/api/v1/update",
    "/api/v1/upload",
    "/api/v1/restore",
    "/api/v1/system",
    "/api/v1/secrets",
    "/api/v1/secrets/mqtt",
    "/api/v1/scripts",
    "/api/v1/script-host",
    "/api/v1/unknown",
    "/other",
    "/",
    "",
    "/versions",
]
# The same, written so that a check of the text could miss them.
_DISGUISED_PATHS = [
    "/api/v1/REBOOT",
    "/API/V1/Reboot",
    "/api/v1/reboot/",
    "/api/v1/reboot//",
    "/api/v1//reboot",
    "//api/v1/reboot",
    "/api/v1/./reboot",
    "/api/v1/%72eboot",
    "/api/v1/re%62oot",
    "/api/v1/%52EBOOT",
    "/api/v1/reboot?x=1",
    "/api/v1/reboot#x",
    "/api/v1/notifications/../reboot",
    "/api/v1/%2e%2e/%2e%2e/api/v1/reboot",
    "/api/v1/notifications/%2e%2e/reboot",
    "/api/v1/notifications%2f..%2freboot",
    "/api/v1/%252e%252e/reboot",
    "/api/v1/%2572eboot",
    "/api/v1\\reboot",
    "/api/v1/notifications/..\\reboot",
    "/api/v1/%73ecrets",
    "/%61pi/v1/update",
    "/api/v1/display/%0d%0areboot",
    "/api/v1/display%00",
]


def _request(method: str, path: str) -> httpx.Request:
    return httpx.Request(method, f"{_HOST}{path}")


_SHOW_PATH = "/api/v1/apps/active"
_SHOW = b'{"name": "awtrixng-hw-show", "fast": true}'
# The routes of moving between the apps, which take no body.
_MOVES = ["/api/v1/apps/next", "/api/v1/apps/previous"]


def _passes(method: str, path: str, *, writes: bool) -> bool:
    # What a change sends, which holds nothing that the checks refuse.
    content = b"{}" if method in ("POST", "PUT", "PATCH") else None
    if (method, path) == ("PUT", _SHOW_PATH):
        content = _SHOW
    elif method == "POST" and path in _MOVES:
        content = None
    elif method == "PUT" and path.endswith("/enabled"):
        content = b"true"
    try:
        check_request(
            httpx.Request(method, f"{_HOST}{path}", content=content), writes=writes
        )
    except RefusedRequestError:
        return False
    return True


class _Recorder(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers every request and notes it."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(200, json={"ok": True})

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self.handle_request(request)


class _NeverCalled(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Fails the test if it is used."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("a refused request reached the transport")

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("a refused request reached the transport")


async def _send(
    kind: str,
    inner: _Recorder | _NeverCalled,
    method: str,
    path: str,
    *,
    writes: bool,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """Send a request through the safety transport of the kind."""
    url = f"{_HOST}{path}"
    if kind == "sync":
        with httpx.Client(transport=SafeTransport(inner, writes=writes)) as client:
            return client.request(method, url, content=content, headers=headers)
    async with httpx.AsyncClient(
        transport=SafeAsyncTransport(inner, writes=writes)
    ) as async_client:
        return await async_client.request(method, url, content=content, headers=headers)


@pytest.fixture(params=["sync", "async"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("/api/v1/device", "/api/v1/device"),
        ("/API/V1/Device/", "/api/v1/device"),
        ("//api//v1///device", "/api/v1/device"),
        ("/api/v1/device?x=/y", "/api/v1/device"),
        (b"/api/v1/device?x=1", "/api/v1/device"),
        ("/api/v1/%64evice", "/api/v1/device"),
        ("/api/v1/x/../device", "/api/v1/device"),
        ("/api/v1/x/%2E%2E/device", "/api/v1/device"),
        ("/../../api/v1/device", "/api/v1/device"),
        ("/api\\v1\\device", "/api/v1/device"),
        ("/api/v1/%2564evice", "/api/v1/device"),
        ("", "/"),
    ],
)
def test_a_path_is_normalized(raw: str | bytes, expected: str) -> None:
    assert normalize_path(raw) == expected


@pytest.mark.parametrize("raw", ["/a%0ab", "/a\x00b", "/a%00", "/%252525252525252e"])
def test_a_path_that_cannot_be_read_safely_is_an_error(raw: str) -> None:
    with pytest.raises(ValueError, match="path"):
        normalize_path(raw)


@pytest.mark.parametrize("path", _READS)
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("writes", [False, True])
def test_reading_is_always_allowed(method: str, path: str, writes: bool) -> None:
    assert _passes(method, path, writes=writes)


@pytest.mark.parametrize(("method", "path"), _WRITES)
def test_changes_are_refused_while_only_reading_is_allowed(
    method: str, path: str
) -> None:
    assert not _passes(method, path, writes=False)


@pytest.mark.parametrize("path", _READS)
@pytest.mark.parametrize("method", [*_WRITE_METHODS, "OPTIONS", "TRACE", "CONNECT"])
def test_no_other_method_than_reading_passes_without_writes(
    method: str, path: str
) -> None:
    assert not _passes(method, path, writes=False)


@pytest.mark.parametrize(("method", "path"), _WRITES)
def test_the_routes_of_reversible_changes_are_allowed_with_writes(
    method: str, path: str
) -> None:
    assert _passes(method, path, writes=True)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PUT", "/API/V1/Indicators/1/"),
        ("PUT", "/api/v1//indicators/2"),
        ("DELETE", "/api/v1/apps/AwtrixNG-HW-Test"),
        ("PUT", "/api/v1/apps/pushed/%61wtrixng-hw-x"),
        ("PATCH", "/api/v1/display?x=1"),
        ("POST", "/api/v1/notifications"),
    ],
)
def test_allowed_routes_are_found_whatever_their_spelling(
    method: str, path: str
) -> None:
    assert _passes(method, path, writes=True)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        # Another method than the one of the route.
        ("PUT", "/api/v1/display"),
        ("DELETE", "/api/v1/display"),
        ("POST", "/api/v1/indicators/1"),
        ("PATCH", "/api/v1/apps/pushed/x"),
        ("POST", "/api/v1/display/moodlight"),
        # No name, or a path below the route.
        ("DELETE", "/api/v1/apps"),
        ("DELETE", "/api/v1/apps/"),
        ("PUT", "/api/v1/indicators"),
        ("PUT", "/api/v1/indicators/1/extra"),
        ("DELETE", "/api/v1/apps/x/y"),
        # A route that nothing in the library uses.
        ("POST", "/api/v1/display/screen"),
        ("PUT", "/api/v1/device"),
        ("POST", "/api/v1/apps"),
        ("PUT", "/api/v1/apps"),
    ],
)
def test_changes_that_are_not_on_the_list_are_refused_with_writes(
    method: str, path: str
) -> None:
    assert not _passes(method, path, writes=True)


@pytest.mark.parametrize("path", [*_REFUSED_PATHS, *_DISGUISED_PATHS])
@pytest.mark.parametrize("method", ["GET", "HEAD", *_WRITE_METHODS])
@pytest.mark.parametrize("writes", [False, True])
def test_what_cannot_be_undone_is_always_refused(
    method: str, path: str, writes: bool
) -> None:
    assert not _passes(method, path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path", ["/api/v1/notifications", "/api/v1/indicators/1", "/api/v1"]
)
def test_only_the_routes_of_the_library_are_read(path: str, writes: bool) -> None:
    assert not _passes("GET", path, writes=writes)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        # An app of the user, a built-in app, a name that is not ours.
        ("DELETE", "/api/v1/apps/weather"),
        ("DELETE", "/api/v1/apps/Time"),
        ("DELETE", "/api/v1/apps/%54ime"),
        ("DELETE", "/api/v1/apps/awtrixng"),
        ("DELETE", "/api/v1/apps/awtrixng-hw"),
        ("DELETE", "/api/v1/apps/awtrixng-hw-"),
        ("DELETE", "/api/v1/apps/xawtrixng-hw-a"),
        ("DELETE", "/api/v1/apps/awtrixng-hw-a/../time"),
        ("DELETE", "/api/v1/apps/awtrixng-hw-a%2f..%2ftime"),
        ("PUT", "/api/v1/apps/pushed/weather"),
        ("PUT", "/api/v1/apps/pushed/TIME"),
        ("PUT", "/api/v1/apps/pushed/%41ctive"),
        ("DELETE", "/api/v1/notifications/doorbell"),
        ("DELETE", "/api/v1/notifications/active"),
        ("DELETE", "/api/v1/notifications/Active"),
        ("DELETE", "/api/v1/notifications/%41ctive/"),
        ("DELETE", "/api/v1/notifications/./active"),
        # The indicator is a number.
        ("PUT", "/api/v1/indicators/x"),
        ("PUT", "/api/v1/indicators/1a"),
        ("DELETE", "/api/v1/indicators/%2f"),
        # A word that cannot be undone, inside of a name of ours.
        ("DELETE", "/api/v1/apps/awtrixng-hw-update"),
        ("PUT", "/api/v1/apps/pushed/awtrixng-hw-reset"),
    ],
)
def test_only_the_names_of_the_tests_may_be_changed(method: str, path: str) -> None:
    assert not _passes(method, path, writes=True)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("DELETE", "/api/v1/apps/awtrixng-hw-a"),
        ("DELETE", "/api/v1/apps/AWTRIXNG-HW-A"),
        ("DELETE", "/api/v1/apps/awtrixng%2dhw-a"),
        ("PUT", "/api/v1/apps/pushed/awtrixng-hw-many"),
        ("DELETE", "/api/v1/notifications/awtrixng-hw-note"),
        ("PUT", "/api/v1/indicators/3"),
    ],
)
def test_the_names_of_the_tests_may_be_changed(method: str, path: str) -> None:
    assert _passes(method, path, writes=True)


def _request_with(
    method: str,
    path: str,
    *,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Request:
    return httpx.Request(method, f"{_HOST}{path}", content=content, headers=headers)


_QUIET = b'{"text": "x", "name": "awtrixng-hw-a"}'
_BODIES = [
    b'{"sound": "x"}',
    b'{"text": "x", "Sound": {"x": 1}}',
    b'{"wakeup": true}',
    b'{"text": "x", "WakeUp": false}',
    b'{"draw": [{"dc": {"sound": 1}}]}',
    b'[{"text": "x"}, {"text": "y", "sound": "z"}]',
    b'[[{"wakeup": true}]]',
    b'{"sound": null}',
    b"",
    b"not json",
    b"\xff\xfe",
]
_BODY_ROUTES = [
    ("POST", "/api/v1/notifications"),
    ("PUT", "/api/v1/apps/pushed/awtrixng-hw-a"),
]


@pytest.mark.parametrize(("method", "path"), _BODY_ROUTES)
@pytest.mark.parametrize("content", _BODIES)
def test_a_body_with_a_sound_or_a_wake_up_is_refused(
    method: str, path: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        check_request(_request_with(method, path, content=content), writes=True)


@pytest.mark.parametrize(("method", "path"), _BODY_ROUTES)
@pytest.mark.parametrize("content", [_QUIET, b'{"text": "sound"}'])
def test_a_body_without_a_sound_is_passed(
    method: str, path: str, content: bytes
) -> None:
    check_request(_request_with(method, path, content=content), writes=True)


def _layout() -> Layout:
    box = LayoutBox(x=0, y=0, width=52, height=16)
    return Layout(regions=[LayoutRegion(id="a", box=box, text="Hi")])


def _layout_body(operation: Operation[None]) -> bytes:
    return encode_json(operation.json_body)


_LAYOUT_APP = _layout_body(push_app("awtrixng-hw-a", PushedApp(layout=_layout())))
_LAYOUT_APPS = _layout_body(
    push_apps("awtrixng-hw-a", [PushedApp(layout=_layout()), PushedApp(text="x")])
)
_LAYOUT_NOTE = _layout_body(
    send_notification(Notification(layout=_layout(), name="awtrixng-hw-a"))
)


@pytest.mark.parametrize(
    ("method", "path", "content"),
    [
        ("PUT", "/api/v1/apps/pushed/awtrixng-hw-a", _LAYOUT_APP),
        ("PUT", "/api/v1/apps/pushed/awtrixng-hw-a", _LAYOUT_APPS),
        ("POST", "/api/v1/notifications", _LAYOUT_NOTE),
    ],
)
def test_a_layout_of_the_tests_is_passed(
    method: str, path: str, content: bytes
) -> None:
    check_request(_request_with(method, path, content=content), writes=True)


@pytest.mark.parametrize(
    ("method", "path", "content"),
    [
        ("PUT", "/api/v1/apps/pushed/other", _LAYOUT_APP),
        ("PUT", "/api/v1/apps/pushed/a", _LAYOUT_APPS),
    ],
)
def test_a_layout_under_a_name_without_the_prefix_is_refused(
    method: str, path: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        check_request(_request_with(method, path, content=content), writes=True)


@pytest.mark.parametrize("key", ["sound", "wakeup"])
@pytest.mark.parametrize(
    "template",
    [
        b'{"layout": {"version": 1, "regions": [], "%s": 1}}',
        b'{"layout": {"version": 1, "regions": [{"id": "a", "%s": 1}]}}',
        b'{"layout": {"version": 1}, "%s": 1}',
    ],
)
def test_a_sound_or_a_wake_up_beside_or_inside_a_layout_is_refused(
    key: str, template: bytes
) -> None:
    content = template % key.encode()

    for method, path in _BODY_ROUTES:
        with pytest.raises(RefusedRequestError, match="sound or a wake-up"):
            check_request(_request_with(method, path, content=content), writes=True)


_NOT_OBJECTS = [
    b"null",
    b"1",
    b'"x"',
    b"true",
    b"NaN",
    b"-Infinity",
    b'{"text": NaN}',
    b'{"text": [Infinity]}',
    b"[]",
    b"[1]",
    b'[{"text": "x"}, null]',
    b'[[{"text": "x"}]]',
]
# Repeated keys: a reader that keeps the last one would miss the first.
_REPEATED_KEYS = [
    b'{"draw": {"sound": 1}, "draw": 1}',
    b'{"a": {"wakeup": true}, "a": {}}',
    b'{"sound": 1, "sound": 2}',
    b'[{"x": {"sound": 1}, "x": 0}]',
    b'{"x": [{"y": {"wakeup": 1}, "y": 0}], "x": 1}',
]


@pytest.mark.parametrize(("method", "path"), _BODY_ROUTES)
@pytest.mark.parametrize("content", _NOT_OBJECTS)
def test_a_body_that_is_no_object_is_refused(
    method: str, path: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        check_request(_request_with(method, path, content=content), writes=True)


@pytest.mark.parametrize(("method", "path"), _BODY_ROUTES)
@pytest.mark.parametrize("content", _REPEATED_KEYS)
def test_a_repeated_key_cannot_hide_a_sound(
    method: str, path: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        check_request(_request_with(method, path, content=content), writes=True)


def test_a_list_of_objects_is_for_the_list_of_apps_only() -> None:
    body = b'[{"text": "x"}, {"text": "y"}]'

    check_request(
        _request_with("PUT", "/api/v1/apps/pushed/awtrixng-hw-a", content=body),
        writes=True,
    )
    with pytest.raises(RefusedRequestError, match="not an object"):
        check_request(
            _request_with("POST", "/api/v1/notifications", content=body), writes=True
        )


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Encoding": "gzip"},
        {"content-encoding": "identity"},
        {"Transfer-Encoding": "chunked"},
    ],
)
@pytest.mark.parametrize(("method", "path"), _BODY_ROUTES)
def test_a_body_with_a_coding_is_refused(
    method: str, path: str, headers: dict[str, str]
) -> None:
    request = _request_with(method, path, content=_QUIET, headers=headers)

    with pytest.raises(RefusedRequestError, match="coding"):
        check_request(request, writes=True)


def test_a_body_that_is_not_read_yet_is_refused() -> None:
    request = httpx.Request(
        "POST", f"{_HOST}/api/v1/notifications", content=iter([b"{}"])
    )

    with pytest.raises(RefusedRequestError):
        check_request(request, writes=True)


@pytest.mark.parametrize("method", ["GET", "HEAD"])
@pytest.mark.parametrize("content", [b"x", b"{}", b"DELETE /api/v1/apps/x"])
def test_a_read_with_a_body_is_refused(method: str, content: bytes) -> None:
    for writes in (False, True):
        with pytest.raises(RefusedRequestError, match="body"):
            check_request(
                _request_with(method, "/api/v1/device", content=content),
                writes=writes,
            )


@pytest.mark.parametrize(
    "header",
    [
        "X-HTTP-Method-Override",
        "x-http-method",
        "X-Method-Override",
        "X-Original-Method",
    ],
)
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/device"),
        ("POST", "/api/v1/notifications"),
        ("PATCH", "/api/v1/display"),
    ],
)
@pytest.mark.parametrize("writes", [False, True])
def test_a_header_that_overrides_the_method_is_refused(
    header: str, method: str, path: str, writes: bool
) -> None:
    request = _request_with(
        method,
        path,
        content=b"{}" if method == "POST" else None,
        headers={header: "DELETE"},
    )

    with pytest.raises(RefusedRequestError, match="overridden"):
        check_request(request, writes=writes)


_CLIP_PATHS = [
    "/api/v1/audio/clip",
    "/api/v1/audio/clip/",
    "/API/V1/Audio/Clip",
    "/api/v1//audio/clip",
    "/api/v1/audio/%63lip",
    "/api/v1/audio/./clip",
    "/api/v1/apps/../audio/clip",
]
_CLIPS = [
    ("audio/wav", b"RIFF\x24\x00\x00\x00WAVEfmt "),
    ("audio/mpeg", b"ID3\x04\x00\x00\x00\x00\x00\x00"),
    ("audio/mpeg", b"\xff\xfb\x90\x00"),
    ("application/octet-stream", b"OggS\x00"),
    ("application/json", b"{}"),
]


@pytest.mark.parametrize("path", _CLIP_PATHS)
@pytest.mark.parametrize(("content_type", "content"), _CLIPS)
@pytest.mark.parametrize("writes", [False, True])
def test_playing_a_clip_is_refused_with_every_option(
    path: str, content_type: str, content: bytes, writes: bool
) -> None:
    request = _request_with(
        "POST", path, content=content, headers={"Content-Type": content_type}
    )

    with pytest.raises(RefusedRequestError):
        check_request(request, writes=writes)


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("writes", [False, True])
def test_playing_a_clip_is_refused_with_another_method(
    method: str, writes: bool
) -> None:
    request = _request_with(method, "/api/v1/audio/clip", content=_CLIPS[0][1])

    with pytest.raises(RefusedRequestError):
        check_request(request, writes=writes)


def test_playing_a_clip_is_decided_on_as_refused() -> None:
    assert "F35" in REFUSED_FEATURES
    assert "F35" not in REVERSIBLE_FEATURES


async def test_playing_a_clip_does_not_reach_the_transport_below(kind: str) -> None:
    for writes in (False, True):
        with pytest.raises(RefusedRequestError):
            await _send(
                kind,
                _NeverCalled(),
                "POST",
                "/api/v1/audio/clip",
                writes=writes,
                content=_CLIPS[0][1],
                headers={"Content-Type": "audio/wav"},
            )


async def test_bodies_and_headers_are_checked_for_both_clients(kind: str) -> None:
    refused: list[tuple[str, str, dict[str, bytes | dict[str, str]]]] = [
        ("POST", "/api/v1/notifications", {"content": b'{"sound": "x"}'}),
        ("PUT", "/api/v1/apps/pushed/awtrixng-hw-a", {"content": b'[{"wakeup": 1}]'}),
        ("GET", "/api/v1/device", {"content": b"x"}),
        ("GET", "/api/v1/device", {"headers": {"X-HTTP-Method": "DELETE"}}),
        ("DELETE", "/api/v1/notifications/active", {}),
        ("DELETE", "/api/v1/apps/time", {}),
    ]
    for method, path, extra in refused:
        with pytest.raises(RefusedRequestError):
            await _send(
                kind,
                _NeverCalled(),
                method,
                path,
                writes=True,
                content=extra.get("content"),  # type: ignore[arg-type]
                headers=extra.get("headers"),  # type: ignore[arg-type]
            )
    inner = _Recorder()

    await _send(
        kind, inner, "POST", "/api/v1/notifications", writes=True, content=_QUIET
    )

    assert len(inner.requests) == 1


def test_the_query_is_not_part_of_the_path() -> None:
    assert _passes("GET", "/api/v1/device?next=/api/v1/reboot", writes=False)
    assert not _passes("GET", "/api/v1/reboot?next=/api/v1/device", writes=False)


def test_every_route_that_changes_something_has_been_decided_on() -> None:
    changing = {route.feature for route in ROUTES if route.method not in READ_METHODS}

    # A new route is not allowed until it is added to REVERSIBLE_FEATURES, and
    # this fails until it is, or until the feature is listed as refused.
    assert changing == REVERSIBLE_FEATURES | REFUSED_FEATURES
    assert not REVERSIBLE_FEATURES & REFUSED_FEATURES


def test_the_routes_of_the_library_are_not_all_refused_as_dangerous() -> None:
    # A forbidden word in a route would make the list above refuse it.
    for route in ROUTES:
        allowed = route.method in READ_METHODS or route.feature in REVERSIBLE_FEATURES
        path = _concrete(route.path)
        if route.feature == "F48":
            # Only a flat file of three folders may be read, see the guard.
            allowed = path.startswith(("/ICONS/", "/MELODIES/", "/PALETTES/"))
        if route.feature == "F53" or route.feature in NEVER_READ_FEATURES:
            # What a script holds or shares is never read, see the guard.
            allowed = False
        assert _passes(route.method, path, writes=True) is allowed, route


async def test_a_refused_request_does_not_reach_the_transport_below(kind: str) -> None:
    for method, path in [("POST", "/api/v1/reboot"), ("PUT", "/api/v1/display")]:
        with pytest.raises(RefusedRequestError):
            await _send(kind, _NeverCalled(), method, path, writes=True)
    with pytest.raises(RefusedRequestError):
        await _send(kind, _NeverCalled(), "PATCH", "/api/v1/display", writes=False)


async def test_an_allowed_request_is_passed_on_unchanged(kind: str) -> None:
    inner = _Recorder()

    response = await _send(kind, inner, "GET", "/api/v1/device?x=1", writes=False)
    await _send(kind, inner, "PATCH", "/api/v1/display", writes=True)

    assert response.json() == {"ok": True}
    assert [(r.method, r.url.raw_path) for r in inner.requests] == [
        ("GET", b"/api/v1/device?x=1"),
        ("PATCH", b"/api/v1/display"),
    ]


async def test_the_transport_below_is_closed_with_the_client(kind: str) -> None:
    closed: list[str] = []

    class Closing(_Recorder):
        def close(self) -> None:
            closed.append("sync")

        async def aclose(self) -> None:
            closed.append("async")

    await _send(kind, Closing(), "GET", "/version", writes=False)

    assert closed == [kind]


async def test_a_refusal_logs_nothing_and_names_no_host(
    kind: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    with pytest.raises(RefusedRequestError) as error:
        await _send(
            kind,
            _NeverCalled(),
            "POST",
            "/api/v1/reboot",
            writes=True,
        )

    assert "clock.invalid" not in str(error.value)
    assert "POST /api/v1/reboot" in str(error.value)
    assert [
        r for r in caplog.records if "authorization" in r.getMessage().lower()
    ] == []


def test_a_client_with_a_login_is_stopped_before_it_sends() -> None:
    inner = _Recorder()
    with (
        AwtrixClient(
            "clock.invalid",
            username="admin",
            password="secret",
            transport=SafeTransport(inner, writes=False),
        ) as clock,
        pytest.raises(RefusedRequestError),
    ):
        clock.display.off()

    assert inner.requests == []


async def test_both_clients_stop_a_change_before_it_is_sent() -> None:
    inner = _Recorder()
    sync_client = AwtrixClient(
        "clock.invalid", transport=SafeTransport(inner, writes=False)
    )
    async_client = AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=False)
    )

    with sync_client, pytest.raises(RefusedRequestError):
        sync_client.indicators.clear(1)
    async with async_client:
        with pytest.raises(RefusedRequestError):
            await async_client.indicators.clear(1)

    assert inner.requests == []


@pytest.mark.parametrize("writes", [False, True])
async def test_the_transports_over_the_network_refuse_before_connecting(
    kind: str, writes: bool
) -> None:
    # Refused, so the transport below is never asked to connect.
    factory: Callable[..., httpx.BaseTransport | httpx.AsyncBaseTransport] = (
        safe_transport if kind == "sync" else safe_async_transport
    )
    transport = factory(writes=writes)
    request = _request("POST", "/api/v1/reboot")

    with pytest.raises(RefusedRequestError):
        if isinstance(transport, httpx.BaseTransport):
            transport.handle_request(request)
        else:
            await transport.handle_async_request(request)
    if isinstance(transport, httpx.BaseTransport):
        transport.close()
    else:
        await transport.aclose()


def _show(content: bytes, *, method: str = "PUT", path: str = _SHOW_PATH) -> None:
    check_request(_request_with(method, path, content=content), writes=True)


def test_an_app_of_the_tests_may_be_shown() -> None:
    _show(_SHOW)
    _show(b'{"fast": false, "name": "awtrixng-hw-x"}')
    _show(b'{"name": "AWTRIXNG-HW-Show", "fast": false}')


@pytest.mark.parametrize("path", _MOVES)
def test_moving_to_the_next_or_the_previous_app_is_allowed(path: str) -> None:
    check_request(_request_with("POST", path), writes=True)


@pytest.mark.parametrize("path", [_SHOW_PATH, *_MOVES])
def test_showing_and_moving_are_refused_while_only_reading_is_allowed(
    path: str,
) -> None:
    method = "PUT" if path == _SHOW_PATH else "POST"
    content = _SHOW if path == _SHOW_PATH else None

    with pytest.raises(RefusedRequestError, match="only reading"):
        check_request(_request_with(method, path, content=content), writes=False)


@pytest.mark.parametrize(
    "name",
    [
        "Time",
        "Date",
        "weather",
        "awtrixng",
        "awtrixng-hw",
        "awtrixng-hw-",
        "xawtrixng-hw-a",
        " awtrixng-hw-a",
        "%61wtrixng-hw-a",
        "awtrixng%2dhw-a",
        "",
    ],
)
def test_an_app_that_is_not_one_of_the_tests_is_not_shown(name: str) -> None:
    body = json.dumps({"name": name, "fast": True}).encode()

    with pytest.raises(RefusedRequestError, match="app of the tests"):
        _show(body)


@pytest.mark.parametrize(
    "content",
    [
        b'{"name": "awtrixng-hw-a"}',
        b'{"fast": true}',
        b"{}",
        b'{"name": "awtrixng-hw-a", "fast": true, "extra": 1}',
        b'{"name": "awtrixng-hw-a", "fast": true, "sound": "x"}',
        b'{"name": "awtrixng-hw-a", "Fast": true}',
        b'{"Name": "awtrixng-hw-a", "fast": true}',
        b'{"name": "awtrixng-hw-a", "name": "awtrixng-hw-b"}',
        b'{"name": "awtrixng-hw-a", "fast": true, "fast": false}',
        b'{"name": "Time", "name": "awtrixng-hw-a", "fast": true}',
    ],
)
def test_a_body_to_show_must_have_exactly_name_and_fast(content: bytes) -> None:
    with pytest.raises(RefusedRequestError):
        _show(content)


@pytest.mark.parametrize("fast", ["1", "0", '"true"', '"false"', "null", "[]", "2.5"])
def test_fast_must_be_a_bool(fast: str) -> None:
    content = f'{{"name": "awtrixng-hw-a", "fast": {fast}}}'.encode()

    with pytest.raises(RefusedRequestError, match="fast"):
        _show(content)


@pytest.mark.parametrize("name", ["1", "null", "true", "[]", '{"a": 1}', "5.5"])
def test_the_name_to_show_must_be_text(name: str) -> None:
    content = f'{{"name": {name}, "fast": true}}'.encode()

    with pytest.raises(RefusedRequestError):
        _show(content)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"1",
        b'"awtrixng-hw-a"',
        b"awtrixng-hw-a",
        b"[]",
        b"not json",
        b'[{"name": "awtrixng-hw-a", "fast": true}]',
    ],
)
def test_a_body_to_show_must_be_an_object(content: bytes) -> None:
    with pytest.raises(RefusedRequestError):
        _show(content)


@pytest.mark.parametrize("path", _MOVES)
@pytest.mark.parametrize(
    "content", [b"{}", b"null", b"x", b'{"name": "awtrixng-hw-a", "fast": true}']
)
def test_a_body_on_next_or_previous_is_refused(path: str, content: bytes) -> None:
    with pytest.raises(RefusedRequestError, match="no body"):
        _show(content, method="POST", path=path)


def test_a_body_that_is_not_read_yet_is_refused_on_next() -> None:
    request = httpx.Request("POST", f"{_HOST}/api/v1/apps/next", content=iter([b"{}"]))

    with pytest.raises(RefusedRequestError):
        check_request(request, writes=True)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        *[
            (method, _SHOW_PATH)
            for method in ("GET", "HEAD", "POST", "PATCH", "DELETE")
        ],
        *[(method, path) for path in _MOVES for method in ("GET", "PUT", "DELETE")],
        ("PUT", "/api/v1/apps/next"),
        ("PATCH", "/api/v1/apps/previous"),
        ("PUT", "/api/v1/apps/next/"),
        ("POST", "/api/v1/apps/active"),
        ("POST", "/api/v1/apps/next/x"),
        ("POST", "/api/v1/apps"),
    ],
)
def test_showing_and_moving_are_refused_with_another_method_or_path(
    method: str, path: str
) -> None:
    content = None if method in ("GET", "HEAD", "DELETE") else _SHOW

    with pytest.raises(RefusedRequestError):
        check_request(_request_with(method, path, content=content), writes=True)


@pytest.mark.parametrize(
    ("method", "path", "content"),
    [
        ("PUT", _SHOW_PATH, b'{"name": "Time", "fast": true}'),
        ("PUT", _SHOW_PATH, b'{"name": "awtrixng-hw-a"}'),
        ("PUT", _SHOW_PATH, b'{"name": "awtrixng-hw-a", "fast": 1}'),
        ("PUT", _SHOW_PATH, b"null"),
        ("POST", "/api/v1/apps/next", b"{}"),
        ("POST", "/api/v1/apps/previous", b"{}"),
        ("PUT", "/api/v1/apps/next", None),
        ("DELETE", _SHOW_PATH, None),
    ],
)
async def test_showing_and_moving_that_are_refused_do_not_reach_the_transport_below(
    kind: str, method: str, path: str, content: bytes | None
) -> None:
    with pytest.raises(RefusedRequestError):
        await _send(kind, _NeverCalled(), method, path, writes=True, content=content)


async def test_showing_and_moving_that_are_allowed_are_passed_on(kind: str) -> None:
    inner = _Recorder()

    await _send(kind, inner, "PUT", _SHOW_PATH, writes=True, content=_SHOW)
    await _send(kind, inner, "POST", "/api/v1/apps/next", writes=True)
    await _send(kind, inner, "POST", "/api/v1/apps/previous", writes=True)

    assert [(r.method, r.url.raw_path) for r in inner.requests] == [
        ("PUT", b"/api/v1/apps/active"),
        ("POST", b"/api/v1/apps/next"),
        ("POST", b"/api/v1/apps/previous"),
    ]
    assert inner.requests[0].content == _SHOW


@pytest.mark.parametrize(
    "name",
    [
        "awtrixng-hw-reboot",
        "awtrixng-hw-update",
        "AWTRIXNG-HW-Reset",
        "awtrixng-hw-ota",
    ],
)
def test_a_name_with_a_refused_word_is_not_shown(name: str) -> None:
    body = json.dumps({"name": name, "fast": True}).encode()

    with pytest.raises(RefusedRequestError, match="app of the tests"):
        _show(body)


@pytest.mark.parametrize(
    "name", ["awtrixng-hw-a\nb", "awtrixng-hw-a\x00", "awtrixng-hw-\x7f"]
)
def test_a_name_with_a_control_character_is_not_shown(name: str) -> None:
    body = json.dumps({"name": name, "fast": True}).encode()

    with pytest.raises(RefusedRequestError, match="app of the tests"):
        _show(body)


@pytest.mark.parametrize("path", [_SHOW_PATH, *_MOVES])
@pytest.mark.parametrize("query", ["?x=1", "?", "?name=awtrixng-hw-a"])
def test_a_query_on_showing_is_refused(path: str, query: str) -> None:
    method = "PUT" if path == _SHOW_PATH else "POST"
    content = _SHOW if path == _SHOW_PATH else None

    with pytest.raises(RefusedRequestError, match="query"):
        check_request(_request_with(method, path + query, content=content), writes=True)


@pytest.mark.parametrize("path", [_SHOW_PATH, "/api/v1/notifications"])
def test_a_body_that_is_nested_too_deeply_is_refused(path: str) -> None:
    method = "PUT" if path == _SHOW_PATH else "POST"
    content = b"[" * 100_000 + b"]" * 100_000

    # Python before 3.14 gives up on this body (RecursionError), so it is "not
    # JSON that can be read"; 3.14 reads it as an array, which is "not an object".
    with pytest.raises(RefusedRequestError, match=r"JSON|not an object"):
        check_request(_request_with(method, path, content=content), writes=True)


@pytest.mark.parametrize("path", _MOVES)
@pytest.mark.parametrize("length", ["5", "1", " 7 ", "x"])
def test_a_length_without_content_on_next_or_previous_is_refused(
    path: str, length: str
) -> None:
    request = _request_with("POST", path, headers={"Content-Length": length})

    with pytest.raises(RefusedRequestError, match="no body"):
        check_request(request, writes=True)


@pytest.mark.parametrize("path", _MOVES)
def test_a_length_of_zero_on_next_or_previous_is_passed(path: str) -> None:
    check_request(
        _request_with("POST", path, headers={"Content-Length": "0"}), writes=True
    )


_ENABLED_PATH = "/api/v1/apps/awtrixng-hw-sw/enabled"


def _switch(
    content: bytes | None,
    *,
    path: str = _ENABLED_PATH,
    method: str = "PUT",
    writes: bool = True,
    headers: dict[str, str] | None = None,
) -> None:
    check_request(
        _request_with(method, path, content=content, headers=headers), writes=writes
    )


@pytest.mark.parametrize("content", [b"true", b"false", b" false ", b"\ttrue\n"])
def test_an_app_of_the_tests_is_switched_with_a_bool(content: bytes) -> None:
    _switch(content)


@pytest.mark.parametrize("content", [b"true", b"false"])
def test_switching_an_app_needs_writes(content: bytes) -> None:
    with pytest.raises(RefusedRequestError, match="only reading"):
        _switch(content, writes=False)


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/apps/Time/enabled",
        "/api/v1/apps/Date/enabled",
        "/api/v1/apps/owner-app/enabled",
        "/api/v1/apps/awtrixng-hw/enabled",
        "/api/v1/apps/xawtrixng-hw-a/enabled",
        "/api/v1/apps/%41wtrixng-hw/enabled",
        "/api/v1/apps/awtrixng-hw-a/b/enabled",
        "/api/v1/apps/awtrixng-hw-a/../Time/enabled",
        "/api/v1/apps/awtrixng-hw-a%2f..%2fTime/enabled",
        "/api/v1/apps/awtrixng-hw-a/enabled/x",
        "/api/v1/apps/active/enabled",
        "/api/v1/apps/order/enabled",
        "/api/v1/apps/awtrixng-hw-a/enabled2",
    ],
)
def test_only_an_app_of_the_tests_is_switched(path: str) -> None:
    with pytest.raises(RefusedRequestError):
        _switch(b"true", path=path)


@pytest.mark.parametrize(
    "content",
    [
        b"1",
        b"0",
        b'"true"',
        b'"false"',
        b"null",
        b"{}",
        b"[]",
        b"[true]",
        b'{"enabled": true}',
        b"",
        b"NaN",
        b"not json",
        b"tru",
        b"true false",
        b"\xff\xfe",
        b"1.0",
        b"Infinity",
        b"-Infinity",
        b"\xef\xbb\xbftrue",
        "true".encode("utf-16"),
        "true".encode("utf-16-le"),
        "false".encode("utf-16-be"),
        "true".encode("utf-32"),
        b"[" * 100000 + b"]" * 100000,
    ],
)
def test_the_body_that_switches_an_app_must_be_exactly_a_bool(content: bytes) -> None:
    with pytest.raises(RefusedRequestError):
        _switch(content)


def test_a_body_that_is_not_read_yet_is_refused_when_switching() -> None:
    request = httpx.Request("PUT", f"{_HOST}{_ENABLED_PATH}", content=iter([b"true"]))

    with pytest.raises(RefusedRequestError):
        check_request(request, writes=True)


@pytest.mark.parametrize("query", ["?x=1", "?", "?enabled=true"])
def test_switching_an_app_takes_no_query(query: str) -> None:
    with pytest.raises(RefusedRequestError, match="no query"):
        _switch(b"true", path=_ENABLED_PATH + query)


@pytest.mark.parametrize(
    "headers",
    [
        {"content-encoding": "gzip"},
        {"transfer-encoding": "chunked"},
        {"x-http-method-override": "DELETE"},
        {"X-Method-Override": "POST"},
    ],
)
def test_a_header_that_hides_the_request_is_refused_when_switching(
    headers: dict[str, str],
) -> None:
    with pytest.raises(RefusedRequestError):
        _switch(b"true", headers=headers)


@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "PATCH", "DELETE"])
def test_switching_is_refused_with_another_method(method: str) -> None:
    content = None if method in ("GET", "HEAD", "DELETE") else b"true"

    with pytest.raises(RefusedRequestError):
        _switch(content, method=method)


async def test_a_switch_reaches_the_transport_below_unchanged(kind: str) -> None:
    inner = _Recorder()

    await _send(kind, inner, "PUT", _ENABLED_PATH, writes=True, content=b"false")

    assert len(inner.requests) == 1
    assert inner.requests[0].content == b"false"
    assert inner.requests[0].url.path == _ENABLED_PATH


async def test_a_refused_switch_does_not_reach_the_transport_below(kind: str) -> None:
    for path, content in [
        ("/api/v1/apps/Time/enabled", b"true"),
        (_ENABLED_PATH, b"1"),
    ]:
        with pytest.raises(RefusedRequestError):
            await _send(kind, _NeverCalled(), "PUT", path, writes=True, content=content)


_ORDER_BODIES = [
    b'{"disabled": [], "order": []}',
    b'{"disabled": ["Time"], "order": ["Date"]}',
    b'{"disabled": []}',
    b"{}",
    b"",
]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("content", _ORDER_BODIES)
@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE", "GET"])
@pytest.mark.parametrize("path", ["/api/v1/apps/order", "/API/V1/Apps/Order/"])
def test_the_order_is_refused_with_every_option(
    path: str, method: str, content: bytes, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _switch(content or None, path=path, method=method, writes=writes)


_CONFIG = "/api/v1/apps/builtin/{}/config"
_CONFIG_BODIES = [
    b"",
    b"{}",
    b'{"time24h": false}',
    b'{"weekdayBar": {"show": false}}',
    b'{"weekdayBar.show": false}',
    b"[]",
    b"null",
    b"not json",
]


def _config_request(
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
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize(
    "name",
    [
        "Time",
        "Date",
        "Temperature",
        "TIME",
        "%54ime",
        "%2554ime",
        "awtrixng-hw-test",
        "My%20App",
        "a" * 32,
    ],
)
def test_the_settings_of_any_built_in_app_are_read(
    name: str, method: str, writes: bool
) -> None:
    assert _passes(method, _CONFIG.format(name), writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path",
    [
        "/API/V1/Apps/Builtin/Time/Config",
        "/api/v1/apps/builtin/Time/config/",
        "/api/v1//apps//builtin//Time//config",
        "/api/v1/apps/./builtin/Time/config",
        "/api/v1/apps/x/../builtin/Time/config",
        "/api/v1/apps/builtin/Time/config?x=1",
        "/api/v1/apps/builtin/Time/config?",
        "/api/v1/apps/builtin/Time/config#x",
        "/api/v1/%61pps/builtin/Time/%63onfig",
        "/api/v1/apps/builtin/Time%2Fconfig",
        "/api/v1/apps/builtin/Time/%2e%2e/Date/config",
    ],
)
def test_the_settings_are_read_whatever_the_spelling_of_the_path(
    path: str, writes: bool
) -> None:
    assert _passes("GET", path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/apps/builtin",
        "/api/v1/apps/builtin/",
        "/api/v1/apps/builtin/Time",
        "/api/v1/apps/builtin//config",
        "/api/v1/apps/builtin/config",
        "/api/v1/apps/builtin/Time/config/extra",
        "/api/v1/apps/builtin/Time/other",
        "/api/v1/apps/builtin/Time/../config",
        "/api/v1/apps/builtin/Time/../../active/config",
        "/api/v1/apps/builtin/%2e%2e/config",
        "/api/v1/apps/builtin/Time/config/..%2f..%2fsettings",
        "/api/v1/apps/builtin/a/b/config",
        "/api/v1/apps/Time/config",
        "/api/v1/builtin/Time/config",
        "/api/v1/apps/builtins/Time/config",
        "/api/v1/apps/builtin/Time/configs",
        "/api/v1/apps/builtin/Time/config%0a",
        "/api/v1/apps/builtin/Time%00/config",
    ],
)
def test_a_path_next_to_the_settings_is_not_read(path: str, writes: bool) -> None:
    assert not _passes("GET", path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("word", ["reset", "Update", "ROOT-restore", "settings", "ota"])
def test_a_name_with_a_refused_word_is_not_read(word: str, writes: bool) -> None:
    assert not _passes("GET", _CONFIG.format(word), writes=writes)


@pytest.mark.parametrize("content", [b"x", b"{}", b'{"time24h": false}'])
def test_a_read_of_the_settings_with_a_body_is_refused(content: bytes) -> None:
    with pytest.raises(RefusedRequestError):
        _config_request("GET", _CONFIG.format("Time"), writes=True, content=content)


@pytest.mark.parametrize(
    "header",
    [
        "X-HTTP-Method-Override",
        "x-method-override",
        "Content-Encoding",
        "Transfer-Encoding",
    ],
)
def test_a_read_of_the_settings_with_a_hiding_header_is_refused(header: str) -> None:
    with pytest.raises(RefusedRequestError):
        _config_request(
            "GET", _CONFIG.format("Time"), writes=True, headers={header: "PATCH"}
        )


def test_only_the_settings_of_a_built_in_app_are_read_for_any_name() -> None:
    named = [route for route in ROUTES if "{name}" in route.path]

    assert named
    for route in named:
        path = route.path.replace("{name}", "Time")
        # The name Time is not one of the tests, so only F27 may pass with it.
        assert _passes(route.method, path, writes=True) is (route.feature == "F27")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("content", _CONFIG_BODIES)
@pytest.mark.parametrize("method", ["PATCH", "PUT", "POST", "DELETE"])
@pytest.mark.parametrize(
    "path",
    [
        _CONFIG.format("Time"),
        _CONFIG.format("awtrixng-hw-test"),
        _CONFIG.format("Date") + "/",
        _CONFIG.format("Time") + "?x=1",
        "/API/V1/Apps/Builtin/Time/Config",
        "/api/v1/apps/builtin/%54ime/config",
        "/api/v1//apps/./builtin/Time/config",
    ],
)
def test_changing_the_settings_of_a_built_in_app_is_refused_with_every_option(
    path: str, method: str, content: bytes, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _config_request(method, path, writes=writes, content=content or None)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["PATCH", "PUT", "POST"])
@pytest.mark.parametrize(
    "headers",
    [
        {"X-HTTP-Method-Override": "GET"},
        {"X-Method-Override": "GET"},
        {"X-HTTP-Method": "GET"},
        {"X-Original-Method": "GET"},
        {"Content-Encoding": "gzip"},
        {"Transfer-Encoding": "chunked"},
        {"Content-Type": "application/json"},
        {},
    ],
)
def test_the_change_is_refused_whatever_the_headers(
    method: str, headers: dict[str, str], writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _config_request(
            method,
            _CONFIG.format("awtrixng-hw-test"),
            writes=writes,
            content=b'{"time24h": false}',
            headers=headers,
        )


@pytest.mark.parametrize("method", ["PATCH", "PUT", "POST", "DELETE", "OPTIONS"])
@pytest.mark.parametrize("writes", [False, True])
async def test_a_change_of_the_settings_does_not_reach_the_transport_below(
    kind: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        await _send(
            kind,
            _NeverCalled(),
            method,
            _CONFIG.format("Time"),
            writes=writes,
            content=b'{"time24h": false}',
        )


@pytest.mark.parametrize("writes", [False, True])
async def test_reading_the_settings_reaches_the_transport_below_unchanged(
    kind: str, writes: bool
) -> None:
    inner = _Recorder()

    await _send(kind, inner, "GET", _CONFIG.format("Time") + "?x=1", writes=writes)

    assert [(r.method, r.url.raw_path) for r in inner.requests] == [
        ("GET", b"/api/v1/apps/builtin/Time/config?x=1")
    ]


async def test_a_change_of_the_settings_with_the_client_is_stopped_before_it_is_sent(
    kind: str,
) -> None:
    if kind == "sync":
        client = AwtrixClient(
            _HOST, transport=SafeTransport(_NeverCalled(), writes=True)
        )
        with client, pytest.raises(RefusedRequestError):
            client.apps.update_builtin_config("Time", {"time24h": False})
        return
    async with AsyncAwtrixClient(
        _HOST, transport=SafeAsyncTransport(_NeverCalled(), writes=True)
    ) as async_client:
        with pytest.raises(RefusedRequestError):
            await async_client.apps.update_builtin_config("Time", {"time24h": False})


# The settings of the clock (F29) are read at exactly this path. What a read is
# let past is only the refused word, so these are refused whatever happens to
# the route table.
_SETTINGS = "/api/v1/settings"
_NEXT_TO_SETTINGS = [
    "/api/v1/settings/reset",
    "/api/v1/settings/reset/",
    "/api/v1/settings/%72eset",
    "/api/v1/SETTINGS/reset",
    "/api/v1/settings/x",
    "/api/v1/settings/..%2fsystem",
    "/api/v1/settings/../system",
    "/api/v1/settings/%2e%2e/system",
    "/api/v1/settings//reset",
    "/api/v1/settings/./reset",
    "/api/v1/settings%2freset",
    "/api/v1/settings/reset?x=1",
    "/%73ettings/reset",
    "/settings",
    "/api/v1/settingsx",
    "/api/v1/x/settings",
]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("path", _NEXT_TO_SETTINGS)
def test_a_path_next_to_the_settings_of_the_clock_is_refused_with_every_option(
    path: str, method: str, writes: bool
) -> None:
    assert not _passes(method, path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
@pytest.mark.parametrize("path", [_SETTINGS, _SETTINGS + "/", "/api/v1/%73ettings"])
def test_the_settings_of_the_clock_are_not_changed(
    path: str, method: str, writes: bool
) -> None:
    assert not _passes(method, path, writes=writes)


@pytest.mark.parametrize("method", ["GET", "HEAD"])
@pytest.mark.parametrize("content", [b"x", b"{}", b'{"autoTransition": false}'])
def test_a_read_of_the_settings_of_the_clock_with_a_body_is_refused(
    method: str, content: bytes
) -> None:
    with pytest.raises(RefusedRequestError):
        _config_request(method, _SETTINGS, writes=True, content=content)


@pytest.mark.parametrize("method", ["GET", "HEAD"])
@pytest.mark.parametrize(
    "header",
    [
        "X-HTTP-Method-Override",
        "x-method-override",
        "X-HTTP-Method",
        "X-Original-Method",
        "Content-Encoding",
        "Transfer-Encoding",
    ],
)
def test_a_read_of_the_settings_of_the_clock_with_a_hiding_header_is_refused(
    method: str, header: str
) -> None:
    with pytest.raises(RefusedRequestError):
        _config_request(method, _SETTINGS, writes=True, headers={header: "PATCH"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("path", [_SETTINGS, "/api/v1/settings/reset"])
async def test_a_refused_request_for_the_settings_does_not_reach_the_transport_below(
    kind: str, method: str, path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        await _send(kind, _NeverCalled(), method, path, writes=writes, content=b"{}")


def test_the_path_that_is_read_for_the_settings_is_the_route_of_f29() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F29"]

    assert (route.method, route.path) == ("GET", _SETTINGS)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize(
    "path",
    [
        "/API/V1/Settings",
        "/api/v1//settings",
        "//api/v1/settings",
        "/api/v1/./settings",
        "/api/v1/x/../settings",
        "/api/v1/%73ettings",
        "/api/v1/%2573ettings",
        "/api/v1/settings?x=1",
        "/api/v1/settings?",
        "/api/v1/settings#x",
        "/api/v1/settings/",
    ],
)
def test_the_settings_of_the_clock_are_read_whatever_the_spelling(
    method: str, path: str, writes: bool
) -> None:
    assert _passes(method, path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
async def test_reading_the_settings_of_the_clock_reaches_the_transport_below(
    kind: str, writes: bool
) -> None:
    inner = _Recorder()

    await _send(kind, inner, "GET", _SETTINGS + "?x=1", writes=writes)

    assert [(r.method, r.url.raw_path) for r in inner.requests] == [
        ("GET", b"/api/v1/settings?x=1")
    ]


async def test_the_settings_of_the_clock_are_read_with_the_client(kind: str) -> None:
    inner = _Recorder()
    if kind == "sync":
        with AwtrixClient(
            _HOST, transport=SafeTransport(inner, writes=False)
        ) as client:
            client.settings.get()
    else:
        async with AsyncAwtrixClient(
            _HOST, transport=SafeAsyncTransport(inner, writes=False)
        ) as async_client:
            await async_client.settings.get()

    assert [(r.method, r.url.raw_path) for r in inner.requests] == [
        ("GET", b"/api/v1/settings")
    ]
