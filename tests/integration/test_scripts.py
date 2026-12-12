"""Tests of ``scripts`` against awtrix-linux.

They install, read, replace and conditionally update scripts of the prefix
``itscript`` and never play anything: a fixture script draws once and has no loop. Only what was seen on
awtrix-linux is asserted, not what a clock does.

A test installs scripts whose names begin with ``itscript`` and removes every
app of that prefix in a ``finally`` block, which also removes its source, so
that none is left. The apps and the files of ``/SCRIPTS`` are looked at for that
prefix only, as the program may hold scripts of others. No test installs a name
that does not carry the prefix, so that no script of another user can be
replaced: the shortest name of one character is checked without a clock only.

The tests that change the clock carry the comment ``WRITE``, as a convention of
this folder: they change the clock in ``AWTRIX_LINUX_URL`` and put it back.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    ConflictError,
    InvalidValueError,
    NotFoundError,
    ScriptError,
)
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "itscript"
# Draws once and has no loop.
_GOOD = (
    'class Tiny\n  def draw()\n    clear()\n    text(1, 6, "ok", 0x00FF00)\n'
    "  end\nend\nreturn Tiny()\n"
)
_BAD = "class Tiny\n  def draw(\nend\nreturn Tiny()\n"
_OTHER = "class Other\n  def draw()\n    clear()\n  end\nend\nreturn Other()\n"


async def _apps(clock: _Clock) -> list[str]:
    apps = await resolve(clock.apps.list())
    return [app.name for app in apps if app.name.startswith(_PREFIX)]


async def _files(clock: _Clock) -> list[str]:
    files = await resolve(clock.files.list("/SCRIPTS"))
    return [f.name for f in files.files if f.name and f.name.startswith(_PREFIX)]


async def _remove_leftovers(clock: _Clock) -> None:
    """Remove every app of the tests, and raise failures."""
    errors: list[Exception] = []
    for name in await _apps(clock):
        try:
            await resolve(clock.apps.delete(name))
        except NotFoundError:
            pass
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    # A file of the prefix without an app is removed with the app route as well.
    for file in await _files(clock):
        try:
            await resolve(clock.apps.delete(file.removesuffix(".ax")))
        except NotFoundError:
            pass
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    if errors:
        raise ExceptionGroup("scripts were left on the clock", errors)
    assert await _apps(clock) == []
    assert await _files(clock) == []


@pytest.fixture
async def scripts(clock: _Clock) -> AsyncIterator[_Clock]:
    """Return the client, and remove every script of the tests.

    What an earlier run that crashed left is removed before the test as well.
    """
    await _remove_leftovers(clock)
    try:
        yield clock
    finally:
        await _remove_leftovers(clock)


async def _install(clock: _Clock, name: str, source: str) -> Any:
    return await resolve(clock.scripts.install(name, source))


async def _source(clock: _Clock, name: str) -> str:
    return await resolve(clock.scripts.source(name))


# The round trip.


async def test_a_script_is_installed_read_and_deleted(scripts: _Clock) -> None:
    # WRITE: installs and deletes a script of the tests.
    result = await _install(scripts, f"{_PREFIX}-a", _GOOD)

    assert (result.ok, result.name, result.error) == (True, f"{_PREFIX}-a", None)
    result.raise_for_error()
    assert await _source(scripts, f"{_PREFIX}-a") == _GOOD
    assert await _apps(scripts) == [f"{_PREFIX}-a"]
    assert await _files(scripts) == [f"{_PREFIX}-a.ax"]

    await resolve(scripts.apps.delete(f"{_PREFIX}-a"))

    assert await _apps(scripts) == []
    with pytest.raises(NotFoundError):
        await _source(scripts, f"{_PREFIX}-a")


async def test_a_script_is_replaced_and_installing_it_again_is_safe(
    scripts: _Clock,
) -> None:
    # WRITE: installs a script of the tests three times.
    name = f"{_PREFIX}-r"

    await _install(scripts, name, _GOOD)
    await _install(scripts, name, _GOOD)
    assert await _source(scripts, name) == _GOOD

    await _install(scripts, name, _OTHER)

    assert await _source(scripts, name) == _OTHER
    assert await _apps(scripts) == [name]
    assert await _files(scripts) == [f"{name}.ax"]


# A script with an error is installed all the same.


async def test_a_script_that_does_not_compile_is_installed_with_its_error(
    scripts: _Clock,
) -> None:
    # WRITE: installs a script of the tests that does not compile and fixes it.
    name = f"{_PREFIX}-e"

    result = await _install(scripts, name, _BAD)

    assert (result.ok, result.name) == (True, name)
    assert result.error is not None
    assert result.error.message.startswith("syntax_error")
    assert result.error.line == 3
    assert result.error.hook is None
    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()
    assert raised.value.line == 3
    assert await _source(scripts, name) == _BAD
    assert await _apps(scripts) == [name]
    (listed,) = [a for a in await resolve(scripts.apps.list()) if a.name == name]
    assert listed.error is not None
    assert listed.error.message == result.error.message

    fixed = await _install(scripts, name, _GOOD)

    assert fixed.error is None
    fixed.raise_for_error()
    assert await _source(scripts, name) == _GOOD
    (listed,) = [a for a in await resolve(scripts.apps.list()) if a.name == name]
    assert listed.error is None


async def test_an_error_in_setup_names_the_hook(scripts: _Clock) -> None:
    # WRITE: installs a script of the tests that fails in its setup.
    source = (
        "class Tiny\n  def setup()\n    var x = nil\n    x.nothing()\n  end\n"
        "  def draw()\n    clear()\n  end\nend\nreturn Tiny()\n"
    )

    result = await _install(scripts, f"{_PREFIX}-h", source)

    assert result.error is not None
    assert (result.error.line, result.error.hook) == (4, "setup")
    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()
    assert raised.value.hook == "setup"


# The text is stored as it was sent.


@pytest.mark.parametrize(
    "source",
    [
        _GOOD.rstrip("\n"),
        _GOOD.replace("\n", "\r\n"),
        _GOOD.replace("\n", "\r"),
        "# äöü € \U0001f600 \U00010348\n" + _GOOD,
        "\ufeff" + _GOOD,
        "# tab\there\n" + _GOOD,
        _GOOD + "\n\n\n",
    ],
    ids=["no-newline", "crlf", "cr", "unicode", "bom", "tab", "blank-lines"],
)
async def test_the_source_comes_back_as_it_was_sent(
    scripts: _Clock, source: str
) -> None:
    # WRITE: installs a script of the tests.
    name = f"{_PREFIX}-t"

    await _install(scripts, name, source)

    assert await _source(scripts, name) == source


async def test_a_source_of_several_hundred_kibibytes_is_sent(scripts: _Clock) -> None:
    # WRITE: installs a script of the tests of 300 KiB.
    source = "# " + "y" * (300 * 1024) + "\n" + _GOOD
    name = f"{_PREFIX}-big"

    result = await _install(scripts, name, source)

    assert result.error is None
    assert await _source(scripts, name) == source


# What the clock decides about the source and the names.


async def test_an_empty_source_is_refused_and_nothing_is_stored(
    scripts: _Clock,
) -> None:
    # WRITE: installs an empty source under a name of the tests.
    name = f"{_PREFIX}-empty"

    with pytest.raises(InvalidValueError) as caught:
        await _install(scripts, name, "")

    assert (caught.value.status, caught.value.field) == (422, "source")
    assert await _apps(scripts) == []
    assert await _files(scripts) == []
    with pytest.raises(NotFoundError):
        await _source(scripts, name)


@pytest.mark.parametrize("source", ["   ", "\n", "\r\n"])
async def test_a_source_of_whitespace_is_stored_with_an_error(
    scripts: _Clock, source: str
) -> None:
    # WRITE: installs a script of the tests that holds whitespace only.
    name = f"{_PREFIX}-w"

    result = await _install(scripts, name, source)

    assert result.error is not None
    assert (result.error.line, result.error.hook) == (None, None)
    assert "return" in result.error.message
    assert await _source(scripts, name) == source
    assert await _apps(scripts) == [name]


async def test_a_script_that_does_not_exist_is_not_found(scripts: _Clock) -> None:
    with pytest.raises(NotFoundError) as caught:
        await _source(scripts, f"{_PREFIX}-none")

    assert caught.value.code == "notFound"


async def test_the_name_of_a_built_in_app_is_refused_by_the_clock(
    scripts: _Clock,
) -> None:
    # WRITE: installs a script under the name of a built-in app, which is refused.
    with pytest.raises(InvalidValueError) as caught:
        await _install(scripts, "Time", _GOOD)

    assert (caught.value.status, caught.value.field) == (422, "name")
    assert await _apps(scripts) == []


_LONGEST = f"{_PREFIX}-{'y' * 23}"


async def test_the_longest_name_is_installed(scripts: _Clock) -> None:
    # WRITE: installs a script of 32 characters in its name.
    assert len(_LONGEST) == 32

    result = await _install(scripts, _LONGEST, _GOOD)

    assert result.name == _LONGEST
    assert await _source(scripts, _LONGEST) == _GOOD


_TOO_LONG = _PREFIX + "x" * 29
_REFUSED_HERE = [
    "active",
    "next",
    "previous",
    "order",
    "",
    _TOO_LONG,
    f"{_PREFIX} b",
    f"{_PREFIX}/b",
    f"{_PREFIX}\u00e4",
]


class _Counting(httpx.BaseTransport, httpx.AsyncBaseTransport):
    """Sends over the network and counts the requests."""

    def __init__(self) -> None:
        self.requests = 0
        self._sync = httpx.HTTPTransport()
        self._async = httpx.AsyncHTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        return self._sync.handle_request(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        return await self._async.handle_async_request(request)


@pytest.mark.parametrize("name", _REFUSED_HERE)
async def test_a_name_that_is_refused_here_sends_nothing(
    linux_url: str, name: str
) -> None:
    # Reads and installs with names that are refused before anything is sent.
    counting = _Counting()
    async with AsyncAwtrixClient(linux_url, transport=counting) as asynchronous:
        with pytest.raises(ValueError, match=r"."):
            await asynchronous.scripts.install(name, _GOOD)
        with pytest.raises(ValueError, match=r"."):
            await asynchronous.scripts.source(name)
    with AwtrixClient(linux_url, transport=counting) as synchronous:
        with pytest.raises(ValueError, match=r"."):
            synchronous.scripts.install(name, _GOOD)
        with pytest.raises(ValueError, match=r"."):
            synchronous.scripts.source(name)

    assert counting.requests == 0


@pytest.mark.parametrize(
    "name",
    [
        "active",
        "next",
        "previous",
        "order",
        _TOO_LONG,
        f"{_PREFIX}%20b",
        f"{_PREFIX}%2Fb",
    ],
)
def test_the_clock_refuses_the_same_names_itself(linux_url: str, name: str) -> None:
    # Sends names to the clock without the library, which refuses all of them.
    put = httpx.put(
        f"{linux_url}/api/v1/apps/script/{name}", content=_GOOD.encode(), timeout=30
    )
    get = httpx.get(f"{linux_url}/api/v1/apps/script/{name}", timeout=30)

    for answer in (put, get):
        assert answer.status_code == 400, name
        error = answer.json()["error"]
        assert (error["code"], error["field"]) == ("invalidName", "name")


# The conditional update.

_THIRD = "# third\n" + _OTHER


async def _update(
    clock: _Clock, name: str, source: str, expected_source: str | None
) -> None:
    await resolve(clock.scripts.update(name, source, expected_source=expected_source))


async def _app(clock: _Clock, name: str) -> Any:
    (listed,) = [a for a in await resolve(clock.apps.list()) if a.name == name]
    return listed


async def test_the_clock_has_the_capability_of_the_update(scripts: _Clock) -> None:
    capabilities = await resolve(scripts.device.capabilities())

    assert capabilities.script_updates is True


async def test_a_script_is_created_with_no_expected_source(scripts: _Clock) -> None:
    # WRITE: creates a script of the tests.
    name = f"{_PREFIX}-uc"

    await _update(scripts, name, _GOOD, None)

    assert await _source(scripts, name) == _GOOD
    assert await _apps(scripts) == [name]
    assert await _files(scripts) == [f"{name}.ax"]
    assert (await _app(scripts, name)).error is None


async def test_a_source_that_was_read_is_updated_with_it(scripts: _Clock) -> None:
    # WRITE: creates a script of the tests and replaces it twice.
    name = f"{_PREFIX}-ur"
    await _install(scripts, name, _GOOD)

    read = await _source(scripts, name)
    await _update(scripts, name, _OTHER, read)
    assert await _source(scripts, name) == _OTHER

    await _update(scripts, name, _THIRD, await _source(scripts, name))

    assert await _source(scripts, name) == _THIRD
    assert await _apps(scripts) == [name]
    assert (await _app(scripts, name)).error is None


async def test_a_stale_expected_source_is_a_conflict_and_changes_nothing(
    scripts: _Clock,
) -> None:
    # WRITE: creates a script of the tests and tries to replace it twice.
    name = f"{_PREFIX}-us"
    await _install(scripts, name, _GOOD)
    await _update(scripts, name, _OTHER, _GOOD)

    with pytest.raises(ConflictError) as raised:
        await _update(scripts, name, _THIRD, _GOOD)

    assert type(raised.value) is ConflictError
    assert (raised.value.status, raised.value.code) == (409, "scriptChanged")
    assert await _source(scripts, name) == _OTHER

    with pytest.raises(ConflictError) as other:
        await _update(scripts, name, _THIRD, "# not what is stored\n")

    assert other.value.code == "scriptChanged"

    assert await _source(scripts, name) == _OTHER


async def test_no_expected_source_for_an_existing_script_is_a_conflict(
    scripts: _Clock,
) -> None:
    # WRITE: creates a script of the tests and tries to create it again.
    name = f"{_PREFIX}-un"
    await _install(scripts, name, _GOOD)

    with pytest.raises(ConflictError) as raised:
        await _update(scripts, name, _OTHER, None)

    assert raised.value.code == "scriptChanged"
    assert await _source(scripts, name) == _GOOD
    assert await _apps(scripts) == [name]


async def test_a_new_source_that_does_not_compile_leaves_the_old_script(
    scripts: _Clock,
) -> None:
    # WRITE: creates a script of the tests and tries to replace it with a bad one.
    name = f"{_PREFIX}-ub"
    await _install(scripts, name, _GOOD)

    with pytest.raises(InvalidValueError) as raised:
        await _update(scripts, name, _BAD, _GOOD)

    assert raised.value.status == 422
    assert raised.value.code == "validationFailed"
    assert raised.value.field is None
    assert raised.value.message == (
        "syntax_error: expected ')' before 'end'; old version restored"
    )
    assert await _source(scripts, name) == _GOOD
    assert await _apps(scripts) == [name]
    assert (await _app(scripts, name)).error is None


async def test_a_script_that_does_not_compile_is_not_created(scripts: _Clock) -> None:
    # WRITE: tries to create a bad script of the tests.
    name = f"{_PREFIX}-ux"

    with pytest.raises(InvalidValueError):
        await _update(scripts, name, _BAD, None)

    assert await _apps(scripts) == []
    assert await _files(scripts) == []
    with pytest.raises(NotFoundError):
        await _source(scripts, name)


async def test_a_script_to_replace_that_does_not_exist_is_not_found(
    scripts: _Clock,
) -> None:
    # WRITE: tries to replace a script of the tests that does not exist.
    name = f"{_PREFIX}-um"

    with pytest.raises(NotFoundError):
        await _update(scripts, name, _GOOD, _OTHER)

    assert await _apps(scripts) == []
    assert await _files(scripts) == []


@pytest.mark.parametrize(
    "source",
    [
        _GOOD.rstrip("\n"),
        _GOOD.replace("\n", "\r\n"),
        _GOOD.replace("\n", "\r"),
        _GOOD.replace("  def", "\tdef"),
        _GOOD + "# a \U0001f600 \u00e9\n",
        _GOOD + "# a\x00b\n",
        "\ufeff" + _GOOD,
    ],
    ids=["no-newline", "crlf", "lone-cr", "tab", "non-bmp", "nul", "bom"],
)
async def test_the_text_that_was_read_is_the_one_that_is_compared(
    scripts: _Clock, source: str
) -> None:
    # WRITE: creates a script of the tests and replaces it.
    name = f"{_PREFIX}-uk"
    await _install(scripts, name, source)
    read = await _source(scripts, name)
    assert read == source

    await _update(scripts, name, _OTHER, read)

    assert await _source(scripts, name) == _OTHER


async def test_a_text_that_differs_only_in_its_line_breaks_is_a_conflict(
    scripts: _Clock,
) -> None:
    # WRITE: creates a script of the tests with CRLF and tries to replace it.
    name = f"{_PREFIX}-ul"
    crlf = _GOOD.replace("\n", "\r\n")
    await _install(scripts, name, crlf)

    with pytest.raises(ConflictError) as raised:
        await _update(scripts, name, _OTHER, _GOOD)

    assert raised.value.code == "scriptChanged"
    assert await _source(scripts, name) == crlf


async def test_a_disabled_script_stays_disabled_after_the_update(
    scripts: _Clock,
) -> None:
    # WRITE: creates a script of the tests, disables it and replaces it.
    name = f"{_PREFIX}-ud"
    await _install(scripts, name, _GOOD)
    await resolve(scripts.apps.set_enabled(name, False))
    assert (await _app(scripts, name)).enabled is False

    await _update(scripts, name, _OTHER, _GOOD)

    assert await _source(scripts, name) == _OTHER
    assert (await _app(scripts, name)).enabled is False
