"""Tests for what the safe transport does with the gamepads.

Nothing here opens a socket.
"""

from pathlib import Path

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
_MARK = "MARKER-7731-qd"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [None, b"", b"{}", b'{"name":"x","player":2}']
_PATHS = [
    "/api/v1/gamepad",
    "/api/v1/gamepad/",
    "/api/v1/gamepad/pair",
    "/api/v1/gamepad/pair/",
    "/api/v1/gamepad/1",
    "/api/v1/gamepad/2",
    "/api/v1/gamepad/3",
    "/api/v1/gamepad/abc",
    "/api/v1/gamepad/remote",
    "/api/v1/gamepad/remote/",
    "/api/v1/gamepad/remote/7",
    "/api/v1/gamepad/remote/7/",
    "/api/v1/gamepad/remote/4294967295",
    "/api/v1/gamepad/remote/abc",
    "/api/v1/gamepad/anything/deeper",
    "/api/v1/gamepad?x=1",
    "/api/v1/gamepad?player=2",
    "/api/v1/gamepad/?x=1",
    "/api/v1/gamepad/pair?x=1",
    "/api/v1/gamepad/1?x=1",
    "/api/v1/gamepad/remote?x=1",
    "/api/v1/gamepad/remote?player=2",
    "/api/v1/gamepad/remote/?x=1",
    "/api/v1/gamepad/remote/7?x=1",
]
_SPELLINGS = [
    "/API/V1/Gamepad",
    "/api/v1/GAMEPAD/Pair",
    "/api/v1/%67amepad",
    "/api/v1/%67amepad/pair",
    "/api/v1/game%70ad",
    "/api/v1/%2567amepad",
    "/api/v1/%25%36%37amepad",
    "/api/v1//gamepad",
    "//api/v1/gamepad",
    "/api/v1/./gamepad",
    "/api/v1/x/../gamepad",
    "/api/v1/gamepad/.",
    "/api/v1/gamepad/../gamepad",
    "/api/v1/gamepad//",
    "/api/v1%2fgamepad",
    "/api/v1/gamepad%2fpair",
    "/api/v1/gamepad%2f1",
    "/api/v1/gamepad/%72emote",
    "/api/v1/gamepad/remote/%37",
    "/api/v1/gamepad/Remote/7",
    "/api/v1/GAMEPAD/REMOTE",
    "/api/v1/%67amepad/remote/7",
    "/api/v1/gamepad%2fremote",
    "/api/v1/gamepad%2fremote%2f7",
    "/api/v1/gamepad/remote/../remote",
    "/api/v1/gamepad/remote//7",
    "/api/v1/gamepad/remote;a=b",
    "/api/v1/gamepad/remote/7;a=b",
    "/api/v1/gamepad?%78=1",
    "/api/v1/gamepad?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/gamepad;a=b",
    "/api/v1/gamepad;a=b?x=1",
    "/api/v1/gamepad.",
    "/api/v1/gamepad./pair",
    "/api/v1/gamepad%20",
    "/api/v1/gamepad%2e",
    "/api/v1/gamepads",
    "/api/v1/gamepadx",
    "/api/v1/gamepad-2",
]
_REASON = "the gamepads are never read or changed"
_CAPABILITIES = "/api/v1/capabilities"
_WITH_GAMEPAD = {
    **LINUX_CAPABILITIES,
    "gamepad": True,
    "gamepadRemote": True,
    "ble": True,
}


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
def test_every_request_to_the_gamepads_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_gamepads_is_refused(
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
        _check("GET", "/api/v1/gamepad", writes=writes, headers={header: "DELETE"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_gamepads_shows_the_path_the_query_or_the_body(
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
    assert "pair" not in message.casefold()
    assert "remote" not in message.casefold()
    assert "?" not in message
    assert "v1" not in message


# What the guard says to a path that is near the gamepads but does not start
# like it: the rule of the gamepads does not catch these, and the table of routes
# decides.
@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/x/gamepad",
        "/api/v1/game-pad",
        "/api/v1/x/gamepad/remote",
        "/api/v1/remote/gamepad",
    ],
)
def test_the_paths_near_the_gamepads_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match="not a route to use") as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_gamepads_are_refused_if_they_were_routes_that_are_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pattern = transport._template_pattern("/api/v1/gamepad")
    monkeypatch.setattr(transport, "_READ_ROUTES", (pattern,))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    for writes in (False, True):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/gamepad", writes=writes)
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check("GET", "/api/v1/gamepad?x=1", writes=writes)


def test_the_gamepads_are_refused_if_they_were_routes_that_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    routes = (
        ("POST", transport._template_pattern("/api/v1/gamepad/pair"), "F73"),
        ("DELETE", transport._template_pattern("/api/v1/gamepad/{slot}"), "F74"),
        ("POST", transport._template_pattern("/api/v1/gamepad/remote"), "F75"),
        (
            "DELETE",
            transport._template_pattern("/api/v1/gamepad/remote/{session}"),
            "F76",
        ),
    )
    monkeypatch.setattr(transport, "_WRITE_ROUTES", routes)
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("POST", "/api/v1/gamepad/pair", writes=True)
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("DELETE", "/api/v1/gamepad/1", writes=True)
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("POST", "/api/v1/gamepad/remote", writes=True)
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("DELETE", "/api/v1/gamepad/remote/7", writes=True)


@pytest.mark.parametrize("writes", [False, True])
def test_starting_and_ending_a_phone_are_refused_with_every_option(
    writes: bool,
) -> None:
    for method, path, body in (
        ("POST", "/api/v1/gamepad/remote", None),
        ("POST", "/api/v1/gamepad/remote", b'{"name":"x","player":2}'),
        ("DELETE", "/api/v1/gamepad/remote/7", None),
    ):
        with pytest.raises(RefusedRequestError, match=_REASON):
            _check(method, path, writes=writes, content=body)


def test_the_state_is_decided_on_by_the_rule_of_the_gamepads() -> None:
    assert "F72" in NEVER_READ_FEATURES
    assert "F72" not in REFUSED_FEATURES | REVERSIBLE_FEATURES


def test_pairing_is_refused_with_every_option_and_is_no_reversible_route() -> None:
    assert "F73" in REFUSED_FEATURES
    assert "F73" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F73" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_forgetting_is_refused_with_every_option_and_is_no_reversible_route() -> None:
    assert "F74" in REFUSED_FEATURES
    assert "F74" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F74" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_starting_a_phone_is_refused_with_every_option_and_is_no_reversible_route() -> (
    None
):
    assert "F75" in REFUSED_FEATURES
    assert "F75" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F75" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_starting_a_phone_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F75"]

    assert [(route.method, route.path) for route in routes] == [
        ("POST", "/api/v1/gamepad/remote")
    ]


