# Changelog

All notable changes to this package are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the package uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.7.0] - 2026-12-22

This release adds a backup of the library's own kind and its export to the
layout of the ZIP file of the web UI, the push again of the apps after a
restart, the virtual gamepad of a phone and the actions of the script host. It
also fixes faults that a review of the specification and the code found: the
platform rule of the script sign-ins and the API keys, the limits of durations
and of the palette span, the client password kept as a `SecretStr`, the handling
of a folder given as a file, and the checks of a `Backup`. CI runs the unit
tests on Windows as well. The backup, the virtual gamepad and the actions of the
script host are experimental. It is alpha software.

What is listed here was seen on `awtrix-linux` at most. Nothing was seen on a
TC001 or a TC002. The release ships without the manual hardware test. It is
followed by a validation phase, in which every feature is to be proven on a
TC001 and a TC002, and version 1.0.0 is released when those tests succeed.

### Added

#### Library backup (experimental)

- `maintenance.create_backup(include_secrets=False, kinds=None)` on both
  clients reads the settings, the system configuration, the order of the apps,
  the radio stations, the files of the four folders, the links of the icons
  and the scripts into a `Backup`, and `maintenance.restore_backup(backup,
  confirm=False, kinds=None, system=False, dry_run=False)` puts it back. This
  is a format of the library: `maintenance.restore` refuses it, and
  `Backup.from_bytes` refuses the ZIP file of the web UI. The clock has no
  route that makes a backup.
- `Backup` has `to_bytes`, `from_bytes`, `save(path, overwrite=False)`, `load`
  and `describe`. `save` writes a file for its owner only (mode 0600), and
  Windows ignores the mode bits. The reader is bounded and refuses links,
  encrypted entries and names that are not on its list. New names: `Backup`,
  `BackupDescription`, `BackupError`, `BackupFormatError`, `BackupKind`,
  `BackupFailure`, `BackupRestoreError`, `BackupRestoreResult`,
  `BackupSkipped` and `BackupWarning`. The constructor of `Backup` raises
  `ValueError` for `skipped` and `warnings` that hold anything but
  `BackupSkipped` and `BackupWarning` notes, or more of them than the format
  holds.
- The file is not encrypted and is wholly sensitive. `contains_secrets` covers
  only the four secrets of the system configuration, which
  `include_secrets=True` writes in plain text; the source and data of scripts
  and the addresses of radio stations can hold credentials all the same. The
  API keys, the sign-ins, the CA of the MQTT broker, the voice assistant, the
  pairings of gamepads, the shared values of scripts, the pushed apps and the
  consent of the activation are never read.
- A restore is a merge: it deletes nothing, is not atomic and has no way back.
  A dry run sends nothing. The system configuration is written only with
  `system=True`, last, and only to a clock of the platform of the backup; the
  result has `login_changed`, `wifi_changed` and `restart_needed`, and the
  library never restarts the clock. The apps that are off on the clock stay
  off and the stations of the clock are all kept, except an app or a station
  whose name cannot be sent again (a control character): the clock takes the
  whole list, so such an app is switched on again and such a station is lost,
  and each is counted as `name_not_portable`. A script is written only where
  it differs and can restart up to three times. An entry that the clock
  refuses is recorded, and `BackupRestoreError` with the `BackupRestoreResult`
  is raised at the end or, with `aborted`, when the connection is lost or the
  login is refused. An entry that the clock applied but did not save (507
  "applied, not saved yet") counts as applied and as the warning
  `not_persisted`, sets the flags of the system configuration and raises
  nothing; a restart of the clock before the restore is repeated loses it. Any
  other 507 is the failure `rejected`.
