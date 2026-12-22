# awtrixng: feature specification

A Python library for the HTTP API of pixel clocks running
[AWTRIX NG](https://blueforcer.github.io/awtrix-ng/).

- **Status:** the project is implemented: phases 1 to 7 and the optional
  features F71, F75, F76, L12 and L13, of which F71, F75, F76 and L12 are
  experimental. It is in a validation phase (phase 8): every feature is to be
  proven on a TC001 and a TC002 before the interface review and 1.0.0. The
  command line tool L11 is planned for later, once the library is stable.
- **Analyzed:** firmware 1.3.0, repository commit `8137cee` (2026-11-28)
- **Sources:** the
  [HTTP API](https://blueforcer.github.io/awtrix-ng/tc002/reference/http/),
  [payload](https://blueforcer.github.io/awtrix-ng/tc002/reference/payload/),
  [settings](https://blueforcer.github.io/awtrix-ng/tc002/reference/settings/),
  [errors](https://blueforcer.github.io/awtrix-ng/tc002/reference/errors/) and
  [limits](https://blueforcer.github.io/awtrix-ng/tc002/reference/limits/)
  references, and `docs/api/openapi.yaml` in the
  [firmware repository](https://github.com/Blueforcer/awtrix-ng). The website
  is built per clock: these links open the TC002 pages, the pages for E and S
  are under `/esp32/` and `/esp32-s3/`, and a link without the clock opens a
  clock chooser. The files `docs/reference/*.md` of the repository hold all
  clocks in one file, with `<!-- only … -->` marks
- **Observed:** [`docs/platforms.md`](docs/platforms.md) records what was seen
  on `awtrix-linux` and in the hardware tests on a TC001 and a TC002. Nothing
  of version 0.6.0 or later was seen on a clock

## 1. Goals and scope

### Goals

- Cover every documented HTTP operation with a typed Python method.
- Turn the API's silent failures into visible ones (see
  [2.5](#25-behavior-the-library-must-handle)).
- Work with all firmware platforms and say clearly when a feature is missing.
- Offer a synchronous and an asynchronous client with the same interface.

### Out of scope

| Topic | Reason |
| --- | --- |
| MQTT API | Separate transport. Can become an optional extra later |
| Art-Net, Modbus, display mirroring protocols | Not part of the HTTP API |
| Berry script language | The library transfers scripts, it does not interpret them |
| Web UI pages (`GET /`, `/fullscreen`) | Meant for browsers |
| `X-HTTP-Method-Override` | Only for clients that cannot send `PATCH`, `PUT` or `DELETE` |
| `/api/v1/iphone`, `/api/v1/iphone/phone` | Found in the firmware source, not in the HTTP reference |
| `/api/v1/status`, `/api/v1/pair` | Served by the script host program, not by the clock |

## 2. API analysis

### 2.1 Platforms

| Code | Platform | Display | Notes |
| --- | --- | --- | --- |
| **E** | ESP32: Ulanzi TC001 and DIY | 32–128 × 8 | Buzzer, DFPlayer. Stores MP3s but does not play them |
| **S** | ESP32-S3 DIY | 32–128 × 8 | Adds MP3, synthesizer and radio with PSRAM and an amplifier |
| **T** | Ulanzi TC002 | 52 × 16 | Runs `awtrix-linux` on its real hardware (it reports the platform `tc002`). Speaker, speech, voice assistant, gamepads, layouts |
| **L** | `awtrix-linux`, headless | configurable | The same program as on the TC002, built for Linux and run without hardware, for example in a container. No audio, Wi-Fi setup or updates there. Reboot, sleep, settings reset and factory reset end the process |

`GET /api/v1/capabilities` reports the platform (`platform.id`: `esp32`,
`esp32s3`, `tc002`, `linux`; the TC002 reports `tc002` although it runs
`awtrix-linux`), display size, fonts, effect, transition, overlay
and palette names, audio flags, sensors, GPIO rules and optional feature flags.
The library reads it instead of hard-coding these values.

### 2.2 Transport

- Plain HTTP at `http://<host>[:port]`. The port is 80 unless `webPort` was
  changed (E, S; setup mode always uses 80). T always uses 80. L uses its
  `--port` option (default 8080).
- Optional HTTP Basic authentication, off by default. When on, it protects
  every route.
- JSON bodies with `camelCase` keys. `PUT` and `PATCH` with any other
  `Content-Type` answer `415`.
- Exceptions: script source is sent as raw text, uploads are
  `multipart/form-data`, voice clips are raw audio bytes, `GET /version`
  answers plain text.
- Durations are integer milliseconds (keys end in `Ms`).
- Colors are accepted as `"#RRGGBB"`, `"RGB"`, `[r,g,b]`, `["HSV",h,s,v]` or a
  packed integer. Most answers use `"#RRGGBB"`. App config descriptors and
  screen pixels use integers.
- `null` has a meaning (inherit or off) and differs from a missing key.

### 2.3 Errors

Failed requests answer `{"error": {"code", "message", "field"?}}`. `code` is
stable, `message` may change, `field` is optional. `POST /api/v1/restore` is
the exception: once the backup has arrived, it answers `{"ok", "error"?,
"applied", "warnings"}` with `200` when the backup was restored and `400` when
it was refused. `error` is then a plain message, not a code. Its other errors
use the normal error body: no file or an interrupted upload (`400 badRequest`),
`401`, `403` and `507` (restored, not saved yet).

### 2.4 Setup mode

While the clock runs its setup hotspot, only these work: device, capabilities
and system reads, Wi-Fi scan, `PUT /api/v1/system` with `wifiSsid`, `wifiPass`
and `hostname`, reboot, and restore. Everything else answers `403`.

### 2.5 Behavior the library must handle

| # | Firmware behavior | Library response |
| --- | --- | --- |
| Q1 | A payload value of the wrong type is silently ignored (except `iconGap`) | Typed models, validated before sending |
| Q2 | Mood light `brightness` is not range-checked: 300 becomes 44 | Reject values outside 0–255 |
| Q3 | Indicator `blinkMs` and `fadeMs` outside 0–65535 become 0 | Reject them |
| Q4 | An indicator update without `blinkMs`/`fadeMs` stops blinking and fading | Document it on the method |
| Q5 | A script that fails to compile still installs with status 200 | Return the `error` object and offer `raise_for_error()` |
| Q6 | `PUT /api/v1/apps/order` switches on every app missing from `disabled` | Require `disabled`. Offer `set_enabled()` for single apps |
| Q7 | Broken JSON on `PUT /api/v1/apps/active` is read as an app name | Always send a JSON object |
| Q8 | `{}` as a script config patch restarts the script | Do not send empty patches |
| Q9 | An empty body on `POST /api/v1/notifications` fails, `{}` queues an empty notification | Require content |
| Q10 | `507` with `applied, not saved yet` (app order, app enabled, radio stations, system configuration) or `restored, not saved yet` (restore) means the change is active but not saved, so a reboot can lose it. T also retries saving by itself | Separate exception subclass for both messages |
| Q11 | Wi-Fi scan answers `202` until done and delivers the result only once | Poll with a timeout and return the list |
| Q12 | Reboot, sleep and reset answer before they act | Offer `wait_until_online()` |
| Q13 | A successful firmware upload may drop the connection | Confirm by polling the version |
| Q14 | Pushed apps are kept in memory only | Document it. Optional re-push helper |
| Q15 | An array push to `name` creates `name0`, `name1`, … | Expose as `push_many()` |
| Q16 | `PUT /api/v1/system` ignores unknown keys | Allow only known fields |
| Q17 | On TC002, drawing in pushed apps uses a 26 × 8 grid while `enlargeApps` is on | Document it and expose the setting |
| Q18 | OAuth, secrets and voice changes need an `X-Awtrix-*` header and an `Origin` header naming the device | See [decision D4](#8-decisions) |

### 2.6 Limits

| Limit | Value |
| --- | --- |
| JSON body | 8192 bytes (E, S), 2 MiB (T) |
| JSON nesting | 16 levels |
| App and script names | `[A-Za-z0-9_-]{1,32}`, not `active`, `next`, `previous`, `order` |
| Melody names | `[A-Za-z0-9_-]{1,24}` |
| Pushed apps / notification queue | 50 / 32 |
| Chart values / extra icons | 16 (extra values dropped) / 4 |
| Radio stations | 32, name 1–24 characters, URL up to 255 |
| Voice clip | 2 MiB |
| Sound list | 1–4 entries |

## 3. Architecture

### 3.1 Package layout

```text
src/awtrixng/
  __init__.py        public exports
  py.typed
  client.py          AwtrixClient
  aio.py             AsyncAwtrixClient
  _transport.py      auth, timeouts, retries, error mapping
  _requests/         builds requests and parses answers, no I/O
  models/            Pydantic models: colors, payload, sound, settings, system,
                     state, apps
  exceptions.py
  discovery.py       UDP search, optional mDNS
```

The request and parsing logic does no I/O, so the sync and async clients share
it and only differ in how they send.

### 3.2 Technology

| Choice | Proposal | Reason |
| --- | --- | --- |
| Python | 3.11 or newer | Already set in `pyproject.toml` |
| HTTP | `httpx` (decided) | Sync and async in one library, mockable transport |
| Models | Pydantic 2 (decided) | Validation, `camelCase` aliases and parsing of answers |
| Discovery | stdlib `socket`, `zeroconf` as extra `awtrixng[mdns]` | UDP search needs nothing extra |
| Tooling | `uv`, `pytest`, `ruff`, `mypy --strict` | |

### 3.3 Public interface (sketch)

```python
from awtrixng import AwtrixClient, Notification, Sound

with AwtrixClient("awtrix.local", username="admin", password="secret") as clock:
    print(clock.device.state().current_app)

    clock.notifications.send(
        Notification(
            text="Doorbell",
            icon="1234",
            text_color="#FF0000",
            hold=True,
            name="doorbell",
            sound=Sound.rtttl("d:d=4,o=5,b=120:c,e,g"),
        )
    )
    clock.notifications.dismiss("doorbell")
```

The asynchronous client uses the same names with `await`.

### 3.4 Design rules

- **Resource groups:** `device`, `settings`, `display`, `apps`, `scripts`,
  `notifications`, `indicators`, `audio`, `system`, `files`, `icons`,
  `maintenance`, and the platform groups `voice`, `speech`, `gamepad`,
  `mqtt_tls`, `oauth`, `secrets`, `activation`, `script_host`.
- **Naming:** `snake_case` in Python, mapped to `camelCase` on the wire by an
  alias generator. Set an explicit alias where it does not produce the exact
  key (check names with digits, such as `time24h`), and test every wire name.
- **Unset and null:** serialize with `exclude_unset=True`. A field that was not
  set is omitted. A field set to `None` is sent as `null`.
- **Durations:** accept `int` milliseconds or `timedelta`.
- **Forward compatibility:** response models use `extra="allow"`, so unknown
  fields stay readable in `model_extra`. Effect, transition, overlay, palette
  and font names stay strings.
- **Validation:** models enforce types, which covers Q1. Beyond types, check
  locally only what protects URLs (names), what the firmware accepts silently
  (Q2, Q3) and the body size. The device stays the authority for everything
  else.

Request and response models have separate base classes:

| Base class | Configuration | Reason |
| --- | --- | --- |
| Request | `strict=True`, `extra="forbid"`, `validate_assignment=True` | No silent type conversion, typos fail early |
| Response | `extra="allow"`, not strict | Newer firmware does not break parsing |

Colors, durations and enumerations need custom types or validators, so that
strict mode still accepts the input forms listed in this document.

Rules for connections:

- **Retries:** automatic only for `503 serviceBusy`, honoring `Retry-After`,
  with a retry limit. Never retry a `POST` after a timeout, because it may have
  been applied.
- **Concurrency:** send one request at a time per client by default. This is a
  precaution for small hardware, not a documented limit.

### 3.5 Exceptions

| Exception | Raised for |
| --- | --- |
| `AwtrixError` | Base class |
| `ConnectionFailed`, `RequestTimeout` | Network problems |
| `ApiError` | Base for error answers, with `status`, `code`, `message`, `field` |
| `BadRequestError` | 400 (`invalidJson`, `invalidName`, `invalidPath`, …) |
| `AuthenticationError` | 401 |
| `ForbiddenError` | 403 (`forbidden`, `forbiddenOrigin`) |
| `NotFoundError` | 404 |
| `ConflictError` | 409 (`nameTaken`, `scriptChanged`; E, S: `scriptsOnHost`; T: `notNewer`, `updateBusy`, `gamepadsFull`, `voiceUnavailable`, and `insufficientStorage` for an update that does not fit) |
| `PayloadTooLargeError` | 413 (`payloadTooLarge`, also raised locally before sending; T: `insufficientMemory` from `POST /update`) |
| `InvalidValueError` | 422 |
| `InsufficientStorageError` | 507, subclass `NotPersistedError` for Q10 |
| `UnavailableError` | 503, subclass `DeviceBusyError` for `serviceBusy` |
| `UnsupportedFeatureError` | The platform or capability lacks the feature |
| `ScriptError` | Raised by `raise_for_error()` on a script result |

Unknown codes and statuses raise `ApiError`. Invalid input to a model raises
`pydantic.ValidationError` before anything is sent. The 422 exception has a
different name to avoid confusing the two.

### 3.6 Security

- Basic authentication over HTTP is not encrypted. State this in the README.
- Never log passwords, tokens, pairing keys or API keys. Store them as
  `SecretStr` and reveal them only when building the request.
- Do not follow redirects to another host with credentials.
- Require `confirm=True` for factory reset, settings reset, firmware upload and
  restore.
- Methods that need the web UI headers
  ([decision D4](#8-decisions)) work only with `allow_web_ui_routes=True` on the
  client. Without it they fail before sending a request.

## 4. Feature list

**Platforms:** `all` means E, S, T. Availability on L must be confirmed by the
integration tests. **Phase** refers to [section 5](#5-implementation-plan).

### 4.1 Device

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F01 | State and statistics | `GET /api/v1/device` | `device.state()` | all | 1 |
| F02 | Firmware version | `GET /api/v1/version` | `device.version()` | all | 1 |
| F03 | Version as plain text | `GET /version` | `device.wait_until_online()` (polls this route) | all | 1 |
| F04 | Capabilities (cached, refreshable) | `GET /api/v1/capabilities` | `device.capabilities()` | all | 1 |
| F05 | Reboot | `POST /api/v1/device/reboot` | `device.reboot()` | all | 6 |
| F06 | Deep sleep | `POST /api/v1/device/sleep` | `device.sleep(duration)` | E, S | 6 |
| F07 | Factory reset | `POST /api/v1/device/factory-reset` | `maintenance.factory_reset()` | all | 6 |
| F08 | Read and follow the log | `GET /api/v1/logs` | `device.logs()`, `device.follow_logs()` | all | 6 |

The state includes network, MQTT and mirroring status, memory, brightness,
current app, indicators and, depending on the hardware, light, battery and
climate sensor values. Log following must cope with numbering that restarts
after a reboot.

### 4.2 Display and indicators

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F09 | Display state | `GET /api/v1/display` | `display.state()` | all | 2 |
| F10 | Power and global weather overlay | `PATCH /api/v1/display` | `display.on()`, `off()`, `set_overlay()` | all | 2 |
| F11 | Set mood light (color or kelvin) | `PUT /api/v1/display/moodlight` | `display.set_moodlight()` | all | 2 |
| F12 | Mood light off | `DELETE /api/v1/display/moodlight` | `display.clear_moodlight()` | all | 2 |
| F13 | Screen capture, optional image export | `GET /api/v1/display/screen` | `display.screen()` | all | 2 |
| F14 | Set indicator 1–3: color, blink, fade | `PUT /api/v1/indicators/{id}` | `indicators.set()` | all | 2 |
| F15 | Clear indicator | `DELETE /api/v1/indicators/{id}` | `indicators.clear()` | all | 2 |

### 4.3 Notifications and pushed apps

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F16 | Send a notification | `POST /api/v1/notifications` | `notifications.send()` | all | 2 |
| F17 | Dismiss the shown one | `DELETE /api/v1/notifications/active` | `notifications.dismiss()` | all | 2 |
| F18 | Dismiss by name | `DELETE /api/v1/notifications/{name}` | `notifications.dismiss(name)` | all | 2 |
| F19 | Create or replace pushed apps | `PUT /api/v1/apps/pushed/{name}` | `apps.push()`, `apps.push_many()` | all | 2 |
| F20 | Delete an app of any kind | `DELETE /api/v1/apps/{name}` | `apps.delete()` | all | 2 |

Payload features, shared by notifications and pushed apps (phase 2):

| ID | Group | Keys |
| --- | --- | --- |
| P01 | Text and colored fragments | `text`, `textCase`, `font`, `textColor`, `textBlinkMs`, `textFadeMs`, `textAlign`, `textOffsetX`, `textInFront` |
| P02 | Scrolling | `scroll`: `mode`, `direction`, `entry`, `whenFits`, `speed`, `gap`, `holdMs` |
| P03 | Icons, with a data URL helper for GIF and JPEG | `icon`, `iconMode`, `iconOffsetX`, `iconGap`, `icons` |
| P04 | Timing | `durationMs`, `repeat`, `lifetimeMs`, `lifetimeExpiry` (lifetime: pushed apps only) |
| P05 | Charts and progress | `barChart`, `lineChart`, `chartAutoscale`, `chartColor`, `progress`, `progressColor`, `progressTrackColor` |
| P06 | Background and animation | `backgroundColor`, `effect`, `effectSpeed`, `overlay` |
| P07 | Palettes: name, color list or positioned stops | `palette`, `paletteBlend`, `paletteSpan`, `paletteSpeed` |
| P08 | Drawing builder: `pixel`, `pixels`, `line`, `rect`, `rectFill`, `circle`, `circleFill`, `text`, `bitmap` | `draw` |
| P09 | Notification options | `name`, `hold`, `stack`, `wakeup`, `sound` |
| P10 | Layouts with up to 16 regions (T, phase 7) | `layout`: `version`, `regions`, `backgroundColor`, `effect`, `effectSpeed`, `overlay`, `palette`, `paletteBlend`, `paletteSpan`, `paletteSpeed` |

`layout` replaces the visual keys. Next to it only `durationMs`, `repeat`,
`lifetimeMs`, `lifetimeExpiry` and the notification options are allowed.

### 4.4 App rotation

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F21 | List apps with state, origin, errors, metadata | `GET /api/v1/apps` | `apps.list()` | all | 3 |
| F22 | Show an app | `PUT /api/v1/apps/active` | `apps.show(name, fast=False)` | all | 3 |
| F23 | Next app | `POST /api/v1/apps/next` | `apps.next()` | all | 3 |
| F24 | Previous app | `POST /api/v1/apps/previous` | `apps.previous()` | all | 3 |
| F25 | Set order and disabled apps | `PUT /api/v1/apps/order` | `apps.set_order()` | all | 3 |
| F26 | Enable or disable one app | `PUT /api/v1/apps/{name}/enabled` | `apps.set_enabled()` | all | 3 |
| F27 | Read built-in app settings | `GET /api/v1/apps/builtin/{name}/config` | `apps.builtin_config()` | all | 3 |
| F28 | Change built-in app settings | `PATCH /api/v1/apps/builtin/{name}/config` | `apps.update_builtin_config()` | all | 3 |

### 4.5 Settings

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F29 | Read settings | `GET /api/v1/settings` | `settings.get()` | all | 3 |
| F30 | Partial update, returns all settings | `PATCH /api/v1/settings` | `settings.update()` | all | 3 |
| F31 | Reset and restart | `POST /api/v1/settings/reset` | `settings.reset()` | all | 3 |

Settings groups to model:

| Group | Keys |
| --- | --- |
| Brightness and color | `autoBrightness`, `brightness`, `saturation`, `gamma`, `colorCorrection`, `colorTint` |
| Text | `textColor`, `uppercase`, `scroll`, `enlargeApps` (T) |
| Rotation | `autoTransition`, `appDurationMs`, `transitionEffect`, `transitionDirection`, `transitionDurationMs` |
| Clock | `timeMode`, `clockFace` (T), `timeColor`, `calendarHeaderColor`, `calendarTextColor`, `calendarBodyColor`, `calendarAnimation` (T), `time24h`, `timeLeadingZero`, `timeShowSeconds`, `timeShowAmPm`, `timeSeparatorMode` |
| Date and weekday bar | `dateOrder`, `dateSeparator`, `dateYearMode`, `dateShowWeekday`, `dateMonthNames`, `dateColor`, `weekdayBar`, `dateWeekdayBar` |
| Sensor apps | `useCelsius`, `temperatureColor`, `humidityColor`, `batteryColor` |
| Sound and buttons | `volume`, `radioVolume` (S, T), `appVolume`, `alertVolume`, `bootSound` (T), `musicSource` (T), `blockNavigation` |

### 4.6 Audio

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F32 | Playback state and stations | `GET /api/v1/audio` | `audio.state()` | all | 4 |
| F33 | Play a sound or fallback list | `POST /api/v1/audio/play` | `audio.play()` | all | 4 |
| F34 | Stop all or one group | `POST /api/v1/audio/stop` | `audio.stop()` | all | 4 |
| F35 | Play a WAV or MP3 recording once | `POST /api/v1/audio/clip` | `audio.play_clip()` | T | 7 |
| F36 | List melodies | `GET /api/v1/audio/melodies` | `audio.melodies.list()` | all | 4 |
| F37 | Save a melody | `PUT /api/v1/audio/melodies/{name}` | `audio.melodies.save()` | all | 4 |
| F38 | Delete a melody | `DELETE /api/v1/audio/melodies/{name}` | `audio.melodies.delete()` | all | 4 |
| F39 | List MP3s | `GET /api/v1/audio/mp3` | `audio.mp3.list()` | all | 4 |
| F40 | Upload an MP3 | `POST /api/v1/audio/mp3` | `audio.mp3.upload()` | all | 4 |
| F41 | Delete an MP3 | `DELETE /api/v1/audio/mp3/{name}` | `audio.mp3.delete()` | all | 4 |
| F42 | Rename an MP3 | `POST /api/v1/audio/mp3/rename` | `audio.mp3.rename()` | all | 4 |
| F43 | Read radio stations | `GET /api/v1/audio/stations` | `audio.stations.get()` | S, T, L | 4 |
| F44 | Replace radio stations | `PUT /api/v1/audio/stations` | `audio.stations.replace()` | S, T, L | 4 |

A sound object has exactly one source: `file`, `rtttl`, `song` (S, T),
`speech` (T), `track` (E, S) or `station` (S, T), plus optional `loop`.
`station` is not allowed with `loop`, in lists or in notifications. `nextBar`
is for scripts only and is not exposed.

### 4.7 Files and icons

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F45 | List a folder and storage use | `GET /api/v1/files` | `files.list()` | all | 4 |
| F46 | Upload icons, melodies, palettes, MP3s | `POST /api/v1/files` | `files.upload()` | all | 4 |
| F47 | Delete a file | `DELETE /api/v1/files` | `files.delete()` | all | 4 |
| F48 | Download a stored file | `GET /ICONS/*`, `/MELODIES/*`, `/PALETTES/*`, `/MP3/*`, `/SCRIPTS/*`, `/apploop.json`, `/radio.json` | `files.download()` | all | 4 |
| F49 | Rename an icon | `POST /api/v1/icons/rename` | `icons.rename()` | all | 4 |
| F50 | List icon Hub links | `GET /api/v1/icons/origins` | `icons.origins()` | all | 4 |
| F51 | Save an icon Hub link | `PUT /api/v1/icons/origins` | `icons.set_origin()` | all | 4 |
| F52 | Remove an icon Hub link | `DELETE /api/v1/icons/origins` | `icons.delete_origin()` | all | 4 |

### 4.8 Scripts

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F53 | Download source | `GET /api/v1/apps/script/{name}` | `scripts.source()` | all | 5 |
| F54 | Install or replace | `PUT /api/v1/apps/script/{name}` | `scripts.install()` | all | 5 |
| F55 | Update only if unchanged, with rollback | `PUT /api/v1/apps/script-update/{name}` | `scripts.update()` | all | 5 |
| F56 | Read script settings | `GET /api/v1/apps/{name}/config` | `scripts.config()` | all | 5 |
| F57 | Change script settings | `PATCH /api/v1/apps/{name}/config` | `scripts.update_config()` | all | 5 |
| F58 | Read stored data | `GET /api/v1/apps/{name}/data` | `scripts.data()` | all | 5 |
| F59 | Change stored data | `PATCH /api/v1/apps/{name}/data` | `scripts.update_data()` | all | 5 |
| F60 | List script sounds with SHA-256 | `GET /api/v1/apps/script/{name}/sounds` | `scripts.sounds.list()` | all | 5 |
| F61 | Upload a script sound | `POST /api/v1/apps/script/{name}/sounds` | `scripts.sounds.upload()` | all | 5 |
| F62 | Delete one sound | `DELETE /api/v1/apps/script/{name}/sounds/{sound}` | `scripts.sounds.delete()` | all | 5 |
| F63 | Delete all sounds | `DELETE /api/v1/apps/script/{name}/sounds` | `scripts.sounds.delete_all()` | all | 5 |
| F64 | Values shared between scripts | `GET /api/v1/scripts/shared` | `scripts.shared()` | all | 5 |

Removing a script (F20) keeps its sounds. Offer `scripts.remove(name,
sounds=True)` to delete both. On a clock paired with a script host, reading
source, settings or data answers `409 scriptsOnHost`.

### 4.9 System and maintenance

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F65 | Read configuration, secrets only on request | `GET /api/v1/system` | `system.get(include_secrets=False)` | all | 6 |
| F66 | Change configuration | `PUT /api/v1/system` | `system.update()` | all | 6 |
| F67 | Wi-Fi scan | `GET /api/v1/system/wifi-scan` | `system.wifi_scan()` | all | 6 |
| F68 | Firmware upload, image checked against `updateImage` of `GET /api/v1/device` | `POST /update` | `maintenance.update_firmware()` | all | 6 |
| F69 | Restore a backup ZIP | `POST /api/v1/restore` | `maintenance.restore()` | all | 6 |

System fields cover Wi-Fi and static IP, MQTT (with TLS on T and L) and Home
Assistant discovery, time server and time zone, hostname and web login,
mirroring to and from other clocks, and miscellaneous switches such as
`scriptingEnabled`. These take effect on E and S only: sensor calibration,
auto-brightness tuning, panel wiring and GPIO pins, `webPort`, the Wi-Fi
timeout and roaming, DFPlayer, Art-Net, `tempDecimals` and the script host
pairing. T ignores the pin fields. Pin errors (E, S) answer
`400 invalidPinConfig`. A wrong network setting can make the clock
unreachable, so the documentation must warn about it.

### 4.10 Platform-specific features

| ID | Feature | Operation | Python | Platforms | Phase |
| --- | --- | --- | --- | --- | --- |
| F70 | Script host status | `GET /api/v1/scripthost` | `script_host.status()` | E, S, L | 7 |
| F71 | Script host actions (pairing key only) | `POST /api/v1/scripthost/act` | `script_host.act()` | E, S, L | 7, optional |
| F72 | Gamepad state | `GET /api/v1/gamepad` | `gamepad.state()` | T, L | 7 |
| F73 | Pair a gamepad | `POST /api/v1/gamepad/pair` | `gamepad.pair()` | T | 7 |
| F74 | Forget a gamepad | `DELETE /api/v1/gamepad/{id}` | `gamepad.forget()` | T | 7 |
| F75 | Start a virtual gamepad | `POST /api/v1/gamepad/remote` | `gamepad.start_remote()` | T, L | 7, optional |
| F76 | End a virtual gamepad | `DELETE /api/v1/gamepad/remote/{session}` | `gamepad.stop_remote()` | T, L | 7, optional |
| F77 | MQTT TLS trust state | `GET /api/v1/mqtt/tls` | `mqtt_tls.state()` | T, L | 7 |
| F78 | Upload broker CA | `PUT /api/v1/mqtt/tls/ca` | `mqtt_tls.set_ca()` | T, L | 7 |
| F79 | Delete broker CA | `DELETE /api/v1/mqtt/tls/ca` | `mqtt_tls.delete_ca()` | T, L | 7 |
| F80 | Voice assistant state | `GET /api/v1/voice` | `voice.state()` | T | 7 |
| F81 | Change voice assistant | `POST /api/v1/voice` | `voice.update()` | T | 7, D4 |
| F82 | Start voice assistant | `POST /api/v1/voice/start` | `voice.start()` | T | 7, D4 |
| F83 | Read speech voice | `GET /api/v1/speech/voice` | `speech.voice()` | T | 7 |
| F84 | Upload voice pack | `POST /api/v1/speech/voice` | `speech.upload_voice()` | T | 7 |
| F85 | Restore built-in voice | `DELETE /api/v1/speech/voice` | `speech.delete_voice()` | T | 7 |
| F86 | Read activation consent | `GET /api/v1/activation` | `activation.get()` | T | 7 |
| F87 | Answer activation consent | `PUT /api/v1/activation` | `activation.set()` | T | 7 |
| F88 | List script sign-ins | `GET /api/v1/oauth` | `oauth.list()` | T, L | 7 |
| F89 | One sign-in | `GET /api/v1/oauth/{name}` | `oauth.get()` | T, L | 7 |
| F90 | Save client ID and secret | `POST /api/v1/oauth/{name}` | `oauth.set_client()` | T, L | 7, D4 |
| F91 | Start sign-in | `POST /api/v1/oauth/{name}/start` | `oauth.start()` | T, L | 7, D4 |
| F92 | Finish sign-in | `POST /api/v1/oauth/{name}/code` | `oauth.finish()` | T, L | 7, D4 |
| F93 | Sign out | `DELETE /api/v1/oauth/{name}` | `oauth.sign_out()` | T, L | 7, D4 |
| F94 | Scripts that use API keys | `GET /api/v1/secrets` | `secrets.list()` | T, L | 7 |
| F95 | Key status of a script | `GET /api/v1/secrets/{name}` | `secrets.get()` | T, L | 7 |
| F96 | Save or erase keys | `PUT /api/v1/secrets/{name}` | `secrets.set()` | T, L | 7, D4 |
| F97 | Erase one key | `DELETE /api/v1/secrets/{name}/{key}` | `secrets.delete()` | T, L | 7, D4 |

The virtual gamepad also needs a UDP sender: 32-byte datagrams, at least every
100 ms. Routes behind a capability flag answer `404` when the flag is missing.
Report that as `UnsupportedFeatureError`. On E and S paired with a script host,
the flags `oauth`, `secret` and `tcp` name the modules of the script host, not
routes of the clock. So F88 to F97 check the platform (T, L) as well as the
flag.

### 4.11 Library features

| ID | Feature | Phase |
| --- | --- | --- |
| L01 | Sync and async clients with context managers | 1 |
| L02 | Basic authentication, custom port, timeouts | 1 |
| L03 | Exception hierarchy and busy retries | 1 |
| L04 | Color type with all input forms | 1 |
| L05 | Capability checks before platform features | 1 |
| L06 | Local name, range and body size validation | 2 |
| L07 | `wait_until_online()` after restarts | 6 |
| L08 | Discovery: UDP broadcast (send `FIND_AWTRIXNG` to port 4210, receive on 4211) | 6 |
| L09 | Discovery: mDNS `_awtrixng._tcp` (optional extra) | 6 |
| L10 | Setup mode helper: scan, set Wi-Fi, reboot | 6 |
| L11 | Command line tool `awtrixng` | Later, once the library is stable |
| L12 | Backup creation from API reads (the API has no backup route) | Optional, done |
| L13 | Re-push pushed apps after a reboot | Optional, done |

## 5. Implementation plan

Each phase ends with passing tests, type checks and updated documentation.

| Phase | Content | Features | Done when | Release |
| --- | --- | --- | --- | --- |
| 0 | Package skeleton, `httpx`, `pydantic`, dev tools, CI | none | `uv sync`, `uv build` and an empty test run succeed | none |
| 1 | Transport, errors, colors, device and capabilities | F01–F04, L01–L05 | Both clients read state from a test server | none |
| 2 | Notifications, pushed apps, payload, display, indicators | F09–F20, P01–P09, L06 | The example in 3.3 works on a TC001 and a TC002 | 0.1.0 |
| 3 | App rotation and settings | F21–F31 | Settings round-trip without changes | 0.2.0 |
| 4 | Audio, files, icons | F32–F34, F36–F52 | Upload, list, play, download and delete work | 0.3.0 |
| 5 | Scripts | F53–F64 | Install, configure, update and remove work | 0.4.0 |
| 6 | System, maintenance, logs, discovery | F05–F08, F65–F69, L07–L10 | Mock tests pass, manual check on TC001 and TC002 | 0.5.0 |
| 7 | TC002 and script host features, layouts | F35, F70–F97, P10 | TC002 features checked on a TC002, script host features on a TC001 with a script host | 0.6.0 |
| 8 | Hardware validation of every feature, stable interface | All features | Every feature proven on a TC001 and a TC002, public interface reviewed and documented | 1.0.0 |

## 6. Testing

| Level | Approach | Runs |
| --- | --- | --- |
| Unit | Serialization, validation, colors, error mapping | Every change |
| Mocked HTTP | `httpx.MockTransport`: method, path, headers, body, errors. Sync and async | Every change |
| Route coverage | Compare implemented operations with section 4 and with new upstream releases | Every release |
| Integration | `awtrix-linux` in a container | CI and on request |
| Hardware | Read-only by default. Writes only with an explicit option | Manual |

### Hardware coverage

| Platform | Available | Tested with |
| --- | --- | --- |
| E (ESP32) | Yes, Ulanzi TC001 | Hardware and mocks |
| T (TC002) | Yes, Ulanzi TC002, which runs `awtrix-linux` on its hardware | Hardware and mocks |
| S (ESP32-S3) | No | Mocks only. Platform-specific behavior is marked experimental |
| L (`awtrix-linux`) | Through a container. The TC002 runs the same program | Integration tests |

Both clocks need AWTRIX NG 1.3.0 or newer (D5). The tests read their
addresses and logins from environment variables, which are never committed.

### Notes on the test tools

- `awtrix-linux` runs the real firmware core. The TC002 runs it on its
  hardware, so a route that the container serves is a good guide for the TC002,
  but a TC002 can differ in what the hardware adds (audio, sensors). It builds
  on Linux only; on macOS
  use a Linux container as described in
  [Building from source](https://blueforcer.github.io/awtrix-ng/tc002/developers/building/).
  Start it with `--lan --listen 0.0.0.0` to reach it from outside the
  container.
- It has no audio, sensors, Wi-Fi setup or firmware updates, so those need
  mocks or hardware.
- Reboot, sleep, settings reset and factory reset end the process
  (`device.sleep()` is refused there, F06), and a factory reset first empties
  the data directory. A container needs a restart policy to come back. Tests
  that restart the program, including those of `wait_until_online()`, start a
  container of their own with `--restart unless-stopped`
  (`tests/integration/containers.py`). The shared containers of
  `tests/integration/run.sh` have none, and no test restarts them.
- Factory reset, firmware upload, restore and system changes are never part of
  automated hardware tests.

## 7. Risks

| Risk | Mitigation |
| --- | --- |
| The firmware changes often | Record the tested version, keep unknown fields, check release notes |
| Platforms differ | Capability checks and a test matrix per platform |
| No ESP32-S3 clock available for testing | Cover it with mocks and mark its specific behavior experimental |
| The firmware is licensed under PolyForm Noncommercial 1.0.0, this library under MIT | Do not copy firmware code, documentation text or the OpenAPI file into this repository without checking the license. Write own test fixtures |
| Documentation and firmware disagree | Integration tests decide, and report differences upstream |

## 8. Decisions

| ID | Question | Decision |
| --- | --- | --- |
| D1 | HTTP library | `httpx` |
| D2 | Model library | Pydantic |
| D3 | Both clients from the start? | Yes, synchronous and asynchronous, because adding one later costs more |
| D4 | Send the `X-Awtrix-*` and `Origin` headers that the web UI uses (F81, F82, F90–F93, F96, F97)? The reference shows them in `curl` examples, but says they keep other pages (and for voice, scripts) from changing these settings | Opt-in only, with `allow_web_ui_routes=True` on the client. Off by default |
| D5 | Support older firmware? | No. Support starts with 1.3.0 |
| D6 | Test hardware | Ulanzi TC001 and Ulanzi TC002 |
