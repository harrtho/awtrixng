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
from the clock and to change its indicators:

| Feature | Route | Observed |
| --- | --- | --- |
| F01 | `GET /api/v1/device` | answers |
| F02 | `GET /api/v1/version` | answers |
| F03 | `GET /version` | answers with plain text |
| F04 | `GET /api/v1/capabilities` | answers |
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

### Observed by hand

No test checks the following.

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
