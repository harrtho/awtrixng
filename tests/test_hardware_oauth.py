"""Tests for what the safe transport does with the script sign-ins.

Nothing here opens a socket.
"""

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, WebUiRoutesDisabledError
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
_MARK = "JUNK-VALUE-OAUTH"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [
    None,
    b"",
    b"{}",
    b'{"clientId":"x","clientSecret":"y","clearSecret":true}',
    b'{"code":"x","state":"y"}',
    b"--boundary\r\nContent-Disposition: form-data\r\n",
]
_PATHS = [
    "/api/v1/oauth",
    "/api/v1/oauth/",
    "/api/v1/oauth/name",
    "/api/v1/oauth/name/",
    "/api/v1/oauth/name/start",
    "/api/v1/oauth/name/code",
    "/api/v1/oauth/name/other",
    "/api/v1/oauth/name/start/deeper",
    "/api/v1/oauth?x=1",
    "/api/v1/oauth/name?x=1",
    "/api/v1/oauth/name/start?x=1",
    "/api/v1/oauth/name/code?code=1&state=2",
    "/api/v1/oauth/?x=1",
]
_SPELLINGS = [
    "/API/V1/OAuth",
    "/api/v1/OAUTH/Name/Start",
    "/api/v1/%6fauth",
    "/api/v1/o%61uth/name",
    "/api/v1/oauth/%6eame/%73tart",
    "/api/v1/%256fauth",
    "/api/v1/%25%36fauth",
    "/api/v1//oauth",
    "//api/v1/oauth",
    "/api/v1/./oauth",
    "/api/v1/x/../oauth",
    "/api/v1/oauth/.",
    "/api/v1/oauth/name/..",
    "/api/v1/oauth//",
    "/api/v1%2foauth",
    "/api/v1/oauth%2fname%2fstart",
    "/api/v1/oauth?%78=1",
    "/api/v1/oauth/name?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/oauth;a=b",
    "/api/v1/oauth.",
    "/api/v1/oauth%20",
    "/api/v1/oauth%2e",
    "/api/v1/oauthx",
    "/api/v1/oauth-2",
    "/api/v1/oauth/x/start",
]
_PATH = "/api/v1/oauth"
_CAPABILITIES = "/api/v1/capabilities"
_REASON = "the script sign-ins are never read or changed"
_WEB_UI_REASON = "the routes of the web UI are never used"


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
def test_every_request_to_the_script_sign_ins_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "PUT", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_script_sign_ins_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("path", [_PATH, f"{_PATH}/name", f"{_PATH}/name/start"])
def test_a_read_with_an_override_header_is_refused_as_well(
    path: str, header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", path, writes=writes, headers={header: "DELETE"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", f"{_PATH}/name", b'{"clientId":"id","clientSecret":"s"}'),
        ("POST", f"{_PATH}/name", b'{"clearSecret":true}'),
        ("POST", f"{_PATH}/name/start", b"{}"),
        ("POST", f"{_PATH}/name/code", b'{"code":"c","state":"s"}'),
        ("DELETE", f"{_PATH}/name", b""),
    ],
)
def test_no_change_of_a_sign_in_is_let_by(
    method: str, path: str, body: bytes, writes: bool
) -> None:
    headers = {"Content-Type": "application/json"}

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=body, headers=headers)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_script_sign_ins_shows_the_path_the_query_or_the_body(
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
    assert "name" not in message


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/x/oauth",
        "/api/v1/oaut",
        "/api/v1/auth",
        "/api/v1/o-auth",
    ],
)
def test_the_paths_near_the_script_sign_ins_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_script_sign_ins_are_refused_if_they_were_routes_that_are_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patterns = tuple(
        transport._template_pattern(path, any_name=True)
        for path in (_PATH, f"{_PATH}/{{name}}")
    )
    monkeypatch.setattr(transport, "_READ_ROUTES", patterns)
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    for writes in (False, True):
        for path in (_PATH, f"{_PATH}/name", f"{_PATH}/name?x=1"):
            with pytest.raises(RefusedRequestError, match=_REASON):
                _check("GET", path, writes=writes)


@pytest.mark.parametrize("method", ["POST", "DELETE"])
@pytest.mark.parametrize("suffix", ["", "/start", "/code"])
def test_the_script_sign_ins_are_refused_if_they_were_routes_that_change(
    method: str, suffix: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pattern = transport._template_pattern(f"{_PATH}/{{name}}{suffix}", any_name=True)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", ((method, pattern, "F90"),))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, f"{_PATH}/name{suffix}", writes=True, content=b"{}")


def test_no_route_of_the_script_sign_ins_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch(_PATH) is None
        assert pattern.fullmatch(f"{_PATH}/name") is None


def test_the_list_is_decided_on_by_the_rule_of_the_script_sign_ins() -> None:
    assert "F88" in NEVER_READ_FEATURES
    assert "F88" not in REFUSED_FEATURES | REVERSIBLE_FEATURES
    assert "F88" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_list_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F88"]

    assert [(route.method, route.path) for route in routes] == [("GET", _PATH)]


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
def test_no_list_of_the_sign_ins_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.oauth.list()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_list_of_the_sign_ins_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.oauth.list()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


def test_one_sign_in_is_decided_on_by_the_rule_of_the_script_sign_ins() -> None:
    assert "F89" in NEVER_READ_FEATURES
    assert "F89" not in REFUSED_FEATURES | REVERSIBLE_FEATURES
    assert "F89" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_one_sign_in_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F89"]

    assert [(route.method, route.path) for route in routes] == [
        ("GET", f"{_PATH}/{{name}}")
    ]


@pytest.mark.parametrize("writes", [False, True])
def test_no_read_of_one_sign_in_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.oauth.get("script-a")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_read_of_one_sign_in_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.oauth.get("script-a")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)
    assert "/" not in str(error.value)


