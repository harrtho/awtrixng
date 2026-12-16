# Scripts

This guide shows how to work with the scripts of a clock: installing one,
replacing it only if it is unchanged, reading and changing its settings and its
data, listing what scripts share, storing its sounds and removing it. A script is
a program in the Berry language that the clock keeps as an app. The guide points
to the [README](../README.md) for the details and to [platforms.md](platforms.md)
for what was seen on each platform. It repeats only what is needed to use the
calls. *Upstream* is the documentation of the firmware, and *awtrix-linux* is the
firmware as a Linux program.

Everything about the scripts was seen on `awtrix-linux` only. No hardware test
reads or writes a script: the transport of the hardware tests refuses every
script request, with every option. Nothing on this page plays a sound.

All methods are on `clock.scripts`, the sounds on `clock.scripts.sounds`. The
asynchronous client has the same methods, which are awaited. The library neither
compiles nor lints Berry and never changes the text of a source.

## Installing

```python
from awtrixng import AwtrixClient

SOURCE = """\
# Draws once.
class Hello
  def draw()
    clear()
    text(1, 6, "hi", 0x00FF00)
  end
end
return Hello()
"""

with AwtrixClient("awtrix.local") as clock:
    result = clock.scripts.install("hello", SOURCE)
    result.raise_for_error()
    assert clock.scripts.source("hello") == SOURCE
```

