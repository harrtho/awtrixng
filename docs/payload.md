# The payload

A `Payload` is what an app or a notification shows. `Notification` and
`PushedApp` are payloads with extra fields. This page lists every field by the
name it has in Python and the name it has on the wire. A field that is left
alone is not sent, and the clock uses its own setting. `None` is refused for a
field unless this page says that it is sent as `null`.

The library converts no types, so a `float` for an `int`, a `str` for a `bool`
and a `bool` for a number are refused. What *awtrix-linux* did with a value is
what was seen on that firmware, as is told in [`platforms.md`](platforms.md). A
rule that is marked *upstream* comes from the documentation of the firmware and
was not observed. Colors are anything that a color argument takes, see the
readme.

Four combinations of fields are refused when a payload is built, copied or
assigned to:

- `textBlinkMs` together with `textFadeMs`: by the upstream documentation the
  fade beats the blinking.
- `textColor` other than `"palette"` together with a text that is a non-empty
  list of fragments: the clock ignored the color.
- `backgroundColor` together with an `effect` that is not empty: the clock drew
  the effect and no background.
- `layout` together with any other field of the shared payload except `duration_ms`
  and `repeat`: the clock answered every other field with 422. Beside a layout, a
  `PushedApp` also takes `lifetime_ms` and `lifetime_expiry`, and a `Notification`
  takes `name`, `hold`, `stack`, `wakeup` and `sound`.

What the library refuses in other cases is in the readme, under Inputs that the
library refuses.

## Text

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `text` | `text` | `str`, or a list of `TextFragment` | A fragment has a `text` and a `color`, white if it has none. An empty list has no color to miss. A character that the clock has no letter for is drawn as a question mark. |
| `text_case` | `textCase` | `"inherit"`, `"upper"` or `"asTyped"` | |
| `font` | `font` | `str` | Not checked here. The capabilities of a clock list its fonts. |
| `text_color` | `textColor` | a color, or `"palette"` | `"palette"` uses the palette of the payload and switches blinking and fading off. |
| `text_blink_ms` | `textBlinkMs` | 0 to 2147483647 ms, or a `timedelta` | A negative period turned the effect off on awtrix-linux, and a larger one wrapped around. |
| `text_fade_ms` | `textFadeMs` | 0 to 2147483647 ms, or a `timedelta` | As `text_blink_ms`. |
| `text_align` | `textAlign` | `"start"`, `"center"` or `"end"` | |
| `text_offset_x` | `textOffsetX` | -2147483648 to 2147483647 | Moves the text sideways after it was placed. |
| `text_in_front` | `textInFront` | `bool` | Puts the text over a drawing. |

The color of a plain text comes from the first of these that applies: the
palette, the fade, the blinking, `text_color` and last the text color of the
clock.

## Scroll

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `scroll` | `scroll` | a mode word, or a `Scroll` | The words are `"static"`, `"wrap"`, `"loop"` and `"bounce"`. A word equals `Scroll(mode=...)`. |

A `Scroll` has the settings `mode`, `direction` (`"left"` or `"right"`), `entry`
(`"inline"` or `"offscreen"`), `when_fits` (`"static"` or `"scroll"`, wire name
`whenFits`), `speed` and `gap` (whole numbers up to 2147483647) and `hold_ms`
(wire name `holdMs`, up to 2147483647 ms). A setting that is left out comes from
the scroll setting of the clock. The clock refuses a negative number, which the
library does not check. How often scrolling text runs is the field `repeat`
under Timing, and not a part of `scroll`.

## Icons

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `icon` | `icon` | `str`: an icon ID, a data URL or a web address | `icon_data_url()` makes a data URL of a GIF or JPEG. An ID without a file leaves out the icon. A web address works on a TC002 only (upstream). |
| `icon_mode` | `iconMode` | `"fixed"`, `"pushOnce"` or `"push"` | What scrolling text does to the icon. Without an icon it does nothing, and it is sent all the same. |
| `icon_offset_x` | `iconOffsetX` | -2147483648 to 2147483647 | Moves the icon alone. |
| `icon_gap` | `iconGap` | `int` | The clock refuses a gap outside 0 to 128, which the library does not check. |
| `icons` | `icons` | a list of `PlacedIcon` | A `PlacedIcon` has an `icon` and a position `x` and `y`. The clock refuses more than four, and a position outside -65535 to 65535. By the upstream documentation, an empty list removes the extra icons of an app. |

