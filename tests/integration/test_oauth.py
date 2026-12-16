"""Tests of the script sign-in calls against awtrix-linux.

The calls run against a container of their own that is started with the data
folder ``/tmp/data``: the plain image keeps the private store of a script in the
parent of its data folder, which is not writable, so that every save of a client
was answered with 422 and the message ``storage failed``. The scripts of the
prefix ``itoauth`` are installed with the lines ``@oauth`` that name hosts of the
``.invalid`` domain and are removed in a ``finally`` block. Only junk values are
sent. A ``finish`` with the state that ``start`` returned is never sent, as the
program would exchange the code with the host of the provider; only a ``finish``
with a wrong state is. Only what was seen on awtrix-linux is asserted, not what a
clock does. A TC002 was not asked.

The tests that change the container carry the comment ``WRITE``, as a convention
of this folder.
"""

import base64
import json
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    InvalidValueError,
    NotFoundError,
    WebUiRoutesDisabledError,
)
from tests.clients import resolve
from tests.integration.containers import start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "itoauth"
_PKCE = f"{_PREFIX}-pkce"
_PLAIN = f"{_PREFIX}-plain"
_NO_LINE = f"{_PREFIX}-none"
_BAD = f"{_PREFIX}-bad"
_BODY = "class Tiny\n  def draw()\n    clear()\n  end\nend\nreturn Tiny()\n"
_LINE = (
    "# @oauth authorize=https://accounts.example.invalid/authorize "
    "token=https://accounts.example.invalid/token api=api.example.invalid "
    'scope="read"'
)
_SCRIPTS = {
    _PKCE: f"{_LINE} pkce\n{_BODY}",
    _PLAIN: f"{_LINE}\n{_BODY}",
    _NO_LINE: _BODY,
    _BAD: "# @oauth authorize=http://accounts.example.invalid/authorize\n" + _BODY,
}
_ORIGIN = "http://127.0.0.1:8080"


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    """Return the address of a container of its own, with a writable store."""
    with start_container("awtrixng-oauth-test", "--data", "/tmp/data") as started:
        address = started.wait_until_answering()
        check_target(address, allow_remote=False)
        yield address


@pytest.fixture(params=["sync", "async"])
async def clock(request: pytest.FixtureRequest, url: str) -> AsyncIterator[_Clock]:
    """Return a client that may send the web UI headers, once of each kind."""
    if request.param == "sync":
        with AwtrixClient(url, allow_web_ui_routes=True) as sync_client:
            yield sync_client
    else:
        async with AsyncAwtrixClient(url, allow_web_ui_routes=True) as async_client:
            yield async_client


async def _remove(clock: _Clock) -> None:
    for app in await resolve(clock.apps.list()):
        if app.name.startswith(_PREFIX):
            try:
                await resolve(clock.apps.delete(app.name))
            except NotFoundError:
                pass


@pytest.fixture
async def scripts(clock: _Clock) -> AsyncIterator[None]:
    """Install the scripts of the tests, and remove them afterwards."""
    capabilities = await resolve(clock.device.capabilities())
    if not capabilities.oauth:
        pytest.skip("the program does not report oauth")
    await _remove(clock)
    try:
        for name, source in _SCRIPTS.items():
            (await resolve(clock.scripts.install(name, source))).raise_for_error()
        yield
    finally:
        await _remove(clock)


@pytest.mark.usefixtures("scripts")
async def test_the_list_holds_the_scripts_with_a_line(clock: _Clock) -> None:
    answer = await resolve(clock.oauth.list())

    names = {app.name for app in answer.apps if app.name.startswith(_PREFIX)}
    assert names == {_PKCE, _PLAIN, _BAD}
    assert answer.redirect_uri.startswith("https://")


@pytest.mark.usefixtures("scripts")
async def test_a_script_without_a_sign_in_is_signed_out_with_no_client(
    clock: _Clock,
) -> None:
    status = await resolve(clock.oauth.get(_PKCE))

    assert (status.state, status.client_id, status.client_secret_set) == (
        "signedOut",
        "",
        False,
    )
    assert status.pkce is True
    assert status.provider == "accounts.example.invalid"


@pytest.mark.usefixtures("scripts")
async def test_a_bad_line_is_listed_with_the_reason(clock: _Clock) -> None:
    status = await resolve(clock.oauth.get(_BAD))

    assert status.invalid