**An install that returns does not mean that the script works.** A script that
does not compile, or that fails in its `setup`, is stored all the same, and the
clock answers 200 with an `error`. `install` returns a `ScriptResult` and raises
nothing for such a script, so read `result.error` or call `raise_for_error()`,
which raises `ScriptError` with the message, the line and the hook. `install`
replaces a script of the same name, so calling it again is safe. `source` returns
the text exactly as the clock stores it. See [Scripts](../README.md#scripts).

## Updating only if unchanged

```python
from awtrixng import AwtrixClient, ConflictError

with AwtrixClient("awtrix.local") as clock:
    stored = clock.scripts.source("hello")
    try:
        clock.scripts.update("hello", stored + "# edited\n", expected_source=stored)
    except ConflictError as error:
        assert error.code == "scriptChanged"
```

`update` replaces a script only if its stored source is still exactly
`expected_source`. `expected_source=None` creates a script only if the name is
free. Give back the text that `source` returned, unmodified, as the clock compares
byte for byte.

A conflict raises `ConflictError` with the code `scriptChanged`, and the script is
left as it was. Unlike `install`, a source that does not compile raises
`InvalidValueError`, and the old script stays.

The clock must report the capability `scriptUpdates`. Without it,
`UnsupportedFeatureError` is raised before anything is sent, and `update` never
falls back to `install`. A request that timed out is not sent again, and sending
it again is not safe. See
[Updating a script only if it has not changed](../README.md#updating-a-script-only-if-it-has-not-changed).

## Settings

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    for field in clock.scripts.config("weather").fields:
        print(field.key, field.type, field.value)
    clock.scripts.update_config("weather", {"city": "Berlin"}).raise_for_error()
```

A script declares settings as `# @config` lines in its header. `config` lists them
in the order of the header, and `update_config` changes some of them, all or
nothing. **Saving restarts the script**, also for a value that is the same, and
the restarted script can fail with a 200 answer, so check the `ScriptResult` with
`raise_for_error()`. A key that the script did not declare raises
`InvalidValueError` and nothing is changed. See
[Settings of a script](../README.md#settings-of-a-script).

## Data and shared values

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    print(clock.scripts.data("game"))
    result = clock.scripts.update_data("game", {"best": [12, 40], "old": None})
    result.raise_for_error()
    for value in clock.scripts.shared():
        print(value.owner, value.key, value.type, value.value)
```

`data` reads what a script stored with `store.set` as a plain `dict`.
`update_data` sets the keys that are given and removes those whose value is
`None`. It restarts the script as well, and a key that is a setting of the script
is refused with `InvalidValueError`.

The library refuses values that destroyed data on `awtrix-linux`, with
`ValueError` and before anything is sent. The values of a script can be secrets,
and the library never logs them.

`shared` lists the values that scripts hand to each other, sorted by owner and
key, and only reads. What a script shared is dropped when the clock restarts, and
when the script is removed, saved again or restarted. See
[Data of a script and shared values](../README.md#data-of-a-script-and-shared-values).

## Sounds

```python
from pathlib import Path

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.scripts.sounds.upload("hello", Path("boost.mp3"))
    clock.scripts.sounds.upload("hello", b"...", sound="ding")
    for sound in clock.scripts.sounds.list("hello").files:
        print(sound.name, sound.size, sound.sha256)
    clock.scripts.sounds.delete("hello", "ding")
    clock.scripts.sounds.delete_all("hello")
```

The sounds of a script are MP3 files in a folder of its own. `upload` takes a path,
which is named by its stem, or bytes, which need the name of the sound. It
replaces a sound of that name, and the script has to be installed.

The clock checks the first bytes of the data only. Data that is no MP3 is refused
with 415 (`ApiError`). `delete` of a sound that is not there raises
`NotFoundError`, while `delete_all` can be repeated. A 200 for a delete is no proof
that the sounds are gone, so `list` shows what is left. These calls store and
delete files and never play a sound. See [Sounds of a script](../README.md#sounds-of-a-script).

## Removing

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.scripts.remove("hello")
    clock.scripts.remove("hello", sounds=False)
```

**`remove` deletes the sounds as well, by default.** It deletes the app, which
erases the source and the stored data, and then all sounds of the script in a
second request. `sounds=False` does what `apps.delete` does and keeps the sounds,
which a script that is installed again under the name uses. If the second request
fails, the script is already gone and its sounds are left. Both requests answer
200 when nothing is left, so the call can be repeated. See
[Sounds of a script](../README.md#sounds-of-a-script).

## Status of the script host

**Experimental.** A clock can run its scripts on a script host that it is paired
with. `script_host.status()` reads the mode, the address, the state of the link and
the script hosts that were heard, and returns a `ScriptHostStatus`. The route
follows the upstream description and may still change.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    status = clock.script_host.status()
    print(status.mode, status.host, status.link, len(status.offers))
```

`mode` is `"off"` or `"remote"`, and `link` is `"off"`, `"resolving"`, `"notFound"`,
`"down"` or `"up"`. Both are plain texts. The pairing key is read only with
`include_secrets=True`, and is a `SecretStr` that shows a mask in `repr`, `str`
and the dumps. The method is not available for a `tc002`, which raises
`UnsupportedFeatureError` before anything is sent. A pairing that was set with
`system.update` showed in `mode` and `host` at once on `awtrix-linux`, and in
`link` after the next restart only. The values `"resolving"` and `"up"` and the
offers were not seen. No hardware test reads the status: the transport of the
hardware tests refuses the path. See
[Script host](../README.md#script-host-experimental) and "Script host" in
[platforms.md](platforms.md).

## Errors

An error answer raises an `ApiError` or a subclass: `NotFoundError` for a script
that is not there, `InvalidValueError` for a 422, `ConflictError` for a changed
source, `PayloadTooLargeError` for a body that is too large, and
`UnavailableError` for a 503, which a clock with scripting switched off answered
after a restart for `update`, `update_config`, `update_data` and `shared`. A name
or a value that the library refuses raises `ValueError` and sends nothing. A
script that failed to run is no error of the call: it is the `error` of the
`ScriptResult`. See [Errors](../README.md#errors).

## What was seen where

The details of what `awtrix-linux` answered are in the sections "Source and
install", "Conditional update", "Script settings", "Script data and shared values"
and "Script sounds" of [platforms.md](platforms.md). The round trip of a script
was checked by the integration tests against `awtrix-linux`. What is described
upstream and was not seen is marked so in the README.