By the upstream documentation, a step of an offset or a gap is two pixels of the
display on a TC002, which has the setting `enlargeApps` on. That was seen on
awtrix-linux with the setting on, and not checked on the clock, where only the
setting was read.

## Timing

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `duration_ms` | `durationMs` | 0 or more ms, or a `timedelta` of whole milliseconds | 0 and a missing value leave it to the usual duration. A negative number was replaced by the usual one on awtrix-linux, so it is refused. The model sets no upper limit. Above 2147483647 ms, a clock of the platform `esp32`, `esp32s3` or `tc002` gets `UnsupportedFeatureError` and nothing is sent, see below. |
| `repeat` | `repeat` | 0 to 2147483647 | How often scrolling text runs. 0 applies the settings of the clock. |

## Charts

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `bar_chart` | `barChart` | up to 16 whole numbers, each -2147483648 to 2147483647 | awtrix-linux dropped the values after the 16th. |
| `line_chart` | `lineChart` | as `bar_chart` | A line of one value draws nothing. |
| `chart_autoscale` | `chartAutoscale` | `bool` | On by default. With it off, a bar was twice its value in pixels tall on 16 rows. |
| `chart_color` | `chartColor` | a color, or `"palette"` | One color for all values, or the colors of the palette. |

The chart starts after the icon and its gap. Numbers beyond 134217727 and below
-134217728 were drawn wrong on a display of 16 rows.

## Progress

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `progress` | `progress` | -2147483648 to 100 | The bar along the bottom row. 0 leaves the row in the track color, and a negative number switches the bar off. A negative number does not count as something to show in a notification or a pushed app. |
| `progress_color` | `progressColor` | a color, or `"palette"` | The filled part. |
| `progress_track_color` | `progressTrackColor` | a color | The rest of the row. The clock refuses `"palette"` here. |

## Background

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `background_color` | `backgroundColor` | a color | Fills the display behind the text. The clock refuses `None` and `"palette"`. Not together with an `effect`. |

awtrix-linux drew no background and no effect when the icon was as wide as the
display.

## Effects and overlay

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `effect` | `effect` | `str`, `""` for none | An animated background. An unknown name is answered with an error. The capabilities list the names. |
| `effect_speed` | `effectSpeed` | 0.1 to 10 | A factor of the usual speed. An `int` is sent as a `float`. |
| `overlay` | `overlay` | `str`, `""` for the overlay of the whole display | A weather overlay for this payload. The capabilities list the names. |

## Palette

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `palette` | `palette` | a name, a list of colors, or a list of `PaletteStop` | Sent as `null` for `None`, which removed the palette. A list is either colors or stops. A `PaletteStop` has a `color` and a whole number `pos`, which the clock refuses outside 0 to 100. The clock refuses an unknown name, an empty list and more than 16 colors. |
| `palette_blend` | `paletteBlend` | `bool` | `True` by default. With `False` the colors change in steps. |
| `palette_span` | `paletteSpan` | 0 to 65535 | The pixels that the palette spreads over. 0 stretches it over the text. |
| `palette_speed` | `paletteSpeed` | 0 to 10 | How fast the colors move. 0 keeps them still. |

A palette only shows where something asks for it: `text_color`, `chart_color` or
`progress_color` set to `"palette"`. The three settings do nothing without a
palette, and they are sent all the same.

## Draw

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `draw` | `draw` | a `Drawing`, or a list or tuple of drawing commands | Held as a tuple. An empty drawing is sent as `[]`, and `None` is refused. |

The commands are drawn in order, and a later one covers an earlier one. A command
without a color is drawn in the text color. `"palette"` is refused as a color of
a command. Every position, size and radius is a whole number from -2147483648 to
2147483647.

