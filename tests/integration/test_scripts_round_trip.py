"""Test of the whole life of a script on awtrix-linux.

One test installs a script that has two settings and stores a value, reads its
source, its settings and its data, changes a setting and a value, replaces the
source only if it is still the one that was read, stores sounds for it from bytes
and from a path, lists and deletes them, reads what scripts share, and removes
the script with its sounds. Afterwards nothing of the test is left: no app, no
file in ``/SCRIPTS``, no sound, and the storage in use is the one of the start.
The calls are the ones of ``scripts`` and the routes they use. They never play
anything: no route that plays a sound is used, the fixture script has no sound
call and no loop, and the groups of the audio state are checked to be absent or
not playing before and after.
Only what was seen on awtrix-linux is asserted, not what a clock does.

The test installs scripts whose names begin with ``itlife`` and removes every app
and every file of ``/SCRIPTS`` of that prefix, and every sound of a script of
that prefix, before and after the test, so that none is left. The apps and the
files are looked at for that prefix only, as the program may hold scripts of
others. What the single calls answer in every case is checked in
``test_scripts.py``.

The tests that change the clock carry the comment ``WRITE``, as a convention of
this folder: they change the clock in ``AWTRIX_LINUX_URL`` and put it back.
"""

import hashlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AwtrixClient,
    ConflictError,
    NotFoundError,
    ScriptConfig,
    ScriptSoundList,
    UnavailableError,
)
from tests.clients import resolve

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "itlife"
# Two settings, a value that counts the starts, and one draw without a loop.
_HEADER = (
    '# @config who   text   "Your name" default="World" maxlen=8\n'
    '# @config every number "Refresh"   default=15 min=1 max=60 unit=min\n'
)
_BODY = (
    "class Tiny\n  def init()\n"
    '    var c = store.get("starts")\n'
    '    store.set("starts", c == nil ? 1 : c + 1)\n'
    "  end\n  def draw()\n    clear()\n  end\nend\nreturn Tiny()\n"
)
_SOURCE = _HEADER + _BODY
_REPLACEMENT = "# replaced\n" + _SOURCE
_STALE = "# not what is stored\n" + _SOURCE
_TINY = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" + b"\x00" * 413


async def _apps(clock: _Clock) -> list[str]:
    apps = await resolve(clock.apps.list())
    return [app.name for app in apps if app.name.startswith(_PREFIX)]


async def _files(clock: _Clock) -> list[str]:
    files = await resolve(clock.files.list("/SCRIPTS"))
    # The clock lists the files in the order of its folder, which is not the same
    # on every computer, so the names are sorted here.
    return sorted(f.name for f in files.files if f.name and f.name.startswith(_PREFIX))


async def _sound_owners(clock: _Clock) -> list[str]:
    """Return the scripts of the prefix that have sounds, installed or not."""
    listed = await resolve(clock.audio.mp3.list())
    return [
        script.name
        for script in listed.scripts or []
        if script.name and script.name.startswith(_PREFIX)
    ]


async def _used(clock: _Clock) -> int:
    used = (await resolve(clock.files.list("/ICONS"))).used_bytes
    assert used is not None
    return used


async def _remove_leftovers(clock: _Clock) -> None:
    """Remove every app, file and sound of the tests, and raise failures."""
    errors: list[Exception] = []
    names = {
        *await _apps(clock),
        # A name has no dot: ``name.ax`` and ``name.store.json`` belong to it.
        *(file.partition(".")[0] for file in await _files(clock)),
        *await _sound_owners(clock),
    }
    for name in sorted(names):
        for step in (clock.scripts.sounds.delete_all, clock.apps.delete):
            try:
                await resolve(step(name))
            except NotFoundError:
                pass
            except Exception as error:  # noqa: BLE001
                errors.append(error)
    # A file of the prefix that no app or sound named is removed as a file.
    for file in await _files(clock):
        try:
            await resolve(clock.files.delete(f"/SCRIPTS/{file}"))
        except NotFoundError:
            pass
        except Exception as error:  # noqa: BLE001
            errors.append(error)
    if errors:
        raise ExceptionGroup("scripts were left on the clock", errors)
    assert await _apps(clock) == []
    assert await _files(clock) == []
    assert await _sound_owners(clock) == []


@pytest.fixture
async def lived(clock: _Clock) -> AsyncIterator[_Clock]:
    """Return the client, and remove everything of the tests before and after.

    What an earlier run that crashed left is removed before the test as well.
    """
    await _remove_leftovers(clock)
    try:
        yield clock
    finally:
        await _remove_leftovers(clock)


async def _assert_nothing_plays(clock: _Clock) -> None:
    """Check that the alerts, the apps and the radio are absent or not playing."""
    state = await resolve(clock.audio.state())
    for group in (state.alert, state.app, state.radio):
        assert group is None or not group.playing


async def _config(clock: _Clock, name: str) -> ScriptConfig:
    result: ScriptConfig = await resolve(clock.scripts.config(name))
    return result


async def _sounds(clock: _Clock, name: str) -> ScriptSoundList:
    result: ScriptSoundList = await resolve(clock.scripts.sounds.list(name))
    return result


def _listed(sounds: ScriptSoundList) -> dict[str, tuple[int | None, str | None]]:
    return {f.name: (f.size, f.sha256) for f in sounds.files if f.name is not None}


def _assert_within(used: int, expected: int) -> None:
    """Check the storage in use, which counts the whole data folder.

    The settings file of the clock can change by a byte or two between two reads,
    so the figure may differ a little from the expected one.
    """
    assert expected - 8 <= used <= expected + 8


