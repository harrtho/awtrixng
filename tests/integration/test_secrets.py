"""Tests of the API key calls against awtrix-linux.

The calls run against a container of their own that is started with the data
folder ``/tmp/data``: every save of a value was answered with 422 and the
message ``storage failed`` by the plain image, which by the upstream source
keeps the private store of the program beside the data folder, which is not
writable. The scripts of the prefix ``itsecret`` are installed with ``@secret``
lines that name hosts of the ``.invalid`` domain and are removed in a
``finally`` block. Only junk values are sent, and every value that a test saves
is erased again in a ``finally`` block. Only what was seen on awtrix-linux is
asserted, not what a clock does. A TC002 was not asked.

The tests that change the container carry the comment ``WRITE``, as a convention
of this folder.
"""

from collections.abc import AsyncIterator, Iterator

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    InvalidValueError,
    NotFoundError,
)
from tests.clients import resolve
from tests.integration.containers import start_container
from tests.integration.guard import check_target

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "itsecret"
_ONE = f"{_PREFIX}-one"
_TWO = f"{_PREFIX}-two"
_NO_LINE = f"{_PREFIX}-none"
_BAD = f"{_PREFIX}-bad"
_BODY = "class Tiny\n  def draw()\n    clear()\n  end\nend\nreturn Tiny()\n"
_SCRIPTS = {
    _ONE: (
        '# @secret api_key label="API key" help="junk help" '
        f"hosts=api.example.invalid\n{_BODY}"
    ),
    _TWO: (
        "# @secret zeta hosts=b.example.invalid,a.example.invalid,a.example.invalid\n"
        f'# @secret alpha label="A" hosts=c.example.invalid\n{_BODY}'
    ),
    _NO_LINE: _BODY,
    _BAD: f"# @secret key\n{_BODY}",
}
_JUNK = "junk-not-a-key-0001"


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    """Return the address of a container of its own, with a writable store."""
    with start_container("awtrixng-secrets-test", "--data", "/tmp/data") as started:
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


async def _erase(clock: _Clock, name: str, *keys: str) -> None:
    for key in keys:
        await resolve(clock.secrets.delete(name, key))


@pytest.fixture
async def scripts(clock: _Clock) -> AsyncIterator[None]:
    """Install the scripts of the tests, and remove them afterwards."""
    capabilities = await resolve(clock.device.capabilities())
    if not capabilities.secret:
        pytest.skip("the program does not report secret")
    await _remove(clock)
    try:
        for name, source in _SCRIPTS.items():
            (await resolve(clock.scripts.install(name, source))).raise_for_error()
        yield
    finally:
        await _remove(clock)


@pytest.mark.usefixtures("scripts")
async def test_the_list_holds_the_scripts_with_a_line(clock: _Clock) -> None:
    names = await resolve(clock.secrets.list())

    assert {name for name in names if name.startswith(_PREFIX)} == {_ONE, _TWO, _BAD}


@pytest.mark.usefixtures("scripts")
async def test_a_fresh_script_has_its_keys_without_a_value(clock: _Clock) -> None:
    one = await resolve(clock.secrets.get(_ONE))
    two = await resolve(clock.secrets.get(_TWO))

    assert one.invalid is None
    assert [(key.key, key.label, key.help, key.is_set) for key in one.keys] == [
        ("api_key", "API key", "junk help", False)
    ]
    assert one.keys[0].hosts == ["api.example.invalid"]
    assert [(key.key, key.label, key.help, key.is_set) for key in two.keys] == [
        ("zeta", "", "", False),
        ("alpha", "A", "", False),
    ]
    assert two.keys[0].hosts == ["a.example.invalid", "b.example.invalid"]


@pytest.mark.usefixtures("scripts")
async def test_a_bad_line_is_answered_with_the_reason_and_no_keys(
    clock: _Clock,
) -> None:
    status = await resolve(clock.secrets.get(_BAD))

    assert status.keys == []
    assert status.invalid is not None
    assert status.invalid.startswith("@secret:")


@pytest.mark.usefixtures("scripts")
@pytest.mark.parametrize("name", [_NO_LINE, f"{_PREFIX}-unknown"])
async def test_a_script_without_a_line_or_unknown_is_not_found(
    clock: _Clock, name: str
) -> None:
    with pytest.raises(NotFoundError):
        await resolve(clock.secrets.get(name))