| Command | Wire name | Builder | Values |
| --- | --- | --- | --- |
| `DrawPixel` | `pixel` | `pixel` | `x`, `y`, `color` |
| `DrawPixels` | `pixels` | `pixels` | `color` (sent as `null` for `None`) and `points`, at least one `(x, y)` pair |
| `DrawLine` | `line` | `line` | `x1`, `y1`, `x2`, `y2`, `color` |
| `DrawRect` | `rect` | `rect` | `x`, `y`, `w`, `h`, `color` |
| `DrawRectFill` | `rectFill` | `rect_fill` | `x`, `y`, `w`, `h`, `color` |
| `DrawCircle` | `circle` | `circle` | `cx`, `cy`, `r`, `color` |
| `DrawCircleFill` | `circleFill` | `circle_fill` | `cx`, `cy`, `r`, `color` |
| `DrawText` | `text` | `text` | `x`, `y`, `text`, `color` |
| `DrawBitmap` | `bitmap` | `bitmap` | `x`, `y`, `w`, `h` (at least 1) and `data`: `w * h * 3` bytes, sent as base64, or `w * h` colors |

The grid depends on the clock. On awtrix-linux with `enlargeApps` on, which was
its default, a drawing was made on a grid of 26 by 8, where each step was a block
of 2 by 2 pixels of the display of 52 by 16. A TC002 has the setting on and by
the upstream documentation the same grid, which was not observed on the clock.
With the setting off, a step is one pixel. A very large filled shape can keep a
clock busy, and drawings were not tried on a clock.

## Layout

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `layout` | `layout` | a `Layout` | A picture put together from regions, see [`layouts.md`](layouts.md). It counts as something to show. No other field can be set with it except `duration_ms` and `repeat`, the `lifetime_ms` and `lifetime_expiry` of a `PushedApp` and the `name`, `hold`, `stack`, `wakeup` and `sound` of a `Notification`, `None` is refused, and a request with it needs the platform `tc002` or `linux`. |

On awtrix-linux, `lifetimeMs` and `lifetimeExpiry` in a notification were taken beside
a layout, but a `Notification` has no such fields, so the library cannot send them.
A `sound` beside a layout was not tried.

A `Layout` has `regions` and the settings of the whole picture, and the wire name
of each is the camel case of its Python name.

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `version` | `version` | `1` | Always sent, first. It can be left out. |
| `regions` | `regions` | 1 to 16 `LayoutRegion` | The `id` of each differs. |
| `background_color` | `backgroundColor` | a color | Not together with an `effect`. The clock refuses `"palette"`. |
| `effect` | `effect` | `str` | The clock refuses an empty or unknown name. |
| `effect_speed` | `effectSpeed` | 0.1 to 10 | Needs an `effect`. |
| `overlay` | `overlay` | `str` | The clock refuses an unknown name. |
| `palette` | `palette` | a name, colors or `PaletteStop` | `None` is refused. |
| `palette_blend` | `paletteBlend` | `bool` | Needs a `palette`. |
| `palette_span` | `paletteSpan` | 0 to 65535 | Needs a `palette`. |
| `palette_speed` | `paletteSpeed` | 0 to 10 | Needs a `palette`. |