- Seen on `awtrix-linux` with a restore into the same and a second new
  container. A script host, a platform that differs, a lost connection,
  stations over the limit and the flags of the login and the Wi-Fi were not
  seen there, nor was either 507 answer ("applied, not saved yet" or "storage
  full") in `restore_backup`, and nothing was seen on a TC001 or a TC002. The
  steps 49 to 53 of `docs/manual-checks.md` are for the owner.
- `Backup.to_firmware_zip(kinds=None, system=False, wifi_password=None)` writes a
  backup in the layout of the ZIP file of the web UI and returns a
  `FirmwareExport` with `data`, `categories`, `warnings`, `contains_secrets` and
  `save(path, overwrite=False)`. `maintenance.restore` sends the data to the
  clock's own restore, which a clock in setup mode takes by the upstream
  description. The export sends and writes nothing, and the library format stays
  as it is. The Wi-Fi goes into the file only with its password, a login is
  switched on only with its password, a script host goes in only with its key, and
  what the clock would skip is left out with a warning. The clock replaces the
  settings as a whole, and the order of the apps, the stations and the links of
  the icons. The export was checked with made-up clocks, and
  `tests/integration/test_backup_firmware.py` ran against `awtrix-linux` with 8
  tests passed and 2 skipped: the synchronous and the asynchronous variant of the
  test of a clock in setup mode, as `awtrix-linux` has no setup mode. New name:
  `FirmwareExport`.
- `maintenance.restore` now says that the clock has no route that makes a
  backup, and that `Backup.to_firmware_zip` makes a file in its layout.

#### Gamepad (experimental)

- `gamepad.start_remote(name=None, player=None)` on both clients opens a session
  for a phone that plays through the clock, and returns a `GamepadRemoteSession`
  with the UDP `port`, the `token`, the `player` and the number of the `session`.
  The route and its answer follow the upstream description and may still change.
  The `token` is a `SecretStr` of 32 hexadecimal digits and a secret: by the
  upstream description it is the only authentication of the datagrams of the
  phone, which travel in clear, so it is never part of `repr`, of a dump, of an
  error or of a log record. The call sends no datagram.
- `name` is `None` or a `str` of at most 32 characters, and `player` is `None`, 1
  or 2 and no `bool`: `ValueError` is raised before anything is sent, with no
  value in the message. By the upstream description a phone that asks for a
  player that another phone plays takes it over.
- The clock needs the capability flag `gamepadRemote`, with no platform named:
  `UnsupportedFeatureError` is raised before the request is sent without it.
  503 `unavailable` (`UnavailableError`) is not asked again, and a busy clock
  (`serviceBusy`) is.
- `awtrix-linux` answered the port 4214 (inside its container), a token and the
  session, took names of 32 characters and refused 33 with 400 `invalidName`, and
  answered 400 `invalidPlayer` for a player that is not 1 or 2. Nothing was seen
  on a TC002, and the 503 was not seen.
- `gamepad.stop_remote(session)` on both clients ends the session of a phone and
  returns `None`. `session` must be an `int` between 1 and 4294967295 and no
  `bool` (`ValueError` otherwise, with no value in the message). A session that is
  unknown or has ended is answered with 404 `notFound` (`NotFoundError`); the
  clock ends a session by itself about a second after the last datagram.
  `awtrix-linux` answered `{"ok":true}` for a live session, and 404 `no such
  session` for it again, and for 0, a leading zero, 11 digits, 4294967296 and a
  text. The clock needs the capability flag `gamepadRemote`.
- The hardware transport refuses both routes with every option, as they lie below
  `/api/v1/gamepad`.
- `GamepadControls`, `GamepadButton` and `encode_controls` of the new module
  `awtrixng.virtual_gamepad` (also exported by `awtrixng`) describe the controls
  of a virtual gamepad and write them as the datagram of 32 bytes of the upstream
  description: the version 1, the 16 bytes of the token, a sequence, the mask of
  the buttons, the D-pad, two sticks and two triggers. `GamepadControls` checks
  every value and converts none: a `bool`, a `float`, a text and a value out of
  its range raise `ValueError`, and the names of buttons are matched in ASCII
  only. `encode_controls` does no I/O, takes the token as 32 hexadecimal digits,
  as a `SecretStr` or as 16 bytes, and never shows it in an error.
- `GamepadSender` of the same module sends the controls to a clock as UDP
  datagrams: `GamepadSender(host, port, token)` resolves the host once, to an IPv4
  address only, and refuses a multicast, the broadcast and the unspecified
  address with `GamepadSendError` before a socket is opened. `send(controls)`
  returns the sequence, which counts up from 1 under a lock and is never reused or
  wrapped (`GamepadSendError` after 4294967295 datagrams), `release()` sends the
  controls with everything released, and `close()` can be called again. It is a
  context manager. UDP gives no feedback: `gamepad.state().remotes` tells whether
  the clock lists the session. The error names the class of the cause and never
  the host, the address or the token, and neither `repr` nor a pickle shows them;
  a pickle is refused. A host that no codec takes, such as a label of more than 63
  characters, an empty label or a lone surrogate, raises `GamepadSendError` as
  well, without the host. A `host` or `port` of another type raises
  `ValueError`.
- `AsyncGamepadSender` does the same from asynchronous code, and blocks nothing:
  `open()` (which `async with` calls) resolves the host with `loop.getaddrinfo`
  and opens a non-blocking socket, and `send`, `release` and `close` are
  coroutines. A task that is cancelled before `send` runs sends nothing and uses
  no sequence, and a datagram that a full buffer of the system cannot take is
  dropped like a lost one, without an error.
- `gamepad.remote(name=None, player=None, *, port=None)` is a context manager of
  both clients (`with` and `async with`). It calls `start_remote`, opens a sender
  to the host of the client and to the port of the answer, or to `port`, and
  yields a `GamepadSession` (`AsyncGamepadSession`) with `info`, `send` and
  `release`. Leaving the block closes the sender and then calls `stop_remote`,
  and ignores a 404, as a session that timed out is gone; any other error is
  raised. If the sender cannot be made, the session is ended as well as it can be
  and the error is raised. Nothing is sent in the background unless
  `keepalive=True` is given, and no confirmation is asked for.
- `keepalive=True` of `GamepadSender`, `AsyncGamepadSender` and `gamepad.remote`
  is off by default. It starts one daemon thread (one `asyncio.Task` for the
  asynchronous classes) with the first `send`, which sends the last controls
  again every `interval` seconds (0.005 to 0.1, 0.05 by default), so that a
  program that sends only when the controls change keeps its session; `close`
  stops it and waits for it. An error of the thread is kept and raised by the
  next `send` or by `close`, never swallowed. By the upstream description a
  missed second ends the session, and `gamepad.stop_remote` after that is
  answered with 404. The thread and the task hold no reference to the sender, so
  that a sender that is dropped without `close` is collected, and its socket is
  closed and the thread or task ends then; `close` or a `with` block remains the
  way. While the keepalive runs, a program that stalls leaves the last controls
  held on the clock, such as a pressed button: `release()` and then `close` end
  that. The datagrams of the keepalive use sequence numbers as well, which last
  about 248 days at 0.005 seconds. A `keepalive` that is no `bool` and an
  `interval` that is no number raise `ValueError`.
- The README, `docs/platforms.md` and `docs/manual-checks.md` describe the
  virtual gamepad: what was seen on `awtrix-linux` (the start, the listing, the
  timeout of about a second, the datagrams that are ignored, the end of a session
  and the 404 after it), what was not (a TC002, a phone, the effect of a button,
  a stick or a trigger), and the steps 44 to 48 for a TC002 with no phone. The
  hardware transport still refuses every request to `/api/v1/gamepad` and carries
  no datagram.

#### Pushed app keeper

- `PushedAppKeeper(client)` and `AsyncPushedAppKeeper(client)` wrap a client and
  remember the apps that are pushed through them, so that they can be pushed
  again after a restart of the clock, which loses them. They are opt-in: the
  clients themselves remember nothing and change nothing, and a call of
  `client.apps.push` or `client.device.reboot` is unknown to a keeper. A keeper
  starts no thread, task or timer and watches nothing.
- `push`, `push_many` and `delete` of a keeper send what the methods of
  `client.apps` send, take the same arguments and raise the same errors. An app
  is copied and remembered only after the clock answered with success, so a
  `ValueError`, an error answer, a lost connection and a timeout remember
  nothing; after a timeout the clock may have taken the app all the same. A name
  that is pushed again keeps its place, a list of `push_many` is one entry, and
  `delete` forgets what was pushed under a name. `forget(name)`, `clear()` and
  `names()` act on the memory only and send nothing.
- `repush()` pushes the remembered entries again, in order, and returns a
  `RepushResult` with the counts `pushed` and `failed`, `aborted` and the
  `failed_names`, which `repr` leaves out. A refusal of the clock for one entry
  is counted and the next entry is tried. A connection that is lost, a timeout
  and a refused login (401 or 403) stop it. `RepushError` with the result is
  raised if anything failed, and the memory is not changed by that. The memory
  lives in the process, is never written to a file and is not part of the
  library backup. The limit of 50 pushed apps is the clock's.
- The messages and the `repr` of the keepers, of `RepushResult` and of
  `RepushError` hold no name and no content of an app, and the keepers log
  nothing. The chained `__cause__` of a `RepushError` that stopped a push again
  and the debug log of the client carry the path of a request, which holds the
  name of an app. Pickling or dumping a result or an error includes the names.
- `reboot(*, timeout=120.0, interval=1.0, wait_for_offline=5.0)` of a keeper
  calls `device.reboot`, then `device.wait_until_online` with the same arguments
  and then pushes the entries again as `repush` does, with its result and its
  errors. The arguments are checked before anything is sent.
  `wait_for_offline` is 5 seconds, not 0, so that the last answers of the old
  program are not taken for a clock that is back. A failed restart pushes
  nothing; a clock that is not back in time raises `RequestTimeout` with the
  memory intact, and `repush` can be called later. Only a restart made by this
  call is known: a call of `client.device.reboot` is not tracked. Seen on
  `awtrix-linux` in a local container, where a restart took 0.2 to 0.6 seconds
  and the apps, the held notifications and the lifetimes of apps were gone
  afterwards; nothing was seen on a TC001 or a TC002. New names:
  `PushedAppKeeper`, `AsyncPushedAppKeeper`, `RepushResult` and `RepushError`.
- An app with a `lifetime_ms` is pushed again with what is left of it, counted
  from its push with the monotonic clock of the client, and at least 1
  millisecond. An app whose lifetime is over is dropped from the memory and
  counted in `RepushResult.expired`, unless its `lifetime_expiry` is `"mark"`:
  the clock keeps such an app, marked, so it is pushed again with 1 millisecond
  and stays in the memory. In a list of `push_many` an app whose lifetime is
  over is pushed with 1 millisecond, as the clock names the apps by their index
  and the others must keep their names; the list is dropped when none of its
  apps has time left or is marked.
  `names()` lists an entry until a push again drops it.
- `send(notification)` and `dismiss(name=None)` of a keeper send what
  `notifications.send` and `notifications.dismiss` send. A notification with
  `hold=True` and a `name` is remembered once the clock took it, and a push again
  sends it again without its `sound` and its `wakeup`, so that nothing is played
  and the display is not switched on. It is not remembered if nothing is left to
  show without the sound. A notification that is not held, or has no name, is
  sent and forgotten. Two held notifications of one name are one entry. `dismiss`
  with a name forgets the entry, also if the clock answers 404; `dismiss()`
  without a name forgets nothing, as the entry that is shown is not known.
  `names()` and `forget(name)` deal with apps only, `clear()` with everything.
  A held notification was gone after a restart on `awtrix-linux`.
- `repush(only_missing=True)` reads `apps.list` first and leaves alone an app,
  or a list whose apps all have the names that the clock gave them (`name0` and
  so on), that the clock still lists; they are counted in the new
  `RepushResult.skipped`. Only the names are compared. It is for a program that
  noticed a restart by other means, and the keeper still watches nothing. A held
  notification cannot be looked up, so this call sends none and counts them in
  `skipped`. An error of the read of the list is raised as it is, and nothing is
  sent. `only_missing` must be a `bool`, otherwise `ValueError` is raised.
- `RepushResult.unsent` counts the entries that a stopped push again did not
  send, the one that stopped it included, and the text of `RepushError` counts
  them as not pushed, so it never says 0 for a stop. Entries whose lifetime is
  over are dropped from the memory after the push again has run, also if it
  stopped; an error of the read of `apps.list` under `only_missing` leaves the
  memory as it was.
- The README (under Pushed apps and under Restarting the clock),
  `docs/apps.md`, `docs/platforms.md`, `docs/releasing.md` and
  `docs/manual-checks.md` describe the keeper: what it remembers, the defaults of
  `reboot`, what is not tracked (a restart by the client, a factory reset), that a
  timeout or a cancelled task is not remembered, that the memory is in the process
  only, and that nothing watches the clock. What was seen on `awtrix-linux` (the
  loss with a restart, the timing, and the interval of 0.5 seconds or more that
  can miss a short restart) is told apart from what the mock transport covers and
  from what was not seen on a TC001 or a TC002. Step 55 of
  `docs/manual-checks.md` is the check on a TC002, by hand.

#### Script host actions (experimental)

- `script_host.act(key, act, /, **fields)` on both clients sends `POST
  /api/v1/scripthost/act` with the JSON body `{"act": act, ...fields}` and
  returns `None`. It is a thin, low-level call: the clock decides which acts and
  fields it knows, and the library only refuses what would break the request or
  show the key (`TypeError` for a `key` that is neither a `str` nor a
  `SecretStr` and an `act` that is no `str`, `ValueError` for an empty key, a key
  that is not visible ASCII, an empty `act`, a field called `act` or `key` and a
  value that is no JSON).
- The pairing key is the only authentication of the request: it is sent as
  `Authorization: Bearer <key>` instead of the login of the client, and is kept
  nowhere, so it is in no body, `repr`, log record or error. The platform must be
  an `esp32`, an `esp32s3` or `linux`, and `UnsupportedFeatureError` is raised for
  a `tc002` before any request. The capabilities are read once with the login of
  the client, so a caller that has only the key gets `AuthenticationError` from a
  clock with a login.
- Seen on `awtrix-linux` after a pairing and a restart: 200 for the acts, 401
  for a missing, wrong or differently written key, 404 for an unpaired clock
  and for `show` of an unknown app, 422 for an unknown `act` and wrong fields,
  and 400 for a body that is no JSON. It also took the Bearer token as a login
  on the version, the device, the apps, the capabilities and the status of the
  script host, with the login switched on, which the library never uses. The
  effect on the display was not read back, and nothing was seen on a TC001, an
  ESP32 or a TC002. Step 56 of `docs/manual-checks.md` is the check on a
  TC001, by hand, and step 57 on a TC002.
- The hardware transport of the tests refuses every request with a Bearer
  token, besides the paths of the script host.

### Changed

- CI runs the unit tests on Windows with Python 3.14 as well, and the README
  under Development names the systems that the tests run on and the tests that
  are skipped on Windows.

### Fixed

- The script sign-ins (`oauth`) and the API keys (`secrets`) were sent to an
  ESP32 or ESP32-S3 clock that is paired with a script host. Such a clock reports
  the modules of the script host in its capabilities, `oauth` and `secret`
  included, but has none of their routes, so the request was answered with 404
  (`NotFoundError`), and a client secret, a sign-in code or API keys could be
  sent to a clock that cannot use them. Both now need the platform `tc002` or
  `linux` besides the flag, and `UnsupportedFeatureError` is raised on `esp32`
  and `esp32s3` before the request is sent. A platform that is not known is
  still let through when the flag is true. The README, `docs/platforms.md` and
  the docstrings describe the rule, and step 54 of `docs/manual-checks.md`
  checks it on a TC001 that is paired with a script host. Nothing of it was seen
  on a clock.

- `discover()` on Windows no longer raises `DiscoveryError` when a datagram
  longer than an answer reaches UDP port 4211. Windows reports such a datagram
  as the error `WSAEMSGSIZE` (10040) instead of cutting it, so a single datagram
  from any device of the network ended the call and the answers that had come
  were lost. The datagram is ignored now, like any other malformed answer, and
  the answers before and after it are kept. `discover_async()` was not
  affected.

- A negative `progress` counted as something to show, so
  `notifications.send(Notification(progress=-1))`, `apps.push` and
  `apps.push_many` sent a notification or an app that the clock showed blank,
  as a negative `progress` draws nothing. Such a notification or app raises
  `ValueError` now, and nothing is sent. A `progress` of 0 still counts, and a
  negative one beside other content is sent as before. The message of the
  error names the field as `progress (0 or more)` in its list of fields.

- A `duration_ms` or `lifetime_ms` above 2147483647 ms is no longer sent to a
  clock of the platform `esp32`, `esp32s3` or `tc002`. By the source of the
  upstream firmware, which was not checked on a clock, the ESP32 and TC002
  builds keep both in 32 bits: a larger value is cut to 32 bits, so a lifetime
  can turn negative (the app is kept for good), a duration negative (the usual
  duration applies), or either small (it ends early). `apps.push`,
  `apps.push_many` and `notifications.send` on both clients now raise
  `UnsupportedFeatureError` there before anything is sent. Such a value costs
  one extra request for the capabilities, which is cached. A clock of the
  platform `linux`, and one whose platform is not known, still gets it;
  `awtrix-linux` on a 32-bit host is not protected. A value up to 2147483647 ms
  does not by itself make the client read the platform.

- `Payload` refuses a `palette_span` above 65535 with `ValueError`. The
  firmware keeps the span in 16 bits and takes a larger one as 65535 without an
  error (upstream source), so such a span was sent and clamped silently. The
  layout models already had the same limit.

- `LayoutRegion.text_blink_ms` and `LayoutRegion.text_fade_ms` take a
  `timedelta` of whole milliseconds as well as `int` milliseconds, as the other
  durations do, and are sent as milliseconds. A `timedelta` was refused with
  "Input should be a valid integer" before. The range stays 0 to 1000000 ms.
  `repeat` stays an `int` count.

- The client configuration no longer holds an `httpx.BasicAuth`, which kept
  the user name and the password as base64 text for the life of the client.
  The password is kept as a `SecretStr` and encoded only when a request is
  built. Credentials that cannot be encoded are still refused when the client
  is created.

- A folder given as the file of `audio.mp3.upload`, `audio.play_clip`,
  `files.upload`, `maintenance.restore`, `maintenance.update_firmware`,
  `scripts.sounds.upload` and `speech.upload_voice` on both clients, and of
  `icon_data_url`, raises `IsADirectoryError` on Windows too, as documented.
  Windows raised `PermissionError`. On Linux a folder without read rights also
  gives `IsADirectoryError` now.

- The message of the `ValueError` for a field beside a `layout` named only
  `duration_ms` and `repeat` as allowed. It names every field that may stand
  beside a layout now: `lifetime_ms` and `lifetime_expiry` for a `PushedApp`,
  and `name`, `hold`, `stack`, `wakeup` and `sound` for a `Notification`. The
  docstring of `Payload`, the README and `docs/payload.md` name them as well.

- The docstrings of `LayoutBox` and `Layout` gave a TC001 a display of 52 by
  16 pixels. They give the display of a TC002 as 52 by 16 now, and that of
  awtrix-linux as set by `--width` and `--height`, with layouts seen only at
  its default of 52 by 16.

### Not implemented

These features are left out of this release:

- a command-line tool, which is planned for later, once the library is stable;
- the reading of the ZIP file of the web UI: `Backup.from_bytes` refuses it.

## [0.6.0] - 2026-12-17

This release adds layouts, an audio clip, an option for the client that lets the
operations through that act like the web UI of the clock, and the experimental
features of the script host: its status, the gamepads, the trust in the MQTT
broker, the voice assistant, the speech voice, the activation, the sign-ins of
scripts and the API keys. It is alpha software.

What is listed here was seen on `awtrix-linux` at most. The audio clip was seen
only as an answer 503 and never played, and the voice assistant, the speech voice
and the activation were not seen at all, as a plain `awtrix-linux` container does
not offer them. Nothing was seen on a TC001 or a TC002. The release ships
without the manual hardware test, so the criterion of phase 7 of the
specification that the features of the TC002 are checked on a TC002 is not met.
The full manual test is planned before version 1.0.0.

### Added

#### Web UI routes

- `AwtrixClient` and `AsyncAwtrixClient` take `allow_web_ui_routes`, which is
  `False` by default and must be a `bool`. For an operation that acts like the web
  UI of the clock, a client with the option sends a marker header with the value
  `1` and an `Origin` header that is `http://` and the address of the clock, built
  from the host and the port, as awtrix-linux took them in the checks. Without the
  option such an operation raises `WebUiRoutesDisabledError` before anything is
  sent, also before the capabilities are read. `voice.update`, `voice.start`,
  `oauth.sign_out`, `oauth.set_client`, `oauth.start` and `oauth.finish` need the
  option. The hardware tests refuse every request that has an `Origin`
  header or a header that starts with `x-awtrix-`, with every option.

#### Layouts

- `Layout`, `LayoutRegion`, `LayoutChart` and `LayoutBox` describe a picture that
  is put together from regions. The new field `layout` of `Payload` takes a
  `Layout`, so a `PushedApp` and a `Notification` can show one. A region holds
  exactly one of text, an icon, a chart, a progress bar and a drawing, in a box of
  whole pixels. With a layout set, only `duration_ms` and `repeat` can be set from
  the other fields of the shared payload, and a `Notification` has no `lifetime_ms`
  or `lifetime_expiry`, which awtrix-linux took beside a layout. The library refuses the combinations that
  awtrix-linux answered with 422, and a few that it took without an effect on the
  screen, such as `align` on a chart, `color` on an icon and `text_blink_ms`
  together with `text_fade_ms`; the display, the names and the memory are left to
  the clock. The table under Inputs that the library refuses lists them.
- A request with a layout needs a clock of the platform `tc002` or `linux`, a
  choice of this library, as the upstream pages mark layouts for the `tc002` only
  and awtrix-linux took them:
  `apps.push`, `apps.push_many` and `notifications.send` raise
  `UnsupportedFeatureError` for `esp32` and `esp32s3` after they have read the
  platform, and send to a platform that is not known. A request without a layout
  reads nothing.
- The guide `docs/layouts.md` and the sections on layouts in the README,
  `docs/payload.md` and `docs/platforms.md`. What was seen, was seen on
  awtrix-linux only, and nothing was seen on a TC001 or a TC002.

#### Audio clips

- `audio.play_clip(source)` on both clients plays a WAV or MP3 recording once, and
  **makes a noise on a real clock**. It takes a path (`str` or `os.PathLike`, a
  `str` is always a path) or the recording as `bytes`, `bytearray` or `memoryview`,
  and returns `None` once the clock has accepted the clip, which is not the same as
  heard. The recording is sent as `audio/wav` for `RIFF` and `WAVE`, as
  `audio/mpeg` for an ID3 tag or the sync of a frame, and as
  `application/octet-stream` for anything else, which the clock judges itself
  (422, `InvalidValueError`). The clock needs the capability flag `audio.clip`,
  with no platform named, otherwise `UnsupportedFeatureError` is raised before
  anything is sent. The size is limited to 2 MiB by the library, with
  `PayloadTooLargeError` before anything is sent, a file is read for at most one
  byte more than that, and empty data and a source of another type raise
  `ValueError`. `awtrix-linux` has no audio and answered every clip that it read
  with 503 `unavailable` ("no clip playback"), which is not retried, and an empty
  body with 422. That a clip plays like an alert, and which formats it takes, is
  the upstream description, not seen on a clock.
- The hardware transport always refuses `audio.play_clip`, with every option.
  No hardware test plays a clip.
- The section Audio clips in the README and in `docs/platforms.md`, the row of the
  route in the table of routes, and the rows of the table under Inputs that the
  library refuses.

#### Script host status (experimental)

- `script_host.status(*, include_secrets=False)` on both clients reads the status
  of the script host that the clock is paired with, and returns a
  `ScriptHostStatus` with `mode`, `host`, `link`, `offers` (a list of
  `ScriptHostOffer` with `name`, `address` and `port`) and, only while `mode` is
  `"remote"`, the key is not empty and `include_secrets=True`, the pairing key as a
  `SecretStr`. The route and its answer follow the upstream description and may
  still change. `mode` and `link` are plain texts, an unknown key that names a
  secret is hidden like those of `SystemConfig`, and the key is in no log record,
  `repr` or message of an error. `include_secrets` must be a `bool` (`ValueError`
  otherwise), and the query `secrets=1` is sent only for `True`, as the clock took
  every value of `secrets` as a yes.
- The platforms are `esp32`, `esp32s3` and `linux`: `UnsupportedFeatureError` is
  raised for a `tc002` before anything is sent, a platform that is not known is
  let through, and no capability flag is needed.
- `awtrix-linux` answered `mode` `"off"` with `link` `"off"` before a pairing, and
  after a restart `"remote"` with `"notFound"` for a host that does not resolve and
  `"down"` for one that refuses the connection. `link` stayed `"off"` after the
  pairing until that restart, and `offers` was empty in every state. A request for
  the key that came with an `Origin` of another site was answered with 403
  (`ForbiddenError`). The values `"resolving"` and `"up"` and a non-empty `offers`
  are the upstream description and were not seen. Nothing was seen on an ESP32, a
  TC001 or a TC002.
- The hardware transport always refuses every request to a path that starts with
  `/api/v1/scripthost`, with every option. No hardware test reads the status.
- The section Script host in the README, `docs/scripts.md` and `docs/platforms.md`,
  a step in `docs/manual-checks.md` for a clock with a real script host, the row of
  the route in the table of routes, and the row of the table under Inputs that the
  library refuses.

#### Gamepad (experimental)

- `gamepad.state()` on both clients reads the state of the gamepads and returns a
  `GamepadState`: `devices`, a list of `GamepadDevice` with `id`, `state`, `name`,
  `address` and `player` (`None` unless the controller is ready), and `remotes`, a
  list of `GamepadRemote` with `session`, `name` and `player`, which is an empty
  list if the clock does not send it. The route and its answer follow the upstream
  description and may still change. `state` is a plain text, the types are strict,
  and an error of the validation shows no value, as names and addresses identify
  devices of people.
- The clock needs the capability flag `gamepad`, with no platform named:
  `UnsupportedFeatureError` is raised before the request is sent without it.
- `gamepad.pair()` on both clients starts the search for a Bluetooth controller
  and returns its slot, 1 or 2. By the upstream description the clock searches for
  a minute and a second call during that time returns the same slot, 409
  `gamepadsFull` (`ConflictError`) says that both slots are taken, and 503
  `unavailable` (`UnavailableError`) that Bluetooth is not running; neither is
  asked again. The clock needs the capability flags `gamepad` and `ble`, otherwise
  `UnsupportedFeatureError` is raised before the request is sent, and an answer
  without a slot of 1 or 2 is an `InvalidResponseError` without a value.
  `awtrix-linux` reports no `ble` and answered 404 `unknown route` without it, and
  the library raised `NotFoundError` when a transport forced the flag on in an
  integration test; by the upstream description the route exists only with `ble`.
  So nothing of the search was seen.
- `gamepad.forget(slot)` on both clients forgets the controller in a slot, 1 or 2,
  and returns `None`. `slot` must be an `int` that is 1 or 2 and no `bool`
  (`ValueError` otherwise, with no value in the message). By the upstream
  description a slot that holds no controller is answered with success as well,
  so nothing is checked beforehand. The clock needs the capability flags `gamepad`
  and `ble`, otherwise `UnsupportedFeatureError` is raised before the request is
  sent. `awtrix-linux` answered 404 `unknown route` without `ble` to the route for
  the slots 1 and 2 and for other ids, and the library raised `NotFoundError` when
  a transport forced the flag on in an integration test; by the upstream
  description the route exists only with `ble`. So nothing of forgetting was seen.
- `awtrix-linux` reported `gamepad` and `gamepadRemote` and no `ble`, and
  answered two unpaired devices with an empty name and address and no player, and
  no remotes. A phone that connected was listed for about a second. The other
  states, a name, an address and a player are the upstream description and were
  not seen. Nothing was seen on a TC002 or with a real controller.
- The hardware transport always refuses every request to a path that starts with
  `/api/v1/gamepad`, with every option. No hardware test reads the state, starts a
  search or forgets a controller.
- The section Gamepad in the README and in `docs/platforms.md`, a step in
  `docs/manual-checks.md` for a TC002 that is run by hand and changes the clock, the
  rows of the routes in the table of routes of `docs/platforms.md`, and the row of
  the table under Inputs that the library refuses. The gamepads are experimental,
  and the virtual gamepad of a phone (`POST /api/v1/gamepad/remote` and its end) is
  not covered.

#### MQTT TLS trust (experimental)

- `mqtt_tls.state()` on both clients reads the trust of the clock in its MQTT
  broker and returns a `MqttTlsState`: `ca`, a plain text that is `"public"`,
  `"uploaded"` or `"unusable"`, and `pending`, the fingerprint (64 lower case
  hexadecimal digits) of the certificate of a broker that the clock refused, or
  `None`. Both keys are required, the types are strict, and an error of the
  validation shows no value, as the fingerprint identifies the broker. The route
  and its answer follow the upstream description and may still change.
- The clock needs the capability flag `mqttTls`, with no platform named:
  `UnsupportedFeatureError` is raised before the request is sent without it. The
  upstream pages mark the route for the TC002 only, and `awtrix-linux` reports
  the flag, also after its scripting was switched off.
- `awtrix-linux` answered `{"ca": "public", "pending": null}` for a clock that had
  no upload, and `"uploaded"` after one. A stored file that cannot be read gave
  `"unusable"`. A `pending` that equals the SHA-256 of the certificate of a broker
  with an unknown authority was seen, and it went to `null` after the
  fingerprint was set as `mqtt_tls_pin`. Nothing was seen on a TC001 or a TC002.
- `mqtt_tls.set_ca(pem)` on both clients makes the certificates of `pem`, one or
  more in PEM form, the only authorities that the clock trusts for its MQTT
  broker, and returns the new `MqttTlsState`. By the upstream description the
  upload replaces the public authorities and a pinned fingerprint from the next
  attempt to connect on, without a restart, and the request can be repeated. Only
  the MQTT trust changes, the access by HTTP does not. A wrong authority stops
  the MQTT connection until another one is uploaded or deleted, and the clock
  never returns what was uploaded, so the library cannot undo an upload.
- The text is sent as it is. `ValueError` is raised before anything is sent, and
  with a message that never shows the text, for a `pem` that is no `str`, holds
  a lone surrogate, is empty or only white space, has more than 65536 bytes in
  UTF-8, holds the text `PRIVATE KEY` in any case, or holds no block of a
  certificate (a line `-----BEGIN CERTIFICATE-----` or
  `-----BEGIN X509 CERTIFICATE-----`, lines after it that hold base64 and white
  space only, with at least one character of base64, and a line `-----END ...-----` with the same label, both
  markers at the start of their line). Whether a block is a certificate is left
  to the clock, which answers 422 (`InvalidValueError`, the field
  `certificate`). 507 (`InsufficientStorageError`) says that the clock could not
  save it. The limit of the body is 393280 bytes, which no text that passes
  these checks exceeds, as a control character takes six bytes in JSON. The text
  is never part of an exception, a log or the representation of a request.
- `awtrix-linux` took the labels `CERTIFICATE` and `X509 CERTIFICATE` and
  refused `TRUSTED CERTIFICATE`, took a bundle, text around a block, CRLF line
  ends, a certificate that is no authority and an expired one, refused a block
  of one line, a marker that did not start its line, markers with different
  labels, a body without base64 and one with a character that is none, counted
  the 65536 bytes in UTF-8 (65537 were refused with 422), and took and stored a
  private key that stood beside a certificate, also one whose text was in lower
  case, which is why the library refuses any. A refused text changed neither the state nor the stored file, and the
  upload was still there after a restart. Nothing was seen on a TC001 or a
  TC002.
- `mqtt_tls.delete_ca()` on both clients deletes the uploaded CA, so that the
  clock trusts the public authorities again, and returns the new `MqttTlsState`.
  It also removes a stored CA that cannot be read. By the upstream description the
  change counts from the next attempt to connect on, and the request can be
  repeated. 507 (`InsufficientStorageError`) says that the clock could not save
  the change. `awtrix-linux` answered `"public"` after a delete of an upload and
  of an unusable file, also after a restart, and after a second delete.
- The hardware transport always refuses every request to a path that starts with
  `/api/v1/mqtt`, with every option. No hardware test reads the state, uploads a
  certificate or deletes it.
- The section MQTT TLS (experimental) in the README and in `docs/platforms.md`,
  with what was seen on `awtrix-linux` and what is the upstream description
  only, a step in `docs/manual-checks.md` that reads the state of a TC002 by
  hand, with the note that no CA is uploaded or deleted on a clock in use and
  that no manual hardware test of either has been run, the rows of the routes in
  the table of routes of `docs/platforms.md`, and the rows of the table under
  Inputs that the library refuses. The sentence about the hardware tests in the
  README, in `docs/platforms.md` and in `docs/releasing.md` names the MQTT
  trust, and a test keeps it on the three pages.

#### Voice assistant (experimental)

- `voice.state()` on both clients reads the state of the voice assistant and
  returns a `VoiceState`: `config` (a `VoiceConfig` with `enabled`, `wake_word`,
  `wake_sensitivity`, `wake_cutoff`, `assistant`, `url`, `pipeline`, `device` and
  `token_set`), `state`, `error`, `last_error`, `wake_word_available`,
  `wake_listening`, `assistant_apps` and `pipelines`. All fields are required and
  the types are strict; `state`, the codes and the choices are plain texts, so
  that a new value does not break the parsing. The token itself is never part of
  it. `assistant`, `url`, `pipeline`, `device`, `assistant_apps` and `pipelines`
  are left out of `repr` and `str`, and an error of the validation shows no value.
  The route and its answer follow the upstream description and may still change.
- The clock needs the capability flag `voice`, with no platform named:
  `UnsupportedFeatureError` is raised before the request is sent without it. The
  route needs no `allow_web_ui_routes`. A plain `awtrix-linux` container did not
  report `voice` and answered 404 with the code `notFound` to the route, so the
  state, the settings and the codes of errors are the upstream description only.
  Nothing was seen on a TC001 or a TC002.
- `voice.update(update)` on both clients changes the settings with a
  `VoiceUpdate` and returns nothing: `voice.state()` reads what the clock holds
  afterwards. A `VoiceUpdate` sets `assistant` (`off`, `ha` or `app:<name>`),
  `enabled`, `wake_word`, `wake_sensitivity` (`low`, `normal` or `high`),
  `wake_cutoff` (0.3 to 0.99, and `None` removes it), `url`, `pipeline`,
  `device`, `token` and `clear_token`, and at least one of them. The values are
  checked against the limits of the upstream description before anything is sent,
  and the messages show no value. The `token` is a secret, held as a `SecretStr`.
  A `ValidationError` of a `VoiceUpdate` holds a mask as the `input` of every
  error in `errors()` and `json()`, so that the token is not in it, also with a
  field that is misspelled and with `model_validate_json` and
  `model_validate_strings`, also for text that is not valid JSON. Not covered:
  `pydantic.TypeAdapter(VoiceUpdate).validate_json` and a parent model that
  embeds the update, with malformed JSON text, and `model_construct`, which keeps
  a plain `str` for the token, so that `repr` and `str` show it while
  `model_dump` and `model_dump_json` show a mask. An empty token is refused, as
  the clock takes it as a command to delete the token: `clear_token=True` does that. A body of more
  than 8192 bytes raises `PayloadTooLargeError` before it is sent.
- The route acts like the web UI of the clock by the upstream description, so it
  is the first operation that needs `allow_web_ui_routes=True`: the marker header
  `X-Awtrix-Voice` and an `Origin` header are sent only then, and only on this
  route, and `WebUiRoutesDisabledError` is raised without the option before
  anything is sent. The clock needs the capability flag `voice`. Nothing of the
  settings was seen, as a plain `awtrix-linux` container did not report the flag
  and answered a request that was built by hand with 404.
- An `Operation` raises `ValueError` at its construction if `web_ui_header` is not
  a header name that starts with `X-Awtrix-` in any case, so that the marker can
  be neither `Origin` nor a header of the transport.
- `voice.start()` on both clients starts the assistant, as if the knob of the
  clock were held, by the upstream description: Home Assistant Voice, or the app
  that the setting `assistant` names. It sends a `POST` without a body and returns
  nothing. It can open the microphone and play sound. The clock answers 409 with
  the code `voiceUnavailable` if nothing was started, which raises
  `ConflictError` and is not asked again. Like `voice.update` it needs
  `allow_web_ui_routes=True` and the capability flag `voice`, and nothing of its
  answers was seen.
- The hardware transport always refuses every request to a path that starts with
  `/api/v1/voice`, with every option. No hardware test reads the state, changes
  the settings or starts the assistant.
- The rows of the routes in the table of routes of `docs/platforms.md`, the
  section Voice assistant (experimental) in the README, and the rows of the table
  under Inputs that the library refuses.

#### Speech voice (experimental)

- `speech.voice()` on both clients reads the voice pack that the clock speaks with
  and returns a `SpeechVoice`: `name` (`None` if the clock has none), `max_bytes`,
  `language`, `version`, `size_bytes` and `uploaded`. `name` and `max_bytes` are
  required and the types are strict; the other fields are `None` when the key is
  missing, and nothing is filled in. An error of the validation shows no value.
  The route and its answer follow the upstream description and may still change.
- The platform of the clock must be `tc002` and no flag is asked for, as the clock
  reports none: `UnsupportedFeatureError` is raised for `esp32`, `esp32s3` and
  `linux` before the request is sent, and a platform that is not known sends the
  request. By the upstream description the route exists only on a clock with a
  speaker, and the clock answers 404 without one. A plain `awtrix-linux`
  container, whose platform is `linux`, answered 404 with the code `notFound`,
  and the calls raised `UnsupportedFeatureError` with only the capabilities
  request sent. Nothing was seen on a TC001 or a TC002.
- `speech.upload_voice(source)` on both clients uploads a voice pack and returns the
  `SpeechVoice` that the clock describes afterwards. `source` is a path (`str` or
  `os.PathLike`) or the pack as `bytes`, `bytearray` or `memoryview`; a `str` is
  always a path, never the content. The pack is sent as a multipart file in the
  field `voice` that is called `voice.atts`, and nothing about its content is
  checked. `ValueError` is raised for empty data and a source of another type, and
  `PayloadTooLargeError` for a body of more than 2 MiB, counted with its multipart
  framing, before it is sent; a file is read for at most one byte more than 2 MiB.
  By the upstream description the clock takes a pack of at most 2000000 bytes,
  answers 400 with the code `validationFailed` and a message that says why
  (`BadRequestError`), 413 (`PayloadTooLargeError`) or 507
  (`InsufficientStorageError`), and speaks with the new voice from the next speech
  on. It takes no confirmation. A busy clock is asked again with the same bytes,
  and a request that times out is not, as the pack may have been stored. The
  longer `upload_timeout` applies. It needs the same platform as `speech.voice()`.
  The answers were not seen.
- `speech.delete_voice()` on both clients removes the uploaded voice pack, so that
  the built-in one is used again, and returns the `SpeechVoice` that is in use
  afterwards. By the upstream description the clock answers 200 also when nothing
  was uploaded, so the call can be repeated, and the new voice speaks from the
  next speech on. It takes no confirmation. It needs the same platform as
  `speech.voice()`. The answers were not seen.
- The hardware transport always refuses every request to a path that starts with
  `/api/v1/speech`, with every option. No hardware test reads, uploads or removes
  the voice. The sentence about the hardware tests in the README, in
  `docs/platforms.md` and in `docs/releasing.md` names the speech voice, and a
  test keeps it on the three pages.
- The section Speech voice (experimental) in the README, the rows of the table
  under Inputs that the library refuses, the rows of the routes and the notes of
  the probe of `awtrix-linux` in `docs/platforms.md`, and a by-hand check on a
  TC002 in `docs/manual-checks.md` that includes the platform id. A container with
  the board `tc002` did not start without a display device, so the answers of the
  route were not seen.

#### Activation (experimental)

- `Activation` holds the answer to the activation question: `consent` is `True` or
  `False` once the question was answered and `None` while it was not, and `None`
  is never turned into `False`. The key is required, the type is strict, and an
  error of the validation shows no value.
- `activation.get()` on both clients reads the answer as an `Activation`. The
  clock must report the capability flag `activation`, and no platform is named:
  `UnsupportedFeatureError` is raised before the request is sent without the flag.
  By the upstream description the route exists only where the flag is true and
  answers 404 elsewhere. A plain `awtrix-linux` container reported no flag and
  answered a request to the route with 404 and the code `notFound`. The answer
  itself was not seen on a clock.
- `activation.set(consent)` on both clients answers the question and returns the
  stored `Activation`. `consent` must be exactly `True` or `False`: `1`, `0`,
  `"true"`, `None` and a NumPy boolean raise `ValueError` before anything is sent,
  with a message that names the type and never the value. By the upstream
  description `True` makes the clock report one code to the AWTRIX Hub as soon as
  it is online, normally right after the answer, and a report that was sent cannot
  be taken back; the clock tries again later by itself if the Hub cannot be
  reached. `False` sends nothing and stops a report that was not sent yet, a
  report that was sent stays sent, and a factory reset deletes the answer, so
  that the web UI asks again; a clock that reports again after a factory reset
  still counts once. It takes no confirmation, and the docstring and the README
  carry the warning instead. It needs the same flag as `activation.get()`. By the
  upstream description the clock answers 422 for a body that holds no boolean
  (`InvalidValueError`) and 507 (`InsufficientStorageError`, not
  `NotPersistedError`); a busy clock is asked again with the same body. The
  answers were not seen, and the call was sent to no clock.
- The hardware transport always refuses every request to a path that starts with
  `/api/v1/activation`, with every option. No hardware test reads or changes the
  answer. The sentence about the hardware tests in the README, in
  `docs/platforms.md` and in `docs/releasing.md` names the activation, and a test
  keeps it on the three pages.
- The rows of the two routes in the table of routes of `docs/platforms.md`.
- The section Activation (experimental) in the README, the row of the table under
  Inputs that the library refuses, the notes of the probe of `awtrix-linux` in
  `docs/platforms.md`, and a by-hand check on a TC002 in `docs/manual-checks.md`
  that does not send `true`. A program that was started with `--activation-id`
  wrote an error and exited with the status 2, with and without a
  `--supervisor-fd` that is no supervisor channel, so the routes could not be
  probed and their answers were not seen.

#### Script sign-in (experimental)

- `OAuthStatus` holds the sign-in of one script and `OAuthList` the redirect
  address and the statuses. The seven keys of a status and both keys of the list
  are required and the types are strict. `state` is a plain text, `error` and
  `invalid` are `None` while the clock leaves them out, the client ID is left out
  of `repr`, an unknown key that names a secret is kept with a mask, and an error
  of the validation shows no value.
- `oauth.list()` on both clients reads the sign-ins of the scripts that declare an
  `@oauth` line as an `OAuthList`. The clock must report the capability flag
  `oauth`, and no platform is named: `UnsupportedFeatureError` is raised before
  the request is sent without the flag. On `awtrix-linux` the flag was true while
  scripting was on and absent after a restart with scripting off, when the route
  answered 404 with the message `unknown route`. The answer carried
  `Cache-Control: no-store` and never a secret or a token. The answer on a TC002
  was not seen.
- The hardware transport always refuses every request to a path that starts with
  `/api/v1/oauth`, with every option. No hardware test reads or changes a
  sign-in. The sentence about the hardware tests in the README, in
  `docs/platforms.md` and in `docs/releasing.md` names the sign-ins, and a test
  keeps it on the three pages.
- `oauth.get(name)` on both clients reads the sign-in of one script as an
  `OAuthStatus`. `name` follows the rule of the name of an app, and `ValueError`
  is raised for any other name before anything is sent, with a message that never
  holds the name, except one of the four reserved words. It needs the same flag as
  `oauth.list()`. On `awtrix-linux` a script without an `@oauth` line, a name that
  no script has and a name with a dot were all answered with 404, the code
  `notFound` and the message `no @oauth line`, which is raised as
  `NotFoundError`; a line that could not be used was answered with 200 and
  `invalid`, with `provider` and `scope` empty. A `NotFoundError` makes the next
  call read the capabilities again.
- `oauth.sign_out(name)` on both clients signs a script out and returns nothing.
  By the upstream description it clears the tokens and a sign-in that is pending,
  keeps the client ID and the client secret, and answers `{"ok": true}` also when
  nothing was signed in. The route acts like the web UI, so the call needs
  `allow_web_ui_routes=True` and raises `WebUiRoutesDisabledError` before anything
  is sent without it; the marker header is `X-Awtrix-OAuth`. No confirmation is
  asked for, and the docstring and the README say that the tokens cannot be
  brought back without a new sign-in at the provider. On `awtrix-linux` the answer
  was 200 and `{"ok": true}`, also when nothing was signed in and for a line that
  could not be used, the client ID and the flag of a saved secret were still
  there, and a sign-in that was started could no longer be finished. Without the
  header or the `Origin` header the answer was 403 with the code `forbiddenOrigin`,
  and for a name without a line 404 came first.
- `oauth.set_client(name, *, client_id=None, client_secret=None, clear_secret=None)`
  on both clients saves the client ID and the client secret of a script and
  returns nothing. Only the fields that are given are sent, in the order
  `clientId`, `clientSecret`, `clearSecret`, and `clear_secret` only as `true`.
  A `client_secret` is a `str` or a `SecretStr`, never shown in `repr`, in an
  error or in a log record. The inputs are limited as the upstream description
  says: a `str` that can be written as UTF-8, of 1 to 4096 bytes, and a body of at
  most 8192 bytes, for which `PayloadTooLargeError` is raised before the request is
  sent; the tighter rules of the clock, 256 and 512 printable ASCII characters,
  are not copied, and the clock answers 422 (`InvalidValueError`) for them. By the
  upstream description an empty secret on the wire keeps the saved one, so
  `client_secret=""` is refused with a message that points to `clear_secret=True`,
  and a new `client_id` signs the script out. A call that gives nothing, a
  `clear_secret` that is not `True`, one together with a secret and the text of
  the mask of a secret raise `ValueError`. The route acts like the web UI and
  needs `allow_web_ui_routes=True`. No confirmation is asked for. On
  `awtrix-linux` a plain container answered every valid change with 422 and
  `storage failed`; a container whose data folder lay below a folder that the
  program could write to answered 200. A client ID of 256 characters was taken
  and one of 257 was answered with `invalid client id`, a secret of 513 with
  `invalid client secret`, a value of another type with `invalid field`, an empty
  secret kept the saved one, and a script with a line that could not be used was
  answered with 422 and `no @oauth line`.
- `oauth.start(name)` on both clients starts the sign-in of a script and returns
  the address of the page of the provider as a `str`. The address must be
  `https` with a host, with a valid port if one is named, and without user
  information, whitespace or control characters, otherwise `InvalidResponseError`
  is raised without any part of the answer. By the upstream description it holds the client ID, the
  redirect address and a state with the `Origin` that the request sent, the name
  of the script and a random value, it is valid for 10 minutes, and a second
  start replaces it, so the docstring and the README call it a secret; it is
  never part of an error, of `repr` or of a log record. The route acts like the
  web UI and needs `allow_web_ui_routes=True`. No confirmation is asked for. On
  `awtrix-linux`, with the host `.invalid` in the line and a client ID that was
  made up, the answer was 200 with `response_type=code`, `client_id`,
  `redirect_uri`, `scope` and `state`, and with `code_challenge` and
  `code_challenge_method=S256` for a script with `pkce`; the state decoded to the
  `Origin` that was sent, the name and a random value, and every call replaced the
  earlier state. Without a saved client ID the answer was 422 with `client id
  missing`, and for a script without `pkce` and without a saved secret `client
  secret missing`.
- `oauth.finish(name, *, code, state)` on both clients hands the code and the state
  that the provider returned to the clock, and returns nothing. Both are a `str`
  or a `SecretStr` of 1 to 4096 bytes as UTF-8, and neither can be the text of the
  mask of a secret; the body is exactly `{"code", "state"}` and at most 8192
  bytes. Both are secrets of the sign-in and are never part of `repr`, of an error
  or of a log record. Only 202 with `{"ok": true}` is a success: a 200 raises
  `ApiError`. Nothing waits for the exchange, which the clock runs after it has
  answered and which is the one route that makes it send a request of its own to
  the provider: the state of the sign-in is read with `oauth.get(name).state`. The
  route acts like the web UI and needs `allow_web_ui_routes=True`. No confirmation
  is asked for. On `awtrix-linux`, with hosts that end in `.invalid` and a code
  that was made up, a state that was not the pending one, one that an earlier
  start had replaced, one after a sign-out and one that was used once were
  answered with 422 and `sign-in expired or unknown`; with the pending state an
  empty code, a code with a tab and one of 2049 characters were answered with 422
  and `invalid code`; a body without the code or the state, or with values that
  were no texts, with 422 and `code and state required`. A made up code with the
  pending state was answered with 202 and `{"ok": true}`, and the next read showed
  the state `error` with the reason `no connection`, as the token address pointed
  to the loopback address of the container. A real code was never sent.
- The rows of the six routes in the table of routes of `docs/platforms.md`.
- The rows of the table under Inputs that the library refuses in the README.
- The section Script sign-in (experimental) in the README, with the flow from
  the redirect address to the state that is read after `finish`, the warnings
  that the address, the code and the state are secrets and that
  `allow_web_ui_routes=True` is needed, and the finding that a plain
  `awtrix-linux` container could not save a client (422 `storage failed`) while
  one with a writable data folder could. The notes of the probe in
  `docs/platforms.md` separate what was seen on `awtrix-linux` from the upstream
  description, and the sentence about the hardware tests in the README, in
  `docs/platforms.md` and in `docs/releasing.md` names the routes. A by-hand
  check on a TC002 with a real provider is in `docs/manual-checks.md`. Whether a
  saved client survives a restart of the program was not observed, and nothing
  was seen on a TC002.

#### API keys (experimental)

- `SecretKeyStatus` holds one API key that a script declares: `key`, `label`,
  `help`, `is_set` (sent as `set`) and `hosts`. `SecretStatus` holds the keys of
  one script, or `invalid`, the reason why its lines cannot be used. All five
  fields of a `SecretKeyStatus` are required and the types are strict, and an
  answer with neither `keys` nor `invalid` fails as a whole. The clock never
  returns a value, an unknown key that names a secret or a value is kept with a
  mask, and an error of the validation shows no value.
- `secrets.list()` on both clients reads the names of the scripts that declare
  an `@secret` line as a `list[str]`, in the order of the clock, which is not
  sorted. A script whose lines cannot be used is listed as well. The clock must
  report the capability flag `secret`, and no platform is named:
  `UnsupportedFeatureError` is raised before the request is sent without the
  flag. On `awtrix-linux` the flag was true while scripting was on and absent
  after a restart with scripting off, when the route answered 404 with the
  message `unknown route`. The answer carried `Cache-Control: no-store` and
  never a key or a value. The answer on a TC002 was not seen.
- The hardware transport always refuses every request to a path that starts with
  `/api/v1/secrets`, with every option. No hardware test reads or changes an API
  key. The sentence about the hardware tests in the README, in
  `docs/platforms.md` and in `docs/releasing.md` names the API keys, and a test
  keeps it on the three pages.
- `secrets.get(name)` on both clients reads the API keys of one script as a
  `SecretStatus`. `name` follows the rule of the name of an app, and
  `ValueError` is raised for any other name before anything is sent, with a
  message that never holds the name, except one of the four reserved words. It
  needs the same flag as `secrets.list()`. On `awtrix-linux` the keys came in
  the order of the lines, with `label` and `help` empty where the line gave none
  and `hosts` sorted and without a repeated host; a line that could not be used
  was answered with 200 and `invalid`, with the reason and without `keys`; a
  script without an `@secret` line, a name that no script has and a name with a
  dot were answered with 404, the code `notFound` and the message
  `no @secret line`, which is raised as `NotFoundError`. A `NotFoundError` makes
  the next call read the capabilities again. No value was part of an answer.
- `secrets.delete(name, key)` on both clients erases the value of one API key of
  a script and returns nothing. `name` follows the rule of the name of an app
  and `key` is 1 to 24 ASCII letters, digits or underscores that do not begin
  with a digit, and `ValueError` is raised for any other input before anything
  is sent, with a message that holds neither the name nor the key. By the
  upstream description it is the same as saving the empty value, and it answers
  `{"ok": true}` also for a key without a value, so that it can be repeated. The
  route acts like the web UI, so the call needs `allow_web_ui_routes=True` and
  raises `WebUiRoutesDisabledError` before anything is sent, also before the
  capabilities are read; the marker header is `X-Awtrix-Secret`. No confirmation
  is asked for, and the docstring and the README say that an erased key has to
  be typed in again. On `awtrix-linux` a key with a value was erased, a repeat
  was answered with 200, and a key that the script does not declare with 422
  (`InvalidValueError`) and the message `unknown key`, as were keys of 25
  characters, with a leading digit and with a dot when they were sent by hand,
  which the library refuses first. A name without a line was answered with 404
  before the headers were checked. Without the header, with another value than
  `1` or without the `Origin` header the answer was 403 with the code
  `forbiddenOrigin` (`ForbiddenError`).
- `secrets.set(name, values)` on both clients saves the values of API keys of a
  script and returns nothing. `values` is a mapping that is not empty, from the
  names of keys to a `str` or a `SecretStr`; the body is the compact JSON object
  in the order of the mapping. It is built when the call is made on the
  synchronous client and when the call is awaited on the asynchronous one, so
  that a change of the mapping before the await is seen there. A key follows the
  rule of `secrets.delete`, and a value is text that can be written as UTF-8,
  has at most 512 bytes, holds no control character (below U+0020, or U+007F)
  and is not the text of the mask of a secret; `""` is allowed and erases the
  key. Any other input raises `ValueError` before anything is sent, with a
  message that names the argument and never a name, a key or a value. By the
  upstream description the clock reads at most 16384 bytes of the body, so the
  body is limited to that for every platform, and `PayloadTooLargeError` is
  raised for a larger one before it is sent; the program answered a body of
  17027 characters with 400. The values are written to the body and nowhere
  else: not in `repr`, in an error or in a log record. The route acts like the
  web UI and needs `allow_web_ui_routes=True`; no confirmation is asked for, and
  the docstring and the README say that an erased key has to be typed in again.
  On `awtrix-linux` a plain container answered every save with 422 and
  `storage failed` and saved nothing, which by the upstream source is because
  its private store lies beside the data folder, while a container whose data
  folder lay below a folder that the program could write to saved the values and
  answered 200. A request in which one key or value was refused changed nothing,
  and no route, no source of a script and no log returned a value. A value of
  512 bytes was taken and one of 513 was answered with 422 and `value too long`;
  a control character, a number, `null`, a key that the script does not declare
  and a script whose lines could not be used were answered with 422
  (`InvalidValueError`) too. A reinstall of the script with a changed `hosts=`,
  with a renamed key or with a line that was not valid left the key without a
  value, a new label or help kept it, and the value was there after a restart of
  the program. Nothing was seen on a TC002.
- The rows of the four routes in the table of routes of `docs/platforms.md`, and
  the rows of the names, of the key, of the values, of the size and of the
  option in the table under Inputs that the library refuses in the README.
- The section API keys (experimental) in the README, with the flow from the list
  to the keys that are saved and erased, the warnings that the values are
  secrets that are typed in by a person, that the clock never returns one and
  that `allow_web_ui_routes=True` is needed, the `hosts` rule, and the finding
  that a plain `awtrix-linux` container could not save a value (422
  `storage failed`) while one with a writable data folder could. The notes of
  the probe in `docs/platforms.md` separate what was seen on `awtrix-linux` from
  the upstream description, and the sentence about the hardware tests in the
  README, in `docs/platforms.md` and in `docs/releasing.md` names the routes.
  By-hand steps for a TC002 and a real service, with a value that a person types
  in, are in `docs/manual-checks.md`. Nothing was seen on a TC002.

#### Documentation

- The table "Which platform offers what" in `docs/platforms.md`, the steps 42
  (audio clip) and 43 (state of the voice assistant) in `docs/manual-checks.md`,
  a list of the steps by kind, and the marks "(experimental)" on the headings of
  the script host and the gamepad in the README.
- The Status of the README names what was added, what was seen where and what is
  not implemented, and the section Routes names the three differences that the
  route script is expected to list.
- `docs/releasing.md` states that this release ships without the manual hardware
  test, lists the open hardware checks of the new features, and names the next
  patch version for the fix of a wrong release instead of a fixed number.

### Changed

- A JSON or raw body of more than 2 MiB is sent to a clock of the platform `linux`
  instead of being refused with `PayloadTooLargeError`. `awtrix-linux` took
  bodies of 2 MiB and one byte, of 3 MiB and of 8 MiB, and answered 413 for one of
  16 MiB, which is raised as `PayloadTooLargeError` too. Every other platform
  keeps the cap of 2 MiB, also `tc002` and a platform that is not known, as only
  `awtrix-linux` was probed, and so does a body whose platform cannot be read. A
  body of more than 8192 bytes needs the platform now, which is read once and
  cached, so the first such body issues one more request. The limits of a request
  of its own, such as the clip of `audio.play_clip`, are unchanged.
  `awtrix-linux` was probed with a body of 3 MiB through `audio/play`. The README
  under Connections, `docs/platforms.md` and the table under Inputs that the
  library refuses describe it.

### Fixed

- A `ValidationError` of a `SystemUpdate` carried the input of its errors, so
  `errors()` and `json()` could show a secret (`wifi_pass`, `mqtt_pass`,
  `auth_pass` and `script_host_key`) of the wrong type, one under a misspelled
  name, and one beside another field that was invalid. The errors hold a mask as
  the `input` of every error now, for the constructor, assignments,
  `model_copy(update=...)`, `model_validate`, `model_validate_json` and
  `model_validate_strings`, the last two also for text that is not valid JSON.
  The `input` of every error is the mask, and the `ctx` is `{}` where an error
  had none, so the shape of the errors changed. Not covered:
  `pydantic.TypeAdapter(SystemUpdate).validate_json` and a parent model that
  embeds the update, with malformed JSON text, which fails before any validator
  runs; `model_construct`, which keeps a plain `str` for a secret, so that
  `repr` and `str` show it while `model_dump` and `model_dump_json` show a
  mask. A `VoiceUpdate` shares the implementation, and a subclass of
  `SecretRequestModel` with a check after the validation and no wrap validator
  after it raises `TypeError` at its definition.

### Not implemented

These routes and features are left out on purpose and are not part of this
release:

- the actions of the script host, `POST /api/v1/scripthost/act`;
- the virtual gamepad of a phone, `POST /api/v1/gamepad/remote` and
  `DELETE /api/v1/gamepad/remote/{session}`;
- a command-line tool, the creation of a backup and the push again of the apps
  that were pushed.

## [0.5.0] - 2026-12-15

This release adds the system and its maintenance: reading and changing the
configuration of the system, scanning for Wi-Fi networks and storing the Wi-Fi
network of a new clock, restarting, putting to sleep, resetting, restoring a
backup and uploading a firmware, reading the log, and finding the clocks of a
network by a UDP broadcast and by mDNS. It is alpha software.

What is listed here was seen on `awtrix-linux` only, not on a clock, except that
the answers of the UDP discovery did not reach the host from `awtrix-linux` and
the mDNS discovery was seen on neither.

### Added

#### Guides

- The guides `docs/system.md`, `docs/maintenance.md` and `docs/discovery.md` show
  the calls of this release and link to the README for the details. The page
  `docs/manual-checks.md` is a checklist of the steps that the owner runs by hand
  on a TC001 and a TC002, outside the hardware tests, which refuse these requests.
  No agent and no CI job runs any of them. The tests bind the python blocks of
  the guides to the code and check their links, and the examples of the discovery
  are never run.

#### Discovery, system and maintenance

- `awtrixng.discovery.discover_mdns()` and its asynchronous form
  `awtrixng.discovery.discover_mdns_async()`, with `timeout=2.0`, find the clocks
  that advertise the service `_awtrixng._tcp.local.` by mDNS. They need the
  optional package `zeroconf`, which the extra `awtrixng[mdns]` installs, and
  raise `ImportError` that names the extra without it. The service is browsed for
  `timeout` seconds with IPv4 only, the services that appear are resolved at the
  same time, and the result is a list of `DiscoveredClock`, sorted by address and
  port, without doubles and with at most 256 entries. The entries of the text
  record are optional and untrusted, and the result is a hint and not
  authenticated. A `timeout` that cannot be used raises `ValueError`, a zeroconf
  that cannot start raises `DiscoveryError`, and `discover_mdns()` called in a
  running event loop raises `DiscoveryError`. The result is not merged with that of
  `discover()`. Nothing is logged, no hardware test, agent or CI job sends the
  query, and nothing was seen on a clock or on `awtrix-linux`.
- `DiscoveredClock.id` is a new optional field, `None` by default, with the device
  id from the text record of mDNS. It takes part in the comparison, so a clock
  found by `discover_mdns()` is not equal to the same clock found by `discover()`.
- `awtrixng.discovery.discover()` and its asynchronous form
  `awtrixng.discovery.discover_async()`, with `timeout=2.0` and
  `broadcast="255.255.255.255"`, find the clocks of the local network. A call
  sends the UDP datagram `FIND_AWTRIXNG` once to port 4210, listens on port 4211
  for `timeout` seconds and returns the clocks that answered as a list of
  `DiscoveredClock` (`hostname`, `address`, `port`), sorted by address and port,
  without doubles and with at most 256 entries. The answers are unauthenticated
  hints, and neither the dropping of doubles nor the limit defends against
  spoofing. A `timeout`, `broadcast` or port that cannot be used raises
  `ValueError` before a socket is opened, and a port that cannot be bound or a
  request that cannot be sent raises `DiscoveryError`. Nothing is logged.
  `awtrix-linux` was asked on a published port of a container and its answers did
  not reach the host. No hardware test, agent or CI job sends the broadcast, and
  nothing was seen on a hardware clock.
- `system.configure_wifi(ssid, password, *, hostname=None, reboot=True)` stores the
  Wi-Fi network of a clock in setup mode with one `PUT` to `/api/v1/system` that
  holds only `wifiSsid`, `wifiPass` and `hostname`, and then asks the clock to
  restart, unless `reboot` is `False`. A `password` of `None` leaves `wifiPass`
  out. An empty one, a name of more than 32 bytes, a `hostname` that is not one
  DNS label and a body of more than 1024 bytes raise `ValueError` before anything
  is sent. The setup mode was not seen on a clock, and `awtrix-linux` has none.
- `maintenance.update_firmware(image, confirm=True)` uploads a firmware image from
  a path or from bytes, which the clock installs before it restarts, and waits
  until the clock reports another version or a lower uptime. It returns a
  `FirmwareUpdateResult` with the version before and the version after. Nothing is
  sent, and no file is read, unless `confirm` is `True` itself. A name that is not
  the `updateImage` of the clock raises `ValueError`, and an image of more than
  8 MiB for a TC002 raises `PayloadTooLargeError`, before anything is sent. A
  clock that reports a failed update, or none that is confirmed in time, raises
  `FirmwareUpdateError`. The upload is never repeated, and the cached capabilities
  are dropped. The hardware transport refuses every request to `/update`, and no
  hardware test installs a firmware.
- `maintenance.restore(backup, confirm=True)` restores a backup ZIP file of the
  clock from a path or from bytes and returns a `RestoreResult` with a
  `RestoreApplied` that counts what was applied, by kind, and the warnings of the
  clock. Nothing is sent, and no file is read, unless `confirm` is `True` itself.
  A backup that the clock rejects raises `RestoreRejectedError`, a
  `BadRequestError` that holds the result; what was applied before stays applied.
  The cached capabilities are dropped once the request has been sent. The
  warnings, the error and the unknown keys of the result stay out of `repr` and
  `str`. The hardware transport refuses every request to `/api/v1/restore`, and no
  hardware test restores a backup.
- `system.get(include_secrets=False)` reads the configuration of the system of
  the clock, such as Wi-Fi, MQTT, the login and the scripts, and returns a
  `SystemConfig` of optional fields. The passwords and the key of the script
  host are read only with `include_secrets=True`, which sends the query
  `secrets=1`, and are secret values that show a mask. `include_secrets` can
  only be given by keyword and must be a `bool`. With `False` no query is sent,
  as the clock gives the secrets for any parameter `secrets`. Unknown keys that
  look like secrets are hidden in `model_extra` as well. Seen on `awtrix-linux`
  only. The hardware transport refuses every request to `/api/v1/system`, and
  no hardware test reads it.
- `system.update(update)` changes the configuration of the system with a
  `SystemUpdate` and returns the new `SystemConfig`, which has no secrets. Only
  the fields that are set are sent. The four secrets are secret values that show
  a mask, and are written as text only in the body of the request. An empty
  secret raises `ValueError`, as the clock ignores it and keeps the stored one.
  The strict types and the unknown fields are refused before a request is sent,
  while ranges and rules are left to the clock, which answers 422 or 400 and
  changes nothing. A decimal that is NaN or infinite is refused as well. On
  `awtrix-linux`, a `script_host_key` that was sent while no `script_host` was
  stored was dropped with a success, a `script_host` set to an empty text cleared
  the key, and `net_static` without an `ip` was stored. By the upstream
  description, a clock in setup mode answers 403 for any key but `wifi_ssid`,
  `wifi_pass` and `hostname`, which was not seen. An error of the clock carries
  its message as it was sent. A change of the network or the login can make the
  clock unreachable, and most changes need a restart, which the library does
  not do. Seen on `awtrix-linux` only. The hardware transport refuses every
  request to `/api/v1/system`, and no hardware test changes it.
- `system.wifi_scan(timeout=30.0, interval=1.0)` scans for Wi-Fi networks and
  returns a list of `WifiNetwork` with `ssid`, `rssi` and `enc`. The request is
  repeated every `interval` seconds while the clock answers that it is scanning;
  a request that times out and an answer that the clock is busy are put up with,
  every other error is raised at once, and a scan that is not done within
  `timeout` raises `RequestTimeout`. `rssi` and `enc` are `None` when the clock
  did not send them, and an entry of the wrong type fails the whole answer. The
  `ssid` and the unknown keys of an entry are left out of `repr`, and the `ssid`
  out of the errors. By the upstream description only, a scan answers that it is
  going on until the list is there. `awtrix-linux` has no Wi-Fi interface and
  answered with an empty list at once, so that answer and the entries of the
  list were not seen. It answered 405 for every other method and 401 for a wrong
  or missing login, and ignored a query. The hardware transport refuses every
  request to the scan, and no hardware test sends it.
- `device.reboot()` restarts the clock on both clients. It takes no argument and
  sends a `POST` without a body or a query, and asks for no confirmation. The
  clock answers `{"ok":true}` before it restarts, so the call returns at once and
  `device.wait_until_online()` waits for the clock. The cached capabilities are
  dropped once the request has been sent, also if it failed, and a connection
  that is lost afterwards raises the usual error while the clock may have
  restarted. On `awtrix-linux` the program answered 200, ended and was started
  again by Docker, was back within 0.2 to 0.6 seconds in three restarts of one
  container, and took longer for later ones. It answered 405 to GET, PUT, DELETE,
  PATCH and HEAD and 204 to OPTIONS without restarting, restarted for a query or a body of any kind, which
  the library does not send, and answered 401 without a restart for a missing or
  wrong login. Nothing was seen on a clock. The hardware transport refuses every
  request below `/api/v1/device/`, and no hardware test sends it.
- `device.logs(after=0)` reads the log of the clock once and returns a `LogPage`
  with `next`, the number of the newest line, and `lines`, the lines after
  `after`, on both clients. `after` must be an `int` from 0 to 4294967295, or
  `ValueError` is raised before anything is sent, as the clock takes any text for
  a number. `device.follow_logs()` returns an iterator over the new lines, a
  generator on the synchronous client and an asynchronous generator on the other,
  with `interval`, `reconnect_timeout` and `history` as keywords. It asks again for
  the last eight lines that it gave out, so that it notices a restart of the clock
  when the numbers went back or those lines are not there, and gives out the lines
  of the new run; a restart that leaves the same numbers and the same lines cannot
  be seen, which is rare once the clock knows the time. It puts up with a failed connection, a timeout and a busy clock for
  `reconnect_timeout` seconds, and then raises `RequestTimeout`. Every line is
  private: it is left out of `repr`, of the logs and of the messages of errors,
  the hardware transport refuses every request to a path that starts with
  `/api/v1/logs`, and no hardware test reads the log. On `awtrix-linux` a new program had an empty log, the page
  and `after` behaved as described, the ring held 42 lines of 32 to 119 characters
  in one run, a longer line was cut at 119 characters, the numbering began at 0
  again after a restart, and `follow_logs` went on across a restart without
  repeating a line. Nothing was seen on a clock, and the answer 403 of the setup
  mode was not seen.
- `device.sleep(duration)` puts the clock into deep sleep on both clients.
  `duration` is `int` milliseconds or a `timedelta` of whole milliseconds, from
  1 ms to 2147483647 ms; the upper bound is a choice of this library, as the
  limit of the firmware is not known. A `bool`, a `float`, text, `None`, a value
  outside the range and a `timedelta` that is not whole milliseconds raise
  `ValueError` before anything is sent, not even a request for the capabilities.
  Only an `esp32` and an `esp32s3` sleep: the platform is read first, and
  `UnsupportedFeatureError` is raised without a sleep for a `tc002` and for
  `linux`, as the route only restarts the program there. A platform id that is not
  known passes, and a capabilities request that fails sends no sleep. By the
  upstream description a sleeping clock cannot be reached over the network and the
  sleep cannot be cancelled. On `awtrix-linux` the route answered 200 and
  restarted the program, also for 2**31, 2**32 + 1000, 2**63 and 2**64 ms, and
  answered 422 with the field `durationMs` for 0, -1, text, a float, `true`,
  `null` and a missing key. Nothing was seen on a clock. The hardware transport
  refuses every request below `/api/v1/device/`, and no hardware test sends it.
- `maintenance.factory_reset(confirm=True)` resets the clock to its factory state
  on both clients, in the new resource `maintenance`. It sends a `POST` without a
  body or a query, and only with `confirm=True` itself: `False`, `1`, `"yes"`,
  `None` and a call without it raise `ConfirmationRequiredError` before anything
  is sent. There is no second question and no way back. The clock answers
  `{"ok":true}` before it erases, so the call returns at once, the cached
  capabilities are dropped once the request has been sent, and a connection that
  is lost afterwards raises the usual error while the clock may have been reset.
  `device.wait_until_online()` is no follow-up for a clock that leaves the
  network. By the upstream description, the reset erases the settings, the system
  configuration with the Wi-Fi details, all files and the wiring of the panel, and
  the clock then starts in its setup mode with a hotspot of its own. On
  `awtrix-linux` the files of the data folder were removed, the settings, the
  system configuration, the login, the stations, the order of the apps and the
  scripts were back at those of a new clock, a pushed app was gone, and the
  program answered again after about 0.2 seconds at the same address, with no
  hotspot. It answered 405 to GET, PUT, PATCH, DELETE and HEAD and 204 to
  OPTIONS without a reset, 401 for a missing or wrong login and 403 for a foreign
  `Origin`, and carried out the reset for a query, a percent-encoded path and a
  body of any kind, which the library does not send. With a data folder that could
  not be written to it answered 200 and restarted, but kept the system
  configuration there. Nothing was seen on a clock. The hardware transport refuses
  every request below `/api/v1/device/`, and no hardware test sends it.

### Changed

- Docs and tests only: the owner reported that all tests of `tests/hardware`
  passed on a TC001 and a TC002, run with `--hardware` and `--hardware-writes` on 2026-12-13 with
  version 0.4.0. This includes the six read tests of the audio state, the stations
  (TC002 only), the melodies, the MP3 files, the files and the icon links, which
  were listed as not run on a clock. The docstrings of these tests and the pages
  no longer list them as not run. The output, the date and the firmware versions of
  that run were not seen. The hardware transport still refuses every script
  request, and nothing about the scripts was seen on a clock.

## [0.4.0] - 2026-12-13

This release adds the scripts: reading and installing a script, replacing it only
if its source is unchanged, reading and changing its settings and its data,
listing the values that scripts share, storing its sounds and removing it. The
clients can also wait until a clock answers again after a restart. It is alpha
software.

What is listed here was seen on `awtrix-linux` only, not on a clock.

### Added

#### Waiting for a clock

- `device.wait_until_online()` on both clients polls `GET /version` until the
  clock answers and returns the version text as it was sent. The arguments are
  keyword-only: `timeout` (default 120 seconds), `interval` (default 1) and
  `wait_for_offline` (default 0). A failed connection, a timeout, a busy or
  unavailable clock (503) and an empty answer keep the wait going; every other
  error, such as a wrong login, is raised after one request. A busy clock is not
  asked again within an attempt. Each network phase of an attempt waits for at
  most 5 seconds, so `timeout` is a target and not a hard limit. When it runs
  out, `RequestTimeout` is raised with the last error as its `__cause__`. With
  `wait_for_offline`, a clock that is about to restart is first given up to that
  many seconds to go away, which only works if an attempt falls into the time in
  which it is gone; a short `interval` was needed for that on `awtrix-linux`.
  The cached capabilities are dropped once the clock has answered. The arguments
  are checked before anything is sent, with `TypeError` or `ValueError`. It was
  seen on `awtrix-linux` only, not on a clock.

#### Scripts

- `scripts.source()` on both clients reads the source of an installed script as
  text, exactly as the clock stores it. No newline is changed, a byte order mark
  stays, and an empty source is a valid answer. The request asks for the content
  as it is stored (`Accept-Encoding: identity`). A source that is no valid UTF-8
  raises `InvalidResponseError`, which never holds the content. The name follows
  the rule of an app name: 1 to 32 letters, digits, underscores or hyphens, and
  `active`, `next`, `previous` and `order` are refused before anything is sent,
  as the clock refuses them with 400. A script that does not exist raises
  `NotFoundError`. It was seen on `awtrix-linux` only, not on a clock.
- `scripts.install()` on both clients installs a script, or replaces the script
  of that name, from a `str` that is sent as UTF-8 and is not changed in any
  way. It returns a `ScriptResult` with `ok`, `name` and `error`, and
  `raise_for_error()` raises `ScriptError` with the message, line and hook. **A
  call that returns does not mean that the script works**: a script that fails
  to compile or to run its `setup` is installed all the same and is answered
  with 200 and an `error`, so the result must be checked. `line` and `hook` are
  `None` where the clock did not send them. There is no local size limit, and
  nothing but a `str` that can be written as UTF-8 is refused; the name rule is
  that of `scripts.source()`. A request that timed out is not sent again, the
  script may have been installed all the same, and sending it again is safe. A
  source that starts with a byte order mark is stored unchanged, but the clock
  reports a syntax error for it. It was seen on `awtrix-linux` only, not on a
  clock: 8 MiB was taken and 16 MiB was refused with 413, an empty source with
  422, and scripts that were installed with the storage in use were answered
  with 200 and no `error` while they were missing from `/SCRIPTS`.
- `scripts.update()` on both clients replaces a script only if its stored source
  is still exactly `expected_source`, and creates one only if `expected_source`
  is `None` and no script of that name exists. `expected_source` is a required
  keyword argument, and the call returns `None`. The text is compared byte for
  byte, so the source that `scripts.source()` returned is the one to give back.
  A source that changed in the meantime raises `ConflictError` with the code
  `scriptChanged`, also for a script that already exists under a name that was
  to be created; the two cannot be told apart. A new source that does not
  compile raises `InvalidValueError` with the message of the compiler, and the
  old script stays in place, where `scripts.install()` would store it with an
  `error`. A source that is identical to the stored one is answered with 200
  even if it does not compile. An error that happens when the script runs later
  is not reported. The request needs the capability `scriptUpdates`: without it,
  `UnsupportedFeatureError` is raised before anything is sent, and the call
  never falls back to `scripts.install()`. A request that timed out is not sent
  again; sending it again is not safe, as it is answered with 409 if the first
  one was applied. No local size limit applies, and the arguments are checked
  before anything is sent, with `ValueError` or `TypeError`. The route was seen
  on `awtrix-linux` only, not on a clock: a body of more than 8388608 bytes was
  refused with 413, and the clock answered 503 when its scripting was switched
  off after a restart.
- `scripts.config()` on both clients reads the settings that a script declares
  with `@config` lines in its header, as a `ScriptConfig` of `ScriptConfigField`
  entries in the order of the header: the key, the type (`bool`, `text`,
  `number`, `slider`, `select` or `color`), the label, the default and the value
  now, and help, unit, group, hint, limits, `maxlen` and options only where the
  header gave them. `value_as_color()` and `default_as_color()` make a `Color`
  of a color setting. A script without settings gives an empty list, and
  `warnings` lists the lines of the header that the clock could not read. The
  clock listed more than 12 settings and 12 options when a script declared them.
- `scripts.update_config()` on both clients changes some settings of a script
  and returns a `ScriptResult`. All changes are applied or none: a key that is
  not declared, a value of the wrong type, a `select` value that is not offered,
  a text that is too long and a script without settings raise
  `InvalidValueError` with the field, and nothing is changed and the script is
  not restarted. A number beyond its limits is set to the nearest limit, `step`
  is not applied and large numbers keep about ten significant digits. **Saving
  restarts the script**, also for a value that is the same, and the restarted
  script can fail with a 200 answer, so `raise_for_error()` of the result is the
  check to make. A `Color`, an `Hsv` and `"#RRGGBB"` are stored as the number of
  the color; a whole number beyond 0 to 16777215 was changed by the clock for a
  color setting without a sign, and it is not refused here because the type of a
  setting is not known. Before anything is sent, `ValueError` is raised for a
  name that is refused, for an empty mapping (the clock restarted the script and
  changed nothing), for a key that does not match `[A-Za-z_][A-Za-z0-9_]{0,23}`
  and for a value that is no `bool`, `str`, whole number, finite `float`,
  `Color` or `Hsv`; the messages name the key and never the value. A request
  that timed out is not sent again. With scripting switched off after a restart,
  `config` worked and `update_config` answered 503. The routes were seen on
  `awtrix-linux` only, not on a clock.
- `scripts.data()` on both clients reads what a script stored with `store.set`
  as a plain `dict` with the types of JSON, which is empty for a script that
  stored nothing. The settings of the script are not in it, and the data is kept
  when the clock restarts. With scripting switched off, after a restart, the
  data could still be read.
- `scripts.update_data()` on both clients sets keys and removes those whose
  value is `None`, and keeps the others. A nested mapping replaces the stored
  one. **Saving restarts the script**, also for a change that changes nothing,
  and the restarted script can fail with a 200 answer, so `raise_for_error()` of
  the `ScriptResult` is the check to make; the values were saved all the same. A
  key that is a setting of the script raises `InvalidValueError` with the field
  and nothing is changed. Before anything is sent, `ValueError` is raised for a
  name that is refused, for an empty mapping (the clock restarted the script and
  changed nothing), for a key that is empty, no `str` or holds a NUL, and for a
  value that is no `None`, `bool`, `str` without a NUL, whole number of 64 bits,
  finite `float` that fits in 32 bits, or list or mapping of these, nested at
  most 14 levels, or that holds the same value so often that the changes hold
  more than 5 million values; the messages name the key and never the value. The
  refusals are of what destroyed data on the clock: a NUL made it drop all the
  data of the script, a number beyond 64 bits was wrapped around, and a float
  beyond 32 bits was not stored and removed the key. The clock keeps about 6
  significant digits of a float, which is not checked. With scripting switched
  off after a restart, the change answered 503. 403 in setup mode, 409
  `scriptsOnHost` and 507 for a full memory are upstream documentation and were
  not seen. A request that timed out is not sent again. A body above the limit
  of the platform (2 MiB, and 8192 bytes for `esp32` and `esp32s3`) raises
  `PayloadTooLargeError` before it is sent, as for `update_config`; the 8 MiB
  that `awtrix-linux` took are no limit of a clock.
- `scripts.shared()` on both clients lists the values that scripts share as
  `SharedValue` entries: the owner, the key, the type (`int`, `real`, `bool` or
  `string`), the value and the age in milliseconds, sorted by owner and key. A
  `real` with no fraction has a whole number as its value, and one that is not
  finite has `None`. It only reads. What a script shared is dropped by a restart
  of the clock, and when the script is removed, saved again or restarted, and
  with scripting switched off, after a restart, the route answered 503.
- `scripts.sounds.list()`, `scripts.sounds.upload()`, `scripts.sounds.delete()`
  and `scripts.sounds.delete_all()` on both clients list, store and delete the
  sounds in the folder of a script. The models `ScriptSound` and
  `ScriptSoundList` hold what the list answers, and the resources
  `ScriptSoundsResource` and `AsyncScriptSoundsResource` are exported.
  `apps.delete()` keeps the sounds of a script. `scripts.sounds.list()` returns
  the sounds with their size and SHA-256 and the storage of the whole clock.
  `upload(name, source, sound=None)` takes a path, which is named by its stem,
  or bytes, which need `sound`, and replaces a sound of that name. The script
  name, then the sound name, are checked before a file is read, and a refused
  name raises `ValueError` that speaks of a sound and never holds the value. The
  content and the size are not checked here: the clock answered 415 for data
  that is no MP3, 413 above 8388608 bytes of body and 507 for a full storage.
  `scripts.sounds.delete()` raises `NotFoundError` for a sound that is not
  there, also the second time and for a script that is not there, and is not
  idempotent. `scripts.sounds.delete_all()` answers with success when there is
  nothing to delete and can be repeated. With a folder that could not be
  written, `delete_all` answered 200 and left the sounds, so a list shows
  whether they are gone.
- `scripts.remove(name, sounds=True)` deletes the app and then all its sounds in
  two requests, **so the sounds go by default**; `sounds=False` deletes only the
  app, as `apps.delete()` does. Nothing is looked at before, no 404 is caught
  and nothing is rolled back: an error of the first request sends no second one,
  an error of the second is raised as it is, and the whole call can be repeated.
  `sounds` must be a `bool`. These were seen on `awtrix-linux` only, not on a
  clock.
- The hardware tests refuse every request to a script, reads included, with
  every option: the source, the install, the update, the settings, the data, the
  values that scripts share and the sounds. A `scripts.remove()` with writes
  allowed sends only the first request, and the second is refused. Nothing is
  played.
- The models and resources `ScriptResult`, `ScriptsResource` and
  `AsyncScriptsResource`. `ScriptResult` and `ConfigWriteResult` share their
  behaviour; the latter is unchanged.

### Hardware tests not yet run

Six hardware tests are written and were not run on a TC001 or a TC002. They only
read. `uv run pytest tests/hardware --hardware -s` runs them with the other read
tests:

- `test_the_audio_state_is_read` (TC001 and TC002)
- `test_the_stations_are_read` (TC002 only)
- `test_the_melodies_are_read` (TC001 and TC002)
- `test_the_mp3s_are_read` (TC001 and TC002)
- `test_the_files_are_read` (TC001 and TC002)
- `test_the_icon_origins_are_read` (TC001 and TC002)

No write route of the audio, the melodies, the MP3 files, the files and the icons
was ever seen on a clock: the hardware transport refuses all of them, and no
hardware test plays, uploads, deletes, renames or saves anything.

No hardware test reads or writes a script: the hardware transport refuses every
script request (F53 to F64) with every option, and everything about the scripts
was seen on `awtrix-linux` only.

## [0.3.0] - 2026-12-12

This release adds the audio and the files: the audio state, the radio stations,
playing and stopping sounds, the melodies, the MP3 files, the files of the four
asset folders with their download, and the icons with their links to the icon
hub. It is alpha software.

What is listed here was seen on `awtrix-linux` only, not on a clock.

### Added

- `audio.state()` on both clients reads the audio state of the clock as an
  `AudioState`, with the models `RadioState`, `AudioGroupState` and `RadioStation`.
  Every field is optional and unknown keys are kept. The call is silent, plays
  nothing and needs no feature of the clock; that it works on every platform is
  the upstream description.
- `audio.stations.get()` reads the radio stations as a list of `RadioStation`, in
  the order of the clock. Upstream says "alphabetical order by name"; `awtrix-linux`
  folded the case of ASCII letters, put 9 before 10, kept equal names in byte
  order and did not fold non-ASCII letters. The URL of a station is left out of
  `repr`.
- `audio.stations.replace()` replaces the whole list of stations, and an empty
  list erases it. It takes a `list` or a `tuple` of `RadioStation` and sends the
  name and the URL only. The library refuses an entry that is no `RadioStation`,
  a name or URL that is not text, and a control character or a lone surrogate in
  either. `awtrix-linux` took a tab, a newline and a NUL (and an ESC in a name)
  and then answered with a list that is no JSON, so every character below U+0020
  is refused as a precaution, and a lone surrogate cannot be written as JSON.
  The limits (32 stations, 24 characters in a name, 255 in a URL, a lower-case
  `http://` or `https://`, no name twice) are left to the clock, which answers
  422 with the field. A list that the clock applied but could not save raises
  `NotPersistedError`.
- The resources `AudioResource`, `AsyncAudioResource`, `AudioStationsResource` and
  `AsyncAudioStationsResource`. This is the first use of a platform requirement:
  the routes for the stations are sent to `esp32s3`, `tc002` and `linux`, and an
  `esp32` (TC001) is refused locally with `UnsupportedFeatureError` after one read
  of the capabilities. The feature specification lists them for S and T only; the
  library adds `linux` because, according to the owner, the TC002 runs
  `awtrix-linux` inside and the routes were answered by `awtrix-linux` in a
  container.
- The hardware tests `test_the_audio_state_is_read` and
  `test_the_stations_are_read` (TC002 only), and integration tests for the state
  and the stations. The hardware tests were not run on a clock yet. The hardware
  transport refuses replacing the stations and any change under `/api/v1/audio`,
  and passes the reads.
- `audio.play(sound)` on both clients plays a sound, and **makes a noise on a real
  clock**. It takes what the sound of a notification takes: a name, a `Sound`, or
  a list or tuple of one to four of them. It returns `None` once the clock has
  accepted the sound, which is not the same as heard. `audio.stop(group=None)`
  stops everything, or one group: `"alert"`, `"app"` or `"radio"`. The library
  refuses `None`, an empty text and anything that is no sound, and any other
  group, with `ValueError` before it sends anything. `awtrix-linux` has no audio
  and answered every sound that passed the checks with 503 `unavailable`, which is
  not retried, and a file or a station that does not exist with 503 too, not 404.
  `stop` was answered with 200 with nothing playing. That a sound plays as an
  alert, that `loop` repeats it until a stop and that a list plays its first
  playable entry is the upstream description, not seen on a clock.
- The hardware transport always refuses `audio.play` and `audio.stop`. No hardware
  test plays or stops a sound, and a test of a sound on a clock is left for later.
- `audio.melodies.list()` reads the stored melodies as a `MelodyList` of `Melody`
  objects (`name`, `rtttl`, `size_bytes`, `notes`, `duration_ms`, `valid`, and
  `error` and `index` for a melody that cannot be read) with the storage that is
  used. `audio.melodies.save(name, rtttl)` returns `True` for a new melody (201)
  and `False` for a replaced one (200), and `audio.melodies.delete(name)` returns
  `None`. Nothing is played. The library refuses a name that is not 1 to 24
  characters of `A-Z`, `a-z`, `0-9`, `_` and `-`, an `rtttl` that is no text and
  one with a lone surrogate, with `ValueError` before it sends anything. On
  `awtrix-linux` the clock set the title of a stored melody to its name, counted
  the limit of 512 characters on the stored text, answered an unknown name on a
  delete with 404, a name that an uploaded MP3 has with 409 `nameTaken`, and
  refused a save with 507 only when the melody folder could not be written. That
  a full storage gives the 507 is the upstream description. The models `Melody` and
  `MelodyList`, and the resources `AudioMelodiesResource` and
  `AsyncAudioMelodiesResource`, are exported.
- The hardware transport always refuses `audio.melodies.save` and
  `audio.melodies.delete`, and passes `audio.melodies.list`. A hardware test reads
  the list with counts and storage numbers only; it was not run on a clock yet.
  No hardware test saves or deletes a melody.
- `audio.mp3.list()` reads the MP3 files as an `Mp3List` of `Mp3File` objects
  (`name` with the `.mp3` ending, and `size`) and `Mp3Script` objects (the sounds
  of a script, with `title` and `orphan`), with the storage that is used.
  `audio.mp3.upload(source, name=None)` stores a file from a path or from `bytes`,
  `bytearray` or `memoryview`, `audio.mp3.rename(old, new)` renames one, and
  `audio.mp3.delete(name)` deletes one; all three return `None`. A `str` is always
  a path, never content. Names are given without `.mp3`, and the library refuses
  one that is not 1 to 32 characters of `A-Z`, `a-z`, `0-9`, `_` and `-`, bytes
  without a name, a stem that does not match and a source of another type, with
  `ValueError` before it sends anything. A file is read completely, and an upload
  holds it twice in memory (three times for `bytearray` and `memoryview`). There
  is no size limit in the library for an upload; the clock decides. Nothing is
  played. On `awtrix-linux` the clock refused data that is no MP3 with 415
  (`ApiError`), took 4 MiB and refused 8 MiB and above with 413, answered a name
  that a melody has with 409 `nameTaken` (for an upload and for a rename) and an
  unknown file with 404, and refused an upload with 507 when the MP3 folder could
  not be written. That MP3 files are stored on every platform and that a TC001
  does not play them is the upstream description, not seen on a clock. An upload
  that raised `RequestTimeout` may have been stored. The models `Mp3List`,
  `Mp3File` and `Mp3Script`, and the resources `AudioMp3Resource` and
  `AsyncAudioMp3Resource`, are exported.
- Requests with files are sent as `multipart/form-data` by the transport, with the
  `upload_timeout` of the client unless the operation has a timeout of its own. The
  body is built once, so that a busy clock gets the same bytes again.
- The hardware transport always refuses `audio.mp3.upload`, `audio.mp3.rename` and
  `audio.mp3.delete`, and passes `audio.mp3.list`. A hardware test reads the list
  with counts and storage numbers only; it was not run on a clock yet. No hardware
  test uploads, renames or deletes an MP3 file.
- `files.list(directory="/ICONS")` reads the files of a folder as a `FileList`
  of `StoredFile` objects (`name` without the folder, and `size`), with the
  storage that is used. `files.upload(source, directory="/ICONS",
  filename=None)` stores one file from a path or from `bytes`, `bytearray` or
  `memoryview` in `/ICONS`, `/MELODIES`, `/PALETTES` or `/MP3`, and
  `files.delete(path)` deletes the file at `/FOLDER/name`; both return `None`. A
  `str` is always a path, never content. The library refuses a folder that is
  not exactly one of the four, a name that is empty, `.` or `..`, holds a slash,
  a backslash, a quote, a control character or two dots in a row, a name in
  `/MP3` that is not `[A-Za-z0-9_-]{1,32}.mp3`, and bytes without a `filename`,
  with `ValueError` before it sends anything; a folder of a listing is only
  refused if it cannot be a path. A colon is left to the clock. A file is read
  completely, and an upload holds it twice in memory (three times for
  `bytearray` and `memoryview`). There is no size limit in the library for an
  upload; the clock decides. Nothing is played. These calls do not rewrite what
  `audio.melodies` and `audio.mp3` check; prefer those for melodies and MP3
  files. On `awtrix-linux` the folder decided what content the clock took,
  content that does not fit gave 415 (`ApiError`), a file of 8 MiB and above
  gave 413 (raw bodies of 9 and 16 MiB too) while a file of 7 MiB was taken, a
  name in conflict between `name.txt` in `/MELODIES` and `name.mp3` in `/MP3`
  gave 409 `nameTaken`, a file that does not exist gave 404 on a delete, and the
  clock listed most folders with no order (a colon or `..` in a folder name gave
  400). A login was refused with 401 at once for an upload, unlike the upstream
  text, which says after the whole body. That deleting an icon removes its link
  to the icon hub, and the 403 in setup mode, are the upstream description, not
  seen. The models `FileList` and `StoredFile`, and the resources
  `FilesResource` and `AsyncFilesResource`, are exported.
- The hardware transport always refuses `files.upload` and `files.delete`, and
  any change under `/api/v1/files`. It passes `files.list` only for the four
  folders above, so the names of scripts are never read. A hardware test reads
  the four folders with types and storage numbers only; it was not run on a
  clock yet.
- `files.download(path)` returns the content of a stored file as `bytes`. The
  path is `/apploop.json`, `/radio.json`, or a name below `/ICONS/`,
  `/MELODIES/`, `/PALETTES/`, `/MP3/` or `/SCRIPTS/`, which may lie in folders of
  its own, with at most 8 segments. Every segment is encoded. The library
  refuses a path that is no `str`, a folder without a name, another folder or
  case, an empty, `.` or `..` segment, two dots in a row, a control character and
  a backslash with `ValueError`, and the message never holds the path. The
  content is returned as it is, never read as JSON or text, and an empty file
  gives empty `bytes`. The whole file is read into memory and there is no size
  limit. The request asks for `Accept-Encoding: identity`. On `awtrix-linux` a
  file that does not exist gave 404 (`NotFoundError`), the uploaded files of the
  four folders and the sound of a script were served with the same bytes, a
  login was needed for every download, and `/radio.json` and `/apploop.json` gave
  404 until they had been written. `/radio.json` can hold addresses of stations
  with credentials, and `/SCRIPTS` holds the scripts of the owner: the library
  never logs the content, while the path appears in its debug log and in the
  `httpx` log at the level INFO. The 403 in setup mode, and that `/SCRIPTS`,
  `/apploop.json` and `/radio.json` are served outside of it only, are the
  upstream description, not seen.
- The hardware transport passes only a `GET` or a `HEAD` of one flat file of
  `/ICONS`, `/MELODIES` or `/PALETTES`, with a raw path of exactly
  `/FOLDER/name` and no query, and refuses every other request for a stored file,
  `/MP3`, `/SCRIPTS`, `/radio.json` and `/apploop.json` included, with every
  option. No hardware test downloads a file.
- `icons.rename(old, new)`, `icons.origins()`, `icons.set_origin(name, hub, slug,
  sha256)` and `icons.delete_origin(name)` on both clients rename an icon and
  manage its link to the icon hub that it came from. Every name is the full file
  name with its extension, such as `mail.gif`. `origins()` returns a list of
  `IconOrigin`, with `name`, `hub`, `slug` and `sha256`, each a `str` or `None`;
  the three others return `None`. The library only refuses a value that is no
  `str` or cannot be written as UTF-8, with `ValueError`, and leaves the form of
  the names, hubs, slugs and checksums to the clock. The checksum is never
  computed by the library: it stays the responsibility of the caller, and a file
  that is uploaded over an icon keeps its link with the old checksum. The body of
  `set_origin` is limited to 1024 bytes, the first request with a fixed limit of
  its own, and a larger one raises `PayloadTooLargeError` without being sent. A
  rename leaves apps, notifications and scripts that use the old name unchanged,
  and the library cannot find them. The resources `IconsResource` and
  `AsyncIconsResource` and the model `IconOrigin` are exported. On
  `awtrix-linux`, a name that exists, also with the other extension, gave 409
  (`ConflictError`, not retried), a changed extension 400 and a missing icon 404;
  `files.delete` removed the link, a delete of a link that does not exist gave
  200, and a store that could not be written gave 500 (`ApiError`, code
  `storageError`). The 403 in setup mode, the 507 for 64 links or 16 KiB and the
  limit of 64 links are the upstream description, not seen. The query of
  `delete_origin` appears in the `httpx` log at the level INFO, the debug log of
  the library holds the method and the path only.
- The hardware transport always refuses `icons.rename`, `icons.set_origin` and
  `icons.delete_origin`, and any request under `/api/v1/icons` that is not a
  `GET`. It passes `icons.origins` only as a `GET` of exactly
  `/api/v1/icons/origins`, written as it is, with no query and no body. A hardware
  test reads the links with types only; it was not run on a clock yet.

### Hardware tests not yet run

Six hardware tests are written and were not run on a TC001 or a TC002. They only
read. `uv run pytest tests/hardware --hardware -s` runs them with the other read
tests:

- `test_the_audio_state_is_read` (TC001 and TC002)
- `test_the_stations_are_read` (TC002 only)
- `test_the_melodies_are_read` (TC001 and TC002)
- `test_the_mp3s_are_read` (TC001 and TC002)
- `test_the_files_are_read` (TC001 and TC002)
- `test_the_icon_origins_are_read` (TC001 and TC002)

No write route of the audio, the melodies, the MP3 files, the files and the icons
was ever seen on a clock: the hardware transport refuses all of them, and no
hardware test plays, uploads, deletes, renames or saves anything.

## [0.2.0] - 2026-12-09

This release adds the apps and the settings: the list of apps, showing, switching
and ordering them, the settings of the built-in apps, and reading, changing and
resetting the settings of the clock. The guides `docs/apps.md` and
`docs/settings.md` describe them. It is alpha software, and most of what is
written about the clock was seen on `awtrix-linux` only.

### Added

- `apps.list()` on both clients reads the apps of the clock as a list of
  `AppInfo`, in the order of the clock, with the models `ScriptErrorInfo`,
  `ScriptMeta`, `ScriptRequirement`, `ScriptNeed` and `ScriptDisplayRequirement`
  for the fields of scripts. On `awtrix-linux`, built-in and pushed apps carried
  `origin` and `present`, the apps of an order came first with their `slot`, and
  a name of the order that no app had was listed with `origin` as `None`. No
  script or module was seen there, so their fields follow the upstream
  documentation and were checked with mock data only. The hardware test that
  reads the list ran on a TC001 and a TC002 on 2026-12-09 and passed, according
  to the owner; run details are not recorded. The fields of scripts and modules
  were not seen on a clock.
- `apps.show()`, `apps.next()` and `apps.previous()` on both clients switch the
  display to an app and move to the next and the previous one. `show` takes a
  `fast` flag that must be a `bool`, and it refuses the names `active`, `next`,
  `previous` and `order`. On `awtrix-linux`, an unknown name was answered with 404
  and raised `NotFoundError`, and only the JSON `true` was read as fast, so any
  other value would have been slowed down silently. According to the owner, the
  hardware test that shows an app and moves to the next and the previous one
  passed on a TC001 and a TC002 on 2026-12-09, so these calls were seen working
  on both clocks. The 404 and the `fast` behaviour are from `awtrix-linux` only
  and were not seen on a clock.
- `apps.set_enabled()` and `apps.set_order()` on both clients switch one app on
  or off and set the switched-off apps and the order. `set_order(disabled,
  order=None)` takes the complete list of the switched-off apps: every app that
  `disabled` does not name is switched on, also one that `set_enabled` switched
  off. Both lists must be a `list` or a `tuple` of names that pass the same check
  as for `push`, and `enabled` must be a `bool`; otherwise `ValueError` is
  raised and nothing is sent. A 507 with the text "applied, not saved yet"
  raises the new case `NotPersistedError`, a subclass of
  `InsufficientStorageError`, and is not retried. On `awtrix-linux`, the
  calls, a switched-off app that is skipped by `next` and refused by `show`, the
  names that the clock keeps, the answers of 400 and 422 and the 507 with a data
  folder that could not be written to were seen. None of it was seen on a TC001
  or a TC002. The hardware test that switches an `awtrixng-hw-` app off and on
  with `set_enabled` passed on both clocks on 2026-12-09, according to the
  owner, with run details not recorded. The route of `set_order` is always
  refused by the hardware transport, so it was not run on a clock.
- `apps.builtin_config()` and `apps.update_builtin_config()` on both clients
  read and change the settings of a built-in app, with the models
  `BuiltinAppConfig`, `BuiltinAppField` and `ConfigWriteResult`. A field offers
  `value_as_color()` and `default_as_color()`, and `BuiltinAppConfig.field(key)`
  finds one. A change takes each setting at its place or as a dotted key, which
  is expanded because awtrix-linux refused a dotted key at the top, and it takes
  `Color`, `Hsv`, `"#RRGGBB"` texts and numbers. The settings are global, and
  the change is all or nothing. The library refuses an empty change, a float, a
  list of numbers and a whole number below 0 or above 16777215 for every
  setting, as awtrix-linux altered such numbers for colors without an error. On
  `awtrix-linux`, the settings of `Time` and `Date`, the answers 400, 404 and
  422 with `field`, and the persistence of a change were seen; 507 and 403 were
  not, so `NotPersistedError` is not raised for this route. The hardware test
  that reads the settings of `Time` passed on a TC001 and a TC002 on 2026-12-09,
  according to the owner, with run details not recorded; the change of the
  settings of a built-in app was not seen on a clock. The hardware transport
  passes the read for the name of any built-in app, but not for a name with a
  refused word, a slash or a control character, and always refuses the change.
- `settings.get()` on both clients reads all settings of the clock as a
  `Settings`, with the models `ScrollSettings` and `WeekdayBar`. A key that the
  clock did not send is `None`, and `model_fields_set` tells that from a `null`
  that was sent, which `awtrix-linux` used for colors that were not set. Test a
  switch such as `auto_transition` with `is True` or `is False`. Colors are
  `Color` values, enum-like settings stay `str`, and unknown keys stay in
  `model_extra`. On `awtrix-linux`, all 46 keys of the specification were sent,
  the settings agreed with those of the built-in apps, and the apps changed by
  themselves with `auto_transition` on and two apps in the loop. The hardware
  test that reads the settings passed on a TC001 and a TC002 on 2026-12-09,
  according to the owner, with run details not recorded. The hardware transport
  passes a `GET` or `HEAD` of exactly `/api/v1/settings`, `HEAD` included
  although awtrix-linux answered 405 to it and the library never sends it; every
  path below it and every change stays refused.
- `settings.update()` on both clients changes settings of the clock with a
  `PATCH` of `/api/v1/settings` and returns all settings as a `Settings`. It takes
  a `SettingsUpdate`, which has the fields of `Settings` and sends only those that
  are set, and a `WeekdayBarUpdate` for the weekday bars. The seven colors that
  can be cleared take `None`, which is sent as `null`. The words are the literal
  types `TransitionDirection`, `TimeSeparatorMode`, `DateOrder`, `DateSeparator`,
  `DateYearMode`, `ClockFace`, `MusicSource` and `WeekendDay`, in the canonical
  spelling only. `Settings.to_update()` turns read settings into an update. An
  update that sets nothing, and a `scroll` or a weekday bar that sets nothing, are
  refused with `ValueError` before a request is sent. Two numbers are refused
  because `awtrix-linux` took them without an error and kept another value: an
  `app_duration_ms` above 9223372036854775807 and a `gamma` of
  3.4028235677973366e38 or more. Upstream gives no upper limit for either, and the
  bounds come from `awtrix-linux` only. On `awtrix-linux`, the change was all or
  nothing, `InvalidValueError.field` named the first wrong key, a `weekday_bar`
  also changed the bar of the `Date` app, and the answer was the same as a read
  afterwards. A 200 was no proof that the change was saved: with a data folder
  that could not be written to, the old value came back after a restart. The
  answer 507 and the 403 of the setup mode were not seen. Nothing was seen on a
  TC001 or a TC002, and the hardware transport always refuses the route, so no
  hardware test writes settings.
- `settings.reset()` on both clients resets all settings of the clock to their
  defaults and restarts it, with a `POST` of `/api/v1/settings/reset`. It returns
  `None`. The keyword `confirm` must be `True` itself: without it, also with
  `False`, `1`, `"yes"` or `None`, `ConfirmationRequiredError` is raised and
  nothing is sent. The clock answers before it restarts, and the library waits for
  nothing, so the next call can fail until the clock is back. The cached
  capabilities are dropped once the request has been sent. On `awtrix-linux`, the
  settings read back as those of a new clock, the `/system` configuration, the
  scripts and the order lists were kept, and a pushed app was gone. The process
  ended after the answer, so a container needed a restart policy to come back. A
  call right after the reset raised `ConnectionFailed`, or `InvalidResponseError`
  for an answer of 200 with an empty body, which was seen with the synchronous
  client only. A 200 was no proof that the settings
  were reset: with a data folder that could not be written to, the saved settings
  stayed. Nothing was seen on a TC001 or a TC002, and the hardware transport always
  refuses the route, so no hardware test resets a clock. The integration tests
  start a container of their own for each reset.
- The release workflow has a job `github-release`. After the upload to PyPI, it
  makes a GitHub release of the tag, with the changelog section of the version as
  notes, and it uploads the files of the build to it. A release that exists
  already keeps its notes and gets its files replaced. The job has never run: it was checked by tests that read the file and run its
  scripts with a fake `gh`, not on GitHub.

### Hardware tests of 2026-12-09

According to the owner, the whole hardware set, run with `--hardware
--hardware-writes`, passed on a TC001 and a TC002 on 2026-12-09, and everything
was visible as the `LOOK` lines described. This includes
`test_an_app_is_switched_off_and_on_again`,
`test_the_time_app_offers_its_fields_for_reading` and
`test_the_settings_are_read`. Run details and the firmware versions are not
recorded. A first asynchronous run on the TC001 failed with a connection timeout
on a `DELETE` in `test_several_apps_are_pushed_and_deleted` and passed on a
rerun; the cause was not recorded. The hardware transport refuses the change and
the reset of the settings with every option, so no hardware test changes or
resets the settings or changes the settings of a built-in app, and none of that
was seen on a clock.

## [0.1.0] - 2026-12-06

This is the first release. It is alpha software for AWTRIX NG firmware 1.3.0 or
newer and Python 3.11 or newer. It covers the state, version and capabilities of
a clock, indicators, notifications, pushed apps, the display with its overlay,
the mood light and the picture of the screen. The rest of the API of the
firmware is not covered yet. The owner replaces `YYYY-MM-DD` with the date of
the tag when tagging, see `docs/releasing.md`.

### Added

- `AwtrixClient` and `AsyncAwtrixClient` with a configurable port and
  timeouts, HTTP Basic authentication and retries while the clock is busy.
- Exceptions for network problems, error answers and invalid answers, all
  derived from `AwtrixError`.
- Types for colors, durations, secrets and the names of apps, melodies and MP3
  files, and base classes for request and response models. An HSV color with a
  hue outside -2147483648 to 2147483647 raises `ValueError`, so it is not sent:
  for the first hue beyond either end, `awtrix-linux` showed another color than
  that of its angle.
- `device.state()` and `device.version()`.
- A check of the size of a request body before it is sent. A body of more than
  2 MiB is refused with `PayloadTooLargeError` for every clock, and one of more
  than 8192 bytes is refused for `esp32` and `esp32s3`, whose platform is read
  once with the capabilities if it is not known yet. A request whose capabilities
  cannot be read because the clock answers with an error is sent. These sizes
  are those of the upstream documentation. They were not observed on a clock,
  and `awtrix-linux` took bodies of up to 8 MiB. Known limitation: the limit of
  2 MiB holds for every clock, `awtrix-linux` included, and there is no option to
  lift it yet.
- `device.capabilities()`, which is read once and then cached, and the checks
  that refuse a request for a feature that the clock does not have with
  `UnsupportedFeatureError`.
- `indicators.set()` and `indicators.clear()`. They raise `ValueError` without
  sending anything for an indicator number other than 1, 2 or 3. `set()` does so
  too for a call without a value, an invalid color and a blink or fade time
  outside 0 to 65535 ms, which the clock would store as 0.
- `display.state()`, `display.on()` and `display.off()`.
- `display.set_overlay()` for the weather overlay that all apps share and its
  speed, palette and blend, and the type `PaletteValue` for the palette. It
  raises `ValueError` without sending anything for:
  - a call without an argument, as there would be nothing to change;
  - a speed outside 0.1 to 10, which the clock would change to one of these two;
  - a speed or blend of `None`, which the clock would take as 0.1 and as off;
  - a speed or blend of another type, such as a `str`, which the clock would
    convert;
  - a palette color that is invalid, such as a channel above 255, which the clock
    would change to another color;
  - an overlay or palette of another type, as the library converts no types.
- `display.set_moodlight()` and `display.clear_moodlight()` for the mood light.
  `set_moodlight()` raises `ValueError` without sending anything for the
  following, with reasons that were observed on `awtrix-linux`:
  - a call without a value, as the clock refuses an empty body;
  - a color together with kelvin, as the clock would ignore the color;
  - a kelvin outside 1000 to 40000, in whose place the clock would use one of
    these two;
  - a brightness outside 0 to 255, which the clock does not refuse but stores as
    another number, such as 0 for 256;
  - a kelvin or brightness of another type, such as a `str` or `bool`, which the
    clock would convert;
  - an invalid color: the clock refuses some, such as a color name, and changes
    others, such as a channel above 255.
- `display.screen()` and the type `Screen`, which holds the width, the height and
  the packed colors of the picture on the display. `pixel(x, y)`, `rows()` and
  `to_png(scale=1)` read it. The call raises `InvalidResponseError` for an answer
  that lacks a field, whose number of pixels is not the width times the height,
  or that holds a pixel other than an int from 0 to 16777215; nothing is
  repaired. The methods of `Screen` raise `ValueError` for a pixel outside the
  picture, for a `scale` other than an int from 1 to 64 and for a list of pixels
  that was changed to no longer fit.
- `Payload`, the base of the notification and of the pushed app, with its fields
  for text and scrolling, and the types `TextFragment` and `Scroll` and the
  aliases `TextCase`, `TextAlign`, `ScrollMode`, `ScrollDirection`,
  `ScrollEntry` and `ScrollWhenFits`. They cannot be sent yet, as the routes for
  notifications and pushed apps follow with later releases. They raise a
  validation error without sending anything for:
  - a value of a wrong type, such as a `str` where a number belongs or a `list`
    of plain strings as the text, and a word outside the values of its field;
  - `None`, as none of the fields means anything by `null`: for most the clock
    ignores it, and for some it answers with an error;
  - a blink or fade period, a text offset or a `Scroll` number beyond signed 32
    bits, which `awtrix-linux` wraps around so that 4294967296 acts as 0, and a
    negative blink or fade period, which it takes as off. The second goes further
    than the wrap-around alone: the clock turns the effect off without an error,
    so a negative period is refused too.
- The icon fields of `Payload`: `icon`, `icon_mode`, `icon_offset_x`,
  `icon_gap` and `icons`, with the type `PlacedIcon` for an extra icon at a
  position and the alias `IconMode`. `icon_data_url()` turns the bytes or the
  file of a GIF or JPEG image into a data URL for the `icon`. These raise an
  error without sending anything for:
  - an `icon_offset_x` beyond signed 32 bits, which `awtrix-linux` wraps around
    as it does for the text offset;
  - a `PlacedIcon` without the argument `icon`, a list of plain strings as
    `icons`, `None` for any of the fields, and a value of a wrong type, such as
    a fraction as an offset, which the clock cuts to a whole number, or a `str`,
    which it ignores;
  - `icon_data_url()` with a `str`, which could be a path, an ID or base64
    (`TypeError`), and with anything but a GIF or JPEG, such as a PNG, with an
    empty input and with more than 2 MiB (`ValueError`).

  The gap and the positions are not checked, as the clock refuses a gap outside
  0 to 128, a position outside -65535 to 65535 and more than four extra icons
  with an error of its own. An empty `icon` of a `PlacedIcon` is not checked
  either and is sent as it is, and the clock answers it with an error.
- The chart, progress, background and effect fields of `Payload`: `bar_chart`,
  `line_chart`, `chart_autoscale`, `chart_color`, `progress`, `progress_color`,
  `progress_track_color`, `background_color`, `effect`, `effect_speed` and
  `overlay`. These raise an error without sending anything for:
  - more than 16 chart values, which `awtrix-linux` drops without an error, and
    chart values beyond signed 32 bits, which it wraps around;
  - a chart value, a `chart_autoscale`, a `progress` or an effect or overlay
    name of a wrong type, such as a fraction, which the clock cuts to a whole
    number, or a `str`, which it takes as 0, as true or as no name;
  - a `progress` above 100, which the clock draws as 100, and one below
    -2147483648, which wraps around;
  - an `effect_speed` outside 0.1 to 10, which the clock moves to 0.1 when it
    is 0 or below and, as its documentation says, to 10 when it is above 10,
    and one that is not a number;
  - `"palette"` as the `progress_track_color` or the `background_color`, which
    the clock refuses, and `None` for any of the fields.

  The names of effects and overlays are sent as given and left to the clock,
  which refuses an unknown name. A `line_chart` of one value draws nothing and
  is sent all the same.
- `PaletteStop`, a color at a position from 0 to 100, which a palette can take
  in place of plain colors, in `display.set_overlay()` and in `Payload`. A list
  that holds both colors and stops raises an error without sending anything. The
  position is a whole number and is not checked for its range, as the clock
  refuses a number outside 0 to 100 with an error.
- The palette fields of `Payload`: `palette`, `palette_blend`, `palette_span`
  and `palette_speed`. `palette` can be `None`, which is sent as `null` and
  removes the palette. These raise an error without sending anything for:
  - a `palette_span` below 0, which `awtrix-linux` takes as 0;
  - a `palette_speed` below 0, which left the palette still on `awtrix-linux`,
    and above 10, which is outside the range of 0 to 10 that the upstream
    documentation gives;
  - a `float` span, which the clock cuts to a whole number, and a blend, span or
    speed of another type or `None`, which it ignores without an error.

  The names of palettes and the number of colors are left to the clock. For a
  pushed app and a notification, `awtrix-linux` refused an unknown name, an
  empty list and more than 16 colors with the status 422, like the overlay does,
  which contradicts the documentation of the firmware where it says that the
  colors after the 16th are dropped.
- The drawing field of `Payload`: `draw`, the `Drawing` builder and the commands
  `DrawPixel`, `DrawPixels`, `DrawLine`, `DrawRect`, `DrawRectFill`,
  `DrawCircle`, `DrawCircleFill`, `DrawText` and `DrawBitmap`, with their base
  `DrawCommand` and the field type `DrawValue`. The commands are immutable and
  take their values by name, and the methods of `Drawing` take them by position
  and return a new drawing. `draw` can be a `Drawing` or a list or tuple of
  commands, and is read back as a tuple. These raise an error without sending
  anything for:
  - a position, size or radius beyond signed 32 bits, which `awtrix-linux` wraps
    around so that 4294967299 acts as 3, and one that is not a whole number,
    since a fraction is cut and a `bool` is no number;
  - a bitmap whose data does not fill its size, as `awtrix-linux` leaves the
    rest of the bitmap unlit if there is too little data and drops what is too
    much, both without an error, and a bitmap with a `w` or `h` below 1, which it
    does not draw;
  - bitmap data that is a `str`, a `bytearray` or anything but bytes or a list of
    colors, as a `str` could stand for a color or base64;
  - a `pixels` command without a point, which the clock refuses;
  - a color that is invalid, `None` where only `pixels` takes `null`, and the
    word `"palette"`, which the clock refused as the color of a command;
  - `None` as `draw`, which the clock refused, and a list that holds anything but
    commands.

  A size that is not positive and a radius below 0 draw nothing and are sent, as
  the clock does not misdraw them. A very large filled shape, or a line with
  very large ends, kept `awtrix-linux` busy for seconds and for the largest
  numbers longer than the probe waited, with no other request answered. That is
  not checked here, since nothing is drawn wrong. The size of the request is left
  to the clock.
- The timing fields of `Payload`: `duration_ms` and `repeat`, between `icons`
  and `bar_chart`. A negative `duration_ms` raises an error without sending
  anything, as `awtrix-linux` replaced it with the usual duration. A `repeat`
  outside 0 to 2147483647 does too, as a larger number wrapped around there and
  a negative one gave varying durations. No upper limit of `duration_ms` was
  seen up to 2**63-1, as none wrapped around.
- A `Payload` raises an error, also for a copy and an assignment and before a
  request is sent, for three combinations that `awtrix-linux` handled without
  a word:
  - `text_blink_ms` together with `text_fade_ms`, as by the upstream
    documentation, which was not observed on a clock, the fade beats the
    blinking, and this library refuses setting both;
  - a `text_color` other than `"palette"` together with a text that is a
    non-empty list of fragments, as the color was ignored;
  - a `background_color` together with a non-empty `effect`, as the effect took
    the place of the color.
- `Sound` and `SoundInput` for the sound of a request, and the alias `SoundKind`.
  A `Sound` is built with `Sound.file()`, `Sound.rtttl()`, `Sound.song()`,
  `Sound.speech()`, `Sound.track()` or `Sound.station()`, and each but the last
  takes `loop`. `Sound.station()` has no `loop`, as `awtrix-linux` refused it
  with a station. A sound is immutable, and its dump is the object that is sent.
  `SoundInput` is a `str`, a `Sound` or a list or tuple of 1 to 4 of them. These
  raise an error without sending anything for:
  - a value of a wrong type: a `track` that is not a whole number, text that is
    not a `str`, a `loop` that is not a `bool`, and `None` for a value, or for
    the `loop` of the constructor (the factories take `loop=None` as unset);
  - an empty list, a list of more than 4 entries, a list in a list, and an entry
    that is not a `str` or a `Sound`;
  - a `station` in a list, which the clock refused.

  The limits that the clock answers with an error are left to it: the name of a
  file, the length of a melody or a text that is spoken, and the numbers of a
  track and a station. A `track` of 4294967297 did not wrap around on
  `awtrix-linux`, but was refused. A `str` is sent as it is, and a `Sound` with
  `loop` and a station is not checked. `awtrix-linux` has no audio, so only the
  checks of the body were seen and no sound was heard. The platform of a clock
  decides which kinds it knows, which is not checked here. The upstream
  documentation says that a list is played from its first entry that the clock
  can play, which was not seen. `nextBar` is not offered, as the upstream
  documentation limits it to scripts. The routes that take a sound follow with
  later releases. `Notification` refuses a lone station.
- `Notification`, a `Payload` with the fields `name`, `hold`, `stack`, `wakeup`
  and `sound`.
  - The `name` raises an error if it is empty, is `active`, holds a slash or a
    line break, or is `.` or `..`. On `awtrix-linux`, a notification named
    `active` could not be dismissed by name, as that name dismissed the one that
    was shown, and an empty name was not a route. A slash, `.` and `..` could be
    addressed with percent encoding there, but they are refused to keep the path
    of a request plain. A line feed or a carriage return could not be dismissed
    in any way there: the clock answered 404 with percent encoding and kept the
    notification. A space, a name of spaces, spaces around a name (also
    ` active`), a tab, a NUL and other control characters were sent and
    dismissed by percent encoded name, so they are allowed; other line
    separators such as U+2028 were not probed. `active` was case sensitive, so
    `Active` is allowed.
  - The `sound` can be `""` or `None`, which `awtrix-linux` accepted as no
    sound. A lone `Sound.station()` raises an error, as that clock answered it
    with 422 on the route of notifications. Other sounds were accepted there
    with 200, also those that it could not play, but no sound was heard.
  - There are no `lifetime_ms` and `lifetime_expiry`. By the upstream
    documentation, which was not observed, a notification accepts and ignores
    them, so passing them is an error here.
  - `hold` and `stack` were seen to work as documented on `awtrix-linux`, a
    held notification staying until it was dismissed. `wakeup` was not tried,
    and none of the three was seen on a clock.
- `notifications.send()` and `notifications.dismiss()` on both clients.
  - `send(notification)` queues a `Notification`. It raises `ValueError`,
    without sending anything, for anything that is not a `Notification` and for
    a notification that holds nothing to show or play. A value in `text`,
    `icon`, `icons`, `bar_chart`, `line_chart`, `progress`, `draw`,
    `background_color`, `effect`, `overlay` or `sound` counts; an empty text,
    list, drawing or sound does not, and a number does, also 0. On
    `awtrix-linux`, `{}` and the empty values were accepted with 200 and showed
    a blank screen, while `progress` 0 drew its bar. A black `background_color`
    counts here although it showed nothing there. The payload is checked again
    when the request is made, so a change in place or a failed assignment is
    found. A full queue raises `InsufficientStorageError`. On `awtrix-linux`,
    the 33rd of 32 held notifications was answered with 507, and one sent
    with `stack` set to false was taken in place of the one that was shown.
  - `dismiss()` dismisses the notification that is shown, and
    `dismiss(name)` the one with that name, shown or waiting. An unknown name
    raises `NotFoundError` after one request. A name that is not text, or that
    `Notification` refuses, raises `ValueError`. The name is sent as one encoded
    path segment.
- `PushedApp`, the model of an app that is pushed to the clock. It takes all
  fields of the payload, and `lifetime_ms` and `lifetime_expiry` after them.
  - `lifetime_ms` is how long the app lasts, in milliseconds or as a
    `timedelta` of whole milliseconds. This client refuses a negative number,
    a `float`, a `str`, a `bool` and `None` with an error. 0 and a missing
    field mean no limit. There is no upper limit. On `awtrix-linux`, a negative
    number and 0 kept the app for good, a text, a bool, `null` and a list were
    ignored, and a fraction was cut (1.5 acted as 1). Nothing wrapped around up
    to 2**63-1, and 2**63 and 2**64+5 were ignored, so the app stayed.
  - `lifetime_expiry` is `"remove"` or `"mark"`, the type `LifetimeExpiry`.
    Another word, also another case, raises an error, as `awtrix-linux`
    answered it with 422. It is allowed without a lifetime. On `awtrix-linux`,
    a marked app stayed in the list and was shown with a frame of `#6E0700`.
    That was not seen on a clock.
  - A pushed app has no `name`, `hold`, `stack`, `wakeup` or `sound`, and
    passing them is an error: `awtrix-linux` answered them with 422.
- `apps.push()`, `apps.push_many()` and `apps.delete()` on both clients.
  - `push(name, app)` sends a `PushedApp` under a name, and an app of that name
    is replaced completely. `push_many(name, apps)` sends a non-empty sequence
    of `PushedApp` at once, which the clock names `name0`, `name1` and so on.
    One app still gets `name0`. Nothing is returned by either.
  - `ValueError` is raised, without sending anything, for a name that is not
    text or that `AppName` refuses, for anything but a `PushedApp`, and for an
    app that holds nothing to show: a value in `text`, `icon`, `icons`,
    `bar_chart`, `line_chart`, `progress`, `draw`, `background_color`,
    `effect` or `overlay` counts, and an app with only a duration, a repeat or
    a lifetime does not. `push_many` also refuses a text, a single app and an
    empty sequence, and names the index of an app that is refused. The apps
    are checked again when the request is made.
  - `push_many` refuses a base name when the name and the digits of the highest
    index have more than 32 characters together. `awtrix-linux` accepted such
    lists, with names of up to 34 characters, but could delete an app of a name
    beyond 32 characters only by its base name.
  - On `awtrix-linux`, pushing a shorter list to a name left the apps of the
    longer one that had no counterpart, so `push_many` is not a replacement of
    a set. A list is stored in full or not at all, and the 51st pushed app was
    answered with 507, which raises `InsufficientStorageError`.
  - `delete(name)` removes the app and the apps that a list was pushed under the
    name. A name that no app has, and the name of a built-in app, are answered
    with success and change nothing. A name that is longer than 32 characters
    or is `active`, `next`, `previous` or `order` raises `ValueError`.
- A table in the readme of the inputs that the library refuses, with the error,
  the reason and where the behaviour was seen, and `docs/payload.md`, which lists
  every field of a payload and every drawing command. Tests keep both in step
  with the code.
- `scripts/check_dist.py`, which checks the built wheel and source distribution
  against `pyproject.toml` and the readme: the metadata, the license, the marker
  of the typed package and that no test and no Dockerfile is shipped.
- Keywords, classifiers and project URLs in the metadata.
- Hardware tests in `tests/hardware`, which run only with `--hardware` and an
  address of a clock in the environment. They read by default, and change only
  what can be undone with `--hardware-writes`. They send through a transport
  that refuses a reboot, a reset, firmware updates, settings and anything that is
  not a route of the library, whatever the options. No agent or CI job runs them.
  The owner ran them by hand on a TC001 and a TC002 on 2026-12-07, and they
  passed.
- A workflow that releases the package on a tag that starts with `v`. It checks
  the tag, the version and the changelog, builds the distributions, and
  publishes them to PyPI with trusted publishing in the environment `pypi`. A
  manual run is a dry run that never publishes. The actions that upload and
  download the artifact are pinned to the commits of public tags, see
  `docs/releasing.md`.
- A configuration for Dependabot, which updates the actions and the
  dependencies weekly.
- Tests that read the workflows and the Dependabot configuration and check what
  must hold for them: pinned actions, read-only permissions, the permission to
  publish in the publish job only, and the same uv version everywhere.

### Changed

- The CI workflow cancels a run that a newer commit of a pull request replaces,
  never one on `main` or `development`. It checks the built distributions and
  installs the wheel into an environment without the project. The cache of the
  firmware build is written on a push only, not for a pull request.
- The tests marked `hardware` need the option `--hardware`. A variable alone no
  longer starts them.

### Not run

The release workflow, the changed CI workflow and the Dependabot configuration
were written without a remote and checked by tests that read the files only. The
owner reported a successful dry run of the release workflow on 2026-12-07. A real
release, with a tag, has not been made yet.

[Unreleased]: https://github.com/harrtho/awtrixng/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/harrtho/awtrixng/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/harrtho/awtrixng/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/harrtho/awtrixng/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/harrtho/awtrixng/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/harrtho/awtrixng/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/harrtho/awtrixng/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/harrtho/awtrixng/releases/tag/v0.1.0