@pytest.mark.usefixtures("scripts")
@pytest.mark.parametrize("name", [_NO_LINE, f"{_PREFIX}-unknown"])
async def test_a_script_without_a_line_or_unknown_is_not_found(
    clock: _Clock, name: str
) -> None:
    with pytest.raises(NotFoundError):
        await resolve(clock.oauth.get(name))


@pytest.mark.usefixtures("scripts")
@pytest.mark.parametrize(
    ("client_id", "client_secret", "message"),
    [
        ("a" * 257, None, "invalid client id"),
        ("café", None, "invalid client id"),
        (None, "a" * 513, "invalid client secret"),
    ],
    ids=["long-id", "non-ascii-id", "long-secret"],
)
async def test_a_value_that_the_clock_refuses_is_an_invalid_value(
    clock: _Clock, client_id: str | None, client_secret: str | None, message: str
) -> None:
    # WRITE: the program refuses the value, and nothing is saved.
    with pytest.raises(InvalidValueError) as caught:
        await resolve(
            clock.oauth.set_client(
                _PKCE, client_id=client_id, client_secret=client_secret
            )
        )

    assert caught.value.message == message


@pytest.mark.usefixtures("scripts")
async def test_the_client_is_saved_kept_and_cleared(clock: _Clock) -> None:
    # WRITE: saves a junk client for a script of the tests.
    await resolve(clock.oauth.set_client(_PLAIN, client_id="junk-id"))
    await resolve(clock.oauth.set_client(_PLAIN, client_secret="junk-secret"))
    saved = await resolve(clock.oauth.get(_PLAIN))
    await resolve(clock.oauth.set_client(_PLAIN, clear_secret=True))
    cleared = await resolve(clock.oauth.get(_PLAIN))
    await resolve(clock.oauth.sign_out(_PLAIN))
    kept = await resolve(clock.oauth.get(_PLAIN))

    assert (saved.client_id, saved.client_secret_set) == ("junk-id", True)
    assert (cleared.client_id, cleared.client_secret_set) == ("junk-id", False)
    assert kept.client_id == "junk-id"
    assert kept.state == "signedOut"


@pytest.mark.usefixtures("scripts")
async def test_start_returns_an_address_whose_state_holds_the_origin(
    clock: _Clock,
) -> None:
    # WRITE: starts a sign-in of a script of the tests; no code is exchanged.
    await resolve(clock.oauth.set_client(_PKCE, client_id="junk-id"))

    address = await resolve(clock.oauth.start(_PKCE))
    await resolve(clock.oauth.sign_out(_PKCE))

    assert address.startswith("https://accounts.example.invalid/authorize?")
    state = dict(part.split("=", 1) for part in address.split("?", 1)[1].split("&"))[
        "state"
    ]
    padded = state + "=" * (-len(state) % 4)
    decoded = json.loads(base64.urlsafe_b64decode(padded))
    assert decoded["a"] == _PKCE
    assert decoded["r"].startswith("http://127.0.0.1:")


@pytest.mark.usefixtures("scripts")
async def test_a_finish_with_a_wrong_state_is_an_invalid_value(clock: _Clock) -> None:
    # WRITE: the program drops nothing and exchanges nothing for a wrong state.
    await resolve(clock.oauth.set_client(_PKCE, client_id="junk-id"))
    try:
        await resolve(clock.oauth.start(_PKCE))
        with pytest.raises(InvalidValueError) as caught:
            await resolve(
                clock.oauth.finish(_PKCE, code="junk-code", state="junk-state")
            )
    finally:
        await resolve(clock.oauth.sign_out(_PKCE))

    assert caught.value.message == "sign-in expired or unknown"


@pytest.mark.usefixtures("scripts")
async def test_a_sign_out_is_answered_when_nothing_is_signed_in(clock: _Clock) -> None:
    # WRITE: signs out a script of the tests that was never signed in.
    await resolve(clock.oauth.sign_out(_PLAIN))
    await resolve(clock.oauth.sign_out(_PLAIN))


async def test_a_client_that_may_not_use_the_web_ui_sends_nothing(url: str) -> None:
    sent: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(500)

    transport = httpx.MockTransport(record)
    with (
        AwtrixClient(url, transport=transport) as client,
        pytest.raises(WebUiRoutesDisabledError),
    ):
        client.oauth.sign_out(_PLAIN)
    async with AsyncAwtrixClient(url, transport=transport) as async_client:
        with pytest.raises(WebUiRoutesDisabledError):
            await async_client.oauth.sign_out(_PLAIN)

    assert sent == []