def test_signing_out_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F93" in REFUSED_FEATURES
    assert "F93" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F93" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_signing_out_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F93"]

    assert [(route.method, route.path) for route in routes] == [
        ("DELETE", f"{_PATH}/{{name}}")
    ]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("option", [True, False])
def test_signing_out_is_refused_with_and_without_the_headers_of_the_web_ui(
    option: bool, writes: bool
) -> None:
    headers = {"X-Awtrix-OAuth": "1", "Origin": _HOST} if option else None

    with pytest.raises(RefusedRequestError) as error:
        _check("DELETE", f"{_PATH}/name", writes=writes, headers=headers)

    assert str(error.value) in {
        f"DELETE: refused, {_REASON}",
        f"DELETE: refused, {_WEB_UI_REASON}",
    }


@pytest.mark.parametrize("writes", [False, True])
def test_no_sign_out_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid",
            transport=SafeTransport(inner, writes=writes),
            allow_web_ui_routes=True,
        ) as client,
        pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error,
    ):
        client.oauth.sign_out("script-a")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_sign_out_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(inner, writes=writes),
        allow_web_ui_routes=True,
    ) as client:
        with pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error:
            await client.oauth.sign_out("script-a")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_a_client_without_the_option_does_not_even_read_the_capabilities(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(WebUiRoutesDisabledError),
    ):
        client.oauth.sign_out("script-a")

    assert inner.paths == []


def test_saving_the_client_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F90" in REFUSED_FEATURES
    assert "F90" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F90" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_saving_the_client_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F90"]

    assert [(route.method, route.path) for route in routes] == [
        ("POST", f"{_PATH}/{{name}}")
    ]


@pytest.mark.parametrize("writes", [False, True])
def test_no_saving_of_a_client_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid",
            transport=SafeTransport(inner, writes=writes),
            allow_web_ui_routes=True,
        ) as client,
        pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error,
    ):
        client.oauth.set_client("script-a", client_id="id", client_secret=_MARK)

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)
    assert "script-a" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_saving_of_a_client_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(inner, writes=writes),
        allow_web_ui_routes=True,
    ) as client:
        with pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error:
            await client.oauth.set_client("script-a", clear_secret=True)

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_a_client_without_the_option_does_not_save_or_read_anything(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(WebUiRoutesDisabledError),
    ):
        client.oauth.set_client("script-a", client_secret=_MARK)

    assert inner.paths == []


def test_starting_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F91" in REFUSED_FEATURES
    assert "F91" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F91" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_starting_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F91"]

    assert [(route.method, route.path) for route in routes] == [
        ("POST", f"{_PATH}/{{name}}/start")
    ]


@pytest.mark.parametrize("writes", [False, True])
def test_no_start_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid",
            transport=SafeTransport(inner, writes=writes),
            allow_web_ui_routes=True,
        ) as client,
        pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error,
    ):
        client.oauth.start("script-a")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)
    assert "start" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_start_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(inner, writes=writes),
        allow_web_ui_routes=True,
    ) as client:
        with pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error:
            await client.oauth.start("script-a")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_a_client_without_the_option_does_not_start_or_read_anything(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(WebUiRoutesDisabledError),
    ):
        client.oauth.start("script-a")

    assert inner.paths == []


def test_finishing_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F92" in REFUSED_FEATURES
    assert "F92" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F92" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_finishing_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F92"]

    assert [(route.method, route.path) for route in routes] == [
        ("POST", f"{_PATH}/{{name}}/code")
    ]


@pytest.mark.parametrize("writes", [False, True])
def test_no_finish_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid",
            transport=SafeTransport(inner, writes=writes),
            allow_web_ui_routes=True,
        ) as client,
        pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error,
    ):
        client.oauth.finish("script-a", code=_MARK, state=f"{_MARK}-s")

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)
    assert "script-a" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_finish_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(inner, writes=writes),
        allow_web_ui_routes=True,
    ) as client:
        with pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error:
            await client.oauth.finish("script-a", code=_MARK, state=_MARK)

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_a_client_without_the_option_does_not_finish_or_read_anything(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(WebUiRoutesDisabledError),
    ):
        client.oauth.finish("script-a", code=_MARK, state=_MARK)

    assert inner.paths == []
