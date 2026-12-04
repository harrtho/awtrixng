# awtrixng

A Python package for interacting with pixel clocks that run
[AWTRIX NG](https://blueforcer.github.io/awtrix-ng/), a free firmware for LED
matrix clocks that can show the time, messages, smart-home data and small custom
apps.

> **Note:** This is not an official project and it is not related to the
> AWTRIX NG project.

## Status

The package is in development and has not been released yet. So far it reads the
state, the firmware version and the capabilities of a clock, sets and clears its
indicators, sends and dismisses notifications, and reads and switches its
display, including the weather overlay that all apps share and the mood light.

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
`icons`, a chart, `progress`, `draw`, `background_color`, `effect`, `overlay` or
`sound`. An empty text, list or sound does not count, a number does, and a
black `background_color` does too, although it showed nothing on awtrix-linux.
`send` raises `ValueError` otherwise, and it also raises it for the
combinations that a payload refuses. `Notification()` itself can be built
empty, so that it can be filled afterward. A `sound` is a name, a `Sound` or a
list of up to four of them; a lone `Sound.station()` is refused on a
notification.

When a list mixes names and `Sound` values, annotate it as `list[str | Sound]`,
or a type checker takes it for a list of `object`:

```python
sounds: list[str | Sound] = ["ding", Sound.rtttl("a:d=4,o=5,b=100:c")]
```

What `hold`, `stack` and `wakeup` do on a clock, and whether a sound is played,
was not observed here: `awtrix-linux` has no audio and the three follow the
upstream documentation.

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

```python
from awtrixng import PushedApp

PushedApp(text="Back soon", lifetime_ms=60_000)
PushedApp(text="Old value", lifetime_ms=60_000, lifetime_expiry="mark")
```

`delete` raises nothing for a name that no app has, nor for the name of an app
of the clock such as `Battery`, so a typo goes unnoticed. A pushed app with the
name `Time` or `Date` took the place of that app on `awtrix-linux`, until it was
deleted.

These raise `ValueError`, and nothing is sent:

- a name that is empty, longer than 32 characters, or `active`, `next`,
  `previous` or `order`, or that holds a character other than letters, digits,
  `_` and `-`, which includes a dot, a space, a slash and any character beyond
  ASCII; the same holds for the name of `delete`;
- an app that holds nothing to show: it needs a value in `text`, `icon`,
  `icons`, a chart, `progress`, `draw`, `background_color`, `effect` or
  `overlay`. A duration, a repeat or a lifetime alone does not count;
- a negative `lifetime_ms`, one that is not a whole number, and a
  `lifetime_expiry` other than `"remove"` and `"mark"`;
- for `push_many`, anything but a non-empty list of `PushedApp` (a text and a
  single app are refused too), and a name that, with the index of the last app,
  has more than 32 characters. The message names the index of the app.

The apps are in the memory of the clock, by the upstream description, and are gone
after a restart; this was not tried. What was seen of them is in
[`docs/platforms.md`](docs/platforms.md).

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

A request body that the clock cannot take is not sent. According to the
documentation of the firmware, an ESP32 takes a JSON body of up to 8192 bytes and
a TC002 one of up to 2 MiB. Up to 8192 bytes are always sent, and more than
2 MiB never, for any clock. A body in between needs the platform of the clock,
which is read with the capabilities, one request that is kept like the others.
It is refused on `esp32` and `esp32s3`. The error is `PayloadTooLargeError`, the
same as for an answer with the status 413, and its message says that the body was
not sent. If the clock answers the request for its capabilities with an error, the
body is sent, and the clock decides. None of this was observed on an ESP32 or a
TC002, and `awtrix-linux` took larger bodies than 2 MiB, see
`docs/platforms.md`.

Known limitation: with this client a body of more than 2 MiB is refused for every
clock, including `awtrix-linux`, which took up to 8 MiB in the probe. There is no
option to lift this limit yet. The check trusts the platform id in the cached
capabilities, so a clock whose firmware was swapped is noticed only after the
cache is dropped.

### Errors

Errors from talking to the clock derive from `AwtrixError`:

- `ConnectionFailed` or `RequestTimeout` if the clock cannot be reached or does
  not answer in time. This also holds for a call with a body of 8193 bytes to
  2 MiB, which can issue one hidden `GET /api/v1/capabilities` under the same
  timeout, once per client or again after the cache was dropped, for example by a
  reboot.
- `ApiError` or a subclass of it, such as `AuthenticationError`, for an error
  answer, with the attributes `status`, `code`, `message` and `field`.
- `InvalidResponseError` for an answer that cannot be read.
- `UnsupportedFeatureError` for a feature that the clock does not have.
- `PayloadTooLargeError`, an `ApiError`, for a request body that is too large, as
  the clock says it or as the client sees it before sending.

Mistakes in the calling code raise other errors. Wrong arguments of a client
raise `ValueError` or `TypeError`. The indicator methods raise `ValueError`, and
send nothing, for a wrong value of an argument, such as the indicator number 4,
and `set` also for a call with none of `color`, `blink_ms` and `fade_ms`.
`display.set_overlay` raises `ValueError`, and sends nothing, for a call without
an argument, an overlay of another type than `str` or `None`, a speed other than
a number from 0.1 to 10, a `blend` other than a `bool`, and a palette other than
`None`, a `str` or a list or tuple of valid colors or of `PaletteStop`, and for a
list that holds both. It does not check overlay and palette names: the clock
refuses an unknown one with `InvalidValueError`, which is no `ValueError`, and
`awtrix-linux` does the same with an empty palette, one of more than 16 colors
and a position outside 0 to 100. `display.set_moodlight` raises `ValueError`,
and sends nothing, for a call with none of `color`, `kelvin` and `brightness`,
`color` together with `kelvin`, an invalid color, a `kelvin` other than an `int`
from 1000 to 40000 and a `brightness` other than an `int` from 0 to 255.
`display.screen` raises `InvalidResponseError` for an answer without a width, a
height or pixels, or with another count of pixels than the width times the
height, or with a pixel that is not an `int` from 0 to 16777215.
The methods of `Screen` raise `ValueError` for a pixel outside the picture, a
`scale` that is not an `int` from 1 to 64, and a list of pixels that was changed
to no longer fit. A request with a closed client raises `RuntimeError`, and a
value that a model or a name type rejects raises `pydantic.ValidationError`,
which is a subclass of `ValueError`.

## Security

- The clock speaks plain HTTP, and **HTTP Basic authentication does not encrypt
  the user name and the password**. Anyone who can read the network traffic can
  read them, and all that is sent and answered. Use the clock only in a network
  that you trust.
- The client follows no redirects and ignores the proxy settings of the
  environment.
- The `awtrixng` logger records only the method, the path and the status of a
  request, at level `DEBUG`. The packages `httpx` and `httpcore`, which send the
  requests, log through their own loggers: `httpx` records the full URL of every
  request, with its query, at level `INFO`, and `httpcore` records connection
  details and the headers of answers at level `DEBUG`. Check where these records
  go before you enable them, also through the level of the root logger.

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

Some tests are skipped unless an environment variable is set:

| Marker | Runs when set |
| --- | --- |
| `integration` | `AWTRIX_LINUX_URL` |
| `hardware` | `AWTRIX_TC001_URL` or `AWTRIX_TC002_URL` |

Only the tests in `tests/integration` have the `integration` marker. The folder
gives it to them, so they need none of their own. pytest stops with an error if a
test elsewhere has it, as that test would not be checked before it runs (see
below).

### Integration tests

The integration tests run against `awtrix-linux`, which is the firmware as a Linux
program. With Docker, `curl` and uv installed, this script runs them:

```sh
tests/integration/run.sh
```

It builds an image of firmware release 1.3.0, which takes a few minutes the first
time, starts a container that only your computer can reach, runs the tests and
removes the container. The image is kept, so that later runs start quickly.
Arguments of the script are passed to pytest. To use an image that exists already
instead of building one, set `AWTRIX_LINUX_IMAGE` to its name.

The firmware has its own license, the PolyForm Noncommercial License 1.0.0. It is
downloaded while the image is built. Do not publish the image or anything from it.

`AWTRIX_LINUX_URL`, which the script sets, is the address that the tests use. They
expect a new clock of that release, and they may change it, so do not set the
variable to a clock that you use.

Before the first of these tests, the address is checked, and all of them fail if
it is refused:

- Its host must be `localhost` or a loopback address, such as `127.0.0.1`.
  Nothing is sent to another host. To use a program on another computer, set
  `AWTRIX_LINUX_ALLOW_REMOTE` to `1`.
- The platform of the clock must be `linux`. No real clock passes this check, also
  not a TC002, which runs `awtrix-linux` but names the platform `tc002`. The
  variable above does not change this.

What the tests and other checks have shown about the platforms is listed in the
file `docs/platforms.md` of the repository.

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
file cannot be used. Differences are expected until the package has all routes.

## License

This package is released under the [MIT License](LICENSE). The license covers
this package only, not the AWTRIX NG firmware, which has its
[own license](https://github.com/Blueforcer/awtrix-ng/blob/main/LICENSE.md).