A `LayoutRegion` has these fields, of which exactly one of the first five is set.
`box` is a `LayoutBox`, which is sent as the list `[x, y, width, height]`.

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `id` | `id` | `str`, not empty | The clock limits it to 64 bytes. |
| `box` | `box` | `LayoutBox` | `x` and `y` from 0 to 32767, `width` and `height` from 1 to 32767. |
| `text` | `text` | `str`, or a non-empty list of `TextFragment` | |
| `icon` | `icon` | `str` | The ID of an icon. |
| `chart` | `chart` | `LayoutChart` | 1 to 128 whole numbers within 1000000000 of 0, `type` `"line"` or `"bar"`, and `min` and `max` together with `min` below `max`. |
| `progress` | `progress` | 0 to 100 | |
| `draw` | `draw` | a `Drawing`, or a list of commands | At least one command. |
| `text_case` | `textCase` | `"inherit"`, `"upper"` or `"asTyped"` | Text only. |
| `text_blink_ms` | `textBlinkMs` | 0 to 1000000 ms, or a `timedelta` | Text only. Not together with `text_fade_ms`. |
| `text_fade_ms` | `textFadeMs` | 0 to 1000000 ms, or a `timedelta` | Text only. |
| `font` | `font` | `str` | Text and drawings only. |
| `color` | `color` | a color or `"palette"` | Not on an icon. `"palette"` not on a drawing. |
| `palette` | `palette` | as above | Not on an icon or a drawing. |
| `palette_blend` | `paletteBlend` | `bool` | Needs the `palette` of the region. |
| `palette_span` | `paletteSpan` | 0 to 65535 | Needs the `palette` of the region. |
| `palette_speed` | `paletteSpeed` | 0 to 10 | Needs the `palette` of the region. |
| `track_color` | `trackColor` | a color | Progress bars only. |
| `align` | `align` | `"start"`, `"center"` or `"end"` | Text and icons only. |
| `valign` | `valign` | `"start"`, `"center"` or `"end"` | Text and icons only. |
| `scroll` | `scroll` | a mode word or a `Scroll` | Text only. `None` is refused. |
| `repeat` | `repeat` | 0 to 1000000 | Text only. |

## Fields of a notification

A `Notification` has these fields as well. It needs something to show or play
when it is sent: a value for `text`, `icon`, `icons`, a chart, a `progress` of 0
or more, `draw`, `background_color`, `effect`, `overlay`, `layout` or `sound`.

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `name` | `name` | `str` | How the notification is dismissed. Not empty, not `active`, `.` or `..`, and without a slash or a line break. |
| `hold` | `hold` | `bool` | Keeps the notification until it is dismissed. |
| `stack` | `stack` | `bool` | Whether the notification waits behind the one that is shown. |
| `wakeup` | `wakeup` | `bool` | Shows the notification while the display is off (upstream). |
| `sound` | `sound` | a name, a `Sound`, or a list of one to four of them | `""` and `None` (sent as `null`) mean no sound. A station is refused, alone and in a list. |

## Fields of a pushed app

A `PushedApp` has these fields as well. It needs something to show when it is
pushed: a value for `text`, `icon`, `icons`, a chart, a `progress` of 0 or more,
`draw`, `background_color`, `effect`, `overlay` or `layout`.

| Field | Wire name | Type and range | Notes |
| --- | --- | --- | --- |
| `lifetime_ms` | `lifetimeMs` | 0 or more ms, or a `timedelta` | How long the app lasts. 0 and a missing value mean no limit. Above 2147483647 ms, a clock of the platform `esp32`, `esp32s3` or `tc002` gets `UnsupportedFeatureError` and nothing is sent, see below. |
| `lifetime_expiry` | `lifetimeExpiry` | `"remove"` or `"mark"` | What happens when the lifetime is over. It did nothing that was seen without a lifetime. |

The ESP32 and TC002 builds of the upstream firmware keep `durationMs` and
`lifetimeMs` in 32 bits, by their source. A larger value is cut to 32 bits, so a
lifetime can turn negative (the app is kept for good), a duration negative (the
usual duration applies), or either small (it ends early). So `apps.push`,
`apps.push_many` and `notifications.send` read the platform for a `duration_ms`
or `lifetime_ms` above 2147483647 ms and raise `UnsupportedFeatureError` for
`esp32`, `esp32s3` and `tc002`. A clock of the platform `linux`, and one whose
platform is not known, gets the value; `awtrix-linux` on a 32-bit host is not
protected. A value up to 2147483647 ms does not by itself make the client read
the platform.

## Not checked on a clock

These stay open until they were tried on a TC001 and a TC002: what the palette
effects do with a palette, the frame of an app that is marked, what `hold`,
`stack` and `wakeup` do, whether a sound is played, the grid of a drawing on a
TC002 and a TC001, how large a request a clock takes, whether `duration_ms`
is ignored for a held notification, and whether a `duration_ms` or
`lifetime_ms` above 2147483647 ms is cut to 32 bits on a TC001 and a TC002,
which the library refuses from the firmware source alone.
