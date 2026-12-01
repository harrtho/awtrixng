# Platforms

AWTRIX NG runs on several platforms, which do not offer the same. A clock names
its platform in `client.device.capabilities().platform.id`: `esp32`, `esp32s3`,
`tc002` or `linux`.

This page records what has been observed. So far only `linux` has been, and
nothing has been checked on a clock.

## awtrix-linux

`awtrix-linux` is the firmware as a Linux program. It was observed on 1 December
2026 with release 1.3.0 (commit `8137cee`), without a board, on a 64-bit ARM
processor, in the container of the [integration tests](../tests/integration).
What is said here holds for a new clock in that setup.

### Checked by the integration tests

The tests check what this section says, apart from what it quotes from the
documentation of the firmware. They use these routes with both clients, to read
from the clock and to change its indicators and its display:

| Feature | Route | Observed |
| --- | --- | --- |
| F01 | `GET /api/v1/device` | answers |
| F02 | `GET /api/v1/version` | answers |
| F03 | `GET /version` | answers with plain text |
| F04 | `GET /api/v1/capabilities` | answers |
| F09 | `GET /api/v1/display` | answers |
| F10 | `PATCH /api/v1/display` | switches the display and changes the overlay |
| F14 | `PUT /api/v1/indicators/{id}` | changes an indicator |
| F15 | `DELETE /api/v1/indicators/{id}` | clears an indicator |

#### Capabilities

- The platform id is `linux`.
- The display is 52 by 16 pixels, and `display.configurable` is false.
- Every flag for a kind of sound is false, and so are those for a microphone and a
  light sensor.
- `gpio` is sent as `null`.
- `crypto`, `enlargeApps`, `gamepad`, `gamepadRemote`, `layout`, `mqttTls`,
  `oauth`, `scriptUpdates`, `secret` and `tcp` are set, with scripts switched on.
  The documentation of the firmware describes all of these flags but
  `scriptUpdates` for the TC002 only.
- `layouts` is sent.
- `activation`, `ble`, `bootSound`, `clockFaces` and `voice` are not sent.

#### State

- `boardType` is `linux`, and `updateImage` is empty.
- `uid` has 16 hexadecimal digits. The documentation of the firmware gives 12 for
  a clock.
- There is no `macAddress`, and there are no values of sensors, a battery, a
  power supply or a firmware update.
- `wifi` reports a connection with an empty network name, and `wifiRssi` is 0,
  although there is no Wi-Fi.
- `resetReason` is `unknown`.

#### Indicators

The values below were read from the state of the clock. The display itself was
not checked.

- After a request with a color that is not black, the indicator was on and had
  that color.
- After `null`, `#000000` or an HSV color with the value 0 (tried with the hue
  120), the indicator was off, and the state still showed the earlier color.
- A request with only a time changed neither the color nor whether the indicator
  was on.
- Blink and fade times did not outlast the next request: a time that it did not
  have read as 0 afterwards.
- 65535 ms came back unchanged, as blink time, as fade time and as both at once.
  So did 500 ms of blinking together with 900 ms of fading.
- The clock accepted a `blinkMs` of 65536 with a `fadeMs` of -1, and both read 0
  afterwards.
- An HSV color with the hue 0, 120 or 240 and full saturation and value reads
  back as `#FF0000`, `#00FF00` or `#0000FF`.
- Clearing left an indicator off, with the color `#000000` and both times 0.
  Clearing it a second time succeeded as well.
- `{}` as the body led to the status 422 and the code `validationFailed`.
- The indicator number 4 led to the status 404 and the code `notFound`, with
  `PUT` as with `DELETE`.

#### Display

The values below were read from the state of the clock. The picture on the
display was not looked at, and the mood light stayed off.

- The answer held `power`, `brightness`, `overlay`, `overlaySettings` with
  `speed`, `palette` and `blend`, and `moodlight`.
- While the display was switched off, `power` and `matrixPower` of the device
  state were false. `brightness` stayed what it had been in both answers. The
  overlay and its settings could still be changed.
- Every name in `capabilities.overlays` could be set. A name in capital letters
  was accepted and read back as the capabilities spell it.
- `null` and `""` removed the overlay, which then read as `null`. Sent without
  `overlaySettings`, they put the settings back to their defaults: a speed of 1,
  no palette and `blend` true. They did so also when no overlay was set.