@pytest.mark.usefixtures("scripts")
async def test_a_value_is_saved_never_read_back_and_erased(clock: _Clock) -> None:
    # WRITE: saves a junk value for a script of the tests, and erases it again.
    try:
        await resolve(clock.secrets.set(_ONE, {"api_key": _JUNK}))
        saved = await resolve(clock.secrets.get(_ONE))
        listed = await resolve(clock.secrets.list())
        await resolve(clock.secrets.set(_ONE, {"api_key": ""}))
        erased = await resolve(clock.secrets.get(_ONE))
    finally:
        await _erase(clock, _ONE, "api_key")

    assert saved.keys[0].is_set is True
    assert erased.keys[0].is_set is False
    for answer in (saved, listed, erased):
        assert _JUNK not in repr(answer)
        assert _JUNK not in str(answer)
    assert _JUNK not in saved.model_dump_json()


@pytest.mark.usefixtures("scripts")
async def test_a_key_that_is_not_named_keeps_its_value(clock: _Clock) -> None:
    # WRITE: saves junk values for a script of the tests, and erases them again.
    try:
        await resolve(clock.secrets.set(_TWO, {"zeta": _JUNK}))
        await resolve(clock.secrets.set(_TWO, {"alpha": f"{_JUNK}-2"}))
        both = await resolve(clock.secrets.get(_TWO))
        await resolve(clock.secrets.delete(_TWO, "zeta"))
        one_left = await resolve(clock.secrets.get(_TWO))
    finally:
        await _erase(clock, _TWO, "zeta", "alpha")

    assert [key.is_set for key in both.keys] == [True, True]
    assert [key.is_set for key in one_left.keys] == [False, True]


@pytest.mark.usefixtures("scripts")
async def test_a_request_with_an_undeclared_key_changes_nothing(
    clock: _Clock,
) -> None:
    # WRITE: the program refuses the whole request, and nothing is saved.
    try:
        with pytest.raises(InvalidValueError) as caught:
            await resolve(clock.secrets.set(_TWO, {"alpha": _JUNK, "other_key": "x"}))
        status = await resolve(clock.secrets.get(_TWO))
    finally:
        await _erase(clock, _TWO, "zeta", "alpha")

    assert caught.value.message == "unknown key"
    assert [key.is_set for key in status.keys] == [False, False]


@pytest.mark.usefixtures("scripts")
async def test_a_value_of_512_bytes_is_taken(clock: _Clock) -> None:
    # WRITE: saves a junk value of the longest size, and erases it again.
    try:
        await resolve(clock.secrets.set(_ONE, {"api_key": "a" * 512}))
        status = await resolve(clock.secrets.get(_ONE))
    finally:
        await _erase(clock, _ONE, "api_key")

    assert status.keys[0].is_set is True


@pytest.mark.usefixtures("scripts")
async def test_a_delete_is_answered_without_a_value_and_refused_for_an_undeclared_key(
    clock: _Clock,
) -> None:
    # WRITE: erases what a script of the tests does not hold.
    await resolve(clock.secrets.delete(_ONE, "api_key"))
    await resolve(clock.secrets.delete(_ONE, "api_key"))
    with pytest.raises(InvalidValueError) as caught:
        await resolve(clock.secrets.delete(_ONE, "other_key"))

    assert caught.value.message == "unknown key"


@pytest.mark.usefixtures("scripts")
async def test_a_script_with_a_bad_line_takes_no_value(clock: _Clock) -> None:
    # WRITE: the program refuses the save, and nothing is saved.
    with pytest.raises(InvalidValueError) as caught:
        await resolve(clock.secrets.set(_BAD, {"key": _JUNK}))

    assert caught.value.message is not None
    assert caught.value.message.startswith("@secret:")


@pytest.mark.usefixtures("scripts")
@pytest.mark.parametrize("name", [_NO_LINE, f"{_PREFIX}-unknown"])
async def test_a_script_without_a_line_or_unknown_takes_no_value(
    clock: _Clock, name: str
) -> None:
    # WRITE: the program refuses the save with 404, and nothing is saved.
    with pytest.raises(NotFoundError):
        await resolve(clock.secrets.set(name, {"key": _JUNK}))
    with pytest.raises(NotFoundError):
        await resolve(clock.secrets.delete(name, "key"))
