"""Tests of the headers of the web UI against awtrix-linux.

An operation that is built here by hand carries the marker header, and the client
adds the ``Origin`` header of the clock to it, as its own web page sends it. The
route that is asked is ``/api/v1/scripthost?secrets=1``, which awtrix-linux
answers to its own web page and to a request without an ``Origin`` header only.
The routes of the sign-in and of the keys are asked for scripts of the prefix
``itwebui``, which the tests install with the lines ``@oauth`` and ``@secret`` and
remove in a ``finally`` block, as no route of these exists for a name that no
script holds: the program answers 404 for every request then, whatever its
headers. Only what was seen on awtrix-linux is asserted, not what a clock does. A
TC002 was not asked. By the upstream description the routes of the voice assistant
exist where the capability flag ``voice`` is true, which a plain container did not
report, so they are not used here: ``test_voice.py`` checks that they are answered
with 404 there, with and without the headers.

The tests that change the clock carry the comment ``WRITE``, as a convention of
this folder. They send an empty change to the script of the tests and nothing
else.
"""

import json
from collections.abc import AsyncIterator, Mapping
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    ForbiddenError,
    NotFoundError,
    WebUiRoutesDisabledError,
)
from awtrixng._requests.base import Operation
from tests.clients import resolve
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "itwebui"
_NAME = f"{_PREFIX}-a"
_NONE = f"{_PREFIX}-none"
_SCRIPT = (
    "# @oauth authorize=https://accounts.example.invalid/authorize "
    "token=https://accounts.example.invalid/token api=api.example.invalid "
    'scope="read" pkce\n'
    '# @secret key label="Key" help="Made up" hosts=api.example.invalid\n'
    "class Tiny\n  def draw()\n    clear()\n  end\nend\nreturn Tiny()\n"
)
_OAUTH = "X-Awtrix-OAuth"
_SECRET = "X-Awtrix-Secret"
_HOST_ROUTE = "/api/v1/scripthost"
_FOREIGN = "http://other.invalid"


def _answer(status: int, headers: Mapping[str, str], content: bytes) -> Any:
    return json.loads(content)


def _scripthost(marker: str = "X-Awtrix-Test") -> Operation[Any]:
    return Operation(
        method="GET",
        path=_HOST_ROUTE,
        query={"secrets": "1"},
        parse=_answer,
        web_ui_header=marker,
    )


def _change(
    method: str, path: str, marker: str, body: object | None = None
) -> Operation[Any]:
    return Operation(
        method=method,
        path=path,
        parse=_answer,
        web_ui_header=marker,
        json_body={} if body is None else body,
    )


@pytest.fixture(params=["sync", "async"])
async def allowing(
    request: pytest.FixtureRequest, linux_url: str
) -> AsyncIterator[_Clock]:
    """Return a client of the checked program that may send the web UI headers."""
    if request.param == "sync":
        with AwtrixClient(linux_url, allow_web_ui_routes=True) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(
            linux_url, allow_web_ui_routes=True
        ) as async_client:
            yield async_client


def _port(url: str) -> int | None:
    return httpx.URL(url).port


def _raw(
    url: str, method: str, path: str, headers: list[tuple[str, str]], **arguments: Any
) -> httpx.Response:
    return httpx.request(method, url + path, headers=headers, timeout=10, **arguments)


def _host(url: str) -> str:
    return httpx.URL(url).netloc.decode()


# The route that is asked.


def test_the_program_listens_on_a_port_that_is_not_the_default(
    linux_url: str,
) -> None:
    assert _port(linux_url) not in {None, 80}


def test_the_route_answers_a_request_without_an_origin(linux_url: str) -> None:
    answer = _raw(linux_url, "GET", _HOST_ROUTE + "?secrets=1", [])

    assert answer.status_code == 200


def test_the_route_refuses_a_foreign_origin_for_the_secrets(linux_url: str) -> None:
    answer = _raw(linux_url, "GET", _HOST_ROUTE + "?secrets=1", [("Origin", _FOREIGN)])

    assert answer.status_code == 403
    assert answer.json()["error"]["code"] == "forbiddenOrigin"
    assert (
        _raw(linux_url, "GET", _HOST_ROUTE, [("Origin", _FOREIGN)]).status_code == 200
    )


async def test_the_headers_of_the_client_are_accepted_on_the_port_of_the_program(
    allowing: _Clock,
) -> None:
    answer = await resolve(allowing._send(_scripthost()))

    assert set(answer) >= {"mode", "host", "link"}


async def test_the_client_without_the_option_refuses_a_web_ui_operation(
    clock: _Clock,
) -> None:
    with pytest.raises(WebUiRoutesDisabledError):
        await resolve(clock._send(_scripthost()))


async def test_the_client_sends_the_origin_of_the_host_it_was_given(
    linux_url: str,
) -> None:
    host = linux_url.replace("127.0.0.1", "localhost", 1)
    check_target(host, allow_remote=False)
    async with AsyncAwtrixClient(host, allow_web_ui_routes=True) as clock:
        answer = await clock._send(_scripthost())

    assert set(answer) >= {"mode", "host", "link"}