- An unknown overlay name led to the status 422 and the code `validationFailed`,
  with the field `overlay`, and an unknown palette name to the same with the
  field `overlaySettings.palette`. Such a request changed nothing, also if it
  held valid values besides.
- `overlaySettings` in a request replaced all settings: those that it did not
  have read as their defaults afterwards, and `{}` reset all three.
- A request with only an overlay name kept the settings, also if the name was
  another one. So the settings outlived a change of the overlay, although the
  documentation of the firmware links them to the overlay that they were chosen
  for.
- Settings that were sent while there was no overlay were reported, and the
  overlay that was set next had them.
- Settings that came in the same request as `null` or `""` were applied, and the
  overlay that was set next had them.
- A speed of 100 read back as 10, and speeds of 0 and -1 as 0.1. The clock keeps
  a speed with limited precision, so 0.1 did not read back as exactly 0.1.
- A palette was reported as 16 colors of the form `#RRGGBB` after it had been
  set as a list of colors, as colors with positions or by a built-in name, in
  capitals or not. Each built-in name gave other colors.
- A single color filled all 16 places. Of a red, a green and a blue color, the
  red and the blue one were at the two ends, and the places in between held
  mixtures: each of them had some green, the more the closer it was to the
  middle. Of two colors with the positions 0 and 100, each was at one end.
- An HSV color with the hue 120 and full saturation and value read as `#00FF00`.
  16 reported colors could be sent back and read the same.
- `null` and `""` as the palette removed it.
- `blend` was stored also without a palette.
- A palette of no colors and one of 17 colors were refused with the status 422
  and the field `overlaySettings.palette`. The documentation of the firmware does
  not agree with itself here: one page says that colors beyond the 16th are
  dropped.
- `{}` as the body succeeded and changed nothing. `overlaySettings` as `null` led
  to the status 422 with the field `overlaySettings`.

#### HSV hues

Colors of different hues were set, with full saturation and value, for an
indicator and as an overlay palette, and read from the state of the clock.

- The hues -2147483648, -2147483647, -16777217, -30, 720, 16777217, 2147483646
  and 2147483647 each read as the same color as their angle from 0 to 359, which
  is the remainder of a division by 360 that is never negative.
- The hue 2147483648 read as the color of -2147483648, and -2147483649 as that of
  2147483647. Neither is the color of its own angle. The documentation of the
  firmware says that a hue wraps around and names no limit for that.

### Observed by hand

No test checks the following.

- A new clock had its display on, with neither an overlay nor the mood light,
  and the default overlay settings.
- After the container was restarted, the display was on again, without an overlay
  and with the default settings, although it had been off with an overlay and
  other settings before.
- A palette file that was uploaded to `/PALETTES` could be named without
  `.txt`, in small letters too, and was reported as 16 colors. A file named like
  a built-in palette took its place. The colors stayed set after the files had
  been deleted.
- The clock accepted a speed of `null`, which read as 0.1 afterwards, and a
  `blend` of `null`, which read as false. The library sends neither.
- `soc` names the processor, which was `aarch64`.
- `uid` stayed the same when the container was restarted.
- `uptimeSeconds` is the uptime of the kernel that the program runs on, which in a
  container is that of the host, or of the virtual machine of Docker. So a new
  container already reports a large value, and a restart of the program does not
  set it back to 0. It does not show such a restart.
- After the setting for scripts was switched off, the capabilities stayed the same
  until the program was restarted.
- After that restart, `crypto`, `gamepad`, `gamepadRemote`, `layout`, `oauth`,
  `secret` and `tcp` were no longer sent. `enlargeApps`, `mqttTls` and
  `scriptUpdates` were still set, and `layouts` was still sent.
- In an overlay palette, more than 30,000 hues from -2147483648 to 2147483647
  read as the color of their angle, with full saturation and value: all from
  -1500 to 1499, the 1500 next to each end of this range, those up to 40 away
  from the powers of two from 2^8 to 2^30 and the powers of ten from 10^3 to
  10^9, with either sign, and random ones. So did more than 200 hues in an
  indicator.
- The 400 hues next to this range on each side all read as another color than
  that of their angle, and so did larger ones, such as 4294967296 and
  -4294967296.
- At both ends of the range and one beyond them, a saturation of 60 with a value
  of 70 led to the same findings.
