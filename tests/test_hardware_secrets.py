"""Tests for what the safe transport does with the API keys of the scripts.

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
_MARK = "JUNK-VALUE-SECRET"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_BODIES = [
    None,
    b"",
    b"{}",
    b'{"api_key":"x"}',
    b'{"api_key":"","other":"y"}',
    b"--boundary\r\nContent-Disposition: form-data\r\n",
]
_PATHS = [
    "/api/v1/secrets",
    "/api/v1/secrets/",
    "/api/v1/secrets/name",
    "/api/v1/secrets/name/",
    "/api/v1/secrets/name/api_key",
    "/api/v1/secrets/name/api_key/",
    "/api/v1/secrets/name/api_key/deeper",
    "/api/v1/secrets?x=1",
    "/api/v1/secrets/name?x=1",
    "/api/v1/secrets/name/api_key?x=1",
    "/api/v1/secrets/?x=1",
]
_SPELLINGS = [
    "/API/V1/Secrets",
    "/api/v1/SECRETS/Name/Api_Key",
    "/api/v1/%73ecrets",
    "/api/v1/s%65crets/name",
    "/api/v1/secrets/%6eame/api%5fkey",
    "/api/v1/%2573ecrets",
    "/api/v1/%25%37%33ecrets",
    "/api/v1//secrets",
    "//api/v1/secrets",
    "/api/v1/./secrets",
    "/api/v1/x/../secrets",
    "/api/v1/secrets/.",
    "/api/v1/secrets/name/..",
    "/api/v1/secrets//",
    "/api/v1%2fsecrets",
    "/api/v1/secrets%2fname%2fapi_key",
    "/api/v1/secrets?%78=1",
    "/api/v1/secrets/name?x=%31#fragment",
    # What follows the name does not take the path out of the rule.
    "/api/v1/secrets;a=b",
    "/api/v1/secrets.",
    "/api/v1/secrets%20",
    "/api/v1/secrets%2e",
    "/api/v1/secretsx",
    "/api/v1/secrets-2",
    "/api/v1/secrets/x/api_key",
    # A backslash, written or encoded, is taken for a slash.
    "/api/v1\\secrets",
    "/api/v1/%5csecrets",
    "/api/v1/secrets%5c",
    "/api/v1/x%5c..%5csecrets",
]
_PATH = "/api/v1/secrets"
_CAPABILITIES = "/api/v1/capabilities"
_REASON = "the API keys are never read or changed"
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
def test_every_request_to_the_api_keys_is_refused(
    path: str, content: bytes | None, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "PUT", "POST", "DELETE"])
@pytest.mark.parametrize("path", _SPELLINGS)
def test_every_spelling_of_the_path_of_the_api_keys_is_refused(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=b"x")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("path", [_PATH, f"{_PATH}/name", f"{_PATH}/name/api_key"])
def test_a_read_with_an_override_header_is_refused_as_well(
    path: str, header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", path, writes=writes, headers={header: "DELETE"})


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PUT", f"{_PATH}/name", b'{"api_key":"junk"}'),
        ("PUT", f"{_PATH}/name", b'{"api_key":""}'),
        ("PUT", f"{_PATH}/name", b"{}"),
        ("DELETE", f"{_PATH}/name/api_key", b""),
    ],
)
def test_no_change_of_an_api_key_is_let_by(
    method: str, path: str, body: bytes, writes: bool
) -> None:
    headers = {"Content-Type": "application/json"}

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, writes=writes, content=body, headers=headers)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("path", [*_PATHS, *_SPELLINGS])
def test_no_refusal_of_the_api_keys_shows_the_path_the_query_or_the_body(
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
    assert "api_key" not in message
    assert "secret" not in message.casefold()


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/x/secrets",
        "/api/v1/secret",
        "/api/v1/secre",
        "/api/v1/ecrets",
        "/api/v1/s-ecrets",
    ],
)
def test_the_paths_near_the_api_keys_are_not_caught_by_the_rule(
    path: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check("GET", path, writes=writes)

    assert _REASON not in str(error.value)


def test_the_api_keys_are_refused_if_they_were_routes_that_are_read(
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


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("suffix", ["", "/api_key"])
def test_the_api_keys_are_refused_if_they_were_routes_that_change(
    method: str, suffix: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pattern = transport._template_pattern(f"{_PATH}/{{name}}{suffix}", any_name=True)
    monkeypatch.setattr(transport, "_WRITE_ROUTES", ((method, pattern, "F96"),))
    monkeypatch.setattr(transport, "_FORBIDDEN_WORDS", ())

    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, f"{_PATH}/name{suffix}", writes=True, content=b"{}")


def test_no_route_of_the_api_keys_is_among_the_routes_that_are_read() -> None:
    for pattern in transport._READ_ROUTES:
        assert pattern.fullmatch(_PATH) is None
        assert pattern.fullmatch(f"{_PATH}/name") is None


def test_the_list_is_decided_on_by_the_rule_of_the_api_keys() -> None:
    assert "F94" in NEVER_READ_FEATURES
    assert "F94" not in REFUSED_FEATURES | REVERSIBLE_FEATURES
    assert "F94" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_list_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F94"]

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
def test_no_list_of_the_api_keys_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.secrets.list()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_list_of_the_api_keys_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.secrets.list()

    assert inner.paths == [_CAPABILITIES]
    assert "/" not in str(error.value)
    assert "?" not in str(error.value)


def test_the_keys_of_one_script_are_decided_on_by_the_rule_of_the_api_keys() -> None:
    assert "F95" in NEVER_READ_FEATURES
    assert "F95" not in REFUSED_FEATURES | REVERSIBLE_FEATURES
    assert "F95" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_the_keys_of_one_script_are_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F95"]

    assert [(route.method, route.path) for route in routes] == [
        ("GET", f"{_PATH}/{{name}}")
    ]


@pytest.mark.parametrize("writes", [False, True])
def test_no_read_of_the_keys_of_one_script_reaches_the_transport_below(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(RefusedRequestError, match=_REASON) as error,
    ):
        client.secrets.get("script-a")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_read_of_the_keys_of_one_script_reaches_the_transport_async(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid", transport=SafeAsyncTransport(inner, writes=writes)
    ) as client:
        with pytest.raises(RefusedRequestError, match=_REASON) as error:
            await client.secrets.get("script-a")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)
    assert "/" not in str(error.value)


def test_erasing_a_key_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F97" in REFUSED_FEATURES
    assert "F97" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F97" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_erasing_a_key_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F97"]

    assert [(route.method, route.path) for route in routes] == [
        ("DELETE", f"{_PATH}/{{name}}/{{key}}")
    ]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("option", [True, False])
def test_erasing_a_key_is_refused_with_and_without_the_headers_of_the_web_ui(
    option: bool, writes: bool
) -> None:
    headers = {"X-Awtrix-Secret": "1", "Origin": _HOST} if option else None

    with pytest.raises(RefusedRequestError) as error:
        _check("DELETE", f"{_PATH}/name/api_key", writes=writes, headers=headers)

    assert str(error.value) in {
        f"DELETE: refused, {_REASON}",
        f"DELETE: refused, {_WEB_UI_REASON}",
    }


@pytest.mark.parametrize("writes", [False, True])
def test_no_erasing_of_a_key_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid",
            transport=SafeTransport(inner, writes=writes),
            allow_web_ui_routes=True,
        ) as client,
        pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error,
    ):
        client.secrets.delete("script-a", "api_key")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)
    assert "api_key" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_erasing_of_a_key_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(inner, writes=writes),
        allow_web_ui_routes=True,
    ) as client:
        with pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error:
            await client.secrets.delete("script-a", "api_key")

    assert inner.paths == [_CAPABILITIES]
    assert "script-a" not in str(error.value)
    assert "api_key" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
def test_a_client_without_the_option_does_not_erase_or_read_anything(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid", transport=SafeTransport(inner, writes=writes)
        ) as client,
        pytest.raises(WebUiRoutesDisabledError),
    ):
        client.secrets.delete("script-a", "api_key")

    assert inner.paths == []


def test_saving_keys_is_refused_with_every_option_and_is_no_other_route() -> None:
    assert "F96" in REFUSED_FEATURES
    assert "F96" not in REVERSIBLE_FEATURES | NEVER_READ_FEATURES
    assert "F96" not in {feature for _, _, feature in transport._WRITE_ROUTES}


def test_saving_keys_is_one_route_of_the_table() -> None:
    routes = [route for route in ROUTES if route.feature == "F96"]

    assert [(route.method, route.path) for route in routes] == [
        ("PUT", f"{_PATH}/{{name}}")
    ]


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("option", [True, False])
def test_saving_keys_is_refused_with_and_without_the_headers_of_the_web_ui(
    option: bool, writes: bool
) -> None:
    headers = {"X-Awtrix-Secret": "1", "Origin": _HOST} if option else None

    with pytest.raises(RefusedRequestError) as error:
        _check(
            "PUT",
            f"{_PATH}/name",
            writes=writes,
            content=b'{"api_key":"v"}',
            headers=headers,
        )

    assert str(error.value) in {
        f"PUT: refused, {_REASON}",
        f"PUT: refused, {_WEB_UI_REASON}",
    }


@pytest.mark.parametrize("writes", [False, True])
def test_no_saving_of_keys_reaches_the_transport_below(writes: bool) -> None:
    inner = _OnlyCapabilities()
    with (
        AwtrixClient(
            "clock.invalid",
            transport=SafeTransport(inner, writes=writes),
            allow_web_ui_routes=True,
        ) as client,
        pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error,
    ):
        client.secrets.set("script-a", {"api_key": _MARK})

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)
    assert "script-a" not in str(error.value)
    assert "api_key" not in str(error.value)
    assert "/" not in str(error.value)


@pytest.mark.parametrize("writes", [False, True])
async def test_no_saving_of_keys_reaches_the_transport_with_the_async_client(
    writes: bool,
) -> None:
    inner = _OnlyCapabilities()
    async with AsyncAwtrixClient(
        "clock.invalid",
        transport=SafeAsyncTransport(inner, writes=writes),
        allow_web_ui_routes=True,
    ) as client:
        with pytest.raises(RefusedRequestError, match=_WEB_UI_REASON) as error:
            await client.secrets.set("script-a", {"api_key": _MARK})

    assert inner.paths == [_CAPABILITIES]
    assert _MARK not in str(error.value)
    assert "script-a" not in str(error.value)
    assert "api_key" not in str(error.value)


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
        client.secrets.set("script-a", {"api_key": _MARK})

    assert inner.paths == []