async def _install(clock: _Clock, name: str) -> None:
    """Install the script, and fail with a reason if the clock cannot script."""
    capabilities = await resolve(clock.device.capabilities())
    assert capabilities.script_updates is True, (
        "the clock does not offer scriptUpdates: the program needs the build "
        "with scripting"
    )
    try:
        result = await resolve(clock.scripts.install(name, _SOURCE))
    except UnavailableError as error:
        pytest.fail(
            f"the clock answered 503 ({error}): it is a headless build with "
            "no scripting"
        )
    assert (result.ok, result.name, result.error) == (True, name, None)
    result.raise_for_error()


async def test_a_script_is_installed_changed_updated_given_sounds_and_removed(
    lived: _Clock, tmp_path: Path
) -> None:
    # WRITE: installs a script of the tests, changes it and removes it.
    name = f"{_PREFIX}-a"
    used_at_start = await _used(lived)
    await _assert_nothing_plays(lived)

    await _install(lived, name)
    assert await resolve(lived.scripts.source(name)) == _SOURCE
    assert await _apps(lived) == [name]
    # The script stores a value, so that its data are in a file of their own.
    assert await _files(lived) == [f"{name}.ax", f"{name}.store.json"]

    # The settings, and a change of one of them, which starts the script again.
    config = await _config(lived, name)
    assert (config.name, config.warnings) == (name, [])
    assert [(f.key, f.type) for f in config.fields] == [
        ("who", "text"),
        ("every", "number"),
    ]
    assert (config.field("who").value, config.field("every").value) == ("World", 15)
    changed = await resolve(lived.scripts.update_config(name, {"who": "Ada"}))
    changed.raise_for_error()
    after = await _config(lived, name)
    assert (after.field("who").value, after.field("every").value) == ("Ada", 15)

    # The data, which the script filled and a request changes.
    # The start counter is not compared exactly: a restart may happen more than once.
    starts = (await resolve(lived.scripts.data(name)))["starts"]
    assert isinstance(starts, int)
    assert starts >= 2
    stored = await resolve(lived.scripts.update_data(name, {"note": "hello"}))
    stored.raise_for_error()
    data = await resolve(lived.scripts.data(name))
    assert data["note"] == "hello"
    assert set(data) == {"starts", "note"}
    assert isinstance(data["starts"], int)
    assert data["starts"] >= starts + 1
    assert isinstance(await resolve(lived.scripts.shared()), list)

    # The source is replaced only while it is the one that was read.
    read = await resolve(lived.scripts.source(name))
    update: Any = lived.scripts.update
    assert await resolve(update(name, _REPLACEMENT, expected_source=read)) is None
    assert await resolve(lived.scripts.source(name)) == _REPLACEMENT
    with pytest.raises(ConflictError) as raised:
        await resolve(update(name, _SOURCE, expected_source=_STALE))
    assert (raised.value.status, raised.value.code) == (409, "scriptChanged")
    with pytest.raises(ConflictError) as outdated:
        await resolve(update(name, _SOURCE, expected_source=read))
    assert outdated.value.code == "scriptChanged"
    assert await resolve(lived.scripts.source(name)) == _REPLACEMENT
    assert await _apps(lived) == [name]

    # The sounds, from bytes and from a path.
    empty = await _sounds(lived, name)
    assert empty.files == []
    assert empty.used_bytes is not None
    path = tmp_path / "from-path.mp3"
    path.write_bytes(_TINY)
    upload: Any = lived.scripts.sounds.upload
    assert await resolve(upload(name, _TINY, "one")) is None
    await resolve(upload(name, path))
    listed = await _sounds(lived, name)
    digest = hashlib.sha256(_TINY).hexdigest()
    assert _listed(listed) == {
        "one.mp3": (len(_TINY), digest),
        "from-path.mp3": (len(_TINY), digest),
    }
    assert listed.used_bytes is not None
    _assert_within(listed.used_bytes, empty.used_bytes + 2 * len(_TINY))
    assert [
        s.name
        for s in (await resolve(lived.audio.mp3.list())).scripts or []
        if s.name == name
    ] == [name]

    await resolve(lived.scripts.sounds.delete(name, "one"))
    assert list(_listed(await _sounds(lived, name))) == ["from-path.mp3"]
    delete_all: Any = lived.scripts.sounds.delete_all
    assert await resolve(delete_all(name)) is None
    assert (await _sounds(lived, name)).files == []
    await resolve(upload(name, _TINY, "again"))

    # Removing deletes the app, its source and its sounds.
    remove: Any = lived.scripts.remove
    assert await resolve(remove(name)) is None
    with pytest.raises(NotFoundError):
        await resolve(lived.scripts.source(name))
    assert await _apps(lived) == []
    assert await _files(lived) == []
    assert await _sound_owners(lived) == []
    _assert_within(await _used(lived), used_at_start)
    await _assert_nothing_plays(lived)


async def test_nothing_is_played_by_the_life_of_a_script(lived: _Clock) -> None:
    # WRITE: installs a script of the tests, stores a sound and removes both.
    name = f"{_PREFIX}-q"
    await _install(lived, name)
    await _assert_nothing_plays(lived)

    await resolve(lived.scripts.sounds.upload(name, _TINY, "one"))
    await _assert_nothing_plays(lived)
    await resolve(lived.scripts.update_config(name, {"who": "Eva"}))
    await _assert_nothing_plays(lived)
    await resolve(lived.scripts.remove(name))

    await _assert_nothing_plays(lived)
