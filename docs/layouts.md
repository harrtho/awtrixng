# Layouts

This guide shows how to put a picture together from regions with a `Layout`, and
how to push it as an app or send it as a notification. It points to the
[README](../README.md) for the table of what the library refuses, to
[payload.md](payload.md) for the fields, and to [platforms.md](platforms.md) for
what was seen on each platform. Every observation on this page is attributed as
it is there: *upstream* is the documentation of the firmware, *awtrix-linux* is
the firmware as a Linux program, and nothing here was seen on a TC001 or a
TC002. The examples were run against awtrix-linux only.

A layout is one field of a payload, `layout`. It takes the place of the text, the
icon, the charts and the other fields that a payload has, and it divides the
display into rectangles that each show one thing. The calls are the ones of
[Pushed apps](../README.md#pushed-apps) and
[Notifications](../README.md#notifications).

## The display and the boxes

A region sits in a `LayoutBox(x, y, width, height)`. All four are whole numbers
of real pixels. `(0, 0)` is the upper left corner of the display, `x` grows to
the right and `y` downwards. On a display of 52 by 16 pixels, as awtrix-linux has
by default, the box of the whole display is `LayoutBox(x=0, y=0, width=52,
height=16)`. The upstream description counts the boxes of a layout on all 52 by 16
pixels as well.

The library checks only the form of a box: `x` and `y` from 0 to 32767, and
`width` and `height` from 1 to 32767. Whether a box lies inside the display is
decided by the clock, which answered a box that did not with 422 on awtrix-linux,
for example `(0, 8, 52, 16)`.

The grid of 26 by 8 that the commands of a `Drawing` use in a payload without a
layout, with `enlargeApps` on, is not the grid of a layout. On awtrix-linux with
`enlargeApps` on, `rect(0, 0, 4, 4)` in the drawing of a pushed app without a
layout covered a square of 8 by 8 pixels, and the same rectangle in the region of
a layout covered 4 by 4 pixels. With `enlargeApps` off, both covered 4 by 4 pixels.
The upstream description says that a pushed app or a notification without a
layout is drawn at double size on a grid of 26 by 8, which was not seen on a
TC002. It also says that the positions of a drawing in a region count from the
upper left corner of the box; that was not tried with a box away from `(0, 0)`.

## A region

A `LayoutRegion` has an `id`, a `box`, and exactly one of `text`, `icon`, `chart`,
`progress` and `draw`. The `id` names the region, differs between the regions of
a layout, and is not empty. Everything else is a setting of that content:
`text_case`, `text_blink_ms`, `text_fade_ms`, `scroll` and `repeat` belong to
text, `font` to text and drawings, `track_color` to a progress bar, and `color`,
`palette`, `palette_blend`, `palette_span` and `palette_speed` to what they color.
`align` and `valign` move text and icons. `color` is the one color of a region:
the clock knew it also as `textColor`, and refused both at once, so only `color` is
offered, and `"palette"` takes the colors of a palette.

### Text

```python
from awtrixng import (
    AwtrixClient,
    Layout,
    LayoutBox,
    LayoutRegion,
    PushedApp,
    TextFragment,
)

layout = Layout(
    regions=[
        LayoutRegion(
            id="title",
            box=LayoutBox(x=0, y=0, width=52, height=8),
            text="Door",
            color="#FFAA00",
        ),
        LayoutRegion(
            id="state",
            box=LayoutBox(x=0, y=8, width=52, height=8),
            text=[TextFragment(text="open ", color="#00FF00"), TextFragment(text="2")],
            scroll="loop",
            repeat=2,
        ),
    ]
)

with AwtrixClient("awtrix.local") as clock:
    clock.apps.push("door", PushedApp(layout=layout))
```

`text` is a string or a non-empty list of `TextFragment`. `scroll` is a mode word or
a `Scroll`, and a region that leaves it out takes the scroll setting of the
clock. `None` is refused, as a choice of this library: on a short text that fits,
a `null` and a missing `scroll` looked the same on awtrix-linux, so the field is
left out instead. `repeat` is how often a scrolling text runs, and the
blinking and the fading are `text_blink_ms` and `text_fade_ms`, each 0 to
1000000 ms, as an `int` or a `timedelta` of whole milliseconds. They are not set
together: by the upstream text guide, to which the layout guide refers, the fade
wins over the blink, and on awtrix-linux the brightness faded without the steps
of the blinking.

### Icons

```python
from awtrixng import AwtrixClient, Layout, LayoutBox, LayoutRegion, PushedApp

layout = Layout(
    regions=[
        LayoutRegion(
            id="icon", box=LayoutBox(x=0, y=0, width=8, height=8), icon="lamp"
        ),
        LayoutRegion(
            id="label",
            box=LayoutBox(x=10, y=0, width=42, height=16),
            text="Lamp",
            align="start",
        ),
    ]
)

with AwtrixClient("awtrix.local") as clock:
    clock.apps.push("lamp", PushedApp(layout=layout))
```

An icon is the ID of a file in the folder of icons, as `PushedApp.icon` takes it.
An ID that no icon has was answered with 422 on awtrix-linux, where an icon of a
payload without a layout was left out. A `color` on an icon is refused, as the
screen did not change with it on awtrix-linux, and so are `palette` settings.

### Charts and progress bars

```python
from awtrixng import (
    AwtrixClient,
    Layout,
    LayoutBox,
    LayoutChart,
    LayoutRegion,
    PushedApp,
)

layout = Layout(
    regions=[
        LayoutRegion(
            id="history",
            box=LayoutBox(x=0, y=0, width=52, height=10),
            chart=LayoutChart(values=[3, 5, 2, 8, 6], type="bar", min=0, max=10),
            color="#00AAFF",
        ),
        LayoutRegion(
            id="level",
            box=LayoutBox(x=0, y=12, width=52, height=4),
            progress=60,
            color="#00FF00",
            track_color="#202020",
        ),
    ]
)

with AwtrixClient("awtrix.local") as clock:
    clock.apps.push("levels", PushedApp(layout=layout))
```

A `LayoutChart` holds 1 to 128 whole numbers from -1000000000 to 1000000000, and
its `type` is `"line"`, the default, or `"bar"`. `min` and `max` are given
together, and `min` is below `max`. `progress` goes from 0 to 100.

### Drawings

```python
from awtrixng import AwtrixClient, Drawing, Layout, LayoutBox, LayoutRegion, PushedApp

layout = Layout(
    regions=[
        LayoutRegion(
            id="frame",
            box=LayoutBox(x=0, y=0, width=16, height=16),
            draw=Drawing().rect(0, 0, 16, 16, "#FF0000").pixel(8, 8, "#FFFFFF"),
        )
    ]
)

with AwtrixClient("awtrix.local") as clock:
    clock.apps.push("frame", PushedApp(layout=layout))
```

A drawing holds at least one command. `align` and `valign` are refused on a
drawing, a chart and a progress bar, as the screen was the same with every value
on awtrix-linux.

## Settings of the whole layout

`background_color`, `effect`, `effect_speed`, `overlay`, `palette`,
`palette_blend`, `palette_span` and `palette_speed` are fields of the `Layout`
itself. A region takes the colors of the palette of the layout, or of its own,
when its `color` is `"palette"`.

```python
from awtrixng import AwtrixClient, Layout, LayoutBox, LayoutRegion, PushedApp

layout = Layout(
    regions=[
        LayoutRegion(
            id="clock",
            box=LayoutBox(x=0, y=0, width=52, height=16),
            text="12:30",
            color="palette",
        )
    ],
    palette="Ocean",
    palette_speed=2,
    overlay="rain",
)

with AwtrixClient("awtrix.local") as clock:
    clock.apps.push("ocean", PushedApp(layout=layout))
```

`palette_blend`, `palette_span` and `palette_speed` need a `palette` in the same
place, `effect_speed` needs an `effect`, and `background_color` cannot be set
with an `effect`. The names of fonts, effects, overlays and palettes are
those that the clock lists in its capabilities, and the clock refuses another
name.

## What may stand beside a layout

A layout replaces the other fields of the shared payload. Only `duration_ms` and
`repeat` may be set with it, and a pushed app may have `lifetime_ms` and
`lifetime_expiry`, a notification `name`, `hold`, `stack`, `wakeup` and `sound`,
which the models of the library allow. Any other field of the payload,
`palette=None` included, is refused when the payload is built, and awtrix-linux
answered each of them with 422.

On awtrix-linux, `durationMs`, `repeat`, `lifetimeMs` and `lifetimeExpiry` were
taken beside a layout in a pushed app, and `durationMs`, `repeat`, `name`, `hold`,
`stack` and `wakeup` in a notification, with `wakeup` sent as a key only. A
`sound` was not tried beside a layout, so that nothing could play. The clock also
took `lifetimeMs` and `lifetimeExpiry` in a notification beside a layout, but a
`Notification` has no such fields, so the library cannot send them.

```python
from awtrixng import AwtrixClient, Layout, LayoutBox, LayoutRegion, Notification

layout = Layout(
    regions=[
        LayoutRegion(
            id="alarm",
            box=LayoutBox(x=0, y=0, width=52, height=16),
            text="Alarm",
            color="#FF0000",
            text_blink_ms=400,
        )
    ]
)

with AwtrixClient("awtrix.local") as clock:
    clock.notifications.send(
        Notification(layout=layout, name="alarm", duration_ms=5000)
    )
```

## Updating an app

`push` under the name of an app replaces it, also when the new push has no layout,
and a push with a layout replaces an app that had none. On awtrix-linux, a push in
which the regions came in another order left the app in its place in the list. A
push that the clock refused left the earlier content on the screen, and the app in
the list. After that, the clock showed the earlier layout unchanged.

## Limits

The limits of a clock are in `clock.device.capabilities().layouts.limits`, with
`regions`, `scrollers`, `assets`, `chart_points`, `text_bytes` and `prepared_bytes`.
awtrix-linux gave 16 regions, 8 scrolling texts, 4 icons, 128 chart points, 8192
bytes of text for a layout and 262144 bytes of memory for the prepared layouts. A
layout that goes over a count was answered with 422.

The memory is shared by all layouts that the clock holds. On awtrix-linux, 26 apps
that each held 8000 bytes of text were taken, and the next push was answered with
422, the field `layout` and the message "layout memory full". Pushing an app
again that had a layout of this size was refused then too, and an app without a
layout was still taken. The number depends on the content: nine apps with 16 charts
of 128 values each were taken, and six with 16 drawings of 40 commands each.

## Platforms

Layouts are for the platforms `tc002` and `linux`. A request with a layout reads
the platform of the clock once, and raises `UnsupportedFeatureError` for `esp32`
and `esp32s3` before the request is sent. A platform that the library does not
know is sent to. The flag `layout` of the capabilities is about scripts and is not
used for this. On awtrix-linux, layouts were there for a display of 52 by 16
pixels only: with a display of 32 by 8 pixels, the capabilities held no `layouts`,
and a push with a layout was answered with 422 and the message "unknown field".
The upstream pages mark layouts for the `tc002` only, and say nothing about a
TC001; whether it takes them was not tried. The rule of the library for `esp32`
and `esp32s3` is a choice. Nothing here was seen on a TC001 or a TC002.

## Errors

A layout that the library refuses raises `ValueError` and sends nothing. The
messages name the `id` of the region and never its content. The rules are the ones
in the table under Inputs that the library refuses in the
[README](../README.md#inputs-that-the-library-refuses).

A layout that the clock refuses raises `InvalidValueError`. Its `field` names the
place, such as `layout.regions.title.box`, and its `message` the reason.

```python
from awtrixng import (
    AwtrixClient,
    InvalidValueError,
    Layout,
    LayoutBox,
    LayoutRegion,
    PushedApp,
)

layout = Layout(
    regions=[
        LayoutRegion(
            id="low", box=LayoutBox(x=0, y=8, width=52, height=16), progress=10
        )
    ]
)

with AwtrixClient("awtrix.local") as clock:
    try:
        clock.apps.push("low", PushedApp(layout=layout))
    except InvalidValueError as error:
        print(error.status, error.field, error.message)
```

Not checked here, as they depend on the clock: the box inside the display, the
names of fonts, effects, overlays and palettes, the icons, the number of
scrolling texts and icons, the length of the text, the memory, and the length of
an `id`, which the clock limits to 64 bytes.
