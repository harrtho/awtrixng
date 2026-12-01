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
documentation of the firmware. They read these routes with both clients:

| Feature | Route | Observed |
| --- | --- | --- |
| F01 | `GET /api/v1/device` | answers |
| F02 | `GET /api/v1/version` | answers |
| F03 | `GET /version` | answers with plain text |
| F04 | `GET /api/v1/capabilities` | answers |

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