def test_ending_a_phone_is_refused_with_every_option_and_is_no_reversible_route() -> (
    None
):
    assert "F76" in REFUSED_FEATURES
    assert "F76" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F76" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_ending_a_phone_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F76"]

    assert [(route.method, route.path) for route in routes] == [
        ("DELETE", "/api/v1/gamepad/remote/{session}")
    ]


def test_forgetting_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F74"]

    assert [(route.method, route.path) for route in routes] == [
        ("DELETE", "/api/v1/gamepad/{id}")
    ]


def test_pairing_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F73"]

    assert [(route.method, route.path) for route in routes] == [
        ("POST", "/api/v1/gamepad/pair")
    ]


def test_the_state_of_the_gamepads_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F72"]

    assert [(route.method, route.path) for route in routes] == [
        ("GET", "/api/v1/gamepad")
    ]


def test_no_route_of_the_gamepads_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch("/api/v1/gamepad") is None
        assert pattern.fullmatch("/api/v1/gamepad/pair") is None
        assert pattern.fullmatch("/api/v1/gamepad/1") is None
        assert pattern.fullmatch("/api/v1/gamepad/remote") is None
        assert pattern.fullmatch("/api/v1/gamepad/remote/7") is None


class _OnlyCapabilities(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Answers the capabilities and fails the test for any other request."""

    def __init__(self) -> None:
        self.paths: list[str] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if request.url.path != _CAPABILITIES:
            raise AssertionError("a refused request reached the transport")
        return httpx.Response(200, json=_WITH_GAMEPAD)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self._answer(request)


@pytest.mark.parametrize("writes", [False, True])
def test_no_gamepad_state_call_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.gamepad.state()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_gamepad_state_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.gamepad.state()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_no_gamepad_pair_call_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.gamepad.pair()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "pair" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_gamepad_pair_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.gamepad.pair()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "pair" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("slot", [1, 2])
def test_no_gamepad_forget_call_reaches_the_transport_below(
    slot: int, writes: bool
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.gamepad.forget(slot)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert str(slot) not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("slot", [1, 2])
async def test_no_gamepad_forget_call_reaches_the_transport_with_the_async_client(
    slot: int, writes: bool
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.gamepad.forget(slot)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert str(slot) not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("arguments", [(), ("Probe",), ("Probe", 2), (None, 1)])
def test_no_gamepad_start_remote_call_reaches_the_transport_below(
    arguments: tuple[object, ...], writes: bool
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.gamepad.start_remote(*arguments)  # type: ignore[arg-type]

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "remote" not in str(error.value)
    assert "Probe" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_gamepad_start_remote_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.gamepad.start_remote("Probe", 2)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "Probe" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("session", [1, 7, 4294967295])
def test_no_gamepad_stop_remote_call_reaches_the_transport_below(
    session: int, writes: bool
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.gamepad.stop_remote(session)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert str(session) not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_gamepad_stop_remote_call_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.gamepad.stop_remote(7)

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)


# The datagrams of a virtual gamepad are no HTTP, so the guard of the transport does
# not see them. The tests of the hardware must therefore never use the code that
# sends them, and never open a session of a phone.
_UDP_NAMES = (
    "virtual_gamepad",
    "GamepadSender",
    "AsyncGamepadSender",
    "GamepadSession",
    "GamepadControls",
    "encode_controls",
    "start_remote",
    "stop_remote",
    "gamepad.remote",
)


def test_no_test_of_the_hardware_uses_the_sender_of_datagrams() -> None:
    folder = Path(transport.__file__).parent
    files = sorted(folder.glob("*.py"))

    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        for name in _UDP_NAMES:
            assert name not in text, (path.name, name)
