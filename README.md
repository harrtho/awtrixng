# awtrixng

[![GitHub Version][shield-version]][gh-releases]
[![GitHub All Releases][shield-downloads-gh]][gh-releases]
[![PyPI Monthly][shield-downloads-pypi]][pypi-releases]
[![GitHub][shield-license]][license-mit]

A Python package for interacting with pixel clocks that run
[AWTRIX NG](https://blueforcer.github.io/awtrix-ng/), a free firmware for LED
matrix clocks that can show the time, messages, smart-home data and small custom
apps.

> **Note:** This is not an official project and it is not related to the
> AWTRIX NG project.

## Status

This is version 0.7.0, and it is alpha software. It reads the state
(`device.state`), the firmware version (`device.version`) and the capabilities
of a clock, sets and clears its indicators (`indicators.set`,
`indicators.clear`), sends and dismisses notifications (`notifications.send`,
`notifications.dismiss`), and reads and switches its display (`display.state`,
`display.on`, `display.off`), including the weather overlay that all apps share
(`display.set_overlay`), the mood light (`display.set_moodlight`,
`display.clear_moodlight`) and a picture of the screen. A notification or an app
can hold text, icons, charts, a progress bar, a palette, a drawing and, for a
notification, a sound.

It also works with the apps: it pushes, deletes (`apps.delete`), lists, shows,
switches and orders them, and reads and changes the settings of the built-in apps.
It reads, changes and resets the settings of the clock.

Version 0.3.0 adds the audio and the files. It reads the audio state and the
radio stations, replaces the stations, and plays and stops sounds. It lists,
saves and deletes the stored melodies, and lists, uploads, renames and deletes MP3
files. It lists, uploads, deletes and downloads files in the four asset folders
(icons, melodies, palettes and MP3 files), also the files of the scripts and two
lists of the clock, and it renames icons and saves, reads and removes their links
to the icon hub.

Version 0.4.0 adds the scripts. It installs a script (`scripts.install`) and
reads its source (`scripts.source`), replaces a script only if its source is
still the one that was read (`scripts.update`), reads and changes the settings
of a script (`scripts.config`, `scripts.update_config`), reads and changes the
data that a script stored (`scripts.data`, `scripts.update_data`), lists the
values that scripts share (`scripts.shared`), lists, stores and deletes the
sounds of a script (`scripts.sounds.list`, `scripts.sounds.upload`,
`scripts.sounds.delete`, `scripts.sounds.delete_all`) and removes a script with
its sounds (`scripts.remove`). It can wait until a clock answers again
(`device.wait_until_online`).

Version 0.5.0 adds the system, the maintenance of a clock and the discovery. It
reads and changes the configuration of the system (`system.get`,
`system.update`), scans for Wi-Fi networks (`system.wifi_scan`) and stores the
Wi-Fi network of a new clock (`system.configure_wifi`). It restarts a clock
(`device.reboot`), puts an ESP32 into deep sleep (`device.sleep`), resets it to
its factory state (`maintenance.factory_reset`), restores a backup
(`maintenance.restore`) and uploads a firmware (`maintenance.update_firmware`),
the last three only with `confirm=True`. It reads the log of the clock
(`device.logs`) and follows it as it grows (`device.follow_logs`). It finds the
clocks of a network by a UDP broadcast (`awtrixng.discovery.discover`) and by
mDNS (`awtrixng.discovery.discover_mdns`, which needs the extra `awtrixng[mdns]`),
and both have an asynchronous form.

Version 0.6.0 adds layouts, an audio clip and the experimental features of the
script host. A `Layout` puts a picture together from regions, for a pushed app
and a notification. `audio.play_clip` plays a WAV or MP3 recording once and
**makes a noise on a real clock**. The client option `allow_web_ui_routes` lets
the operations that act like the web page of the clock through. A body above
2 MiB is sent to `awtrix-linux`, which took one, and is refused for the other
platforms. The experimental group holds the status of the script host
(`script_host.status`), the gamepads (`gamepad.state`, `gamepad.pair` and
`gamepad.forget`), the trust in the MQTT broker (`mqtt_tls.state`,
`mqtt_tls.set_ca` and `mqtt_tls.delete_ca`), the state, the settings and the
start of the voice assistant (`voice.state`, `voice.update` and `voice.start`),
the voice pack of the speech (`speech.voice`, `speech.upload_voice` and
`speech.delete_voice`), the answer to the activation question (`activation.get`
and `activation.set`), the sign-ins of scripts with an OAuth provider
(`oauth.list`, `oauth.get`, `oauth.set_client`, `oauth.start`, `oauth.finish` and
`oauth.sign_out`) and the API keys of scripts (`secrets.list`, `secrets.get`,
`secrets.set` and `secrets.delete`). They follow the upstream description and may
still change.
`activation.set(True)` makes the clock report to the AWTRIX Hub, and by the
upstream description a report that was sent cannot be taken back. No
confirmation is asked for.

Version 0.7.0 adds a backup of the library's own kind
(`maintenance.create_backup` and `maintenance.restore_backup`) and its export to
the layout of the ZIP file of the web UI (`Backup.to_firmware_zip`), the push
again of the apps after a restart (`PushedAppKeeper` and
`AsyncPushedAppKeeper`), the virtual gamepad of a phone (`gamepad.start_remote`,
`gamepad.stop_remote` and the module `awtrixng.virtual_gamepad`) and the actions
of the script host with the pairing key (`script_host.act`). The backup, the
virtual gamepad and the actions are experimental. The version also fixes several
faults, which are listed in the changelog.

Not implemented: a command-line tool, which is planned for later, once the
library is stable, and the reading of the ZIP file of the web UI by
`Backup.from_bytes`. A backup of the library's own kind, and its export to the
ZIP file of the web UI, are described in the section Library backup
(experimental). The apps that were pushed are pushed again by `PushedAppKeeper`
when it is asked to.

The rest of the API of the firmware is not covered, for example the features that
are specific to a platform. By the rules of semantic versioning, the interface can
change between versions as long as the major version is 0.

Most of the features were seen on `awtrix-linux`, the firmware as a Linux
program, and not on a clock. On a TC001 and a TC002, the owner reported that the
hardware tests passed: the whole set on 2026-12-07, writes included, and again
on 2026-12-09 with the tests of the app list, of showing an app, of switching an
app off and on, and of reading the settings of `Time` and of the clock. No test
changes or resets the settings of a clock, or changes the settings of a built-in
app, so none of that was seen on a clock. Apart from those reads, everything
about the audio and the files was seen on `awtrix-linux` only. It has no audio
output, so no sound was played or heard, and no hardware test plays or stops a
sound. Everything about the scripts was seen on `awtrix-linux` only, and no
hardware test reads or writes a script. Everything about the system, the
restart, the reset, the restore, the firmware upload, the log and the script host
was seen on `awtrix-linux` only, and no hardware test reads or sends any of it,
and nothing about the discovery was seen on a clock. Everything that versions
0.6.0 and 0.7.0 add was seen on `awtrix-linux` at most, and nothing of it was
seen on a TC001 or a TC002: the layouts, the script host, the gamepads, the MQTT
trust, the sign-ins and the API keys were seen on `awtrix-linux`, the audio clip
only as an answer 503, as `awtrix-linux` has no audio and no clip was ever
played, and the voice assistant, the speech voice and the activation were not
seen at all, as a plain `awtrix-linux` container does not offer them. Six
hardware tests that only read the audio, the melodies, the MP3 files, the files
and the icons were run on 2026-12-13 with version 0.4.0, and the owner reported
that they passed on a TC001 and a TC002, see Hardware tests below. See
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md)
for what was seen on each. What the library refuses to send is listed under
Inputs that the library refuses.

Guides:

- Apps: [`docs/apps.md`](https://github.com/harrtho/awtrixng/blob/main/docs/apps.md)
- Layouts: [`docs/layouts.md`](https://github.com/harrtho/awtrixng/blob/main/docs/layouts.md)
- Settings: [`docs/settings.md`](https://github.com/harrtho/awtrixng/blob/main/docs/settings.md)
- Scripts: [`docs/scripts.md`](https://github.com/harrtho/awtrixng/blob/main/docs/scripts.md)
- System configuration: [`docs/system.md`](https://github.com/harrtho/awtrixng/blob/main/docs/system.md)
- Maintenance: [`docs/maintenance.md`](https://github.com/harrtho/awtrixng/blob/main/docs/maintenance.md)
- Discovery: [`docs/discovery.md`](https://github.com/harrtho/awtrixng/blob/main/docs/discovery.md)
- Checks by hand on a TC001 and a TC002: [`docs/manual-checks.md`](https://github.com/harrtho/awtrixng/blob/main/docs/manual-checks.md)

## Requirements

- Python 3.11 or newer
- AWTRIX NG 1.3.0 or newer

## Usage

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local", username="admin", password="secret") as clock:
    state = clock.device.state()
    print(state.version, state.current_app)
    print(clock.device.capabilities().platform.id)
```

Leave out `username` and `password` if the login of the clock is off. The host
can also be an address, such as `"192.168.1.20"`, with a port behind it if the
clock does not use port 80.

`AsyncAwtrixClient` offers the same methods for use with `asyncio`:

```python
import asyncio

from awtrixng import AsyncAwtrixClient


async def main() -> None:
    async with AsyncAwtrixClient("awtrix.local") as clock:
        print(await clock.device.version())


asyncio.run(main())
```

Use one `AsyncAwtrixClient` per event loop. A client that is used in another
loop, for example in a second call of `asyncio.run`, can raise `RuntimeError`.

A task that waits for a request can be cancelled, but a request that is already
under way still reaches the clock, which may carry it out.

### Colors

Besides forms such as `"#FFA000"` and `(255, 160, 0)`, a color argument takes a
hue, a saturation and a value, as `Hsv(32, 100, 100)` or
`["HSV", 32, 100, 100]`. The library sends these three numbers as they are, and
the clock turns them into a color.

All three are whole numbers. Saturation and value go from 0 to 100. The hue is an
angle in degrees from -2147483648 to 2147483647, so it can be negative or above
360. For the first hue beyond either end, `awtrix-linux` showed the color of
another angle; no other platform has been checked. A number outside its range
raises `ValueError`: `Hsv` raises it when it is created, and a method that gets
the list form raises it without sending anything.

### Indicators

The numbers 1, 2 and 3 pick one of the three indicators of a clock, counted from
the top. All of them sit at the right-hand border of the display.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.indicators.set(2, color="#FFA000", blink_ms=750)
    # Dark now, but the clock remembers the color.
    clock.indicators.set(2, color=None)
    # Back to blank: dark, black and without effects.
    clock.indicators.clear(2)
```

`set` takes `color`, `blink_ms` and `fade_ms`. Pass at least one of them; what
you leave out is not sent. The color doubles as the switch: `None` and black turn
the light out without losing the color it had, and a color that is not black
lights the indicator with it. A call that passes only times changes neither the
color nor whether the indicator is lit.

**Blinking and fading do not carry over to the next call.** If you omit
`blink_ms`, the blinking ends, and if you omit `fade_ms`, the fading ends. Both
take milliseconds or a `timedelta` from 0 to 65535 ms, and 0 turns the effect
off.

### Notifications

A `Notification` is a payload that the clock shows once and then lets go. It
takes the fields of the payload, such as `text`, `icon` and `text_color`, and
four of its own: `name`, `hold`, `stack` and `wakeup`, besides `sound`.
[`docs/payload.md`](https://github.com/harrtho/awtrixng/blob/main/docs/payload.md)
lists every field.

```python
from awtrixng import AwtrixClient, Notification, Sound

with AwtrixClient("awtrix.local") as clock:
    clock.notifications.send(
        Notification(
            text="Doorbell",
            text_color="#FF0000",
            icon="1234",
            name="doorbell",
            hold=True,
            sound=Sound.rtttl("d:d=4,o=5,b=120:c,e,g"),
        )
    )
    # Later: dismiss it by name, or dismiss the one that is shown.
    clock.notifications.dismiss("doorbell")
    clock.notifications.dismiss()
```

`hold` keeps a notification until it is dismissed. A `name` is what `dismiss`
takes later; it must not be empty, `active`, `.` or `..`, and must not hold a
slash or a line break, and the same holds for the name passed to `dismiss`.
Leave the name out to dismiss the notification that is shown.

A notification must hold something to show or play: a value for `text`, `icon`,
`icons`, a chart, `progress`, `draw`, `background_color`, `effect`, `overlay`,
`layout` or `sound`. An empty text, list or sound does not count, and a negative
`progress`, which drew nothing on awtrix-linux, does not either. Any other
number does, also 0, and a black `background_color` does too, although it
showed nothing on awtrix-linux. `send` raises `ValueError` otherwise, and it
also raises it for the combinations that a payload refuses. `Notification()`
itself can be built empty, so that it can be filled afterward. A `sound` is a
name, a `Sound` or a list of up to four of them; a lone `Sound.station()` is
refused on a notification.

When a list mixes names and `Sound` values, annotate it as `list[str | Sound]`,
or a type checker takes it for a list of `object`:

```python
sounds: list[str | Sound] = ["ding", Sound.rtttl("a:d=4,o=5,b=100:c")]
```

What `hold`, `stack` and `wakeup` do on a clock, and whether a sound is played,
was not observed here: `awtrix-linux` has no audio and the three follow the
upstream documentation.

A `duration_ms` above 2147483647 ms (about 24.8 days) is not sent to a clock
of the platform `esp32`, `esp32s3` or `tc002`. The platform is read first, and
`UnsupportedFeatureError` is raised, with nothing sent. The ESP32 and TC002
builds of the upstream firmware keep the duration in 32 bits, by their source:
a larger one is cut to 32 bits, so it can turn negative (the notification falls
back to its default duration) or small (it ends early). This was not tried on a
clock. A clock of the platform `linux`, and one whose platform is not known,
gets the duration. `awtrix-linux` usually runs on a 64-bit host; one on a 32-bit
host is not protected. A duration up to 2147483647 ms does not by itself make
the client read the platform.

### Pushed apps

A pushed app is an app that you send to the clock, which then shows it in its
rotation. It is a `PushedApp`, which takes the fields of a payload and two of
its own, `lifetime_ms` and `lifetime_expiry`. It has no `name`, `hold`, `stack`,
`wakeup` or `sound`: the name is the argument of the method.

```python
from awtrixng import AwtrixClient, PushedApp

with AwtrixClient("awtrix.local") as clock:
    clock.apps.push("weather", PushedApp(text="21 C", icon="1234"))
    # Several at once: the clock names them stocks0 and stocks1.
    clock.apps.push_many("stocks", [PushedApp(text="ABC 12"), PushedApp(text="XYZ 34")])
    clock.apps.delete("weather")
    clock.apps.delete("stocks1")
```

`push` replaces the app of the same name completely: a field that is left out
goes back to its default. `push_many` sends a non-empty list in one request,
which is stored in full or not at all. It makes the names `name0`, `name1` and so
on, and a list of one app makes `name0`. It does not replace the apps of an
earlier list as a set: after three apps and then two, `name2` is still there, so
delete it by name. Deleting the base name, `stocks` above, removes the apps that
a list made, and the app of that name. An app that was pushed on its own under
such a name, such as `stocks1`, stays. A deleted app that is pushed again goes
to the end. The clock keeps 50 pushed apps, and a push beyond that raises
`InsufficientStorageError`; replacing an app still works then.

`lifetime_ms` is how long the app lasts, counted from the push, in milliseconds
or as a `timedelta`. 0 or leaving it out means no limit, and pushing again
starts the count anew. With `lifetime_expiry="remove"`, the default, the app is
deleted when the time is over. With `"mark"` it stays in the list and the clock
marks it. The upstream description speaks of a thin frame in dark red; on
`awtrix-linux`, a frame of `#6E0700` was seen, and none on a clock.
`lifetime_expiry` can be set without a lifetime, where it did nothing that was
seen.

A `lifetime_ms` or a `duration_ms` above 2147483647 ms (about 24.8 days)
follows the rule of Notifications: for a clock of the platform `esp32`,
`esp32s3` or `tc002`, `push` and `push_many` read the platform and raise
`UnsupportedFeatureError` without sending anything. By the source of the
upstream firmware, and not tried on a clock, such a value is cut to 32 bits
there, so a lifetime can turn negative (the app is kept for good), a duration
negative (the usual duration applies), or either small (it ends early).
`push_many` refuses the whole list if one app holds such a value. With a
`layout` as well, the rule of layouts is checked first.

```python
from awtrixng import PushedApp

PushedApp(text="Back soon", lifetime_ms=60_000)
PushedApp(text="Old value", lifetime_ms=60_000, lifetime_expiry="mark")
```

`delete` raises nothing for a name that no app has, nor for the name of an app
of the clock such as `Battery`, so a typo goes unnoticed. A pushed app with the
name `Time` or `Date` took the place of that app on `awtrix-linux`, until it was
deleted.

A name, an app or a list that the library refuses raises `ValueError`, and nothing
is sent. The table under Inputs that the library refuses lists what is refused.

The apps are in the memory of the clock, by the upstream description, and are gone
after a restart; this was not tried. What was seen of them is in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

#### Pushing the apps again after a restart

The pushed apps and the held notifications are in the memory of the clock and
are gone after a restart. On `awtrix-linux` they were: after `device.reboot()`
the list held no pushed app, and a held notification could no longer be
dismissed by its name. `PushedAppKeeper` and `AsyncPushedAppKeeper` are an
opt-in helper that remembers what was pushed through it and pushes it again when
it is asked to. The clients remember nothing and are not changed by it.

```python
from awtrixng import (
    AwtrixClient,
    Notification,
    PushedApp,
    PushedAppKeeper,
    RepushError,
)

with AwtrixClient("awtrix.local") as clock:
    keeper = PushedAppKeeper(clock)
    keeper.push("weather", PushedApp(text="21 C", lifetime_ms=3_600_000))
    stocks = [PushedApp(text="ABC 12"), PushedApp(text="XYZ 34")]
    keeper.push_many("stocks", stocks)
    door = Notification(text="Door open", hold=True, name="door", sound="ding")
    keeper.send(door)

    # Restarts the clock, waits until it is back, and pushes everything again.
    result = keeper.reboot()
    print(result.pushed, result.failed, result.expired)

    # For a restart that the keeper did not make, such as a settings reset.
    try:
        keeper.repush(only_missing=True)
    except RepushError as error:
        print(error.result.failed, error.result.unsent, error.result.aborted)

    keeper.dismiss("door")  # sends the dismissal, and forgets the notification
    keeper.delete("stocks")  # sends the deletion, and forgets both apps
```

- `push`, `push_many` and `delete` take what `apps.push`, `apps.push_many` and
  `apps.delete` take, send the same request and raise the same errors. An app is
  copied and remembered only after the clock answered with success. A
  `ValueError`, an error answer, a lost connection and a timeout remember
  nothing, and after a timeout, or a task that was cancelled, the clock may hold
  the app all the same. A later change of the app object does not reach the
  memory. A name that is pushed again keeps its place, a `push_many` list is one
  entry, and `delete` forgets what was pushed under the name. The names that the
  clock derives for a list (`name0`, `name1`) are not reconciled with other
  pushes: a list must not share its base name with other pushed names. A later
  `push("x1")` replaces the second app of the list `x` on the clock while the
  memory holds both entries, and pushing a shorter list again leaves `x2` on the
  clock but not in the memory. An app that was deleted and is pushed again goes
  to the end, as on the clock. The limit of 50 pushed apps is the clock's and is
  not checked.
- `send` and `dismiss` take what `notifications.send` and
  `notifications.dismiss` take. A notification with `hold=True` and a `name` is
  remembered once the clock took it, and a push again sends it again without its
  `sound` and its `wakeup`, so that nothing is played and the display is not
  switched on. One that is not held, or has no name, or holds only a sound, is
  not remembered. `dismiss(name)` forgets the notification, also after a 404.
  `dismiss()` without a name forgets nothing, as the keeper cannot tell which
  one is shown. A notification that was dismissed on the clock itself, and not
  through the keeper, is sent again by the next push again.
- `reboot(*, timeout=120.0, interval=1.0, wait_for_offline=5.0)` calls
  `device.reboot()`, then `device.wait_until_online()` with the same arguments,
  then pushes the remembered entries again in the order of the memory, and
  returns a `RepushResult`. The arguments are checked before anything is sent.
  `wait_for_offline` is 5 seconds, not 0, so that the last answers of the old
  program are not taken for a clock that is back. On `awtrix-linux` a restart
  took 0.2 to 0.6 seconds, and an `interval` of 0.5 or more could miss it: the
  wait then lasted the whole `wait_for_offline`, and the clock was back all the
  same. A failed restart pushes nothing. A clock that is not back in time raises
  `RequestTimeout`, and the memory stays, so `repush()` can be called later. A
  restart that is made with `client.device.reboot()` is not known to the keeper,
  and neither is a factory reset: nothing is pushed again after one.
- `repush(*, only_missing=False)` pushes the remembered entries again, in order,
  for any other restart of the clock, such as `settings.reset`, `sleep` and
  `maintenance.update_firmware`. With `only_missing=True` the list of the apps
  is read first, and an app, or a list whose apps all have their names (`name0`
  and so on), that the clock still lists is left alone. Only names are compared.
  A held notification cannot be looked up, so this call sends none. The keeper
  does not notice a restart by itself: it starts no thread, task or timer, and
  nothing runs between its calls.
- An app with a `lifetime_ms` is pushed again with what is left of it, counted
  from its push with the monotonic clock, and at least 1 millisecond. An app
  whose lifetime is over is dropped from the memory and counted in `expired`.
  With `lifetime_expiry="mark"` the clock keeps the app marked, so it is pushed
  again with 1 millisecond and stays in the memory. In a `push_many` list an app
  whose lifetime is over is pushed with 1 millisecond too, as the others would
  get other names if it were left out; the list is dropped when none of its apps
  has time left or is marked.
- A refusal of the clock for one entry is counted and the next entry is tried. A
  connection that is lost, a timeout and a refused login (401 or 403) stop the
  push again. `RepushError` is raised if an entry failed or it was stopped, and
  its `result` is a `RepushResult` with `pushed`, `failed`, `expired`,
  `skipped`, `unsent` (the entries that a stop kept from being sent, the one
  that stopped it included), `aborted` and `failed_names`. Entries that failed
  or were not sent stay in the memory.
- `names()`, `forget(name)` and `clear()` act on the memory only and send
  nothing. `names()` and `forget(name)` deal with apps, in the order of the
  memory, and `clear()` with everything, held notifications included.
- The memory lives in the process. It is never written to a file, and the
  library backup does not hold it. The messages and the `repr` of the keepers
  and of `RepushResult` and `RepushError` hold no name and no content; the
  chained `__cause__` of a stopped push again and the debug log of the client
  carry the path of a request, which holds the name of an app, and
  `failed_names` holds the names, so pickling or dumping a result includes them.
  The keepers are safe to use from several threads (`PushedAppKeeper`) or tasks
  (`AsyncPushedAppKeeper`), which are served one at a time.

Seen on `awtrix-linux` in a container of its own that was restarted: the apps
came back in the order of the memory, a list as one entry, a held notification
came back and a dismissed one did not, and an app whose lifetime was over was
not pushed again. The lifetime that is pushed again is not read back, as the
clock does not report it. Nothing was seen on a TC001 or a TC002, and
`keeper.reboot()` on a real clock is step 55 of
[`docs/manual-checks.md`](https://github.com/harrtho/awtrixng/blob/main/docs/manual-checks.md).

### Layouts

A `Layout` divides the display into rectangles, the regions, that each show one
thing: a text, an icon, a chart, a progress bar or a drawing. It is the `layout`
field of a `PushedApp` or a `Notification`. Of the shared fields of a payload,
only `duration_ms` and `repeat` can be set with it; a `PushedApp` also takes
`lifetime_ms` and `lifetime_expiry`, and a `Notification` also takes `name`,
`hold`, `stack`, `wakeup` and `sound`. A region sits in a
`LayoutBox(x, y, width, height)` of real pixels, with `(0, 0)` at the top left of
a display of 52 by 16 pixels.

```python
from awtrixng import AwtrixClient, Layout, LayoutBox, LayoutRegion, PushedApp

layout = Layout(
    regions=[
        LayoutRegion(
            id="title", box=LayoutBox(x=0, y=0, width=52, height=8), text="Door"
        ),
        LayoutRegion(
            id="level",
            box=LayoutBox(x=0, y=8, width=52, height=8),
            progress=60,
            color="#00FF00",
        ),
    ]
)

with AwtrixClient("awtrix.local") as clock:
    clock.apps.push("door", PushedApp(layout=layout))
```

Layouts are for the platforms `tc002` and `linux`: for `esp32` and `esp32s3`,
`UnsupportedFeatureError` is raised before the request is sent. The library
refuses the combinations that the clock answered with 422 or took without an
effect, and leaves what depends on the clock, such as the box inside the display,
to the clock. See
[`docs/layouts.md`](https://github.com/harrtho/awtrixng/blob/main/docs/layouts.md)
and the table under Inputs that the library refuses.

### App list

`apps.list()` reads the apps that the clock has, in the order of the clock, as a
list of `AppInfo`.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    for app in clock.apps.list():
        print(app.name, app.origin, app.present)
```

An entry has a `name`, and the clock sends most of the other fields as well:
`enabled`, `in_loop`, `slot`, `present` and `origin` (`"builtin"` or `"pushed"`),
and `config` for the built-in apps only. A name that the order of the apps holds, though no app has it, is
listed with `present` false and `origin` `None`. Scripts and modules carry more
fields, such as `meta` and `error`. These follow the upstream documentation and
were only checked with mock data, as `awtrix-linux` had no script or module and
no clock was asked. What was seen is in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### Showing an app

`apps.show()` switches the display to an app, and `apps.next()` and
`apps.previous()` move to the one after and the one before it in the rotation.
Each returns `None`.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.apps.show("weather")
    clock.apps.show("weather", fast=True)
    clock.apps.next()
    clock.apps.previous()
```

`fast` is `False` by default and must be a `bool`. On `awtrix-linux`, the app was
on the screen at once with `fast=True`, and after the transition, about half a
second, without it. The name can be that of a built-in app, such as `Time` or
`Date`, and the names are case sensitive there. The app that was shown stayed
about 7 to 8 s, and then the rotation went on from it. A name that no app has,
and an app that is switched off, were answered with 404, which raises
`NotFoundError`. The display stayed as it was. The library does not look for the
name before it sends the request.

`next` and `previous` went through the apps in their order, from the last to the
first and the other way round, and skipped an app that was switched off. With the
built-in apps only, they alternated between `Time` and `Date`. All of this was
seen on `awtrix-linux` and not on a TC001 or a TC002. A notification that is
held keeps the screen, so the new app shows after it. What was seen is in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### Order and switching apps

`apps.set_enabled()` switches one app on or off, and `apps.set_order()` sets the
apps that are switched off and the order of the apps. Each returns `None`.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.apps.set_enabled("Date", False)
    clock.apps.set_enabled("Date", True)
    clock.apps.set_order(["Date"], ["weather", "Time"])
    clock.apps.set_order([], [])
```

**`disabled` is the complete list of the switched-off apps.** Every app that it
does not name is switched on, also one that was switched off before, for example
with `set_enabled`. `set_order(["Date"])` leaves `Date` as the only app that is
off. To change one app, use `set_enabled`. `disabled` is required: on
`awtrix-linux`, a request with only an order was answered with 400. `order` is
the list of the apps that come first, in that order. Without `order`, the order
that the clock had stays, and `order=[]` clears it. `disabled` and `order` must
be a `list` or a `tuple` of names, and a name is checked as for `push`, see
Inputs that the library refuses.

What was seen on `awtrix-linux`, and not on a TC001 or a TC002:

- A switched-off app stayed in the list with `enabled` and `in_loop` false, kept
  its slot and its place, and was skipped by `next` and `previous`. `show` of it
  was answered with 404, which raises `NotFoundError`. Switched on again, it was
  in the rotation as before.
- Switching on or off an app that was in that state already was answered with
  success. The built-in apps, such as `Date`, could be switched too.
- A name that no app had was kept: in `disabled` it was listed with `enabled`
  false and `present` false, and `set_enabled(name, False)` made such an entry
  that `set_enabled(name, True)` removed. An app that was deleted while it was
  switched off started switched off when it was pushed again.
- A name that was repeated in `order` got a slot for each place.
- The clock took names that the library does not send: longer than 32
  characters, with a space, and `active`, `next`, `previous` or `order`. It
  answered 400 for an element that was no text, and the state stayed as it was.
- Up to 5000 names and a body of 100 KB were taken.

Upstream, both are kept across restarts, which was not tried. When the clock
applied a change but could not save it, it answers 507 with the text "applied,
not saved yet", and the library raises `NotPersistedError`, a subclass of
`InsufficientStorageError`. On `awtrix-linux` with a data folder that could not be
written to, that answer was seen, and the list showed the change. By the upstream
description, a restart loses the change then. Both calls are idempotent, so the
call can be repeated after storage was freed, and it is not retried. No clock
was seen to give this answer. By the upstream documentation, and not seen on a
clock, the TC002 ignores the apps Date, Temperature, Humidity and Battery in an
order. What was seen is in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### Settings of the built-in apps

`apps.builtin_config(name)` reads the settings of a built-in app such as `Time`
or `Date`, and `apps.update_builtin_config(name, changes)` changes them. The
first returns a `BuiltinAppConfig` with a list of fields, the second a
`ConfigWriteResult`.

```python
from awtrixng import AwtrixClient, Color

with AwtrixClient("awtrix.local") as clock:
    config = clock.apps.builtin_config("Time")
    for field in config.fields:
        print(field.key, field.type, field.value)
    print(config.field("timeColor").value_as_color())

    clock.apps.update_builtin_config("Time", {"time24h": False})
    clock.apps.update_builtin_config(
        "Time",
        {
            "weekdayBar.show": True,
            "weekdayBar": {"activeColor": Color(0, 170, 85)},
            "timeColor": None,
        },
    )
```

Each field has a `key`, a `type` (`bool`, `select`, `color` or `days`), a `path`,
a `default` and the `value` now, and a `select` has `options`. A color is a
number from 0 to 16777215, or `None` where the field is `nullable`, and
`value_as_color()` and `default_as_color()` return it as a `Color`. Which
settings a built-in app has depends on the clock, so read them from
`builtin_config` and do not take them from this page. By the upstream
description, an app without settings, such as `Status` on the TC002, is answered
with no fields; `awtrix-linux` answered 404 for `Status`. The settings are those
of the whole clock, the same global settings that the clock keeps for itself, and
not a copy that belongs to the app. A change is for good and shows at once.

`changes` holds each setting at its place, as `path` says: the setting
`weekdayBar.show` is `{"weekdayBar": {"show": False}}`. A dotted key is a
shorthand, and the library expands it at every level of a nested mapping, as
awtrix-linux refused a dotted key at the top. Keys with the same start are merged.
A color is a `Color`, an `Hsv`, a `"#RRGGBB"` text or a number from 0 to 16777215.
A `days` value is a list of day names, and `None` clears a color that is
`nullable`. The change is all or nothing: if one setting is wrong, the clock
answers `InvalidValueError` with the first wrong key in `field` and changes
nothing. Settings that are left out keep their value, also those of a partial
object. The library does not check the keys against the settings, so an unknown
key is answered by the clock. For every setting, the library refuses a whole
number below 0 or above 16777215 (see Inputs that the library refuses), as the
type of a setting is not known before the call.

An app that is not there, such as `Temperature` on a clock without that sensor,
and a name that a pushed app also has, are answered with 404 and raise
`NotFoundError`; the settings of the built-in app come back when the pushed app
is deleted. The answer to a change is a `ConfigWriteResult`. Its `error` is only
for scripts, so `raise_for_error()` does nothing for a built-in app.

What was seen on `awtrix-linux`, and not on a TC001 or a TC002:

- The settings of `Time` and `Date` were offered, `Temperature`, `Humidity` and
  `Battery` were answered with 404, and a switched-off app could be configured.
- A change showed in the raw settings of the clock at once and was still there
  after the clock was restarted. The weekday bars of `Time` and `Date` were
  separate settings.
- The clock matched the options of a `select` without regard to case, took
  `"FF0000"` and `"#F00"` as colors, and kept each weekend day once in the order of
  the week. It answered 422 for a float, and changed a number beyond the range of a
  color to another color without an error.
- 507 and 403 were not seen on this route, so the answer 403 of the setup mode,
  which upstream describes, is not tested. The library raises
  `InsufficientStorageError` for 507 as for any request.

By the upstream description, the TC002 offers the settings of `Time` only. Nothing
here was seen on a clock. What was seen is in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### Settings of the clock

`settings.get()` reads all settings of the clock with one request and returns a
`Settings`. Its `scroll` is a `ScrollSettings`, and `weekday_bar` and
`date_weekday_bar` are each a `WeekdayBar`. Whether the clock changes the app by
itself is `auto_transition`:

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    settings = clock.settings.get()
    if settings.auto_transition is True:
        print("the apps change by themselves")
    elif settings.auto_transition is False:
        print("the clock stays on an app until a button or a call changes it")
    else:
        print("the clock did not send the setting")
    print(settings.text_color, settings.app_duration_ms)
    switches = {name: value for name, value in settings if isinstance(value, bool)}
```

A clock sends only the settings that it has, and a field that was not sent is
`None`. So test a switch with `is True` or `is False`, and never with `not
settings.auto_transition`, as `None` is neither. `model_fields_set` tells a key
that was not sent from a `null` that was sent: a color such as `time_color` or
`color_tint` that is not set is `null`, which `awtrix-linux` sent for each of
them, and reads as `None` with the key in `model_fields_set`. Colors are `Color`
values, whatever the clock sends. Text fields such as `transition_effect` are a
`str`, and the library does not check the words. `gamma` is a float. Keys that the
model does not know stay in `model_extra`. The parsing is lax, so a value that
cannot be read as the type of its field raises `InvalidResponseError`, while some
values are converted: a switch that the clock sent as `"yes"` or `1` reads as
`True`.

These are the same global settings that `apps.update_builtin_config` changes: the
weekday bar of `Time` is `weekday_bar` and the one of `Date` is `date_weekday_bar`,
and the keys of the clock face, the calendar and the date are top-level settings.
`brightness` is the setting, which is not the brightness in use that the
`brightness` of `DeviceState` holds. The apps rotate only if two or more are in the
loop. `awtrix-linux` changed the app by itself with `auto_transition` on and two
apps, stayed on it with the setting off and with one app, and the upstream
description says the same. The keys that upstream lists for some platforms only,
such as `clock_face`, `enlarge_apps` and `boot_sound` for the TC002, `radio_volume`
for the ESP32-S3 and the TC002, and `time_mode`, which it lists for the ESP32 clocks
and as having no effect on the TC002, were not seen on a clock: `awtrix-linux`
sent all of them. The reset of the settings is described under "Resetting the
settings".

#### Changing the settings

`settings.update()` changes settings with a `PATCH` and returns all settings of
the clock as a `Settings`. It takes a `SettingsUpdate`, which has the fields of
`Settings` with the same names. A field that is left out is not sent, so the
clock keeps that setting, and an update has to set at least one field:

```python
from datetime import timedelta

from awtrixng import AwtrixClient, Color, Scroll, SettingsUpdate, WeekdayBarUpdate

with AwtrixClient("awtrix.local") as clock:
    settings = clock.settings.update(
        SettingsUpdate(
            auto_transition=False,
            app_duration_ms=timedelta(seconds=10),
            text_color=Color(0, 255, 0),
            time_color=None,
            scroll="loop",
            weekday_bar=WeekdayBarUpdate(show=False, weekend_days=["sunday"]),
        )
    )
    print(settings.auto_transition)
```

The idiom for a change of what the clock has is to read the settings, turn them
into an update with `to_update()`, change it and send it:

```python
with AwtrixClient("awtrix.local") as clock:
    update = clock.settings.get().to_update()
    update.auto_transition = False
    clock.settings.update(update)
```

`to_update()` sets exactly the known keys that the clock sent, also inside of
`scroll` and the weekday bars. It drops unknown keys, leaves out an object that
holds no known member, and sets a color that the clock sent as `null` to `None`.
It raises `ValueError` that names the field if the clock sent `null` for a field
that cannot be sent as `null`, and `ValidationError` that names the field if a
value is refused, such as a word that a newer firmware added. Neither shows the
value. The settings are not changed. `gamma` is a 32-bit float on `awtrix-linux`,
so `1.9` came back as `1.899999976`: compare it with a tolerance.

Only the seven colors `time_color`, `date_color`, `temperature_color`,
`humidity_color`, `battery_color`, `color_correction` and `color_tint` can be set
to `None`, which is sent as `null` and clears the color. Every other field refuses
`None`: leave it out. A color is a `Color`, an `Hsv`, a `"#RRGGBB"` or `"#RGB"`
text or a number from 0 to 16777215, and `"palette"` is no color here. The durations
`app_duration_ms` and `transition_duration_ms` take milliseconds or a
`timedelta`. `scroll` takes a mode word or a `Scroll`, and the weekday bars take
a `WeekdayBarUpdate`; a member that is left out is kept, also inside of these.

The words are the literal types `TransitionDirection`, `TimeSeparatorMode`,
`DateOrder`, `DateSeparator`, `DateYearMode`, `ClockFace`, `MusicSource` and
`WeekendDay`, and must be written exactly: `"dayMonthYear"`, not `"daymonthyear"`.
`awtrix-linux` took any case for them and answered with the canonical spelling,
except for the words of `scroll`, which it took in lower case only. The library
sends the canonical spelling only, as a choice of this library. `transition_effect`
is a `str`: the clock refuses a name that it does not know. For mypy,
`weekend_days` is a sequence of the literal day names, so a variable of type
`list[str]` is refused by the static check, although it is valid at run time if it
holds day names.

A change is all or nothing. On `awtrix-linux`, a request with one wrong value was
answered with 422 and left every setting as it was, also the valid ones in the
same request. `InvalidValueError` is raised, and its `field` names the first
wrong key in the order of the body, such as `scroll.speed` or
`weekdayBar.weekendDays`. The body follows the order of the fields of
`SettingsUpdate`, which is the order of `Settings`, and not the order of the
keyword arguments. The
library checks no ranges, apart from the two bounds below, so the clock answers
`brightness=256` or `time_mode=7` with 422. Upstream says that a key that the
platform of the clock does not have, such as `clock_face` on an ESP32 clock, is
answered with 422 too, which was not seen on a clock.

The answer holds all settings that the clock has, not only the changed ones, and
on `awtrix-linux` it was the same as a read after the change. The library does not
check that the answer holds the settings, as with `get`.

`weekday_bar` is the bar of the `Time` app. On `awtrix-linux`, it also changed the
members that it set in the bar of the `Date` app, while `date_weekday_bar` changed
its own bar only, and with both in one update `date_weekday_bar` kept its own
values, whichever key came first. The upstream documentation gives the side effect
for the platforms `esp32` and `esp32-s3`. It was not seen on a clock.

The changes persist. On `awtrix-linux`, they were written about one to three
seconds later and were still there after a restart, and upstream says that they
survive a restart. A 200 is no proof that the change was saved: with a data folder
that could not be written to, `awtrix-linux` answered 200, kept the change in
memory only, and showed the old value after a restart. `NotPersistedError` exists
for the answer 507 "applied, not saved yet", which other routes give, and was not
seen on this route.

`enlarge_apps` is documented upstream for the TC002, where it is on by default. By
that documentation, it draws pushed apps and notifications at double size, as if
the display were 26 by 8 pixels, while apps and notifications with a layout,
scripts and the built-in apps keep their size. The coordinates of a drawing refer
to that grid. With it off, the grid is the display of 52 by 16. `awtrix-linux`
showed the grid of 26 by 8 for a pushed app and drew an app that was pushed before
the change in the new way without a new push. Scripts and built-in apps were not
looked at.

Two numbers are refused because `awtrix-linux` took them without an error and kept
another value: an `app_duration_ms` above 9223372036854775807, which it read back
as 9223372036854775807, and a `gamma` of 3.4028235677973366e38 or more, which it
read back as `null`. Upstream gives no upper limit for either. These bounds come
from `awtrix-linux` only, and a clock can behave differently, which was not seen.

What was seen on `awtrix-linux`, and not on a TC001 or a TC002, is in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

#### Resetting the settings

`settings.reset()` sets all settings of the clock back to their defaults and
restarts the clock. It returns `None`. The call takes the keyword `confirm`, which
must be `True` itself:

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.settings.reset(confirm=True)
```

Without `confirm=True`, also with `False`, `1`, `"yes"` or `None`,
`ConfirmationRequiredError` is raised and nothing is sent. Its message names the
action and `confirm=True` and holds no data of the clock. `confirm` cannot be
given by position.

The clock answers with 200 and `{"ok":true}` before it restarts. The library
waits for nothing and does not poll, so the next call can fail until the clock is
back. On `awtrix-linux`, a call that followed at once raised `ConnectionFailed`,
and with the synchronous client an answer of 200 with an empty body was seen too,
which raises `InvalidResponseError`. A failed call is not repeated. The cached
capabilities are dropped once the request has been sent, also if it failed, and
are read again by the next call that needs them.

A 401 raises `AuthenticationError`, and a 503 is retried and then raises
`DeviceBusyError`. An answer that does not say `{"ok":true}` raises
`InvalidResponseError`. Upstream lists only 405 for this route, and a 403 of the
setup mode was not tried.

By the upstream description, the system configuration, such as Wi-Fi and MQTT,
stays as it is. On `awtrix-linux`, all settings read back as those of a new
clock, and the `/system` configuration, the installed scripts and the lists of
the order and of the switched-off apps were kept. A pushed app is kept in memory
only, and it was gone after the restart.

A 200 is no proof that the settings were reset: with a data folder that could not
be written to, `awtrix-linux` answered 200 and restarted, and the saved settings
stayed as they were. Nothing here was seen on a TC001 or a TC002, and no test
resets a clock. What was seen on `awtrix-linux` is in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### System configuration

`system.get()` reads the configuration of the system of the clock, such as
Wi-Fi, the network, MQTT, Home Assistant, the time zone, the login, the sensors,
the mirroring and the scripts, and returns a `SystemConfig`. A clock sends only
the keys that it has, so a field is `None` when its key was not sent, and
`model_fields_set` tells that apart from a `null` that was sent. Test a switch
with `is True` or `is False`.

```python
config = clock.system.get()
config.hostname  # str | None
config.mqtt_port  # int | None
config.wifi_pass  # None: the passwords are not sent unless they are asked for
```

The passwords and the key of the script host (`wifi_pass`, `mqtt_pass`,
`auth_pass`, `script_host_key`) are read only with `include_secrets=True`, which
can only be given by keyword and must be a `bool`. Anything else raises
`ValueError` before a request is sent, with a message that names the argument
and the type, never the value. With `False`, which is the default, the request
has no query. With `True` the query is `secrets=1`. The clock gives the secrets
for any parameter `secrets`, also `secrets=0`, so no other form is sent.

```python
config = clock.system.get(include_secrets=True)
config.wifi_pass  # a mask, never the text
config.wifi_pass.get_secret_value()  # the text, on purpose
```

The secrets are secret values of pydantic: `repr`, `str`, `model_dump` and
`model_dump_json` show a mask. A secret that is empty shows `''` in `repr`. An
unknown key whose name holds `pass`, `key`, `secret`, `token`, `pwd`, `psk`,
`cred`, `auth` or `bearer` is kept in `model_extra` and is hidden the same way,
for any value but `null`. The answer of a change of the configuration never has
the secrets. The pickle, the copies and the dumps of a model follow the same
rules, and an error of reading shows no value of the answer.

On `awtrix-linux`, a read answered with 50 keys, and 54 with the secrets, which
were empty on a new clock. The keys of the panel (`panel_width`, `panels` and
the like), of the pins (`pin_matrix` and the like), `mirror` and `rotate` were
not sent. By the upstream description these belong to hardware clocks, and which
keys a TC001 or a TC002 sends was not seen. A float that is whole is written
without a decimal point, and a float field reads it.

`AuthenticationError` is raised for a 401, which `awtrix-linux` answered with a
login set and a wrong or missing login. `ForbiddenError` is raised for a 403.
`awtrix-linux` answered 403 with the code `forbiddenOrigin` for a request for
the secrets that came with an `origin` header of another site, which the library
does not send. By the upstream description, a clock in setup mode answers 403
too, which was not seen. Only the one request is sent, and the capabilities are
not asked for.

`system.update(update)` changes the configuration with a `SystemUpdate`, which
has the fields of `SystemConfig`, and returns the new `SystemConfig`. Only the
fields that are set are sent. Unknown fields, a wrong type and an empty secret
are refused before a request is sent. The clock ignores an empty `wifi_pass`,
`mqtt_pass`, `auth_pass` and `script_host_key` and keeps the stored one, so a
secret cannot be cleared. A `ValidationError` of a `SystemUpdate` shows no value,
the secrets included: its messages name fields and limits, and `errors()` and
`json()` hold a mask as the `input` of every error, so that only the `loc` and
the `type` tell what was wrong. This holds for the constructor, assignments,
`model_copy(update=...)`, `model_validate`, `model_validate_json` and
`model_validate_strings`, the last two also for text that is not valid JSON or
not valid UTF-8. The `input` of every error is the mask, and the `ctx` is `{}`
where an error had none, which it did not hold before. Not covered:
`pydantic.TypeAdapter(SystemUpdate).validate_json` and a parent model that
embeds the update, with malformed JSON text, as that fails before any validator
runs, and only `model_validate_json` and `model_validate_strings` of the class
are covered; `model_construct` validates nothing and keeps a plain `str` for a
secret, so `repr` and `str` show it, while `model_dump` and `model_dump_json`
show a mask. Ranges and rules are left to the clock, which answers
422 or 400 and changes nothing. A change of the network or the login can make
the clock unreachable, and most changes need a restart, which the library does
not do. A `script_host_key` sent while no `script_host` is stored was dropped
with a success on `awtrix-linux`, and a `script_host` set to an empty text
cleared the key. `net_static` without an `ip` was stored and not refused. By the
upstream description, a clock in setup mode accepts only `wifi_ssid`,
`wifi_pass` and `hostname` and answers 403 for anything else, which was not
seen. An error of the clock carries its message as it was sent, which would
repeat a value that the clock echoes. `awtrix-linux` did not echo one.

```python
config = clock.system.update(SystemUpdate(mqtt_host="broker.local", mqtt_port=1883))
# A secret is sent as text and is shown as a mask in repr and in dumps.
clock.system.update(SystemUpdate(wifi_pass="new password"))
```

With a login switched on, a change of `auth_user` or `auth_pass` applies at
once, and a client with the new credentials is needed. On `awtrix-linux`, an
`ip` with a prefix such as `/24` was split into the address and the mask, a
`web_port` of 0 was stored as 0, the keys of the panel and the pins were ignored
with a success, and a `web_port` of 8090 was recorded while the program still
answered on its port (whether it listened on 8090 was not checked). The
integration tests of `system.update()` use a container of their own for every
test.

`system.wifi_scan(timeout=30.0, interval=1.0)` scans for Wi-Fi networks and
returns a list of `WifiNetwork` (`ssid`, `rssi` and `enc`), in the order of the
clock. Per the upstream description, the clock answers that it is scanning
until it has the list, so the request is repeated every `interval` seconds, and
a request that times out and an answer that the clock is busy do not end the
scan. Every other error does, and a scan that is not done within `timeout`
raises `RequestTimeout`. `rssi` and `enc` are `None` when the clock did not send
them, while an entry of the wrong type fails the whole answer with
`InvalidResponseError`, as the clock delivers a list once. The `ssid` and the
unknown keys of an entry are left out of `repr`, and the `ssid` out of the
errors of the library. `awtrix-linux` has no Wi-Fi interface and answered with
an empty list at once, so the answer that a scan is going on and the entries
were not seen on it. It answered 405 for every other method and 401 for a wrong
or missing login, and ignored a query. The integration tests of
`system.wifi_scan()` use a container of their own for every test.

```python
networks = clock.system.wifi_scan()
```

No hardware test reads or changes the configuration of the system, and the
hardware transport refuses every request to `/api/v1/system`, with every option.
What was seen on `awtrix-linux` is in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### Setting up a new clock

`system.configure_wifi(ssid, password, *, hostname=None, reboot=True)` stores the
Wi-Fi network of a clock and, unless `reboot` is `False`, asks it to restart. It
sends one `PUT` to `/api/v1/system` with `wifiSsid`, `wifiPass` and `hostname`,
the only fields that a clock in setup mode takes by the upstream description,
and then `POST /api/v1/device/reboot`. The restart is not asked for after an
error of the `PUT`. If the restart fails, the values are stored and the call can
be repeated. The method returns `None` and does not wait.

The flow of a new clock, by the upstream description:

1. A client for the setup address (`192.168.4.1` upstream says) calls
   `system.wifi_scan()` to list the networks that the clock sees.
2. `system.configure_wifi()` stores the chosen network, and the clock restarts.
3. The clock then has another address. It is found again by `hostname` with
   `.local`, by a discovery (see Finding a clock and Finding a clock by mDNS),
   or in the router.
4. A new client for that address calls `device.wait_until_online()`. On the old
   client the call raises `ForbiddenError`, as the upstream description says
   that the setup mode answers 403 to `/api/v1/version`.

```python
networks = clock.system.wifi_scan()
clock.system.configure_wifi("net-a", "made-up-password", hostname="kitchen")
# The clock restarts, and is found again at its new address.
new_clock = AwtrixClient("kitchen.local")
version = new_clock.device.wait_until_online()
```

`password` has no default. `None` is an open network: `wifiPass` is not sent,
and the clock keeps the password that it holds. A stored password survives such
a call, as the clock ignores an empty one and a `PUT` cannot clear a secret.
Only a factory reset or a restore clears it, so a clock that was set up before
can still join the new network with the old password. An empty `password`
raises `ValueError`. The hotspot of the setup mode is open by the upstream
description, so anyone in range can change the settings, and a login that is
configured applies there too.

By the upstream description a TC002 starts to connect on its own after the
`PUT`, so `reboot=False` suits it, while the ESP32 and S3 families only store
the values until they restart. The library does not look at the platform. The
checks of `ssid` (1 to 32 bytes in UTF-8), `hostname` (one DNS label of 1 to 32
characters, no `.local`), `reboot` (a `bool`) and the body (at most 1024 bytes)
raise `ValueError` before anything is sent and are in the table of refusals
below. A cancelled asynchronous call can leave the `PUT` sent without the
restart.

`awtrix-linux` has no setup mode and no Wi-Fi interface. It stored the three
values, kept the stored password when `wifiPass` was left out or empty,
restarted its program on the request, and kept the values after the restart. The
setup mode itself was not seen, and nothing here was seen on a hardware clock.
The details are in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### Finding a clock

`awtrixng.discovery.discover(timeout=2.0, broadcast="255.255.255.255")` sends one
UDP datagram, `FIND_AWTRIXNG`, to port 4210, listens on port 4211 for `timeout`
seconds and returns a list of `DiscoveredClock`, sorted by address and port. By
the upstream description a clock that is connected to a network answers with its
hostname, and with `:port` if its web port is not 80. The whole time is waited,
the request is sent once and not repeated, so call it again if nothing came, and
no HTTP request is made. The call blocks, so async code calls
`awtrixng.discovery.discover_async`, which takes the same arguments and waits
without blocking the event loop. A cancelled task closes the endpoint, and a
second call at the same time raises `DiscoveryError`, as the port is taken. The
two functions are not exported at the top of the package.

```python
from awtrixng.discovery import discover, discover_async

for found in discover():
    print(found.hostname, found.address, found.port)


async def find() -> None:
    for found in await discover_async(timeout=3.0):
        print(found.hostname, found.address, found.port)
```

A `DiscoveredClock` has `hostname`, `address` (the IPv4 address that the answer
came from), `port` (80 if the clock named none) and `id` (`None` here, as only
the mDNS discovery sets it), and is frozen and hashable.
Build it with keyword arguments, as more fields may follow. The answer is one
datagram that anybody on the network can send, so the values are hints: confirm
a clock with `device.version()` before sending it anything private. The hostname
is untrusted text, so it is not to be used unchecked in a path, a command or a
page. At most 256 clocks are returned, an address and port once, and an answer
that is not `host` or `host:port` of at most 127 bytes, or whose hostname holds
a character that does not print, is ignored. That limit and the dropping of
doubles are no defense against spoofing: anybody on the network can fill the
list with made-up clocks. This package logs nothing, and its errors hold no
address and no answer.

The request is a broadcast that reaches every clock on the network. Hardware
tests, agents and CI never run it. If a router drops `255.255.255.255`, pass the
broadcast address of the subnet, such as `192.0.2.255`, and call once per subnet
on a computer with several. Only IPv4 is used. Clocks in setup mode do not
answer, a guest network or client isolation can block the broadcast, and a
firewall has to let UDP port 4211 in. `DiscoveryError` is raised if that port
cannot be bound, for example because the script host of the firmware holds it,
or if the request cannot be sent. Nothing here was seen on a hardware clock. The
details are in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).
Finding a clock by mDNS is described next.

### Finding a clock by mDNS

`awtrixng.discovery.discover_mdns(timeout=2.0)` browses the service
`_awtrixng._tcp.local.` and returns a list of `DiscoveredClock`, sorted by address
and port. Its asynchronous form is `awtrixng.discovery.discover_mdns_async`. It
needs the package `zeroconf`, which is an optional extra:

```sh
pip install "awtrixng[mdns]"
uv add "awtrixng[mdns]"
```

Without the extra, both functions raise `ImportError` that names the install
command, before any zeroconf object is created. Importing `awtrixng.discovery`
and the UDP discovery work without it. The two functions are not exported at the
top of the package.

```python
from awtrixng.discovery import discover_mdns, discover_mdns_async

for found in discover_mdns():
    print(found.hostname, found.address, found.port, found.id)


async def find() -> None:
    for found in await discover_mdns_async(timeout=3.0):
        print(found.hostname, found.address, found.port, found.id)
```

The query is a multicast message to `224.0.0.251` on UDP port 5353, which every
host of the network reads. The whole `timeout` is waited, IPv4 only is used, and
no HTTP request is made. The package `zeroconf` decides when and how often the
query is repeated within that time, and which interfaces it uses: by default
`InterfaceChoice.All`, as the package declares. The services that appear in the
time are resolved at the same time, and one that is not resolved when the time
is up is dropped. With the default `timeout=2.0`, only the first startup queries
of the package, at about 0.1 and 1.1 seconds by its source, fall inside the
window. The call blocks, so async code calls `discover_mdns_async`, and
`discover_mdns` called in a thread that runs an event loop raises
`DiscoveryError`. A `timeout` that is not a number above 0 and at most 60 raises
`ValueError`, and a zeroconf that cannot start, for example because no network
adapter is usable, raises `DiscoveryError` that names only the class of the
cause. A cancelled task closes zeroconf.

A clock is found only if something advertises it. By the upstream description,
the ESP32 builds (TC001 and the S3 family) and the TC002 advertise
`_awtrixng._tcp` on the web port, with the text entries `id` (the device id),
`name` (the hostname) and `type` (`awtrixng`), and the TC002 answers only queries
from its own subnet. No mDNS code was found upstream for `awtrix-linux`. Nothing
here was seen on a clock or on `awtrix-linux`.

The entries of the text record are optional and untrusted, as anybody on the
network can advertise the service. `hostname` is the entry `name` if it is usable,
else the target of the service without `.local`, else the whole instance name
without the service type, and `type` is not read. Each is stripped of spaces,
and a name of only dots is not taken. `id` is the entry `id` if it is a short printable ASCII text,
and otherwise `None`. The keys are matched in lowercase only. A service with
several IPv4 addresses gives one clock for each, and unspecified, multicast,
loopback addresses, `255.255.255.255` and ports outside 1 to 65535 are dropped. A
broadcast address of a subnet and an address such as `169.254.1.2` are kept. At
most 256 clocks are returned, an address and port once, and of two services with
the same address and port the one whose instance name sorts first is kept. The result is a hint and not
authenticated: confirm a clock with `device.version()` before sending it anything
private. This package logs nothing, and its own errors hold no address and no
value of a record. The package `zeroconf` logs through its own logger `zeroconf`,
and a warning of it can hold the text of an exception, as `httpx` does for
requests, so set the level of that logger as needed.

The result is not merged with that of `discover`. A caller that uses both can
combine the two lists, and as `id` takes part in the comparison of
`DiscoveredClock`, the same clock found both ways is not equal. A router with
multicast filtering, client isolation, another subnet or a VLAN keeps the query or
the answer away. Hardware tests, agents and CI never run this query.

### Audio state and radio stations

`audio.state()` reads the audio state of the clock and returns an `AudioState`.
It is silent and plays nothing. Its `radio` is a `RadioState` (`playing`,
`station`, `title`, `error`, `underruns`, `decode_us`, `starved_ms` and
`buffer_bytes`), its `app` and `alert` are each an `AudioGroupState` (`playing`,
`name` and `error`), and its `stations` is the list of radio stations. Every
field is optional: a key that the clock leaves out, and a `null`, are `None`
(`model_fields_set` tells them apart), and unknown keys are kept in
`model_extra`. The call needs no feature of the clock. By the upstream
description it works on every platform, and an ESP32 reports zeros and an empty
list; only `awtrix-linux` was seen answering it, with every value empty or zero,
as it had played nothing.

`audio.stations.get()` returns the list of `RadioStation` (`name` and `url`; the
URL is left out of `repr`, as an address can hold a token). The list comes back in
the order of the clock. Upstream says only "alphabetical order by name". On
`awtrix-linux`, the order folded the case of ASCII letters, put numbers in their
natural order (9 before 10), kept equal names in byte order and did not fold
non-ASCII letters (Ärger came before äpfel). So a list set as Zulu, alpha, 10 and
9 came back as 9, 10, alpha, Zulu.

**`audio.stations.replace()` replaces the whole list.** Every station that is not
passed is removed, and an empty list erases them all.

```python
from awtrixng import AwtrixClient, RadioStation

with AwtrixClient("awtrix.local") as clock:
    stations = clock.audio.stations.get()
    stations.append(RadioStation(name="Example", url="http://radio.example.invalid/"))
    clock.audio.stations.replace(stations)  # the whole list, with the new one
    clock.audio.stations.replace([])  # erases all stations
```

Only the name and the URL of each station are sent, in the order that was given;
the clock sorts them. A station that was read without a name or a URL cannot be
passed back. `replace` takes a `list` or a `tuple` of `RadioStation`.

The routes for the stations are sent to the platforms `esp32s3`, `tc002` and
`linux`. On an `esp32` (a TC001), `UnsupportedFeatureError` is raised before the
request is sent, after one read of the capabilities. A platform that is not known
yet is let through. No radio is
needed for the routes (upstream). The feature specification lists the two routes
for the platforms S and T only. The library sends them to `linux` too: according
to the owner, the TC002 runs `awtrix-linux` inside, and `awtrix-linux` in a
container answered the routes. This rule is a platform rule only, as the
capabilities have no flag for the stations.

What the library refuses is under Inputs that the library refuses: anything but
a list or tuple, an entry that is no `RadioStation`, a name or URL that is not
text, and a control character or a lone surrogate in a name or URL. The last one
is a rule of this library. `awtrix-linux` took a tab, a newline, a NUL and an
ESC in a name and a tab, a newline and a NUL in a URL (DEL was tried in a name
only, and was read back unchanged), and then answered `GET
/api/v1/audio/stations` and `GET /api/v1/audio` with the character unescaped,
which is no JSON. Both reads then raised `InvalidResponseError` until a
`replace` fixed the list. The other characters below U+0020 were not tried; they
are refused as a precaution. A lone surrogate cannot be written as JSON.

The rest is left to the clock, which answers 422 and raises `InvalidValueError`
with the field, such as `stations[1].name`. Seen on `awtrix-linux` 1.3.0 (probe
output is not part of the repository): more than 32 stations (field `stations`), a
name that is empty or has more than 24 characters (counted in characters, not
bytes), a URL that is empty, has more than 255 characters or does not start with
a lower-case `http://` or `https://`, and a name that is used twice. A refused
list changes nothing. The clock took, without an error and unchanged, names that
differ only in case, the same URL twice, a name of spaces, a URL with a space
inside or at the end, user information, a port, a query and non-ASCII characters.

If the clock applied the list but could not save it, it answers 507 with "applied,
not saved yet", and `NotPersistedError` is raised. The list is active and is lost
with a restart (upstream). The call is not repeated. This was seen on
`awtrix-linux` with a data folder that could not be written to; the new list was
readable at once. With a writable folder, the list was stored in a file and was
still there after the container was restarted. None of this was seen on a clock.
A 401, 403 and a busy clock (503) behave as for every other call.

Seen on `awtrix-linux` 1.3.0 and not used by the library: the route also took a
plain array as the body, a request without a content type, and extra keys, which
it ignored. The library always sends an object with `stations`.

### Play and stop

**`audio.play()` makes a noise on a real clock.** According to the upstream
documentation (not seen on a clock), it plays at the volume times the alert
volume, and `loop=True` repeats a sound until it is stopped. Use it only on a
clock that is meant to make a noise, with a volume that is safe. No test of this
repository plays a sound on a clock.

```python
from awtrixng import AwtrixClient, Sound

with AwtrixClient("awtrix.local") as clock:
    clock.audio.play("ding")  # a stored sound, by its name
    clock.audio.play(Sound.rtttl("d:d=4,o=5,b=120:c,e,g", loop=True))
    clock.audio.play(["ding", Sound.speech("Hello")])  # the first one it can play
    clock.audio.play(Sound.station("Example"))  # a station, alone
    clock.audio.stop()  # everything
    clock.audio.stop("alert")  # or "app" or "radio"
```

`play` takes what the sound of a notification takes: the name of a stored sound,
a `Sound`, or a list or tuple of one to four of them. It returns `None` once the
clock has accepted the sound. That is not the same as heard: the upstream
documentation says that a file that is downloaded or a station that is tuned in
can still fail afterwards, and that the clock then reports it in `alert.error` or
`radio.error` of the audio state. Nothing of this was seen on a clock.
The upstream documentation also says that a sound plays as an alert and replaces
an alert that is playing, that a list plays the first entry that the clock can
play, and that `loop` does not work with a station (`Sound.station` has no
`loop`). `play` cannot send `nextBar`, a key for scripts.

Which kinds of sound a clock knows depends on its platform. The upstream
documentation lists `song` and `speech` for some platforms, `track` for others and
`station` for others still, and this was not seen on a clock. The library sends
every kind to every clock. `awtrix-linux` knew every key and answered a sound that
it could not play with 503 `unavailable`, naming what is missing, such as "no
sound output", "no melody output" or "no DFPlayer". That includes a name that has
no file and a station that is not in the list: the answer was 503, not 404. A 503
`unavailable` raises `UnavailableError` and is sent once. Only a busy clock (503
`serviceBusy`) is retried, and `DeviceBusyError` is raised if it stays busy. No
feature of the clock is checked first, as the specification lists both routes for
all platforms.

`stop()` and `stop(None)` stop everything and send `{}`. `stop("alert")` stops the
alert that is playing, `stop("app")` every sound of the scripts and `stop("radio")`
the radio (upstream). `awtrix-linux` answered 200 for each of them with nothing
playing, and its audio state did not change. A `"radio"` is sent to a clock
without a radio as well.

The library refuses a few inputs before anything is sent, under Inputs that the
library refuses: `None`, an empty text and anything that is no sound as the sound
of `play`, which includes a station in a list, and any other group for `stop`. The
messages never hold the value. A list is checked again and copied when `play` is
called, so a change to it afterwards is not seen. The rest is left to the clock,
which answers 422 and raises `InvalidValueError` with the field, such as
`[1].file` for an entry of a list. A 401, a 403 and a body that is too large behave
as for every other call.

On the hardware tests, `play` and `stop` are always refused, with every option.
A test of a sound on a clock is left for later, as it needs a safe volume.

### Audio clips

**`audio.play_clip()` makes a noise on a real clock.** It sends a recording, a WAV
or an MP3 file, which the clock plays once. The recording is sent as it is, in the
body of the request. According to the upstream documentation (not seen on a clock),
a WAV file is 16-bit PCM, mono or stereo, at 16000, 22050, 24000, 32000, 44100 or
48000 Hz, an MP3 file is MPEG-1, 2 or 2.5 layer III, and the clip plays like an
alert: at the volume times the alert volume, replacing an alert that is playing,
without a queue. No test of this repository plays a clip on a clock.

```python
from pathlib import Path

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.audio.play_clip(Path("ding.wav"))  # a file, read for the call
    clock.audio.play_clip(Path("ding.mp3").read_bytes())  # or the bytes of it
```

`play_clip` takes a path (`str` or `os.PathLike`) or the recording as `bytes`,
`bytearray` or `memoryview`. A `str` is always a path, never the content. It
returns `None` once the clock has accepted the clip, which the upstream
documentation answers with 200. That is not the same as heard. The type of the
content is taken from the first bytes: `audio/wav` for `RIFF` and `WAVE`,
`audio/mpeg` for an ID3 tag or the sync of a frame, and
`application/octet-stream` for anything else, which the clock then judges itself.
Nothing else about the recording is checked, so a clock that cannot play it
answers 422 and `InvalidValueError` is raised.

The clock needs the capability flag `"audio.clip"`, with no platform named.
Without it, `UnsupportedFeatureError` is raised before anything is sent. The size
is limited to 2 MiB (2097152 bytes) by the library: `PayloadTooLargeError` is
raised before anything is sent for more, and a file is read for at most one byte
more than that. Under Inputs that the library refuses are empty data and a source
of another type. A file that does not exist raises `FileNotFoundError` and a
directory `IsADirectoryError`. No confirmation is asked for.

Seen on `awtrix-linux` 1.3.0 with probes that bypassed the check of the flag, as
the program reports `"audio.clip"` as false, and not on a clock. The route answered
503 `unavailable` with the message "no clip playback" for every body that it read:
a WAV file, an MP3 file, a WAV file with the type `application/octet-stream`, text,
a body with the type `application/json`, a body with no type, and bodies of exactly
2 MiB and of 2 MiB and a byte. That raises `UnavailableError`, which is sent once.
An empty body was answered with 422 `validationFailed` ("body required"), a body of
9 MiB with 413, and `GET` with 405. Nothing was played, as the program has no
audio output, and the type of the content made no difference.

On the hardware tests, `play_clip` is always refused, with every option.

### Melodies

The melodies of the clock, which are stored as RTTTL text, are listed, saved and
deleted with `audio.melodies.list`, `save` and `delete`. Nothing here plays a
sound: a melody is only stored, listed or deleted. All of it was seen on
`awtrix-linux` only, not on a clock.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    created = clock.audio.melodies.save("doorbell", "d=4,o=5,b=100:e,c")
    print(created)  # True for a new melody, False for a replaced one
    for melody in clock.audio.melodies.list().melodies:
        print(melody.name, melody.notes, melody.duration_ms)
    clock.audio.melodies.delete("doorbell")
```

`list()` returns a `MelodyList`: its `melodies` are `Melody` objects with `name`,
`rtttl` (the stored text), `size_bytes` (`bytes` on the wire), `notes`,
`duration_ms` and `valid`, and `used_bytes` and `total_bytes` count the whole
storage of the clock, which the melodies share with other files. A melody that
the clock cannot read is listed with `valid=False`, `error` and `index`, as the
upstream documentation says; this was not seen, as `awtrix-linux` refuses an
unreadable text when it is saved. The answer must hold a list of `melodies`,
otherwise `InvalidResponseError` is raised. The order of the list was not
alphabetical on `awtrix-linux`, so do not rely on an order. The list survived a
restart of `awtrix-linux`.

`save(name, rtttl)` returns `True` if the melody is new (the clock answered 201)
and `False` if it replaced one (200). Any other success status raises
`InvalidResponseError`. A name is 1 to 24 characters of `A-Z`, `a-z`, `0-9`, `_`
and `-`, and names are case-sensitive (a name in capitals and the same name in
lower case were two melodies). The clock always sets the title of the stored text to the name: `d=4,o=5,b=100:e,c`
under the name `doorbell` is stored as `doorbell:d=4,o=5,b=100:e,c`, and the title
of a text that has one, or an empty one, is replaced. So `list()` returns the
stored text, not the text that was sent. The limit of 512 characters counts the
stored text, after the title has been set to the name, so the longest text that
can be sent depends on the name. A two-part text is stored with the name and a
colon in front: it was taken up to 510 characters under a name of 1 character,
501 under one of 10 and 487 under one of 24. A three-part text keeps its length
except that its title is swapped for the name, so a long title leaves more room
and a long name less. A text that is empty, too long or no RTTTL is left to the
clock, which answers 422 with the field `rtttl` and gives
the reason and the position, and `InvalidValueError` is raised.

`delete(name)` returns `None`. A name that does not exist raises `NotFoundError`
(404, "melody not found"), and so did a second delete of the same name, a name in
another case and a name that no melody can have. A delete is not hidden as
idempotent.

An MP3 and a melody never share a name. Saving a melody under the name of a
stored MP3 was answered with 409 `nameTaken` on `awtrix-linux`, after an MP3 of
that name had been uploaded, and `ConflictError` is raised; it is not retried.
The upstream guide gives this rule for the boards that store MP3s (ESP32-S3 and
TC002); it was not seen on a clock.
A 507 `insufficientStorage` was seen on `awtrix-linux` only with a melody folder
that cannot be written: a save and a replace were refused and the melody was not
stored, while a delete answered 404 "melody not found" and the melody stayed
listed. A data folder that cannot be written, with a writable melody folder, gave
no 507. The upstream documentation names a full storage for the 507. A 507 raises
`InsufficientStorageError`. As for every call, a 507 whose message says "not saved
yet" is raised as `NotPersistedError`; that was not seen for melodies. A busy
clock (503 `serviceBusy`) is retried, and `DeviceBusyError` is raised if it stays
busy. No feature of the clock is checked first, as the feature specification of
this library lists all three routes for all platforms.

The library refuses a few inputs before anything is sent, under Inputs that the
library refuses: a name that does not match, and an `rtttl` that is no `str` or
cannot be written as UTF-8. The messages never hold the value.

On the hardware tests, `save` and `delete` are always refused, with every option,
as they would change or erase a melody of the owner. `list` is passed, and a
test that reads the list, with counts and storage numbers only, passed on a TC001
and a TC002 according to the owner. No other call about melodies was seen on a
clock.

### MP3 files

The MP3 files of the clock are listed, uploaded, renamed and deleted with
`audio.mp3.list`, `upload`, `rename` and `delete`. Nothing here plays a sound:
a file is only stored, listed, renamed or deleted. All of it was seen on
`awtrix-linux` only, not on a clock. The upstream documentation says that every
platform stores MP3 files and that a TC001 does not play them; neither was seen.

```python
from pathlib import Path

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.audio.mp3.upload(Path("ding.mp3"))  # stored as ding
    clock.audio.mp3.upload(b"...", "chime")  # bytes need a name
    clock.audio.mp3.rename("chime", "bell")
    for file in clock.audio.mp3.list().files:
        print(file.name, file.size)  # "ding.mp3", "bell.mp3", ...
    clock.audio.mp3.delete("bell")
```

`list()` returns an `Mp3List`: its `files` are `Mp3File` objects with `name` and
`size`, `scripts` are `Mp3Script` objects with the `name` and `title` of a
script, `orphan` and the sounds in `files`, and `used_bytes` and `total_bytes`
count the whole storage of the clock, which the MP3 files share with the
melodies. The names in the list end with `.mp3`, unlike the names that `rename`
and `delete` take. The title of a script is its `@name` header, or the script
name without one, and `orphan` was true for the sounds of a script whose source
was gone. The answer must hold a list of `files`, otherwise
`InvalidResponseError` is raised; the other keys are optional. The order of the
list was not sorted on `awtrix-linux`, so do not rely on an order. The files
were there after a restart of the container.

`upload(source, name=None)` returns `None`. `source` is a path (`str` or
`os.PathLike`) or the data itself as `bytes`, `bytearray` or `memoryview`. A
`str` is always a path and never the content. Without a `name`, a path gives its
stem (`ding.mp3` is stored as `ding`), and bytes need a `name`. A name is 1 to 32
characters of `A-Z`, `a-z`, `0-9`, `_` and `-`, given without `.mp3`, and names
are case-sensitive (a name in capitals and the same name in lower case were two
files). The file is read completely into memory before it is sent, and the body
is built from it in memory: a file read from a path, or `bytes`, is held twice
while it is sent, and `bytearray` or `memoryview` data three times. An upload of
a name that a file has replaces the file, and a replacement that the clock
refused left the old file in place. A missing file raises `FileNotFoundError`
and a directory `IsADirectoryError`, before anything is sent.

The library does not look at the content, and it sets no size limit for an
upload. The clock decides. `awtrix-linux` answered 415 `unsupportedMediaType`,
"expected MP3", for data that is no MP3, such as empty data, text and a WAV
header, and `ApiError` is raised with the status 415; there is no class of its
own. It took four bytes of an MP3 frame header and an ID3 header followed by
zeros. A file of 4 MiB was taken, and a file of 8 MiB and above was refused with
413 whose message names 8388608 bytes; `PayloadTooLargeError` is raised. Sizes
between 4 and 8 MiB were not tried. A raw
socket got the same clean answer for bodies of 16 and 64 MiB, and an upload of
16 MiB through this client raised `PayloadTooLargeError` in the integration test.

`rename(old, new)` returns `None`; both names are given without `.mp3`. An
unknown `old` raises `NotFoundError` (404, "no such MP3"), also if `old` and
`new` are the same. A rename of a file to its own name was answered with 200 and
changed nothing, and a rename to the same name in another case worked. A `new`
that another file or a melody has was answered with 409 `nameTaken` and the field
`to`, and `ConflictError` is raised. Alarms, notifications and scripts that play
the old name are not changed (upstream documentation).

`delete(name)` returns `None`. A name that does not exist raises `NotFoundError`
(404, "no such MP3"), and so did a second delete of the same name, the name of a
melody and a name in another case. A delete is not hidden as idempotent.

An MP3 file and a melody never share a name. An upload under the name of a melody,
and a rename to it, were answered with 409 `nameTaken` on `awtrix-linux`, and
`ConflictError` is raised; it is not retried. A 507 `insufficientStorage`, "write
failed", was seen with an MP3 folder that cannot be written: a new file and a
replacement were refused, a delete answered 404 "no such MP3" while the file
stayed listed, and a rename answered 500 `internalError`, raised as `ApiError`.
`InsufficientStorageError` is raised for a 507, and `NotPersistedError` for one
whose message says "not saved yet" (not seen for MP3 files). A busy clock (503
`serviceBusy`) is retried with the same bytes, and `DeviceBusyError` is raised if
it stays busy. No feature of the clock is checked first.

An upload uses the `upload_timeout` of the client, 120 seconds unless it is set,
instead of `timeout`. A request that timed out is never retried, and an upload
that raised `RequestTimeout` may have been stored all the same, so list the files
before it is sent again.

The library refuses a few inputs before anything is sent, under Inputs that the
library refuses: a name that does not match, bytes without a name, a stem that
does not match, and a source that is neither a path nor bytes. The messages never
hold the path, the name or the data.

On the hardware tests, `upload`, `rename` and `delete` are always refused, with
every option, as they would change or erase a file of the owner. `list` is passed,
and a test that reads the list, with counts and storage numbers only, passed on a
TC001 and a TC002 according to the owner. No other call about MP3 files was seen
on a clock.

### Files

The files in the four asset folders of the clock, `/ICONS`, `/MELODIES`,
`/PALETTES` and `/MP3`, are listed, uploaded and deleted with `files.list`,
`upload` and `delete`, and a stored file is downloaded with `download`. These
calls are the general way to the files. For melodies and MP3 files, prefer
`audio.melodies.save` and `audio.mp3.upload`, which check the names the way those
files are played by. Nothing here plays a sound. All of it was seen on `awtrix-linux` only, not on a clock.

```python
from pathlib import Path

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.files.upload(Path("1234.gif"))  # into /ICONS, as 1234.gif
    clock.files.upload(b"FF0000\n00FF00\n", "/PALETTES", "warm")
    for file in clock.files.list("/ICONS").files:
        print(file.name, file.size)
    data = clock.files.download("/ICONS/1234.gif")  # the content, as bytes
    clock.files.delete("/ICONS/1234.gif")
```

`list(directory="/ICONS")` returns a `FileList`: its `files` are `StoredFile`
objects with a `name`, without the folder, and a `size`, and `used_bytes` and
`total_bytes` count the whole storage of the clock. The answer must hold a list
of `files`, otherwise `InvalidResponseError` is raised; the other keys are
optional. Most folders can be listed, with or without the slash at its start:
`awtrix-linux` and the upstream documentation list any folder, but a colon or
`..` in a folder name gave 400 `invalidPath` there. A folder that does not
exist, or that is a file, gave an empty list and no error, and a folder inside
the listed one was not reported, only files. The order was not sorted on
`awtrix-linux`, so do not rely on one. An empty folder name and `/` listed the
top folder of the storage, where the clock keeps files that are no assets. The
folder is sent as a query value, so no character of it changes the path. A very
long folder (20000 characters) made `awtrix-linux` drop the connection on a raw
request, while 1000 characters were fine; this was not run through the client.

`upload(source, directory="/ICONS", filename=None)` returns `None`. `source` is
a path (`str` or `os.PathLike`) or the data itself as `bytes`, `bytearray` or
`memoryview`. A `str` is always a path and never the content. Without a
`filename`, a path gives its name with the ending (`1234.gif`), and bytes need a
`filename`. `directory` is exactly `/ICONS`, `/MELODIES`, `/PALETTES` or `/MP3`,
in capitals and without a slash at the end. One file is sent per call. A file of
that name is replaced, and a replacement that the clock refused left the old
file in place. The file is read completely into memory before it is sent, and
the body is built from it in memory: a file read from a path, or `bytes`, is
held twice while it is sent, and `bytearray` or `memoryview` data three times. A
missing file raises `FileNotFoundError` and a directory `IsADirectoryError`,
before anything is sent.

A name is refused locally if it is empty, `.` or `..`, holds a slash, a
backslash, a quote or a control character, or holds two dots in a row anywhere.
A name without a slash cannot be taken by the clock for a full path or make a
folder. Two dots anywhere are refused as the upstream documentation refuses `..`
in a path; `awtrix-linux` agreed. A colon was refused by the clock with 400
`invalidPath`, and the library leaves it to the clock. A name in `/MP3` must be
1 to 32 characters of `A-Z`, `a-z`, `0-9`, `_` and `-` followed by `.mp3` (the
ending belongs to the name here, unlike for `audio.mp3.upload`); the clock
answered 400 `invalidName` for 33 characters, for `.MP3`, for a space and for a
name without the ending. The messages never hold the path, the folder, the name
or the data.

The library does not look at the content, and it sets no size limit. The folder
decides what the clock takes: GIF and JPEG for `/ICONS`, by their first bytes
and whatever the ending of the name, RTTTL text for `/MELODIES`, lines of six
hexadecimal digits for `/PALETTES` and an MP3 file for `/MP3`. Other content,
also a PNG and empty data, was answered with 415 `unsupportedMediaType` and
raised as `ApiError` with the status 415, and the old file stayed. A file of 7
MiB was taken, and a file of 8 MiB and above, also of 16 MiB, was answered with
413, raised as `PayloadTooLargeError`. The limit counts the whole multipart
body: a file of 8 MiB less 1 KiB was taken. With 7 MiB in use, a file of 1 MiB
was answered with 507 `insufficientStorage` and raised as
`InsufficientStorageError`; the same answer came for every upload into a folder
that could not be written.

An MP3 file and a melody never share a name, and `awtrix-linux` applied this
between `name.txt` in `/MELODIES`, which is what `audio.melodies.save` stores,
and `name.mp3` in `/MP3`, in both directions: the upload was answered with 409
`nameTaken`, and `ConflictError` is raised without a retry. A melody file
without `.txt` had no such conflict and is not listed by `audio.melodies.list`.
Files do not rewrite what those calls check: a name that they would refuse can
be stored, and a melody file of 25 characters before `.txt` was stored and not
listed. A file uploaded to `/MP3` was listed by `audio.mp3.list`.

`delete(path)` returns `None`. The `path` is `/FOLDER/name` with the folder as
above and the name checked as for an upload, so a path with a further folder, a
`..` or an empty name is refused; the name is the one that the list gives, such
as `/MP3/ding.mp3`. A file that does not exist raises `NotFoundError` (404,
"file not found"), and so did a second delete and a name in another case, so a
delete is not hidden as idempotent. In a folder that could not be written, a
delete answered 404 and the file stayed listed. Deleting a file of `/MELODIES`
or `/MP3` removed it from the audio lists. Deleting an icon also removes its
link to the icon hub (upstream documentation, not seen).

`download(path)` returns the content of a stored file as `bytes`. The `path` is
`/apploop.json`, `/radio.json`, or starts with `/ICONS/`, `/MELODIES/`,
`/PALETTES/`, `/MP3/` or `/SCRIPTS/`, in capitals, followed by a name that can
lie in folders of its own, with at most 8 segments in all: `/ICONS/1234.gif`, or
`/SCRIPTS/clock/ding.mp3` for the sound of a script. A script itself is the file
`/SCRIPTS/name.ax`. Every segment is encoded, so a `?`, a `#` or a `%` is part
of a name. The request is a `GET` without a query, and it asks for the content as
it is stored (`Accept-Encoding: identity`); `awtrix-linux` never compressed an
answer. The content is returned as it is, whatever its type, so a file that looks
like JSON is not read, and an empty file gives empty `bytes`: a file of zero
bytes that was placed in the storage of `awtrix-linux` directly was served with
200, although every upload of empty content was answered with 415. The whole file
is read into memory and no size limit applies, so a large MP3 file or a sound of
several MiB is held completely; a file of about 7 MiB was downloaded in a
fraction of a second there. A file that does not exist raises `NotFoundError`
(404, "file not found"), also in every one of the five folders and for a folder
name with a slash at its end. `/radio.json` and `/apploop.json` answered 404
until the stations were replaced and the order of the apps was set, and then
gave a JSON object. A path that cannot name one file is refused locally with
`ValueError`, before anything is sent, and the message never holds the path: a
path that is no `str`, a folder name without a name behind it (`/ICONS`, `/ICONS/`),
another folder or a folder in another case, an empty, `.` or `..` segment, two
dots in a row, a control character or a backslash. A wrong case, such as
`/icons/a.gif`, was answered with 404 "unknown route" by `awtrix-linux`; there a
double slash, a `/./` segment and an encoded slash or letter reached the same
file, which is why the library does not send them. With a login set, the
credentials are needed for every download, also for a file that does not exist
(401 without them, 404 with them). A busy clock (503) is retried. Any other
answer, 304 included, raises `ApiError`: `awtrix-linux` answered a request with a
matching `If-None-Match` with 304 and an empty body, and the library sends no such
header. The upstream documentation adds that `/SCRIPTS`, `/apploop.json` and
`/radio.json` are served only outside of the setup mode (not seen). `awtrix-linux`
answered a `HEAD` of a file with 404, and the library sends `GET` only. The
content type of the answer is not used.

Some of these files are private. `/radio.json` holds the radio stations as they
are stored, and a station address can hold a user name and a password (a made up
pair was stored and served as it was on `awtrix-linux`); `/apploop.json` holds
the order of the apps, and `/SCRIPTS` holds the scripts and the sounds of the
owner. The library never logs or shows the content, in an error message or
anywhere else. The path of a request is not hidden: the library writes it to its
logger `awtrixng` at the level DEBUG, and `httpx` writes the whole URL, the path
included, at the level INFO, so the names of the files of the owner can end up in
logs. The path is also part of the message of a connection error and of an answer
that cannot be read.

A busy clock (503) is retried with the same bytes, and `DeviceBusyError` is
raised if it stays busy. No feature of the clock is checked first. An upload
uses the `upload_timeout` of the client instead of `timeout`. A request that
timed out is never retried, and an upload that raised `RequestTimeout` may have
been stored all the same, so list the files before it is sent again. With a
login set, every call needs the credentials and raises `AuthenticationError`
without them. The upstream documentation says that the 401 for an upload comes
only after the whole body was sent; `awtrix-linux` answered at once, also for a
body that was cut off, and stored nothing. A clock that answers early may end a
big upload as a connection error; this was not probed. The upstream
documentation adds 403 in setup mode, raised as `ForbiddenError`; not seen.

On the hardware tests, `upload` and `delete` are always refused, with every
option, as they would replace or erase an icon, a melody, a palette or an MP3
file of the owner, and so is any request under `/api/v1/files` that is not a
`GET` or a `HEAD`. `list` is passed only for the four asset folders above (the
default is `/ICONS`): `awtrix-linux` and the upstream documentation list any
folder, and the names of the scripts of the owner are never read, so a folder in
another case, with a slash at its end, empty, encoded twice or given with
another parameter is refused. A test that reads the four folders, with types and
storage numbers only, passed on a TC001 and a TC002 according to the owner. A
download is passed only for
one flat file of `/ICONS`, `/MELODIES` or `/PALETTES`, written exactly as
`/FOLDER/name`, with a name of letters, digits, dots, underscores and hyphens,
and with no query: nothing under `/MP3` or `/SCRIPTS`, and neither `/radio.json`
nor `/apploop.json`, is ever read, in any case or encoding, and a `files.download`
of them is refused with every option. No hardware test downloads a file. Nothing
about files was seen on a clock.

### Icons

An icon of `/ICONS` can be renamed with `icons.rename`, and its link to the icon
hub that it came from can be saved, read and removed with `icons.set_origin`,
`icons.origins` and `icons.delete_origin`. The files themselves are uploaded and
deleted with `files.upload` and `files.delete`. Nothing here plays a sound. All
of it was seen on `awtrix-linux` only, not on a clock.

```python
import hashlib
from pathlib import Path

from awtrixng import AwtrixClient

# The checksum of the file is the caller's to compute.
sha256 = hashlib.sha256(Path("post.gif").read_bytes()).hexdigest()

with AwtrixClient("awtrix.local") as clock:
    clock.icons.rename("mail.gif", "post.gif")
    clock.icons.set_origin("post.gif", "https://hub.example.org/icons/", "post", sha256)
    for origin in clock.icons.origins():  # a list of IconOrigin
        print(origin.name, origin.hub, origin.slug, origin.sha256)
    clock.icons.delete_origin("post.gif")
```

Every name is the full file name of the icon with its extension, as
`files.list` gives it, such as `mail.gif`. The clock takes 1 to 32 letters,
digits, underscores or hyphens followed by `.gif` or `.jpg` (upstream
documentation; `awtrix-linux` refused anything else with 400). The library only
refuses what is no `str` or cannot be written as UTF-8, and leaves the form of
every name, hub, slug and checksum to the clock, which answers 400 with
`BadRequestError`. `files.upload` takes any name for `/ICONS`, so `files.list`
can show an icon, such as `a.png` or one with a space, that `icons.rename` and the
links cannot handle.

`rename(old, new)` returns `None`, and `new` keeps the extension of `old`. A
missing icon raises `NotFoundError` (404). A name that is taken raises
`ConflictError` (409, code `nameTaken`, field `to`), which is not retried; on
`awtrix-linux` this applied also if an icon with the same name part and the
other extension existed. A changed extension gave 400 with the code
`invalidName`, the message `extension must stay` and the field `to`, and a
change of the case alone was accepted. A rename to the same name gave 200 and is
sent as any other. The link of the icon is moved with the file. Nothing else that
names the icon is changed: an app, a notification or a script that uses the old
name shows no icon afterwards, and the library cannot find them. A request that
timed out is never retried and may have renamed the icon all the same, so a
repeated call would then raise `NotFoundError` or `ConflictError`.

`set_origin(name, hub, slug, sha256)` returns `None`. A link is replaced as a
whole, and the same call can be sent again. On `awtrix-linux` the clock took, for
the name, a `.gif` or `.jpg` file of 1 to 32 characters; for the hub, an
`https://` address that ends in `/icons/`, of at most 240 characters, without a
user name, a query, a fragment, a `%` or a dot segment (a port, a path in front
of `/icons/` and an upper-case host were taken); for the slug 1 to 32 of `a-z`,
`0-9`, `_` and `-`; and for the checksum 64 lower-case hexadecimal digits. Every
value that it took was stored as it was sent. The library never computes the
checksum: it is the checksum of the local file at the time of the call, and the
caller is responsible for it and for keeping it current. The encoded body must
not be larger than 1024 bytes, which `awtrix-linux` took and refused at 1025 with
413; the library raises `PayloadTooLargeError` without sending it. An icon that
does not exist raises `NotFoundError` (404), a store that cannot be written
raises `ApiError` with the code `storageError` (500), and the earlier link is
kept. The upstream documentation adds 507 for 64 links or 16 KiB, raised as
`InsufficientStorageError`, which was not seen; a 507 whose message contains
`not saved yet` raises `NotPersistedError`, also not seen for these calls.

`origins()` returns a list of `IconOrigin`, in the order of the clock, each with
`name`, `hub`, `slug` and `sha256`, every one of them `str` or `None`; an empty
list is a valid answer, and unknown keys are kept. The answer must hold the key
`icons`, otherwise `InvalidResponseError` is raised. The upstream documentation
says that the list holds at most 64 links and leaves out links of icons that no
longer exist. A damaged store file was answered with 500 and the code
`storageError`.

`delete_origin(name)` returns `None` and sends a `DELETE` with the name as the
query value `name`. The clock answered 200 also for an icon without a link and
for an icon that does not exist, so the call can be repeated and does not tell
whether a link was there.

The links and the files belong together. `files.delete` of an icon removes its
link, and on `awtrix-linux` an icon whose link could not be removed was not
deleted (500). A file that is uploaded over an icon keeps the link and the
checksum that was stored, which then is stale; the library does not update it.
Links survived a restart of the program. A busy clock (503) is retried, and a
request that timed out is not. With a login set, every call needs the
credentials and raises `AuthenticationError` without them. The upstream
documentation adds 403 in setup mode, raised as `ForbiddenError`; not seen.

The name of `delete_origin` is part of the URL, so it is written to the `httpx`
log at the level INFO. The debug log of the `awtrixng` logger holds the method
and the path only, and never a query or a body. The links hold no secret that
the library knows of, but the hub and the slug name the source of an icon of the
owner.

On the hardware tests, `rename`, `set_origin` and `delete_origin` are always
refused, with every option, as they would break the apps of the owner that name
an icon or replace or erase a link of the owner, and so is any request under
`/api/v1/icons` that is not a `GET`. `origins` is passed only as a `GET` of
exactly `/api/v1/icons/origins`, written as it is, with no query and no body. A
test that reads the links, with types only, passed on a TC001 and a TC002
according to the owner. No hardware test renames an icon or saves or removes a
link, and no other call about icons was seen on a clock.

### Scripts

A script is a program in the Berry language that the clock keeps as an app.
`scripts.source` reads the source of an installed script and `scripts.install`
installs or replaces one. Further calls replace a script only if it is unchanged
(`scripts.update`), read and change its settings (`scripts.config`,
`scripts.update_config`) and its data (`scripts.data`, `scripts.update_data`),
list what scripts share (`scripts.shared`), list, store and delete its sounds
(`scripts.sounds.list`, `scripts.sounds.upload`, `scripts.sounds.delete`,
`scripts.sounds.delete_all`) and remove it (`scripts.remove`). All exist on the
synchronous and the asynchronous client. What follows was seen on `awtrix-linux`
only, not on a clock; the details are in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md),
and a short guide is
[`docs/scripts.md`](https://github.com/harrtho/awtrixng/blob/main/docs/scripts.md).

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

with AwtrixClient("192.0.2.10") as clock:
    result = clock.scripts.install("hello", SOURCE)
    # The call returned, which does not mean that the script works.
    result.raise_for_error()
    assert clock.scripts.source("hello") == SOURCE
```

**An install that returns does not mean that the script works.** A script that
does not compile, or that fails in its `setup`, is installed all the same: the
clock stores the source and answers 200 with an `error`. `scripts.install`
returns a `ScriptResult` with `ok`, `name` and `error`, and raises nothing for
such a script. Either read `result.error`, which is `None` for a script that
started, or call `result.raise_for_error()`, which raises `ScriptError` with the
`message`, the `line` and the `hook` of the error. `line` and `hook` are `None`
where the clock did not send them. The `message` can hold the token of the
source that the clock failed on, so it can be as large as the source. `ok` is
not looked at by `raise_for_error`. With scripting switched off on the clock,
after the clock was restarted, a script is saved and answered with no error
without having been run.

- **The text is never changed.** `source` is sent as UTF-8 exactly as it is
  given, and `scripts.source` returns what the clock stores: no newline is
  normalised (CRLF, a lone CR and a missing newline at the end stay), nothing is
  stripped, and a byte order mark is neither added nor removed. A source that
  is no valid UTF-8 raises `InvalidResponseError`, which never holds the content.
  An empty source from the clock is a valid answer.
- **The library neither compiles nor lints Berry.** Comments in Berry start with
  `#`. A source that begins with a byte order mark is stored unchanged, but the
  clock reports a syntax error and the script never runs.
- **Names** follow the rule of an app name: 1 to 32 letters, digits, underscores
  or hyphens. `active`, `next`, `previous` and `order` are refused before
  anything is sent, as the clock refuses them. The clock tells two names apart that
  differ in case and refuses the name of a built-in app such as `Time` with 422
  (`InvalidValueError`). The source of a script that does not exist raises
  `NotFoundError`.
- **An empty source** is refused by the clock with 422 (`InvalidValueError`,
  field `source`) and nothing is stored. A source of whitespace only is stored
  and answered with an `error`.
- **Size.** The library sets no limit. `awtrix-linux` took 8 MiB and refused
  16 MiB with 413 (`PayloadTooLargeError`). With the 8 MiB of storage in use,
  scripts of 3 MiB and 4 MiB that were installed further were answered with 200
  and no `error`, and were missing from `/SCRIPTS`; the library does not
  detect this.
- **Timeouts.** A request that times out is not sent again, and the script may
  have been installed all the same. Calling `install` again is safe, as it
  replaces the script.
- **Updating** a script that was read is `scripts.update`, described below.
- **Settings of a script** are read and changed with `scripts.config` and
  `scripts.update_config`, described below.
- **Stored data and shared values** are read with `scripts.data` and
  `scripts.shared`, and changed with `scripts.update_data`, described below.
- **Removing** a script is `scripts.remove(name)`, which also deletes its sounds.
  `apps.delete(name)` alone keeps the sounds of the script, and
  `scripts.remove(name, sounds=False)` does the same. The sounds are listed,
  uploaded and deleted with `scripts.sounds.list`, `scripts.sounds.upload`,
  `scripts.sounds.delete` and `scripts.sounds.delete_all`.
- **Hardware tests.** The guard of the hardware tests refuses every script
  request, including reads, with every option, so no hardware test reads or
  installs a script.

#### Updating a script only if it has not changed

`scripts.update(name, source, expected_source=...)` replaces a script only if the
source that the clock stores is still exactly `expected_source`, and the check
and the replacement happen in one step on the clock. `expected_source=None`
creates a script only if none of that name exists. The argument is required, the
call returns `None`, and the clock must report the capability `scriptUpdates`.
The method is described by the upstream documentation; the rest below was seen
on `awtrix-linux` only, not on a clock.

```python
from awtrixng import AwtrixClient, ConflictError, InvalidValueError, NotFoundError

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

with AwtrixClient("192.0.2.10") as clock:
    result = clock.scripts.install("hello", SOURCE)
    result.raise_for_error()

    stored = clock.scripts.source("hello")
    edited = stored.replace('"hi"', '"hello"')
    try:
        clock.scripts.update("hello", edited, expected_source=stored)
    except ConflictError as error:
        # The stored source is no longer `stored`: read it again and decide.
        assert error.code == "scriptChanged"
    except InvalidValueError as error:
        # The new source did not compile, and the old script is still in place.
        print(error.message)
    except NotFoundError:
        # The script was deleted after it was read: create it, if that is wanted.
        clock.scripts.update("hello", edited, expected_source=None)
```

- **Read, edit, update.** Take `expected_source` unmodified from
  `scripts.source(name)`. The clock compares byte for byte, so a changed newline,
  a stripped byte order mark or a trimmed end makes the call fail with a conflict.
- **A conflict is `ConflictError` with the code `scriptChanged`.** The code is
  the same for a source that has changed and for `expected_source=None` on a name
  that exists, so the two cannot be told apart, and in both the script is left
  as it was. `ConflictError` with the code `scriptsOnHost` is described by the
  upstream documentation for clocks whose scripts run on a script host; it was
  not seen.
- **A source that does not compile** raises `InvalidValueError`, with the message
  of the compiler. The old script is still in place, and a script that was to be
  created is not stored. This differs from `scripts.install`, which stores such a
  script and reports an `error`. A source that is identical to the stored one is
  answered with 200 even if it does not compile, as nothing is replaced.
- **Later errors are not reported.** An error that happens when the script runs
  after the update is not part of the answer.
- **A repeat is not safe.** A request that times out is never sent again, and it
  may have been applied. Unlike `scripts.install`, calling `update` again with the
  same arguments would then raise `ConflictError`, as the stored source is
  already the new one. This is deduced from the answer to a stale
  `expected_source`; no timeout was tried. Read the source and decide.
- **No fallback.** The call never replaces itself with `scripts.install`. If the
  clock does not report `scriptUpdates`, `UnsupportedFeatureError` is raised
  before anything is sent.
- **A script that does not exist** raises `NotFoundError` for a string as
  `expected_source`. With scripting switched off on the clock, after a restart,
  `update` answers 503 (`UnavailableError`), while `scripts.install` stores the
  script.
- **Hardware tests.** The guard of the hardware tests refuses every script
  request, including this one.

#### Settings of a script

A script declares settings as `# @config` lines in its header, such as a city, a
switch or a color. `scripts.config(name)` lists them with their values, and
`scripts.update_config(name, changes)` changes some of them. Both exist on the
synchronous and the asynchronous client, and neither needs a capability. What
follows was seen on `awtrix-linux` only, not on a clock.

```python
from awtrixng import AwtrixClient, Color, InvalidValueError, ScriptError

with AwtrixClient("192.0.2.10") as clock:
    config = clock.scripts.config("weather")
    for field in config.fields:
        print(field.key, field.type, field.label, field.default, field.value)
    for line in config.warnings:
        print("not read:", line)

    try:
        result = clock.scripts.update_config(
            "weather", {"city": "Berlin", "metric": True, "tint": Color(0, 255, 0)}
        )
        result.raise_for_error()
    except InvalidValueError as error:
        # Nothing was changed and the script was not restarted.
        print(error.field, error.message)
    except ScriptError as error:
        # The settings were saved, but the restarted script failed.
        print(error.hook, error.line, error.message)
```

- **Reading.** `scripts.config` returns a `ScriptConfig` with the `fields` in the
  order of the header and the `warnings` of the clock for lines that it could
  not read. A `ScriptConfigField` has the `key`, the `type` (`bool`, `text`,
  `number`, `slider`, `select` or `color`), the `label`, the `default` and the
  `value` now, and `help`, `unit`, `group`, `hint`, `min`, `max`, `step`,
  `maxlen` and `options` only where the header gave them, otherwise `None`. A
  script without settings gives an empty list. The `value` is whatever the
  script stored last, so it can differ from the `default` without a change by a
  client. A color is a number, and `value_as_color()` makes a `Color` of it.
  `hint` is gray text for an empty box and is never a value: it is not sent back.
- **Saving restarts the script.** Every successful change starts the script
  again, also one that sets the value that a setting has, so `init` and `setup`
  run again with the new values and what the script held in memory is gone. What
  it stored stays.
- **Check the result.** `update_config` returns a `ScriptResult`. The restarted
  script can fail, and the clock still answers 200 with its `error`, so
  `raise_for_error()` is the check to make. It raises `ScriptError` with the
  message, the line and the hook, for example `setup`. A later change that makes
  the script work clears the error.
- **All or nothing.** If one setting is refused, the clock answers with 422 and
  nothing is changed and the script is not restarted. The library raises
  `InvalidValueError` with the `field` and the reason, for a key that the script
  did not declare, a value of the wrong type, a `select` value that is not on
  the list, a text that is too long, a color that is not one, and for a script
  without settings (`no settings`).
- **Numbers are limited, not refused.** A `number` or a `slider` beyond its `min`
  or `max` is set to the nearest limit. `step` is not applied, and a `float` is
  kept. Large numbers keep about ten significant digits.
- **Colors.** Send a `Color`, an `Hsv` or text such as `"#00FF00"`: the clock
  stores each of them as the number of the color. A whole number is sent as it
  is, and for a color setting the clock changed one beyond 0 to 16777215 without
  a sign (-1 and 16777216 became 0). The library does not know the type of a
  setting, so it does not refuse such a number.
- **No local checks against the settings.** Only the shape is checked before
  anything is sent: a mapping of at least one setting, keys of the form
  `[A-Za-z_][A-Za-z0-9_]{0,23}`, and values that are a `bool`, a `str`, a whole
  number, a finite `float`, a `Color` or an `Hsv`. Anything else raises
  `ValueError`, naming the key and never the value.
- **An empty mapping raises `ValueError`.** The clock restarted the script for
  `{}` and changed nothing.
- **A script that does not exist**, `Time` and `Date` raise `NotFoundError`. With
  scripting switched off on the clock, after a restart, `config` works and
  `update_config` raises `UnavailableError` (503).
- **Timeouts.** A request that times out is not sent again, and it may have been
  applied. The same call can be repeated: it sets the same values and restarts the
  script once more.
- **Hardware tests.** The guard of the hardware tests refuses every request to
  the settings of a script, including reads, with every option.

#### Data of a script and shared values

A script keeps values with `store.set`. `scripts.data(name)` reads them as a
`dict`, and `scripts.update_data(name, changes)` sets, adds and removes keys.
`scripts.shared()` lists the values that scripts hand to each other with
`shared.set`. All three exist on the synchronous and the asynchronous client, and
none needs a capability. What follows was seen on `awtrix-linux` only, not on a
clock.

```python
from awtrixng import AwtrixClient, InvalidValueError, ScriptError

with AwtrixClient("192.0.2.10") as clock:
    print(clock.scripts.data("game"))  # {"unl": 7, "best": [12, 40, 9, 0]}

    try:
        result = clock.scripts.update_data(
            "game", {"unl": 8, "best": [12, 40, 9, 1], "old": None}
        )
        result.raise_for_error()
    except InvalidValueError as error:
        # The key is a setting of the script: nothing was changed.
        print(error.field, error.message)
    except ScriptError as error:
        # The values were saved, but the restarted script failed.
        print(error.hook, error.line, error.message)

    for value in clock.scripts.shared():
        print(value.owner, value.key, value.type, value.value, value.age_ms)
```

- **Reading.** `scripts.data` returns a plain `dict` with the types of JSON: a
  `bool`, a number, a `str`, `None`, a `list` or a `dict`. It is empty for a script
  that stored nothing. The settings of the script are not in it, and a key that
  the script cleared with `store.set(key, nil)` is gone. The order of the keys is
  not the order of writing. The data is kept when the clock restarts.
- **Changing.** Every key that is given is set, which adds it or replaces what was
  there. `None` removes the key, and the keys that are not given are kept. A
  nested mapping replaces the stored one and is not merged, and a `None` inside
  it stays a null. A key that the script declares as a setting is refused by the
  clock with `InvalidValueError` (422, the `field` is the key), and nothing is
  written, also for the other keys of the call. `update_config` changes settings.
- **Saving restarts the script.** Every successful change starts the script again,
  also one that changes nothing, so `init` and `setup` run again and read the new
  values, and what the script held in memory is gone.
- **Check the result.** `update_data` returns a `ScriptResult`. The restarted
  script can fail, and the clock still answers 200 with its `error` and has saved
  the values, so `raise_for_error()` is the check to make. A later change that
  makes the script work clears the error.
- **An empty mapping raises `ValueError`.** The clock restarted the script for
  `{}` and changed nothing.
- **What the clock does silently.** The clock keeps about 6 significant digits of
  a float, writes 2.0 as the whole number 2, stores 1e-300 as 0, and reads `-0.0`
  back as `-0`, and as 0 only after a restart. These are not checked here. Three things destroy data and
  are refused with `ValueError`, naming the key and never the value: a text with a
  NUL, in a value or in a key, made the clock drop all the data of the script and
  answer 200; a whole number outside of 64 bits (-2**63 to 2**63 - 1) was wrapped
  around and stored as another number; and a float beyond what fits in 32 bits
  (3.4028234663852886e38) was not stored, and removed the key if it was stored.
  `nan` and the infinities are refused as well.
- **What is taken.** A value is `None`, a `bool`, a `str`, a number, or a `list`
  or a mapping of these, nested up to 14 levels, which is what `awtrix-linux`
  took (15 levels of mappings and 16 of lists were refused as invalid JSON; it was
  not checked on an ESP32). A `Color`, an `Hsv`, `bytes`, a `set` and a `tuple`
  raise `ValueError`, and so does an empty key, a key that is no `str` and a value
  that holds the same value so often that the changes hold more than 5 million
  values. Any other key was taken (1024 characters, spaces, dots, which do not
  nest). A character outside of the first plane is sent as UTF-8 and stored as it
  was sent.
- **Limits.** The library refuses a body above the limit of the platform before
  it sends `update_data` (and `update_config`): 8192 bytes for `esp32` and
  `esp32s3`, and 2 MiB for every platform except `linux`. A larger body raises
  `PayloadTooLargeError` (see Connections). The figures below are what
  `awtrix-linux` did, not the limits of a clock. A body of 8388608 bytes was
  answered with 200 and one of 8388609 bytes with 413, and the value in the body
  of 8388608 bytes was not stored, which is above the 7 MiB that a script kept.
  With about 7 MiB of data in a script, a further value was answered with 200
  and was not stored; the library does not detect this.
- **A script that does not exist**, `Time` and `Date` raise `NotFoundError`. With
  scripting switched off on the clock, after a restart, `data` still answers and
  `update_data` raises `UnavailableError` (503). 403 in setup mode, 507 for not
  enough memory (nothing was changed) and 409 `scriptsOnHost` (`ConflictError`,
  the scripts run on a script host) are upstream documentation and were not seen.
- **Timeouts.** A request that times out is not sent again, and it may have been
  applied. The same call can be repeated: it sets the same values and restarts the
  script once more.
- **The values can be secrets.** The library never logs them and never puts them
  in a message.
- **Shared values.** `scripts.shared()` returns a list of `SharedValue` with the
  `owner` (the name of the script), the `key`, the `type`, the `value` and the age
  `age_ms` in milliseconds, which grows until the script writes the value again.
  The list is sorted by owner and then by key in the order of the bytes of the
  text, and it is empty when nothing is shared. The `type` is `int`, `real`,
  `bool` or `string`. A `real` with no fraction has a whole number as its value
  (2.0 came as 2), and a `real` that is not finite, or beyond 32 bits, has the
  value `None`, so `type` says what the script shared. Only the owner can change a
  value, and only a key of 1 to 24 letters, digits, `_` and `-` and a single
  value is shared.
- **What drops shared values.** Nothing that is shared survives a restart of the
  clock, unlike the data of a script. A value is also dropped when the script is
  removed, saved again or restarted, which a change of its data or its settings
  does, and the script shares it again only if it does so when it starts. With
  scripting switched off, after a restart, `shared` raises `UnavailableError`
  (503, `no scripting`).
- **Hardware tests.** The guard of the hardware tests refuses every request to
  the data of a script and to the shared values, reads included, with every
  option, so no hardware test reads or changes them.

#### Sounds of a script

A script plays sounds that are kept in a folder of its own, next to its source.
`scripts.sounds.list`, `scripts.sounds.upload`, `scripts.sounds.delete` and
`scripts.sounds.delete_all` list, store and delete them, and `scripts.remove`
removes a script and its sounds. All exist on the synchronous and the
asynchronous client, and none needs a capability. **Nothing here plays a
sound.** What follows was seen on `awtrix-linux` only, not on a clock.

```python
from pathlib import Path

from awtrixng import AwtrixClient, NotFoundError

with AwtrixClient("192.0.2.10") as clock:
    # A path is named by its stem: boost.mp3 is stored as the sound "boost".
    clock.scripts.sounds.upload("hello", Path("boost.mp3"))
    # Bytes need the name of the sound, which has no .mp3 ending.
    clock.scripts.sounds.upload("hello", Path("ding.mp3").read_bytes(), sound="ding")

    listed = clock.scripts.sounds.list("hello")
    for sound in listed.files:
        print(sound.name, sound.size, sound.sha256)  # boost.mp3 20411 3f2a...
    print(listed.used_bytes, listed.total_bytes)  # the whole storage of the clock

    clock.scripts.sounds.delete("hello", "ding")
    try:
        clock.scripts.sounds.delete("hello", "ding")
    except NotFoundError:
        pass  # a delete of one sound is not idempotent

    clock.scripts.sounds.delete_all("hello")  # idempotent: also if none is left

    # Deletes the script and, by default, its sounds. Both can be repeated.
    clock.scripts.remove("hello")
```

- **Listing.** `scripts.sounds.list(name)` returns a `ScriptSoundList`: the
  `files`, each with the `name` (with `.mp3`), the `size` and the `sha256` as 64
  lower-case hexadecimal digits, which matched the SHA-256 of the bytes that had
  been sent, and `used_bytes` and `total_bytes`, which count the whole storage of
  the clock, not only the sounds. A script without sounds gives an empty `files`.
  The order is that of the clock, not sorted. The list works for a script that was
  deleted and left sounds behind. It raises `NotFoundError` only if the clock has
  neither the script nor a sound of it.
- **Uploading.** `upload(name, source, sound=None)` takes a path (a `str` is
  always a path, never the content) or `bytes`, a `bytearray` or a `memoryview`.
  The script must be installed, or `NotFoundError` is raised. A sound of the same
  name is replaced, and the call returns `None` either way. The names are checked
  first, the script and then the sound, and a file is read last. The file is read
  completely and the body is built in memory, so it takes twice the size of the
  file, and three times for a `bytearray` or a `memoryview`. A request that times
  out is not sent again, and the sound may have been stored all the same.
- **Names.** The script follows the rule of the name of an app. The sound
  matches `[A-Za-z0-9_-]{1,32}` and has no `.mp3` ending: the clock added it, took
  `.mp3` in lower case only, and told `A.mp3` and `a.mp3` apart. A name that
  is refused raises `ValueError` before anything is sent, with a message that does
  not hold the name.
- **No check of the content or the size here.** The clock looks at the first bytes
  only: `awtrix-linux` took data that started with `ID3` and data that started
  with an MP3 frame header (FF and a second byte of E0, F3, FA, FB or FF), and
  refused empty data, a single byte, text, a WAV header and Ogg data with 415,
  which is raised as an `ApiError` with the status 415, and stored nothing. A
  body of more than 8388608 bytes, the multipart framing included, raised
  `PayloadTooLargeError` (413), and a sound that did not fit in the storage
  `InsufficientStorageError` (507), which kept the sound that was there before.
  400 sounds were stored for one script.
- **Two files in one request.** The upstream documentation says to send one file.
  `awtrix-linux` stored both when a request held two. This library sends one.
- **Deleting one sound.** `delete(name, sound)` works for a script that is not
  installed, so the sounds that a deleted script left can be deleted. It raises
  `NotFoundError` (404, `no such MP3`) for a sound that is not there, for the
  second delete and also for a script that is not there, so a missing sound and a
  missing script cannot be told apart. The folder goes with the last sound.
- **Deleting all sounds.** `delete_all(name)` answered 200 when there was nothing
  to delete, also for a script that was never installed and for a name such as
  `Time`, so a typo is not noticed. The script stays installed.
- **A 200 does not prove that the sounds are gone.** With the folder of the
  sounds made read-only, `awtrix-linux` answered `delete_all` with 200 and left
  the sounds, and answered a delete of one sound with 404 while it stayed listed.
  A new sound and a replacement were answered with 507. Call `list` to see what is
  left.
- **Removing.** **`scripts.remove(name)` deletes the sounds as well, by
  default.** `apps.delete(name)` alone erases the source and the stored data of a
  script and keeps its sounds, which a script that is installed again under the
  name uses. `scripts.remove(name, sounds=False)` is `apps.delete(name)`. The
  call sends two requests in this order: the delete of the app, then the delete of
  all sounds. Nothing is looked at before, no 404 is caught and nothing is rolled
  back. If the second request fails, its error is raised as it is, the script
  is already gone and its sounds are left; the call can be repeated, as both
  requests answer 200 when there is nothing left to delete. `sounds` must be a
  `bool`, or `ValueError` is raised and nothing is sent.
- **The sounds stay when the app goes.** After `apps.delete`, the sounds are
  listed by `scripts.sounds.list` and by `audio.mp3.list` with `orphan` set to
  `True`, and a script that is installed again finds them. They stayed after a
  restart of the container as well.
- **Scripting switched off.** It made no difference: the list, an upload and a
  delete were answered as usual after a restart. A script with neither an app
  nor sounds is 404 in every state.
- **Other answers.** 400 (`BadRequestError`, `invalidName`) for a name that the
  clock refuses, which the library refuses first, and 400 `badRequest` for a body
  without a file. 401 with a login set. 403 in setup mode and 409 for a clock
  whose scripts run on a script host are upstream documentation and were not
  seen. A busy clock (503) is asked again with the same bytes.
- **Hardware tests.** The guard of the hardware tests refuses every request under
  the scripts, the sounds included, with every option, so no hardware test lists,
  stores or deletes a sound. A `remove` there can send the delete of the app, if
  its name has the prefix of the tests and writes are allowed, and is refused at
  the second request, so it is not used.

### Inputs that the library refuses

The library refuses the inputs below before it sends anything. A refused call
raises `ValueError`, unless the second column names another error. A model that
is built with a wrong value raises `pydantic.ValidationError`, which is a
subclass of `ValueError`. The third column says why: *awtrix-linux* means that
the firmware as a Linux program took the input without an error and did
something else with it, so the library does not pass it on, and *upstream* means
that the rule comes from the documentation of the firmware and was not observed.
*A choice of this library* means that no clock check is behind the rule.
The library converts no types, so a value of the wrong type is a refusal too. The
last column says where to read more.

| Input | Error | Why | More |
| --- | --- | --- | --- |
| **Names** | | | |
| An app name that is empty, longer than 32 characters, `active`, `next`, `previous` or `order`, or that has a character other than letters, digits, `_` and `-`. This holds for `push`, `push_many` and `delete`, and a name that is no `str` is refused too | `ValueError` | The name becomes a part of the request path, and the four words are routes of their own below the apps (upstream). | Pushed apps |
| An app name for `show` that is empty, longer than 32 characters, `active`, `next`, `previous` or `order`, or that has a character other than letters, digits, `_` and `-`. A name that is no `str` is refused too | `ValueError` | No app can have these names, and the four words are routes of their own below the apps (upstream). A name that no app has is sent, and the clock answers 404. | Showing an app |
| An app name for `set_enabled` that is empty, longer than 32 characters, `active`, `next`, `previous` or `order`, or that has a character other than letters, digits, `_` and `-`. A name that is no `str` is refused too | `ValueError` | The name becomes a part of the request path. awtrix-linux answered 400 for an empty name, one of 33 characters, one with a space and the four words; other characters were not tried on this route. A name that no app has is sent. | Order and switching apps |
| A name in `disabled` or `order` of `set_order` that is empty, longer than 32 characters, `active`, `next`, `previous` or `order`, or that has a character other than letters, digits, `_` and `-` | `ValueError` | awtrix-linux took these names and kept each as an entry of an app that is not there, so a typo would stay in the list. | Order and switching apps |
| An app name for `builtin_config` or `update_builtin_config` that is empty, longer than 32 characters, `active`, `next`, `previous` or `order`, or that has a character other than letters, digits, `_` and `-`. A name that is no `str` is refused too | `ValueError` | The name becomes a part of the request path. awtrix-linux answered 400 for `order`, `active`, `next`, `.`, a name of 33 characters and a name with an encoded space or slash. | Settings of the built-in apps |
| A notification name that is empty, `active`, `.` or `..`, or that holds a slash or a line break. This holds for `Notification` and for `dismiss` | `ValueError` | An empty name is no route, and `active` stands for the notification that is shown. On awtrix-linux, a name with a line break could not be dismissed by name, and the other three would make the path unclear. | Notifications |
| A `push_many` name that has more than 32 characters once the index of the last app is added | `ValueError` | The clock adds the index. awtrix-linux took such a name, but refused to delete an app by a name of more than 32 characters. | Pushed apps |
| **Combinations** | | | |
| `text_blink_ms` together with `text_fade_ms` | `ValueError` | The fade beats the blinking (upstream), so one of them would do nothing. | `docs/payload.md` |
| `text_color` other than `"palette"` together with a non-empty list of `TextFragment` | `ValueError` | awtrix-linux ignored the color. | `docs/payload.md` |
| `background_color` together with an `effect` that is not empty | `ValueError` | awtrix-linux drew the effect and no background. | `docs/payload.md` |
| `color` together with `kelvin` in `set_moodlight` | `ValueError` | awtrix-linux ignored the color. | Mood light |
| A `Sound.station` as the `sound` of a notification, alone or in a list | `ValueError` | awtrix-linux answered both with 422. | Notifications |
| Colors and `PaletteStop` in one palette, and a `dict` in place of a stop | `ValueError` | A choice of this library: a palette is a list of colors or a list of stops. | Display, `docs/payload.md` |
| **Layouts** | | | |
| A `layout` together with any field of a payload but `duration_ms`, `repeat`, the `lifetime_ms` and `lifetime_expiry` of a `PushedApp` and the `name`, `hold`, `stack`, `wakeup` and `sound` of a `Notification` | `ValueError` | awtrix-linux answered every other field with 422, "not allowed with layout". | `docs/payload.md` |
| A `LayoutRegion` with none or more than one of `text`, `icon`, `chart`, `progress` and `draw` | `ValueError` | awtrix-linux answered both with 422. | `docs/payload.md` |
| A `LayoutRegion` with an empty list of fragments, an empty drawing or an empty `id` | `ValueError` | awtrix-linux answered each with 422. The count of bytes of an `id` is left to the clock. | `docs/payload.md` |
| `text_case`, `text_blink_ms`, `text_fade_ms`, `scroll` or `repeat` in a `LayoutRegion` that holds no text | `ValueError` | awtrix-linux answered them with 422. | `docs/payload.md` |
| `font` on an icon, a chart or a progress bar, or `track_color` on a region that is no progress bar | `ValueError` | awtrix-linux answered both with 422. | `docs/payload.md` |
| A `palette`, `palette_blend`, `palette_span`, `palette_speed` or a `color` of `"palette"` on an icon or a drawing, and a blend, span or speed of a palette without a `palette` on the same region or layout | `ValueError` | awtrix-linux answered each with 422. | `docs/payload.md` |
| `effect_speed` without an `effect`, and a `background_color` with an `effect` in a `Layout` | `ValueError` | awtrix-linux answered both with 422. | `docs/payload.md` |
| `align` or `valign` on a chart, a progress bar or a drawing, `color` on an icon, and `text_blink_ms` together with `text_fade_ms` in a region | `ValueError` | awtrix-linux took them and the screen did not change: the picture was the same with every alignment and every color, and the brightness faded without the steps of a blink. By the upstream description the fade wins. | `docs/payload.md` |
| A `Layout` with no region, with more than 16 regions or with two regions of one `id` | `ValueError` | awtrix-linux answered each with 422. | `docs/payload.md` |
| A `LayoutChart` with no value, more than 128, a number beyond 1000000000 or below -1000000000, only one of `min` and `max`, or a `min` that is not below `max` | `ValueError` | awtrix-linux answered each with 422. | `docs/payload.md` |
| A `LayoutBox` with a position below 0, a size below 1, or a number above 32767 | `ValueError` | awtrix-linux answered each with 422. Whether a box lies inside the display is left to the clock. | `docs/payload.md` |
| `progress` of a region outside 0 to 100, `palette_span` above 65535, and `text_blink_ms`, `text_fade_ms` and `repeat` of a region outside 0 to 1000000 | `ValueError` | awtrix-linux answered each with 422. | `docs/payload.md` |
| `scroll=None` in a `LayoutRegion` | `ValueError` | A choice of this library: awtrix-linux took null, so the field is left out to take the setting of the layout. | `docs/payload.md` |
| **Ranges** | | | |
| `text_blink_ms`, `text_fade_ms` and `repeat` outside 0 to 2147483647, and `speed`, `gap` and `hold_ms` of a `Scroll` above 2147483647 | `ValueError` | awtrix-linux wrapped a larger number around: 4294967298 acted as 2. A negative period turned the effect off, and a negative repeat gave varying times. | `docs/payload.md` |
| `duration_ms` and `lifetime_ms` below 0 | `ValueError` | awtrix-linux used the usual duration for a negative one and kept the app for good. | `docs/payload.md`, Pushed apps |
| A `duration_ms` or `lifetime_ms` above 2147483647 ms for a clock of the platform `esp32`, `esp32s3` or `tc002` | `UnsupportedFeatureError` | From the upstream firmware source, not tried on a clock: the ESP32 and TC002 builds keep both in 32 bits, so a larger value is cut to 32 bits, and a lifetime can turn negative (the app is kept for good), a duration negative (the usual duration applies), or either small (it ends early). awtrix-linux took values up to 2**63-1, and `linux` and a platform that is not known get them; a 32-bit `linux` host is not protected. | `docs/payload.md`, Pushed apps |
| `progress` above 100 or below -2147483648 | `ValueError` | awtrix-linux drew a value above 100 as 100 and wrapped a number beyond 32 bits around. | `docs/payload.md` |
| `bar_chart` and `line_chart` with more than 16 values, or a value beyond 32 bits | `ValueError` | awtrix-linux dropped the values after the 16th and wrapped a larger one around. | `docs/payload.md` |
| An offset, a position, a size or a radius beyond 32 bits (-2147483648 to 2147483647), and a bitmap with a `w` or `h` below 1 | `ValueError` | awtrix-linux wrapped a larger number around, and a bitmap without a size drew nothing. | `docs/payload.md` |
| `effect_speed` and the `speed` of `set_overlay` outside 0.1 to 10 | `ValueError` | The clock took 0 and below as 0.1, and above 10 as 10 (upstream). | Display, `docs/payload.md` |
| `palette_speed` outside 0 to 10 and `palette_span` below 0 or above 65535 | `ValueError` | awtrix-linux took a negative speed and a negative span as 0, 10 is the top of the documented range (upstream), and the firmware clamps a larger span to 65535 (upstream source). | `docs/payload.md` |
| An indicator other than 1, 2 and 3, and a `blink_ms` or `fade_ms` of an indicator outside 0 to 65535 | `ValueError` | awtrix-linux stored a time outside the range as 0. | Indicators |
| A `duration` of `device.sleep` that is 0, negative or a `timedelta` below one millisecond | `ValueError` | The clock answers 422 for a duration that is not an integer above 0 (upstream), which awtrix-linux did for 0 and -1. | Restarting the clock |
| A `duration` of `device.sleep` above 2147483647 ms | `ValueError` | A choice of this library: the limit of the firmware is not known, and awtrix-linux took 2**31, 2**32 + 1000, 2**63 and 2**64 and restarted. | Restarting the clock |
| A `duration` of `device.sleep` that is a `bool`, a `float`, text, `None` or a `timedelta` that is not whole milliseconds | `ValueError` | A choice of this library: no types are converted. awtrix-linux answered 422 for `true`, 1000.0, text and null sent as JSON. | Restarting the clock |
| A `kelvin` outside 1000 to 40000 and a `brightness` outside 0 to 255 of the mood light | `ValueError` | awtrix-linux used other numbers: 256 acted as 0. | Mood light |
| A color with a channel outside 0 to 255, a packed number above 16777215, a hex string that is not `#RRGGBB` or `#RGB`, a saturation or value of `Hsv` outside 0 to 100, and a hue beyond 32 bits | `ValueError` | awtrix-linux refused some of these and changed others to another color. | Colors |
| A list of sounds with no entry or with more than four | `ValueError` | awtrix-linux answered 422. | Notifications |
| **Empty content** | | | |
| `notifications.send` of a `Notification` that holds nothing to show or play, also one with only a negative `progress` | `ValueError` | awtrix-linux took it and showed a blank screen; a negative `progress` alone drew no bar. | Notifications |
| `apps.push` of a `PushedApp` that holds nothing to show, also one with only a negative `progress` | `ValueError` | awtrix-linux took it and made a blank app of it; a negative `progress` alone drew no bar. | Pushed apps |
| `apps.push_many` with an empty list, or with anything but a list of `PushedApp` | `ValueError` | A choice of this library: there is nothing to push, and a text or a single app is no list. | Pushed apps |
| `DrawPixels` without a point, and a `DrawBitmap` whose data is not `w * h * 3` bytes or `w * h` colors | `ValueError` | awtrix-linux refused the first, and left pixels unlit or dropped data for the second, without an error. | `docs/payload.md` |
| **Types** | | | |
| A `fast` of `show` that is no `bool`, such as `1`, `0`, `"true"` or `None` | `ValueError` | awtrix-linux took only `true` as fast and read every other value as false, without an error, so `1` would have been slow. | Showing an app |
| A `disabled` or `order` of `set_order` that is no `list` or `tuple`, such as a `str`, `bytes`, a `set`, a `dict` or a generator, and `None` as `disabled` | `ValueError` | A choice of this library: a text would be read as a list of letters, and a set or a generator has no order that can be told. awtrix-linux answered 400 for `null`, a text and an object. | Order and switching apps |
| An element of `disabled` or `order` that is no `str` | `ValueError` | awtrix-linux answered 400 for a number, `null`, a list, an object and a bool, and nothing was changed. | Order and switching apps |
| An `enabled` of `set_enabled` that is no `bool`, such as `1`, `0`, `"true"` or `None` | `ValueError` | awtrix-linux answered 422 for each of them, so the clock would have refused a mistake that the library finds first. | Order and switching apps |
| A value of another type than the field takes: `None` for a field that cannot be `None`, a `float` or a `bool` for an `int`, a `str` for a `bool`, a field that does not exist | `ValueError` | awtrix-linux cut, converted or ignored such a value without an error. | `docs/payload.md` |
| A `duration_ms` or `lifetime_ms` that is a `float`, or a `timedelta` that is not whole milliseconds | `ValueError` | awtrix-linux cut a fraction to a whole number: 1.5 acted as 1. | `docs/payload.md`, Pushed apps |
| An argument that is no `PushedApp`, no `Notification` or no `str` name where the method needs one | `ValueError` | A choice of this library: nothing is converted, and nothing is sent. | Pushed apps, Notifications |
| `"palette"` as a draw color, as the `background_color` or as the `progress_track_color` | `ValueError` | awtrix-linux refused it. | `docs/payload.md` |
| `icon_data_url` of an image that is no GIF or JPEG, such as a PNG, or of more than 2 MiB | `ValueError` | The clock supports GIF and JPEG only (upstream). The size only keeps a huge file out of memory. | `docs/payload.md` |
| `icon_data_url` of a `str`, and anything but a command in a `Drawing` | `TypeError` | A choice of this library: a `str` could be a path, an icon ID or base64, so it is not guessed. | `docs/payload.md` |
| A word that a field does not take, such as a `lifetime_expiry` other than `"remove"` and `"mark"` | `ValueError` | awtrix-linux answered 422. | Pushed apps |
| A host, port, user name, password, timeout or `max_retries` of a client that is invalid, or of the wrong type | `ValueError`, `TypeError` | A choice of this library: the arguments of a client are checked when it is made, and nothing is converted. | Usage |
| **Settings of the built-in apps** | | | |
| `changes` of `update_builtin_config` that is no mapping, is empty or holds an empty mapping, has a key that is no non-empty `str` or has an empty part, or holds the same setting twice | `ValueError` | A choice of this library: nothing would be changed, and a repeated or contradicting key has no meaning. awtrix-linux took `{}` as a change of nothing. | Settings of the built-in apps |
| A value in `changes` of `update_builtin_config` that is a `float`, a list of numbers, or of a type that has no JSON form here, such as `bytes` or a `set` | `ValueError` | awtrix-linux answered 422 for a float for every kind of setting that was tried, and read a list of numbers as a color, which `Color` and `Hsv` say as well (a choice of this library). | Settings of the built-in apps |
| A whole number in `changes` of `update_builtin_config` below 0 or above 16777215 | `ValueError` | awtrix-linux changed such a number for a color to another color without an error (16777216 became 0 and -1 became 0), and answered 422 for a select. The type of a setting is not known before the call, so the limit holds for every setting. | Settings of the built-in apps |
| **Changing the settings of the clock** | | | |
| An `update` of `settings.update` that is no `SettingsUpdate`, such as `None`, a `dict` or a `Settings`, and one that sets nothing | `ValueError` | A choice of this library: awtrix-linux took `{}` and a body that is no object as a change of nothing, so it is more likely a mistake. | Settings of the clock |
| A `scroll` or a weekday bar of an update that is an object that sets nothing, such as `Scroll()` or `WeekdayBarUpdate()` | `ValueError` | A choice of this library: awtrix-linux took `{}` for them as a change of nothing. | Settings of the clock |
| A word outside the literal types of `SettingsUpdate`, or a word in another case, such as `"BLINK"` | `ValidationError` | Upstream lists the words. awtrix-linux took any case for them, except for the words of `scroll`, so refusing another case is a choice of this library. | Settings of the clock |
| An `app_duration_ms` above 9223372036854775807 and a `gamma` of 3.4028235677973366e38 or more | `ValidationError` | awtrix-linux took them without an error and read back 9223372036854775807 and `null`. Upstream gives no upper limit. | Settings of the clock |
| `Settings.to_update` of settings that hold `null` for a field that cannot be sent as `null`, or a value that `SettingsUpdate` refuses | `ValueError`, `ValidationError` | A choice of this library: such a value could not be sent back as it was read. | Settings of the clock |
| `settings.reset()` without `confirm=True`, also with `confirm=False`, `1`, `"yes"` or `None` | `ConfirmationRequiredError` | A choice of this library: the call restarts the clock, so it is not sent without the explicit confirmation. | Resetting the settings |
| `maintenance.factory_reset()` without `confirm=True`, also with `confirm=False`, `1`, `"yes"` or `None` | `ConfirmationRequiredError` | A choice of this library: the call cannot be undone and is described upstream as erasing the settings, the Wi-Fi details and all files of the clock, so it is not sent without the explicit confirmation. | Factory reset |
| `maintenance.restore()` without `confirm=True`, also with `confirm=False`, `1`, `"yes"` or `None` | `ConfirmationRequiredError` | A choice of this library: a restore overwrites the settings, the system configuration and the files of the clock entry by entry and cannot be undone, so nothing is sent, and no file is read, without the explicit confirmation. | Restoring a backup |
| A `maintenance.restore` of a `backup` that is neither a path nor `bytes`, `bytearray` or `memoryview`, and of a path whose file name is empty or holds a control character, a quote or a backslash | `ValueError` | A choice of this library: a `str` is never read as content, and the name is checked before a file is read. | Restoring a backup |
| `maintenance.update_firmware()` without `confirm=True`, also with `confirm=False`, `1`, `"yes"` or `None` | `ConfirmationRequiredError` | A choice of this library: installing a firmware replaces what runs on the clock and cannot be undone, and one that does not run can leave the clock out of reach, so nothing is sent, not even a read of the state, and no file is read, without the explicit confirmation. | Firmware upload |
| A `maintenance.update_firmware` of an `image` that is neither a path nor `bytes`, `bytearray` or `memoryview`, of a `filename` or a path whose file name is empty or holds a control character, a quote or a backslash, and of a name that is not the `updateImage` that the clock reports | `ValueError` | A choice of this library: a `str` is never read as content, the name is checked before a file is read, and upstream names the one file that each platform takes. awtrix-linux names none and answered 501 for any name (nothing was taken), so the check is left out there. | Firmware upload |
| A `timeout` or `interval` of `maintenance.update_firmware` that is a `bool` or no number (`TypeError`), or is 0, negative, `nan`, `inf` or more than the limit of the socket module | `TypeError`, `ValueError` | A choice of this library: such a value cannot be waited for. | Firmware upload |
| An `image` of `maintenance.update_firmware` of more than 8 MiB for a clock whose platform is `tc002` | `PayloadTooLargeError` | By the upstream description, 8 MiB is the limit of the image of a TC002, which answers 413 above it. Only the length of the image is checked, before it is sent, and no limit is checked for another platform. | Firmware upload |
| An `ssid` of `system.configure_wifi` that is no `str`, is empty, or has more than 32 bytes in UTF-8 | `ValueError` | The length is the limit of 32 bytes of IEEE 802.11 for the name of a network, which this library applies as a choice of its own: awtrix-linux stored names of 33 and 64 bytes as they were sent. awtrix-linux answered 422 for an empty name, and upstream says the same. | Setting up a new clock |
| A `password` of `system.configure_wifi` that is empty, is the text of the mask of a secret, or is no `str`, `SecretStr` or `None` | `ValueError` | A choice of this library: awtrix-linux ignored an empty `wifiPass` and kept the stored password, as upstream says, so an empty text would only look like a cleared password. `None` leaves the field out, and the stored password stays. | Setting up a new clock |
| A `hostname` of `system.configure_wifi` that is empty, is no `str`, is longer than 32 characters, has a character other than `A-Z`, `a-z`, `0-9` and `-`, or has a hyphen at either end, such as `kitchen.local` | `ValueError` | A choice of this library: awtrix-linux stored every text that it was sent as it was, capitals, dots and spaces included, and upstream says that the clock does not check it. One DNS label is what a name for mDNS needs. | Setting up a new clock |
| A `reboot` of `system.configure_wifi` that is no `bool`, such as `1`, `"yes"` or `None` | `ValueError` | A choice of this library: the restart changes what answers on the address, so a value that only looks true is not taken. | Setting up a new clock |
| Values of `system.configure_wifi` of which the `PUT` body would have more than 1024 bytes | `ValueError` | By the upstream description, a clock in setup mode takes at most 1024 bytes. awtrix-linux has no setup mode and took a body of 2050 bytes. | Setting up a new clock |
| **Finding a clock** | | | |
| A `timeout` of `discover()` or `discover_async()` that is no number, is not finite, is 0 or less, or is above 60 seconds, such as a `bool` | `ValueError` | A choice of this library: the call always waits the whole time, so a value that never ends or is above a minute is refused. | Finding a clock |
| A `broadcast` of `discover()` or `discover_async()` that is no IPv4 address as text, such as a hostname or an IPv6 address | `ValueError` | A choice of this library: the discovery uses IPv4 only, and a name would be looked up by the system before the datagram went out. | Finding a clock |
| A `request_port` or `reply_port` of `discover()` or `discover_async()` that is no integer from 1 to 65535, such as a `bool`, or the same number for both | `ValueError` | A choice of this library: both are ports of UDP, and the reply port is bound, so it cannot be the one that the request goes to. | Finding a clock |
| A `timeout` of `discover_mdns()` or `discover_mdns_async()` that is no number, is not finite, is 0 or less, or is above 60 seconds, such as a `bool` | `ValueError` | A choice of this library: the call always waits the whole time, so a value that never ends or is above a minute is refused, before any zeroconf object is created. | Finding a clock by mDNS |
| `discover_mdns()` called in a thread that already runs an event loop | `DiscoveryError` | A choice of this library: the blocking form needs an event loop of its own, so async code calls `discover_mdns_async()`. | Finding a clock by mDNS |
| `discover_mdns()` or `discover_mdns_async()` without the package `zeroconf` | `ImportError` | A choice of this library: the package is optional, the error names `pip install "awtrixng[mdns]"`, and no zeroconf object is created before it is raised. | Finding a clock by mDNS |
| **Radio stations** | | | |
| `stations` of `audio.stations.replace` that is no `list` or `tuple`, such as a `str`, `bytes`, a mapping, a `set`, a generator or `None` | `ValueError` | A choice of this library: a text would be read as a list of letters, and a set or a generator has no order that can be told. | Audio state and radio stations |
| An entry of `stations` that is no `RadioStation`, and a name or URL that is no `str`, `None` included | `ValueError` | awtrix-linux answered 422 for a missing, `null` or non-text name or URL, and for an entry that is no object. | Audio state and radio stations |
| A name or URL of a station with a control character (below U+0020) or a lone surrogate | `ValueError` | awtrix-linux took a tab, a newline and a NUL in a name and a URL (and an ESC in a name) and then answered the list with the character unescaped, which is no JSON; the other characters below U+0020 are refused as a precaution, and a lone surrogate cannot be written as JSON (a choice of this library). | Audio state and radio stations |
| **Playing and stopping sounds** | | | |
| A `sound` of `audio.play` that is `None` or an empty text | `ValueError` | awtrix-linux answered 422 for `null` and for an empty text, and a play of nothing is a mistake. | Play and stop |
| A `sound` of `audio.play` that is no sound: an empty list or tuple, more than four entries, a list in a list, an entry that is no `str` or `Sound`, a `Sound.station` in a list, a number, a `bool`, `bytes` or a mapping | `ValueError` | awtrix-linux answered 422 for an empty list and for five entries, and, as seen earlier (Sounds in `docs/platforms.md`), for a list in a list, a number as an entry and a station in a list. The other inputs are a choice of this library: nothing is converted. | Play and stop |
| A `group` of `audio.stop` other than `"alert"`, `"app"`, `"radio"` and `None`, such as `"ALERT"`, an empty text, a `bool` or a number | `ValueError` | awtrix-linux answered 422 for `"x"`, `"ALERT"`, an empty text, `true` and `1`, so the clock would have refused a mistake that the library finds first. | Play and stop |
| A `source` of `audio.play_clip` that is empty (empty `bytes`, `bytearray` or `memoryview`, or an empty file), or is neither a path nor `bytes`, `bytearray` or `memoryview`, `None` and a number included | `ValueError` | A choice of this library: a clip of nothing is a mistake, awtrix-linux answered 422 "body required" for an empty body, and a `str` is never read as content. | Audio clips |
| An `audio.play_clip` of more than 2 MiB (2097152 bytes) | `PayloadTooLargeError` | A choice of this library, as the clip is held in memory. awtrix-linux answered 503 for a body of exactly 2 MiB and of 2 MiB and a byte, and 413 for 9 MiB. | Audio clips |
| **Melodies** | | | |
| A `name` of `audio.melodies.save` and `audio.melodies.delete` that is empty, longer than 24 characters, or has a character other than `A-Z`, `a-z`, `0-9`, `_` and `-` (a trailing line break included), and a name that is no `str` | `ValueError` | The name becomes a part of the request path. awtrix-linux answered 422 for a name of 25 characters, an empty one, one with a space, a dot, an encoded slash or a non-ASCII letter, and answered a delete of such a name with 404. | Melodies |
| An `rtttl` of `audio.melodies.save` that is no `str`, and one with a lone surrogate | `ValueError` | awtrix-linux answered 422 for a missing, `null`, number or list text. A lone surrogate cannot be written as UTF-8 (a choice of this library). | Melodies |
| **MP3 files** | | | |
| A `name` of `audio.mp3.upload`, `audio.mp3.rename` and `audio.mp3.delete` that is empty, longer than 32 characters, ends with `.mp3` or has a character other than `A-Z`, `a-z`, `0-9`, `_` and `-` (a trailing line break included), and a name that is no `str` | `ValueError` | The name becomes a part of the file name or of the path. awtrix-linux answered 400 `invalidName` for a name of 33 characters, one with a space, a dot or a non-ASCII letter, and one with a second `.mp3`. | MP3 files |
| An `audio.mp3.upload` of bytes without a `name`, of a path whose stem is no valid name, and of a `source` that is neither a path nor `bytes`, `bytearray` or `memoryview` | `ValueError` | A choice of this library: the name of the file is the name that it is played by, and a `str` is never read as content. | MP3 files |
| **Files** | | | |
| A `directory` of `files.list` that is no `str`, holds a control character, a backslash or a `..` segment, or cannot be written as UTF-8 | `ValueError` | The folder becomes a query value. awtrix-linux answered 400 `invalidPath` for `..`, a backslash and a control character. Any other folder is left to the clock: awtrix-linux and the upstream documentation list any folder, though a colon or `..` in a folder name gave 400. | Files |
| A `directory` of `files.upload` that is not exactly `/ICONS`, `/MELODIES`, `/PALETTES` or `/MP3` | `ValueError` | A choice of this library: awtrix-linux took a nested folder and made it, and refused a folder in another case with 400 `invalidPath`. | Files |
| A `filename` of `files.upload`, and the name in the `path` of `files.delete`, that is empty, `.` or `..`, holds a slash, a backslash, a quote, a control character or two dots in a row, or is no `str`, and a name in `/MP3` that does not match `[A-Za-z0-9_-]{1,32}.mp3` | `ValueError` | A name with a slash makes a folder or is a full path for the clock, and awtrix-linux took a quote only as `%22`; these are a choice of this library. It answered 400 `invalidPath` for two dots, and 400 `invalidName` for a name in `/MP3` of 33 characters, with `.MP3`, with a space or without the ending. | Files |
| A `files.upload` of bytes without a `filename`, of a path whose name is not valid, and of a `source` that is neither a path nor `bytes`, `bytearray` or `memoryview` | `ValueError` | A choice of this library: a `str` is never read as content, and the name is checked before a file is read. | Files |
| A `path` of `files.delete` that is not `/FOLDER/name` with one of the four folders | `ValueError` | A choice of this library: awtrix-linux answered 400 `invalidPath` for a folder outside of the four and for `..`, and deleted a name written with a double slash between the folder and the name (`//ICONS/x` gave 400). | Files |
| A `path` of `files.download` that is no `str`, is none of `/apploop.json` and `/radio.json`, and does not start with `/ICONS/`, `/MELODIES/`, `/PALETTES/`, `/MP3/` or `/SCRIPTS/` in capitals followed by a name, has more than 8 segments, an empty segment, a `.` or `..` segment or two dots in a row, or holds a control character or a backslash | `ValueError` | A choice of this library, so that a path names one file: awtrix-linux served the same file for a double slash, a `.` segment and an encoded slash or letter, answered `..`, a folder in another case and a folder name without its slash with 404 `unknown route`, and a line break with 404 and no body. | Files |
| **Icons** | | | |
| A value of `icons.rename`, `icons.set_origin` or `icons.delete_origin` that is no `str`, `None` included, or holds a lone surrogate | `ValueError` | A choice of this library: the value becomes a part of the body or of the query, and a lone surrogate cannot be written as UTF-8. The form of a name, a hub, a slug and a checksum is left to the clock, which answered 400 for what did not fit in awtrix-linux. | Icons |
| An `icons.set_origin` whose encoded body is larger than 1024 bytes | `PayloadTooLargeError` | awtrix-linux took a body of 1024 bytes and answered 413 for 1025, so the library does not send it. | Icons |
| **Waiting for the clock** | | | |
| A `timeout`, `interval` or `wait_for_offline` of `device.wait_until_online` that is a `bool` or no number (`TypeError`), a `timeout` or `interval` that is 0, negative, `nan`, `inf` or more than the limit of the socket module, and a `wait_for_offline` that is negative, `nan`, `inf` or not less than `timeout` | `TypeError`, `ValueError` | A choice of this library: such a value cannot be waited for, and a `wait_for_offline` that is not less than `timeout` would leave no time for the second phase. | Waiting until the clock is online |
| **Log** | | | |
| An `after` of `device.logs` that is a `bool`, a `float`, text, `None` or no `int` otherwise, that is negative, or that is above 4294967295 | `ValueError` | A choice of this library: by the upstream description the clock reads `after` as an unsigned 32 bit integer, takes a negative number for a huge one and text that is no number for 0, and awtrix-linux did the same, so a value like that would not mean what it says. | Log |
| An `interval` or `reconnect_timeout` of `device.follow_logs` that is a `bool` or no number (`TypeError`), or that is 0, negative, `nan`, `inf` or more than the limit of the socket module (`ValueError`); `None` is taken for `reconnect_timeout` | `TypeError`, `ValueError` | A choice of this library: such a value cannot be waited for, and the call refuses it before anything is sent. | Log |
| A `history` of `device.follow_logs` that is no `bool` | `TypeError` | A choice of this library: a number or text would be taken for `True` by accident. | Log |
| **Scripts** | | | |
| A script name that is empty, longer than 32 characters, `active`, `next`, `previous` or `order`, or that has a character other than letters, digits, `_` and `-`. This holds for `source`, `install`, `update`, `config`, `update_config`, `data`, `update_data`, `sounds.list`, `sounds.upload`, `sounds.delete`, `sounds.delete_all` and `remove`, and a name that is no `str` is refused too | `ValueError` | The name becomes a part of the request path, and the four words are routes of their own below the apps (upstream). | Scripts |
| A `source` of `scripts.install` or `scripts.update`, and an `expected_source` of `scripts.update`, that is no `str` (`None` is taken for `expected_source`) or holds a lone surrogate | `ValueError` | A choice of this library: nothing is converted, and a lone surrogate cannot be written as UTF-8. | Scripts |
| The `changes` of `scripts.update_config` and `scripts.update_data` that are no mapping or are empty | `ValueError` | awtrix-linux restarted the script for an empty object and changed nothing. That a mapping is needed is a choice of this library. | Settings of a script, Data of a script and shared values |
| A key in the `changes` of `scripts.update_config` that is no `str` or does not match `[A-Za-z_][A-Za-z0-9_]{0,23}`, and a value there that is `None`, a list, a mapping, `bytes`, a `set`, a `tuple`, a `nan`, an infinity, a text with a lone surrogate or a whole number of more than 4300 digits | `ValueError` | A choice of this library: the settings of a script are plain values, a key has the form of a setting, and nothing is converted. Which keys and types a script has is left to the clock. | Settings of a script |
| A key in the `changes` of `scripts.update_data` that is empty, and a key at the top or inside a value that is no `str` or holds a lone surrogate | `ValueError` | A choice of this library: awtrix-linux took an empty key, but it cannot be told from no key, and a lone surrogate cannot be written as UTF-8. An empty key inside a value is taken. | Data of a script and shared values |
| A NUL in a text or in a key of the `changes` of `scripts.update_data` | `ValueError` | awtrix-linux dropped all the data of the script and answered 200. | Data of a script and shared values |
| A whole number in the `changes` of `scripts.update_data` outside -2**63 to 2**63 - 1 | `ValueError` | awtrix-linux wrapped a larger number around and stored another one. | Data of a script and shared values |
| A `float` in the `changes` of `scripts.update_data` of more than 3.4028234663852886e38 (also negative), and a `nan` or an infinity | `ValueError` | awtrix-linux kept 3.4028235e38 but not 3.45e38: the key was left out, and one that was stored was removed. `nan` and the infinities cannot be written as JSON (a choice of this library). | Data of a script and shared values |
| A value in the `changes` of `scripts.update_data` that is nested more than 14 levels, or holds itself | `ValueError` | awtrix-linux refused 15 levels of mappings and 16 of lists as invalid JSON. It was not checked on an ESP32. | Data of a script and shared values |
| `changes` of `scripts.update_data` that hold more than 5000000 values, counted with every copy of a value that is used twice | `ValueError` | A choice of this library: it keeps the check short. | Data of a script and shared values |
| A `Color`, an `Hsv`, `bytes`, a `set`, a `tuple` or another type that is no JSON value in the `changes` of `scripts.update_data` | `ValueError` | A choice of this library: nothing is converted, and a `tuple` is not read as a list. | Data of a script and shared values |
| A `sound` of `scripts.sounds.upload` and `scripts.sounds.delete` that is empty, longer than 32 characters, ends with `.mp3` or has a character other than `A-Z`, `a-z`, `0-9`, `_` and `-`, and a `sound` that is no `str` (`None` is taken for an upload from a path) | `ValueError` | The name becomes a part of the file name or of the path. awtrix-linux answered 400 `invalidName` for a name of 33 characters, with a space, a dot, a non-ASCII letter, or `.MP3` or a second `.mp3`. | Sounds of a script |
| A `scripts.sounds.upload` of bytes without a `sound`, of a path whose stem is no valid name, and of a `source` that is neither a path nor `bytes`, `bytearray` or `memoryview` | `ValueError` | A choice of this library: the name of the file is the name that the script plays it by, and a `str` is never read as content. | Sounds of a script |
| A `sounds` of `scripts.remove` that is no `bool` | `ValueError` | A choice of this library: the call deletes the sounds by default, so a value such as `0` or `"no"` must not be read as a decision. | Sounds of a script |
| A body of `scripts.update_data` or `scripts.update_config` of more than 2 MiB for a platform other than `linux`, or of more than 8192 bytes for the platforms `esp32` and `esp32s3` | `PayloadTooLargeError` | These sizes are the upstream ones, see Connections. awtrix-linux took a body of 8 MiB (8388608 bytes) and answered 413 for 8388609, so a body above 2 MiB is sent to it. | Connections, Data of a script and shared values |
| **Script host** | | | |
| An `include_secrets` of `script_host.status` that is no `bool`, such as `1`, `"yes"` or `None` | `ValueError` | A choice of this library: awtrix-linux took every value of `secrets` as a yes, so a value that only looks false must not be sent. | Script host |
| An `act` of `script_host.act` that is no `str` (`TypeError`) or is empty, a `key` that is empty or has a character other than visible ASCII, and a field that is called `act` or `key` or holds a value that cannot be written as JSON (`ValueError`); a `key` that is neither a `str` nor a `SecretStr` (`TypeError`) | `TypeError`, `ValueError` | A choice of this library: the key becomes the value of a header, so a space, a line break or a letter beyond ASCII must not reach it, and no message shows the key. | Script host |
| **Gamepad** | | | |
| A `slot` of `gamepad.forget` that is no `int`, such as `True`, `1.0` or `"1"`, or that is not 1 or 2 | `ValueError` | A choice of this library: the clock has two slots, and a `bool` or a text must not be read as a number in the path. | Gamepad |
| A `name` of `gamepad.start_remote` that is no `str` and not `None`, that is longer than 32 characters, or that holds a lone surrogate | `ValueError` | awtrix-linux answered 400 `invalidName` for 33 characters, counted as code points, and for a name that was no text; a lone surrogate has no UTF-8 form. | Gamepad |
| A `player` of `gamepad.start_remote` that is no `int` and not `None`, such as `True`, `1.0` or `"1"`, or that is not 1 or 2 | `ValueError` | awtrix-linux answered 400 `invalidPlayer` for 0, 3, `"1"`, `1.0` and `true`; a `bool` or a text must not be read as a number. | Gamepad |
| A `session` of `gamepad.stop_remote` that is no `int`, such as `True`, `1.0` or `"7"`, or that is not between 1 and 4294967295 | `ValueError` | A choice of this library: the session is a number of at most 32 bits that starts at 1, and a `bool` or a text must not be read as a number in the path. awtrix-linux answered 404 for 0 and for 4294967296. | Gamepad |
| A `buttons`, `dpad`, `lx`, `ly`, `rx`, `ry`, `lt` or `rt` of `GamepadControls` that is no `int` (`True` and `1.0` included), a `buttons` that is a text, names no button or sets a bit that is no button, a `dpad` that is not between -1 and 7, and a stick or trigger that is not between 0 and 255 | `ValueError` | A choice of this library: the datagram has fixed fields, and a clock reads a D-pad outside of 0 to 7 as released, so a value that would be changed on its way is refused. Names are matched in ASCII only. | Gamepad |
| A `token`, `sequence` or `controls` of `encode_controls` that is of another type, a `token` that is not 32 hexadecimal digits or 16 bytes, and a `sequence` that is not between 0 and 4294967295 | `ValueError` | A choice of this library: the datagram is 32 bytes with a token of 16 bytes and a sequence of 32 bits. The message never shows the token. | Gamepad |
| A `host` of `GamepadSender` and `AsyncGamepadSender` that is no `str` or is empty | `ValueError` | A choice of this library: the host is resolved once and names where the datagrams go, so nothing is converted. A host that cannot be resolved, has no IPv4 address or is a multicast, broadcast or unspecified address raises `GamepadSendError` instead. | Gamepad |
| A `port` of `gamepad.remote`, `GamepadSender` and `AsyncGamepadSender` that is no `int`, such as `True`, `1.0` or `"4214"`, or that is not between 1 and 65535 | `ValueError` | A choice of this library: the port of a UDP socket is a number of 16 bits, and a `bool` or a text must not be read as one. | Gamepad |
| A `keepalive` of `gamepad.remote`, `GamepadSender` and `AsyncGamepadSender` that is no `bool`, such as `1`, `"yes"` or `None` | `ValueError` | A choice of this library: the keepalive keeps sending the last controls, so a value that only looks like a yes must not start it. | Gamepad |
| An `interval` of `gamepad.remote`, `GamepadSender` and `AsyncGamepadSender` that is no number (`True` included), is `nan`, or is not between 0.005 and 0.1 seconds | `ValueError` | A choice of this library: by the upstream description a clock ends a session a second after the last datagram, and a shorter interval than 5 ms only floods the clock. | Gamepad |
| **MQTT TLS** | | | |
| A `pem` of `mqtt_tls.set_ca` that is no `str`, or holds a lone surrogate | `ValueError` | A choice of this library: only text is sent as the certificate, and a lone surrogate has no UTF-8 form. | MQTT TLS |
| A `pem` of `mqtt_tls.set_ca` that is empty or only white space | `ValueError` | awtrix-linux answered 422 `expected a PEM string` for an empty text and 422 `invalid certificate` for white space. | MQTT TLS |
| A `pem` of `mqtt_tls.set_ca` of more than 65536 bytes in UTF-8 | `ValueError` | awtrix-linux took 65536 bytes and answered 422 `at most 65536 bytes` for 65537, and it counted bytes, not characters. | MQTT TLS |
| A `pem` of `mqtt_tls.set_ca` that holds the text `PRIVATE KEY`, in upper, lower or mixed case | `ValueError` | A choice of this library: awtrix-linux refused a private key alone with 422, but took and stored one that stood beside a certificate, also with its text in lower case, so none is sent. | MQTT TLS |
| A `pem` of `mqtt_tls.set_ca` without a block of a certificate: a line `-----BEGIN CERTIFICATE-----` or `-----BEGIN X509 CERTIFICATE-----`, lines after it that hold base64 and white space only, with at least one character of base64, and a line `-----END ...-----` with the same label, both markers at the start of their line | `ValueError` | A choice of this library that is not stricter than awtrix-linux, which answered 422 `invalid certificate` for a block on one line, with spaces for line ends, with the label `TRUSTED CERTIFICATE`, for an empty block or one of line ends only, for a character that is no base64, for a marker that did not start its line, and for markers with different labels. White space after a marker or inside the body and CRLF line ends were taken. Whether the content is a certificate is left to the clock. | MQTT TLS |
| **Voice assistant** | | | |
| An `update` of `voice.update` that is no `VoiceUpdate`, such as `None` or a `dict`, and one that sets nothing | `ValueError` | A choice of this library: nothing would be sent, and nothing is converted. | Voice assistant |
| An `assistant` of a `VoiceUpdate` that is not `off`, `ha` or `app:` and a name of 1 to 32 ASCII letters, digits, `_` or `-`, or whose name is `active`, `next`, `previous` or `order` | `ValidationError` | By the upstream description for the form and for the names that are refused for an app. The upstream source compares them exactly as written, so `app:Active` is not refused, here as there. | Voice assistant |
| A `wake_sensitivity` of a `VoiceUpdate` that is not `low`, `normal` or `high`, and a `wake_cutoff` below 0.3, above 0.99, NaN or infinite | `ValidationError` | By the upstream description for the three words and the range from 0.3 to 0.99; that NaN and infinity are refused is a choice of this library. | Voice assistant |
| A `url` of more than 512 characters, a `pipeline` of more than 128, a `device` of more than 64 or with a character that is no ASCII letter or digit, and a `url`, `pipeline` or `token` with a character that is not printable ASCII or is a backslash | `ValidationError` | By the upstream description for the limits and for the characters of each field; that they are checked before anything is sent is a choice of this library. The form of the address is left to the clock. | Voice assistant |
| A `token` of a `VoiceUpdate` that is empty, that has more than 4096 characters, or that is set together with `clear_token` | `ValidationError` | By the upstream description the clock takes an empty token as a command to delete it, which `clear_token=True` does, and it takes at most 4096 characters. A `token` together with `clear_token` is a choice of this library. | Voice assistant |
| A `voice.update` whose body has more than 8192 bytes, such as a token of 4096 quotation marks | `PayloadTooLargeError` | By the upstream description the clock reads at most 8192 bytes of the body. | Voice assistant |
| `voice.update` or `voice.start` with a client that was made without `allow_web_ui_routes=True` | `WebUiRoutesDisabledError` | A choice of this library: by the upstream description the route accepts only requests that look like those of the web page of the clock, and the client does not present itself as that page unless it is told to. | Voice assistant |
| **Script sign-in** | | | |
| A `name` of `oauth.get`, `oauth.set_client`, `oauth.start`, `oauth.finish` or `oauth.sign_out` that is no `str`, or does not follow the rule of the name of an app (1 to 32 ASCII letters, digits, `_` or `-`, and none of `active`, `next`, `previous` and `order`), such as `""`, `"a/b"`, `".."` and `"a.b"` | `ValueError` | A choice of this library, as the names of the scripts follow that rule and a name with a dot or a slash would name another path. The message never holds the name, except one of the four reserved words. | Script sign-in |
| A `client_id` or `client_secret` of `oauth.set_client` that is no `str` (a `client_secret` can be a `SecretStr` as well), is an empty `client_id`, has more than 4096 bytes as UTF-8, or cannot be written as UTF-8, such as a lone surrogate | `ValueError` | By the upstream description the clock takes at most 4096 UTF-8 bytes in a string, and the limit is not tighter here. The clock itself is stricter, at most 256 printable ASCII characters for the ID and 512 for the secret, and answers 422 for the rest, which is not checked here. The message names the field and never the value. | Script sign-in |
| A `client_secret` of `oauth.set_client` that is empty, or is the text of the mask of a secret (`**********`) | `ValueError` | By the upstream description the clock keeps the saved secret when it is sent an empty one, so that an empty secret would not do what it says, and `clear_secret=True` removes the secret. A choice of this library for the text of the mask, which a dump of a model holds. | Script sign-in |
| A `clear_secret` of `oauth.set_client` that is not `True` or `None`, and one that is given together with a `client_secret` | `ValueError` | A choice of this library: by the upstream description `clearSecret` is applied after a secret that was set, so that both together would only remove the secret, and `False` would send nothing that has an effect. | Script sign-in |
| An `oauth.set_client` call that gives no `client_id`, no `client_secret` and no `clear_secret` | `ValueError` | A choice of this library: by the upstream description an empty change is taken and does nothing, so that nothing is sent. | Script sign-in |
| An `oauth.set_client` whose body has more than 8192 bytes, such as a `client_id` and a `client_secret` of 4096 bytes each | `PayloadTooLargeError` | By the upstream description the clock reads at most 8192 bytes of the body. | Script sign-in |
| A `code` or `state` of `oauth.finish` that is no `str` (both can be a `SecretStr` as well), is empty, has more than 4096 bytes as UTF-8, cannot be written as UTF-8, or is the text of the mask of a secret (`**********`) | `ValueError` | By the upstream description the clock takes at most 4096 UTF-8 bytes in a string, and the limit is not tighter here. The clock itself is stricter for the code, 1 to 2048 printable ASCII characters, and answers 422 with the message `invalid code`, which is not checked here. The message names the field and never the value. | Script sign-in |
| An `oauth.finish` whose body has more than 8192 bytes, such as a `code` and a `state` of 4096 bytes each | `PayloadTooLargeError` | By the upstream description the clock reads at most 8192 bytes of the body. | Script sign-in |
| `oauth.set_client`, `oauth.start`, `oauth.finish` or `oauth.sign_out` with a client that was made without `allow_web_ui_routes=True` | `WebUiRoutesDisabledError` | A choice of this library: by the upstream description the route accepts only requests that look like those of the web page of the clock, and the client does not present itself as that page unless it is told to. | Script sign-in |
| **API keys** | | | |
| A `name` of `secrets.get`, `secrets.set` or `secrets.delete` that is no `str`, or does not follow the rule of the name of an app (1 to 32 ASCII letters, digits, `_` or `-`, and none of `active`, `next`, `previous` and `order`), such as `""`, `"a/b"`, `".."` and `"a.b"` | `ValueError` | A choice of this library, as the names of the scripts follow that rule and a name with a dot or a slash would name another path. The message never holds the name, except one of the four reserved words. | API keys |
| A `key` of `secrets.delete`, or a key of the `values` of `secrets.set`, that is no `str`, is empty, has more than 24 characters, begins with a digit, or holds anything but ASCII letters, digits and `_`, such as `"a.b"`, `"a/b"` and `"1a"` | `ValueError` | By the upstream description a key is a letter or an underscore followed by up to 23 letters, digits or underscores. A key of another form is answered with 422 `unknown key` by the clock, so that it is not sent. The message never holds the key. | API keys |
| A `values` of `secrets.set` that is no mapping, such as `None` or a list of pairs, and one that is empty | `ValueError` | A choice of this library: by the upstream description a body that is not an object is answered with 400, and an empty object is taken and changes nothing, so that nothing is sent. | API keys |
| A value in the `values` of `secrets.set` that is no `str` and no `SecretStr`, has more than 512 bytes as UTF-8, cannot be written as UTF-8 (such as a lone surrogate), holds a control character (below U+0020, or U+007F), or is the text of the mask of a secret (`**********`); `""` is allowed and erases the key | `ValueError` | By the upstream description the clock takes at most 512 UTF-8 bytes in a value and no control character, and answers 422 `value too long`, `invalid value` or `values must be strings` for the rest. A choice of this library for the text of the mask, which a dump of a model holds. The message names the argument and never a key or a value. | API keys |
| A `secrets.set` whose body has more than 16384 bytes, such as 40 keys of 512 bytes each | `PayloadTooLargeError` | By the upstream description the clock reads at most 16384 bytes of the body and answers 400 for a larger one. | API keys |
| `secrets.set` or `secrets.delete` with a client that was made without `allow_web_ui_routes=True` | `WebUiRoutesDisabledError` | A choice of this library: by the upstream description the route accepts only requests that look like those of the web page of the clock, and the client does not present itself as that page unless it is told to. | API keys |
| **Speech voice** | | | |
| A `source` of `speech.upload_voice` that is empty (empty `bytes`, `bytearray` or `memoryview`, or an empty file), or is neither a path nor `bytes`, `bytearray` or `memoryview`, `None` and a number included | `ValueError` | A choice of this library: nothing is sent for a pack that has no data, and a `str` is always a path, never the content. By the upstream description the clock takes a pack of 1 to 2000000 bytes. | Speech voice |
| A `speech.upload_voice` whose body, counted with its multipart framing, has more than 2 MiB (2097152 bytes) | `PayloadTooLargeError` | By the upstream description the clock takes a request of at most 2 MiB, and the pack is held in memory here; the clock reports the size of a pack that it takes as `max_bytes`, which is 2000000 by the same description. | Speech voice |
| **Activation** | | | |
| A `consent` of `activation.set` that is not exactly `True` or `False`, such as `1`, `0`, `"true"`, `None` and a NumPy boolean | `ValueError` | A choice of this library: nothing is sent for a value that is no `bool`, as by the upstream description `True` makes the clock report once to a third party, and a report that was sent cannot be taken back, so that the answer must be a decision. The message names the type and never the value. | Activation |
| **Size** | | | |
| A request body of more than 2 MiB for a platform other than `linux`, and one of more than 8192 bytes for the platforms `esp32` and `esp32s3`, but not an MP3 upload or a file upload, which have no limit here | `PayloadTooLargeError` | These sizes are the upstream ones, see Connections. awtrix-linux took bodies of 3 MiB and of 8 MiB and answered 413 for 16 MiB, so a body above 2 MiB is sent to it. | Connections |

That is all that the library checks on its own. What the clock checks itself is
left to it, such as whether a script exists and which settings and types it has. It answers an unknown name of an effect, an overlay or a palette, the
`pos` of a `PaletteStop` outside 0 to 100, an empty palette or one of more than
16 colors, more than four `icons`, an `icon_gap` outside 0 to 128, the position
of a `PlacedIcon` outside -65535 to 65535, and a `loop` together with a station,
which the constructor of `Sound` does not check, with an error. That is
`InvalidValueError`, which is no `ValueError`, or another `ApiError`. The names
of a font and of a sound are not checked either, and an icon ID that no file has
leaves out the icon without an error. A rectangle or circle with a size that is
not positive draws nothing, and a very large filled shape is no error, but it can
keep the clock busy for a long time.

A list that mixes names and `Sound` values needs the annotation
`list[str | Sound]`, as is shown under Notifications.

### Display

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    state = clock.display.state()
    print(state.power, state.brightness, state.overlay)

    clock.display.off()
    clock.display.on()

    clock.display.set_overlay("frost", speed=0.5, palette=["#203060", "#80C0FF"])
    # No overlay any more, and its settings are back at their defaults.
    clock.display.set_overlay(None)
```

`state` tells whether the display is on, the brightness in use, the global
weather overlay with its settings and the mood light. `on` and `off` switch the
display; the clock still takes requests while it is off.

`set_overlay` takes the name of an overlay and the settings `speed`, `palette`
and `blend`. Pass at least one of the four; what you leave out is not sent. The
names that a clock knows are in `clock.device.capabilities().overlays`. Capital
letters are accepted too, and the clock refuses an unknown name with
`InvalidValueError`. `None` and `""` remove the overlay. According to the
documentation of the firmware, the global overlay gives way while an app or a
notification that brings an overlay itself is on the display.

What follows about replacing, keeping and resetting the settings was observed on
`awtrix-linux` only; no other platform has been checked. **A call that passes any
setting replaces all of them: omitted values go back to their defaults**, which
are a speed of 1, no palette and `blend` on. A call with only an overlay name
keeps the settings, also when it picks another overlay. Removing the overlay
without passing a setting resets them. Settings that you pass while removing the
overlay, or while there is none, are kept for the next one.

So to change one setting and keep the others, pass all three: the new value, and
the others as `state` reports them. In an answer, `speed` and `blend` can be
`None`, which `set_overlay` does not accept for them, so check those that you
pass on:

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    settings = clock.display.state().overlay_settings
    if settings is not None and settings.blend is not None:
        # A new speed. The palette and blend stay as they are.
        clock.display.set_overlay(
            speed=2, palette=settings.palette, blend=settings.blend
        )
```

- `speed` is a factor from 0.1 to 10 of the usual speed of an overlay.
- `palette` is a name, a list or tuple of colors, or a list or tuple of
  `PaletteStop`. A name is one from
  `clock.device.capabilities().palettes` or that of a file that was uploaded as a
  palette. Every `str` is a name, also `"fff"`. Each item of a list or tuple is
  one color, in any form that a color argument takes, so `(255, 0, 0)` means
  three packed colors, and red alone is `[(255, 0, 0)]`. A `PaletteStop` puts a
  color at a position from 0 to 100, as in
  `[PaletteStop(color="#f00", pos=0), PaletteStop(color="#00f", pos=60)]`. Its
  `pos` is a whole number, and a list cannot hold colors and stops together.
  `None` and `""` mean no palette. The clock refuses an unknown name with
  `InvalidValueError`. `awtrix-linux` refused an empty list, more than 16 colors
  and a position outside 0 to 100 in the same way; no other platform has been
  checked. It reports palettes as 16 hex colors, which you can pass back.
- `blend` is about smooth changes between the colors of a palette. It is stored
  also without one.

#### Mood light

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.display.set_moodlight(color="#A05010", brightness=70)
    # Dimmer, in the same color.
    clock.display.set_moodlight(brightness=25)
    # A color temperature instead of a color.
    clock.display.set_moodlight(kelvin=3500)
    # Off again.
    clock.display.clear_moodlight()
```

`set_moodlight` switches the mood light on or changes it, and `clear_moodlight`
switches it off. `set_moodlight` takes `color`, `kelvin` and `brightness`. Pass
at least one of them, but not `color` together with `kelvin`. `kelvin` is a color
temperature, an `int` from 1000 to 40000, and `brightness` an `int` from 0 to
255. An argument that you leave out, or pass as `None`, is not sent.

What follows was observed on `awtrix-linux` only; no other platform has been
checked.

- While the light and the display were on, every pixel of the display had the
  color of the light, so that apps, notifications and indicators were not seen.
  The light does not stop the time of a notification: one whose duration ends
  while the light is on is not shown afterwards. After `clear_moodlight`, `state`
  reported `moodlight` as `None`.
- The clock remembers the color and the brightness, also while the light is off,
  and uses them for whatever you leave out. A color that was never given is
  white, and a brightness that was never given is 120. A restart of the program
  switched the light off and brought back these defaults.
- The clock turns `kelvin` into a color, which replaces the remembered one.
  `state` reports that color, and later calls without `color` and `kelvin` keep
  it.
- Neither a brightness of 0 nor black switches the light off.
- Given both a color and `kelvin`, the clock ignores the color. It does not
  refuse numbers outside the two ranges either, but uses other ones. The library
  refuses all of these.
- The light changes neither the power switch nor the overlay. While the display
  is off, the clock takes `set_moodlight` and `clear_moodlight` too, and a light
  that is set then is seen once the display is on. The overlay was not drawn over
  the light.

#### Screen

```python
from pathlib import Path

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    screen = clock.display.screen()
    print(screen.width, screen.height)
    # The color of the pixel in the top left corner.
    print(screen.pixel(0, 0))
    # The same picture as a PNG file, every pixel eight times as large.
    Path("screen.png").write_bytes(screen.to_png(scale=8))
```

`screen` reads the picture that the display shows at that moment, so two calls
can give different ones. It is a `Screen` with the `width`, the `height` and
`pixels`, one packed `0xRRGGBB` number for each pixel. The top row comes first and
each row runs from left to right, so the pixel in column `x` of row `y` is
`pixels[y * width + x]`. Black is 0. `pixel(x, y)` returns a `Color`, and `rows()`
all colors as a list of rows. `to_png(scale=1)` returns the bytes of a PNG file,
and `scale` makes every pixel a square of that size, from 1 to 64. The call only
reads, as far as was checked: on `awtrix-linux`, a TC001 and a TC002.

What follows was observed on the platforms named in each item.

- The numbers are the colors before the brightness is applied. On a TC001 and a
  TC002, full white was read at a brightness below 255. On `awtrix-linux`, the
  mood light had its color at every brightness.
- On `awtrix-linux`, with the display off, the answer is still sent, and turns
  black after a short moment. The mood light is seen again soon after `on()`.
  The clocks were not switched off.
- On `awtrix-linux`, while the mood light is on, every pixel has its color.

### Connections

A client sends one request at a time. A busy clock is asked again a few times;
nothing else is repeated. The `timeout` argument limits each network phase of a
request, not the request as a whole.

The client reads the capabilities once and keeps them. Use
`clock.device.capabilities(refresh=True)` to read them again.

After a restart of the clock, `clock.device.wait_until_online()` polls until the
clock answers, see "Waiting until the clock is online" below.

A request body that the clock cannot take is not sent. According to the
documentation of the firmware, an ESP32 takes a JSON body of up to 8192 bytes and
a TC002 one of up to 2 MiB. Up to 8192 bytes are always sent. A larger body needs
the platform of the clock, which is read with the capabilities, one request that
is kept like the others. A body above 8192 bytes is refused on `esp32` and
`esp32s3`, and one above 2 MiB on every platform except `linux`, so also on
`tc002` and on a platform that is not known. A body above 2 MiB is also refused
if the platform cannot be read. The error is `PayloadTooLargeError`, the same as
for an answer with the status 413, and its message says that the body was not
sent. If the clock answers the request for its capabilities with an error, a body
of up to 2 MiB is sent, and the clock decides. None of this was observed on an
ESP32 or a TC002. `awtrix-linux` took bodies of 3 MiB and of 8 MiB, so a body
above 2 MiB is sent to it, and it answered 413 for one of 16 MiB, which is raised
as `PayloadTooLargeError` too, see
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

A request with a limit of its own, such as the clip of `audio.play_clip` and the
origin of `icons.set_origin`, keeps it for every clock. An MP3
upload and a file upload (`files.upload`) are no such body: they have no limit
of their own in the library, and the clock decides (`awtrix-linux` took a file
of 4 MiB and one of 7 MiB, and refused files of 8 MiB and 16 MiB). The check
trusts the platform id in the cached capabilities, so a clock whose firmware was
swapped is noticed only after the cache is dropped.

### Restarting the clock

`device.reboot()` restarts the clock and returns `None`. It takes no argument and
sends a `POST` without a body or a query. The clock answers `{"ok":true}` before
it restarts, so nothing is waited for: pair the call with
`device.wait_until_online()`, as shown below. The cached capabilities are
dropped once the request has been sent. If the connection is lost after the
request, the usual error is raised (`ConnectionFailed` or `RequestTimeout`), and
the clock may have restarted all the same. On `awtrix-linux` the program answered,
ended and was started again by Docker. The connection was dropped first, then
refused for a few tenths of a second, and the program answered again within 0.2 to
0.6 seconds in three restarts of one container, later ones taking longer. Nothing
was seen on a clock.

```python
clock.device.reboot()
```

A restart loses the pushed apps and the held notifications. A
`PushedAppKeeper` pushes them again after `keeper.reboot()`, see Pushing the apps
again after a restart under Pushed apps.

`device.sleep(duration)` puts an ESP32 or an ESP32-S3 into deep sleep. `duration`
is `int` milliseconds or a `timedelta` of whole milliseconds, from 1 ms to
2147483647 ms, and anything else raises `ValueError` before a request is sent.
The platform is read first, and `UnsupportedFeatureError` is raised, with no
sleep sent, for a `tc002` and for `linux`: a TC002 only restarts its program
instead of sleeping, by the upstream description, and `awtrix-linux` restarted
its program as well. By the upstream description, a clock that sleeps cannot be
reached over the network, the sleep cannot be cancelled, and a button wakes it
earlier only if it is on a pin of the real-time clock; none of this was seen. The
clock answers before it sleeps, so the call returns at once. To wait for the clock
afterwards, use `device.wait_until_online()` with a `timeout` that is longer than
the sleep plus the time to start. The answer 422 for a duration that is not an
integer above 0 was seen on `awtrix-linux`, and the checks of the library keep a
value like that from being sent, see "Inputs that the library refuses". A
platform id that the library does not know is let through, and a capabilities
request that fails sends no sleep. A call that fails with a lost connection can
still have reached the clock. Nothing was seen on a clock.

```python
from datetime import timedelta

clock.device.sleep(timedelta(minutes=5))
```

### Factory reset

`maintenance.factory_reset(confirm=True)` resets the clock to its factory state and
returns `None`. It takes no other argument and sends a `POST` without a body or a
query. Nothing is sent unless `confirm` is `True` itself, and
`ConfirmationRequiredError` is raised for `False`, `1`, `"yes"`, `None` and a call
without it. There is no second question and no way back. By the upstream
description, the reset erases the settings, the system configuration with the Wi-Fi
details, all files (icons, melodies, palettes, scripts and, on an ESP32-S3 and a
TC002, MP3 files) and the wiring of the panel, and the clock then starts in its
setup mode with a hotspot of its own, off the network and not at its old address.
None of this was seen on a clock.

The clock answers `{"ok":true}` before it erases, so the call returns at once.
`device.wait_until_online()` is not the follow-up for a clock that has left the
network. The cached capabilities are dropped once the request has been sent, also
if it failed. If the connection is lost after the request, the usual error is
raised (`ConnectionFailed` or `RequestTimeout`), and the clock may have been reset
all the same. A call that follows at once can fail with `ConnectionFailed` or, with
the synchronous client, `InvalidResponseError`.

On `awtrix-linux` the files of the data folder were removed, with the empty
folders for icons, melodies, palettes and scripts and a new identity file left. The
settings, the system configuration, the login, the radio stations, the order of the
apps and the installed scripts were back at those of a new clock, and a pushed app
was gone. The program restarted at the same address after about 0.2 seconds, with
no hotspot and no setup mode. A request with a body, a query or a percent-encoded
path was carried out as well, which the library does not send. With a data folder
that could not be written to, the answer was 200 and the program restarted, but
the system configuration in that folder was kept, so a 200 is no proof that
everything was erased. Nothing was seen on a clock.

```python
clock.maintenance.factory_reset(confirm=True)
```

### Restoring a backup

`maintenance.restore(backup, confirm=True)` restores a backup of the clock and
returns a `RestoreResult`. By the upstream description, a backup is the ZIP file
that the web UI of the clock makes. The clock has no route that makes a backup:
the web UI builds the file from reads of the API. The library makes a file in the
same layout from a backup of its own with `Backup.to_firmware_zip()`, while its
own backup is another format (see the section Library backup (experimental)), and
each of the two restores refuses the file of the other. `backup` is a path
(`str` or `os.PathLike`) or the data as `bytes`, `bytearray` or `memoryview`; a
`str` is always a path, never the content. A path is sent under the name of its
file, and bytes under `backup.zip`. The file is read completely into memory, and the
request body is built from it, so `bytes` are held twice while it is sent, and
`bytearray` and `memoryview` data three times. Nothing is sent, and no file is read, unless `confirm` is `True` itself, and
`ConfirmationRequiredError` is raised for `False`, `1`, `"yes"`, `None` and a call
without it. A restore overwrites what the backup holds, entry by entry, and there is
no way back.

`RestoreResult` has `ok`, the counts `applied` (a `RestoreApplied`, with `wifi`,
`system`, `settings`, `app_loop`, `radio_stations`, `icons`, `icon_origins`,
`melodies`, `palettes`, `mp3`, `scripts` and `skipped`; a count the clock did not
send is `None`) and the `warnings` of the clock. Entries that the clock skipped are
no error: they are counted in `skipped` and have a warning each, so both are worth a
look. The warnings, the `error` and the unknown keys can name the entries of the
file, so they are left out of `repr`, `str` and the log.

A backup that the clock rejects raises `RestoreRejectedError`, a `BadRequestError`,
with the `RestoreResult` in `result`. That does not mean that nothing changed:
entries that were applied before the rejection stay applied, and there is no
roll back. A 401 raises `AuthenticationError`, a 403 `ForbiddenError`, a 413
`PayloadTooLargeError`, and a 503 is retried and then raises `DeviceBusyError`. A
507 that says "restored, not saved yet" raises `NotPersistedError`: the backup is
active and is lost with a restart. Any other 507 raises `InsufficientStorageError`.
A request that times out, or whose connection is lost, is never retried, and the
clock may have restored the backup all the same. The `upload_timeout` of the client
applies. The cached capabilities are dropped once the request has been sent, also if
it failed.

The library does not restart the clock. By the upstream description, the Wi-Fi
details and the system configuration take effect after a restart (`device.reboot()`),
and the settings and the radio stations at once. A restored system configuration can
change the login, and the library does not change the login of the client, so a new
client with the new login is needed afterwards.

```python
result = clock.maintenance.restore("backup.zip", confirm=True)
```

On `awtrix-linux`, a generated backup was applied with one count each for the
settings, the system configuration, the order of the apps, the radio stations, an
icon, a melody, a palette and a script. The settings, the system configuration, the
radio stations and the listings of the icons, melodies, palettes and scripts read
back at once, while the order of the apps and the script showed in the list of the
apps only after a restart, and all of it was there after the restart. Skipped entries were counted with a warning and a 200. A backup that was
rejected was answered with 400, and the entries before the rejected one stayed
applied, for an archive that was cut off and for a compressed entry after others; an
archive cut off inside its central directory was accepted with a 200. A body of 9 MiB
was answered with 413 and one of just under 8 MiB was taken. A restored login was in
force from the next request on, and the old one was answered with 401. With a data
folder that could not be written to, the answer was 507 with "restored, not saved
yet", and the settings and the system configuration were in force. A restored Wi-Fi
file counted as applied, but `awtrix-linux` shows no network name, so nothing is
known there about the Wi-Fi details taking effect. The tests and the probes used
generated backups only. Nothing was seen on a hardware clock, and the hardware
transport refuses every request to `/api/v1/restore`.

### Library backup (experimental)

The clock has no route that makes a backup, so the library reads the clock
piece by piece into a `Backup` of its own, and puts it back the same way. This is
not the ZIP file of the web UI: `maintenance.restore` refuses a `Backup`
(`BadRequestError`), and `Backup.from_bytes` refuses the ZIP file of the web UI.
`Backup.to_firmware_zip()` writes a backup in the layout of that file (see Export
to the format of the clock below). The format is a ZIP file whose first entry is
`manifest.json` (`format` and `formatVersion` 1, the time, the version of the
library, the platform id and the firmware version of the clock, whether it
`contains_secrets`, the skipped kinds, the warnings, and a size and a SHA-256 for
every entry). It holds no address or name of the clock it was read from, but it
does hold addresses that the clock itself keeps, such as those of radio stations,
of the system configuration and of an MQTT broker. The reader is bounded (at most
4096 entries, 16 MiB for an entry, 64 MiB all together), refuses links, encrypted
entries and names that are not on its list, and shows nothing of an archive that
it refuses in the message of the error.

```python
backup = clock.maintenance.create_backup()
backup.save("clock.backup")
print(backup.describe().counts)

result = clock.maintenance.restore_backup("clock.backup", dry_run=True)
result = clock.maintenance.restore_backup(
    "clock.backup", confirm=True, kinds=["settings", "icons"]
)
```

`maintenance.create_backup(include_secrets=False, kinds=None)` returns a
`Backup`. `kinds` is a collection of `"settings"`, `"system"`, `"app_order"`,
`"radio_stations"`, `"icons"`, `"icon_origins"`, `"melodies"`, `"palettes"`,
`"mp3"` and `"scripts"`, and `None` means all of them. A kind that is left out
as a whole is a `BackupSkipped` with a reason code: `unsupported` (the clock has
no such feature), `unavailable` (scripts on a script host), `unreadable` (data
that the library cannot hold), `not_requested` (the system configuration
without `system=True`), `not_in_backup` (the backup holds none of the kind) or
`platform_mismatch` (the system configuration of another platform). An entry
that was left out or taken with care is counted in a `BackupWarning` with a
code and a number, such as `name_not_portable`, `too_large`, `file_vanished`,
`script_unreadable`, `script_error`, `stations_over_limit` and
`not_persisted`. Neither names an entry.

What a backup holds: the settings as the clock takes them back, the system
configuration, the order of the apps and those switched off, the radio
stations, the files of the four folders (icons, melodies, palettes, MP3
files), the links of the icons to the hub, and for every script its source, its
settings, its data and its sounds. A script that is stored with an error is
backed up as it is. What it never holds: the apps pushed with `apps.push`, the
API keys of scripts, the sign-ins of scripts, the CA of the MQTT broker, the
voice assistant token and pack, the pairings of gamepads, the values that
scripts share, and the consent of the activation. No request goes to
`/api/v1/secrets` or `/api/v1/oauth`.

`Backup` has `to_bytes()`, `Backup.from_bytes(data)`,
`save(path, overwrite=False)`, `Backup.load(path)` and `describe()`, and the
read-only `created_at`, `library_version`, `platform`, `firmware_version`,
`contains_secrets`, `skipped` and `warnings`. `describe()` returns a
`BackupDescription` with the counts by kind and the size, and shows no name and
no content. A `Backup` is no pydantic model and cannot be pickled or copied.
Its `repr` shows the platform, the number of entries and `contains_secrets`,
and no name or content. `save` writes a file that only its owner can read (mode
0600), through a temporary file in the same folder, and refuses an existing
file unless `overwrite=True` and a link in place of the file. `load` reads a
regular file only, and a folder raises `IsADirectoryError` without the path.
The write is atomic where the operating system makes a rename atomic. Windows
ignores the mode bits, so a file saved there is protected by the rights of its
folder only.

**The whole file is sensitive.** `contains_secrets` says only that the four
secrets of the system configuration are in it (the Wi-Fi password, the MQTT
password, the login password and the key of the script host), which
`include_secrets=True` asks the clock for and writes in plain text. Without
that option they are not asked for and are dropped even if the clock sends
them. Other entries can hold credentials all the same, whatever the option: the
source and the data of a script (a script can keep a token in its data), the
addresses of radio stations (which can hold a token), the names of networks in
the settings and the host of a broker. The file is not encrypted, and the
library does not encrypt it. It is to be kept, copied and deleted like a
password file.

`maintenance.restore_backup(backup, confirm=False, kinds=None, system=False,
dry_run=False)` takes a `Backup`, a path or the bytes, and returns a
`BackupRestoreResult`. Nothing is sent, and no file is read, unless `confirm`
is `True` itself (`ConfirmationRequiredError` otherwise); a dry run needs none,
sends no request at all, and says by kind what would be sent. The whole backup
is checked before the first request, and `BackupFormatError` is raised for an
entry that cannot be sent. A restore is a merge and never deletes anything
that the backup could name:

- Files, links of icons and scripts are written. A script is installed only if
  its source differs, and its settings, data and sounds are written only where
  they differ, so a script can restart on the clock up to three times after its
  install. A script that cannot be installed gets none of its other parts.
- The settings are sent as one change.
- The apps switched off are those of the clock and those of the backup
  together, so an app that the backup does not name stays as it is on the clock;
  the order is that of the backup. The exception is an app that is switched off
  on the clock under a name that the library cannot send again (a control
  character in it). The clock takes the whole list of the apps that are off, so
  such an app is left out of the list, is switched on again, and is counted as
  the warning `name_not_portable`.
- The stations of the clock all stay. A station of the clock with a name that is
  in the backup takes the address of the backup, the other stations of the
  backup are added as far as the clock has room (32), and those that do not fit
  are left out and counted as the warning `stations_over_limit`. The exception
  is a station of the clock whose name or address holds a control character:
  the clock takes the whole list too, so such a station is lost with the
  replacement and is counted as the warning `name_not_portable`.
- The system configuration is sent only with `system=True`, last, and only to a
  clock whose platform id is that of the backup (else it is skipped with
  `platform_mismatch`). The result then has `restart_needed=True`, and
  `login_changed` and `wifi_changed` say that the login, the Wi-Fi or the
  address may have changed, so the client may no longer reach the clock. That
  holds as well for a configuration that the clock applied but did not save.
  The library never restarts the clock.
- A clock without a radio skips the stations, a clock that answers 404, 409 or
  503 to MP3 files skips them, and scripts that run on a script host are skipped
  as `unavailable`. The capability flags are not used for this, as
  `awtrix-linux` 1.3.0 reported no MP3 in its capabilities and still took,
  listed and returned an MP3 file.

A restore is not atomic and has no way back. An entry that the clock refuses is
recorded and the restore goes on; at the end `BackupRestoreError` is raised
with the `BackupRestoreResult` in `result`. A lost connection, a timeout or a
refused login stops the restore: if it happens before the first write was
answered the error is raised as it is, and after it as `BackupRestoreError`
with `result.aborted` true and the error as `__cause__`. What was applied stays
applied. An entry that the clock applied but did not save (a 507 with the
message "applied, not saved yet") counts as applied and as the warning
`not_persisted`, and raises nothing; a restart of the clock before the restore
is repeated loses it. By the firmware 1.3.0 source, the clock sends this answer
for the system configuration, the order of the apps and the stations; every
other write, such as a script or an upload, is handled the same way in case the
clock sends it. The warning counts entries, that is files, while `applied`
counts scripts and stations: a script whose source, settings, data and one
sound were not saved counts 1 in `applied` and has the count 4 in the warning,
and a `radio.json` with two stations counts 2 in `applied` and 1 in the
warning. Any other 507, such as "storage full" or "not enough memory", is the
failure `rejected`. A `BackupFailure` has the `kind`, a reason (`rejected`,
`invalid_response`, `invalid` or `too_large`), the `status` and the `name` of
the entry. The name is a field, so a dump or a pickle of the result or of the
error holds it, while `repr`, `str`, the messages and the log do not. The
library records no value in a message or a log.

Seen on `awtrix-linux` in containers of their own: a backup of a clock
with settings, an icon, a palette, an MP3 file, radio stations, an order of the
apps and a script was restored after the clock had been changed, and also into
a second new container, and what was read back was equal. Files came back byte
for byte, a script source verbatim (CRLF, no final newline and characters
outside the first plane), the settings and the system configuration without a
difference, and with the secrets asked for the system configuration was equal
in the second container. The default backup held no secret. The file of the web
UI is refused by `from_bytes`, and a library backup was refused by
`maintenance.restore` with `BadRequestError`, which changed nothing. Not seen
on `awtrix-linux`, so only tested with a made-up clock: scripts on a host (409
or 503), a platform that differs, a connection lost in the middle of a
restore, stations over the limit, the flags of the login and the Wi-Fi, and a
restore of the system configuration by `restore_backup`. Neither 507 answer
("applied, not saved yet" or "storage full") was seen on `awtrix-linux` in
`restore_backup`. Nothing was seen on a hardware clock: the hardware
transport stops `create_backup` at its first refused read and `restore_backup`
at its first write, and no hardware test makes or restores one.

#### Export to the format of the clock

`Backup.to_firmware_zip(kinds=None, system=False, wifi_password=None)` writes a
backup of the library in the layout of the ZIP file of the web UI and returns a
`FirmwareExport`. Its `data` goes to `maintenance.restore`, and the clock restores
it itself. By the upstream description, that route is the one write that a clock
in setup mode takes, so a library backup can come back to a clock after a factory
reset this way. The export only computes: nothing is sent and nothing is written,
the backup stays as it is (`to_bytes` gives the same bytes), and
`Backup.from_bytes` refuses the export. There is no asynchronous variant, as
nothing waits.

```python
backup = Backup.load("clock.backup")
export = backup.to_firmware_zip(system=True, wifi_password=wifi_password)
print(export.categories, export.warnings)
export.save("clock-restore.zip")

result = clock.maintenance.restore(export.data, confirm=True)
clock.device.reboot()
```

The entries are stored without compression. The first one is `manifest.json`
with the `app` `awtrix-ng`, the `backupFormat` 1, the time of the backup as
`createdAt`, and the `categories` of the web UI that the file holds (`wifi`,
`settings`, `icons`, `melodies`, `palettes`, `mp3`, `radio`, `scripts` and
`apporder`). It names no clock. The other entries follow in the order of the web
UI:

| Library backup | Export |
| --- | --- |
| `apploop.json` | `apploop.json` |
| the network name and password of `system.json` | `config/wifi.json` |
| the rest of `system.json` | `config/system.json` |
| the settings | `config/settings.json`, the body of a change of the settings |
| `ICONS/`, `MELODIES/`, `PALETTES/` and `MP3/` with their files | the same names |
| `icon-origins.json` | `config/icon-origins.json`, as `{"icons": [...]}` |
| `radio.json` | `radio.json` |
| `scripts/<name>/source.ax` | `SCRIPTS/<name>.ax` |
| `scripts/<name>/config.json` and `data.json` | `SCRIPTS/<name>.store.json`, one object |
| `scripts/<name>/sounds/<sound>.mp3` | `SCRIPTS/<name>/<sound>.mp3`, after all scripts |

`kinds` limits the export as it limits `create_backup`, and the system
configuration and the Wi-Fi are in it only with `system=True`. `FirmwareExport`
has `data`, `categories`, `warnings` (codes with counts, as in `BackupWarning`,
never a name), `contains_secrets` (the password of the Wi-Fi, or a password or key
of the system configuration, is in the file) and
`FirmwareExport.save(path, overwrite=False)`, which writes as `Backup.save` does:
mode 0600, no link, and no existing file without `overwrite=True`. Its `repr`
shows no data, its values cannot be changed, and it cannot be pickled or copied.
The data is as sensitive as the backup, whatever `contains_secrets` says.
`ValueError` is raised for `kinds` that is a `str`, is empty or holds a value that
is no kind, for a `system` that is no `bool`, for a `wifi_password` that is empty
or neither a `str` nor a `SecretStr`, and for a `wifi_password` without
`system=True`. A backup with an entry that cannot be sent raises
`BackupFormatError` with the reason `bad_content`. No message holds a name or a
value.

What the export leaves out or changes:

- **The Wi-Fi without its password.** `config/wifi.json` is written only with a
  network name and a password: `wifi_password` if it is given, and else the
  password of the backup, which `include_secrets=True` reads. A clock with a
  network name and no password could join no network, so without a password the
  file is left out with the warning `wifi_without_password`, and a clock in setup
  mode stays in it. `wifi_password` without `system=True` raises `ValueError`.
- **An open Wi-Fi.** A network without a password cannot be exported: a backup
  leaves an empty password out, as for a backup without secrets, and an empty
  `wifi_password` raises `ValueError`, so `config/wifi.json` is left out with the
  warning `wifi_without_password`, and the clock keeps the network that it has.
- **A login without its password.** A login that is switched on without its
  password, as in a backup without secrets, would be refused by a clock that has
  no password yet, so `authEnabled` is left out with the warning
  `login_without_password`. The name of the user is kept, as the clock takes a
  name without a login that is switched on.
- **A script host without its key.** A backup without secrets holds the address
  of a script host but not its key, and the clock refuses a script host without
  a key, together with the whole system file. So `scriptHost` is left out with
  the warning `script_host_without_key`, and the clock keeps the script host
  that it has.
- **Scripts on a clock with a script host.** On an ESP32 that is paired with a
  script host, the web UI sends the sources and stores of the scripts
  (`SCRIPTS/<name>.ax` and `SCRIPTS/<name>.store.json`) to the script host and the
  rest to the clock. `maintenance.restore(export.data)` sends the whole file to
  the clock. `restore_backup` reports such scripts as 409 `scriptsOnHost` instead.
- **A replacement instead of a merge.** By the firmware source, the clock
  takes `config/settings.json` as the whole settings, so a setting that the file
  lacks goes back to its default, and the file of the order of the apps, of the
  radio stations and of the links of the icons replaces what the clock has.
  `restore_backup` merges instead.
- **Sizes.** The clock skips a JSON entry over 64 KiB, so it is left out. The
  clock refuses the whole file of the links for one link that breaks its rules, so
  only such links are left out, each counted by its code: a link with a name that
  the clock cannot link, or with the icon of an earlier link that is kept, as the
  warning `name_not_portable`, and a link with a hub, a slug or a checksum that
  the clock refuses as the warning `invalid_link`. The limits of 16 KiB and 64
  links apply to the links that are kept: over them, the whole file is left out
  with the warning `too_large`. A link to an icon that is not in the export stays
  in the file, and the clock drops it at the restore if it does not have the icon.
  The upstream description names no limit for the whole file, while `awtrix-linux`
  answered a body of 9 MiB with 413 (see Restoring a backup), so a large backup is
  better exported in parts with `kinds`.
- **Scripts.** A script without its source is left out with all its parts
  (`script_without_source`). Its settings and its data go into one store, and a
  key that is in both is taken from the settings (`store_key_conflict`, counted
  once for each script). A script that runs writes its store itself, so a restart
  of the clock right after the restore (`device.reboot()`) keeps it from writing
  over the restored store.
- **The checks of the library.** The clock checks no platform, knows no `kinds`
  and no dry run, and answers with its own `RestoreResult`. The details that the
  library keeps about the backup (the versions, the platform, the skipped kinds
  and the warnings) are not in the export.

Which one to use:

| | `maintenance.restore_backup(backup)` | `maintenance.restore(export.data)` |
| --- | --- | --- |
| Clock in setup mode | refused, as every write but a restore | taken |
| Settings | changed as one change, the others stay | replaced as a whole |
| Order of the apps, stations, links of icons | merged | replaced |
| Scripts | written where they differ | written as files, then a restart |
| System configuration | with `system=True`, to the platform of the backup only | with `system=True`, no check of the platform |
| Wi-Fi | in the system configuration | only with its password |
| `kinds` and dry run | when it is restored | `kinds` when it is exported, no dry run |
| Result | `BackupRestoreResult`, a failure for each entry | `RestoreResult` of the clock |

The export was checked with made-up clocks and with a reader of the tests that
follows the upstream description of the format. The integration tests in
`tests/integration/test_backup_firmware.py` restore an export into `awtrix-linux`
containers: 8 passed and 2 were skipped. The two skipped runs are the synchronous
and the asynchronous variant of the test of a clock in setup mode, as
`awtrix-linux` has no setup mode. Nothing was seen on a hardware clock.

### Firmware upload

`maintenance.update_firmware(image, confirm=True)` uploads a firmware image to the
clock, which installs it and restarts, and waits until the new version runs. The
image comes from the firmware project, and the library makes and checks none.
`image` is a path (`str` or `os.PathLike`) or the data as `bytes`, `bytearray` or
`memoryview`; a `str` is always a path, never the content, and a mistake of that
kind shows as a `FileNotFoundError` whose message can hold the path. Nothing is
sent, not even a read of the state, and no file is read, unless `confirm` is `True`
itself, and `ConfirmationRequiredError` is raised for `False`, `1`, `"yes"`,
`None` and a call without it. A firmware that does not run can leave the clock out
of reach, and there is no way back.

`device.state()` names the file that the clock takes as `update_image`. The upload
is sent under the name of the file for a path and under the `update_image` for
bytes (`firmware.bin` if the clock names none), and `filename` sets another name. A name that is not the `update_image` of the clock
raises `ValueError` before anything is sent. A clock that names none, such as
`awtrix-linux`, takes any name, and the check is left out. On a TC002, an image of
more than 8 MiB raises `PayloadTooLargeError` before it is sent, by the upstream
limit; the size is that of the bytes that are sent.

The upload is sent once, with the `upload_timeout` of the client, and is never
repeated. The errors of the clock are raised as they are, such as `ConflictError`
(409), `BadRequestError` (400), `PayloadTooLargeError` (413) and `ApiError` for a
501. A 5xx or a 400 that comes after the clock began to write can leave it
changed. A connection that cannot be made raises `ConnectionFailed` or
`RequestTimeout` with nothing sent. A connection that is lost after the upload
started is no failure, as an ESP32 drops it when it has taken the file by the
upstream description, and the call goes on to confirm. A write that fails at its
first bytes cannot be told from a later one, so it is taken for a started upload,
and the call then ends with `"not_confirmed"` after `timeout` if the clock did not
change. A 200 that cannot be read raises `InvalidResponseError` with no
confirmation, although the clock may have accepted the file.

After the answer, the state of the clock is read every `interval` seconds, the
first time at once, and `timeout` (300 seconds) counts from the end of the upload.
The update is confirmed when the clock reports another version or a lower uptime
than before, and the result is a `FirmwareUpdateResult` with `previous_version` and
`version`; a version that was installed again shows by the uptime only, and the two
are equal then. A connection that fails, a timeout, a busy clock and an answer that
cannot be read keep it going, and any other error, such as a wrong login, is raised
at once. `FirmwareUpdateError` has the reason `"failed"` if the clock reports the
update state `failed` (a TC002 does by the upstream description), and
`"not_confirmed"` if nothing was confirmed in time, with the last error as its
cause. A `failed` that was reported before the upload does not count until the
clock reported something else, was gone, or reports another release or error text,
so one that stays as it was ends as `"not_confirmed"`. The error text of the clock
is in `update_error` and never in the message; `previous_version` and `version` are
in the `repr`.

A confirmation proves a new version or a restart and no more. By the upstream
description, a TC002 keeps a new version only after one minute of running, and a
return to the old one after that is not waited for. The login and the Wi-Fi
settings can differ afterwards. The cached capabilities are dropped when
the upload has been sent and again when the call ends. The whole file is read into
memory, and `bytes` are held twice while it is sent, `bytearray` and `memoryview`
data three times. A call that is cancelled does not undo an upload that was sent.

```python
result = clock.maintenance.update_firmware("firmware-awtrix-ng.bin", confirm=True)
print(result.previous_version, result.version)
```

On `awtrix-linux`, `update_image` is empty and there is no `update` object, and
the upload was answered with 501 `notSupported`, so a call raised a plain
`ApiError` with that status and code, and the cached capabilities were dropped; a
test checks that it sends one read of the state and one upload. The success path, the confirmation and
the states of a TC002 were not seen on any clock, and the hardware transport
refuses every request to `/update`.

### Log

`device.logs(after=0)` reads the log of the clock once and returns a `LogPage`.
The clock numbers its log lines from the start of its program and keeps only the
newest ones in a ring buffer, which is 34 times 81 bytes by the upstream
description, so the number of lines depends on their length. `next` is the number
of the newest line, or 0 for an empty log. `lines` are the lines numbered above
`after`, up to and including `next`, as the clock wrote them, and `first` is the
number of the first of them, or `None` for a page without lines. A page without
lines means that nothing is newer, or that the log is empty, and its `next` is
still the number of the newest line. An `after` that is not below `next` gives no
lines and does not raise `next`. A line starts with the time of day, or, by the
upstream description, with the seconds since the start before the clock knows the
time, and is cut at 119 characters. The library does not read a line any further.
`after` must be an `int` from 0 to 4294967295, and anything else raises
`ValueError` before a request is sent, as the clock takes any text for a number.
An answer with more lines than `next` says raises `InvalidResponseError`. By the
upstream description a clock in the setup mode answers 403, which is
`ForbiddenError`, and a login that is wrong or missing is `AuthenticationError`.

```python
page = clock.device.logs()
print(page.next, page.first, len(page.lines))
newer = clock.device.logs(after=page.next)
```

`device.follow_logs(interval=1.0, *, reconnect_timeout=120.0, history=True)`
returns an iterator that gives out each new line once, in order, and never ends by
itself. It is a generator for the synchronous client, and an asynchronous generator
for the asynchronous one, which is used with `async for`. The call checks its
arguments and sends nothing, and the first request is sent when the first line is
asked for, with no pause before it. After each round the iterator pauses for
`interval` seconds. With `history=True` the lines that the clock holds at the first
request come first, and with `history=False` only the lines that come after the
first answer.

Every request asks again for the last eight lines that were given out. If the clock
restarted, those are not there or are other lines, or the numbers went back, and the
log is read again from its start: every line of it is given out as a line of the new
run, with no pause, also with `history=False`. A restart that leaves the same numbers
and the same last eight lines cannot be seen. That is rare once the clock knows the
time, as the lines start with it, but by the upstream description they start with
the seconds since the start before, which repeat. If the clock dropped lines between two requests, because the iterator waited
too long, the lines that are still there are given out and the others are lost: none
is invented. The next request is only sent when the consumer asks for a line after
those of a page were taken, so a slow consumer can lose lines the same way. Two
lines with the same text are two lines.

A failed connection (`ConnectionFailed`), a request that timed out
(`RequestTimeout`) and an answer that the clock is busy or not available (503,
`UnavailableError`, `DeviceBusyError`) are put up with, and the request is repeated
after `interval`, without the retries of the client. This goes on for
`reconnect_timeout` seconds from the first failure of a series, which an answer
ends. Then `RequestTimeout` is raised, with the last error as its cause and no line
in its message. A `reconnect_timeout` that is not more than `interval` raises it at
once at the first failure, and `None` waits for ever. Every other error, such as
`AuthenticationError`, `ForbiddenError`, `NotFoundError` or `InvalidResponseError`,
is raised at once.

The iterator is stopped with `break` and `close()` (`aclose()` for the asynchronous
one), or with `contextlib.closing` and `contextlib.aclosing`, or by cancelling the
task that consumes it, and nothing is left behind. An exchange that was on its way
when a task was cancelled can still end at the clock and keep the lock of the
asynchronous client until it ends, which is at most the timeout of a request.
`aclose()` from another task while the iterator waits for the clock raises
`RuntimeError`, as for every asynchronous generator.

```python
from contextlib import closing

with closing(clock.device.follow_logs(interval=0.5, history=False)) as lines:
    for line in lines:
        print(line)
```

```python
from contextlib import aclosing


async def show_the_log() -> None:
    async with aclosing(clock.device.follow_logs(reconnect_timeout=None)) as lines:
        async for line in lines:
            print(line)
```

Every line is private: by the upstream description it can hold the names of
networks, addresses, the host of the MQTT broker and the output of scripts, and the
lines on `awtrix-linux` held the host and port of the MQTT broker and the output of
scripts. The lines are left out of `repr` and
`str` of a `LogPage`, and so are its unknown keys, the logs of the library hold
none, and the messages of its errors show none. The hardware transport refuses
every request to a path that starts with `/api/v1/logs`, and no hardware test reads
the log.
On `awtrix-linux` a new program had an empty log, and lines came from an MQTT
client that was switched on with a host that did not exist, and from the output of
scripts. Seen there: the page and its numbers, `after` as described above, the
numbering that began at 0 again after a restart, and the iterator that went on
across a restart without repeating a line. Nothing was seen on a clock, and the
setup mode and the seconds since the start were not seen either.

### Script host (experimental)

**EXPERIMENTAL.** `script_host.status()` reads the status of the script host that
the clock is paired with, and returns a `ScriptHostStatus`. The route and its
answer follow the upstream description and may still change. It is not the field
`script_host` of `SystemConfig`, which holds the address that is set. The call
that acts with the pairing key, `script_host.act()`, is described under Actions
with the pairing key below.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    status = clock.script_host.status()
    status.mode  # "off" or "remote"
    status.host  # the address of the script host, empty without one
    status.link  # "off", "resolving", "notFound", "down" or "up"
    status.offers  # list[ScriptHostOffer]: name, address and port
    key = clock.script_host.status(include_secrets=True).key  # SecretStr | None
```

`mode` is `"off"` without a script host and `"remote"` with one. `link` is the
state of the connection to it. Both are plain texts, so that a new value of a
newer firmware does not break the reading. `offers` lists the script hosts that
announced themselves to the clock: by the upstream description at most 4, each
heard in the last 90 seconds. All four fields are required, and an answer that
lacks one, or holds one of another type, raises `InvalidResponseError` with a
message that shows no value.

The pairing key is in `key` only while `mode` is `"remote"`, the key is not empty
and `include_secrets=True` was given. It is a `SecretStr`: `repr`, `str` and the
dumps show a mask, the logs of the library and the messages of its errors hold
none, and `get_secret_value()` is the deliberate way to the text. An unknown key
of the answer that names a secret is hidden the same way, also in an offer.
`include_secrets` can only be given by keyword and must be a `bool`, or
`ValueError` is raised before a request is sent, with a message that names the
argument and never the value. With `False`, which is the default, the request has
no query. With `True` the query is `secrets=1`, which the INFO log of `httpx`
writes with the rest of the URL. That shows that the key was asked for, not the
key. The clock took every value of `secrets` as a yes, so `secrets=0` is never
sent.

The platform must be an `esp32`, an `esp32s3` or `linux`: for a `tc002`,
`UnsupportedFeatureError` is raised before the request is sent, and a platform
that is not known is let through. No capability flag is needed. A wrong login
raises `AuthenticationError`, and a busy clock (503) is asked again.

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked by
`tests/integration/test_script_host.py`:

- Before a pairing the answer was `{"mode": "off", "host": "", "link": "off",
  "offers": []}`, with these keys in this order, and the query `secrets` made no
  difference.
- After a pairing with `system.update`, `mode` and `host` changed at once, and
  `link` stayed `"off"` until the program was restarted. The upstream description
  says that the link is made at the start. After the restart, a host that does not
  resolve (`host.invalid:9` and `host.invalid`) gave `"notFound"` and a host that
  refuses the connection (`127.0.0.1:9`) gave `"down"`. With the scripts switched
  off and a host paired, `link` was `"off"`. After the pairing was removed, `mode`
  was `"off"` at once and `link` went back to `"off"` after the next restart.
  `offers` was empty in every state.
- The key that was set was read back with `include_secrets=True` and compared by its
  SHA-256, and it was absent without it. The clock gave it for `secrets=1`,
  `secrets=0`, an empty value and `secrets=true`, but not for `SECRETS=1`.
- A request for the key with an Origin header of another site, with `Sec-Fetch-Site` of
  `cross-site` or `same-site`, or with the origin `null` was answered with 403 and
  the code `forbiddenOrigin`, which raises `ForbiddenError`. The same requests
  without the query were answered with 200. The library sends neither header, so
  this is not expected in normal use.
- With the login switched on, a request without a login was answered with 401.
  `POST`, `PUT`, `PATCH` and `DELETE` were answered with 405, `HEAD` with 405 and no
  body, and a slash at the end and another case of the path with 404.

Not seen, and as the upstream description says: the values `"resolving"` and `"up"`
of `link`, a script host that is found, and so a non-empty `offers`. Nothing was
seen on a TC001, an ESP32 or a TC002. The hardware transport refuses every request
to a path that starts with `/api/v1/scripthost`, with every option, so no hardware
test reads the status. A check by hand with a real script host is in
[`docs/manual-checks.md`](https://github.com/harrtho/awtrixng/blob/main/docs/manual-checks.md),
and a short guide is in
[`docs/scripts.md`](https://github.com/harrtho/awtrixng/blob/main/docs/scripts.md).

#### Actions with the pairing key

**EXPERIMENTAL and low level.** `script_host.act(key, act, /, **fields)` sends
`POST /api/v1/scripthost/act` with the JSON body `{"act": act, ...fields}`, the
fields in the order in which they were given, and returns `None`. This is the
route that a script host uses to act for its scripts. The route follows the
upstream description and may still change. The library only sends what it is
given: the clock decides which acts and fields it knows, and nothing is checked
beyond what would break the request or show the key.

```python
import os

from awtrixng import AwtrixClient

# The pairing key is a secret. It is read from the environment here, and it is
# never written into code, a log or a note.
key = os.environ["SCRIPT_HOST_KEY"]

with AwtrixClient("awtrix.local") as clock:
    clock.script_host.act(key, "next")
    clock.script_host.act(key, "hold", hold=True)
    clock.script_host.act(key, "show", app="Time")
```

By the upstream description, these are the acts and their fields:

| `act` | Fields | Does |
| --- | --- | --- |
| `sound` | `script`, `action` (`play`, `effect`, `stop`, `stopMusic` or `release`), `sound` | plays or stops a sound for that script |
| `notify` | `script`, `notification` | shows a notification for that script |
| `next`, `previous` | none | moves the rotation on or back, and a hold stays |
| `show` | `app` | shows that app |
| `hold` | `hold` (`True` or `False`) | holds the rotation on the app shown, or lets it go |
| `restart` | `app` | gives the app its full time again, if it is shown |
| `press` | `app`, `button` (0 left, 1 select, 2 right) | does what the button does when no app takes it, if the app is shown |
| `endSession` | `id` | ends the app that was started from the device menu |

`key` is the pairing key, a `str` or a `SecretStr`, and `act` is the name of the
action. Both can only be given by position, so that every keyword is a field of
the body. A field cannot be called `act` or `key`. The key can be read with
`script_host.status(include_secrets=True)`.

The key is a secret. It is the only authentication of the request: it is sent as
`Authorization: Bearer <key>`, and the login of the client is not sent with it.
It is read once for the request and kept nowhere: it is not part of the body, an
attribute, a `repr`, a log record, or the message, cause or context of an error.
`TypeError` is raised for a `key` that is neither a `str` nor a `SecretStr` and
for an `act` that is no `str`. `ValueError` is raised for an empty key, a key
with a character other than visible ASCII (no space, line break or NUL), an empty
`act`, a field called `act` or `key` and a value that cannot be written as JSON,
with a message that names the argument and never the value. Nothing is sent then.

The clock must be paired with a script host, and the platform must be an `esp32`,
an `esp32s3` or `linux`: for a `tc002`, `UnsupportedFeatureError` is raised before
the request is sent, and a platform that is not known is let through. No
capability flag is needed. Before the first action, the library reads the
capabilities of the clock once, with the login of the client and not with the key.
A client that has only the pairing key and no login therefore gets
`AuthenticationError` from that read on a clock that is protected by a login,
before the action is sent. A busy clock (503) is asked again.

| Answer | Error | Seen on `awtrix-linux` |
| --- | --- | --- |
| 400 `invalidJson` | `BadRequestError` | a body that is no JSON, an empty body |
| 401 `unauthorized` | `AuthenticationError` | no key, a wrong key, a shorter key, another case of the scheme, a Basic login, two Authorization headers |
| 404 `notFound` | `NotFoundError` | a clock that is not paired, a pairing that was not followed by a restart, `show` of an unknown app, `endSession` of an unknown id |
| 405 `methodNotAllowed` | `ApiError` | a method other than `POST`, with the right key |
| 422 `validationFailed` | `InvalidValueError` | an `act` that is missing, empty or not known, a missing or wrong field, an `action` that is not known |

`restart` and `press` answer 200 and do nothing when the app is not the one that
is shown, by the firmware source; `awtrix-linux` answered 200 for an app that does
not exist. `notify` can also answer 400, 413, 422 and 507 by the firmware source.
What an action does on the display was not read back. Seen on `awtrix-linux`
1.3.0 only, after the pairing and a restart of the program, and checked by
`tests/integration/test_script_host.py`; nothing was seen on a TC001, an ESP32 or
a TC002. The hardware transport refuses every request that carries a Bearer
token. A check by hand is step 56 of
[`docs/manual-checks.md`](https://github.com/harrtho/awtrixng/blob/main/docs/manual-checks.md).

### Gamepad (experimental)

**EXPERIMENTAL.** `gamepad.state()` reads the two slots for Bluetooth controllers
and the phones that play through the clock, `gamepad.pair()` starts the search for
a controller, `gamepad.forget(slot)` forgets one, `gamepad.start_remote()` opens a
session for a phone that plays through the clock, `gamepad.stop_remote()` ends it,
and `gamepad.remote()` runs a session for the length of a block. The routes and their
answers follow the upstream description and may still change.

```python
from awtrixng import AwtrixClient, GamepadControls

with AwtrixClient("awtrix.local") as clock:
    state = clock.gamepad.state()  # GamepadState
    for device in state.devices:  # the slots 1 and 2
        device.id, device.state, device.name, device.address, device.player
    for remote in state.remotes:  # phones: session, name and player
        remote.session, remote.name, remote.player
    slot = clock.gamepad.pair()  # 1 or 2: where the controller will appear
    clock.gamepad.forget(slot)  # returns None
    session = clock.gamepad.start_remote("Phone", 2)  # GamepadRemoteSession
    session.port, session.player, session.session  # the token is a SecretStr
    clock.gamepad.stop_remote(session.session)  # returns None
    with clock.gamepad.remote("Phone", 2) as phone:  # starts and ends a session
        phone.send(GamepadControls(buttons=["A"], dpad=2))  # a datagram
        phone.release()
```

`state()` needs the capability flag `gamepad`. `devices` lists the slots, each with
its `id` (1 or 2), a `state` as plain text, a `name`, an `address` and a `player`,
which is `None` unless the controller is ready. `remotes` lists the phones with a
`session`, a `name` and a `player`, and is an empty list if the clock does not send
it. By the upstream description the states are `"unpaired"`, `"pairing"`, `"waiting"`,
`"connecting"` and `"ready"`. The state is a plain text, so that a new value of a
newer firmware does not break the reading. The types are strict, and an answer that cannot
be read raises `InvalidResponseError` with a message that shows no value, as names
and addresses identify the devices of people.

`pair()` and `forget()` need the capability flags `gamepad` and `ble`, otherwise
`UnsupportedFeatureError` is raised before the request is sent. No platform is
named. By the upstream description the clock searches for one minute after
`pair()`, and a second call during that time returns the same slot. The answer
must hold a slot of 1 or 2, or `InvalidResponseError` is raised. 409 with the code
`gamepadsFull` (`ConflictError`) says that both slots are taken, and 503 with the
code `unavailable` (`UnavailableError`) that Bluetooth is not running. Neither is
asked again, and a busy clock (`serviceBusy`) is. `forget()` returns `None`. By the
upstream description a slot that holds no controller is answered with success as
well, so nothing is checked beforehand. A `slot` that is no `int` (a `bool` is
none) or that is not 1 or 2 raises `ValueError` before anything is sent, with a
message that shows no value. A wrong login raises `AuthenticationError`.

`start_remote(name=None, player=None)` needs the capability flag `gamepadRemote`
and no platform. It returns a `GamepadRemoteSession` with the UDP `port`, the
`token`, the `player` and the number of the `session`. The `token` is a secret: it
is a `SecretStr` that `repr`, the dumps, the errors and the log never show, and
by the upstream description it is the only authentication of the datagrams of the
phone, which travel in clear. The call sends no datagram. A `name` is `None` or a
`str` of at most 32 characters, and a `player` is `None`, 1 or 2 and no `bool`,
otherwise `ValueError` is raised before anything is sent, with a message that
shows no value. By the upstream description a phone that asks for a player that
another phone plays takes it over. 503 with the code `unavailable`
(`UnavailableError`) is not asked again.

`remote(name=None, player=None, *, port=None, keepalive=False, interval=0.05)` is a
context manager (`with` on the client, `async with` on the asynchronous one). It
calls `start_remote`, opens a `GamepadSender` to the host of the client, and yields
a `GamepadSession` whose `send(controls)` and `release()` send the datagrams of
`GamepadControls`. Leaving the block closes the sender and then calls
`stop_remote`; a 404 there is ignored, as a session that timed out is gone, and any
other error is raised. An error of the closing or of `stop_remote` replaces an
exception that is in flight in the block, which stays as its `__context__`. `port`
replaces the port of the answer, which a published port of a container needs. The
token is a secret and travels in clear, so the datagrams should stay on a network
that is trusted.

The datagram is 32 bytes: the version 1, the 16 bytes of the token, a sequence, the
mask of the buttons, the D-pad, two sticks and two triggers. `GamepadControls`
takes `buttons` as `GamepadButton` values, as their names (`"A"`, `"START"`, in
ASCII only) or as a mask, `dpad` from -1 (released) to 7, and the sticks (`lx`,
`ly`, `rx`, `ry`) and triggers (`lt`, `rt`) from 0 to 255, with 128 for a stick in
the centre. `encode_controls(token, sequence, controls)` gives the bytes without
sending them. By the upstream description a clock accepts a datagram only if it is
exactly 32 bytes long, starts with 1, holds the token of a session, and has a
sequence higher than the one before; lower or equal ones are ignored. On
`awtrix-linux` a first datagram of a session with a high sequence, and one with 0,
was accepted, which the upstream text does not mention. Anything else is dropped
without an answer. The sequence of a sender counts up from 1 and is
never reused or wrapped, so `GamepadSendError` is raised after 4294967295
datagrams.

Nothing is sent in the background: by the upstream description the clock ends a
session a second after the last datagram, so the block sends whenever the controls
change and at least every 100 ms. UDP gives no feedback, so a lost datagram, a
session that ended and a token that is wrong all pass silently, and
`gamepad.state().remotes` is the way to see whether the clock lists the session.
`stop_remote` for a session that timed out is answered with 404. The datagrams go
over IPv4 only, to one resolved address (a multicast, the broadcast and the
unspecified address are refused with `GamepadSendError`), and the host is resolved
once, so a new session is needed after the address of a clock changed.
`GamepadSender` and `AsyncGamepadSender` can be used without a session, with the
host, the port and the token of one; `AsyncGamepadSender` is opened with `open()`
or `async with`, and resolves the host without blocking the loop.

With `keepalive=True` (and an `interval` of 0.005 to 0.1 seconds, 0.05 by
default) one daemon thread, or one task with the asynchronous classes, sends the
last controls again, so that a block that sends only when the controls change keeps
the session. It is off by default, as nothing runs in the background otherwise. The
repeated datagrams use sequence numbers as well, which last about 248 days at
0.005 seconds. While the keepalive runs, the last controls stay held on the clock
for as long as the sender lives: a program that stalls, or a block that waits for
something else, leaves a button pressed. The way out is `release()` as soon as the
controls are no longer wanted, and then the end of the block (or `close()`), which
stops the keepalive and ends the session. A sender that is dropped without
`close()` is closed when it is collected, but when that happens is up to the
interpreter. An error of the thread or task, such as a sequence that is used up, is
kept and raised by the next `send` or by `close()`.

Every wrong argument raises `ValueError` before anything is sent, with a message
that shows neither the token nor the host: see the table of refused values.

`stop_remote(session)` needs the same flag and returns `None`. A `session` that is
no `int` (a `bool` is none) or not between 1 and 4294967295 raises `ValueError`
before anything is sent, with a message that shows no value. A session that is
unknown or ended is answered with 404 (`NotFoundError`): a session ends by itself
about a second after the last datagram.

Seen on `awtrix-linux` 1.3.0 in containers of their own, and checked by
`tests/integration/test_gamepad.py` and `tests/integration/test_gamepad_remote.py`:

- The program reported `gamepad` and `gamepadRemote` and no `ble`. The state was
  `{"devices": [...], "remotes": []}` with two devices, `id` 1 and 2, each
  `"unpaired"` with an empty name and address and a `player` of `None`. The query
  made no difference.
- `POST`, `PUT`, `PATCH`, `DELETE` and `HEAD` were answered with 405 and `allowed:
  GET`, `OPTIONS` with 204, and a slash at the end and another case of the path with
  404.
- With the login switched on, a request without a login or with a wrong one was
  answered with 401, and the right login with 200.
- A phone that registered through `POST /api/v1/gamepad/remote` was listed in
  `remotes` with its name, `"Phone"` if it gave none, and its player, and the entry
  was gone when the state was read two seconds later. A second phone of the same
  player replaced the first. A player of 3 was answered with 400 and the code
  `invalidPlayer`.
- `POST /api/v1/gamepad/remote` without a body and with `{}` were answered alike,
  with the port 4214 (the port inside the container), a token of 32 hexadecimal
  digits, a player and a session. Names of 32 characters were taken, also with
  letters that are no ASCII and with characters of four bytes, and 33 were answered
  with 400 and the code `invalidName`, as was a name that was no text. A player
  that is not 1 or 2, also `"1"`, `1.0` and `true`, was answered with 400 and the
  code `invalidPlayer`.
- Datagrams sent to the published UDP port of the container every 80 ms kept the
  session listed, and it was gone about a second after the last one (0.93 s in one
  run). A session that got no datagram at all was gone after about a second as well.
  A datagram with another token, with a sequence that was not higher, of 31 or 33
  bytes, or with the version 2 did not extend the session. A second phone of the
  same player replaced the first, and datagrams with the token of the first did not
  list it again.
- `DELETE /api/v1/gamepad/remote/{session}` answered `{"ok":true}` for a live
  session, which was no longer listed, and datagrams with its token afterwards did
  not list it again. The same call was answered with 404 and the message `no such
  session` when it was repeated, and for a session of 0, with a leading zero, of 11
  digits, above 4294967295, `-1` and a text. `GET`, `PUT`, `PATCH` and `DELETE` on
  `/api/v1/gamepad/remote` were answered with 405 and `allowed: POST`, and `GET`,
  `POST`, `PUT` and `PATCH` on a session with 405 and `allowed: DELETE`.
- With the scripting switched off and the program restarted, the flags `gamepad`
  and `gamepadRemote` were gone and the route was answered with 404.
- Without `ble`, `POST /api/v1/gamepad/pair` and `DELETE /api/v1/gamepad/{id}` were
  answered with 404 for every id that was tried, among them 1, 2, 3, 0, -1 and a
  text. In an integration test a transport set `ble` to true in the answer to the
  capabilities, and the library raised `NotFoundError`; by the upstream
  description the routes exist only with `ble`. So no search, no slot, no 409, no
  503 and no forgotten controller was seen.

Not seen, and as the upstream description says: the states `"pairing"`, `"waiting"`,
`"connecting"` and `"ready"`, a name, an address and a player, the answer of a
pairing, 409 `gamepadsFull`, 503 `unavailable` and the answer of forgetting a slot.
Also not seen: what a button, a stick or a trigger does to the player, which
button of a phone is which bit, and 503 `unavailable` of `start_remote`. Nothing
was seen on a TC001, a TC002, with a real controller or with a phone. The hardware
transport refuses every request to a path that starts with `/api/v1/gamepad`, with
every option, so no hardware test reads the state, starts a search, forgets a
controller or opens a session. A check by hand on a TC002 is in
[`docs/manual-checks.md`](https://github.com/harrtho/awtrixng/blob/main/docs/manual-checks.md),
and the findings are in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### MQTT TLS (experimental)

**EXPERIMENTAL.** `mqtt_tls.state()` reads which authorities the clock trusts for
its MQTT broker, `mqtt_tls.set_ca(pem)` makes the certificates of a PEM text the
only ones it trusts, and `mqtt_tls.delete_ca()` removes them again. The routes and
their answers follow the upstream description and may still change.

```python
from pathlib import Path

from awtrixng import AwtrixClient, SystemUpdate

with AwtrixClient("awtrix.local") as clock:
    state = clock.mqtt_tls.state()  # MqttTlsState
    state.ca  # "public", "uploaded" or "unusable"
    state.pending  # the SHA-256 of a refused broker, or None
    clock.mqtt_tls.set_ca(Path("broker-ca.pem").read_text())  # the new state
    if state.pending:  # or trust the broker by its fingerprint
        clock.system.update(SystemUpdate(mqtt_tls_pin=state.pending))
    clock.mqtt_tls.delete_ca()  # back to the public authorities
```

`ca` is a plain text. `"public"` is the state without an upload, `"uploaded"` says
that a CA was stored, and `"unusable"` that a stored CA cannot be read. `pending`
is `None` or the fingerprint (64 lower case hexadecimal digits) of the certificate
of a broker that the clock refused, because no authority vouched for it. It is the
value that the key `mqttTlsPin` of the system configuration takes, which is
`mqtt_tls_pin` of `SystemUpdate`, so that a broker can be trusted by its
fingerprint instead of by an authority. Both keys are required, the types are
strict, and an answer that cannot be read raises `InvalidResponseError` with a
message that shows no value, as the fingerprint identifies the broker.

By the upstream description an upload replaces the public authorities and a pinned
fingerprint from the next attempt to connect on, without a restart, so that the
clock trusts only the uploaded authority for the broker. Only the MQTT trust
changes, the access by HTTP does not. A wrong authority stops the MQTT connection
until another one is uploaded or `delete_ca()` is called. The clock never returns
what was uploaded, so the library cannot undo an upload or a deletion, and the
text of an earlier upload has to be kept by the caller. `set_ca` can be repeated
with the same text. By the upstream description `delete_ca` also removes a stored
CA that cannot be read, and without an upload the clock answers with the same
state.

All three methods need the capability flag `mqttTls`, with no platform named, and
raise `UnsupportedFeatureError` before the request is sent without it. The
upstream pages mark the routes for the TC002 only, and `awtrix-linux` reports the
flag. A wrong login raises `AuthenticationError`, and a busy clock (`serviceBusy`)
is asked again.

The text of `set_ca` is sent as it is. It holds one or more certificates in PEM
form: a line `-----BEGIN CERTIFICATE-----` (or `-----BEGIN X509 CERTIFICATE-----`),
lines after it that hold base64 and white space only, with at least one character
of base64, and a line `-----END CERTIFICATE-----` with the same label, both markers
at the start of their line. Text before and after a block, a bundle and CRLF line
ends are allowed. A private key is refused, which is every text that holds
`PRIVATE KEY` in upper, lower or mixed case, because `awtrix-linux` took and
stored a private key that stood beside a certificate, also one whose text was in
lower case, and none should be sent to a clock. Whether a block is a certificate
is left to the clock. `ValueError` is raised before anything is sent,
and with a message that never shows the text, for a text that is no `str`, holds a
lone surrogate, is empty or only white space, has more than 65536 bytes in UTF-8,
holds a private key or holds no block. The text is never part of an exception, a
log or the representation of a request. The errors of the clock are the usual
ones: 422 (`InvalidValueError`, the field `certificate`) for a text that is no
certificate for it, and 507 (`InsufficientStorageError`, not `NotPersistedError`)
if the clock could not save the change, which then keeps the stored authority.

Seen on `awtrix-linux` 1.3.0 in containers of their own, and checked by
`tests/integration/test_mqtt_tls.py`:

- The program reported `mqttTls`, also after its scripting was switched off. The
  state was `{"ca": "public", "pending": null}` without an upload, and the query
  made no difference. `POST`, `PUT`, `DELETE` and `PATCH` of the state were
  answered with 405 and `allowed: GET`, `GET`, `POST` and `PATCH` of the CA with
  405 and `allowed: PUT, DELETE`, and a slash at the end, another case and the
  prefix `/api/v1/mqtt` with 404. A request without a login or with a wrong one was
  answered with 401 when the login was on.
- An upload was answered with the state `"uploaded"`, a second one replaced the
  first, and the upload was still there after a restart. The program kept it in a
  file of its data folder, which is replaced by an upload and removed by a
  deletion, also a second one. A stored file that cannot be read gave `"unusable"`
  after a restart, and an upload or a deletion made it `"uploaded"` or `"public"`.
- A refused text left the state and the stored file as they were. 422 named the
  field `certificate` with `expected a PEM string` for a missing key, a value that
  is no text and an empty text, with `invalid certificate` for white space, a text
  that is no certificate, a block on one line, spaces for line ends, the label
  `TRUSTED CERTIFICATE`, an empty block, a body of line ends only, a character that
  is no base64, a marker that did not start its line, markers with different labels
  and a private key alone, and with `at most 65536 bytes` for a text of 65537 bytes,
  which counts bytes and not characters. The text of 65536 bytes was taken.
- A bundle, text before and after a block, CRLF line ends, white space after a
  marker, the labels `CERTIFICATE` and `X509 CERTIFICATE`, a certificate that is no
  authority, an expired one, one that is not yet valid and a text with NUL were
  taken. A bundle whose first block was no certificate was refused with 422, and
  one whose second block was none was taken. A private key that stood beside a
  certificate was taken and stored, also one whose text was in lower case, which
  is why the library refuses any.
- 400 `invalidJson` for a body that is no JSON, 415 for the content types
  `text/plain` and `application/x-www-form-urlencoded`, and 507 `not saved` for an
  upload or a deletion when the folder could not be written. A body without a
  content type was taken.
- The system configuration took `mqttTlsPin` as 64 lower case hexadecimal digits
  and answered 422 `expected 64 lowercase hex digits` for anything else. The flag
  `mqttTls` of the system configuration is the setting of the connection, which is
  another one than the capability flag.
- A second container that shared the network of the program, with a TLS server of
  its own certificate, made the program show the SHA-256 of that certificate as
  `pending` once it was told to connect to it. `pending` went to `None` after the
  fingerprint was set as the pin, came back after the pin was cleared, and went to
  `None` after the certificate, or another CA, was uploaded. It came back after a
  deletion of the CA. No successful MQTT session was seen.

Not seen, and as the upstream description says: the routes on a TC002, that the
clock then trusts only the uploaded authority for a broker that it connects to, a
successful MQTT session with an uploaded CA, and what a clock answers for a text
that `awtrix-linux` took. Nothing was seen on a TC001 or a TC002. The hardware
transport refuses every request to a path that starts with `/api/v1/mqtt`, with
every option, so no hardware test reads or changes the trust. A check by hand on a
TC002 is in
[`docs/manual-checks.md`](https://github.com/harrtho/awtrixng/blob/main/docs/manual-checks.md),
and the findings are in
[`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md).

### Voice assistant (experimental)

**EXPERIMENTAL.** `voice.state()` reads the state of the voice assistant, and
`voice.update(update)` changes its settings with a `VoiceUpdate`, and
`voice.start()` starts it as if the knob of the clock were held. The routes and
their answers follow the upstream description, were not seen on a TC002, and may
still change.

```python
from awtrixng import AwtrixClient, VoiceUpdate

with AwtrixClient("awtrix.local", allow_web_ui_routes=True) as clock:
    state = clock.voice.state()  # VoiceState
    state.state  # "ready", "listening", ...
    state.config.assistant  # "off", "ha" or "app:<name>"
    clock.voice.update(VoiceUpdate(assistant="ha", wake_word=True))
    state = clock.voice.state()  # update() returns nothing
    clock.voice.start()  # the clock listens, so the microphone is open
```

`state()` needs no option. `update()` and `start()` act like the web page of the
clock, by the upstream description, so the client must have been created with
`allow_web_ui_routes=True`: otherwise `WebUiRoutesDisabledError` is raised before
anything is sent. `state()`, `update()` and `start()` all need the capability flag
`voice`, with no platform named, and raise `UnsupportedFeatureError` before the
request is sent without it. The state names the address of Home Assistant, the
device, the pipelines and the apps of a home, so `repr` leaves them out, and an
answer that cannot be read raises `InvalidResponseError` with a message that
shows no value.

A `VoiceUpdate` sets only the fields that are given, and at least one. Every
limit below is the upstream description, which the library checks before
anything is sent; the clock judges the rest.

- `assistant` is `"off"`, `"ha"` or `"app:<name>"` with a name of 1 to 32 ASCII
  letters, digits, `_` or `-` that is not `active`, `next`, `previous` or
  `order`. `enabled` sets `assistant` to `"ha"` for `True` and to `"off"` for
  `False`, and when both are given, `assistant` counts.
- `wake_word` is a `bool`, `wake_sensitivity` is `"low"`, `"normal"` or
  `"high"`, and `wake_cutoff` is a number from 0.3 to 0.99. `wake_cutoff=None`
  is sent as `null` and removes the cutoff, so that `wake_sensitivity` counts
  again. It is the only field that takes `None`.
- `url` has at most 512 characters, `pipeline` at most 128 and `device` at most
  64 ASCII letters and digits, and each can be empty. `url`, `pipeline` and
  `token` hold printable ASCII characters without a backslash. The clock judges
  whether `url` is an address only, without a path and without a user name, and
  answers 422 for the field `url` otherwise.
- The whole body has at most 8192 bytes, otherwise `PayloadTooLargeError` is
  raised before anything is sent.

The `token` is a secret. It is held as a `SecretStr`, masked in `repr`, `str` and
dumps, and written only into the body of the request. It has 1 to 4096
characters. An empty `token` is refused, as the clock takes it as a command to
delete the stored token: `clear_token=True` is the way to do that, and it cannot
be given together with a `token`. By the upstream description a new `url` that
differs in host, port or scheme from the stored one needs the `token` in the same
update, otherwise the clock answers 422 for the field `token` and saves nothing.
The state never holds the token, only `config.token_set`.

A `ValidationError` of a `VoiceUpdate` shows no value, the `token` included. Its
messages name fields and limits, and `errors()` and `json()` hold a mask as the
`input` of every error, so that only the `loc` and the `type` tell what was
wrong. This holds for the constructor, assignments, `model_copy(update=...)`,
`model_validate`, `model_validate_json` and `model_validate_strings`, the last
two also for text that is not valid JSON or not valid UTF-8. Not covered:
`pydantic.TypeAdapter(VoiceUpdate).validate_json` and a parent model that
embeds the update, with malformed JSON text, as that fails before any validator
runs; `model_construct` validates nothing and keeps a plain `str` for the token,
so `repr` and `str` show it, while `model_dump` and `model_dump_json` show a
mask. An error that an answer of the clock raises carries the
message of the clock as it was sent.

`update()` returns nothing, and the state that the clock holds afterwards is read
with `state()`. The clock answers 409 with the code `voiceUnavailable` to
`start()` if nothing was started, such as while the assistant is off, not
connected or busy, which raises `ConflictError` and is not asked again. By the
upstream description it opens the microphone, plays sound, and starts Home
Assistant Voice or opens the app that `assistant` names, so it has an effect
that can be heard and seen on the clock.

A plain `awtrix-linux` container did not report the flag `voice`, and a request
to the routes, also one with the headers of the web page, was answered with 404
and the code `notFound`. Nothing else about the voice assistant was seen, and
nothing on a TC002. The hardware transport refuses every request to a path that
starts with `/api/v1/voice`, with every option.

### Speech voice (experimental)

**EXPERIMENTAL.** `speech.voice()` reads the voice pack that the clock speaks
with, `speech.upload_voice(source)` replaces it with a pack of your own, and
`speech.delete_voice()` removes the uploaded pack so that the built-in one is used
again. All three return a `SpeechVoice`. The routes and their answers follow the
upstream description, were not seen on a TC002, and may still change.

```python
from pathlib import Path

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    voice = clock.speech.voice()  # SpeechVoice
    voice.name, voice.language, voice.version  # None when there is no pack
    voice.uploaded  # False for the built-in pack
    voice.max_bytes  # the largest pack that the clock takes
    clock.speech.upload_voice(Path("voice.atts"))  # a path, or the bytes of a pack
    clock.speech.delete_voice()  # the built-in pack again
```

`name` and `max_bytes` are always part of a `SpeechVoice`, and `name` is `None`
when the clock has no pack, in which case the clock gives only `max_bytes` by the
upstream description. `language`, `version`, `size_bytes` and `uploaded` are `None`
when the clock leaves them out; nothing is filled in for them, and a `version` of
`""` is kept. An answer that cannot be read raises `InvalidResponseError` with a
message that shows no value.

`upload_voice` takes a path (`str` or `os.PathLike`) or the pack itself as
`bytes`, `bytearray` or `memoryview`; a `str` is always a path, never the content.
The pack is sent as a multipart file in the field `voice`, with the file name
`"voice.atts"`, and nothing about its content is checked here. A body of more than
2 MiB, counted with its multipart framing, raises `PayloadTooLargeError` before it
is sent, and a file is read for at most one byte more than that. By the upstream
description the clock takes a pack of 1 to 2000000 bytes and a request of at most
2 MiB, so the limit that `max_bytes` reports is the one that counts. The body is
built in memory, so a pack read from a path or `bytes` is held twice, and a
`bytearray` or `memoryview` three times, which is up to about 2 MiB for each copy.
`ValueError` is raised for empty data, a `memoryview` that is not one-dimensional
and a source of another type, with a message that shows neither the path nor the
data. A missing file raises `FileNotFoundError` and a directory
`IsADirectoryError`.

By the upstream description a pack that the clock cannot read is answered with 400,
the code `validationFailed` and a message that says why (`BadRequestError`), a body
that is too large with 413 (`PayloadTooLargeError`), and a pack that does not fit in
the storage with 507 (`InsufficientStorageError`); 500 (`ApiError`) means that the
clock could not store or remove the file. A busy clock (503) is asked again with the
same bytes. A request that times out is never asked again, and the pack may have
been stored all the same. The longer `upload_timeout` of the client applies.

No confirmation is asked for. By the upstream description an uploaded pack replaces
an uploaded one that is already there, the new voice speaks from the next speech
on, and `delete_voice()` also answers 200 when nothing was uploaded, so that it
can be repeated. The pack is kept by the clock across restarts and updates. The
calls do not speak.

The platform of the clock must be `tc002`: `UnsupportedFeatureError` is raised
before the request is sent for `esp32`, `esp32s3` and `linux`, and a platform that
is not known sends the request. No capability flag is asked for, as the clock
reports none for it. By the upstream description the route exists only on a clock
with a speaker, and the clock answers 404 without one, which raises
`NotFoundError`.

A plain `awtrix-linux` container reported the platform `linux`, and a `GET`, a
`PUT`, a `DELETE` and a `POST`, the last with a multipart or a raw body, were
answered with 404 and the code `notFound`. A container that was started with the
board `tc002` stopped at once with the message "Display startup failed: open TC002
SPI: No such file or directory". Nothing else about the speech voice was seen, and
nothing on a TC002. The hardware transport refuses every request to a path that
starts with `/api/v1/speech`, with every option.

### Activation (experimental)

**EXPERIMENTAL.** `activation.get()` reads the answer to the question whether the
clock may be counted, and `activation.set(consent)` answers it. Both return an
`Activation`. The routes and their answers follow the upstream description, were
not seen on a TC002, and may still change.

**`activation.set(True)` makes the clock report to a third party, and by the
upstream description a report that was sent cannot be taken back.** No
confirmation is asked for: the call is the decision, and nothing in this library
undoes it.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    answer = clock.activation.get()  # Activation
    answer.consent  # True, False, or None while the question is unanswered
    clock.activation.set(False)  # the clock does not report
```

`consent` is always part of an `Activation`, and it is `None` while the question is
unanswered, which is not `False`. A missing key or a value that is no boolean raises
`InvalidResponseError` with a message that shows no value. `set` takes exactly
`True` or `False`: `1`, `0`, `"true"`, `None` and a NumPy boolean raise `ValueError`
before anything is sent, with a message that names the type and never the value.

By the upstream description the question is the one that the web UI asks as **Help
AWTRIX**, and it serves to count the clocks that run AWTRIX NG. With `True` the
clock sends one code to the AWTRIX Hub as soon as it is online, normally right
after the answer, and it tries again later by itself if the Hub cannot be reached.
The code is made from an identifier of the clock and cannot be turned back into it,
and no name, account, Wi-Fi detail, location, setting or usage data is sent. With
`False` nothing is sent, and a report that was not sent yet is stopped. A report
that was sent stays sent. A factory reset deletes the answer, and the web UI asks
again; a clock that reports again after a factory reset still counts once. No
feature of the clock depends on the answer.

By the upstream description the clock answers 422 with the code `validationFailed`
to a body that holds no boolean (`InvalidValueError`) and 507 with the code
`insufficientStorage` if the answer could not be saved (`InsufficientStorageError`,
which is not a `NotPersistedError`). A busy clock (503) is asked again with the
same body, which is safe as the answer is set and not added.

The clock must report the capability flag `activation`, otherwise
`UnsupportedFeatureError` is raised before the request is sent, and no platform is
named. By the upstream description the routes exist only while the flag is true, and
the clock answers 404 otherwise, which raises `NotFoundError`.

A plain `awtrix-linux` container reported the platform `linux` and no flag
`activation`, and a `GET`, a `PUT` with `{"consent": false}`, a `POST` and a
`DELETE` were answered with 404 and the code `notFound`. The library raised
`UnsupportedFeatureError` for `get` and `set(False)` and sent only the request for
the capabilities. A program that was started with `--activation-id` and no
`--supervisor-fd` wrote an error and exited with the status 2, and one that was
started with a `--supervisor-fd` that is no supervisor channel did the same. No
supervisor channel was available, so the routes could not be probed and their
answers were not seen. Nothing was seen on a TC002. No test and no probe sent a
`consent` of `true` to any clock or container, and the hardware transport refuses
every request to a path that starts with `/api/v1/activation`, with every option.

### Script sign-in (experimental)

**EXPERIMENTAL.** A script can declare an `@oauth` line, and the clock then signs
it in with an OAuth provider. `oauth.list()` and `oauth.get(name)` read the
state of the sign-ins, `oauth.set_client(...)` saves the client ID and the
client secret that the provider gave, `oauth.start(name)` returns the address
of the page of the provider, `oauth.finish(name, code=..., state=...)` hands
the answer of the provider to the clock, and `oauth.sign_out(name)` takes the
tokens away. The routes and their answers follow the upstream description,
were seen on `awtrix-linux` only, were not seen on a TC002, and may still
change.

**The address that `start` returns and the `code` and `state` that `finish`
takes are secrets of the sign-in.** They are never part of an error, of `repr` or
of a log record here, and they must not be logged, shown to others or kept
longer than the 10 minutes that a started sign-in lasts. `start`, `finish`,
`set_client` and `sign_out` act like the web page of the clock and need a client
that was made with `allow_web_ui_routes=True`; without it
`WebUiRoutesDisabledError` is raised before anything is sent. No confirmation
is asked for, as the option is the decision. `finish` is the one call that makes
the clock send a request of its own: by the upstream description it exchanges
the code with the token address of the script.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local", allow_web_ui_routes=True) as clock:
    answer = clock.oauth.list()  # OAuthList
    answer.redirect_uri  # to be entered as the redirect address at the provider
    status = clock.oauth.get("my-script")  # OAuthStatus
    status.state  # "signedOut", "pending", "signedIn" or "error"

    clock.oauth.set_client("my-script", client_id="...", client_secret="...")
    address = clock.oauth.start("my-script")  # open it in a browser

    # The provider sends the browser to the redirect address with a code and a
    # state in it. Both are handed to the clock as they stand.
    clock.oauth.finish("my-script", code="...", state="...")
    clock.oauth.get("my-script").state  # read again: nothing waits for it

    clock.oauth.sign_out("my-script")  # the client ID and the secret are kept
```

The flow has four steps.

1. The provider is told the redirect address. `oauth.list().redirect_uri` is the
   address that the provider has to send the browser back to, and it is entered
   as the redirect address of the client at the provider. On `awtrix-linux` it
   was an `https` address of the project and not one of the clock.
2. `set_client` saves the client ID and, for a script without `pkce`, the client
   secret. Fields that are left out keep their value. A secret that is given
   replaces the saved one. `clear_secret=True` removes it, and an empty
   `client_secret` is refused, as the clock would keep the saved secret for it. A
   client ID that differs from the saved one drops the tokens and the last error.
3. `start` returns the address of the page of the provider, which has to be
   opened in a browser. By the upstream description it holds the client ID, the
   redirect address and a state that names the Origin that the request sent,
   the name of the script and a random value. It is valid for 10 minutes, and a
   second `start` replaces it, so that the state of the earlier address is no
   longer taken.
4. After the person has agreed at the provider, the browser is sent to the
   redirect address, and the address bar shows the `code` and the `state` as
   query parameters. They are copied as they stand and handed to `finish`, within
   the 10 minutes. By the upstream description the clock checks the state first
   and answers 422 with the message `sign-in expired or unknown` for one that is
   not the pending state (`InvalidValueError`), and 422 with `invalid code` for a
   code that is empty, longer than 2048 characters or not printable ASCII. It
   answers 202 and then exchanges the code with the provider in the background.

Nothing waits for the exchange. `finish` returns once the clock has taken the
code, and `oauth.get(name).state` is read again to see where the sign-in is: by
the upstream description `"pending"` while the code is exchanged, then
`"signedIn"`, or `"error"` with the reason in `error`. `sign_out` clears the
tokens and a sign-in that is pending, and the clock answers the same for a
script that was not signed in.

Each string that is sent is a `str` that can be written as UTF-8, is not empty
and has at most 4096 bytes, and the whole body has at most 8192 bytes, as far as
the upstream description limits them. Anything else raises `ValueError` or
`PayloadTooLargeError` before the request is sent, with a message that names the
field and never the value. The clock is stricter for some fields, such as a
client ID of at most 256 and a secret of at most 512 printable ASCII
characters, and answers 422 `invalid client id` or `invalid client secret` for
the rest. A `client_secret` can be a `str` or a `SecretStr`, and it is shown as
a mask in `repr`. The client ID is left out of the `repr` of an `OAuthStatus`,
and the clock never returns the client secret or a token: `client_secret_set`
only says that a secret is saved.

The clock must report the capability flag `oauth` and have the platform `tc002`
or `linux`, otherwise `UnsupportedFeatureError` is raised before the request is
sent. By the upstream description the flag is true only while scripting is on.
An ESP32 or ESP32-S3 clock that is paired with a script host reports the modules
of the script host in its capabilities, `oauth` included, but has none of the
routes itself, so `UnsupportedFeatureError` is raised there before the request
is sent. A script without an `@oauth` line is answered with 404
(`NotFoundError`), which makes the next call read the capabilities again. A
script whose line cannot be used is listed with `invalid` set, and the clock
answers 422 with `no @oauth line` to a change or a start for it.

A plain `awtrix-linux` container reported `oauth` as true while scripting was on,
and no such flag after a restart with scripting off, when every route was
answered with 404. It answered the list and the read with 200 and
`Cache-Control: no-store`, and a made up client ID with the host `.invalid` in
the line was accepted, returned in the next read, and used in the address of
`start`. **Such a container could not save a client, however: every valid
`set_client` was answered with 422 and the message `storage failed`**, because
the private store of the program lies beside its data folder, which was not
writable. A container that was started with a data folder below a folder that the
program could write to saved the client. Whether a saved client survives a
restart of the program was not observed. Nothing was seen on a TC002, and a real
provider and a real code were never used. The hardware transport refuses every
request to a path that starts with `/api/v1/oauth`, with every option.

### API keys (experimental)

**EXPERIMENTAL.** A script can declare the API keys that it needs with `@secret`
lines, for example `# @secret api_key label="API key" hosts=api.example.com`. A
key has a name, a label and a help text for the person who types it in, and the
`hosts` that it may be sent to. The value is saved on the clock and is used by
the script. `secrets.list()` names the scripts that declare keys,
`secrets.get(name)` describes the keys of one script, `secrets.set(name, values)`
saves values and `secrets.delete(name, key)` erases one. The routes and their
answers follow the upstream description, were seen on `awtrix-linux` only, were
not seen on a TC002, and may still change.

**The values are secrets, and the clock never returns one.** On `awtrix-linux`
no route returned a value, and neither did the source of a script or the log of
the program: `secrets.get` only says per key whether a value is saved
(`is_set`). A value is typed in by a person, and a program that holds one has to
keep it safe. Here a value is written to the body of the request and nowhere
else: it is never part of an error, of `repr` or of a log record. `set` and
`delete` act like the web page of the clock and need a client that was made with
`allow_web_ui_routes=True`; without it `WebUiRoutesDisabledError` is raised
before anything is sent. No confirmation is asked for, as the option is the
decision. **An erased value cannot be brought back and has to be typed in
again**, which is what `delete` and a value of `""` do.

```python
from getpass import getpass

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local", allow_web_ui_routes=True) as clock:
    clock.secrets.list()  # ["my-script", ...]: the scripts with @secret lines
    status = clock.secrets.get("my-script")  # SecretStatus
    for key in status.keys:
        key.key, key.label, key.help, key.hosts, key.is_set
    status.invalid  # why the lines cannot be used, else None

    # The person who owns the key types it in.
    clock.secrets.set("my-script", {"api_key": getpass("API key: ")})

    clock.secrets.set("my-script", {"api_key": ""})  # erases the key again
    clock.secrets.delete("my-script", "api_key")  # the same, can be repeated
```

How the keys behave:

- `values` of `set` maps the names of keys to a `str` or a `SecretStr`. A key that
  is not named keeps its value, and a key that the script does not declare is
  answered with 422 (`InvalidValueError`). The clock saves nothing if it refuses
  any key or value of a request.
- A key is 1 to 24 ASCII letters, digits or underscores and does not begin with a
  digit. A value is text of at most 512 bytes as UTF-8 without a control
  character (below U+0020, or U+007F). The body has at most 16384 bytes by the
  upstream description. Anything else raises `ValueError` or
  `PayloadTooLargeError` before the request is sent, with a message that names
  the argument and never a name, a key or a value.
- The `hosts` rule. By the upstream description a script is given a key only for
  requests to the hosts of its line, 1 to 8 of them. A changed `hosts=`, a
  renamed or removed key line and a mistake in any `@secret` line of the script
  erase its keys, and a new label or help text keeps them. This was seen on
  `awtrix-linux`, where a changed `hosts=`, a renamed key and a line that was not
  valid each left the key without a value, and a new label or help text kept it.
- While the lines of a script cannot be used, `get` answers with `invalid` and no
  `keys`, and `set` and `delete` are answered with 422 and the reason. A script
  without an `@secret` line, and a name that no script has, are answered with 404
  (`NotFoundError`), which makes the next call read the capabilities again.
- By the upstream description the keys are not part of a backup of the clock.

The clock must report the capability flag `secret` and have the platform
`tc002` or `linux`, otherwise `UnsupportedFeatureError` is raised before the
request is sent. By the upstream description the flag is true only while
scripting is on. An ESP32 or ESP32-S3 clock that is paired with a script host
reports the modules of the script host in its capabilities, `secret` included,
but has none of the routes itself, so `UnsupportedFeatureError` is raised there
before the request is sent.

A plain `awtrix-linux` container reported `secret` as true while scripting was
on, and no such flag after a restart with scripting off, when every route was
answered with 404. It answered the list and the read with 200 and
`Cache-Control: no-store`. **Such a container could not save a value, however:
every valid `set` was answered with 422 and the message `storage failed`**,
which by the upstream source is because the private store of the program lies
beside the data folder, which was not writable. A container that was started
with a data folder below a folder that the program could write to saved the
values, and a saved value was still there after a restart of the program.
Nothing was seen on a TC002, and no real key and no real host was used. The
hardware transport refuses every request to a path that starts with
`/api/v1/secrets`, with every option.

### Waiting until the clock is online

`device.wait_until_online()` polls `GET /version` until the clock answers, and
returns the version as text. It is meant for the time after a restart, when the
clock is away for a while. All three arguments are keyword-only and in seconds:
`timeout` (default 120) is the target for the whole wait, `interval` (default 1)
is the pause between two attempts, and `wait_for_offline` (default 0) is
explained below. `device.reboot()` restarts the clock, see "Restarting the clock"
above, and is the usual way to start the restart that is waited for.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.device.reboot()
    version = clock.device.wait_until_online(
        timeout=60, interval=0.1, wait_for_offline=2
    )
    print(version)
```

The short `interval` is for `awtrix-linux`, which is back within a fraction of a
second, see below. A real clock is expected to need seconds, so a longer
`interval` and `wait_for_offline` suit it; that was not seen on a clock.

The asynchronous client has the same method, which is awaited:

```python
import asyncio

from awtrixng import AsyncAwtrixClient


async def main() -> None:
    async with AsyncAwtrixClient("awtrix.local") as clock:
        await clock.device.reboot()
        version = await clock.device.wait_until_online(
            timeout=60, interval=0.1, wait_for_offline=2
        )
        print(version)


asyncio.run(main())
```

What keeps the wait going, and what ends it:

- A connection that fails (`ConnectionFailed`), a request that times out
  (`RequestTimeout`), an answer 503 of a busy or unavailable clock
  (`UnavailableError`, which includes `DeviceBusyError`) and an answer with an
  empty body keep the wait going.
- Every other error is raised at once, after one request: a wrong or missing
  login (`AuthenticationError`, `ForbiddenError`), `NotFoundError`, any other
  `ApiError` such as the answers 502 and 504, and an answer that is not text
  (`InvalidResponseError`). A cancelled task and a closed client (`RuntimeError`)
  end the wait too.
- Any other answer with a body counts as the version and is returned as it was
  sent, without a check. A page that a proxy answers with would count as the
  clock.
- If the clock has not answered when `timeout` is over, `RequestTimeout` is raised
  with the message "the clock did not come online within N seconds". Its
  `__cause__` is the last error that was tolerated. For an empty answer that is
  a subclass of `InvalidResponseError`, whose class is not public.
- `timeout` is a target, not a hard limit. Each network phase of an attempt waits
  for at most 5 seconds, less if the `timeout` of the client or the time left is
  shorter. As httpx applies a timeout to each phase of a request, one attempt can
  take longer, and the synchronous client does not count the time that it waits
  for its lock.
- A busy clock is not asked again within an attempt, whatever `max_retries` and
  `Retry-After` say: the next attempt follows after `interval`.
- Once the clock has answered, the cached capabilities are dropped, as it may
  offer something else after a restart. A failed wait leaves them alone.
- `TypeError` or `ValueError` is raised, before anything is sent, for an argument
  that cannot be used, see the table of refused inputs below.

A clock that was just asked to restart can still answer for a short time, and
the wait would return at once. With `wait_for_offline`, the wait first lets the
clock go away: for at most that many seconds every answer is ignored, until an
attempt finds the clock gone (a failed connection or a timeout; a busy answer does
not count). Then the first answer ends the wait. A clock that answers all the time
makes the call return after `wait_for_offline` seconds. It must be 0 or more and
less than `timeout`, which also covers this first phase. It only works if an
attempt falls into the time in which the clock is gone:

- On `awtrix-linux`, a restart of the container took the program away for about
  0.1 to 0.15 seconds. With `interval` of 0.05 and of 0.1, five of five restarts
  were noticed, and the call returned after about 0.2 to 0.3 seconds. With the
  default `interval` of 1, none of five was noticed, and the call returned after
  the 5 seconds of `wait_for_offline`. So a short `interval` is needed there.
- A restart of a real clock is expected to take seconds, for which the default
  `interval` is fine. This was not seen on a clock.
- `uptimeSeconds` of `device.state()` cannot be used to see a restart of the
  program on `awtrix-linux`: it is the uptime of the kernel and did not start
  from 0 again. On a TC002 the installer of the firmware also reads the uptime
  from `/proc/uptime`, which is that of the kernel, so the same is expected there.
  This is taken from upstream and was not seen on a TC002.

### Errors

Errors from talking to the clock derive from `AwtrixError`:

- `ConnectionFailed` or `RequestTimeout` if the clock cannot be reached or does
  not answer in time. This also holds for a call with a body of more than
  8192 bytes, which can issue one hidden `GET /api/v1/capabilities` under the same
  timeout, once per client or again after the cache was dropped, for example by a
  reboot.
- `ApiError` or a subclass of it, such as `AuthenticationError`, for an error
  answer, with the attributes `status`, `code`, `message` and `field`.
- `InvalidResponseError` for an answer that cannot be read.
- `ConfirmationRequiredError` for a destructive call without `confirm=True`, such
  as `settings.reset()`. Nothing is sent.
- `UnsupportedFeatureError` for a feature that the clock does not have, such as
  the radio stations on an `esp32`.
- `NotPersistedError`, a subclass of `InsufficientStorageError`, if the clock
  applied `set_order`, `set_enabled` or `audio.stations.replace` but could not save
  it (507, "applied, not saved yet"). The change is active and is lost with a restart, by the upstream
  description. This was seen on `awtrix-linux` with a data folder that could not
  be written to, and on no clock.
- `PayloadTooLargeError`, an `ApiError`, for a request body that is too large, as
  the clock says it or as the client sees it before sending.

Mistakes in the calling code raise other errors, and send nothing. The inputs
that the library refuses are listed under Inputs that the library refuses. The
methods of `Screen` raise `ValueError` for a pixel outside the picture, a `scale`
that is not an `int` from 1 to 64, and a list of pixels that was changed to no
longer fit. `display.screen` raises `InvalidResponseError` for an answer without
a width, a height or pixels, or with another count of pixels than the width times
the height, or with a pixel that is not an `int` from 0 to 16777215. A request
with a closed client raises `RuntimeError`.

## Security

- The clock speaks plain HTTP, and **HTTP Basic authentication does not encrypt
  the user name and the password**. Anyone who can read the network traffic can
  read them, and all that is sent and answered. Use the clock only in a network
  that you trust.
- The client keeps the password as a `SecretStr` and encodes it with the user
  name only when a request is built, so the encoded header exists only while
  a request is sent. `repr` and the log of the client never show it. The
  password is still in the memory of the process, where a crash dump or a
  debugger can read it. A pickle of the configuration holds it as well.
- The client follows no redirects and ignores the proxy settings of the
  environment.
- The discovery of clocks (`awtrixng.discovery.discover`) sends one broadcast
  datagram that every device of the network can read, and listens for answers
  that any device can send. The answers are unauthenticated hints, and dropping
  doubles and the limit of 256 clocks do not defend against spoofing. Confirm a
  clock before sending it anything private, and treat its hostname as untrusted
  text.
- The mDNS discovery (`awtrixng.discovery.discover_mdns`) sends a multicast
  query that every host of the network reads, and takes in what any host
  advertises as the service. Its text record is untrusted, so the clocks are
  unauthenticated hints, as for the UDP discovery. Confirm a clock before
  sending it anything private.
- The `awtrixng` logger records only the method, the path and the status of a
  request, at level `DEBUG`. The packages `httpx` and `httpcore`, which send the
  requests, log through their own loggers: `httpx` records the full URL of every
  request, with its query, at level `INFO`, and `httpcore` records connection
  details and the headers of answers at level `DEBUG`. Check where these records
  go before you enable them, also through the level of the root logger.
- `allow_web_ui_routes` is off by default. Some operations act like the web page
  of the clock: the clock accepts them only with a marker header that is
  specific to the operation and an Origin header that matches its own address,
  as awtrix-linux was seen to do to tell its page from other programs. With
  `allow_web_ui_routes=True` the client sends the marker header with the value `1`
  and an Origin that is `http://` followed by the address of the clock, built
  from the host and the port that the client was given, and it does so only on
  these operations. Without the option such an operation raises
  `WebUiRoutesDisabledError` before anything is sent, also before the capabilities
  of the clock are read. The option is opt-in because it makes the client present
  itself as the page of the clock to a route that is closed to other programs, so
  it should stay off for code that handles input that is not trusted. The
  operations of this kind are the two `POST` routes of the voice assistant,
  `voice.update` and `voice.start`, which can change the settings, the address
  and the token of the assistant and can open the microphone of the clock, and
  `oauth.sign_out`, `oauth.set_client`, `oauth.start` and `oauth.finish`, which
  clear the tokens of the sign-in of a script, save its client ID and secret,
  start a sign-in and hand a code to the clock, which sends it to the provider,
  `secrets.set` and `secrets.delete`, which save and erase the values of the API
  keys of a script, and an erased value cannot be brought back. No confirmation
  is asked for: the option is the decision.

## Development

The project uses [uv](https://docs.astral.sh/uv/). Set up the environment with:

```sh
uv sync
```

These checks must pass before a change is complete:

```sh
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest
uv build
```

CI runs these checks on Linux with Python 3.11 to 3.14, and the unit tests on
Windows with Python 3.14. The main systems of the development are Linux and
macOS, and macOS is not tested in CI. On Windows, the unit tests run with:

```sh
uv run pytest --ignore=tests/integration --ignore=tests/hardware
```

The two folders are left out, as the integration tests need Docker and
`awtrix-linux` on Linux and the hardware tests need a clock.

These tests are skipped on Windows:

- the tests of the release step that runs in bash on Linux;
- the tests of `sendmsg` in the guard of the datagrams, as Windows has no
  `sendmsg`;
- the tests of the Unix mode of a backup file, of links and named pipes, of
  `/dev/zero`, and of files that their owner cannot read;
- two cases of the refusals with a path that holds a backslash, which separates
  folders on Windows, so that the file name holds no backslash.

Some tests are skipped unless they are asked for:

| Marker | Runs when |
| --- | --- |
| `integration` | `AWTRIX_LINUX_URL` is set |
| `hardware` | `--hardware` is given and `AWTRIX_TC001_URL` or `AWTRIX_TC002_URL` is set |

Only the tests in `tests/integration` have the `integration` marker, and only the
tests in `tests/hardware` have the `hardware` marker. The folders give it to them,
so they need none of their own. pytest stops with an error if a test elsewhere has
one, as that test would not be checked before it runs (see below). A variable
alone never starts a hardware test: a plain `pytest` does not talk to a clock, also
if you have the variables set.

### Integration tests

The integration tests run against `awtrix-linux`, which is the firmware as a Linux
program. With Docker, `curl` and uv installed, this script runs them:

```sh
tests/integration/run.sh
```

It builds an image of firmware release 1.3.0, which takes a few minutes the first
time, starts containers that only your computer can reach, runs the tests and
removes the containers. The image is kept, so that later runs start quickly.
Arguments of the script are passed to pytest. To use an image that exists already
instead of building one, set `AWTRIX_LINUX_IMAGE` to its name.

The tests run in parallel with pytest-xdist, on one worker and one container each.
`AWTRIX_INTEGRATION_WORKERS` sets the number of workers, from 1 to 16. The default
is the number of processors, but at most 4. On a computer with 12 processors, the
tests took about 3.5 minutes with 4 workers and about 13.8 minutes with one
container. A value of 1 runs the tests one after the other in one container. Each
container is a program of its own that needs memory and processor time, and the
tests of one module always run on the same worker, so a computer with little of
either can use fewer workers. A `-n` in the arguments must not exceed the number of
containers, so `-n auto` fails if it starts more workers than there are containers.

The firmware has its own license, the PolyForm Noncommercial License 1.0.0. It is
downloaded while the image is built. Do not publish the image or anything from it.

`AWTRIX_LINUX_URL`, which the script sets, is the address that the tests use. With
more than one worker the script also sets `AWTRIX_LINUX_URLS`, a list of addresses
separated by commas, in which empty entries are dropped and no address may appear
twice. The worker `gw0` takes the first, `gw1` the second and so
on. A worker without an address of its own fails, so that two workers never share a
program. The tests expect a new clock of that release, and they may change it, so do not
set the variables to a clock that you use.

Before the first of these tests of a worker, its address is checked, and all of them
fail if it is refused:

- Its host must be `localhost` or a loopback address, such as `127.0.0.1`.
  Nothing is sent to another host. To use a program on another computer, set
  `AWTRIX_LINUX_ALLOW_REMOTE` to `1`.
- The platform of the clock must be `linux`. No real clock passes this check, also
  not a TC002, which runs `awtrix-linux` but names the platform `tc002`. The
  variable above does not change this.

What the tests and other checks have shown about the platforms is listed in the
file [`docs/platforms.md`](https://github.com/harrtho/awtrixng/blob/main/docs/platforms.md) of the repository.

### Hardware tests

The tests in `tests/hardware` run against real clocks, a TC001 and a TC002. Run
them yourself, and only against a clock that nobody uses unobserved. They are
skipped unless you ask for them, and no agent or CI job runs them. Nothing in this
repository names a clock: the addresses and logins come from your environment, and
you must not commit them or put them in a file of the repository.

| Variable | Meaning |
| --- | --- |
| `AWTRIX_TC001_URL`, `AWTRIX_TC002_URL` | the address of the clock, as the client takes it |
| `AWTRIX_TC001_USERNAME`, `AWTRIX_TC001_PASSWORD` | the login of the TC001, if it is on; both or neither |
| `AWTRIX_TC002_USERNAME`, `AWTRIX_TC002_PASSWORD` | the same for the TC002 |

A clock without an address is not used, and only its tests are skipped. There are
two options:

```sh
uv run pytest tests/hardware --hardware
uv run pytest tests/hardware --hardware --hardware-writes
```

- `--hardware` reads only. Before the first test, it makes at least one `GET` to
  each configured clock, to read its platform and firmware version, so it does
  contact the clocks that the variables name. The clock must report the platform
  `esp32` for the TC001 and `tc002` for the TC002, and a firmware of at least
  1.3.0. A clock that fails this, or does not answer within a few seconds, is
  skipped with a reason that names neither its address nor its login.
- `--hardware-writes` needs `--hardware`, or pytest stops with an error. It lets
  the tests change what can be undone: indicators, notifications, pushed apps,
  which app is shown, whether an app of the tests is switched on, the power
  switch, the overlay and the mood light. Each test puts the clock back in a
  `finally`. The apps and notifications are named
  `awtrixng-hw-...`, and no test plays a sound. The color and the brightness that
  the clock remembers for the mood light cannot be read while it is off, so they
  cannot be restored exactly.

The UDP discovery (`awtrixng.discovery`) is not one of the routes of the transport:
it is a broadcast that reaches every clock of the network, so no hardware test
imports or sends it, and no agent or CI job runs it against a network. Its tests
use the loopback address only, and a fixture of theirs fails any datagram to
another address.

The mDNS discovery (`awtrixng.discovery.discover_mdns`) is not one of them
either: its query is sent to the multicast group of mDNS, which every host of the
network reads, so no hardware test mentions or runs it, and no agent or CI job
runs it against a network. Its tests replace zeroconf, and a fixture of the
suite fails any test that starts the real one.

The clients of these tests send through a transport that checks every request
before a byte leaves the computer, whatever the options. It passes only the
routes of `tests/routes.py`, which are reads without `--hardware-writes` and the
reversible changes with it. It always refuses what cannot be undone: a reboot, a
factory reset, firmware updates and uploads, a restore, system and settings
changes, secrets, the script host and any path that is not one of the library,
however the path is written (case, slashes, percent-encoding, a query). With
`--hardware-writes`, it also lets only apps and notifications named
`awtrixng-hw-...` be pushed, deleted or dismissed, never the notification that
is shown, and it refuses a body with `sound` or `wakeup`, a read with a body and
a header that overrides the method. Showing an app is passed only for an app
named `awtrixng-hw-...` and a body with exactly `name` and a `bool` `fast`.
Switching one app on or off (`set_enabled`) is passed only for an app named
`awtrixng-hw-...`, with a body that is exactly `true` or `false` and no query.
The route of `set_order` is always refused, with every option, as it can change
the apps of the owner. Showing (F22) and switching (F26) are the routes that are
limited to the apps of the tests. The exception is the next and the previous
app: they are passed without a body and move the display to whatever app is
next, which can be `Time`, `Date` or an app of the owner. This can be undone, as
the rotation goes on. Reading the settings of a built-in app (`builtin_config`) is
passed for the name of any built-in app, as it changes nothing, but not for a name
with a refused word, a slash or a control character. Changing them
(`update_builtin_config`) is always refused, with every option, as the settings
are global and belong to no app of the tests. Reading the settings of the clock
(`settings.get`) is passed for exactly `/api/v1/settings`, with `GET` and `HEAD`
only: the path is the only one that is let past the refused word "settings", so a
path below it, such as the reset, and every change of the settings stay refused,
with every option. `HEAD` is passed as well, although `awtrix-linux` answered 405
to it and the library never sends it.
Changing the settings of the clock (`settings.update`) is always refused, with
every option, for the same reason as the settings of a built-in app: no hardware
test writes settings. The reset of the settings (`settings.reset`) is always
refused too, with every option, as it restarts the clock, and no test resets a
clock. The integration tests of the reset start a container of their own.

Replacing the radio stations (`audio.stations.replace`) is always refused, with
every option, as it would erase the stations of the owner. So are playing a sound
(`audio.play`), which makes a noise, playing a clip (`audio.play_clip`), which makes
a noise too, and stopping a sound (`audio.stop`), which can cut
off what the owner is hearing. So is any request under `/api/v1/audio` that is not
a `GET` or a `HEAD`, by a rule of its own that holds even if a route of it were
marked as reversible by mistake; no test plays or stops a sound, and a test of a
sound on a clock, with a volume that is safe, is left for later.

Reading the audio state (`audio.state`), the stations (`audio.stations.get`), the
melodies (`audio.melodies.list`) and the MP3 files (`audio.mp3.list`) is passed.
Saving (`audio.melodies.save`) and deleting (`audio.melodies.delete`) a melody are
always refused, with every option, as they would change or erase a melody of the
owner. So are uploading (`audio.mp3.upload`), deleting (`audio.mp3.delete`) and
renaming (`audio.mp3.rename`) an MP3 file, as they would change or erase an MP3
file of the owner.

The files are guarded in the same way. Listing a folder (`files.list`) is passed
with no query, or with `dir` set to exactly `/ICONS`, `/MELODIES`, `/PALETTES` or
`/MP3`. Uploading (`files.upload`) and deleting (`files.delete`) a file are always
refused, with every option, and so is every request under `/api/v1/files` that is
not a `GET` or a `HEAD`. Downloading a stored file (`files.download`) is passed
for one flat file of `/ICONS`, `/MELODIES` or `/PALETTES` only, with a path of
exactly `/FOLDER/name` and no query; `/MP3`, `/SCRIPTS`, `/radio.json` and
`/apploop.json` are never read, as they hold the stations, the scripts and the
sounds of the owner. There is no hardware test for the download. The links of the
icons to their hub are read (`icons.origins`) at exactly `/api/v1/icons/origins`.
Renaming an icon (`icons.rename`), saving a link (`icons.set_origin`) and removing
one (`icons.delete_origin`) are always refused, with every option, as they would
break the apps of the owner or replace or erase a link of the owner.

The owner reported that all tests of `tests/hardware` passed on a TC001 and a
TC002, run with `--hardware` and `--hardware-writes`. That run was made on 2026-12-13 with
version 0.4.0, and it includes six tests that only read:

- `test_the_audio_state_is_read` (TC001 and TC002)
- `test_the_stations_are_read` (TC002 only, skipped on the TC001)
- `test_the_melodies_are_read` (TC001 and TC002)
- `test_the_mp3s_are_read` (TC001 and TC002)
- `test_the_files_are_read` (TC001 and TC002)
- `test_the_icon_origins_are_read` (TC001 and TC002)

The output, the firmware versions and the skipped tests of that run were
not seen, so nothing is known about what the clocks answered beyond that the tests
passed. No write route of the audio, the melodies, the MP3 files, the files and
the icons was ever seen on a clock: the hardware transport refuses all of them,
and no hardware test plays, uploads, deletes, renames or saves anything.

No hardware test reads or writes a script: the hardware transport refuses every
script request (F53 to F64) with every option, and everything about the scripts
was seen on `awtrix-linux` only.

No hardware test reads or changes the configuration of the system or scans for
Wi-Fi networks: the hardware transport refuses every request to `/api/v1/system`
and below it (F65 to F67) with every option, whatever its method, body or query.
What is known about the system was seen on `awtrix-linux` only, and the scan could
only be seen there with an empty list.

No hardware test reboots the clock, puts it to sleep or resets it to its factory
state: the hardware transport refuses every request below `/api/v1/device/` (F05 to
F07) with every option, whatever its method, body or query. What is known about the
reboot, the sleep and the factory reset was seen on `awtrix-linux` only.

No hardware test reads the log: the hardware transport refuses every request to a
path that starts with `/api/v1/logs` (F08) with every option, whatever its method,
body or query. What is known about the log was seen on `awtrix-linux` only.

No hardware test reads the status of the script host or acts for it: the
hardware transport refuses every request to a path that starts with
`/api/v1/scripthost` (F70 and F71) with every option, whatever its method, body
or query. What is known about the script host was seen on `awtrix-linux` only.

No hardware test reads or changes the gamepads: the hardware transport refuses
every request to a path that starts with `/api/v1/gamepad` (F72 to F76) with
every option, whatever its method, body or query. What is known about the
gamepads was seen on `awtrix-linux` only, and without Bluetooth.

No hardware test reads or changes the MQTT trust: the hardware transport refuses
every request to a path that starts with `/api/v1/mqtt` (F77 to F79) with every
option, whatever its method, body or query. What is known about it was seen on
`awtrix-linux` only.

No hardware test reads or changes the voice assistant: the hardware transport
refuses every request to a path that starts with `/api/v1/voice` (F80 to F82) with
every option, whatever its method, body or query. The routes of the voice
assistant were not seen on a clock.

No hardware test reads or changes the speech voice: the hardware transport
refuses every request to a path that starts with `/api/v1/speech` (F83 to F85) with
every option, whatever its method, body or query. The routes of the speech voice
were not seen on a clock.

No hardware test reads or changes the activation answer: the hardware transport
refuses every request to a path that starts with `/api/v1/activation` (F86 and F87)
with every option, whatever its method, body or query. The routes of the
activation were not seen on a clock.

No hardware test reads or changes the script sign-ins: the hardware transport
refuses every request to a path that starts with `/api/v1/oauth` (F88 to F93) with
every option, whatever its method, body or query. What is known about them was
seen on `awtrix-linux` only.

No hardware test reads or changes the API keys: the hardware transport refuses
every request to a path that starts with `/api/v1/secrets` (F94 to F97) with every
option, whatever its method, body or query. What is known about them was seen on
`awtrix-linux` only.

A name that contains a refused word, such as `update`, is refused too. The tests
of the transport, the configuration and the check of a clock use no network.

The whole set passed on the TC001 and on the TC002 of the owner on 2026-12-07,
while the owner watched the clocks. On the TC001 it was run test by test with
`--hardware --hardware-writes` (the synchronous variants; the asynchronous ones
were not reported separately). For the TC002 the owner reported that the read-only
tests with the guard and the whole of `tests/hardware/test_writes.py` passed and
that everything was visible on the screen. The read of the app list and the test
that shows an app and moves to the next and the previous one were added later. On
2026-12-09, according to the owner, the whole set, run with `--hardware
--hardware-writes`, passed on both clocks with the `LOOK` lines matching what was
seen. It then included the app list, the showing of an app, the test that switches
an app off and on again, and the tests that read the settings of `Time` and of the
clock. On the TC001, a first asynchronous run failed with a connection timeout on
a `DELETE` in the test that pushes several apps, and the rerun passed; the cause
was not recorded. The run details and the firmware versions are not recorded here.
Nothing else on a clock is verified by these tests. A first failure may be a
wrong expectation, not a bug of the library, so look at what the clock answered
and report it. The example of section 3.3 of the specification is one of the
tests; it is sent without its sound, as no test makes a noise.

What a picture on the display should look like can only be judged by eye. The
tests that change the display print a line that starts with `LOOK:`; see them with
`-s`.

### Routes

Requests are built only by the public functions of `awtrixng._requests` that are
annotated to return an `Operation`. Each route that such a builder can request
needs a row in `tests/routes.py`, with the feature ID, method and path of
section 4 of `feature-specification.md`. The tests fail if the package calls
`Operation` or `dataclasses.replace` outside of a builder, if a builder has no
row, or if a row differs from the specification or from what its builder requests.
They cannot tell whether a builder that can request several routes has a row for
each.

To compare the table with a firmware release, run this script from the root of
the repository, with `docs/api/openapi.yaml` from the firmware repository. Keep
that file outside of this repository.

```sh
uv run python -m scripts.check_upstream_routes path/to/openapi.yaml
```

It lists the routes that only the file has and those that only the table has. Its
exit status is 0 if there are no differences, 1 if there are some and 2 if the
file cannot be used. No difference is expected: any difference is a gap.

### Releasing

The steps of a release, and what is still to be checked by hand on the clocks, are
in [`docs/releasing.md`](https://github.com/harrtho/awtrixng/blob/main/docs/releasing.md).

## License

This package is released under the [MIT License](https://github.com/harrtho/awtrixng/blob/main/LICENSE). The license covers
this package only, not the AWTRIX NG firmware, which has its
[own license](https://github.com/Blueforcer/awtrix-ng/blob/main/LICENSE.md).

[gh-releases]: https://github.com/harrtho/awtrixng/releases
[license-mit]: https://opensource.org/licenses/MIT
[shield-downloads-gh]: https://img.shields.io/github/downloads/harrtho/awtrixng/total.svg
[shield-downloads-pypi]: https://img.shields.io/pypi/dm/awtrixng
[shield-license]: https://img.shields.io/github/license/harrtho/awtrixng.svg
[shield-version]: https://img.shields.io/github/v/release/harrtho/awtrixng.svg
[pypi-releases]: https://pypi.org/project/awtrixng/
