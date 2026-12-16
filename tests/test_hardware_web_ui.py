"""Tests for what the safe transport does with the headers of the web UI.

Nothing here opens a socket.
"""

import ast
from pathlib import Path

import httpx
import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from awtrixng._requests.base import Operation, parse_ok
from tests.hardware.transport import (
    RefusedRequestError,
    SafeAsyncTransport,
    SafeTransport,
    check_request,
)

_HOST = "http://clock.invalid"
_MARK = "MARKER-7731-qd"
_METHODS = ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"]
_HEADERS = [
    "Origin",
    "origin",
    "ORIGIN",
    "X-Awtrix-Voice",
    "x-awtrix-oauth",
    "X-AWTRIX-SECRET",
    "X-Awtrix-Anything",
    "x-awtrix-",
]
_PATHS = [
    "/api/v1/device",
    "/api/v1/display",
    "/api/v1/notifications",
    "/api/v1/voice",
    "/api/v1/oauth/x",
    "/api/v1/secrets/x",
    "/version",
    "/ICONS/a.gif",
    "/elsewhere",
    "/api/v1/%zz",
]
_REASON = "the routes of the web UI are never used"
_OPERATION = Operation(
    method="POST", path="/api/v1/voice", parse=parse_ok, web_ui_header="X-Awtrix-Voice"
)


def _check(
    method: str,
    path: str,
    headers: dict[str, str],
    *,
    writes: bool,
    content: bytes | None = None,
) -> None:
    check_request(
        httpx.Request(method, f"{_HOST}{path}", content=content, headers=headers),
        writes=writes,
    )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", _METHODS)
@pytest.mark.parametrize("header", _HEADERS)
@pytest.mark.parametrize("path", _PATHS)
def test_every_request_with_a_web_ui_header_is_refused(
    path: str, header: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check(method, path, {header: "1"}, writes=writes, content=b"{}")


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["Origin", "X-Awtrix-Voice"])
@pytest.mark.parametrize("path", _PATHS)
def test_no_refusal_shows_a_header_the_path_the_query_or_the_body(
    path: str, header: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError) as error:
        _check(
            "POST",
            f"{path}?{_MARK}=1",
            {header: _MARK},
            writes=writes,
            content=_MARK.encode(),
        )

    message = str(error.value)
    assert _MARK not in message
    assert header.casefold() not in message.casefold()
    assert "/" not in message
    assert "?" not in message


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "headers",
    [
        {"Accept": "*/*"},
        {"Content-Type": "application/json"},
        {"Accept-Encoding": "identity"},
        {"X-Other": "1"},
        {"Originator": "1"},
        {"X-Awtrix": "1"},
        {"Y-Awtrix-Voice": "1"},
    ],
)
def test_other_headers_are_not_caught_by_the_rule(
    headers: dict[str, str], writes: bool
) -> None:
    _check("GET", "/api/v1/device", headers, writes=writes)


def test_the_rule_is_checked_before_the_path_is_read() -> None:
    # A path that cannot be read safely would be refused for another reason.
    with pytest.raises(RefusedRequestError, match=_REASON):
        _check("GET", "/api/v1/%zz", {"Origin": "http://clock.invalid"}, writes=True)


@pytest.mark.parametrize("kind", ["sync", "async"])
async def test_a_client_cannot_send_a_web_ui_operation_through_the_transport(
    kind: str,
) -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"ok": True})

    if kind == "sync":
        sync = SafeTransport(httpx.MockTransport(handler), writes=True)
        with (
            AwtrixClient(
                "clock.invalid", allow_web_ui_routes=True, transport=sync
            ) as c,
            pytest.raises(RefusedRequestError, match=_REASON),
        ):
            c._send(_OPERATION)
    else:
        inner = SafeAsyncTransport(httpx.MockTransport(handler), writes=True)
        async with AsyncAwtrixClient(
            "clock.invalid", allow_web_ui_routes=True, transport=inner
        ) as clock:
            with pytest.raises(RefusedRequestError, match=_REASON):
                await clock._send(_OPERATION)

    assert sent == []


_HARDWARE = Path(__file__).parent / "hardware"
_OPTION = "allow_web_ui_routes"


def _holds_the_option(node: ast.AST) -> bool:
    return any(
        (isinstance(part, ast.Constant) and part.value == _OPTION)
        or (isinstance(part, ast.Name) and part.id == _OPTION)
        or (isinstance(part, ast.keyword) and part.arg == _OPTION)
        for part in ast.walk(node)
    )


def _targets(node: ast.AST) -> list[ast.expr]:
    if isinstance(node, ast.Assign):
        return node.targets
    if isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        return [node.target]
    return []


def _uses_the_option(source: str) -> bool:
    """Tell whether the code passes or sets the option, ignoring text and comments."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg == _OPTION:
                    return True
                # Unpacking: the name as a key, as a string or as a variable.
                if keyword.arg is None and _holds_the_option(keyword.value):
                    return True
        if isinstance(node, ast.Dict) and any(
            isinstance(key, ast.Constant) and key.value == _OPTION for key in node.keys
        ):
            return True
        for target in _targets(node):
            if any(
                (isinstance(part, ast.Name) and part.id == _OPTION)
                or (isinstance(part, ast.Attribute) and part.attr == _OPTION)
                for part in ast.walk(target)
            ):
                return True
    return False


_FILES = sorted(_HARDWARE.rglob("*.py"))


@pytest.mark.parametrize(
    "path", _FILES, ids=lambda path: str(path.relative_to(_HARDWARE))
)
def test_no_file_of_the_hardware_tests_allows_web_ui_routes(path: Path) -> None:
    assert not _uses_the_option(path.read_text(encoding="utf-8"))


def test_the_files_of_the_hardware_tests_are_found() -> None:
    assert {path.name for path in _FILES} >= {
        "conftest.py",
        "transport.py",
        "test_writes.py",
    }


@pytest.mark.parametrize(
    "source",
    [
        "AwtrixClient('a', allow_web_ui_routes=True)",
        "AwtrixClient('a', **{'allow_web_ui_routes': True})",
        "AwtrixClient('a', **dict(allow_web_ui_routes=True))",
        "AwtrixClient('a', **{OPTION: 1, 'allow_web_ui_routes': 1})",
        "AwtrixClient('a', **allow_web_ui_routes)",
        "options = {'allow_web_ui_routes': True}",
        "allow_web_ui_routes = True",
        "allow_web_ui_routes: bool = True",
        "config.allow_web_ui_routes = True",
        "options['x'], allow_web_ui_routes = 1, True",
    ],
)
def test_the_search_finds_the_option(source: str) -> None:
    assert _uses_the_option(source)


@pytest.mark.parametrize(
    "source",
    [
        '"""allow_web_ui_routes is never passed."""',
        "# allow_web_ui_routes=True\nx = 1",
        "AwtrixClient('a', **options)",
        "x = {'other': True}",
    ],
)
def test_the_search_ignores_text_and_comments(source: str) -> None:
    assert not _uses_the_option(source)