# The marker and the Origin that a request needs, for a script of the tests.


@pytest.fixture
async def script(clock: _Clock) -> AsyncIterator[str]:
    """Install the script of the tests with its lines, and remove it afterwards."""
    capabilities = await resolve(clock.device.capabilities())
    if not (capabilities.oauth and capabilities.secret):
        pytest.skip("the program does not report oauth and secret")
    await _remove(clock)
    try:
        result = await resolve(clock.scripts.install(_NAME, _SCRIPT))
        result.raise_for_error()
        yield _NAME
    finally:
        await _remove(clock)


async def _remove(clock: _Clock) -> None:
    apps = await resolve(clock.apps.list())
    for app in apps:
        if app.name.startswith(_PREFIX):
            try:
                await resolve(clock.apps.delete(app.name))
            except NotFoundError:
                pass
    after = await resolve(clock.apps.list())
    assert [app.name for app in after if app.name.startswith(_PREFIX)] == []


_ROUTES = [
    pytest.param("PUT", "/api/v1/secrets/", _SECRET, _OAUTH, id="secrets"),
    pytest.param("DELETE", "/api/v1/oauth/", _OAUTH, _SECRET, id="oauth"),
]


def _headers(
    marker: str | None, value: str, origins: list[str], host: str | None
) -> list[tuple[str, str]]:
    headers = [("Content-Type", "application/json")]
    if host is not None:
        headers.append(("Host", host))
    if marker is not None:
        headers.append((marker, value))
    return headers + [("Origin", origin) for origin in origins]


@pytest.mark.parametrize(("method", "path", "marker", "other"), _ROUTES)
async def test_a_change_needs_the_marker_and_the_origin_of_the_program(
    linux_url: str, script: str, method: str, path: str, marker: str, other: str
) -> None:
    # WRITE: sends an empty change to the script of the tests.
    own = f"http://{_host(linux_url)}"
    without_port = f"http://{httpx.URL(linux_url).host}"
    cases: list[tuple[str | None, str, list[str], int]] = [
        (None, "1", [], 403),
        (marker, "1", [], 403),
        (None, "1", [own], 403),
        (marker, "1", [_FOREIGN], 403),
        (marker, "2", [own], 403),
        (marker, "", [own], 403),
        (other, "1", [own], 403),
        (marker, "1", [own, own], 403),
        (marker, "1", [without_port], 403),
        (marker, "1", [own + ":80"], 403),
        (marker, "1", [own], 200),
    ]
    for header, value, origins, status in cases:
        answer = _raw(
            linux_url,
            method,
            f"{path}{script}",
            _headers(header, value, origins, None),
            content=b"{}",
        )
        assert answer.status_code == status, (header, value, origins)
        if status == 403:
            assert answer.json()["error"]["code"] == "forbiddenOrigin"


@pytest.mark.parametrize(("method", "path", "marker", "other"), _ROUTES)
async def test_the_origin_is_compared_with_the_host_header_as_text(
    linux_url: str, script: str, method: str, path: str, marker: str, other: str
) -> None:
    # WRITE: sends an empty change to the script of the tests.
    def send(host: str, origin: str) -> int:
        return _raw(
            linux_url,
            method,
            f"{path}{script}",
            _headers(marker, "1", [origin], host),
            content=b"{}",
        ).status_code

    assert send("other.invalid", "http://other.invalid") == 200
    assert send("other.invalid", f"http://{_host(linux_url)}") == 403
    assert send(_host(linux_url), "http://other.invalid") == 403


@pytest.mark.parametrize(("method", "path", "marker", "other"), _ROUTES)
async def test_the_client_is_accepted_by_a_script_of_the_tests(
    allowing: _Clock, script: str, method: str, path: str, marker: str, other: str
) -> None:
    # WRITE: sends an empty change to the script of the tests.
    answer = await resolve(allowing._send(_change(method, path + script, marker)))

    assert answer == {"ok": True}


@pytest.mark.parametrize(("method", "path", "marker", "other"), _ROUTES)
async def test_the_marker_of_the_other_feature_is_refused(
    allowing: _Clock, script: str, method: str, path: str, marker: str, other: str
) -> None:
    # WRITE: sends an empty change to the script of the tests.
    with pytest.raises(ForbiddenError) as caught:
        await resolve(allowing._send(_change(method, path + script, other)))

    assert caught.value.code == "forbiddenOrigin"


@pytest.mark.parametrize(("method", "path", "marker", "other"), _ROUTES)
async def test_a_name_that_no_script_holds_is_answered_with_404(
    allowing: _Clock, method: str, path: str, marker: str, other: str
) -> None:
    capabilities = await resolve(allowing.device.capabilities())
    if not (capabilities.oauth and capabilities.secret):
        pytest.skip("the program does not report oauth and secret")

    with pytest.raises(NotFoundError):
        await resolve(allowing._send(_change(method, path + _NONE, marker)))
