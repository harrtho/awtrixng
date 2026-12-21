# Platforms

AWTRIX NG runs on several platforms, which do not offer the same. A clock names
its platform in `client.device.capabilities().platform.id`: `esp32`, `esp32s3`,
`tc002` or `linux`.

This page records what has been observed. `linux` was observed in a container.
On a TC001 and a TC002, the owner reported that the hardware tests passed, on
2026-12-07, 2026-12-09 and, for six tests that only read, 2026-12-13; the
sections of the two clocks below give the details. Nothing of version 0.6.0, or of
the changes after it, was seen on a clock.

## Which platform offers what

The table lists the features of version 0.6.0 and of the changes after it that
depend on the platform or on a capability flag of the clock. The numbers in the
first column are the feature numbers of
[`feature-specification.md`](../feature-specification.md). A cell says
what the library does for that platform before it sends anything: "yes" means
that the platform is not refused, "refused" that `UnsupportedFeatureError` is
raised, and "flag" that the platform is not refused and the library asks
whether the clock reports the capability flag of the row. Whether a real clock of
a platform reports the flag is not recorded here unless the last column says so.
A platform that is not known is let through where the platform is checked.

Every row except layouts, the long durations and the audio clip is
experimental: the routes follow the upstream description and may still change.
The column "Seen" says where a row was seen: on `awtrix-linux`, "not seen" if no
clock or container answered it, and "upstream description" for what the library
relies on without having seen it. Nothing in the table was seen on a TC001 or a
TC002.

| Features | Subject | esp32 | esp32s3 | tc002 | linux | Needs | Experimental | Seen |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F35 | Audio clip, makes a noise | flag | flag | flag | flag | flag `audio.clip` | no | `awtrix-linux` answered 503, as it has no audio; the playing is the upstream description |
| Layouts | Layout in a pushed app and a notification | refused | refused | yes | yes | platform `tc002` or `linux`, a choice of this library | no | `awtrix-linux` only |
| Long durations | `duration_ms` or `lifetime_ms` above 2147483647 ms in a pushed app and a notification | refused | refused | refused | yes | platform `linux`, from the upstream firmware source | no | `awtrix-linux` took values up to 2**63-1; the refusals are from the upstream firmware source and not seen; a 32-bit `linux` host is not protected |
| F70 | Script host status | yes | yes | refused | yes | platform `esp32`, `esp32s3` or `linux` | yes | `awtrix-linux` only |
| F71 | Actions of the script host, with the pairing key | yes | yes | refused | yes | platform `esp32`, `esp32s3` or `linux` | yes | `awtrix-linux` only |
| F72 | Gamepad state | flag | flag | flag | flag | flag `gamepad` | yes | `awtrix-linux` only |
| F73, F74 | Gamepad pairing and forgetting | flag | flag | flag | flag | flags `gamepad` and `ble` | yes | not seen, as `awtrix-linux` reports no `ble` |
| F77 to F79 | MQTT trust | flag | flag | flag | flag | flag `mqttTls` | yes | `awtrix-linux` only; the upstream pages mark it for the `tc002` |
| F80 to F82 | Voice assistant | flag | flag | flag | flag | flag `voice`; F81 and F82 also `allow_web_ui_routes` | yes | not seen |
| F83 to F85 | Speech voice | refused | refused | yes | refused | platform `tc002`, no flag | yes | not seen |
| F86, F87 | Activation | flag | flag | flag | flag | flag `activation` | yes | not seen; a plain `awtrix-linux` container answered 404 |
| F88 to F93 | Script sign-in | refused | refused | flag | flag | platform `tc002` or `linux` and flag `oauth`; F90 to F93 also `allow_web_ui_routes` | yes | `awtrix-linux` only |
| F94 to F97 | API keys | refused | refused | flag | flag | platform `tc002` or `linux` and flag `secret`; F96 and F97 also `allow_web_ui_routes` | yes | `awtrix-linux` only |
| F75, F76 | Virtual gamepad of a phone, start and end | flag | flag | flag | flag | flag `gamepadRemote` | yes | `awtrix-linux` only |

The hardware transport of the tests refuses the paths of the script host, the
gamepads, the MQTT trust, the voice assistant, the speech voice, the activation,
the sign-ins, the API keys and the audio clip, and every request with a Bearer
token, which only the pairing key of F71 is.

The UDP datagrams of the virtual gamepad (F75 and F76) are no route, and the
hardware transport does not carry them. The package sends them only through
`GamepadSender` and `AsyncGamepadSender`, to the one resolved address of the host
that the sender was given, and no hardware test imports either of them.

## Library backup

`maintenance.create_backup` and `maintenance.restore_backup` use only routes that
the library has had before (see the [README](../README.md#library-backup-experimental)),
so the table above has no row for them. The library checks the platform for two
parts only: the system configuration is restored only to a clock with the platform
id of the backup, and the radio stations are skipped where the platform has none.
The rest is decided by what the clock answers. Which kind a platform gives:

| Kind | esp32 | esp32s3 | tc002 | linux | Decided by |
| --- | --- | --- | --- | --- | --- |
| `settings` | yes | yes | yes | yes | the clock |
| `system` | yes | yes | yes | yes | the platform id of the backup must be the clock's |
| `app_order` | yes | yes | yes | yes | the file `/apploop.json`, which a clock has only after an order was saved |
| `radio_stations` | refused | yes | yes | yes | platform, `UnsupportedFeatureError` is a skipped kind |
| `icons`, `melodies`, `palettes` | yes | yes | yes | yes | the clock; 404, 409 or 503 is a skipped kind |
| `icon_origins` | yes | yes | yes | yes | the clock |
| `mp3` | upstream | upstream | upstream | yes | the answer of the clock; 404, 409 or 503 is a skipped kind |
| `scripts` | upstream | upstream | upstream | yes | the answer of the clock; 409 `scriptsOnHost` or 503 is a skipped kind |

"yes" means that the library does not refuse the platform, and "upstream" that the
support for it comes from the upstream description only. Nothing in this section
was seen on a TC001 or a TC002.

Seen on `awtrix-linux` (see the release in the section below), in containers of
their own, with the probes and with `tests/integration/test_backup.py`:

- A backup of the settings, the system configuration, the order of the apps, the
  radio stations, icons, a palette, an MP3 file and a script, restored after
  changes and into a second new container, read back equal. A script was restored
  with its source, its settings, its data and its sounds. Its counter of starts
  was 3 after the install and the writes of the settings and the data, so each
  of these restarted it. Whether the upload of a sound restarts it was not seen.
- `/apploop.json` was answered with 404 until the first order or switch was saved.
  Radio stations kept their addresses, which can hold a token.
- The capabilities reported the MP3 flag (`audio.mp3`) as false, and an MP3 file was all the
  same uploaded, listed and downloaded back equal. An upload of 8 MiB was
  answered with 413. A restore therefore asks the clock and does not rely on the
  capability flag of MP3 files.
- The settings and the system configuration converted into the form that the
  clock takes back, with no difference after a write in a second container. With
  the secrets asked for, the secrets were equal there.
- A script without a successful compile was stored and readable, and its entry in
  the list of the apps had an `error`.
- A backup of the library sent to `/api/v1/restore` was refused with
  `BadRequestError` (the integration test passed), and a probe showed the
  message that it is not a backup of the clock. Nothing changed.

`Backup.to_firmware_zip` sends nothing: the file that it writes goes to
`maintenance.restore` (`POST /api/v1/restore`, F69). The clock applies that file
without a check of the platform by the library, as far as it knows the entries,
and `kinds` and `system=True` only choose what goes into the file. The upstream
description names no limit for the whole file, and `awtrix-linux` answered a body
of 9 MiB with 413. The export was checked with made-up clocks and a reader of the
tests that follows the upstream description of the format, and
`tests/integration/test_backup_firmware.py` ran against `awtrix-linux`: 8 tests
passed and 2 were skipped. The two skipped runs are the synchronous and the
asynchronous variant of the test of a clock in setup mode, which `awtrix-linux`
does not have.

Not seen on `awtrix-linux`, so only tested with a made-up clock: a script host
(409 `scriptsOnHost` or 503 for scripts), a platform that differs from the backup,
a connection lost in the middle of a restore, more stations than the clock takes,
the flags `login_changed`, `wifi_changed` and `restart_needed`, and a restore of the
system configuration through `restore_backup`. `awtrix-linux` still answered the
routes of scripts with a script host set and with scripting off.

## awtrix-linux

`awtrix-linux` is the firmware as a Linux program. It was observed on 1 December
2026 with release 1.3.0 (commit `8137cee`), without a board, on a 64-bit ARM
processor, in the container of the [integration tests](../tests/integration).
What is said here holds for a new clock in that setup.

### Checked by the integration tests

The tests check what this section says, apart from what it quotes from the
documentation of the firmware. They use these routes with both clients, to read
from the clock and to change its indicators, its display, its notifications,
its pushed apps, the settings of its built-in apps, its settings, its radio
stations, its sounds, its melodies, its MP3 files, its files, its icons and the
links of its icons to their hub, to reset its settings, and to wait for it after
a restart of its container:

| Feature | Route | Observed |
| --- | --- | --- |
| F01 | `GET /api/v1/device` | answers |
| F02 | `GET /api/v1/version` | answers |
| F03 | `GET /version` | answers with plain text; used by `device.wait_until_online()` |
| F04 | `GET /api/v1/capabilities` | answers |
| F05 | `POST /api/v1/device/reboot` | answers 200 with `{"ok":true}` and restarts the program; the hardware tests never send it |
| F06 | `POST /api/v1/device/sleep` | answers 200 with `{"ok":true}` and restarts the program instead of sleeping; answers 422 for a duration that is not an integer above 0; the hardware tests never send it |
| F07 | `POST /api/v1/device/factory-reset` | answers 200 with `{"ok":true}`, removes the files of the data folder, resets the settings and the system configuration and restarts the program; the hardware tests never send it |
| F08 | `GET /api/v1/logs` | answers 200 with `next`, the number of the newest line, and `lines`, those above `after`; empty for a new program; the hardware tests never send it |
| F09 | `GET /api/v1/display` | answers |
| F10 | `PATCH /api/v1/display` | switches the display and changes the overlay |
| F11 | `PUT /api/v1/display/moodlight` | switches the mood light on and changes it |
| F12 | `DELETE /api/v1/display/moodlight` | switches the mood light off |
| F13 | `GET /api/v1/display/screen` | answers with the picture |
| F14 | `PUT /api/v1/indicators/{id}` | changes an indicator |
| F15 | `DELETE /api/v1/indicators/{id}` | clears an indicator |
| F16 | `POST /api/v1/notifications` | queues a notification |
| F17 | `DELETE /api/v1/notifications/active` | dismisses the notification that is shown |
| F18 | `DELETE /api/v1/notifications/{name}` | dismisses a notification by name |
| F19 | `PUT /api/v1/apps/pushed/{name}` | pushes an app, or a list of apps |
| F20 | `DELETE /api/v1/apps/{name}` | deletes an app |
| F21 | `GET /api/v1/apps` | lists the apps |
| F22 | `PUT /api/v1/apps/active` | shows an app |
| F23 | `POST /api/v1/apps/next` | moves to the next app |
| F24 | `POST /api/v1/apps/previous` | moves to the previous app |
| F25 | `PUT /api/v1/apps/order` | sets the switched-off apps and the order |
| F26 | `PUT /api/v1/apps/{name}/enabled` | switches one app on or off |
| F27 | `GET /api/v1/apps/builtin/{name}/config` | answers with the settings of a built-in app |
| F28 | `PATCH /api/v1/apps/builtin/{name}/config` | changes the settings of a built-in app |
| F29 | `GET /api/v1/settings` | answers with all settings |
| F30 | `PATCH /api/v1/settings` | changes settings and answers with all settings |
| F31 | `POST /api/v1/settings/reset` | resets the settings and restarts the program |
| F32 | `GET /api/v1/audio` | answers with the audio state and the stations |
| F33 | `POST /api/v1/audio/play` | answers 503 for a sound that passes the checks, as there is no audio |
| F34 | `POST /api/v1/audio/stop` | answers 200 with nothing playing |
| F35 | `POST /api/v1/audio/clip` | answers 503 for a clip that it reads, as there is no clip playback |
| F36 | `GET /api/v1/audio/melodies` | answers with the stored melodies and the storage |
| F37 | `PUT /api/v1/audio/melodies/{name}` | stores a melody: 201 for a new one, 200 for a replaced one |
| F38 | `DELETE /api/v1/audio/melodies/{name}` | deletes a melody |
| F39 | `GET /api/v1/audio/mp3` | answers with the MP3 files, the sounds of scripts and the storage |
| F40 | `POST /api/v1/audio/mp3` | stores one uploaded file, and replaces a file of that name |
| F41 | `DELETE /api/v1/audio/mp3/{name}` | deletes an MP3 file |
| F42 | `POST /api/v1/audio/mp3/rename` | renames an MP3 file |
| F43 | `GET /api/v1/audio/stations` | answers with the list of stations |
| F44 | `PUT /api/v1/audio/stations` | replaces the whole list of stations |
| F45 | `GET /api/v1/files` | lists the files of a folder and the storage in use |
| F46 | `POST /api/v1/files` | stores one uploaded file in an asset folder, and replaces a file of that name |
| F47 | `DELETE /api/v1/files` | deletes a file |
| F48 | `GET /ICONS/*`, `/MELODIES/*`, `/PALETTES/*`, `/MP3/*`, `/SCRIPTS/*`, `/apploop.json`, `/radio.json` | answers with the stored file |
| F49 | `POST /api/v1/icons/rename` | renames an icon |
| F50 | `GET /api/v1/icons/origins` | answers with the links of the icons to their hub |
| F51 | `PUT /api/v1/icons/origins` | saves the link of an icon to its hub, and replaces a link of that icon |
| F52 | `DELETE /api/v1/icons/origins` | removes the link of an icon |
| F53 | `GET /api/v1/apps/script/{name}` | answers with the source of a script, as stored |
| F54 | `PUT /api/v1/apps/script/{name}` | installs a script, or replaces the one of that name, and answers with its error, if it has one |
| F55 | `PUT /api/v1/apps/script-update/{name}` | replaces a script only if its source is the expected one, or creates one if none of that name exists, and answers with `{"ok":true}` |
| F56 | `GET /api/v1/apps/{name}/config` | lists the settings that a script declares, with their values now, and the lines of its header that could not be read; the hardware tests never send it |
| F57 | `PATCH /api/v1/apps/{name}/config` | changes settings of a script, all or none, restarts the script and answers with its error, if it has one; the hardware tests never send it |
| F58 | `GET /api/v1/apps/{name}/data` | answers with what a script stored, as one object, which is empty for a script that stored nothing and has no settings in it; the hardware tests never send it |
| F59 | `PATCH /api/v1/apps/{name}/data` | sets the given keys of a script and removes those that are null, restarts the script and answers with its error, if it has one; the hardware tests never send it |
| F60 | `GET /api/v1/apps/script/{name}/sounds` | lists the sounds in the folder of a script, with the size and the SHA-256 of each and the storage in use; the hardware tests never send it |
| F61 | `POST /api/v1/apps/script/{name}/sounds` | stores one uploaded sound in the folder of a script, and replaces a sound of that name |
| F62 | `DELETE /api/v1/apps/script/{name}/sounds/{sound}` | deletes one sound of a script, which need not be installed |
| F63 | `DELETE /api/v1/apps/script/{name}/sounds` | deletes all sounds of a script and the folder of them, and answers with success if there are none |
| F64 | `GET /api/v1/scripts/shared` | lists the values that scripts share, by owner and key, with their type and age; the hardware tests never send it |
| F65 | `GET /api/v1/system` | reads the configuration of the system, with the passwords only for the query `secrets=1`; the hardware tests never send it |
| F66 | `PUT /api/v1/system` | changes the configuration of the system, only the keys that are sent, and answers with the new configuration without the passwords; the hardware tests never send it |
| F67 | `GET /api/v1/system/wifi-scan` | scans for Wi-Fi networks; per upstream, not seen on awtrix-linux, it answers that it is scanning until it has the list, which it delivers once; the hardware tests never send it |
| F68 | `POST /update` | uploads a firmware image, which the clock installs before it restarts; the install was not seen, and awtrix-linux answered 501 to every upload of a size that it takes; the hardware tests never send it |
| F69 | `POST /api/v1/restore` | restores a backup ZIP file, entry by entry, and answers with the counts of what was applied and with warnings; the hardware tests never send it |
| F70 | `GET /api/v1/scripthost` | reads the status of the script host that the clock is paired with: the mode, the address, the state of the link and the offers, and the pairing key for the query `secrets=1`; experimental; the hardware tests never send it |
| F71 | `POST /api/v1/scripthost/act` | acts for the scripts of the script host with a JSON body of `act` and its fields, and answers `{"ok":true}`; takes only the pairing key as `Authorization: Bearer`; experimental; the hardware tests never send it |
| F72 | `GET /api/v1/gamepad` | reads the state of the two slots for Bluetooth controllers and of the phones that play through the clock; experimental; needs the flag `gamepad`; the hardware tests never send it |
| F73 | `POST /api/v1/gamepad/pair` | starts the search for a Bluetooth controller and answers with its slot; experimental; needs the flags `gamepad` and `ble`, which awtrix-linux does not report without Bluetooth; the hardware tests never send it |
| F74 | `DELETE /api/v1/gamepad/{id}` | forgets the controller in the slot 1 or 2, also an empty one, by the upstream description; experimental; needs the flags `gamepad` and `ble`, which awtrix-linux does not report without Bluetooth; the hardware tests never send it |
| F75 | `POST /api/v1/gamepad/remote` | opens a session for a phone that plays through the clock, with an optional body of `name` (up to 32 characters) and `player` (1 or 2), and answers with the UDP port, a token, the player and the session; experimental; needs the flag `gamepadRemote`; seen on awtrix-linux only; the hardware tests never send it |
| F76 | `DELETE /api/v1/gamepad/remote/{session}` | ends the session of a phone, and answers 404 for a session that is unknown or ended; experimental; needs the flag `gamepadRemote`; seen on awtrix-linux only; the hardware tests never send it |
| F77 | `GET /api/v1/mqtt/tls` | reads which authorities the clock trusts for its MQTT broker (`public`, `uploaded` or `unusable`) and the fingerprint of a refused broker, if there is one; experimental; needs the flag `mqttTls`; seen on awtrix-linux only, so that the TC002 is the upstream description; the hardware tests never send it |
| F78 | `PUT /api/v1/mqtt/tls/ca` | makes the certificates of the body `{"certificate": "<PEM>"}` the only authorities that the clock trusts for its MQTT broker, in place of the public ones and of a pinned fingerprint, and answers with the new state; experimental; needs the flag `mqttTls`; the clock never returns what was uploaded; seen on awtrix-linux only, so that the TC002 is the upstream description; the hardware tests never send it |
| F79 | `DELETE /api/v1/mqtt/tls/ca` | deletes the uploaded CA, also one that cannot be read, so that the clock trusts the public authorities again, and answers with the new state; experimental; needs the flag `mqttTls`; seen on awtrix-linux only, so that the TC002 is the upstream description; the hardware tests never send it |
| F80 | `GET /api/v1/voice` | reads the settings of the voice assistant and whether it is ready; experimental; needs the flag `voice`, which a plain awtrix-linux container does not report and which answers 404 there; by the upstream description the route is not part of the routes that act like the web UI; not seen on a TC002, so that all of it is the upstream description; the hardware tests never send it |
| F81 | `POST /api/v1/voice` | changes the settings of the voice assistant, with a body of at most 8192 bytes that holds only the fields that are set, and answers `{"ok": true}`; experimental; needs the flag `voice`, and the marker header `X-Awtrix-Voice` and an `Origin` header, which the client sends only with `allow_web_ui_routes=True`; a plain awtrix-linux container did not report the flag, and answered a request that was built by hand with 404; not seen on a TC002, so that all of it is the upstream description; the hardware tests never send it |
| F82 | `POST /api/v1/voice/start` | starts the voice assistant as if the knob were held, by the upstream description: Home Assistant Voice, or the app that the setting `assistant` names; answers `{"ok": true}`, or 409 `voiceUnavailable` if nothing started; experimental; needs the flag `voice`, and the marker header `X-Awtrix-Voice` and an `Origin` header, which the client sends only with `allow_web_ui_routes=True`; a plain awtrix-linux container did not report the flag, and answered a request that was built by hand with 404; not seen on a TC002, so that all of it is the upstream description; the hardware tests never send it |
| F83 | `GET /api/v1/speech/voice` | reads the voice pack that the clock speaks with: its name (`null` if there is none), language, version, size, whether it was uploaded and the largest pack that the clock takes; experimental; the platform must be `tc002`, and no flag is named, as the clock reports none; by the upstream description the route exists only on a clock with a speaker and answers 404 without one; a plain awtrix-linux container answered 404 with the code `notFound`; not seen on a TC002, so that all of it is the upstream description; the hardware tests never send it |
| F84 | `POST /api/v1/speech/voice` | uploads a voice pack as a multipart file in the field `voice`, which the library calls `voice.atts`, and answers with the voice that is in use; by the upstream description the clock also takes a raw body, takes the first part with a file name that is not empty, takes a pack of 1 to 2000000 bytes and a request of at most 2 MiB, answers 400 `validationFailed` with a message for a pack that cannot be read, 413 or 507, and the new voice speaks from the next speech on; experimental; the platform must be `tc002`, and no flag is named; a plain awtrix-linux container answered 404 with the code `notFound` to a multipart request with this field; not seen on a TC002, so that all of it is the upstream description; the hardware tests never send it |
| F85 | `DELETE /api/v1/speech/voice` | removes the uploaded voice pack and loads the built-in one, by the upstream description, and answers with the voice that is in use; it also answers 200 when nothing was uploaded, so that it can be repeated; 500 if the file cannot be removed; experimental; the platform must be `tc002`, and no flag is named; a plain awtrix-linux container answered 404 with the code `notFound`; not seen on a TC002, so that all of it is the upstream description; the hardware tests never send it |
| F86 | `GET /api/v1/activation` | reads the answer to the activation question: `{"consent": true}`, `{"consent": false}` or `{"consent": null}` while it is unanswered; experimental; needs the flag `activation`, and no platform is named; by the upstream description the route exists only on a clock that reports the flag and answers 404 elsewhere; a plain awtrix-linux container reported no flag and answered a request to the route with 404 and the code `notFound`; not seen on a TC002, so that all of it is the upstream description; the hardware tests never send it |
| F87 | `PUT /api/v1/activation` | answers the activation question with the body `{"consent": true}` or `{"consent": false}` and returns the stored answer; experimental; needs the flag `activation`, and no platform is named; by the upstream description `true` makes the clock report one code to the AWTRIX Hub as soon as it is online, and a report that was sent cannot be taken back, `false` sends nothing and stops a report that was not sent yet, a factory reset deletes the answer, any other method than `GET` and `PUT` is answered with 405 `methodNotAllowed`, which the library never sends, 422 `validationFailed` for a body without a boolean and 507 `insufficientStorage` `not saved`; no confirmation is asked for; a plain awtrix-linux container reported no flag and answered a PUT with `{"consent": false}` with 404 and the code `notFound`; `true` was never sent to any clock or container; not seen on a TC002, so that all of it is the upstream description; the hardware tests never send it |
| F88 | `GET /api/v1/oauth` | lists the sign-ins of the scripts that declare an `@oauth` line: `{"redirectUri": ..., "apps": [...]}` with one entry for each such script, with `name`, `provider`, `scope`, `pkce`, `clientId`, `clientSecretSet` and `state`, and `error` and `invalid` only while they are set; a line that cannot be used is listed with `invalid`; experimental; needs the platform `tc002` or `linux` and the flag `oauth`, as a paired ESP32 or ESP32-S3 clock reports the flag for the modules of its script host without the route; the flag was true on awtrix-linux with scripting on and absent with scripting off, when the route answered 404 with the message `unknown route`; the answer carried `Cache-Control: no-store`, never a secret or a token, and the scripts came in an order of the clock's own; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F89 | `GET /api/v1/oauth/{name}` | reads the sign-in of one script, with the keys of an entry of F88; experimental; needs the platform `tc002` or `linux` and the flag `oauth`; on awtrix-linux a script without an `@oauth` line, a name that no script has and a name with a dot were all answered with 404, the code `notFound` and the message `no @oauth line`, a path with a further segment other than `start` and `code`, and the name `a%2Fb`, with 404 and the message `unknown route`, and a line that could not be used with 200 and `invalid`, with `provider` and `scope` empty; the library accepts only the names of an app, so that a name with a dot or a slash is refused before it is sent; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F90 | `POST /api/v1/oauth/{name}` | saves the client ID and the client secret of a script: the body holds `clientId`, `clientSecret` and `clearSecret`, each one optional; by the upstream description an omitted field keeps its value, an empty secret keeps the saved secret, `clearSecret: true` removes it after a secret that was set, a client ID that differs from the saved one drops the tokens and the last error, and the strings are limited to 4096 UTF-8 bytes and the body to 8192 bytes; answers `{"ok": true}`; experimental; needs the platform `tc002` or `linux` and the flag `oauth`; acts like the web UI, so that the request has the header `X-Awtrix-OAuth: 1` and an `Origin` header that names the clock, and the library sends them only with `allow_web_ui_routes=True`; on awtrix-linux a plain container answered every valid change with 422, the code `validationFailed` and the message `storage failed`, and a container whose data folder lay below a folder that the program could write to answered 200, with `{}` and an empty body changing nothing, a client ID of 256 characters taken and one of 257, an empty one, one with a non-ASCII character or with a tab refused with `invalid client id` (a space was taken), a secret of 513 characters or with a non-ASCII character refused with `invalid client secret` and one of 512 taken, a value that is no string or `clearSecret` that is no boolean refused with `invalid field`, also a string of 5000 characters, an unknown key and `clearSecret: false` taken, a secret together with `clearSecret: true` removing the secret, the same client ID leaving an error that was set and a new one dropping it, and a body that is no object or above 8192 bytes answered with 400, the code `invalidJson` and the message `invalid JSON`; a script without a line was answered with 404 and the message `no @oauth line`, one with a line that could not be used with 422 and the same message, and without the header or the `Origin` header with 403 and the code `forbiddenOrigin`; the library refuses a string above 4096 bytes and an empty secret, so that the 422 of the tighter rules of the clock, 256 and 512 printable ASCII characters, is the answer for the rest; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F91 | `POST /api/v1/oauth/{name}/start` | starts the sign-in of a script with `{}` or without a body and answers `{"url": ...}`, the address of the page of the provider, with `response_type=code`, `client_id`, `redirect_uri`, `scope`, `state` and, for a script with `pkce`, `code_challenge` and `code_challenge_method=S256`; by the upstream description the state is the base64url text of an object with the `Origin` that was sent, the name of the script and a random value, a sign-in that is pending lasts 10 minutes, a second start replaces it, and the address must be https; experimental; needs the platform `tc002` or `linux` and the flag `oauth`; acts like the web UI, so that the request has the header `X-Awtrix-OAuth: 1` and an `Origin` header that names the clock, and the library sends them only with `allow_web_ui_routes=True`; the library accepts only an https address with a host, with a valid port if one is named, and without user information, whitespace or control characters, and never puts it into an error, `repr` or a log record; on awtrix-linux, with a host that ends in `.invalid` in the line and a client ID that was made up, the answer was 200, the state decoded to the `Origin` that was sent, the name and a random value, every call gave a new state and made the earlier one unknown, a script without `pkce` and without a saved secret was answered with 422, the code `validationFailed` and the message `client secret missing`, one without a saved client ID with `client id missing`, a script without a line with 404 and the message `no @oauth line`, one with a line that could not be used with 422 and the same message, a body that is no object with 400 and the code `invalidJson`, a body with an unknown key was taken, and without the header or the `Origin` header the answer was 403 with the code `forbiddenOrigin`; `GET` was answered with 405 and the message `allowed: POST`, and a trailing slash with 404; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F92 | `POST /api/v1/oauth/{name}/code` | hands the code and the state that the provider returned to the clock, with the body `{"code": ..., "state": ...}`; by the upstream description the state is checked first and answers 422 `sign-in expired or unknown` unless it is the pending one, the code must be 1 to 2048 printable ASCII characters, 202 and `{"ok": true}` answer, the clock then sends the code to the token address of the script in the background, which is the one route that makes it send a request of its own, and the state of the sign-in goes from `pending` to `signedIn` or `error`; experimental; needs the platform `tc002` or `linux` and the flag `oauth`; acts like the web UI, so that the request has the header `X-Awtrix-OAuth: 1` and an `Origin` header that names the clock, and the library sends them only with `allow_web_ui_routes=True`; only 202 is a success for the library, and nothing waits for the exchange; on awtrix-linux, with hosts that end in `.invalid` and a code that was made up, a state that was not the pending one, one that a later start had replaced, one after a sign-out and one that had been used were answered with 422 and `sign-in expired or unknown`, an empty code, one with a tab and one of 2049 characters with 422 and `invalid code` once the state was the pending one, a body without the code or the state or with values that were no texts with 422 and `code and state required`, a script without a line with 404 and the message `no @oauth line`, and without the header or the `Origin` header with 403 and the code `forbiddenOrigin`; the pending state with a made up code was answered with 202 and `{"ok": true}`, and the next read showed the state `error` with the reason `no connection`, as the container was started with the address of the provider pointing to its own loopback address, which refused the connection; a real code and a real provider were never used; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F93 | `DELETE /api/v1/oauth/{name}` | signs a script out: by the upstream description it clears the tokens and a sign-in that is pending and keeps the client ID and the client secret; answers `{"ok": true}`; experimental; needs the platform `tc002` or `linux` and the flag `oauth`; acts like the web UI, so that the request has the header `X-Awtrix-OAuth: 1` and an `Origin` header that names the clock, and the library sends them only with `allow_web_ui_routes=True`; on awtrix-linux the answer was 200 and `{"ok": true}` also when nothing was signed in and for a line that could not be used, the client ID and the flag of a saved secret were still there afterwards, and a sign-in that was started could no longer be finished; without the header or without the `Origin` header the answer was 403 with the code `forbiddenOrigin`, a name without a line was answered with 404 and the message `no @oauth line` before that, and `PUT` and `PATCH` with 405 and the message `allowed: GET, POST, DELETE`; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F94 | `GET /api/v1/secrets` | lists the names of the scripts that declare an `@secret` line: `{"apps": [...]}`, which holds a script whose lines cannot be used as well; no key and no value is part of it; experimental; needs the platform `tc002` or `linux` and the flag `secret`, as a paired ESP32 or ESP32-S3 clock reports the flag for the modules of its script host without the route; the flag was true on awtrix-linux with scripting on and absent with scripting off, when the route answered 404 with the message `unknown route`; the answer carried `Cache-Control: no-store`, and the names came in an order of the clock's own, not sorted; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F95 | `GET /api/v1/secrets/{name}` | reads the API keys of one script: `{"keys": [...]}` with `key`, `label`, `help`, `set` and `hosts` for each key, in the order of the lines, or `{"invalid": "@secret: ..."}` without `keys` while the lines cannot be used; no value is ever part of it; experimental; needs the platform `tc002` or `linux` and the flag `secret`; on awtrix-linux `label` and `help` were empty where the line gave none, `hosts` were sorted and without a repeated host, a host with an underscore was not refused, a line without hosts, with a bad key, with five lines, with a key that was declared twice, with an unknown attribute, with a label of 200 characters and with a quote that was not closed were answered with 200 and `invalid` with the reason, a script without an `@secret` line, a name that no script has, a name with a dot and a name of 33 characters with 404, the code `notFound` and the message `no @secret line`, and a path with a further segment with 404 and `unknown route`; the library accepts only the names of an app, so that a name with a dot or a slash is refused before it is sent; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F96 | `PUT /api/v1/secrets/{name}` | saves the values of API keys of a script with a JSON object from the names of keys to texts, in which `""` erases a key and a key that is not named keeps its value; by the upstream description the clock checks every key before it saves any, takes a body of at most 16384 bytes, a value of at most 512 UTF-8 bytes without a control character, and a key that the script declares, and a changed `hosts=` or a mistake in any `@secret` line of the script erases the keys; experimental; needs the platform `tc002` or `linux` and the flag `secret`; it acts like the web UI, so the request needs the header `X-Awtrix-Secret: 1` and an `Origin` header that names the clock, and the library sends them only with `allow_web_ui_routes=True`; no confirmation is asked for; on awtrix-linux a plain container answered every save with 422 `validationFailed` and the message `storage failed` and saved nothing, which by the upstream source is because the private store lies beside the data folder, while a container whose data folder lay below a folder that the program could write to answered 200 and `{"ok": true}`, the next read showed `set` as true and no route, no source and no log returned the value; a request with a valid and an unknown key (`unknown key`), with a valid key and a number (`values must be strings`) and with a valid key and a tab (`invalid value`) were all answered with 422 and changed nothing; `{}` was answered with 200, a value of 512 bytes and one of 256 two-byte characters were taken, 513 bytes and 257 such characters were answered with `value too long`, a tab, a line break, U+001F and U+007F with `invalid value`, a number, `null`, `true` and a list with `values must be strings`, an empty body, an array, a string, `null`, text that is no JSON and a body of 17027 characters with 400, the code `invalidJson` and `invalid JSON`, a script whose lines could not be used with 422 and the reason of the line, and a missing header, a value other than `1` and a missing `Origin` header with 403 and the code `forbiddenOrigin`, after the 404 of a script without a line; a reinstall of a script with a changed `hosts=`, with a renamed key or with a line that was not valid left the key without a value, a new label or help kept it, and the value was there after a restart of the program; the library refuses an empty mapping, the keys, the values and the body that the clock refuses, so that those answers are not reached; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |
| F97 | `DELETE /api/v1/secrets/{name}/{key}` | erases the value of one API key of a script, and answers `{"ok": true}` also when the key has no value, so that it can be repeated; by the upstream description it is the same as saving the empty value for the key; experimental; needs the platform `tc002` or `linux` and the flag `secret`; it acts like the web UI, so the request needs the header `X-Awtrix-Secret: 1` and an `Origin` header that names the clock, and the library sends them only with `allow_web_ui_routes=True`; no confirmation is asked for, and an erased key has to be typed in again; on awtrix-linux a key with a value was erased and the next read showed `set` as false, a repeat was answered with 200, a key that the script does not declare, one of 25 characters, one with a leading digit and one with a dot with 422 `validationFailed` and the message `unknown key`, a script whose lines could not be used with 422 and the reason of the line, an encoded slash in the key, a slash after the key and a further segment with 404 and `unknown route`, a path without the key with 405 and `allowed: GET, PUT`, a script without an `@secret` line and a name that no script has with 404 and `no @secret line`, which came before the check of the headers, and a missing header, a value other than `1` and a missing `Origin` header with 403 and the code `forbiddenOrigin`; the library accepts only keys of the form of the upstream description, so that those answers are not reached; the upstream pages mark the route for the TC002 only, which was not asked; the hardware tests never send it |

- Round trip of a script, checked by
  `tests/integration/test_scripts_round_trip.py`. A script with two settings
  that stores a value was installed, and its source, its settings and its data
  were read. A setting and a value were changed and read back, the source was
  replaced with the expected source that had been read, and a stale expected
  source was answered with 409 and the code `scriptChanged` and changed nothing.
  Sounds were stored from bytes and from a path, listed with their size and
  SHA-256, and deleted one and all together. `scripts.remove` then left no app,
  no file in `/SCRIPTS` and no sound of the test, and the storage in use was
  that of the start, within the tolerance of 8 bytes that the test allows (a
  tolerance, not a measurement), as the settings file of the clock can change by
  a byte or two. Nothing was played: the groups of the audio state that were
  present were not playing before or after. The rows F53 to F64 above are the
  routes that this test uses, and F20 deletes the app.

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
display was not looked at. The mood light has a section of its own below.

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

#### Mood light

The values below were read from the state of the clock and, for the brightness
setting, from its settings. The picture on the display was not looked at. What
the library does not send, such as a number beyond its range, was sent in
requests that it does not build.

- While the light was on, `moodlight` held the color and the brightness that had
  been sent, and no other value.
- Brightnesses of 0 and 255 were stored. The light stayed on with 0.
- A color sent as `#RRGGBB` read as sent. `A05010`, `a05010` and `2468AC` read
  as the colors that these digits name, and `abc` and `#abc` as `#AABBCC`.
- HSV colors with the hues 120, -120 and 480 and full saturation and value read
  as green, blue and green.
- Black, as `#000000` or as an HSV color with the value 0, was stored, and the
  light was on.
- A request with only a brightness kept the color, also one that had come from a
  color temperature, and one with only a color or only `kelvin` kept the
  brightness. After `DELETE`, a request with one of the three took the others
  from before.
- `kelvin` changed the color: at 1000 it had more red than green and more green
  than blue, and at 40000 it was the other way round. A color that was sent later
  replaced it.
- A `kelvin` of 999 led to the color of 1000, and one of 40001 to that of 40000.
- A `brightness` of 256 read as 0, and one of 266 as 10. The documentation of the
  firmware does not agree with itself here: one page says that a number above 255
  wraps around, another that a bad one is brought into the range.
- With a color and `kelvin` in one request, the light had the color of `kelvin`.
- The colors `"teal"`, `"#2468ACFF"`, a list of two numbers, `null` and `""` led
  to the status 422 and the code `validationFailed`, with the field `color`. Such
  a request changed nothing, whether the light was on or off. The remembered
  color and brightness stayed too, although a brightness came with the request.
- `{}` as the body led to the status 422 and the code `validationFailed`,
  without a field. It changed nothing either, the remembered values included,
  whether the light was on or off.
- A body whose only key the route does not know left a light that was on as it
  was, and switched one that was off on with the remembered color and brightness.
- `DELETE` switched the light off, and succeeded a second time.
- While the display was switched off, the light could be set and cleared, and
  `power` stayed false. A light that was set then was reported after the display
  had been switched on. Switching the display off and on kept the light.
- Switching the light on and off changed neither the overlay nor its settings.
  The overlay could be changed and removed while the light was on, which left the
  light as it was.
- While the light was on, `brightness` of the display state and of the device
  state was that of the light, also while the display was off. The brightness
  setting stayed what it was. After `DELETE`, both read what they had read
  before.

#### HSV hues

Colors of different hues were set, with full saturation and value, for an
indicator and as an overlay palette, and read from the state of the clock.

- The hues -2147483648, -2147483647, -16777217, -30, 720, 16777217, 2147483646
  and 2147483647 each read as the same color as their angle from 0 to 359, which
  is the remainder of a division by 360 that is never negative.
- The hue 2147483648 read as the color of -2147483648, and -2147483649 as that of
  2147483647. Neither is the color of its own angle. The documentation of the
  firmware says that a hue wraps around and names no limit for that.

#### Screen

`display.screen()` was used with both clients. The tests below wait for a change
until a deadline passes, as it shows after a moment, and they never compare two
whole pictures, as the picture is whatever the clock draws.

- The container's display was 52 by 16 pixels, which `capabilities.display`
  reported as well, and which cannot be configured. The answer held `width`,
  `height` and `pixels` and no other key. `pixels` had 832 entries.
- Every value was an int from 0 to 16777215, in more than 50 captures with an
  idle clock, an overlay, indicators, a notification, the mood light and the
  display off. The count was always the width times the height.
- The pixel in column `x` of row `y` was at the index `y * width + x`, with the
  top row first. This was found with the indicators, which are at the right-hand
  border: the first in the top two rows, the second in rows 7 and 8, the third in
  the bottom two rows. An indicator that was set to `#00FF00` showed as 0x00FF00
  at three, two and three pixels, which a test looks for.
- Black was 0.
- While the mood light was on, every pixel had its color, at the brightness 255,
  120, 70 and 0 alike, so the numbers do not depend on the brightness. The state
  reported the brightness that had been set. An overlay, an indicator that was on
  and a notification that was held did not change the picture, whether they came
  before the light or after it.
- With the display switched off, the picture was still answered. It was the old
  picture for a few reads, fainter each time, and all black after about
  0.4 seconds, which a test waits for. It stayed black while the mood light was
  set or changed, and the light came back within about 0.7 seconds after the
  display had been switched on.
- 300 reads at once, 32 at a time, all got the status 200. A busy answer (503)
  was not seen, nor was 507. Neither can be provoked in this setup.
- The answer was 2.5 kB, with a `Content-Length` and no chunks, and took about 25
  ms. A `POST` led to 405.

What follows was seen by hand, and no test checks it:

- While the mood light was on, `GET /api/v1/display/screen` gave its color for
  every pixel, also with an overlay set, with indicators that the state showed as
  on and with a notification, whether that came before the light or during it.
  The overlay and the indicators were in the picture again after the light had
  been switched off. So was a notification, but only if its duration had not
  ended by then, as it ran on under the light: one of 3 s that was posted during
  the light was gone when the light was cleared 8 s later. A held notification
  was still shown after such a wait.

#### Layouts

A `layout` was pushed as an app (F19) and sent as a notification (F16) with both
clients. The tests read the screen and count the pixels of a color, and they
never compare two whole pictures. Nothing here was seen on a TC001 or a TC002.

- The capabilities held `layout` as true, which concerns scripts, and `layouts`
  with the `version` 1 and the limits `regions` 16, `scrollers` 8, `assets` 4,
  `chartPoints` 128, `textBytes` 8192, `preparedBytes` 262144, `scriptHandles` 8
  and `scriptHandlesPerScript` 4.
- A text, a list of fragments, an icon by its ID, a line chart, a bar chart, a
  progress bar, a drawing and a layout of several regions were taken and drawn,
  each in the color that it was given. The icon kept the color of its image. A
  notification with a layout was shown and ended after its `durationMs`.
- A push with another order of the regions left the app in its place in the
  list. A push without a layout replaced the layout, and a push with a layout
  replaced an app that had none.
- A layout that the clock refused was answered with 422, the code
  `validationFailed` and a `field` that named the place, as `layout.regions.a.box`
  with "outside the display", `layout.regions.a.font` with "unknown font",
  `layout.regions.a.icon` with "unknown or too large" and
  `layout.regions.a.palette` with "unknown palette". The app that was there before
  stayed, and so did its picture.
- Layouts that were pushed under many names filled a memory of 262144 bytes: 26
  apps that each held 8000 bytes of text were taken, nine with 16 charts of 128
  values, and six with 16 drawings of 40 commands. The next push was answered with
  422, the field `layout` and the message "layout memory full", also for an app
  that was replaced by one of the same size. An app without a layout was still
  taken then.
- With a display of 32 by 8 pixels, set by the arguments of the program, the
  capabilities held no `layout` and no `layouts`, and a push with a layout was
  answered with 422, the field `layout` and the message "unknown field".

What follows was seen by hand, and no test checks it:

- With `enlargeApps` on, `rect(0, 0, 4, 4)` in the drawing of a pushed app without
  a layout covered a square of 8 by 8 pixels, and the same rectangle in the
  region of a layout covered 4 by 4 pixels. With `enlargeApps` off, both covered
  4 by 4 pixels.
- The clock answered 422 with a `field` for an unknown key, a repeated key, a
  region with none or two of the contents, an empty list of fragments, an empty
  drawing, an empty list of chart values, text options on another content, `font`
  on a chart, an icon or a progress bar, a palette on an icon or a drawing, a
  setting of a palette without a palette, `effectSpeed` without an effect, a
  `backgroundColor` with an effect, a chart with only one of `min` and `max` or
  with `min` not below `max`, 17 regions, 129 chart values, 8193 bytes of text, an
  `id` of 65 bytes, two regions of one `id`, a box that is not four whole numbers
  in range or that lies outside the display, a `version` other than 1, a layout
  that is no object, and any field but `durationMs`, `repeat` and the lifetimes
  next to the layout. The `durationMs`, the `repeat`, `lifetimeMs`,
  `lifetimeExpiry` and, for a notification, `name`, `hold`, `stack` and `wakeup`
  were taken beside a layout, and a notification took `lifetimeMs` too.
- An empty `text` was taken as the content of a region, and `scroll` as `null`.
  `color` and `textColor` in one region were answered with 422.
- The screen was the same with `align` and `valign` set to every value and
  without them for a chart, a progress bar and a drawing, also one that held a
  `text` command, and for text and an icon they moved the picture. A `color` on an
  icon changed nothing for five icons of 4 by 4, 8 by 8 and 16 by 16 pixels, and it
  changed the pixels of a text, a chart, a progress bar and the commands of a
  drawing without a color. With `textBlinkMs` and `textFadeMs` together, the
  brightness changed smoothly, as with the fade alone, and had none of the steps
  of the blinking. By the upstream description the fade wins.
- A failed push kept the picture. After a push in another order of the regions, the
  picture of a scrolling text was not back at its start, as it was after a push
  with another text.

By the upstream description, which was not observed: layouts are marked for the
`tc002` only, and a layout does not use the enlarged grid. Whether an ESP32 takes
layouts was not tried. What the memory,
the fonts and the images of a layout do on a TC002 is not known. Nothing here was
seen on a TC002.

#### Sounds

Sounds were sent to `POST /api/v1/audio/play`. The container has no audio output,
and every audio flag of its capabilities is false, so nothing was played or
heard. Only the checks of the body could be seen: a body that passed them was
answered with 503, and a body that did not with 422.

- A string, a file, an RTTTL melody, a song, a speech, a track and a station
  each passed the checks. So did a list of one, two and four entries, and an
  entry with `loop` set to `true` or `false`. A name with `Script/` in front
  passed too.
- `[]`, a list of five, a list that held a list, a number as an entry, a number
  or `null` as the sound and an object with two sources led to 422, and so did
  `nextBar` alone. The field was `[0]` for the entry that was at fault, and
  `[0].station` or `[1].station` for a station in a list, even as the first
  entry.
- A `track` that was `true` or 0 led to 422 with the field `track`, and a
  `station` that was `true` with the field `station`. So did a `track` of 3000
  and a `station` of -1, with one of these two fields. A `file` or an `rtttl`
  that was a number led to 422 with the fields `file` and `rtttl`.
- `loop` as `1` led to 422 with the field `loop`, and so did `loop` together with
  a station.
- A `track` of 4294967297 was refused as well, so a number of 32 bits did not
  wrap around.
- `""`, a name with a space in it, one of 33 characters, a `speech` of 513 bytes
  or an empty one, an `rtttl` of 513 characters, an empty `station` and a list
  with an empty name in it led to 422.

What follows was seen by hand, and no test checks it:

- A body that passed the checks was answered with the message `no sound output`,
  `no melody output` or one like it. `GET /api/v1/audio` did not change. The
  platform keys were all known, and none was answered as unknown. An address that
  starts with `http://` passed too.
- A string was taken as the name of a file. A name with a newline in it led to
  422 with the field `file`, as did `""`, a name with a space and one of 33
  characters.
- `{}`, a list of five, `null`, a number or `true` led to 422. An empty entry led
  to 422 with `[1].file`. An unknown key and `RTTTL` in capitals led to 422.
- `track` took 1 to 2999. 0, 3000, -1, 3.7, `"3"` and `true` led to 422 with the
  field `track`, and so did 4294967297.
- `station` took a name and 0. -1, 1.5, `true` and `""` led to 422 with the field
  `station`. In a list it led to 422 with the message `not here`. On the route of
  notifications, `sound` as a `station` led to 422 with `sound.station` as well.
- `loop` took `true` and `false`. `"true"` and `null` led to 422 with the field
  `loop`, and a `loop` together with a station was answered with the message
  `not with station`.
- An `rtttl` of 512 characters passed the length, and one of 513 led to 422 with
  the message `at most 512 characters`, also for 300 letters of two bytes each,
  so characters are counted and not bytes. A `speech` of 512 bytes passed, and
  one of 513 bytes, one of 300 letters of two bytes and an empty one led to 422
  with the message `must be 1..512 bytes`.
- On the route of notifications, `null` and `""` as the sound were accepted.
- The body was checked before the hardware: a body with a mistake was answered
  with 422 even though no sound could be played.

Not observed: whether any sound could be heard, what `loop` does, which entry of
a list was played, and what a clock with audio does with a name that has no file.
The upstream documentation says that a notification is then still shown, and that
the first entry that a clock can play is played. The kinds of sound that a TC001
or a TC002 knows were not seen.

#### Request size

The tests send bodies to `POST /api/v1/audio/play`, with spaces after the JSON
to make a body as large as they need. Bodies of 8193 bytes, of 2 MiB, of 2 MiB and
one byte and of 3 MiB were taken, and as with a small body, the answer was 503,
as there is no audio output. A body of 16 MiB was answered with 413
(`PayloadTooLargeError`), which the client raised from the answer of the program.

By hand, on 4 December 2026 with the same release, one request at a time to a
container of its own, the same route and the same padding:

- Bodies of 8191, 8192, 8193, 9000, 65536, 65537, 1 MiB, 2 MiB less one byte,
  2 MiB, 2 MiB and one byte, and 3000000 bytes were all taken, with the answer
  503 as above. Neither the limit of 8192 bytes nor the one of 2 MiB that the
  documentation gives was seen.
- A body of 8 MiB (8388608 bytes) was taken, and one of 16 MiB was answered with
  413, `payloadTooLarge` and the message `body exceeds 8388608 bytes`. The size
  between these two was not tried, so it is not known whether 8388609 bytes is
  refused.
- A body of 2 MiB and one byte sent in chunks, without a `Content-Length`, was
  taken too, and so was a body of 9000 bytes in chunks.
- Text with `é`, `€` and an emoji, with more than 2 MiB in bytes and fewer in
  characters, was answered with 422 for its length, not 413, so it was not
  refused for its size. A body that was not JSON was answered with 400 for 100,
  9000 and 2 MiB and one byte alike, so the size was not looked at first. The
  connection was kept afterwards.

So `awtrix-linux` takes more than the documentation gives for any clock. The
client sends a JSON or raw body of more than 2 MiB to the platform `linux`, and
the program answers 413 itself for what it does not take. The cap of 2 MiB stays
for every other platform: only awtrix-linux was probed, so it is kept for
`tc002` and for a platform that is not known, and for a body whose platform
cannot be read. It was not observed on a clock. A request with a limit of its
own, such as the clip of `audio.play_clip` and the origin of `icons.set_origin`,
keeps it for every clock, and so does one without a limit. An MP3 upload
(`audio.mp3.upload`) has no limit of its own in the library, and so has a file
upload (`files.upload`): awtrix-linux took a file of 4 MiB and one of 7 MiB, and
refused files of 8 MiB and 16 MiB with 413.

The client checks the size of a JSON body as the documentation of the firmware
says it is limited: up to 8192 bytes are always sent, a body above 8192 bytes is
refused on `esp32` and `esp32s3`, and one above 2 MiB on every platform except
`linux`. Its platform is read once with `GET /api/v1/capabilities`, which is
cached, so this is one more request before the first such body. If that request
is answered with an error, a body of up to 2 MiB is sent, and the clock decides,
while a larger one is refused. None of this was observed on a TC001, a TC002 or
an ESP32-S3: that those clocks answer with 413 and take what the documentation
says, and whether a body of exactly 8192 bytes is taken, are not known. The size
counted is that of the body as it is sent, in bytes. The check trusts the
platform id in the cached capabilities, so a clock whose firmware was swapped is
noticed only after the cache is dropped.

#### Notifications

The tests read the screen to see a notification, as no other answer of the clock
shows one: `messageCount` and `currentApp` of the device state did not change
with a notification, and `GET /api/v1/apps` listed only the Time and Date apps.
A test marks its notification with a background color that the idle clock does
not draw, and polls the capture of the screen every quarter of a second. So
they do not time anything, apart from checking that a held notification is
still there after ten seconds. The idle clock is not one picture, as it shows the
time and the date in turn.

- A notification that was sent with a name was dismissed by that name with 200,
  and a second request for the same name was answered with 404, as was a name
  that had never been sent. A waiting notification was dismissed by its name
  while the one that was shown stayed on the screen, and nothing was shown
  behind it afterwards.
- The notification that was shown was dismissed with `active`. With nothing
  shown, the same request was answered with 200 as well.
- Names with a space, a name of one space, spaces around a name, a percent
  sign, `%20` as text, a question mark, a number sign, a backslash, a tab and
  characters beyond ASCII were dismissed with the name sent as one encoded path
  segment. A name with a line feed or a carriage return was queued but could not
  be dismissed by name: the clock answered 404 with the name encoded, and the
  notification stayed on the screen until `active` dismissed it.
- A notification with `hold` was still shown after ten seconds. A notification
  with a `duration_ms` of 1000 was gone after a few seconds. How long one
  without a `duration_ms` stays was seen by hand, see below.
- Notifications waited in the order they were sent: the second was shown once the
  first one was dismissed. With `stack` set to false the new notification took
  the place of the one that was shown, which was not queued behind it.
- The queue took 32 notifications with `hold` and distinct names. A 33rd was
  answered with 507, `insufficientStorage` and the message `storage full`,
  which is not the message of an unsaved change. A 33rd with `stack` false was
  answered with 200 and took the place of the first. After the queue had been
  dismissed, every name of it was unknown.
- A `sound` of `null` and of `""` were answered with 200. No test sends a sound
  that the clock could play, as there is no audio to hear.
- A `duration_ms` of 0, 1, 1500, 2147483647, 2147483648 and 9223372036854775807,
  and a `repeat` of 0, 1, 2 and 2147483647, were answered with 200. Only the
  answer was looked at.
- A body of `{}`, one with only `name`, one with only `hold`, a `text` of `""`
  and `icons` of `[]` were answered with 200 and showed a blank screen. So did a
  notification with a black `background_color`. The library refuses a
  notification that holds nothing else, and counts the black background as
  content, so it sends the latter.

#### Pushed apps

The tests read the list of the apps with `apps.list()`, and read the screen only
to see that an app that was made active with `PUT /api/v1/apps/active` is drawn.
That route stays a raw request until the library has a method for it, and so
does the order route. They poll, and never measure
how long an app lasts. Every test ends without a pushed app. The library
refuses some pushes before they are sent, and the tests check that nothing
reaches the list then.

- A pushed app was listed with the origin `pushed` and as present, and was
  drawn once it was made active. Apps were listed in the order they were pushed.
- Pushing to a name again replaced the app completely: an icon that the first
  push had was gone from the list after a push without one.
- Names are case sensitive: `Weather` and `weather` were two apps.
- A name of a built-in app was accepted. With `Time`, the entry of the built-in
  app was replaced by the pushed one, so that the list held one entry of that
  name, and deleting it brought the built-in app back. `delete` with a name
  that no app had, and with `Battery` and `Time` while no pushed app had the
  name, was answered with 200 and changed nothing, twice in a row.
- A list pushed to `name` made the apps `name0`, `name1` and so on, in the
  order of the list, also with 12 apps, and one app made `name0`. A list that
  had an app that the clock refused, here an unknown effect, was answered with
  422 and the field `effect`, and stored none of its apps and left those that
  were there.
- A shorter list pushed to the name of a longer one left the apps of the longer
  one that had no counterpart: after three and then two apps, `w0`, `w1` and
  `w2` were there.
- A child was deleted by its name and left the others. Deleting the base name
  removed the children, also when one in the middle was gone, and left an app
  that was pushed on its own, such as `other`. After a list of three apps, the
  deletion of `sk1`, and pushes of `sk3` and `sk1` on their own, deleting `sk`
  left `sk1` and `sk3`, the apps that were pushed on their own.
- A `lifetime_ms` of 1000 or 1500 removed the app, with and without
  `lifetime_expiry` set to `remove`; the tests waited until it was gone, for up
  to 8 seconds. A push of the same name without a lifetime, which came before it
  was over, kept the app. A `lifetime_ms` of 0, of 4294969296 (2^32 + 2000) and
  of 9223372036854775807 kept the app for at least 2.7 seconds, so the last two
  did not wrap around.
- With `lifetime_expiry` set to `mark`, the app was still listed as present
  after the lifetime had passed, and a delete removed it. The tests do not look
  at how it was drawn.
- The clock held 50 pushed apps. The 51st was answered with 507, and the app was
  not stored. Replacing one of the 50 was answered with 200, and so was a push
  after one had been deleted.
- The library refuses before it sends: names that are empty, hold a dot, a
  space, a slash or a character beyond ASCII, have more than 32 characters, or
  are `active`, `next`, `previous` or `order`; an app with nothing to show; and a list whose
  longest name would have more than 32 characters.
- Raw requests, which the library does not build, were answered with 422 and
  the field that was named: a `lifetimeExpiry` of `"Mark"` or `null`; the keys
  `hold`, `name` and `stack`, which a notification has and a pushed app has not;
  and an empty object as the body. Nothing was stored. A notification with a
  `lifetimeExpiry` of `"bogus"` was refused with 422 too, so the clock checks
  the word on that route, although it does not keep an app there.

#### App list

The tests read the list with `apps.list()` and check what `awtrix-linux`
returned:

- A new clock listed the built-in apps `Time` and `Date` as present, with the
  origin `builtin` and `slot` as `null`.
- A pushed app was listed with the origin `pushed`. `icon` came only if the push
  had an icon that was not empty.
- A pushed app named `Time` took the place of the built-in entry: there was one
  entry of that name, with the origin `pushed`. After a delete the built-in one
  was back. Its place in the list is not checked.
- After an order such as `["p2", "ghost", "p1"]`, the apps of the order came
  first with the slots 0, 1 and 2, and the rest followed with `slot` as `null`.
  The library returns this order unchanged.
- A pushed app that was part of the order stayed in the list after a delete, with
  its slot, `present` false and `origin` as `null`.
- None of the fields of scripts and modules (`import`, `error`, `meta`,
  `skipped`, `headless`, `ondemand`) was sent, as no script or module was
  installed. They are modelled from the upstream documentation and were checked
  with mock data only.

The hardware test that reads the list ran on a TC001 and a TC002 on 2026-12-09
and passed, according to the owner; run details are not recorded. The scripts and
modules fields above were not seen on a clock.

#### Show, next, previous

Observed on `awtrix-linux` with a probe and by the integration tests of
`apps.show()`, `apps.next()` and `apps.previous()`. On 2026-12-09, the hardware
test of these calls showed an app and moved to the next and the previous one on
a TC001 and a TC002, and the `LOOK` lines matched what was seen, according to the
owner; run details are not recorded. The 404 and `fast` behaviour below, and the
rest of this block, were not seen on a clock.

- `show` was answered with 200 after about 25 ms, and the screen and the
  `currentApp` of the device state changed to the app that was named. With `fast`
  true, the screen showed the app 0.08 s after the request. With `fast` false or
  left out, the old app was still there at that time and the new one showed
  within about half a second, with the transition taking 0.75 s.
- The app that was shown stayed about 7.6 to 8 s, then the rotation went on to
  the next one. The time started anew with the `show`.
- `Time` and `Date` were taken as names. `time` and `DATE` were answered with 404,
  as was `Battery`, which awtrix-linux does not have. The base name of a list was
  answered with 404, and the name of one of its apps (`grp0`) with 200.
- An unknown name and a deleted app were answered with 404 and `app not found`.
  The screen and the current app did not change.
- An app that was switched off in the order was answered with 404 and nothing
  changed. An app that was not in the order and not switched off was shown. With
  every app switched off, `show` of a pushed app and of `Time` was answered with
  404.
- A name in the body that was null, a number, empty, 33 characters long,
  non-ASCII, `active`, `next`, `order`, `Ra` or ` ra` was answered with 404. A
  missing name, a body that was not an object, broken JSON and no body were
  answered with 404 too, not with 400 or 422.
- Only the JSON `true` for `fast` was fast. `1`, `"true"`, `"false"`, `null`, `[]`,
  `2.5`, `0` and a missing key were answered with 200 and shown with the
  transition, without an error. The library refuses a `fast` that is no `bool`
  for that reason. Other keys of the body were ignored.
- A body of plain text, `gb`, with the type `application/json` was read as the
  name `gb` and the app was shown. `"gb"` as a JSON string was answered with 404.
  The library always sends an object.
- Another content type than JSON, or none, was answered with 415. The other
  methods on the route were answered with 405, `allowed: PUT`.
- While a notification was held, `show` was answered with 200 and the current
  app changed, but the screen kept the notification until it was dismissed, and
  then showed the state of the notification time (`Time`).
- `next` and `previous` were answered with 200 and ignored a body, and the other
  methods were answered with 405, `allowed: POST`. With the apps `ra`, `gb` and
  `bc` pushed, the order was `Time`, `Date`, `ra`, `gb`, `bc`. `next` went from
  `bc` to `Time` and `previous` from `Time` to `bc`.
- An app that was switched off was skipped. Apps with an order came first, then
  the others. With the built-in apps only, `next` and `previous` alternated
  between `Time` and `Date`. With one app that was enabled, they changed nothing,
  and with none, nothing was seen.
- `currentApp` followed `next`, `previous` and `show`. While a notification was
  held, `next` was answered with 200 and `currentApp` stayed.
- A call showed on the screen after about a second with the transition, and at
  once after `show` with `fast` true.
- No new error class is needed: 404 raised `NotFoundError`. The statuses 415 and
  405 cannot come from the library. The upstream documentation lists 503 and 507
  for `show`, and neither was seen.

#### Order and switching apps

Observed on `awtrix-linux` with a probe and by the integration tests of
`apps.set_order()` and `apps.set_enabled()`. The hardware test that pushes an
app named `awtrixng-hw-...`, switches it off with `set_enabled` and on again
passed on a TC001 and a TC002 on 2026-12-09, according to the owner. It read the
entry of the app after each step, with `enabled` and `in_loop` true, then false,
then true, and the `LOOK` lines matched what was seen: the app was not in the
rotation while it was off and showed again after it was switched on. Run details
are not recorded. Nothing else in this block was seen on a clock, and
`set_order` was not run against a TC001 or a TC002.

- The body of `PUT /apps/order` is an object with `disabled`, which is required,
  and `order`. Only `order`, an array, a string, `null`, a number, `{}`, an empty
  body and broken JSON were answered with 400, code `invalidJson`, and nothing
  changed. `disabled` that was `null` or a text, and an `order` that was `null`, a
  text or an object, were answered with 400 too. Another content type than JSON
  was answered with 415. Another key was ignored.
- `disabled` is the complete list of the switched-off apps. An app that was
  switched off before, for example with `set_enabled`, and that `disabled` did
  not name, was switched on by the call. `disabled: []` switched every app on.
- An app that was switched off had `enabled` and `inLoop` false in the list, kept
  its slot and its place, was skipped by `next` and `previous`, and `show` of it
  was answered with 404. Switched on again, the list was as before.
- Without `order`, the order that the clock had stayed, and `order: []` cleared
  it. A name that was repeated in `order` got a slot for each place. A name that
  no app had kept its slot, listed with `present` false and `origin` as `null`.
  An app named in both lists was switched off and kept its slot.
- A name in `disabled` that no app had was listed with `enabled` false and
  `present` false, and a duplicate in `disabled` counted once. A built-in app
  could be switched off: `Date` was listed with `enabled` false, and `show` of it
  was answered with 404.
- An element that was a number, a bool, `null`, an empty text, a list or an
  object, in either list, was answered with 400 and nothing changed. Texts that
  the library refuses were taken as they were: a name with a space, of 33 and of
  200 characters, with a slash, `é`, and `active`, `next`, `previous` and
  `order`. By the upstream documentation, the four words are routes of their own
  below the apps, but they were taken as names in these lists.
- A body of 5000 names (about 44 KB) and one of about 100 KB were taken. The
  upstream limit of 8192 bytes on an ESP32 was not seen.
- `PUT /apps/{name}/enabled` took the JSON `true` and `false` and answered 200,
  also when the app was in that state already. A number, a text, `null`, `{}`,
  `[]`, an object with a key, an empty body, broken JSON, `NaN` and `1.0` were
  answered with 422, code `validationFailed` and the text "must be true or
  false", and the list did not change. The body ` false ` with spaces was read as
  `false`. Another content type than JSON, or none, was answered with 415, and
  `GET`, `POST` and `PATCH` with 405. A query was ignored.
- A name with a space, of 33 characters, empty, `active`, `next`, `previous` and
  `order` was answered with 400, code `invalidName` and field `name`. `PA` and `pa` were
  accepted and are two names.
- A name that no app had and that was switched off was listed with `enabled` and
  `present` false, and the switch on removed the entry. An app that was deleted
  while it was switched off was listed as absent and was switched off when it was
  pushed again, until it was switched on.
- A switch off by `set_enabled` left the order untouched.
- The TC002 ignores the apps Date, Temperature, Humidity and Battery in an order
  call, by the upstream documentation. This was not seen anywhere.
- With a data folder that was made read-only, the container answered 507 with
  code `insufficientStorage` and the text "applied, not saved yet" to both calls,
  and the list showed the new state. The library raises `NotPersistedError` for
  this. After the folder was writable again, the calls were answered with 200.
  Whether the change was lost with a restart was not tried. The 507 was seen on
  `awtrix-linux` only, and on no clock. After an order call that switched `pb`
  off and a `set_enabled` call that switched `pa` off, with the list showing both
  as off, a file of the data folder that was read held
  `{"order":["pb","pa"],"disabled":[]}`. What the clock saves was not examined
  further.

#### Settings of the built-in apps

Observed on `awtrix-linux` with probes and by the integration tests of
`apps.builtin_config()` and `apps.update_builtin_config()`. The hardware test that
reads the settings of `Time` passed on a TC001 and a TC002 on 2026-12-09,
according to the owner; run details are not recorded. By its assertions, the
list offered `Time` with `config` true, the answer held fields with a path and a
key, no key unknown to the model, no warnings, colors as numbers from 0 to
16777215 or `null`, and days as lists of names. No hardware test changes the
settings of a built-in app, so `update_builtin_config` was not run against a TC001
or a TC002, and nothing else in this block was seen on a clock.

- `GET` of `Time` and `Date` answered with `name`, `fields` and `warnings`, and
  `warnings` was always empty. A field had `key`, `type`, `group`, `path`,
  `default` and `value`, a color that could be `null` had `nullable`, and a
  `select` had `options`. `Time` had 17 fields and `Date` 13. The weekday bar
  fields had the keys `weekdayBar.show`, `weekdayBar.startOnMonday`,
  `weekdayBar.weekendDays` and four colors, with the path `["weekdayBar",
  "show"]` and so on. Values kept their JSON types: a `bool`, a number or a text
  for a `select` as its options were, a color as a number from 0 to 16777215 or
  `null`, and the days as lowercase names.
- Only `Time` and `Date` were built-in apps with settings there. `Temperature`,
  `Humidity`, `Battery`, `Status`, a made-up name and `time` and `TIME` were
  answered with 404, code `notFound` and the text "no such app". The names `order`,
  `active`, `next` and `.`, a name of 33 characters and an encoded space, slash or
  `..` were answered with 400, code `invalidName` and field `name`. A name of 32
  characters was answered with 404.
- A switched-off `Time` could be read and changed. A pushed app named `Time` made
  `GET` and `PATCH` answer 404, and the settings came back after it was deleted.
  Reading changed nothing in the list of the apps.
- `PATCH` took an object with each setting at its place and answered 200 with
  `{"ok": true, "name": "Time", "error": null}`. A dotted key at the top, such as
  `weekdayBar.show`, was answered with 422, code `validationFailed`, the text
  "unknown setting" and the key as `field`. A partial `weekdayBar` changed only
  its members. `{}` was answered with 200 and changed nothing, an empty body with
  422 ("body required"), and `[]`, a text, `null`, a number and `true` with 422
  ("expected an object"). Broken JSON was answered with 400, code `invalidJson`,
  and another content type than JSON, or none, with 415. A repeated change was
  answered with 200 again.
- A setting that the app does not have was answered with 422 and "unknown
  setting", also a setting of the other app (`dateColor` for `Time`), a name in
  another case, and `dateWeekdayBar`. An unknown member of an object was named
  `weekdayBar.nope`, with "unknown field". An unknown setting was named before a
  wrong value, whatever the order in the body. With one wrong value among good
  ones, the answer was 422 with the key as `field`, and nothing was applied. A
  body of 16 nested objects was answered with 400 and one of 8 with 422.
- Values: a `bool` setting took only `true` and `false`, and a number, a text,
  `null` and `[]` were answered with 422. A `select` by number took a whole
  number of its options and refused `1.0`, `1.5`, a text, a bool and `null`, and a
  number beyond the options (7, -1, 2147483648) was answered with 422 "out of
  range". A `select` by name took its options without regard to case and stored
  them in lower case, and refused another name, a number, `null` and an empty
  text. A color took a number, `"#RRGGBB"`, `"RRGGBB"`, `"#RGB"`, `[255, 0, 0]`
  and `["HSV", 0, 100, 100]`, and refused `1.5`, `255.0`, `"red"`, a bool, an
  empty text and `"#FF000080"`. `null` was taken by a color that was `nullable`
  and refused by the others. Days took `[]`, names with each one kept once in the
  order of the week, and refused capitals, short names, a text, `null` and a
  list that held a number or `null`.
- A number beyond 0 to 16777215 was answered with 200 for a color and stored as
  another color: 16777216 and -1 became 0, 4294967301 became 5. The library
  refuses these numbers for every setting.
- A change showed in `GET /api/v1/settings` at once. The weekday bar of `Time` was
  `weekdayBar` there, and the bar of `Date` was `dateWeekdayBar`, two settings
  that did not change each other. The change was still there after the clock was
  restarted.
- Writing the settings back that `GET` had listed (`key` and `value` of every
  field, expanded) was answered with 200 and gave the same settings, also with a
  color that was `null` and a list of days.
- With a data folder that was made read-only, a change was sent every 30 seconds
  for about 16 minutes, and every answer was 200. The answer 507 was not seen on
  this route, and the answer 403 of the setup mode was not tried, so the library
  has no test for either. `NotPersistedError` is not raised for this route.
- By the upstream description, the TC002 offers the settings of `Time` only. This
  was not seen anywhere.

#### Settings of the clock

Observed on `awtrix-linux` with probes (raw answers were kept) and by the
integration tests of `settings.get()`, which read the settings. The change of the
settings is described in the next block. The hardware test that reads the
settings passed on a TC001 and a TC002 on 2026-12-09, according to the owner; run
details are not recorded. By its assertions, the answer had no key unknown to the
model, a `bool` for `autoTransition`, an `int` from 0 to 255 for `brightness`, a
color for `textColor`, and non-empty `scroll` and `weekdayBar` objects, and on the
TC002 the keys `clockFace`, `calendarAnimation`, `enlargeApps`, `bootSound`,
`musicSource` and `radioVolume`. Nothing else in this block was seen on a clock,
and the hardware transport passes the read for exactly `/api/v1/settings` only.

- `GET /api/v1/settings` answered 200 with `application/json` and 1444 bytes of a
  JSON object with 46 keys, in a fixed order. These were exactly the keys of the
  specification, those that upstream lists for some platforms only included (`clockFace`,
  `calendarAnimation`, `enlargeApps`, `bootSound`, `musicSource`, `radioVolume`
  and `timeMode`), and no other key. The platform was `linux` with a display of
  52 by 16.
- Types: the switches were JSON booleans, `brightness`, `saturation`, the four
  volumes, `timeMode`, `appDurationMs` and `transitionDurationMs` whole numbers,
  `gamma` a number (`1.899999976`, a float), and the enum-like settings texts.
  `transitionEffect` was `"Rain"`, spelled as in the transitions of the
  capabilities. The colors were `"#RRGGBB"` with capitals, and seven of them,
  `timeColor`, `dateColor`, `humidityColor`, `temperatureColor`, `batteryColor`,
  `colorCorrection` and `colorTint`, were `null` while they were not set, with
  the key present. `scroll` had `mode`, `direction`, `entry`, `whenFits`, `speed`,
  `gap` and `holdMs`. `weekdayBar` and `dateWeekdayBar` each had `show`,
  `startOnMonday`, `weekendDays` and four colors, and `weekendDays` held lowercase
  names from Sunday on.
- Two reads gave the same bytes. A query and a body on the `GET` were ignored.
  `HEAD` was answered with 405, and a trailing slash was answered with 404 for
  both `GET` and `HEAD`. Another case of the path (`/api/v1/Settings`) was tried
  with `GET` only and was answered with 404.
  `POST`, `PUT` and `DELETE` were answered with 405 and the text "allowed: GET,
  PATCH", without an `Allow` header. `OPTIONS` was answered with 204. A `PATCH`
  with `{}` answered 200 with all settings and changed nothing, and an empty body
  was answered with 400, code `invalidJson`.
- The settings agreed with the built-in apps. A change of `time24h`, a color, the
  date keys and the weekend days through `apps.update_builtin_config` showed in
  the settings at once, a color given as a number was read as `"#RRGGBB"`, and
  clearing `timeColor` left the key with `null`. The bar of `Time` was
  `weekdayBar` and the bar of `Date` was `dateWeekdayBar`, and changing one left
  the other as it was. `weekendDays` was listed in the order of the week from
  Sunday, also for days that a change had given in another order. Writing the
  snapshots of `Time` and `Date` back gave byte-identical settings.
- A raw `PATCH` of the settings answered 200 with all settings, equal to the next
  `GET`. `autoTransition` took `true` and `false` and answered 422 for `0`, a text
  and `null`, with the key as `field`. `transitionEffect` was taken without regard
  to case and read back as in the capabilities, `Random` was taken, and an unknown
  name was answered with 422, as was `""` and a number. The other enum-like
  settings were taken in any case and read back in lower case or in their own
  spelling. `gamma` took `2` and `2.5`, and the clock read `2` back as a whole
  number, while `0`, `-1` and `"2"` were answered with 422. `colorCorrection` and
  `colorTint` took `null`, `"#FFFFFF"`, `"#ffffff"`, `"#F00"` and a number, and
  refused `"red"` and an object. `textColor` took the same forms and refused `null`
  and `"green"`. A `scroll` that was a text, such as `"loop"`, was read back as
  the object with that `mode`, and a partial `scroll` changed only its members.
  `appDurationMs` took 0, 1 and 99999999999 and refused -1. `transitionDurationMs`
  took 2147483647 and answered 422 for 2147483648 and -1. `brightness` took 0 to 255,
  `saturation` and `volume` 0 to 100 and `timeMode` 0 to 6, and the next value
  beyond each was answered with 422. An unknown key was answered with 422 and
  "unknown field". Writing the whole answer of the `GET` back as a `PATCH` was
  answered with 200 and gave the same bytes as before, so every value that the
  clock listed was taken again.
- `autoTransition` was seen at work with `appDurationMs` at 1500: with it on and
  `Time` and `Date` in the loop, the shown app changed about every 1.7 seconds;
  with it off, it did not change; with it on and only one app in the loop, it did
  not change either. This agrees with the upstream description that the apps rotate
  only with two or more in the loop.
- A change of `autoTransition` and `appDurationMs` was still there after the
  container was restarted.
- `POST /api/v1/settings/reset` is described in the block "Reset of the settings"
  below.
- Not tried: a `403` in the setup mode, which upstream describes for these routes.
  By the upstream description, `enlargeApps` draws pushed apps at double size, as
  if the display were 26 by 8 pixels, and some keys exist for some platforms only.
  None of this was seen on a clock.

#### Update of the settings

Observed on `awtrix-linux` with probes whose raw answers were kept, and by the
integration tests of `settings.update()`. Everything in this block is from
`awtrix-linux`, with a display of 52 by 16, and none of it was seen on a TC001 or
a TC002. Where the upstream documentation is the source, the text says so. The
hardware transport refuses `PATCH /api/v1/settings` with every option, so no
hardware test writes settings.

- Shapes of the body. `{}`, `[]`, `null`, `"x"` and `1` were answered with 200 and
  all settings, and nothing changed. An empty body and invalid JSON were answered
  with 400, code `invalidJson`. A content type of `text/plain` or a form type was
  answered with 415, code `unsupportedMediaType`, and nothing was applied. A
  request without a content type was applied, and a query was ignored. A key that
  was given twice took its last value. The library sends none of these cases.
- All or nothing. A valid key before or after a wrong one, a wrong nested key, a
  wrong nested value and a wrong nested member next to a valid one were answered
  with 422, and the raw settings were byte-identical afterwards. With two wrong
  keys, the first in the order of the body was named as `field`, for example
  `volume` or `brightness`, `scroll.nope`, `scroll.speed`, `scroll.gap` and
  `weekdayBar.activeColor`. An unknown key was answered with 422, "unknown field",
  and its name. Upstream says that a key that the platform lacks is answered the
  same way, which was not seen on a clock.
- `null`. The seven colors `timeColor`, `dateColor`, `temperatureColor`,
  `humidityColor`, `batteryColor`, `colorCorrection` and `colorTint` took `null`.
  `null` for every other flat key was answered with 422 and the key. `null` for
  `scroll`, `weekdayBar` and `dateWeekdayBar` was answered with 200 and changed
  nothing. `null` for a member of one of them was answered with 422 and the
  dotted name, and `weekendDays` refused `[null]`, `[1]`, a text and an object.
  `{"scroll": {}}`, `{"weekdayBar": {}}` and `{"dateWeekdayBar": {}}` were
  answered with 200 and changed nothing.
- Ranges. `brightness` took 0 to 255, `saturation`, `volume`, `radioVolume`,
  `appVolume` and `alertVolume` 0 to 100, and `timeMode` 0 to 6, and everything
  outside, down to -1 and up to 10 to the power of 30, was answered with 422 and
  the key. `transitionDurationMs` took 2147483647 and answered 422 for 2147483648
  and more and for negative numbers. `appDurationMs` took every number up to
  9223372036854775807, also 4294967306 and 9007199254740993, and answered 422 for
  a negative number. 9223372036854775808, 18446744073709551616 and 10 to the
  power of 30 were answered with 200 and read back as 9223372036854775807: the
  value was changed without an error, so the library refuses a larger number.
- `scroll.speed`, `scroll.gap` and `scroll.holdMs` took 2147483647 and -1 was
  answered with 422. 2147483648 read back as -2147483648, 4294967301 as 5 and
  1099511627776 as 0, without an error, as for a payload.
- `gamma`. Whole numbers and decimals above 0 were taken, and the clock stored
  a 32-bit float: 1e-10 read back as 1.000000013e-10 and 3.4e38 as 3.399999952e38.
  1e-45 was taken, and 1e-46 and 5e-324 were answered with 422, as were `0`, `-1`,
  `true` and `"2"`. `NaN` and `Infinity` are no JSON and were answered with 400.
  The float32 maximum 3.4028234663852886e38, 3.4028235e38 and 3.40282356e38 read
  back as 3.402823466e38. 3.4028235677973366e38, 3.40282357e38, 3.4028236e38,
  3.5e38, 1e39, 1e300, a whole number of 401 digits (10 to the power of 400) and
  1e999 were answered with 200 and read back as `null`, while the whole number
  2 to the power of 70 read back as 1.180591621e21. The library refuses a gamma from
  3.4028235677973366e38 on. The upstream documentation gives no upper limit for
  `gamma` or `appDurationMs`.
- Colors. A list `["HSV", 0, 100, 100]` and `[255, 0, 0]`, `"#RGB"`, `"RRGGBB"`,
  `"FF0000"` and numbers were taken for `textColor`, `colorTint`, `colorCorrection`,
  `timeColor` and a bar color, and read back as `"#RRGGBB"`. 16777216 and -1 read
  back as `#000000`, 4294967301 as `#000005` and `[256, 0, 0]` as `#FF0000`, which
  the library does not send. `"#000000"` read back as a color and not as `null`.
  `"palette"`, `"#GGGGGG"`, an object, `true` and 1.5 were answered with 422.
  `null` for `textColor` and `calendarHeaderColor` was answered with 422.
- Words. `transitionDirection`, `timeSeparatorMode`, `dateOrder`, `dateSeparator`,
  `dateYearMode`, `clockFace` and `musicSource` were taken in any case, for
  example `"BLINK"`, `"monthdayyear"` and `"None"`, and read back in the canonical
  spelling. The words of `scroll` were not: `"LOOP"`, `""` and `"nope"` were
  answered with 422 and `field` `scroll`, `{"mode": "LOOP"}` with `scroll.mode`,
  while `"loop"` was taken and read back as the object with that `mode`. A list, a
  number and `true` for `scroll` were answered with "must be a mode or an object".
  The library sends the canonical spelling only. All 22 names of the transitions
  in the capabilities were taken for `transitionEffect` and read back as listed;
  `"rain"` and `"RAIN"` read back as `Rain`, and a name with a space, `""`, `"nope"`
  and `"None"` were answered with 422.
- Weekday bars. A `weekdayBar` alone also changed `dateWeekdayBar`: the members that
  it held were copied, and the other members were kept. A `dateWeekdayBar` alone
  changed only its own bar. With both in one body, `dateWeekdayBar` kept its own
  values in both orders of the keys, also with partial bars. Upstream describes
  the side effect for `esp32` and `esp32-s3`, which was not seen on a clock.
  `weekendDays` was read back in the order of the week from Sunday, without
  duplicates, `[]` meant no weekend day, and `"Monday"`, `"mon"`, `""` and a
  name with a space were answered with 422 and `weekdayBar.weekendDays`.
- Round trip. Sending the whole answer of a `GET` back answered 200 with the same
  bytes and left the settings byte-identical. That held also when all 46 keys had
  other values than the defaults, with different bars, `null` colors set to colors
  and `weekendDays` as `[]`. The answer of a `PATCH` was equal to the next `GET`
  in every probe.
- Persistence. A change was written to the data folder about one to three seconds
  later and was still there after a restart. With a data folder that could not
  be written to, the answer was still 200, the file kept the old value, the log
  said that the settings stayed pending after a write failure, and the old value
  came back after a restart. A settings file that could not be written to, in a
  folder that could, was replaced and kept the new value. The answer 507, "applied, not saved yet",
  was not seen on this route, and the upstream description names none for it. The
  upstream description says that the settings survive a restart. The 403 of the setup mode was not tried:
  upstream gives none for this route, but lists the routes that are allowed in the
  setup mode and refuses all others.
- `enlargeApps`. It was `true` by default. With it on, a pixel of a drawing at
  (10, 2) was a block of 2 by 2 at columns 20 and 21 and rows 4 and 5, a pixel at
  (25, 7) was at columns 50 and 51 and rows 14 and 15, and a pixel at (30, 2) was
  not drawn. With it off, the three pixels were single pixels at their places on
  the display of 52 by 16. An app that had been pushed before the change was drawn
  in the new way without a new push, in both directions. The first reading after
  the push, while the app was still coming in, showed the green pixel at
  (20, 3), (20, 4), (21, 4) and (21, 5), not a clean block, and the three later
  readings of the same setting showed the clean block. That was not explained.
  By the upstream documentation, the setting is for the TC002 and draws pushed
  apps and notifications at double size on that grid, while apps and
  notifications with a layout, scripts and the built-in apps keep their size.
  Only a pushed app was drawn here, and a TC002 was not looked at.
- Not tried: any key list of a platform other than `linux`, and the behaviour of
  a TC001 or a TC002 for any item above.

#### Reset of the settings

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked
by `tests/integration/test_settings_reset.py`. The output of the probes is not
part of the repository. Nothing here was seen on a TC001 or a TC002, and the
hardware transport refuses `POST /api/v1/settings/reset` with every option, so no
hardware test resets a clock.

- Answer. `POST` answered 200 with `{"ok":true}` and the content type
  `application/json`. It did so with no body, with a JSON body, with a query, with
  a text body, with an Authorization header and with a broken JSON body, and each
  of these reset the program. `GET`, `PUT`, `PATCH`, `DELETE` and `HEAD` were
  answered with 405, code `methodNotAllowed` and the message "allowed: POST", and
  reset nothing. No `Allow` header was among the headers. `OPTIONS` was answered
  with 204.
- Restart. The process ended with the exit code 0 shortly after the answer. A
  container without a restart policy stayed stopped, so the probes and the
  integration tests use `--restart unless-stopped`. `resetReason` read `unknown`
  before and after, and `uptimeSeconds` did not start again from 0 with the
  process.
- Time until it was back. The connection was refused about 0.1 seconds after the
  request, and the program answered again after 0.2 seconds in the first reset of
  a container, in two probes. In a probe of six resets in a row, the sixth took
  3.39 seconds. Longer waits for later resets in a row were seen too, and are
  possibly caused by the restart delay of Docker, which was not checked. Whether
  Docker gives a restarted container another port on the host: with a random
  host port it did (51655 became 51683 after a restart of the container, and
  52613 became 52641 after a reset), so the probes and the tests ask for the port
  again, or publish a fixed one.
- Settings. In two probes, all 46 keys read as those of a fresh container after a
  reset. In the probe with the most changes, they were brightness, saturation,
  gamma, colors, `scroll`, the weekday bars and others, and `settings.json` in
  the data folder was gone. The defaults were still there after a restart of the
  container. A first probe changed only `time24h`, through the settings of the
  `Time` app, because its change of the settings was refused with 422 for an
  unknown key, and the reset restored it. As in the block above, `weekdayBar` and
  `dateWeekdayBar` changed together.
- What stayed. The `/system` configuration (host name, MQTT host and user),
  `device.json`, an installed script with its file, and the order and the
  switched-off apps in `apploop.json`. A pushed app is kept in memory only and
  was gone: the order list still named it, and `apps` listed it with `present`
  false.
- The library. `reset(confirm=True)` returned `None` ten times with the
  synchronous client and ten times with the asynchronous one. Without
  `confirm=True`, with `False`, `1`, `"yes"` and `None`, `ConfirmationRequiredError`
  was raised, and a positional argument raised `TypeError`.
- A call right after the reset. With the synchronous client, `settings.get()`
  right after the reset raised `InvalidResponseError` in five of five runs of one
  probe and in three of three runs of another, because the answer was a 200 with
  `Content-Length` 0, `Keep-Alive` and no content type. Where that answer came
  from, the program or the port mapping of Docker, was not found out. A raw `GET`
  of the same path in a loop was refused (connection refused) once and then
  answered correctly. A client that was used before the reset raised
  `ConnectionFailed` ("connection closed early") and then, on the next two calls,
  a refused connection.
- A data folder that could not be written to. After `chmod a-w /data`, the reset
  was answered with 200 and the program restarted, but `settings.json` stayed and
  brightness 44 read as before, so the settings were not reset. There was no 507.
  With a data folder that could be written to, the file was removed and the
  default was read.
- Integration tests. Each test that resets uses a container of its own, with a
  restart policy, a free loopback port and a deadline of 60 seconds. They check
  that the raw settings read as those of a fresh container, that the `/system`
  configuration is the same afterwards and that a pushed app is gone or not
  present, and that a call without `confirm=True` restarts nothing.
- Not tried: the answer in the setup mode, and what happens to Wi-Fi and MQTT
  with a real network, as the container has neither.

#### Audio state and radio stations

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked
  by `tests/integration/test_audio.py`. The output of the probes is not part of
  the repository. Nothing here was seen on a TC001 or a TC002. The hardware
  transport refuses `PUT /api/v1/audio/stations` and every other change under
  `/api/v1/audio` with every option. The two hardware tests that read the audio
  state and the stations passed on the clocks according to the owner (the stations
  on the TC002 only).

- Platform rule. The library sends the routes for the stations to the platforms
  `esp32s3`, `tc002` and `linux`, and refuses them locally on `esp32` (a TC001).
  The feature specification lists them for S and T only. The library adds `linux`
  because, according to the owner, the TC002 runs `awtrix-linux` inside. They were
  seen on the `linux` container only; nothing was seen on a TC002, an ESP32-S3
  or a TC001.
- Capabilities. The platform id was `linux`, and every audio flag (`mp3`, `rtttl`,
  `song`, `speech`, `track`, `radio`, `url`, `effect` and `clip`) and `microphone`
  were false. The flag `clip` is the one that `audio.play_clip` needs, as `audio.clip`.
  The routes for the stations answered all the same, so no radio is
  needed for them. The documentation of the firmware says that an ESP32 reports
  zeros and an empty list for the state; that was not seen.
- State. `GET /api/v1/audio` answered 200 with `radio` (`playing`, `station`,
  `title`, `error`, `underruns`, `decodeUs`, `starvedMs` and `bufferBytes`),
  `app` and `alert` (`playing`, `name` and `error`), and `stations`. On a
  program that had played nothing, the flags were false, the texts were empty,
  the numbers were 0 and the list was empty. The answer was the same on repeats
  and after other reads. `POST`, `PUT`, `PATCH` and `DELETE` were answered with
  405, code `methodNotAllowed` and the message "allowed: GET", with no `Allow`
  header; `HEAD` was answered with 405 and an empty body. A query and a body on
  `GET` were ignored, and a trailing slash was answered with 404. What the state
  holds after a sound or a station was played was not seen.
- Stations, read. `GET /api/v1/audio/stations` answered with `{"stations":[]}`
  on a new program, and the same list was in the state. `POST`, `PATCH` and
  `DELETE` were answered with 405 and "allowed: GET, PUT", and `HEAD` with an
  empty 405; `OPTIONS` was not tried on this route. Upstream says "alphabetical
  order by name"; the rest is from `awtrix-linux`: the list came back sorted
  with the case of ASCII letters folded, numbers in natural order (9 before 10),
  equal names in byte order, and non-ASCII letters not folded (Ärger before
  äpfel). A list set as Zulu, alpha, Mike, Beta, äpfel, 10, 9, `_x`, Alpha,
  ZULU, Ärger, zebra, `a b`, `a-b`, `a_b`, A1 and a1 was read as 9, 10, `_x`, `a
  b`, `a-b`, A1, a1, `a_b`, Alpha, alpha, Beta, Mike, zebra, ZULU, Zulu, Ärger
  and äpfel.
- Stations, replaced. `PUT` answered 200 with `{"ok":true}` and replaced the whole
  list: a list of A and B followed by a list of C left C only, and an empty list
  cleared it, also the second time. It took a body without a content type, and a
  plain array in place of an object, and it ignored extra keys of the body and of
  an entry. A body of 1.2 MB, which was one valid entry and padding in an extra
  top-level key, was taken.
- Errors. All answers were `{"error":{"code","message","field"}}`.
  - 400 `invalidJson` for invalid and for cut-off JSON; 415 `unsupportedMediaType`
    for `text/plain` and for a form; 422 "body required" for an empty body and for
    none.
  - 422 "must be an array" with the field `stations` for `{}`, for `null`, a text,
    an object and a number as the list, and for a body that is `null` or a text.
  - 422 with the field `stations[i].name` or `stations[i].url` and the message
    "must not be empty" for an entry whose name was missing, `null`, a number, a bool
    or a list, or whose URL was missing, `null` or a number, and for an empty name
    or URL text; an empty entry gave it for the name. An entry that is no object
    gave "must be an object" with the field `stations[0].stations`.
  - 422 "at most 32 stations" (field `stations`) for 33 entries, "at most 24
    characters" for a name of 25 characters, "at most 255 characters" for a URL of
    256 characters, "must be an http(s) URL" for a URL that does not start with a
    lower-case `http://` or `https://` (`HTTP://`, `Https://`, `ftp`, `rtsp`,
    `file`, `javascript`, `data`, no scheme, or a leading space), and "duplicate
    name" for a name that is used twice, also with another URL.
  - `X-HTTP-Method-Override: DELETE` on the `PUT` was answered with 400,
    `invalidMethodOverride`.
- Limits that were taken. 32 entries, a name of 24 characters (also 8 characters
  of 3 bytes, 12 of 2 bytes and 6 emoji, so characters count and bytes do not), a
  URL of 255 characters, and 32 entries of 24 and 255 characters, which are 9742
  bytes in the body. Names that differ in case only, the same URL twice, a name of
  spaces or with spaces around it, a URL with a space inside or at the end, user
  information, a port, a query, a fragment and non-ASCII characters were taken and
  read back unchanged. A refused list changed nothing.
- Control characters. A tab, a newline, a NUL or an ESC in a name, and a tab, a
  newline or a NUL in a URL, were taken (200) and then written into
  `GET /api/v1/audio/stations` and `GET /api/v1/audio` as they were, without an
  escape, which is no JSON. The list stayed unreadable until another list was
  set. DEL in a name was read back unchanged. An ESC in a URL, DEL in a URL and
  the other characters below U+0020 were not tried. The library refuses every
  character below U+0020 for this reason, as a precaution for the ones that were
  not tried, and a lone surrogate because it cannot be written as JSON.
- Saving. The list was stored in `radio.json` in the data folder, and a list of
  three stations was read back unchanged after the container was restarted. With
  the data folder made read-only, a `PUT` answered 507 with `insufficientStorage`
  and "applied, not saved yet", also for an empty list; the list was applied and
  read back at once. A refused entry was answered with 422 first. After the folder
  was made writable again, a `PUT` was answered with 200.
- Library. With both clients, reading, replacing with an unsorted list and
  reading again were run ten times in a row against the container. The refusals
  above, with their fields, and the 507 were run once per client.
- Not tried: a station that was played, the audio of an app or an alert, and
  anything on a clock.

#### Play and stop

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked
by `tests/integration/test_audio_play.py`, which fails before any test if the
target reports an audio flag as true. The output of the probes is not part of the
repository. The container has no audio output, and every audio flag of its
capabilities was false, so nothing was played or heard. Nothing here was seen on
a TC001 or a TC002. The hardware transport always refuses `POST
/api/v1/audio/play` and `POST /api/v1/audio/stop`.

- Play, 503. A sound that passed the checks was answered with 503 and the code
  `unavailable`, and the message named what the container lacks: "no sound
  output" for a name, a file, a name that no file has and a list of one entry,
  "no MP3 output" for a name with `Script/` in front, "no URL playback" for an
  address with `http://` in a file or as the bare string, "no melody output" for
  an `rtttl`, "no synthesizer" for a `song`, "no text-to-speech" for a `speech`,
  "no DFPlayer" for a `track`, and "no audio output" for a station by a name that
  is not in the list, by 0 and by 99. A list of two and one of four were answered
  with "nothing playable". `loop` as `true` or `false` made no difference.
- No 404. A file that does not exist and a station that is not in the list were
  answered with 503 and not with 404. A 404 for the play was not seen.
- State. `GET /api/v1/audio` was the same before and after each play and each
  stop: `alert` and `app` were not playing and had an empty name and error.
- Play, 422 (`validationFailed`). `{}` and `nextBar` alone: "needs a sound key"
  without a field. An `rtttl` with `nextBar`: "only with a looping song" with the
  field `nextBar`. An empty body, with or without a content type: "body required".
  `null`, a number and `true`: "must be a string, object or list". `[]` and five
  entries: "must have 1 to 4 entries". `""`: "invalid name" with the field
  `file`. An empty name or one with a space as an entry of a list: "invalid name"
  with `[1].file`, or `[0].file` as the first entry; an empty `rtttl` there:
  "missing ':' (at offset 0)" with `[1].rtttl`; an empty `speech`: "must be 1..512
  bytes" with `[1].speech`; a `track` of 0: "must be 1..2999" with `[1].track`.
- Play, other answers. A body that is no JSON was answered with 400,
  `invalidJson`. A body with no content type and one with `text/plain` were read
  as JSON. `GET`, `PUT`, `PATCH`, `DELETE` and `HEAD` were answered with 405 (the
  message was "allowed: POST", and `HEAD` had no body), and `OPTIONS` with 204.
  No answer was a 415.
- Stop, 200. `{"ok":true}` for no body, with and without a content type, for an
  empty body, for `{}`, for each of the groups `alert`, `app` and `radio`, for a
  body with no content type or with `text/plain`, and for a query `?group=alert`,
  which was ignored.
- Stop, 422 (`validationFailed`). The group `"x"`, `"ALERT"`, `""`, `true`, `1`,
  `null` and a list: "must be alert, app or radio" with the field `group`. An
  unknown key, alone or with a group: "unknown field" with that key as the field.
  `null`, an array, a text and a number as the body: "must be an object". A body
  that is no JSON and a form body were answered with 400, `invalidJson`. `GET`,
  `PUT`, `PATCH`, `DELETE` and `HEAD` were answered with 405 and `OPTIONS` with
  204. No answer was a 415.
- Repeated. With both clients, a play, a play of a list and a stop were each sent
  ten times in a row, with the same answers every time. The request was built
  by hand, with the body that the library sends.
- Not seen: any sound, what `loop` does, which entry of a list is played, a
  `nextBar`, that `alert.error` or `radio.error` is set after a failed download or
  a station that cannot be tuned in, and anything on a clock. The upstream
  documentation says that a sound plays as an alert at the volume of the clock
  and replaces an alert that is playing, that `loop` repeats it until it is
  stopped, and that a list plays the first entry that the clock can play.

#### Audio clips

Seen on `awtrix-linux` 1.3.0 with probes in a container of its own, and checked
by `tests/integration/test_audio_clip.py`, which fails before any test if the
target reports an audio flag as true. The output of the probes is not part of the
repository. The container has no audio output, and `audio.clip` was false, so
nothing was played or heard, and the probes bypassed the check of the flag.
Nothing here was seen on a TC001 or a TC002. The hardware transport always
refuses `POST /api/v1/audio/clip`.

- Clip, 503. A body that the route read was answered with 503, the code
  `unavailable` and the message "no clip playback": a WAV file, an MP3 file, a WAV
  file with the type `application/octet-stream`, text, a body with the type
  `application/json` and a body with no type. The content type made no
  difference. The same was the answer for a body of exactly 2 MiB (2097152 bytes)
  and for one of 2 MiB and a byte, so the program has no limit of 2 MiB here: the
  limit is one of the library.
- Clip, 422. An empty body was answered with 422, the code `validationFailed` and
  the message "body required".
- Clip, other answers. A body of 9 MiB was answered with 413 and the message "body
  exceeds 8388608 bytes". `GET` was answered with 405 ("allowed: POST"). `PUT`
  was answered with 415 ("expected application/json").
- State. The audio state was the same before and after the probes.
- Library. With the flag at true in the answer to the capabilities, both clients
  raised `UnavailableError` for a clip, without a retry. With the flag at false,
  both raised `UnsupportedFeatureError` before anything was sent.
- Not seen: any sound, which formats the clip route takes, a 200, a 401 and a 404,
  and anything on a clock. By the upstream description, a WAV file is 16-bit PCM,
  mono or stereo, at 16000, 22050, 24000, 32000, 44100 or 48000 Hz, an MP3 file
  is MPEG-1, 2 or 2.5 layer III, the clip plays like an alert (at the volume times
  the alert volume, replacing an alert that is playing, without a queue), and the
  answer is 200 `{"ok":true}`, or 405, 413, 422 or 503.

#### Melodies

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked
by `tests/integration/test_audio_melodies.py`. The output of the probes is not
part of the repository. Nothing was played, as every audio flag of the
capabilities was false. Nothing here was seen on a TC001 or a TC002. The hardware
transport always refuses `PUT` and `DELETE` of a melody, and passes `GET
/api/v1/audio/melodies`.

- List. A new container answered `{"melodies":[],"usedBytes":16,"totalBytes":8388608}`
  with no other key. A melody has `name`, `rtttl`, `bytes`, `notes`, `durationMs`
  and `valid`. The order was not alphabetical. The melodies were there after a
  restart of the container. `GET /api/v1/audio` and the capabilities were the
  same before and after.
- Save, answers. `PUT` answered 201 `{"ok":true}` for a new melody and 200
  `{"ok":true}` for one that was saved again, also with another text. A key in
  the body besides `rtttl` was ignored. `GET`, `POST`, `PATCH` and `HEAD` on the
  name were answered with 405 ("allowed: PUT, DELETE"), `OPTIONS` with 204, and
  every method but `GET` and `OPTIONS` on the list with 405 ("allowed: GET").
- Title. The stored text always began with the name. `d=4,o=5,b=100:e,c` under the
  name `two` was stored as `two:d=4,o=5,b=100:e,c`, and a title in front, an
  empty title and a title with a quote, a backslash, a control character or a
  non-ASCII letter were all replaced by the name. The list returned the stored
  text, and `bytes` was its length.
- Names. A name of 1 and one of 24 characters, one with `-` and `_`, and names in
  capitals and in lower case (two melodies) were accepted. A name of 25
  characters, an empty one, one with a space, a `.`, `..`, an encoded slash and a
  non-ASCII letter were answered with 422 `validationFailed`, "invalid name",
  with the field `name`.
- Text, 422 (`validationFailed`, field `rtttl`). A missing key, `null`, a number, a
  list and a bool: "must be a string". `""` and `hello`: "expected
  name:defaults:notes". A wrong note: "'z' is not a note (at offset 17)". A wrong
  default: "'d' must be 1, 2, 4, 8, 16 or 32 (at offset 8)". Nothing was stored for
  any of them. A text that was too long: "at most 512 characters (at offset 512)".
  That limit counted the stored text, with the name put in front: the longest
  text that was taken depended on the name and the title. A two-part text was
  taken up to 510 characters under a name of 1 character, 501 under one of 10 and
  487 under one of 24. A three-part text with a title of 1 character was taken up
  to 512 under a name of 1 character and 489 under one of 24, and one with a title
  of 24 characters up to 512 under a name of 24 characters and up to 535 under one
  of 1 character.
- Characters in the notes. A tab, a line feed and a carriage return were stored,
  and the list stayed valid JSON with `valid` true. A NUL, a character below
  U+0020 other than these, DEL, a quote, a backslash, a lone surrogate and a
  non-ASCII letter were refused with "is not a note".
- Body. A body that is no JSON, an empty body and no body: 400 `invalidJson`, with
  the field `rtttl`. `null`, a number, an array and a text as the body: 422 "must
  be a string". A `text/plain` content type and a form: 415 `unsupportedMediaType`
  ("expected application/json") without a field. A JSON body without a content
  type was read as JSON.
- Delete. 200 `{"ok":true}` for a melody. A second delete, a name that was never
  there, a name in another case and a name that no melody can have (25 characters,
  a space, a dot, an encoded slash, a non-ASCII letter, an empty one) were answered
  with 404 `notFound`, "melody not found". A JSON body on the delete of a melody
  that was there made no difference (200).
- 409. An MP3 was uploaded with `POST /api/v1/audio/mp3` and then a melody was
  saved under its name: 409 `nameTaken`, "name taken", without a field, and nothing
  was stored. The upload of an MP3 under the name of a melody was answered with 409
  too. After the MP3 was deleted, the save was answered with 201.
- 507. With the folder `/data/MELODIES` made read-only (with or without `/data`),
  a save and a save of the same name again were answered with 507
  `insufficientStorage`, "write failed", without a field, and the list was the
  same. A delete of a melody that was there was answered with 404 "melody not
  found", and the melody stayed in the list. With only `/data` read-only, the
  folder of the melodies stayed writable and a save, a replace and a delete
  worked. After the rights of the folder were restored (to 755, where it had 700),
  saves and deletes worked again.
- Repeated. With both clients, a save of a new and of a known name, a text that
  the clock refuses, a text of 513 characters, a delete and a second delete, and
  the names and texts that the library refuses before sending, were each tried ten
  times, with the same answers every time.
- Not seen: a melody that the clock cannot read (the list should show `valid`
  false with `error` and `index`; the upstream documentation says so, but
  `awtrix-linux` refused every unreadable text), a full storage, and anything on a
  clock. The upstream documentation names a full storage for the 507.

#### MP3 files

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked
by `tests/integration/test_audio_mp3.py`. The output of the probes is not part
of the repository. Nothing was played. Nothing here was seen on a TC001 or a
TC002. The hardware transport always refuses `POST` and `DELETE` under
`/api/v1/audio/mp3`, and passes `GET /api/v1/audio/mp3`.

- List. A new container answered `{"files":[],"scripts":[],"usedBytes":16,"totalBytes":8388608}`
  with no other key. A file has `name`, with the `.mp3` ending, and `size`. The
  order was not sorted. The files and the sounds of a script were there after a
  restart of the container. `usedBytes` grew by the size of an uploaded file and
  went back after the delete, and it counted the melodies too.
- Scripts. A script entry had `name`, `title`, `orphan` and `files`. The title
  was the `@name` header of the script, and the script name for a script without
  one. `orphan` was false, and true after the source of the script was removed
  and the container restarted. A script with no sound was not listed. The sounds
  of a script were put there with `POST /api/v1/apps/script/{name}/sounds`;
  `DELETE` on a script was answered with 405.
- Upload, content. The data of a valid frame sequence, four bytes of a frame
  header, and an ID3 header followed by zeros were taken (200 `{"ok":true}`). Empty
  data, one byte, text, garbage and a WAV header were refused with 415
  `unsupportedMediaType`, "expected MP3", and nothing was stored. Garbage over an
  existing name was refused too, and the old file stayed.
- Upload, names. The part must be called `<name>.mp3`. A name of 1 and of 32
  characters, and one with `-` and `_`, were taken. A name of 33 characters, a
  leading dot, a space, a non-ASCII letter, a name without `.mp3`, with `.MP3`,
  with `.wav`, with a second extension, with a dot inside, with a tab, with `%41`
  and with a slash were refused with 400 `invalidName`, "invalid file name"; a
  backslash gave 400 `invalidPath`. Names in capitals and in lower case were two
  files. A file of a name that was there was replaced (200), and the list had it
  once.
- Upload, the form. A body with no part, an empty body and a body without the
  closing boundary were answered with 400 without a JSON body. A part without a
  file name, and a body that was no form (a JSON body, a URL-encoded form, raw
  bytes), were answered with 400 `badRequest`, "no file received". A quote or a
  CRLF in the file name was refused with 400 `invalidName`, an escaped quote with
  400 `invalidPath`, and a bare line feed with 400 without a JSON body. The name
  of the field, a wrong content type of the part and a missing one made no
  difference (200). A request with two files was answered with 200.
- Size. Files of 1, 2, 3 and 4 MiB, and of 2 MiB plus one byte, were taken. A
  file of 8 MiB, and one of 16 MiB, were refused with 413 `payloadTooLarge`, "body
  exceeds 8388608 bytes", and nothing was stored. A raw socket that sent bodies of
  16 and 64 MiB got the same clean 413, and the clock answered again afterwards.
  The sizes between 4 and 8 MiB were not tried.
- 409. An upload under the name of a melody, a rename to the name of a melody and
  a melody saved under the name of a file were all answered with 409 `nameTaken`,
  "name taken". The answer to the rename had the field `to`. Nothing was stored or
  changed.
- Rename. A file was renamed (200). The same name for a file that was there was
  answered with 200 and changed nothing, and for a name that was not there with
  404. An unknown source: 404 `notFound`, "no such MP3". A target that a file had:
  409 `nameTaken`, field `to`, also a target that differed only in case. A change
  of the case alone worked. A name that does not match, a name with `.mp3` and a
  name of 33 characters: 400 `invalidName` with the field `from` or `to`; a
  missing key had the field of that key. A body that is no object, a number
  as a name and `null`: 400 `invalidJson`. A key besides `from` and `to` was
  ignored, and the content type of the body made no difference.
- Delete. 200 for a file. A second delete, a name that was never there, a name in
  another case and the name of a melody: 404 `notFound`, "no such MP3". A name with
  `.mp3`, with a space or of 33 characters: 400 `invalidName`. `GET` and `POST` on
  the name were answered with 405 ("allowed: DELETE"); `PUT` and `DELETE` on
  `/api/v1/audio/mp3` with 405 ("allowed: GET, POST").
- 507 and 500. With the folder `/data/MP3` made read-only, a new file and a
  replacement were answered with 507 `insufficientStorage`, "write failed"; a
  rename with 500 `internalError`, "rename failed"; and a delete of a file that
  was there with 404 "no such MP3", while the file stayed in the list. After the
  rights were restored, uploads worked again.
- Repeated. With both clients, uploads from a path, from `bytes`, from a
  `bytearray` and from a `memoryview`, a replacement, a rename, a rename to the
  same name, a refused rename, a delete and a second delete, the 415 and the 413,
  were each tried ten times, with the same answers every time. The audio state
  was the same before and after.
- Not seen: anything on a clock, a full storage, and the order in which a body
  that is too large is answered while it is sent.

#### Files

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own. The
integration test `tests/integration/test_files.py` covers the round trips, the
415, 409, 413 and 401 answers, the colon, a name of 33 characters in `/MP3` and
the cleanup; the other facts were probed by hand. The output of the probes is
not part of the repository. Nothing was played. Nothing here was seen on a TC001
or a TC002. The hardware transport always refuses every request under
`/api/v1/files` that is not a `GET` or a `HEAD`, and passes a `GET` only with no
query or with `dir` set to exactly one of the four asset folders.

- List. An empty container answered
  `{"files":[],"usedBytes":16,"totalBytes":8388608}` with no other key. A file
  has `name`, without its folder, and `size`. The order was not sorted: three
  files uploaded as `c`, `a`, `b` were listed in that order. A folder that does
  not exist, one that is a file and a lower-case `/icons` gave 200 with an empty
  list; a listing of the script folder showed script files (`/SCRIPTS` the
  source of a script, the folder of a script its sounds). A folder inside the
  listed one was not reported, only its files, and could be listed by its own
  path. `ICONS` without a slash and `/ICONS/` gave the list of `/ICONS`. An
  empty `dir` and `/` listed the top folder, with two files that are no assets.
  Of two `dir` parameters the first counted, and other parameters were ignored.
  `..` as a segment or inside a name, `%2e%2e`, a backslash, a colon and every
  control character gave 400 `invalidPath`; a plus sign was a space, `%2B` a
  plus. A `dir` of 20000 characters made the clock close the connection without
  an answer, and one of 1000 characters was fine. `HEAD` was answered with 405,
  `OPTIONS` with 204 and a path with a slash at its end with 404.
- Upload, content. The folder decided, not the name, the type or the field: a
  GIF and a JPEG for `/ICONS` (checked by their first bytes, also `GIF89a`
  alone, and whatever the ending of the name, also none), RTTTL text for
  `/MELODIES`, lines of six hexadecimal digits for `/PALETTES` (a trailing line
  break, CRLF, an empty line, a `#` and lower case were taken) and an MP3 file
  for `/MP3`. A PNG, empty data, text, `FFF` for a palette and a WAV header were
  refused with 415 `unsupportedMediaType` and a message such as "expected GIF or
  JPEG"; a replacement that was refused left the old file in place.
- Upload, names. A name was taken with a space, `+`, `%`, `*`, a leading or a
  trailing dot, non-ASCII letters, an emoji and 200 characters. A quote and a
  control character were stored as `%22` and `%09`. A colon, two dots in a row
  and a backslash were refused with 400 `invalidPath`, "invalid filename", and
  so was an empty `dir` and a folder in another case. A name with a slash was
  taken and made a folder inside the folder. A name of `.` was answered with
  507. A name that started with a slash was the full path and `dir` was ignored.
  A part without a file name, and a body with no part, a JSON body and a form
  without a file gave 400 `badRequest`, "no file received". A `dir` that was
  left out meant `/ICONS`. Of two `dir` parameters the first counted.
- Upload, `/MP3`. A name of 1 and of 32 characters before the ending, with `-`,
  `_` and capitals, was taken. A name of 33 and of 34 characters, `.MP3`, a
  space, a dot inside, a second `.mp3`, a non-ASCII letter and a name without
  `.mp3` or with `.wav` were refused with 400 `invalidName`, "invalid file
  name". A file of this folder was listed by `GET /api/v1/audio/mp3`.
- Upload, several files and framing. A request with two files was answered with
  200, and with a refused file in it, with the status of that file; the files
  before it were stored, those after it were not. A body that was cut off, and a
  content type without a boundary, gave 400 without a JSON body.
- 409. A file `name.mp3` in `/MP3` and a file `name.txt` in `/MELODIES`, which
  is how `PUT /api/v1/audio/melodies/{name}` stores a melody, refused each other
  with 409 `nameTaken`, "name taken", in both directions and also against the
  routes of `audio`. A melody file without `.txt` and one called `name.mp3` took
  no conflict, and the first is not in `GET /api/v1/audio/melodies`.
- Size. Files of 1, 4, 6 and 7 MiB, and of 8 MiB less 1 KiB, were taken. Files
  of 8 MiB, of 8 MiB plus one byte and of 16 MiB were refused with 413
  `payloadTooLarge`, "body exceeds 8388608 bytes", and so were raw bodies of 9
  and 16 MiB on a socket; the clock answered again afterwards. A file of 4 MiB,
  one of 3 MiB and then one of 1 MiB were stored, the last was refused with 507
  `insufficientStorage`, "write failed", and one of 100 KiB was taken. A
  replacement of the file of 4 MiB by one of 4.5 MiB was taken with 7 MiB in
  use.
- Delete. 200 `{"ok":true}` for a file, also one in a folder inside the folder.
  A second delete and a name in another case gave 404 `notFound`, "file not
  found". A missing or empty `path`, `..`, a folder outside the four, a
  lower-case folder, no slash at the start, `//ICONS/x`, a control character, a
  backslash and a colon gave 400 `invalidPath`, "invalid path"; `/ICONS` alone
  gave 400, and `/ICONS/` and a folder inside it 404. A double slash between the
  folder and the name was taken as one (`/ICONS//x` deleted `/ICONS/x`). A plus
  sign in `path` was a space and `%2B` a plus; a file with a plus in its name
  was only found by `%2B`. Of two `path` parameters the first counted. A JSON
  body and a form that named an existing file were ignored. A melody and an MP3
  file that were deleted were gone from the lists of `audio`.
- 507. With the folder `/data/ICONS` made read-only, a new file and a
  replacement were answered with 507 `insufficientStorage`, "write failed", and
  a delete with 404 while the file stayed listed.
- Login. With `authEnabled` set, `GET`, `POST` and `DELETE` without or with
  wrong credentials were answered with 401 `unauthorized`. The 401 for a `POST`
  came at once, also for a body of 4 MiB and for one that was cut off, and
  nothing was stored; the upstream text says that it comes after the whole body
  was sent. With the credentials all three worked.
- Methods. `PUT` and `PATCH` were answered with 405, "allowed: GET, POST,
  DELETE", and with a multipart body with 415, "expected application/json".
- Upstream only, not seen: 403 in setup mode, that deleting an icon removes its
  link to the icon hub, and that a file may take the free storage less 1 MiB.
- Not seen: anything on a clock, and how a client ends an upload when the clock
  answers before the whole body was sent.

#### Download

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own. The
integration test `tests/integration/test_files_download.py` covers the round
trips of all four folders, the 404 for a missing file, the two lists of the
clock, the sound of a script and the 401; the other facts were probed by hand.
The output of the probes is not part of the repository. Nothing was played, and
nothing here was seen on a TC001 or a TC002. The hardware transport passes a
`GET` or a `HEAD` of one flat file of `/ICONS`, `/MELODIES` or `/PALETTES`, with
a raw path of exactly `/FOLDER/name` and no query, and refuses every other
request for a stored file, `/MP3`, `/SCRIPTS`, `/radio.json` and `/apploop.json`
included.

- Files. A GIF, a JPEG, a melody, a palette and an MP3 file that were uploaded
  were served with the same bytes, also below a folder that an upload with a
  `dir` of its own had made (`/ICONS/sub/x.gif`, `/ICONS/sub/deep/x.gif`,
  `/MELODIES/sub/x.txt`). A file of 7,335,936 bytes was served in a fraction of
  a second.
- Headers. The answer carried `Content-Length`, an `ETag` such as
  `"2b-6cb63f3b"` and `Cache-Control: no-cache`, and a content type by the
  ending of the name: `.gif` `image/gif`, `.jpg` `image/jpeg`, `.png`
  `image/png`, `.txt` `text/plain`, `.mp3` `audio/mpeg`, `.ax`, `.bin`, no ending
  and the two lists `application/octet-stream`. There was no `Content-Encoding`
  whether `Accept-Encoding` named `gzip`, `identity`, a list or `xz`, or was left
  out. An `If-None-Match` with the `ETag` was answered with 304 and an empty
  body; another value with 200.
- Names and paths. A missing file in each of the five folders, and `/ICONS/`,
  `/MELODIES/`, `/MP3/`, `/SCRIPTS/`, `/ICONS/sub` and `/ICONS/sub/`, gave 404
  `notFound`, "file not found", as did a slash behind a file, a backslash, a
  colon, a plus sign, `%20`, a non-ASCII letter, a tab, `*`, a lone `%` and a
  path of 1000 characters. `/ICONS`, `/SCRIPTS`, `/icons/a.gif`, `/mp3/x.mp3`,
  `/device.json`, `/APPLOOP.json` and `/Radio.json` gave 404 `notFound`, "unknown
  route". A `..` segment, `%2e%2e`, `..%2f` and `a..b` gave 404 "unknown route",
  and `%252e%252e` gave "file not found". A double slash, a `.` segment, `%61` for
  a letter and `%2F` for a slash reached the file. A query, also an empty one, was
  ignored. A `%0A` gave a 404 with an empty body, and a path of 20000 characters
  closed the connection with no answer.
- Methods. `HEAD` was answered with 404, `POST`, `PUT` and `DELETE` with 404
  "unknown route", and `OPTIONS` with 204; a body on a `GET` was ignored.
- Scripts. A script that was installed through the API was the file
  `/SCRIPTS/name.ax`, and its source was served with
  `application/octet-stream`. A sound that was uploaded to the script was served
  as `/SCRIPTS/name/sound.mp3` with the same bytes. `/SCRIPTS/name` and
  `/SCRIPTS/name/` gave 404, and so did the name of the script in another case.
- The two lists. `/radio.json` and `/apploop.json` gave 404 "file not found" on a
  clock that had never written them. After the stations were replaced,
  `/radio.json` gave 200 with `application/octet-stream` and a JSON object with
  one key, `stations`; an address with a user name and a password that was made up
  was stored as it was (checked as yes or no, the value is not kept). After an
  empty list it gave a JSON object with an empty list. `/apploop.json` gave 200
  with a JSON object with the keys `order` and `disabled` once the order of the
  apps was set.
- Empty files. An upload of empty content was refused with 415 in all four
  folders. A file of zero bytes that was made inside the data folder of the
  container, not by the API, was served with 200, `Content-Length: 0` and an empty
  body.
- Login. With `authEnabled` set, a download without or with wrong credentials was
  answered with 401 `unauthorized` and `WWW-Authenticate: Basic`, also for a
  missing file, `/radio.json`, `/apploop.json`, a script and `/ICONS`; with the
  credentials a file was served and a missing file gave 404.
- Upstream only, not seen: 403 in setup mode, that `/SCRIPTS/*`, `/apploop.json`
  and `/radio.json` are served only outside of the setup mode, and the content
  type for further endings.
- Not seen: anything on a clock, and any answer of a clock that compressed.

#### Icons

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own. The
integration test `tests/integration/test_icons.py` covers the round trip, the
404, 409 and 400 answers, the removal of a link by a delete, a link that stays
after an upload, the values that were stored as sent, the size of the body and
the 401; the other facts were probed by hand. The output of the probes is not
part of the repository. Nothing was played. Nothing here was seen on a TC001 or
a TC002. The hardware transport refuses every request under `/api/v1/icons`
that is not a `GET`, and passes a `GET` only of exactly `/api/v1/icons/origins`,
written as it is, with no query and no body.

- Links, read. A program without links answered
  `{"icons":[]}` with `Cache-Control: no-store`. A link has `name`, `hub`,
  `slug` and `sha256`. A `HEAD` gave 405. A query on the `GET` was ignored.
- Links, save. A `PUT` with the four values gave 200 `{"ok":true}` and the link
  was read back as sent. The same call again gave 200, and other values replaced
  the whole link. The icon had to exist: otherwise 404 `notFound` with the
  message `icon file not found`.
- Values that were taken, and stored as sent: a name of 1 to 32 letters, digits,
  underscores or hyphens with `.gif` or `.jpg`; a slug of 1 to 32 of `a-z`,
  `0-9`, `_` and `-`; a checksum of 64 lower-case hexadecimal digits; a hub that
  starts with `https://` and ends in `/icons/`, of at most 240 characters, also
  with a port, a path in front of `/icons/`, an upper-case host and an IPv4
  address. Nothing that was stored was changed by the clock.
- Values that were refused with 400 `invalidOrigin` and the message
  `invalid origin`: an upper-case or a mixed-case checksum, one of 63 or 65
  characters, one that is not hexadecimal, an empty one, one with a space or a
  line break and one with a prefix; a hub with `http`, without `/icons/` at its
  end, with a user name, a query, a fragment, a `%`, a `.` or `..` segment, a
  double slash, a space, an IPv6 address, an upper-case scheme or path, and one
  of 241 characters; an upper-case slug, an empty one, one of 33 characters and
  one with a dot, a space, a slash, `%` or a non-ASCII letter; a name with
  `.png`, `.jpeg`, `.GIF`, `x.y.gif`, a slash, `..`, a space or a non-ASCII
  letter, without an extension, and one of 33 characters.
- Body. An array, a string, a number, `null`, `{}`, an empty body, JSON that was
  cut off, one with trailing text, with a byte order mark or with invalid UTF-8,
  a missing key, a value that was no string and a key that appeared twice gave
  400 `invalidOrigin`. Unknown keys and trailing white space were taken. A
  `Content-Type` of `text/plain`, a form and `application/vnd.x+json` gave 415
  `unsupportedMediaType`; `application/json` with or without a charset, in any
  case, an empty one and none at all were taken.
- Size. A body of 1023 and of 1024 bytes was taken, one of 1025 bytes and above
  gave 413 `payloadTooLarge` with the message `over 1024 bytes`, also sent in
  chunks. The bytes count, not the characters: 755 bytes with 455 characters
  were taken and 1179 bytes with 667 characters were refused, and spaces after
  the object count as well.
- Links, remove. A `DELETE` with the name in the query value `name` gave 200 with
  a link, without one, and for an icon that does not exist. 400 `invalidName`
  with the message `invalid icon name` followed for `.png`, `.jpeg`, a name in
  upper case, with a slash, encoded or not, a space, `+`, `..`, `%`, a
  non-ASCII letter or a NUL, an empty name, a missing name, another parameter
  than `name`, a name of 33 characters and one without an extension. Of a
  repeated `name` the first one was used (the link stayed for
  `name=nope.gif&name=a.gif`, and was removed for `name=a.gif&name=x.png`), an extra parameter was ignored, and a
  JSON body without the query gave 400.
- Rename. A rename gave 200 `{"ok":true}`, also to the same name, and the link
  moved with the icon. A missing icon gave 404 `notFound` with the message
  `icon not found`. A name that exists gave 409 `nameTaken` with the message
  `name taken` and the field `to`; the same was answered when only an icon with
  the same name part and the other extension existed, and nothing changed, links
  included. A changed extension gave 400 `invalidName` with the message
  `extension must stay` and the field `to`. A name of 33 characters, with a dot
  in the name part, a space, a slash, `..`, an extension in upper case or no
  name part gave 400 `invalidName`, `invalid icon name`, with the field `to`
  (`from` for the first name). A body that was no object, was empty or had a
  value that was no string gave 400 `invalidJson`; `{}` and a missing key gave
  `invalidName` with the field of the missing name. Unknown keys, any
  `Content-Type` and bodies of 1024 bytes to 70000 bytes were taken. A change of
  the case alone was taken. A `PUT`, a `GET` and a `DELETE` gave 405 with
  `allowed: POST`.
- Methods on the links. A `POST` and a `PATCH` gave 405 with
  `allowed: GET, PUT, DELETE`. `/api/v1/icons`, a path with a slash behind
  `origins` and a name in another case gave 404 `unknown route`.
- Files. A file that was uploaded over a linked icon kept the link with its old
  checksum. Deleting the file removed the link, and a file of the same name that
  was uploaded later had none. Links were still there after a restart of the
  program, which keeps them in `/data/config/icon-origins.json`.
- Storage. With the folder `config` that was not writable, a save, a remove of an
  existing link and a rename of a linked icon gave 500 `storageError` with the
  message `save failed`, the links stayed as they were, and `files.delete` of a
  linked icon gave 500 `storageError` and left the icon. A remove for an icon
  without a link and a rename of an unlinked icon still worked. With `/ICONS`
  that was not writable, a rename gave 500 `internalError` with the message
  `rename failed` and the icon kept its name and its link. A store file that was
  damaged or empty gave 500 `storageError` with the message `read failed` for a
  read and a save, also after a restart, and a missing store file read as an
  empty list.
- Login. With a login set, all four routes gave 401 `unauthorized` with
  `WWW-Authenticate: Basic`, before the body was looked at, for missing and for
  wrong credentials, and worked with the right ones.
- Upstream only, not seen: 403 in setup mode, 507 for 64 links or 16 KiB, that
  the list holds at most 64 links and leaves out links of icons that no longer
  exist, and anything about apps or notifications that use a renamed icon.
- Not seen: anything on a clock, and how much concurrent requests change.

#### Waiting for the clock

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked
by `tests/integration/test_device_online.py`. The output of the probes is not
part of the repository. Nothing here was seen on a TC001 or a TC002.

- The route. `GET /version` answered 200 with the content type `text/plain` and
  the body `1.3.0`, without a line break at the end (5 bytes), which is the version
  that `GET /api/v1/version` gave. An answer took 5 to 50 milliseconds.
- The login. With the login on, `/version` was not exempt: it answered 401, code
  `unauthorized`, with the header `WWW-Authenticate: Basic realm="AWTRIX NG"`,
  without credentials and with a wrong password, and 200 with the right ones. A
  `PUT` to `/api/v1/system` with only `authUser` and `authPass` left the login
  off; it was on once `authEnabled` was true as well.
- A restart of the container (`docker restart`, also with `-t 0`). The old
  process answered for about 30 to 80 milliseconds. Then requests failed for about
  0.12 to 0.16 seconds, first with the connection closed without an answer, then with the
  connection refused, and the first answer came about 0.2 seconds after the
  command started. Nothing hung and nothing timed out. The first answer was
  complete: `/version`, `/api/v1/capabilities`, `/api/v1/device` and
  `/api/v1/version` all answered at that moment. `RestartCount` of the container
  stayed 0, as Docker did not count it as a restart of the policy.
- An empty answer. In the time in which the old process shut down, an answer 200
  without a body and without a content type was seen on `/version` and on two
  other routes, in four of six restarts of the probes. None was seen after a
  restart, and none in the two probes of a reset.
- A refused port. With the container stopped, every request was refused at once
  (4 to 12 milliseconds), also through the proxy of Docker Desktop.
- `docker kill` with the policy `unless-stopped` did not start the container
  again. A reset (`POST /api/v1/settings/reset`) was answered, the first request
  after it failed about 17 milliseconds later with the connection closed, the
  connection was refused from about 0.12 seconds, and the first answer came about
  0.2 seconds after the reset. `RestartCount` was 1.
- Noticing a restart. A call of `wait_until_online` with `wait_for_offline` of 5
  seconds and a `docker restart` started at the same time returned after about
  0.2 seconds in five of five runs with an `interval` of 0.05 (0.21 seconds) and
  in five of five with 0.1 (0.25 to 0.27 seconds). With an `interval` of 1 it
  returned after about 5 seconds in five of five runs, so no attempt fell into the
  time in which the program was gone.
- Not seen: anything on a clock, how long a restart of a clock takes, and whether
  the uptime of a TC002 starts again with the service. For the TC002 the installer
  of the firmware reads the uptime from `/proc/uptime`, which is that of the
  kernel, so it is not expected to.

#### Source and install

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked
by `tests/integration/test_scripts.py`. The output of the probes is not part of
the repository. Nothing here was seen on a TC001 or a TC002, and no probe played
a sound: the scripts drew once.

- Names. 1 and 32 characters of `A-Za-z0-9_-` were taken for a `PUT` and a `GET`.
  For a `PUT`, a name of 33 characters, with a space, a `%2F`, a `+` or a
  non-ASCII character, and one such as `name.x` with a dot inside were refused
  with 400, code `invalidName`, field `name` (a `GET` of `name.x` too).
  `active`, `next`, `previous` and `order` were refused the same way for both
  methods. A `PUT` to `/api/v1/apps/script/`, which is what an empty name and a
  `.` (resolved by the HTTP client) came to, gave 415, `expected
  application/json`, and a `%0A` in a name gave 404 with an empty body. Names are case
  sensitive: `Foo` and `foo` were two scripts, and `Active` and `time` were
  taken. `Time` and `Date` were refused with 422, code `validationFailed`,
  message `'Time' is a built-in app`, field `name`, and a `GET` of `Time` gave
  404. A `GET` of `/api/v1/apps/script/` gave 400 `invalidName`, and one of
  `/api/v1/apps/script` gave 405 with `allowed: DELETE`.
- A missing script. `GET` answered 404, code `notFound`, message `no such script`.
- The answer to `GET`. 200, `Content-Type: text/plain` without a charset, and the
  bytes that were installed. `HEAD` gave 405, and `POST`, `PATCH` and `DELETE`
  gave 405 with `allowed: GET, PUT`. A header `X-HTTP-Method-Override` on a `POST`
  gave 400, code `invalidMethodOverride`.
- The answer to `PUT`. 200 with `{"ok":true,"name":"X","error":null}` for a
  script that started. A script that did not compile was stored all the same and
  answered with 200 and an `error`, and a new `PUT` over it with a good source
  gave `error: null`. A good script that was replaced by a bad one was replaced
  and answered with an `error`.
- The shape of the error. A compile error had `message` and `line` and no `hook`
  (`syntax_error: expected ')' before 'end'`, line 3). An error in `setup` had
  `message`, `line` and `hook` `setup` (`attribute_error: 'nil' value has no
  method 'nothing'`, line 4). A `raise` at the top had `message` and `line`
  (`boom_top: msg`, line 1). A source without a final `return` had `message`
  only (`script must end with 'return YourApp()'`). `GET /api/v1/apps` showed the
  same `error` under the script. An error in `draw` was not seen before the
  script was shown. The `message` can hold the token of the source that the
  clock failed on: the answer to a source of 1 KiB with one long token held it,
  and the answer to one of 8 MiB was as large as the source.
- The source of a script is stored as it was sent. These came back identical:
  ASCII with and without a newline at the end, accents, characters outside the
  BMP, a byte order mark, CRLF, a lone CR, a tab, a NUL, a mix of line breaks and
  blank lines at the end. A source that is no UTF-8 (the bytes `\xff\xfe` after a
  `--`, which is no comment in Berry, and a gzip file that was sent without a
  coding) was stored and returned as it was, and answered with an `error`
  (`stray '\255'` and `stray '\31'`, line 1).
- A byte order mark. A source that starts with a byte order mark, even a good
  one, or that is only a byte order mark, was stored and answered with a syntax
  error (`stray '\239' in program`, line 1).
- An empty body was refused with 422, code `validationFailed`, message `body must
  be the script`, field `source`, and nothing was stored. A body of spaces, of a
  newline, of CRLF or of a NUL was stored and answered with `message` only; a
  source of one line `-- nothing` was stored with a syntax error, as `--` is no
  comment in Berry.
- The type of the request. Without a `Content-Type`, with `text/plain` with a
  charset of `iso-8859-1`, `application/json`, `application/octet-stream`,
  `application/x-www-form-urlencoded`, `text/x-berry`, an empty value and a
  nonsense value, the same source was taken and stored. `multipart/form-data`
  was refused with 400 and an empty body. A `Content-Encoding` of `gzip`,
  `deflate` or `br` was refused with 415 and an empty body, which is no JSON;
  `identity` was taken.
- Sizes. Sources of 1 KiB to 8 MiB (8388608 bytes) were taken and returned
  identical, and 60 sources of about 200 KB were taken one after the other.
  16 MiB was refused with 413, code `payloadTooLarge`, message `body exceeds
  8388608 bytes`.
- Storage in use. Four scripts of 3 MiB, with a comment as the filler and a valid
  end, were all answered with 200 and `error: null`, listed as apps, with no
  `error` in `GET /api/v1/apps`, and a `GET` of each answered 200, but
  `/SCRIPTS` held the first two only. Four scripts of 4 MiB were answered the
  same way with 200 and `error: null` and listed as apps; the first was on disk
  and readable, the second was readable but not on disk, and a `GET` of the third
  and the fourth gave 404. No 507 was seen.
- A module. A source whose first line was `# @module` was listed with the origin
  `module` and the import name, and the answer to the `PUT` had `error: null`,
  also for a module of 53 bytes that did not compile (`# @module`, then `class
  Helper`, `  def hi(`, `end` and `return Helper()`, one on each line).
- Scripting switched off. `PUT /api/v1/system` with `scriptingEnabled: false` took
  effect only after a restart of the container. Before it, a `PUT` still
  compiled and reported errors. After it, `GET` answered, and a `PUT` stored the
  source and answered `error: null` also for a source that did not compile; the
  apps of the scripts were listed with `enabled` and `inLoop` false.
- The login. With the login on, `GET` and `PUT` answered 401, code `unauthorized`,
  message `authentication required`, with the header `WWW-Authenticate: Basic
  realm="AWTRIX NG"`, without credentials and with a wrong password, and worked
  with the right ones.
- Removing. `DELETE /api/v1/apps/{name}` removed the app and its file in
  `/SCRIPTS`; nothing of the tests was left in `/api/v1/apps` or in `/SCRIPTS`.
- Upstream documentation, not seen here: 403 (`forbidden`) in setup mode for the
  installation; 409 `scriptsOnHost` for clocks whose scripts run on a script
  host; 503 (`unavailable`, `no scripting`) for firmware without scripting, and
  503 when busy; 507 (`insufficientStorage`) for a script that does not fit into
  the memory, with five messages that depend on the platform; and the same limits
  of memory for the installation on the clocks, which are lower than the 8 MiB
  seen here. The paths of the script host were not probed.
- Not seen: anything on a clock, a 507, a 403 and a script that runs for a long
  time.

#### Conditional update

Seen on `awtrix-linux` 1.3.0 with probes in a container of its own, and partly
checked by `tests/integration/test_scripts.py`: the capability, the creation, the
update with a source that was read (also with CRLF, a lone CR, a tab, a byte
order mark, a NUL and characters outside the BMP), the conflicts, the rollback of
a source that does not compile, the missing script and the kept disabled state.
The rest was seen by the probes only, and their output is not part of the
repository. Nothing here was seen on a TC001 or a TC002, and no probe played a
sound: the scripts drew once. The route is `PUT
/api/v1/apps/script-update/{name}`, and the capability `scriptUpdates` was true.

- The body. A JSON object with `expected_source`, a string or `null`, and
  `source`, a string. Both keys were needed: a body without one of them, a body
  that was `[]`, `"x"`, `null`, `5` or `{}`, and one whose `source` or
  `expected_source` was no string (`null` for `source`, a number, `true`, an
  array or an object) were refused with 422, code `validationFailed`, message
  `invalid source or expected_source`, without a field. Extra keys were taken,
  and so was a body with `source` before `expected_source`. A key that was given
  twice counted with its last value. Malformed JSON, an empty body and text after
  the object were refused with 400, code `invalidJson`, message `invalid JSON`.
- The success. 200 with `{"ok":true}` and `Content-Type: application/json`, for
  a replacement whose `expected_source` matched and for `null` on a name that did
  not exist. The script was listed with the origin `script` and `error: null`. A
  script that was disabled before the update was still disabled and out of the
  loop after it.
- A conflict. 409 with `{"error":{"code":"scriptChanged","message":"script
  changed"}}` and no field, for a source that had changed since it was read, for
  one that was read before an earlier update, for any other text, and for `null`
  on a name that existed. The stored source was the same after each of them.
- A script that does not exist. A string as `expected_source` was answered with
  404, code `notFound`, message `not found`, which is not the `no such script` of
  the `GET`. A string as `expected_source` for `Time` or `Date` was answered with
  404 too, while `null` for them was refused with 422, message `'Time' is a
  built-in app`, field `name`. `time` was taken as a name.
- The compare. It was byte for byte. A source with a newline at the end, one
  without, with CRLF, with a lone CR, with a tab, with a byte order mark, with a
  NUL and with characters outside the BMP was stored, and the text that `GET`
  returned for it was taken as `expected_source` and replaced it. The same text
  without the CRLF, without the byte order mark, with a newline added or with the
  last newline removed was a conflict. `expected_source` bytes that were no UTF-8
  were a conflict, not a 400. A source that was identical to the stored one,
  also one that did not compile, was answered with 200, and the app kept its
  `error`.
- A source that did not work. For a script that existed, a source that did not
  compile was refused with 422, code `validationFailed`, and a message such as
  `syntax_error: expected ')' before 'end'; old version restored`. A source
  with an undeclared name in `setup` was refused in the same way
  (`syntax_error: 'nosuchthing' undeclared (first use in this function); old
  version restored`); no error that only appears when a hook runs was seen. A
  source without a final `return`, one of whitespace and one that was a comment
  were refused with `script must end with 'return YourApp()'` and `; old version
  restored`. An empty source was refused with `invalid source or
  expected_source`. None of these answers had a line, a hook or a field, except
  the name of a built-in app. After each of them, `GET` returned the old source
  and `GET /api/v1/apps` listed the script with `error: null`. For a name that
  did not exist, the same sources were refused without the suffix, nothing was
  stored, and `GET` answered 404.
- A script that had an error. Replacing a script that did not compile (installed
  with `PUT /api/v1/apps/script/{name}`) with a good source was answered with 200
  and cleared the `error`. Replacing it with another source that did not compile
  was refused with 422 and the message ended with `old version kept, restart`; the
  old source and its `error` stayed.
- The names. 1 and 32 characters of `A-Za-z0-9_-` were taken, as were `-` and
  `_`, and `Foo` and `foo` were two scripts. A name of 33 characters, with a
  space, a `%2F`, a `%00` or a non-ASCII character, one with a dot inside,
  `active`, `next`, `previous` and `order`, a trailing slash and an empty name
  were refused with 400, code `invalidName`, message `invalid name`, field
  `name`. A query string was ignored. A `.` and a `..`, which the HTTP client
  resolved, gave 405 for the other routes they came to.
- The type of the request. Without a `Content-Type`, with `text/plain`,
  `application/json`, `application/json; charset=utf-8`,
  `application/x-www-form-urlencoded` and `application/octet-stream`, the body
  was taken. `multipart/form-data` was refused with 400 and an empty body.
- The size. The whole body counts, with both texts and the JSON around them.
  Bodies of 64 KiB, 1 MiB and 4 MiB were taken. Bodies of 8388609 bytes, of
  8388709 bytes and of 16 MiB were refused with 413, code `payloadTooLarge`,
  message `body exceeds 8388608 bytes`, and nothing was stored. A body of
  8388509 bytes was answered with 200, and `GET` returned the script, but
  `/SCRIPTS` held no file for it, as was seen for the installation near the
  limit. A small script was replaced by one of 1 MiB, and that one by a small
  script with its 1 MiB as `expected_source`. No 507 was seen.
- Two requests at once. Two threads that sent the same `expected_source` with
  different sources were answered with one 200 and one 409 in each of 5 rounds,
  and two that created the same name with `null` in each of 3 rounds.
- Scripting switched off. After a restart of the container with
  `scriptingEnabled: false`, every update, also for a name that existed and for
  a body that was refused otherwise, was answered with 503, code `unavailable`,
  message `scripting is off`, while a `GET` of the source and a `PUT` of the
  installation worked. A name that was refused was answered with 400 first.
  Before the restart, the update still worked with the setting off.
- The login. With the login on, a request without credentials and one with a
  wrong password were answered with 401, code `unauthorized`, and the header
  `WWW-Authenticate: Basic realm="AWTRIX NG"`; the right credentials were taken.
- The methods. `GET`, `POST`, `DELETE` and `PATCH` were answered with 405 and
  `allowed: PUT`, `HEAD` with 405 and an empty body, and `OPTIONS` with 204.
- Upstream documentation, not seen here: 409 `scriptsOnHost` for clocks whose
  scripts run on a script host (the documentation of this route names
  `scriptChanged` only), 507 for a script that does not fit into the memory, and
  503 when the clock is busy. A busy 503 was never seen on this route. Not seen:
  anything on a clock, and an error that only appears after the update, which
  the documentation says is reported in the script log.

#### Script settings

Seen on `awtrix-linux` 1.3.0 with probes in a container of its own, and partly
checked by `tests/integration/test_scripts.py`: the six types, a change of one
setting with the others kept, the restart, the limits of numbers, the step, the
colors, the all-or-nothing refusal, a script without settings, the names, a
restart that fails in `setup`, the warnings, more than 12 settings, the length of a key and a text in UTF-8. The rest
was seen by the probes only, and their output is not part of the repository.
Nothing here was seen on a TC001 or a TC002, and no probe played a sound. The
routes are `GET` and `PATCH /api/v1/apps/{name}/config`, with one segment as the
name; the settings of a built-in app are at `/api/v1/apps/builtin/{name}/config`.

- The read. 200 with `{"name":..., "fields":[...], "warnings":[...]}`. The keys
  of a field came in this order, without the ones that the header did not give:
  `key`, `type`, `label`, `help`, `unit`, `group`, `hint`, `min`, `max`, `step`,
  `maxlen`, `options`, `default`, `value`. A script without `@config` lines was
  answered with 200 and `"fields":[]`, and so was a script that did not compile,
  with the settings of its header. The `GET` never restarted the script.
- The values. A number was `15`, a number that was set to a large or fractional
  value came back as a float (`2147483647.0`), a color was a number, and a
  setting without a `default=` had `false`, `""` or `0` as its default. A slider
  without limits listed `min` 0 and `max` 100. A script that stored a value of
  its own was listed with that value, also if it was beyond the limits.
- The warnings. A line that could not be read was skipped and listed as `line N:`
  and the reason: `bad: unknown type ''`, `'1bad' is not a usable key`,
  `weird: unknown type 'gizmo'`, `sel: select needs options`, `num: default is
  not a number`, `'dup' is declared twice`, `'kkkk...' is not a usable key` for a
  key of 25, 32, 33 and 34 characters, and `clr: default is not a colour`. A setting with a
  default that could not be read was listed with `0`.
- The length of a key. A key of 1 and of 24 characters was a setting, and could be
  changed. A key of 25 characters or more was not read from the header, so a
  script that had only such a key was answered with 200 and no fields, and a
  `PATCH` of that key was answered with 422, message `no settings`, and for a
  script that had another setting with 422, message `unknown setting`.
- No limits of 12. 14 settings and a `select` with 14 options were listed, and a
  change of the fourteenth setting worked.
- The change. 200 with `{"ok":true,"name":"x","error":null}`, the answer of an
  installation. Every successful change started the script again: a script that
  counted its starts in its store went up by 1 for each of them, also for `{}` and
  for a value that was the same. A refused change did not start it, and a
  `GET` did not either. What the script stored stayed. A script that failed
  after the restart was answered with 200 and an `error`: `{"message":"attribute_error:
  'nil' value has no method 'foo'","line":11,"hook":"setup"}`, which `GET
  /api/v1/apps` listed as well. A later change that made it work cleared the
  `error`. A counter in an object of the script, which it raised in `draw`, was at
  126 and at 252 before a change and at 1 right after it, so what the script held
  in memory was gone.
- The body. A key given twice counted with its last value. `{}` was answered
  with 200 and a restart for a script with settings, and with 422, message `no
  settings`, for one without. An empty body was answered with 422, code
  `validationFailed`, message `body required`, also with scripting off. `[]`, a
  string, a number, `null` and `true` were answered with 422, message `expected an
  object`. Malformed JSON, `NaN`, `Infinity`, an unquoted key and bytes that were no
  JSON were answered with 400, code `invalidJson`, message `invalid JSON`. `1e999`
  was answered with 422, message `every: expected a number`.
- The 422. All have code `validationFailed` and a `field` that is the key,
  except where noted. A key that the script did not declare: message `unknown
  setting`, which also held for `a.b`, `WHO`, `who ` and `hint`, and for `""` with
  no field. A wrong type: `who: expected a string` (a number, `true`, `null`, an
  array, an object), `on: expected true or false` (`"yes"`, `1`, `null`),
  `every: expected a number` (`"5"`, `true`, `null`, an array) and `mode: expected
  a string`. A `select` value that was not offered, also in another case or
  empty: `mode: not an option`. A text beyond `maxlen`, counted in characters
  (8 times `ä` was taken): `who: longer than 8 characters`; beyond 256 without a
  `maxlen`: `t: longer than 256 characters`. A color that was no color:
  `tint: expected a color` for `1.5`, `12.0`, `true`, `null`, `"red"`, `""`,
  `"#GG0000"`, `"0xFF0000"`, a text of 8 digits and a list of two. With two keys
  of which one was refused, the answer named the refused one and nothing was
  changed.
- The limits. A number below `min` or above `max` was answered with 200 and set
  to the nearest limit, for `-5`, `0`, `61`, `1000000`, `10**15`, `10**30` and
  `1e308`. `7` and `7.5` were kept for a `step` of 5, `3.0` was kept as `3`,
  and `0.5` was set to `1`. A number setting without limits kept `-5`, `1.5`,
  `2147483648`, `10**30` and `1e300`, and about ten significant digits
  (`123456789.123` came back as `123456789.1`, `9007199254740992` as
  `9007199255000000.0`).
- The colors. A number from 0 to 16777215, `"#RRGGBB"` in either case, `"#RGB"`,
  `"RRGGBB"`, `[r, g, b]` and `["HSV", h, s, v]` were taken and listed as the
  number of the color (`"#00ff00"` as 65280, `["HSV",120,100,100]` as 65280).
  `"255"` was read as `#225555`. A whole number beyond that range was answered
  with 200 and changed without a sign: 16777216, 4294967296 and -1 became 0, and
  4294967295 became 16777215.
- The text. A text with a newline, a NUL (`\u0000`), a character outside the BMP,
  a backslash and a quote was kept as it was.
- The names. A name of 1 to 32 characters of `A-Za-z0-9_-` was taken, and a
  script named `builtin` had its settings at `/api/v1/apps/builtin/config`. A name
  of 33 characters, with a space or a `%2F`, with a dot inside, non-ASCII and
  `active`, `next`, `previous` and `order` were answered with 400, code
  `invalidName`, message `invalid name`, field `name`. A name that was no script,
  such as `Time`, `Date`, a missing one and one in another case, was answered with
  404, code `notFound`, message `no such script`, with the field `name` for the
  `PATCH` only. `builtin%2Fx` was answered with 404, message `no such app`.
- The type of the request. Without a `Content-Type`, `application/json`,
  `application/json; charset=utf-8`, `APPLICATION/JSON` and `application/json;`
  were taken. `text/plain`, `application/x-www-form-urlencoded` and
  `application/jsonx` were answered with 415, code `unsupportedMediaType`,
  message `expected application/json`.
- The size. A text of 64 KiB and of 1 MiB was answered with 422 for being too
  long, and a body of 8388608 bytes was read like any other. A body of 8388609
  bytes and one of 8388619 bytes were answered with 413, code `payloadTooLarge`,
  message `body exceeds 8388608 bytes`. 2000 keys were answered with 422 for the
  first one.
- Two requests at once. Two `PATCH` were both answered with 200, and the value
  of one of them stayed.
- Scripting switched off. After a restart of the container with
  `scriptingEnabled: false`, the `GET` of a script worked, and a `PATCH` was
  answered with 503, code `unavailable`, message `scripting is off`, also for a
  key that was not declared, while an empty body was still answered with 422 and
  a name that did not exist with 404 for the `GET`. Before the restart the
  `PATCH` worked.
- The login. With the login on, a request without credentials and one with a
  wrong password were answered with 401, code `unauthorized`, and the header
  `WWW-Authenticate: Basic realm="AWTRIX NG"`, for the `GET` and the `PATCH`; the
  right credentials were taken.
- The methods. `POST`, `PUT` and `DELETE` were answered with 405 and `allowed:
  GET, PATCH`, `HEAD` with 405 and an empty body, and `OPTIONS` with 204.
- Upstream documentation, not seen here: 403 for a clock in setup mode, 507 for
  not enough memory, 409 `scriptsOnHost` for clocks whose scripts run on a script
  host, 503 `unavailable` with the message `no scripting` for a build without a
  scripting platform, and 503 `serviceBusy` with `Retry-After: 2` while a script
  waits for a web request. The documentation says that settings are limited to 12;
  this limit was not seen, as 14 were listed. The documentation also says that a
  removed `@config` line deletes the stored value; this was not tried. Not seen:
  anything on a clock.

#### Script data and shared values

Seen on `awtrix-linux` 1.3.0 with probes in a container of its own, and partly
checked by `tests/integration/test_scripts.py`: the stored types, the empty data,
the change of keys with the others kept, the removal of a key, the restart, a
nested mapping that is replaced, text outside of the first plane, a restart that
fails in `setup`, the names, a key that is a setting, and the shared values with
their types, age, order and what drops them. The rest was seen by the probes
only, and their output is not part of the repository. Nothing here was seen on a
TC001 or a TC002, and no probe played a sound. The routes are `GET` and `PATCH
/api/v1/apps/{name}/data`, with one segment as the name, and `GET
/api/v1/scripts/shared`.

- The read. 200 with one JSON object. A script that stored nothing, and one that
  did not compile, were answered with `{}`. The settings of the script were not in
  it, and a key that the script cleared with `store.set(key, nil)` was gone, while
  a nil inside a list or a mapping stayed `null`. The keys came in no order that
  matches the order of writing. The types stayed: whole numbers, floats, `true`,
  `false`, texts (also `""` and characters outside of the first plane), lists,
  mappings, nested ones and empty ones. A script named `builtin` or `data` had its
  own data under its name. The data was kept after a restart of the container.
- The floats. A float came back with 6 significant digits (`123456789.125` as
  `1.23457e+08`, `3.14159265...` as `3.14159`). `2.0` came back as `2`. `-0.0`
  came back as `-0`, and as `0` once the script had been restarted. `1e-300` was
  stored as `0`. A float of 3.5e38 and more (also `1e39`, `1e300` and `1e400`) was
  not stored, and a key that was stored before was removed. `1e38` was kept.
  The threshold was tried more closely: `3.4e38`, `3.40282346e38`,
  `3.4028234663852886e38` and `3.4028235e38` were kept (as `3.4e+38` and
  `3.40282e+38`), and `3.45e38` and `3.5e38` were not stored. The same held for
  the negative numbers, and for the literals that a script gave to `shared.set`
  (`3.4028235e38` was kept as `real`, `3.45e38` and `3.5e38` gave `real` with
  `null`). `NaN`, `Infinity` and `-Infinity` as JSON were answered with 400.
- The whole numbers. Numbers up to the range of 64 bits (-2**63 to 2**63 - 1) were
  kept exactly. `123456789012345678901234567890` came back as
  `-4362896299872285998`, `2**64` as `0` and `2**63` as `-2**63`, all with 200.
- The change. 200 with `{"ok":true,"name":"x","error":null}`, the answer of an
  installation. A key that was given was set, and added if it was not there. A
  value of `null` removed the key, and a key that was not there was a restart and
  nothing else. Keys that were not given were kept. A nested mapping replaced the
  stored one (`{"b":3}` after `{"a":1,"b":2}` left `{"b":3}`), and a `null` inside
  it stayed a `null`. A key given twice counted with its last value. Every
  successful change started the script again: a script that counted its starts in
  its store went up by 1 for each of them, also for `{}` and for a key that was
  not there, and `init` read the value that had just been written. A refused
  change did not start it. A script that failed after the restart was answered
  with 200 and an `error` with `message`, `line` and the `hook` `setup`, the
  values were saved, `GET /api/v1/apps` listed the error, and a later change that
  made it work cleared it. What the script shared was dropped by the restart.
- The keys. Every key that was tried was taken and kept flat: the empty one, 1,
  24, 25, 32, 64, 256 and 1024 characters, spaces, dots (`a.b` was one key),
  hyphens, non-ASCII, a leading digit, emoji, a tab, a slash, a quote, a
  backslash, `__proto__` and a key that the script writes itself.
- The text. A character outside of the first plane was stored as it was sent in
  UTF-8. Sent as the escape of its two halves (`\ud83d\ude00`) or as one half, it
  was stored as replacement characters. Bytes that were no UTF-8 were taken. A
  text with a NUL (`\u0000`) was answered with 200 and **all the data of the
  script was gone** afterwards.
- The body. `{}` was answered with 200 and a restart. An empty body was answered
  with 422, code `validationFailed`, message `body required`, also with scripting
  off. `[]`, `null`, a number and a string were answered with 422, message
  `expected an object`. Malformed JSON, trailing text, a byte order mark, single
  quotes and a trailing comma were answered with 400, code `invalidJson`, message
  `invalid JSON`. Without a `Content-Type`, `application/json`, with a charset and
  in capitals were taken, and `text/plain`, `application/merge-patch+json` and
  `application/x-www-form-urlencoded` were answered with 415, code
  `unsupportedMediaType`, message `expected application/json`.
- A key that is a setting. A body with a key that the script declared as a
  setting was answered with 422, code `validationFailed`, message `'who' is a
  setting; use /config`, field the key. With another key in the same body,
  nothing was written and the script was not restarted.
- The nesting. A list in 15 levels and a mapping in 14 were taken, and one level
  more was answered with 400, code `invalidJson`. A list of 100 or 1000 levels was
  answered with 400.
- The size. Bodies of 1 KiB, 64 KiB, 70 KiB and 1 MiB were taken. The bodies of
  8388607 and of 8388608 bytes were answered with 200, and a body of 8388609
  bytes and more with 413, code `payloadTooLarge`, message `body exceeds 8388608
  bytes`. The value in the three bodies at that edge was not stored in any of
  them, also in the two that were answered with 200, which is above the 7 MiB
  that the data kept. The library refuses a body above the limit of the platform
  before a request is sent: 8192 bytes for `esp32` and `esp32s3`, 2 MiB for the
  other platforms but `linux`, and none for `linux`, which answers 413 itself
  above 8 MiB. The figures of 8 MiB and 7 MiB are what `awtrix-linux` did, and
  they are no limits of a clock. 100, 1000 and 5000 keys were taken. With about
  7 MiB of data (seven values of 1 MiB), a further value of 1 MiB was answered
  with 200 and **was not stored**, and the same for the five that followed; the
  data kept the seven. No 507 was seen. A change that removed the values made
  room again.
- Two requests at once. Two `PATCH` with different keys were both answered with
  200, and both keys were stored.
- The names.
  - A script that did not exist, `Time`, `Date` and one in another case were
    answered with 404, code `notFound`, message `no such script`.
  - The `PATCH` gave the field `name` with it, the `GET` did not.
  - A name of 33 characters, one with a space, and the paths `/data/` and
    `/datax` were answered with 400, code `invalidName`.
- Scripting switched off. After a restart of the container with
  `scriptingEnabled: false`, the `GET` of the data still answered 200 with the
  stored data, and the `PATCH` was answered with 503, code `unavailable`, message
  `scripting is off`, while an empty body was still answered with 422. The data was
  there when scripting was switched on again.
- The login.
  - With the login on, a request without credentials and one with a wrong
    password were answered with 401, code `unauthorized`.
  - This held for the `GET` and the `PATCH` of the data and for the shared values.
  - The right credentials were taken.
- The methods. The data route answered `POST`, `PUT` and `DELETE` with 405 and
  `allowed: GET, PATCH`, `HEAD` with 405 and an empty body, and `OPTIONS` with 204.
  The route of the shared values answered `POST`, `PUT`, `PATCH`, `DELETE` and
  `HEAD` with 405 and `allowed: GET`.
- The shared values. 200 with a list, `[]` when nothing was shared. An entry has
  `owner`, `key`, `type`, `value` and `ageMs`, which is a whole number and grew
  with the time. The types `int`, `real`, `bool` and `string` were all seen. A
  float with no fraction (`2.0`) was `real` with the value `2`, a float that does
  not fit in 32 bits (`1e300`) and an infinity were `real` with `null`, and
  `-0.0` was `-0`. A whole number up to 64 bits (`9007199254740993`) was an
  `int`.
  - The order. The list was sorted by owner and then by key, in the order of the
    bytes of the text. An owner with a capital letter came before every owner in
    small letters, and `_` and digits were placed by their bytes as well.
  - The keys. Only a key of 1 to 24 characters of `A-Za-z0-9_-` and a single
    value was taken. `shared.set` of the script answered `false` for a list, a
    mapping, a dot, a space, an empty key and a key of 25 characters. 300 keys
    and a text of 10000 characters were taken.
  - Removing and restarting. A value that a script shared was gone when the
    script was removed. It was gone after the script was installed again or
    changed by a `PATCH` of its data, and shared again only if the script shares
    it when it starts: a value that it shared in `setup` only when a key was
    missing stayed gone. A change of the settings dropped the values and shared
    them again, with the age of a new write.
  - A restart of the container. Nothing was shared afterwards, while the data of
    the scripts was kept.
  - Scripting switched off. After a restart, the route answered 503, code
    `unavailable`, message `no scripting`.
  - Other routes. `/api/v1/scripts` and `/api/v1/scripts/shared/` were answered
    with 404, message `unknown route`.
- Upstream documentation, not seen here, and not seen on a clock:
  - 403 `forbidden` for a clock in setup mode.
  - 507 `insufficientStorage` when there is not enough free memory for the
    change or for the restart of the script: nothing is changed. The read of the
    data has a 507 as well, for not enough memory.
  - 409 `scriptsOnHost` for clocks whose scripts run on a script host.
  - 503 `unavailable` with the message `no scripting` for the read of the data
    and for the shared values on a build without a scripting platform.
  - 503 `serviceBusy` with `Retry-After: 2` for the change while a script waits
    for a web request.

#### Script sounds

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and partly
checked by `tests/integration/test_scripts.py`: the store, the list with the
sizes and hashes, the replacement, the two deletes, the sounds that stay when the
app is deleted, `scripts.remove`, the 415 and the names. The rest was seen by the
probes only, and their output is not part of the repository. Nothing here was seen
on a TC001 or a TC002, and nothing was played: the scripts of the probes never
call a sound. The routes are `GET`, `POST` and `DELETE
/api/v1/apps/script/{name}/sounds` and `DELETE
/api/v1/apps/script/{name}/sounds/{sound}`, and `DELETE /api/v1/apps/{name}`
for the app. The sounds are files in `/data/SCRIPTS/<name>/` next to the source.

- The list. 200 with `files` (each with `name` with the ending `.mp3`, `size` and
  `sha256`), `usedBytes` and `totalBytes`. The hash was 64 lower-case hexadecimal
  digits and matched the SHA-256 of the bytes that had been sent, and it changed
  when a sound was replaced. A script without sounds was answered with `files`
  as `[]`. The order was not sorted. `totalBytes` was 8388608 every time, and
  `usedBytes` counted the whole data folder: the sounds, the sources of the
  scripts (100 bytes for the fixture), the settings of the clock and a file of 16
  bytes, so a clock without anything was at 16. A query was ignored.
- Which script. The list was answered for an installed script, and for a script
  that had been deleted and left sounds. With neither, 404, code `notFound`,
  message `no such script`, also for `Time`, `Date`, `builtin`, `script`, `data`,
  `config`, an unknown name, and a name in another case than that of the script.
  A script of 32 characters worked and one of 33 characters, one with a space, a
  dot or an encoded slash was answered with 400, code `invalidName`, field `name`,
  by all four routes. A script that did not compile, and one that failed in
  `setup`, behaved like any other.
- The upload. 200 with `{"ok":true}`. The body is multipart; the filename is
  `[A-Za-z0-9_-]{1,32}.mp3` with the ending in lower case. Names of 1 and of 32
  characters, `A.mp3` next to `a.mp3`, `-`, `_` and `0` were taken. A name of 33
  characters, `.MP3`, `.Mp3`, a dot inside, a space, no ending, a second ending,
  a path, `..`, a tab, an accent, `%41`, `;`, `'`, a space at either end and an
  escaped quote were answered with 400, code `invalidName`, message `invalid file
  name`. A NUL in the name was answered with 400 and no body. No filename, an empty
  one, a body that is no multipart and an empty multipart body were answered with
  400 (`badRequest`, `no file received`, or no body). The name of the field was
  not looked at (`file`, `x`, an empty one and `File` were taken), nor was the type
  of the part. `filename*=UTF-8''name.mp3` and a filename without quotes were
  taken. A text field in front of the file was ignored. **A request with two files
  stored both**, although the upstream documentation says to send one.
- The script. An upload to a script that was not installed was answered with 404,
  `no such script`, also if it had left sounds, and for `Time`, `Date` and
  `builtin`.
- The content. Data that began with `ID3` (three bytes were enough, and what came
  after was not looked at) and data that began with `FF` and a second byte of
  `E0`, `F3`, `FA`, `FB` or `FF` were taken, also in two bytes. Empty data, a
  single `FF`, `ID`, `ID4`, `id3`, `TAG`, `FF 00`, `FE FB`, four zero bytes, text,
  a WAV header, Ogg data, a zero byte in front of `ID3` and any junk in front of a
  header were answered with 415, code `unsupportedMediaType`, message `expected
  MP3`, and nothing was stored. When the first bytes arrived in separate chunks
  they were counted together. Garbage behind `ID3` or a frame header was taken.
  An answer now and then took about 5 seconds, whatever the request was.
- The size. A sound of 3 bytes, 64 KiB, 1 MiB and 4 MiB was taken. The limit is
  that of the whole body: a body of exactly 8388608 bytes (a file of 8388483
  bytes) was taken and one of 8388609 bytes was answered with 413, code
  `payloadTooLarge`, message `body exceeds 8388608 bytes`, as was a file of 8 MiB,
  and a replacement that was too large left the old sound. 400 sounds in one
  script were taken and listed in 20 ms; no limit of their number was seen.
- The storage. With two sounds of 3 MiB in the storage, a third was answered with
  507, code `insufficientStorage`, message `write failed`, and the two stayed. A
  replacement of one of them by a sound of the same size went through, and a
  replacement that did not fit was answered with 507 and left the old sound.
- A folder that cannot be written. With `/data/SCRIPTS/<name>/` made read-only, a
  new sound and a replacement were answered with 507. A delete of one sound was
  answered with 404 `no such MP3` and the sound stayed in the list, and **a delete
  of all sounds was answered with 200 and left them**. After the rights were
  restored, the calls worked. A data folder that was read-only above it made no
  difference, and a read-only sound could be replaced.
- Delete one. The sound is named without `.mp3`, and 200 deleted it. A sound that
  was not there, the second delete, a script that was not there and a sound in
  another case were answered with 404, code `notFound`, message `no such MP3`, so
  a missing script and a missing sound could not be told apart. `.mp3` or `.MP3`
  in the name, a space, 33 characters, an encoded dot or slash and a trailing
  slash were answered with 400, code `invalidName`, message `invalid name`, with no
  field. A query was ignored. It worked for a script that was not installed, and
  the folder went with the last sound: the list was 404 afterwards.
- Delete all. 200 with `{"ok":true}` for a script with sounds, one without, one
  that was not installed, a second call, `Time`, `Date` and `builtin`. The script
  stayed installed, and the list gave `files` as `[]`. A name in another case
  deleted nothing of the other script. A name that did not match was answered with
  400.
- The app. `DELETE /api/v1/apps/{name}` was answered with 200 and kept the sounds,
  the second and third call, an unknown name, `Date` (which stayed) and a script
  without a source included. The sounds stayed listed, and `audio.mp3.list` showed
  them with `orphan` as `true` where the script was installed with `false`. A
  script that was installed again found them. After the app delete, the delete of
  all sounds removed them and the list was 404.
- Removing. The app delete followed by the delete of all sounds left nothing, and
  both steps could be repeated, each with 200. `usedBytes` was back at the value
  without them.
- The methods. `HEAD` was answered with 405 and no body. `PUT` and `PATCH`
  were answered with 405, message `allowed: GET, POST, DELETE` for the folder and
  `allowed: DELETE` for one sound, as were `GET` and `POST` on one sound.
  `OPTIONS` was answered with 204.
- A login. With a login set, all four routes were answered with 401 without a
  login and with a wrong one, and worked with the right one.
- A restart of the container. The sounds were kept. Scripting off made no
  difference: the list, an upload and a delete were answered as usual after a
  restart. A script with neither an app nor sounds is 404 in every state.
- Upstream documentation, not seen here, and not seen on a clock:
  - 403 `forbidden` for a clock in setup mode, for the upload and both deletes.
  - A sound that is playing is stopped by a delete (this was not tried, as nothing
    was played).
  - 409 `scriptsOnHost` for clocks whose scripts run on a script host.

#### System configuration

Observed on `awtrix-linux` with probes (raw answers were kept) and by the
integration tests of `system.get()`, which only read. The passwords in the probes
were made-up marker texts that were set on a container of its own. Nothing here
was seen on a TC001 or a TC002: the hardware transport refuses every request to
`/api/v1/system`, with every option.

- `GET /api/v1/system` answered 200 with `application/json` and 961 bytes of a
  JSON object with 50 keys. With the query `secrets=1` the answer had 54 keys:
  the four of the secrets `wifiPass`, `mqttPass`, `authPass` and `scriptHostKey`
  were added, and they were empty texts on a new clock.
- Types: the switches were JSON booleans, the ports, times, thresholds and
  brightness limits whole numbers, and the texts were texts. A float that was
  whole was written without a decimal point: `tempOffset` -9, `humOffset` 0 and
  `ldrFactor` 1 in the first read, and `ldrGamma` 2 after it had been set to 2,
  while it was `2.200000048` before. `batteryDividerRatio` was `1.789999962`.
  No value was `null`.
- Keys that were present: `scriptHost`, `mqttTls`, `mqttTlsPin` and `webPort`.
  Keys that were not sent: the four secrets `wifiPass`, `mqttPass`, `authPass` and
  `scriptHostKey` without the secrets query, and the
  keys of the panel (`panelWidth`, `panels`, `panelStart` and the like), of the
  pins (`pinMatrix` and the like), and `mirror` and `rotate`.
- The secrets were sent for every query that had a parameter `secrets`: `1`, `0`,
  `true`, `yes`, `2`, an empty value, no value, and repeated values in either
  order. They were not sent for `SECRETS=1` or for another parameter such as
  `x=1`. For this reason the library sends no query for `include_secrets=False`,
  and never `secrets=0`.
- Marker texts that were set with a `PUT` came back with `?secrets=1` and not
  without it, and the answer of the `PUT` had no secrets. `scriptHostKey` stayed
  empty after a `PUT` that set it.
- `HEAD` was answered with 405 and an empty body. `POST` and `DELETE` were
  answered with 405 and the text "allowed: GET, PUT". `OPTIONS` was answered with
  204. A trailing slash, another case (`/api/v1/SYSTEM`) and a double slash were
  answered with 404 and `unknown route`.
- With a login set, a read without a login and one with a wrong login, with and
  without the secrets query, were answered with 401, a `WWW-Authenticate` header
  `Basic realm="AWTRIX NG"` and the code `unauthorized`. With the right login
  both worked.
- A request with an `Origin` header of another site and the query `secrets=1`
  was answered with 403 and the code `forbiddenOrigin`, with a login set and
  without a login set. With a login set, the same header without the query was
  answered with 200; without a login set, that request was not recorded. The
  value of the header is not in the saved output. The library sends no `Origin`
  header.
- The synchronous and the asynchronous client read equal models, and neither
  `repr` nor `model_dump_json()` of a model showed a marker text.
- Not seen: the answer 403 of the setup mode. Upstream says the keys of the
  panel and the pins exist for hardware clocks, and nothing about them was seen
  on a clock.

#### System configuration, changes

Observed on `awtrix-linux` with probes (raw answers were kept) and by the
integration tests of `system.update()`, each of which used a container of its
own. The secrets were made-up texts, compared by their digest. Nothing here was
seen on a TC001 or a TC002: the hardware transport refuses every request to
`/api/v1/system`, with every option. The rules of the pins were not seen, as
awtrix-linux has none of the keys of the pins and the panel, and the answer 403
of the setup mode was not seen.

- `PUT /api/v1/system` with one field answered 200 with the configuration in the
  form of a `GET` without the secrets, and only that field had changed.
- A secret that was sent empty was ignored with a 200, and the stored one stayed,
  for `wifiPass`, `mqttPass` and `authPass`. A secret that was sent with a text
  replaced the stored one, and the answer had no secret keys. For this reason
  the library refuses an empty secret.
- `scriptHostKey` was stored when it was sent with a `scriptHost`, and when it was
  sent alone while a host was stored. Sent alone while no host was stored, it was
  ignored with a 200 and stayed empty. A `scriptHost` set to an empty text
  cleared the key, and an empty key was ignored. A key that was not 64 lower case
  hex digits (non-hex, short, or upper case) was answered with 422 and the field
  `scriptHostKey` while a host was set. Many writes took about 4.8 seconds in the
  probe, which the integration tests did not reproduce.
- A field of a wrong type was answered with 422 for a whole number (a decimal, a
  text, a bool, `null`) and for a decimal (a text, a bool, `null`; a whole number
  was taken). A text field that was sent a number, a bool, `null` or a list was
  ignored with a 200 and kept its value. A switch sent as `"true"` or `0` was
  taken, `"false"` set it to true, and `null` was ignored. A `1` could not be told
  from no change, as the value was true already. The library sends none
  of these, as its types are strict.
- Values that were stored as they were sent, with a 200: `webPort` 0, `ldrFactor`
  0, texts with spaces around them or in another case, a `hostname` of 200
  characters, an `mqttHost` of 1000 characters, an `mqttPrefix` with slashes, an
  empty `haPrefix`, `ntpServer`, `tz` and `tzName`, a `tz` and a `tzName` that
  were not zones, a `subnet` that was no mask, and a `netStatic` of true without
  an `ip`. A duplicate key in the body took the last value.
- An `ip` with a prefix such as `/24` and no `subnet` was split into `ip` and
  `subnet`. The same with a `subnet` was answered with 422 and the field `subnet`.
  An `ip` with spaces around it, or one that was no address, was answered with 422
  and the field `ip`; an empty `ip` was taken.
- Answers of 422 with the field, and nothing changed: a number out of range, such
  as `mqttPort` 0, -1 or 70000, `tempOffset` 25, `wifiRoamRssi` 5 and a number
  that does not fit such as 2^40 and 2^70; `minBrightness` above `maxBrightness`;
  `mqttEnabled` with no `mqttHost` (field `mqttHost`); `authEnabled` without
  `authUser` and `authPass` (field `authUser`); an empty `wifiSsid`; a
  `netStatic` with an `ip` and no mask (field `subnet`); an `mqttTlsPin` that was
  not 64 lower case hex digits; a bad `gateway` or `dns1`. A body that was no
  object was answered with 422, and invalid JSON with 400 and `invalidJson`.
- The keys of the pins and the panel, `mirror` and `rotate` were answered with a
  200 and ignored, with unusual values too (`pinBuzzer` 99, `panelWiring` of
  `diag`), and an unknown key such as a typo of `wifiPass` was ignored with a 200.
- No answer of an error showed a body or a marker text, and the one line that
  the log of the container held showed no marker text.
- A request without a `Content-Type` and one with `application/json; charset=utf-8`
  were taken. `application/x-www-form-urlencoded` and `text/plain` were answered
  with 415. `PATCH`, `POST` and `DELETE` were answered with 405 and the text
  "allowed: GET, PUT". A `PUT` with an `Origin` header of another site was
  answered with 403 and `forbiddenOrigin`, also with a secret in the body, and
  nothing was changed.
- With the login switched on in one request, the next request without a login and
  one with a wrong login were answered with 401, for `GET` and `PUT`. A change of
  `authPass` or `authUser` with the right login worked at once, and the old login
  was answered with 401. An empty `authPass` left the login working. `PUT` with
  `authEnabled` false and the right login switched the login off. A client made
  with the new credentials worked, and the one without them was answered with 401.
- `webPort` of 8090 was recorded and was in the answer. The program still
  answered on port 8080, also after the container was restarted. Whether it
  listened on 8090 was not checked.
- A `hostname`, an `ip` and a `netStatic` were only recorded: a change that would
  break the network of the container was not applied.

#### Wi-Fi scan

Observed on `awtrix-linux` with probes (the output of status codes, key sets and
counts was kept, and no name of a network was printed) and by the integration
tests of `system.wifi_scan()`, each of which used a container of its own.
The container listed `eth0`, `lo` and several virtual or tunnel interfaces, and
no wireless one among them. Nothing here was seen on a TC001 or a TC002: the
hardware transport refuses every request to `/api/v1/system` and below it, with
every option.

- `GET /api/v1/system/wifi-scan` answered 200 with `application/json` and an
  empty list at once, for the first request, for ten more at 0.2 seconds, for six
  at one second, 10 seconds after the last one, for four requests at the same
  time, with a query (`x=1`, `scan=1&secrets=1`, or a bare `?`) and after the
  container was restarted. One answer took 2.88 seconds, the cause was not
  determined, and the others took 0.01 to 0.04 seconds.
- Not seen: the answer 202 with `{"scanning":true}`, an entry of the list (so
  `ssid`, `rssi` and `enc`, an empty or missing name, duplicates and the order),
  the delivery of a list once with a new scan on the next request, and the answer
  403 of the setup mode. They are as the upstream description says, and what a scan
  does to the Wi-Fi link of a real clock is unknown.
- `POST`, `PUT`, `DELETE`, `PATCH` and `HEAD` were answered with 405 (a JSON body,
  empty for `HEAD`) and no `Allow` header. `OPTIONS` was answered with 204. A path
  with a slash at the end was answered with 404.
- With the login switched on, a request without a login and one with a wrong login
  were answered with 401, and the right login with 200. A `POST` was answered with
  405 with the right login and with 401 without. A request with an `Origin` header
  of another site was answered with 200, with the login on and off. One with the
  address of the program itself as its `Origin` was answered with 200 with the
  login on, and was not tried with the login off.
- The log of the container held two lines, and none about a scan or a network.

#### Wi-Fi setup

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, one of which
had the restart policy `unless-stopped`. The values of the secrets were compared
as digests and lengths. The output of the probes is not part of the repository.
`awtrix-linux` has no setup mode and no Wi-Fi interface, so nothing here shows
what a clock in setup mode does. Nothing was seen on a TC001 or a TC002: the
hardware transport refuses every request to `/api/v1/system` and below it, and
every request below `/api/v1/device/`, with every option.

- `PUT /api/v1/system` with only `wifiSsid`, then with `wifiSsid`, `wifiPass` and
  `hostname`, answered 200 with 50 keys and no `wifiPass`. The values were stored.
- A `PUT` without `wifiPass` kept the stored password, also when `wifiSsid`
  changed. An empty `wifiPass` was ignored. A `wifiPass` alone replaced it.
  So the password of an earlier setup stays in use for a new network name when
  `system.configure_wifi()` is called with a password of `None`. A clock in setup
  mode does the same for an empty `wifiPass` by the upstream description, which
  was not seen, as `awtrix-linux` has no setup mode.
- A `hostname` was stored as it was sent: `kitchen`, `kitchen.local`, capitals,
  spaces, dots, an umlaut, a hyphen at both ends, 100 characters and an empty text.
- A `wifiSsid` of 32, 33 and 64 bytes, and of an umlaut repeated up to 40 bytes,
  was stored as it was sent. A body of 2050 bytes was taken, and so was a key
  other than the three in the same body. A key that occurred twice kept the last
  value. A number for any of the three fields was answered with 200.
- After `POST /api/v1/device/reboot`, the values of the `PUT` were still there,
  the program answered again after 0.3 seconds on the same address, and
  `uptimeSeconds` did not start again from 0.
- Not seen, and as the upstream description says: the setup mode and the
  answer 403 for every request that is not on its list, the limit of 1024 bytes,
  the address `192.168.4.1` of the setup page, the answer 403 of `/api/v1/version`
  in setup mode, that a clock of the ESP32 and S3 families only stores the values
  until it restarts, and that a TC002 starts to connect on its own.

#### UDP discovery

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own that were
started with `--lan`, one with the UDP port 4210 published on the loopback
address of the host. The probes only sent datagrams to the loopback address or
inside the network of the container, and none to a broadcast or another address
of a network. The output of the probes is not part of the repository. Nothing was
seen on a TC001 or a TC002, and no hardware test sends a broadcast.

- The container answered `FIND_AWTRIXNG` and any datagram that began with it
  (`FIND_AWTRIXNGX`, and the text with more words after it), with the text
  `<hostname>:<port>` in 17 bytes, from its port 4210. It did not answer a
  lowercase text, one with a space in front, `FIND_AWTRIXN`, an empty datagram, 200
  bytes of another text, or `AWRH` and four more bytes.
- Twenty requests in one burst were answered 20 times, and five in one burst 5
  times. The hostname in the answer was the one of the operating system of the
  container. A `hostname` that was stored with `PUT /api/v1/system`, also one of 32
  and one of 100 characters, and a restart of the container did not change it.
- With `--port 80` the answer held the hostname only. A container that was started
  with the same arguments without `--lan` did not answer the same request from
  the same listener, and its counters showed no datagram delivered to a socket.
- With the UDP port 4210 published on `127.0.0.1` of the host, the counters of the
  container showed one datagram in and one out for a request of the host, but no
  answer reached a socket of the host on the port 4211, bound to the loopback
  address and to all addresses. This
  is a limit of this setup of Docker, so `discover` returned an empty list for it
  and no integration test of the discovery was written.
- Not seen, and as the upstream description says: that a clock answers only when
  it is connected to a network and not in setup mode, the `:port` that the ESP32
  and S3 families add when their web port is not 80 and a TC002 never, that a burst
  of requests can lose some, and that the script host also uses port 4211.

#### mDNS discovery

Nothing here was seen on a TC001, a TC002 or `awtrix-linux`: no probe was made
against anything that advertises, and no hardware test runs the query. What
follows is what the upstream description and its source say.

- The ESP32 builds (TC001 and the S3 family) start the responder with the
  hostname and register `http/tcp` and `awtrixng/tcp` on the web port. The text
  record of the second holds `id` (the Wi-Fi MAC as 12 lowercase hexadecimal
  characters), `name` (the hostname) and `type` (`awtrixng`).
- The TC002 has a responder of its own. It advertises `_http._tcp` without a text
  record and `_awtrixng._tcp` with `id`, `name` and `type`, on the web port. The
  instance name is the hostname, the target of the service is `<hostname>.local`,
  and one IPv4 address is given. The records of the service come as additional
  records of the answer to the query. Two announcements are sent one second apart
  at the start and a goodbye with a lifetime of 0 at the stop. Only queries from
  the own subnet are answered, and a query from a source port other than 5353 is
  answered with a lifetime of 10 seconds.
- A trailing `.local` is removed from a hostname before it is used as a label.
- For `awtrix-linux`, no mDNS code was found upstream.
- Not seen: any of the above on a clock, the text entries, the answers to a query,
  the time that a service needs to be resolved, and what the default interface
  choice of zeroconf does on a computer with several networks.

The package `zeroconf` 0.154.1 was read and type checked, and nothing of it was
started. Its default is `InterfaceChoice.All`, its browser sends a first query
after 20 to 120 milliseconds and more at about one and four seconds by the source,
and it takes the time of a request in milliseconds.

#### Reboot and sleep

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own with the
restart policy `unless-stopped`, and checked by
`tests/integration/test_device_power.py`. The output of the probes is not part of
the repository. Nothing here was seen on a TC001 or a TC002: the hardware
transport refuses every request below `/api/v1/device/`, with every option.

- `POST /api/v1/device/reboot` answered 200 with `{"ok":true}` and the content
  type `application/json`. The program restarted every time and `RestartCount`
  went up by one. The first request after the answer failed with the connection
  closed, at about 0.01 to 0.11 seconds, then the connection was refused for a few
  tenths of a second, and the first answer came 0.21, 0.34 and 0.57 seconds after
  the request in three restarts of one container, so each took longer than the
  one before. A `wait_until_online` that was running when the seventh restart of
  a container began returned after 7.1 seconds.
- Settings. A brightness of 120 was changed to 33 with a `PATCH` to
  `/api/v1/settings`, and read back as 33 after the restart. A pushed app was not
  checked.
- `GET`, `PUT`, `DELETE`, `PATCH` and `HEAD` were answered with 405 and restarted
  nothing, and `OPTIONS` with 204. A query, a JSON body, a broken JSON body and a
  text body were ignored: each request still restarted the program and was
  answered with 200. A path with a slash at the end, with a segment more and in
  another case was answered with 404.
- With the login on, a request without a login and one with a wrong login were
  answered with 401 and restarted nothing. The right login restarted the program,
  and the login was still on afterwards.
- Two requests in a row. The second one, sent at once, failed with the connection
  closed, and there was one restart. A client with a timeout of 0.05 seconds got
  the answer 200 in six of six runs.
- `wait_until_online` with an `interval` of 0.05 and a `wait_for_offline` of 5,
  in a thread of its own while another thread sent the request, returned the
  version `1.3.0`.
- `GET /api/v1/capabilities` during a restart failed like the other routes: the
  connection closed, then refused, then 200 at about 0.25 seconds.
- `capabilities.platform.id` was `linux`. The capabilities held no key for sleep,
  an RTC or power.
- `POST /api/v1/device/sleep` with `{"durationMs":1000}` answered 200 with
  `{"ok":true}`, and the program restarted instead of sleeping, as a TC002 is said
  to do. The same holds for 2**31, 2**32 + 1000, 2**63 and 2**64, which were all
  taken, so the limit of the firmware could not be seen. The library refuses
  `device.sleep` for `linux` before it sends anything.
- Validation of the sleep. A body of 0, -1, `"1000"`, `1000.0`, `1e3`, `true`,
  `null`, `{}`, `{"duration":1000}` and `[]` was answered with 422, code
  `validationFailed`, message `must be an integer > 0` and field `durationMs`, and
  restarted nothing. An empty body, invalid JSON and a form body were answered
  with 400, code `invalidJson`. The body `{"durationMs":0}` sent with the content
  type `text/plain` was answered with 422 for the field `durationMs`, as with the
  JSON content type, so the body was read whatever the content type. Methods and
  their answers were those of the reboot.
- Not seen: anything on a clock, a deep sleep, how long a real restart takes, the
  wake by a button, the setup mode, and the limit of the duration.

#### Pushed app keeper

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own with the
restart policy `unless-stopped`, and checked by
`tests/integration/test_pushed_app_keeper.py`. The output of the probes is not
part of the repository. Nothing here was seen on a TC001 or a TC002: the
hardware transport refuses every request below `/api/v1/device/`, and what a
real clock loses with a restart is the upstream description only.

- Lost with a restart. After `POST /api/v1/device/reboot`, the list held no
  pushed app, also not the apps of a `push_many` list and an app with a
  lifetime. A held notification that could be dismissed by its name before the
  restart was answered with 404 afterwards. An app with a lifetime of 2000
  milliseconds was present at 0.5 seconds and gone at 2.5 seconds, before any
  restart.
- The restart took 0.2 to 0.6 seconds: the connection dropped about 0.03 seconds
  after the answer, and the first answer came about 0.22 seconds after it. Later
  restarts of one container took longer (0.23, 0.34 and 0.56 seconds).
- The route of the apps was ready as soon as `wait_until_online` returned: in
  three of three restarts after it, two pushes and then a list worked. In a
  fourth restart, polled with plain requests and not with `wait_until_online`, a
  push after the first answer worked.
- The order of the list after a push again followed the order of the pushes,
  after the built-in apps. An app that was deleted and pushed again went to the
  end.
- `wait_until_online` with a `wait_for_offline` of 3 seconds, started right
  after `device.reboot()`: with an `interval` of 1.0 and 0.5 the restart was
  missed, and the call returned after 3.0 seconds, with the clock back; with 0.1
  and 0.05 it returned after about 0.23 seconds. With a pause of 0.2 seconds
  after the request, every interval noticed the restart. So a short restart
  needs an `interval` below about 0.5 seconds to end the wait early, and the
  default `wait_for_offline` of the keeper is 5 seconds. A restart of a real
  clock is expected to take seconds, which was not seen.
- Through `keeper.reboot()` with an `interval` of 0.05, in a container of its
  own for each test: the apps came back in the order of the memory, a list as
  one entry, a held notification came back and could be dismissed by its name, a
  dismissed one did not come back, and an app whose lifetime was over was not
  pushed again.
- Not seen: the lifetime that is pushed again, as the clock does not report it,
  anything on a clock, a restart by a settings reset, a sleep or a firmware
  update, and how a held notification behaves on a clock.
- Only the mock transport: the abort on a lost connection, a timeout and a
  refused login, the counts of a stopped push again, the lifetime of the members
  of a list, `only_missing` against a listing, and the serialising of threads
  and tasks.

#### Factory reset

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own with the
restart policy `unless-stopped`, and checked by
`tests/integration/test_maintenance_factory_reset.py`. The output of the probes is
not part of the repository. Nothing here was seen on a TC001 or a TC002: the
hardware transport refuses every request below `/api/v1/device/`, with every
option. By the upstream description, which was not seen on a clock, the reset
erases the settings, the system configuration with the Wi-Fi details, all files
(on an ESP32-S3 and a TC002 also the MP3 files) and the wiring of the panel, and
the clock then starts in its setup mode with a hotspot of its own, off the network
and not at its old address.

- `POST /api/v1/device/factory-reset` answered 200 with `{"ok":true}` and the
  content type `application/json`. The program restarted and `RestartCount` went
  up by one. The first request after the answer failed with the connection closed,
  at about 0.01 to 0.11 seconds, then the connection was refused, and the first
  answer came 0.19 to 0.25 seconds after the request, at the same address and with
  the same version.
- State before and after. A brightness of 33, a scroll speed of 77, a time zone
  name, an NTP server, an MQTT host, a temperature offset, radio stations, an
  uploaded icon, melody, palette and MP3 file, an installed script, a changed
  order of the apps, a pushed app and a login were all set. Afterwards the settings
  and the system configuration read as those of a new clock, the login was off
  (a request without it was answered with 200), the stations were empty, the order
  of the apps was the default, the script was gone (404 for its source), the pushed
  app was gone, and the lists of the files were empty. `scriptingEnabled` read true
  before and after.
- The data folder held, before, the lock file, the folders `ICONS`, `MELODIES`,
  `MP3`, `PALETTES` and `SCRIPTS` with the uploaded files, the files of the
  configuration and `identity`, and, after, the lock file, the empty folders
  `ICONS`, `MELODIES`, `PALETTES` and `SCRIPTS`, and `identity` with new content.
  The folder `MP3` was gone.
- `GET`, `PUT`, `PATCH`, `DELETE` and `HEAD` were answered with 405 and `OPTIONS`
  with 204, and restarted nothing. The 405 had the code `methodNotAllowed` and the
  message `allowed: POST`. A path with a slash at the end, a segment more, an
  underscore instead of the hyphen and another case were answered with 404.
- A request with an `Origin` of another site, one with that `Origin` and a
  `Referer`, and one with `Sec-Fetch-Site: cross-site` were answered with 403, code
  `forbiddenOrigin`, message `only from this device's web page`, and restarted
  nothing.
- With the login on, a request without a login, with a wrong password and with a
  wrong user were answered with 401 and restarted nothing.
- A query (`?confirm=true`), a path with a percent-encoded letter
  (`/api/v1/device/%66actory-reset`), a JSON body, a text body, a broken JSON body,
  an empty JSON object and an `Authorization` header with the login off were each
  answered with 200 and carried out. The library sends none of these, and none of
  them stops the reset.
- A second request at once. With the synchronous client, the first call after the
  answer failed with `InvalidResponseError`, and the following ones with
  `ConnectionFailed` (the connection closed, then refused). With the asynchronous
  client, five calls failed with `ConnectionFailed` and the sixth was answered.
  There was one restart.
- With the data folder at mode 555 (`dr-xr-xr-x`, while `ICONS` stayed `drwx------`),
  the answer was 200 and the program restarted. `device.json` and `identity` in
  that folder were kept, and a time zone name read as it was set, while an uploaded
  icon in `ICONS` was removed and the brightness read as the default. So a 200 is
  no proof that everything was erased.
- After a reset, the container started normally when Docker restarted it again, and
  answered the capabilities.
- There was no hotspot and no setup mode: the program answered at the same address.
- Not seen: anything on a clock, the hotspot and the setup mode, the erasing of the
  Wi-Fi details, the wiring of the panel and the MP3 files of an ESP32-S3 or a
  TC002, and how long a real reset takes.

#### Restoring a backup

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own and with
generated backups, and checked by
`tests/integration/test_maintenance_restore.py`. The output of the probes is not
part of the repository. Nothing here was seen on a TC001 or a TC002: the hardware
transport refuses every request to `/api/v1/restore`, with every option. By the
upstream description, which was not seen on a clock, a backup is the ZIP file that
the web UI makes, without compression and with `manifest.json` first, the route
answers 404 on an ESP32 and an ESP32-S3, the Wi-Fi details and the system
configuration take effect after a restart while the settings and the radio
stations take effect at once, and a login is checked after the whole upload has
been sent.

- `POST /api/v1/restore` with one file part answered 200 with `ok` true, the
  counts `applied` (`appLoop`, `iconOrigins`, `icons`, `melodies`, `mp3`,
  `palettes`, `radioStations`, `scripts`, `settings`, `skipped`, `system`, `wifi`)
  and a list `warnings`. The name of the field, the type of the part, the name of
  the file (an empty one gave 400, `no file received`) and a raw body without a
  multipart frame made no difference, and with two file parts the first was used.
- A backup with the settings, the system configuration, the order of the apps,
  radio stations, an icon, a melody, a palette and a script was applied with the
  counts of one each. The settings, the system configuration, the radio stations and
  the listings of the icons, melodies, palettes and scripts read back at once. The
  order of the apps and the script showed in the list of the apps only after a
  restart of the container, and everything was there after it. A second restore
  gave the same counts.
- Entries that were skipped were counted in `skipped`, with a warning each and a
  200: an unknown entry, an icon that is no GIF or JPEG, a palette without lines of
  six hexadecimal digits, an unsafe path, a file of the configuration over 64 KiB,
  the links of icons over 16 KiB, a settings file that is no JSON or has a value of
  the wrong type, and radio stations with a URL that is no HTTP address. A bad icon
  over a good one kept the old file. A warning names the entry of the file. After
  200 entries to skip, the list held 128 warnings and the text `more warnings
  omitted`, while `skipped` read 200.
- A backup that was rejected was answered with 400 and `ok` false, an `error`, the
  counts and the warnings. The reasons seen were `not a zip`, `no manifest.json`,
  `not an awtrix backup` for a manifest that was not first or an archive without
  one, `not an awtrix-ng backup`, `unsupported backup format N`, `manifest over
  4 KiB`, `compressed entries unsupported` and `truncated archive`. The text of
  the reason never held a marker that was put into the file, and the warnings did.
  Entries before the rejected one stayed applied: a settings file and an icon
  before a cut-off archive, and a settings file before a compressed entry. A
  `backupFormat` of 1.5 was accepted. An archive that was cut off inside its
  central directory was answered with 200 after about 4.5 seconds.
- A request without a file part, and one with an empty raw body, were answered with
  400 and the usual error object (`badRequest`, `no file received`). An empty file
  part was answered with 400 `no manifest.json` in the form of a rejection.
- A body of 8386867 bytes was taken. Bodies of 9435443 and 16775475 bytes (zips
  of a nominal 9 MiB and 16 MiB), and a raw body of 9 MiB, were answered with 413, code `payloadTooLarge`, message `body exceeds
  8388608 bytes`, with `Connection: close`.
- `GET`, `PUT`, `PATCH`, `DELETE` and `HEAD` were answered with 405 (`allowed:
  POST`) and `OPTIONS` with 204. A request with an `Origin` of another site was
  answered with 403, code `forbiddenOrigin`, and changed nothing. A slash at the end
  of the path gave 404, a percent-encoded letter and the query `secrets=1` made no
  difference.
- With the login on, a request without it and one with a wrong password were
  answered with 401 and changed nothing. A restored system configuration with a new
  login was in force from the next request on: the old login was answered with 401,
  the new one with 200, also after a restart, and a restored configuration with the
  login off removed the check at once. A read of the system configuration shows no
  password.
- A restored Wi-Fi file counted `wifi` 1, but awtrix-linux shows no network name
  before or after a restart, so nothing is known about the Wi-Fi details taking
  effect there.
- With the data folder at mode 555, the answer was 507 with the message `restored,
  not saved yet`, and the settings and the system configuration were in force. An
  icon was present where its folder could be written to, and missing when the whole
  data folder was made read only. A second restore after the folder was made
  writable again was answered with 200.
- A connection that was cut during the upload failed with a read error of the HTTP
  library in the probe. The library maps such errors to `ConnectionFailed` by its
  own rule, which this probe did not go through.
- Not seen: anything on a clock, the 404 of an ESP32 and an ESP32-S3, the setup
  mode, a login that is checked only after the whole upload, the Wi-Fi details
  taking effect, and the radio entries of an ESP32-S3 and a TC002.

#### Firmware upload

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own and with made-up
images, and checked by `tests/integration/test_maintenance_update_firmware.py`.
The output of the probes is not part of the repository. Nothing here was seen on a
TC001 or a TC002: the hardware transport refuses every request to `/update`, with
every option. By the upstream description, which was not seen on a clock, the route
takes one file in the field `firmware`; `updateImage` in the state names the file
(`firmware-awtrix-ng.bin` on an ESP32, `firmware-awtrix-ng-s3-octal.bin` or
`-quad.bin` on an ESP32-S3, `awtrix-ng-tc002.awup` on a TC002, empty on Linux); an
ESP32 and an ESP32-S3 check the file, answer 200 `{"ok":true}` and restart, and
drop the connection after a successful upload; a TC002 takes at most 8 MiB, answers
200 with `applying`, installs and restarts, keeps the new version only after one
minute of running, and reports the state of the update (`idle`, `applying`,
`boot-pending`, `confirmed`, `failed`); the errors are 400 (`badRequest`,
`wrongChip`, `invalidPackage`, `wrongTarget`), 401, 403, 409 (`notNewer`,
`insufficientStorage`, `updateBusy`), 413 (`payloadTooLarge`, `insufficientMemory`),
500 and 501.

- The state had an empty `updateImage` and no `update` object.
- `POST /update` answered 501 with the code `notSupported` for every name of the
  field, every name and type of the file, an empty file, an empty body, a raw body,
  a JSON body and two files, and so did GET, PUT, PATCH, DELETE and HEAD; OPTIONS
  answered 204. A multipart body without parts answered 400 with no body. `/update/`,
  `/UPDATE` and `/api/v1/update` were not found, while `/%75pdate` and a query were
  answered like `/update`.
- With the login on, a missing and a wrong login answered 401, also for a large body,
  and the right one 501. A foreign `Origin` answered 403 `forbiddenOrigin`.
- A request body of more than 8388608 bytes answered 413 `payloadTooLarge` and closed
  the connection: files of 8388608, 8388609 and 9437184 bytes (bodies of 8388793,
  8388794 and 9437369 bytes) were answered so, a file of 8387584 bytes with 501.
- The version and the brightness were the same after the attempts. The uptime read
  102 and 105 seconds before a `device.reboot()` call and 106 after it, so it did not
  drop, and a lower uptime cannot show a restart there.
- `maintenance.update_firmware` raised a plain `ApiError` with the status 501 and the
  code `notSupported` on both clients, and the cached capabilities were dropped. That
  it sends one read of the state and one upload is checked by a test. A call without confirmation raised
  `ConfirmationRequiredError`, and a 9 MiB image raised `PayloadTooLargeError` from
  the 413 of the clock.

#### Log

Seen on `awtrix-linux` 1.3.0 with probes in containers of their own, and checked by
`tests/integration/test_logs.py`. The output of the probes is not part of the
repository, and the lines of the log were not printed. Nothing here was seen on a
TC001 or a TC002: the hardware transport refuses every request to a path that
starts with `/api/v1/logs`, with every option.

- `GET /api/v1/logs` answered 200 with `application/json` and exactly the keys
  `next` and `lines`. A new program had an empty log: `next` was 0 and `lines` was
  empty. Requests, among them 60 changes of the settings, 60 notifications and
  debug mode, wrote no line, and neither did a request of the log.
- Lines came from an MQTT client that was switched on with a host that does not
  exist, which wrote two lines when the program started and none more within 65
  seconds, and from the `log()` of a script. After a script was installed, `next`
  was 1 for the first 12 seconds and 20 after 15 seconds, and in another run it
  was 199 after 17 seconds. A line started with the time of day, written
  `HH:MM:SS`, and a line of a script carried the name of the script in square
  brackets.
- In a run in which a script wrote many lines, `next` was 202 and the page held 42
  lines, numbered 161 to 202, of 32 to 119 characters. The ring is by the upstream
  description 34 times 81 bytes, so the count depends on the length. A line of 200
  characters was cut at 119, and text with `é` and `€` was returned as it was.
- `after`: 0 and the numbers 159 and 160, which are below the first line, gave all
  lines. For 161, 166, 199 and 201 the page held exactly the lines above the number,
  with `next` unchanged, and for 202 and 203 it held no line, with `next` still 202.
  With two lines in the log, 4294967295 gave no line. Not sent by the library: `-1`
  gave no line, `4294967296`, `abc`, an empty value and `0x1` gave all lines, and
  `1.5` and `%2B1` gave the lines above 1.
- After a restart of the container the numbering began at 0 and the lines of the
  earlier run were gone. After `POST /api/v1/device/reboot` the new run wrote the
  same two lines again with the same numbers, with a new time of day, and the first
  request after the answer failed with the connection closed. `follow_logs` went on
  across such a restart without repeating a line.
- `POST`, `PUT`, `DELETE` and `PATCH` were answered with 405, `HEAD` with 405 and an
  empty body, and `OPTIONS` with 204. A path with a slash at the end and one with a
  segment more were answered with 404. A query that the route does not know
  gave the same answer, which was probed against an empty log only.
- With the login switched on, a request without a login and one with a wrong login
  were answered with 401 and a `WWW-Authenticate` header, and the right login with
  200. A `POST` was answered with 405 with the right login and with 401 without.
- Not seen: the answer 403 of the setup mode, a line with the seconds since the
  start before the clock knows the time, the replacement of bytes that are not
  UTF-8 by `?`, the lines that a TC002 can replay from before the start of the
  program, a line that holds an address or the name of a network, a restart that
  leaves the same numbers, and a repeated `after` in one query. They are as the
  upstream description says. The counter, the size of the ring and the cut of a line
  were not seen on a clock.

#### Script host

EXPERIMENTAL. Seen on `awtrix-linux` 1.3.0 with probes in containers of their own,
and checked by `tests/integration/test_script_host.py`. The output of the probes is
not part of the repository, and the pairing key was compared by its SHA-256 and
never printed. Nothing here was seen on a TC001, an ESP32 or a TC002: the hardware
transport refuses every request to a path that starts with `/api/v1/scripthost`,
with every option.

- Platform rule. `script_host.status` is sent to the platforms `esp32`, `esp32s3`
  and `linux` and refused locally on `tc002` with `UnsupportedFeatureError`, before
  any request. A platform that is not known is let through, and no capability flag
  is needed. This is the upstream description of the platforms, not seen on a clock.
- A new program answered 200 with `application/json` and exactly the keys `mode`,
  `host`, `link` and `offers`, in this order, with `"off"`, an empty text, `"off"` and
  an empty list. The query `secrets` made no difference while no host was paired.
- After a pairing with `system.update` (`script_host` and `script_host_key`), `mode`
  was `"remote"` and `host` the address at once, and `link` stayed `"off"` until the
  program was restarted. The upstream description says that the link is made at the
  start. After the restart, a host that does not resolve (`host.invalid:9` and
  `host.invalid`) gave `"notFound"` and a host that refuses the connection
  (`127.0.0.1:9`) gave `"down"`. With the scripts switched off and a host paired,
  `link` was `"off"`. After the pairing was removed, `mode` was `"off"` and `host` empty at once,
  the link kept its last value until the next restart, and then it was `"off"`.
  `offers` was empty in every state.
- `key` was absent without the query. With `secrets=1` it was the key that was set,
  by its digest. The clock gave it for `secrets=0`, for an empty value, for
  `secrets=true` and for a repeated `secrets`, but not for `SECRETS=1`. The library
  sends `secrets=1` for `True` and no query for `False`.
- A request with the query `secrets` and an `Origin` of another site, a
  `Sec-Fetch-Site` of `cross-site` or `same-site`, or the origin `null` was answered
  with 403 and the code `forbiddenOrigin` ("only from this device's web page"),
  which raises `ForbiddenError`. The same requests without the query were answered
  with 200, and a `Sec-Fetch-Site` of `same-origin` or `none`, or an `Origin` of the
  clock itself, with 200 and the key. `/api/v1/system?secrets=1` was answered in the
  same way. The library sends neither header.
- With the login switched on, a request without a login was answered with 401, with
  and without the query, and the right login with 200.
- `POST`, `PUT`, `PATCH` and `DELETE` were answered with 405 and `allowed: GET`,
  `HEAD` with 405 and an empty body, and `OPTIONS` with 204. A path with a slash at
  the end and one in another case were answered with 404.
- Actions, `script_host.act`. The same platform rule applies as for the status:
  `esp32`, `esp32s3` and `linux`, `UnsupportedFeatureError` on `tc002` before any
  request, a platform that is not known let through, no flag. Before the first
  action the library reads the capabilities once with the login of the client, so a
  caller that has only the pairing key gets `AuthenticationError` from that read on a
  clock with a login. The platforms are the upstream description, and `awtrix-linux`
  served the route.
- The route did not exist on a program that was not paired (404 `notFound`,
  "unknown route", for any method and any header), nor on one that was paired and
  not restarted. After the restart it answered at once, while `link` was still
  `"down"`. With the login switched on and no pairing, a request without a login or
  with a Bearer token was answered with 401 and one with the right login with 404.
- With the right key, answered 200 and `{"ok":true}`: `next`, `previous`, `hold`
  with `true` and `false`, `show` of `Time`, `Date` and a pushed app, `restart` and
  `press` (button 0 to 2) of an app that exists and of one that does not, `sound`
  with `stop`, `stopMusic` and `release`, and `notify` with a small notification.
  Unknown top-level fields of `next` were ignored, and `press` took a `button` of
  1.5. What an action does on the display could not be read back: the program has no
  route for the app that is shown.
- Errors: 404 `show` of an unknown app (field `app`) and `endSession` of an unknown
  id (field `id`). 422 `validationFailed` for an `act` that was missing, empty, a
  number, `null`, in another case or not known (field `act`), for a missing `app`,
  `id` or `script` (`expected app`, `expected id`, `expected script`), a `hold` that
  is no `bool`, a `button` outside 0 to 2 or not a number, an `action` that is not
  known (field `action`) and an unknown field inside the `sound` object (field
  `melody`). 400 `invalidJson` for a body that is no JSON, an empty body, text
  behind the object and a `notify` without a `notification`. A JSON array, string
  or `null` was answered with 422 `invalid act`, and a repeated `act` with 422.
- The key: 401 `unauthorized` for no header, a wrong key, a shorter key, the key in
  capital letters, the scheme in another case, two spaces, no scheme, a Basic login,
  a Basic and a Bearer header together, and for two `Authorization` headers, also two
  that held the right key. httpx refuses to send an empty or a trailing-space token
  itself, so those were not seen on the wire. With the right key, a foreign `Origin`
  or a `Sec-Fetch-Site` of `cross-site` was not refused, and neither a missing
  `Content-Type` nor `text/plain`. `GET`, `PUT`, `PATCH`, `DELETE` and `HEAD` were
  answered with 405 and `allowed: POST` (`HEAD` without a body) with the right key
  and with 401 without it, and a slash at the end with 404.
- With the login switched on and the program paired, the key alone was answered
  with 200 and a login alone or no header with 401. The library therefore sends
  the key and nothing else with an action.
- `awtrix-linux` also took the Bearer token as a login on other routes. With the
  login switched on, the version, the device, the apps, the capabilities and the
  status of the script host were answered with 200 with the key. The library
  sends a Bearer token only with `script_host.act`, never with another call. The
  hardware transport refuses every request with one.
- Not seen: the values `"resolving"` and `"up"` of `link`, a script host that was
  found and so an `offers` that is not empty (at most 4 entries, each heard in the
  last 90 seconds, by the upstream description). They are as the upstream
  description says. Nothing of this was seen on an ESP32 or a TC002.

#### Gamepad

EXPERIMENTAL. Seen on `awtrix-linux` 1.3.0 with probes in containers of their own,
and checked by `tests/integration/test_gamepad.py`. The output of the probes is not
part of the repository, and the token that a phone receives is not given here. The
program ran without Bluetooth, so no controller exists there. Nothing here was seen
on a TC001, an ESP32 or a TC002, and nothing with a real controller: the hardware
transport refuses every request to a path that starts with `/api/v1/gamepad`, with
every option.

- Flags. The program reported `gamepad` and `gamepadRemote` as true and `ble` as
  absent. `gamepad.state` needs `gamepad`, `gamepad.pair` and `gamepad.forget` need
  `gamepad` and `ble`, and no platform is named. This is the rule of the library.
- State. The answer was 200 with `application/json` and the keys `devices` and
  `remotes`. `devices` held two entries, `id` 1 and 2, each with the state
  `"unpaired"`, an empty `name` and `address` and a `player` of `null`, and
  `remotes` was an empty list. A query made no difference.
- Methods and paths. `POST`, `PUT`, `PATCH`, `DELETE` and `HEAD` were answered
  with 405 and `allowed: GET`, `OPTIONS` with 204, and a path with a slash at the
  end and one in another case with 404 and the code `notFound`.
- Login. With the login switched on, a request without a login and one with a wrong
  login were answered with 401 and `WWW-Authenticate: Basic`, and the right login
  with 200.
- Phones. A phone that registered through `POST /api/v1/gamepad/remote` was answered
  with a port, a token, its player and a session, and was listed in `remotes` with
  its `session`, its `name` and its `player`, with the name `"Phone"` if it gave
  none. The port was 4214, the one inside the container, so that a published port
  needed the `port` argument of the package. A call without a body, with only the
  header `Content-Type: application/json` and with `{}` were answered alike. Names
  of 32 characters were taken, also of letters that are no ASCII and of 32
  characters of four bytes each, and 33 were answered with 400 and the code `invalidName` ("invalid name"), as
  were a name that was an integer or `null`. A player of 0, 3, `"1"`, `1.0`, `true`
  or `null` was answered with 400 and the code `invalidPlayer` ("must be 1..2"), a
  body that is no JSON or is an array with 400 and `invalidJson`, and a key that is
  not known, a query and a body of `text/plain` were taken.
- Phones, datagrams. UDP datagrams of 32 bytes to the published UDP port of the
  container kept a session listed: sent every 80 ms for 2.5 s, the session was
  listed at every one of 22 reads, and it was gone 0.93 s after the last datagram.
  A session that got no datagram at all was gone after 1.05 s. A datagram with
  another token, with a sequence that was equal or lower than the last one (also
  after a high first sequence), of 31 or 33 bytes, or with the version 2 did not
  extend the session, which was gone about 1.05 s after the last valid one. A second
  phone of the same player replaced the first, and datagrams with the token of the
  first did not bring it back. What a button, a stick or a trigger does to the
  player was not seen.
- Phones, ending. `DELETE /api/v1/gamepad/remote/{session}` answered
  `{"ok":true}` for a live session, which was no longer listed, and datagrams with
  its token afterwards did not list it again. A second call was answered with 404
  and the code `notFound` ("no such session"), and so were a session of 0, with a
  leading zero, of 11 digits, 4294967295, 4294967296, `-1`, `1.0`, `1e3`, `+1`, an
  encoded digit, a slash at the end and a text; by the router, for other methods as
  well. `GET`, `PUT`, `PATCH` and `DELETE` on `/api/v1/gamepad/remote` were
  answered with 405 and `allowed: POST`, `GET`, `POST`, `PUT` and `PATCH` on a
  session with 405 and `allowed: DELETE`, `HEAD` with 405 and no body, and `OPTIONS`
  with 204.
- Scripting off. After the scripting was switched off and the program restarted,
  `gamepad`, `gamepadRemote` and `ble` were absent and `GET /api/v1/gamepad` was
  answered with 404.
- Pair and forget. Without `ble`, `POST /api/v1/gamepad/pair` and `GET` on it, and
  `DELETE /api/v1/gamepad/{id}` for 1, 2, 3, 0, -1 and a text, were answered with
  404 and `unknown route`. The tests read the answer to the capabilities with `ble`
  set to true, and the library raised `NotFoundError`; by the upstream description
  the routes exist only with `ble`.
- Not seen: the states `"pairing"`, `"waiting"`, `"connecting"` and `"ready"`, a
  name, an address and a player of a controller, a search, the slot that `pair`
  answers with, 409 `gamepadsFull`, 503 `unavailable` and the forgetting of a
  controller; what a button, a stick or a trigger of a virtual gamepad does to the
  player, which button of a phone is which bit, and 503 `unavailable` of
  `POST /api/v1/gamepad/remote`. They are as the upstream description says. Nothing
  of this was seen on a TC002, and no phone was used.

#### MQTT TLS

EXPERIMENTAL. Seen on `awtrix-linux` 1.3.0 with checks in containers of their own,
and checked by `tests/integration/test_mqtt_tls.py`. The output of the checks is not
part of the repository, and the certificates of the tests are made for them, without
a key in the repository. Nothing here was seen on a TC001, an ESP32 or a TC002, and
no MQTT session with a broker was seen to succeed: the hardware transport refuses
every request to a path that starts with `/api/v1/mqtt`, with every option.

- Flags. The program reported `mqttTls` as true, also after its scripting was
  switched off and the program was restarted. The three methods need `mqttTls`, and
  no platform is named. This is the rule of the library. The upstream pages mark the
  routes for the `tc002` only.
- State. The answer was 200 with `application/json` and the keys `ca` and `pending`,
  `{"ca":"public","pending":null}` without an upload, and a query made no
  difference. `POST`, `PUT`, `DELETE` and `PATCH` were answered with 405 and
  `allowed: GET`. `GET`, `POST` and `PATCH` on `/api/v1/mqtt/tls/ca` were answered
  with 405 and `allowed: PUT, DELETE`. `OPTIONS` was answered with 204, and a path
  with a slash at the end, one in another case and the prefix `/api/v1/mqtt` with
  404 and the code `notFound`.
- Login. With the login switched on, a request without a login and one with a wrong
  login were answered with 401 and `WWW-Authenticate: Basic`, and the right login
  with 200.
- Upload. `PUT` of `{"certificate": "<PEM>"}` was answered with the new state
  `"uploaded"`. A second upload replaced the first, and the state and the upload
  were still there after the program was restarted. The upload was one file in the
  data folder of the program, which a second upload replaced and a deletion
  removed. A body with the key and further keys, and one without a content type,
  were taken, `application/json; charset=utf-8` too.
- Content that was taken: a bundle of two certificates, text before and after a
  block, leading blank lines, no line end at the end, CRLF line ends, white space
  after a marker, the labels `CERTIFICATE` and `X509 CERTIFICATE`, a certificate
  that is no authority, an expired one, one that is not yet valid, a text with NUL
  and a text of exactly 65536 bytes in UTF-8. A bundle whose first block was no
  certificate was refused, and one whose second block was none was taken. A
  private key that stood beside a certificate, before or after it, was taken and
  stored, also one whose text was in lower case (`-----BEGIN private key-----`),
  in mixed case or with the kind `rsa`, and a private key alone was refused, also
  one in lower case.
- Content that was refused with 422 and the field `certificate`, which left the
  state and the stored file as they were: `expected a PEM string` for a missing
  key, another key, `null`, a number, a boolean, an array, an object and an empty
  text; `invalid certificate` for white space only, `hello`, a block of base64 that
  is no certificate, an empty block, a body of line ends only, a block without its
  end, a text on one line, spaces for line ends, the label `TRUSTED CERTIFICATE`, a
  marker that did not start its line, text after the end marker on its line, markers
  with different labels, a character in the body that is no base64, a marker that is
  not followed by a line end, an end marker that does not start its line and CR line
  ends; and `at most 65536 bytes` for 65537 bytes, a text of 2 MiB and a text of
  65536 characters with multibyte characters, so that bytes are counted. White space
  after a marker and in the body was not refused.
- Transport. A body that is no JSON, a truncated one, an empty body and no body were
  answered with 400 and the code `invalidJson`. The content types `text/plain` and
  `application/x-www-form-urlencoded` were answered with 415 and the code
  `unsupportedMediaType`. `DELETE` with a body ignored it.
- Deletion. `DELETE` was answered with the state `"public"`, also a second one and
  the one after a restart, and the stored file was gone.
- Unusable. A stored file with garbage in it, and an empty one, gave `"uploaded"`
  until the program was restarted and `"unusable"` after it. A deletion and an
  upload both replaced it with `"public"` and `"uploaded"`.
- Storage. With the data folder `tls` not writable, `PUT` and `DELETE` were answered
  with 507, the code `insufficientStorage` and `not saved`, and the state stayed as it
  was. With the file read-only and the folder writable, both were answered with 200.
- System configuration. The keys `mqttTls` (the setting that makes the connection
  use TLS) and `mqttTlsPin` were part of `GET /api/v1/system`. `mqttTlsPin` took 64
  lower case hexadecimal digits and an empty text, and anything else was answered
  with 422 and `expected 64 lowercase hex digits`. After an upload on a
  clock with the defaults, both were still the defaults. With `mqttTls` set to
  true and a pin set, an upload left both as they were.
- Pending. With MQTT switched on and no server behind the host, `pending` stayed
  `null`. A second container of the image that shared the network of the program,
  with `openssl s_server` and a certificate that it had made, made the program show
  the SHA-256 of that certificate as `pending`, as 64 lower case hexadecimal digits,
  with `ca` still `"public"`. Setting that value as
  `mqttTlsPin` made `pending` `null`, clearing the pin brought it back, and an
  upload of that certificate, or of another CA, made it `null` again. After a
  deletion of the CA it came back.
- Not seen: the routes on a TC002, that the clock then trusts only the uploaded
  authority for a broker that it connects to, a successful session with an uploaded
  CA, 507 on a clock, and what a TC002 answers for a text that `awtrix-linux` took.
  They are as the upstream description says.

#### Web UI routes

Seen on `awtrix-linux` 1.3.0 in containers of their own, and checked by
`tests/integration/test_web_ui.py`. Nothing here was seen on a TC001, an ESP32 or a
TC002. Some routes of the program accept a change only from its own web page. The
program decides by a marker header, which has its own name for each feature (the
sign-in with a provider and the keys of scripts), and by the header `Origin`. The
library sends them only for a client with `allow_web_ui_routes=True`.

- What was sent. The marker header with the value `1` and an `Origin` that was
  `http://` followed by the host and the port that the client sent as its `Host`
  header. The port was left out of both for port 80. A client without the option
  raised `WebUiRoutesDisabledError` for an operation that needs the headers, and
  the tests with a recording transport saw no request at all, so the library sends
  neither header unless it is allowed.
- The answers of the program to the client, with an operation that was built by
  hand for `/api/v1/scripthost?secrets=1`, which the program answers to its own web
  page and to a request without `Origin`: 200 on a port that is not 80, and a
  foreign `Origin` was answered with 403 and the code `forbiddenOrigin`. The
  integration test sends the same operation with the host name `localhost`.
- Names that no script holds. For a name that no script held, every request to the
  routes of the sign-in and of the keys was answered with 404 and the code
  `notFound`, whatever its headers, so a 403 was not seen before it. Reads of the
  list of both features were answered with 200 without any of the headers.
- A script with the lines `@oauth` and `@secret` that was installed for the checks
  and removed afterwards. Reads by its name were answered with 200 without the
  headers. A change was answered with 403 and the code `forbiddenOrigin` without
  headers, with the marker alone, with `Origin` alone, with the marker and a
  foreign `Origin`, with the marker of the other feature, with two `Origin`
  headers, with an `Origin` without the port or with `:80` for a `Host` that had
  another port, and with an `Origin` that had the scheme in upper case. The marker
  value `2` and an empty marker value were refused on the change of the keys and
  the delete of the sign-in only. It was taken with the marker `1` and an `Origin`
  that was `http://` followed by the `Host` text, with `https://` as well and with
  the name of the marker in lower case. The change and the delete of the keys and
  the delete of the sign-in were answered with 200, and the start and the code of
  the sign-in with 422 and `validationFailed` for the body `{}`, which means that
  the gate was passed.
- The comparison was one of text. A request with `Host: other.invalid` and
  `Origin: http://other.invalid` was taken, and the same `Host` with the real
  address as `Origin` was refused.
- Routes of the voice assistant. The capabilities of the container did not hold
  the flag `voice`. `GET /api/v1/voice`, `POST /api/v1/voice`,
  `POST /api/v1/voice/start`, `GET /api/v1/voice/start` and
  `DELETE /api/v1/voice` were answered with 404 and the code `notFound`, with
  and without the marker header `X-Awtrix-Voice` and an `Origin` header, so a
  403 was not seen before it. The output of the probe that sent them shows the
  message `unknown route`; the test asserts the code only. An operation that was
  built by hand and sent by a client with `allow_web_ui_routes=True` was
  answered with 404 and the code `notFound` too, although the headers on the
  wire were not recorded, and `voice.state()`, `voice.update()` and
  `voice.start()` raised `UnsupportedFeatureError`. By the upstream description
  the routes are on a TC002 only; the library decides by the flag `voice`.
  Nothing of them was seen on a TC002: not the answers, the limits, the codes of
  errors, the 409, the 422 or the headers of the answers.
- Not seen: any of this on a TC001 or a TC002, and what a clock with another
  firmware answers.

#### Speech voice

Seen on `awtrix-linux` 1.3.0 in containers of their own, and checked by
`tests/integration/test_speech.py`. Nothing here was seen on a TC001, an ESP32 or
a TC002. By the upstream description the route `/api/v1/speech/voice` is for the
platform `tc002` and exists only on a clock with a speaker, which answers 404
without one. The library sends `speech.voice()`, `speech.upload_voice()` and
`speech.delete_voice()` to the platform `tc002` and to a platform that it does not
know, and raises `UnsupportedFeatureError` for `esp32`, `esp32s3` and `linux`. No
capability flag is asked for.

- The capabilities of a plain container named the platform `linux`, had
  `audio.speech` as `false` and had no other key for a speech voice.
- `GET`, `PUT`, `DELETE` and a `POST` with a multipart file in a field `voice`
  called `voice.atts`, and a `POST` with a raw body of type
  `application/octet-stream`, were answered with 404, the code `notFound` and the
  message `unknown route`. The test asserts the code only.
- The three calls of the library raised `UnsupportedFeatureError` and sent only the
  request for the capabilities.
- The tests also read the capabilities with the platform id replaced by `tc002`,
  which is a change of the answer by the test and not an observation of a TC002.
  The calls were then sent once each and answered with 404, which the library
  raised as `NotFoundError`.
- A container that was started with `--board tc002`, a socket pair in place of the
  speaker helper and the built-in voice pack of the upstream source stopped at
  once with the message
  `Display startup failed: open TC002 SPI: No such file or directory`. The answers
  of the route were therefore not seen on `awtrix-linux` either.
- Upstream description only, and not seen: the answer with `name`, `language`,
  `version`, `bytes`, `uploaded` and `maxBytes` (2000000), a `name` of `null` and
  only `maxBytes` without a pack, a body of at most 2 MiB as multipart or raw, a
  pack of 1 to 2000000 bytes whose `pack.info` has a `name` and a `language` of at
  most 64 bytes each, the answers 400 `validationFailed` with a message, 413 and
  507, a delete that also answers 200 when nothing was uploaded, the storage of the
  pack in the private folder of the clock where it stays across restarts and
  updates, and the new voice from the next speech on.

#### Activation

Seen on `awtrix-linux` 1.3.0 in containers of their own, and checked by
`tests/integration/test_activation.py`. Nothing here was seen on a TC001, an ESP32
or a TC002. By the upstream description the routes `GET` and `PUT`
`/api/v1/activation` exist only while the capabilities say `"activation": true`,
and the clock answers 404 otherwise. The library sends `activation.get()` and
`activation.set()` only to a clock that reports the flag, and names no platform.

- The capabilities of a plain container named the platform `linux` and had no key
  `activation`.
- `GET`, `DELETE`, `POST` and `PUT` with the body `{"consent": false}` were answered
  with 404 and the body `{"error":{"code":"notFound","message":"unknown route"}}`.
  The body of the `PUT` never held `true`.
- `activation.get()` and `activation.set(False)` raised `UnsupportedFeatureError`
  (feature "the activation answer", platform `linux`) and sent only the request for
  the capabilities.
- `awtrix-linux` was started with `--activation-id` and 64 hexadecimal digits, once
  without and once with `--supervisor-fd 103`, with the network switched off. The
  first start wrote `--activation-id requires --supervisor-fd` to its error output
  and the second, as the container has no such descriptor, wrote `Supervisor
  channel refused: descriptor is not a SOCK_SEQPACKET socket`. Both exited with the
  status 2, and no supervisor channel was available, so no route was probed. The
  usage text, which the program prints for an unknown option, describes the option
  as `supervised only: reported once to the AWTRIX Hub as the clock's activation`.
- Upstream description only, and not seen: `{"consent": null}` while the question
  is unanswered, a `PUT` that answers with the same body as the `GET`, 400
  `invalidJson`, 422 `validationFailed` for a `consent` that is no boolean, 507
  `insufficientStorage`, the one report to the AWTRIX Hub as soon as the clock is
  online after a `true`, the stop of a report that was not sent yet after a
  `false`, the deletion of the answer by a factory reset, and 405
  `methodNotAllowed` for any other method than `GET` and `PUT`, which the library
  never sends. No test sent `true`.

#### Script sign-in

Seen on `awtrix-linux` 1.3.0 in containers of their own, and checked by
`tests/integration/test_oauth.py`. Nothing here was seen on a TC001, an ESP32 or a
TC002. The routes F88 to F93 follow the upstream description, and the library
sends them only to a clock of the platform `tc002` or `linux` that reports the
capability flag `oauth`. An ESP32 or ESP32-S3 clock that is paired with a script
host reports `oauth` for the script host and is refused. Only hosts that end in
`.invalid` and made up client IDs and codes were used, and no real provider and
no real code was ever sent.

- Capabilities. With scripting on, a plain container reported `oauth` and `secret`
  as true and the platform `linux`. After a restart with scripting off the flag
  was absent, and every route below was answered with 404 and the message
  `unknown route`.
- The list was answered with 200, `Cache-Control: no-store` and
  `{"redirectUri": ..., "apps": [...]}`. The redirect address was an `https`
  address of the project and not one of the container. Only scripts with an
  `@oauth` line were listed, in an order of the clock's own, and a line that could
  not be used was listed with `invalid` set, `provider` and `scope` empty and
  `pkce` false.
- A read of a script without a line, of a name that no script had and of a name
  with a dot was answered with 404 and `no @oauth line`. A path with a further
  segment other than `start` and `code`, and the name `a%2Fb`, were answered with
  404 and `unknown route`. The clock decodes `%2F`: a `POST` to
  `/api/v1/oauth/{name}%2Fstart` was answered with 200 as the start of the
  script, so that the library refuses such a name before it is sent.
- Saving a client. **A plain container answered every valid change with 422, the
  code `validationFailed` and the message `storage failed`**, as the private store
  of the program lies in the parent of its data folder, which was `/` and not
  writable. A container that was started with `--data /tmp/data`, and one with a
  data folder on a memory file system, answered 200. The integration test starts
  such a container of its own. What follows was seen on a container of that kind.
- Limits. A client ID of 256 characters was taken and one of 257, an empty one, one
  with a non-ASCII character and one with a tab were refused with `invalid client
  id`, while a space was taken. A secret of 512 characters was taken, and one of
  513 and one with a non-ASCII character were refused with `invalid client
  secret`. A value of another type, `null` and a string of 5000 characters were
  refused with `invalid field`, as was a `clearSecret` that was no boolean. An
  unknown key, `{}`, an empty body and `clearSecret: false` were taken. A secret
  together with `clearSecret: true` left no secret. An empty secret kept the saved
  one. A body above 8192 bytes and a body that was no object were answered with
  400 and `invalid JSON`.
- State. The same client ID kept an error that was set, and a new one dropped it,
  so that the state was `signedOut` again. A sign-out kept the client ID and the
  flag of a saved secret, and answered 200 also when nothing was signed in.
- Start. See the table row of F91. Every start gave a new state and made the
  earlier one unknown, and the state decoded as base64url to an object with the
  keys `r`, `a` and `n`.
- Finish. See the table row of F92. A made up code with the pending state was
  answered with 202, and the next read showed the state `error` with the reason
  `no connection`, as the container was started with the host of the token
  address pointing to its own loopback address.
- Headers. Without the marker header or without the `Origin` header, and with a
  foreign `Origin`, the changes were answered with 403 and the code
  `forbiddenOrigin`. A request to a script without a line was answered with 404
  before that.
- Methods. On the list, every method other than `GET` that was probed (`POST`,
  `PUT`, `PATCH`, `DELETE` and `HEAD`) was answered with 405, and with the message
  `allowed: GET` except for `HEAD`, which has no body. On `/{name}`, `PUT`, `PATCH`
  and `HEAD` were answered with 405 and `allowed: GET, POST, DELETE`, and on
  `/start` and `/code` `GET`, `PUT`, `PATCH`, `DELETE` and `HEAD` with 405 and
  `allowed: POST`. `OPTIONS` was answered with 204, and a trailing slash on
  `/start` and `/code` with 404.
- Upstream description only, and not seen: the behaviour on a TC002, to which the
  upstream pages limit the routes, the values that are kept over a restart of the
  program (the memory file system of the container was lost with it, so that
  this was not observable), the exchange with a real provider, the states
  `pending` and `signedIn`, and the answers 401 and 403 of a clock in the setup
  mode. The hardware tests never send any of the routes.

#### API keys

Seen on `awtrix-linux` 1.3.0 in containers of their own, one plain and one with
a data folder below a folder that the program could write to, and checked by
`tests/integration/test_secrets.py`. Nothing here was seen on a TC001, an ESP32
or a TC002. The routes F94 to F97 follow the upstream description, and the
library sends them only to a clock of the platform `tc002` or `linux` that
reports the capability flag `secret`. An ESP32 or ESP32-S3 clock that is paired
with a script host reports `secret` for the script host and is refused. Only
hosts that end in `.invalid` and made up scripts and values were used, and no
real key and no real host was ever sent.

- Capabilities. With scripting on, a plain container reported `secret` as true.
  After a restart with scripting off the flag was absent, and every route below
  was answered with 404 and the message `unknown route`.
- The list was answered with 200, `Cache-Control: no-store` and
  `{"apps": [...]}`. It held every script with an `@secret` line, also those whose
  lines could not be used, in an order of the clock's own that was not sorted. A
  trailing slash was taken for the list.
- A read of a script gave the keys in the order of the lines, with `label` and
  `help` empty where the line gave none, `hosts` sorted and without a repeated
  host, and `set` as false for a fresh script. A host with an underscore was not
  refused. A line without hosts, with a bad key, with five lines, with a key that
  was declared twice, with an unknown attribute, with a label of 200 characters
  and with a quote that was not closed was answered with 200 and `invalid`, with
  the text `@secret:` and one of `hosts needs 1-8 hosts`, `bad key`,
  `at most 4 lines`, `key declared twice`, `unknown attribute`,
  `label too long` and `unterminated quote`, and without `keys`.
- Names and paths. A script without an `@secret` line, a name that no script
  had, a name with a dot, one with a space and one of 33 characters were
  answered with 404 and `no @secret line`, also on the paths with a key. A path
  with a further segment and the name `a%2Fb` after a key were answered with 404
  and `unknown route`. A `GET` of a key was answered with 405 and `allowed:
  DELETE`, a `DELETE` of a script with 405 and `allowed: GET, PUT`, and the list
  with 405 and `allowed: GET` for `POST`, `PUT`, `DELETE` and `PATCH`. `HEAD`
  was answered with 405 and no body, and `OPTIONS` with 204.
- Saving. **A plain container answered every valid save with 422, the code
  `validationFailed` and the message `storage failed`** and saved nothing, which
  by the upstream source is because the private store of the program lies beside
  the data folder, which was not writable. A container that was started with
  `--data /tmp/data` answered 200 and `{"ok": true}`, and the next read showed
  `set` as true. The integration test starts such a container of its own. What
  follows was seen on a container of that kind.
- All or nothing. A request with a valid key and an undeclared key
  (`unknown key`), with a valid key and a number (`values must be strings`) and
  with a valid key and a value with a tab (`invalid value`) was answered with 422
  and changed nothing. A key that was not named kept its value, and `""` erased a
  key.
- Limits. A value of 512 bytes and one of 256 characters of two bytes were
  taken, and one of 513 bytes and one of 257 such characters were refused with
  `value too long`, so that bytes are counted. A tab, a line break, U+001F and
  U+007F were refused with `invalid value`, while non-ASCII characters and
  spaces at the ends were taken. A number, `null`, `true` and a list were
  refused with `values must be strings`. `{}` was taken. An undeclared key was
  refused with `unknown key`, also one of a form that no key has. An empty body,
  an array, a string, `null`, text that is no JSON and a body of 17027
  characters were answered with 400, the code `invalidJson` and the message
  `invalid JSON`; a body of about 15 000 characters was read as far as the check
  of the keys.
- Erasing. A `DELETE` of a key with a value erased it, and answered 200 also for
  a key without a value, so that it could be repeated. A key that the script did
  not declare, one of 25 characters, one with a leading digit and one with a dot
  were refused with 422 and `unknown key`. An encoded slash in the key, a slash
  after the key and a further segment were answered with 404 and `unknown
  route`. A script whose lines could not be used was answered with 422 and the
  reason of the line, for a save and an erase, also for `{}`.
- Headers. Without the marker header `X-Awtrix-Secret`, without the `Origin`
  header, with the marker `2` or `true`, and with a foreign `Origin`, a save and
  an erase were answered with 403 and the code `forbiddenOrigin`. A read needed
  neither header. A request to a script without a line, to an unknown name and
  to a path with a further segment was answered with 404 before that.
- Values. After a save, the list, the read, the list of the sign-ins, the list of
  the apps, the system configuration, the capabilities, the log of the clock, the
  source of the script and the log of the container did not hold the value.
- Lifetime. A reinstall of the script with the same line, and one with a new label
  and help text, kept the value. One with a changed `hosts=`, one with another
  name of the key and one with a second line that was not valid left the key
  without a value, and a script whose line was removed was answered with 404 and
  `no @secret line`. The value was still there after the container was
  restarted, with the data folder below a folder that could be written to.
- Upstream description only, and not seen: the behaviour on a TC002, to which the
  upstream pages limit the routes, the answers 401 and 403 of a clock in the setup
  mode, the skipping of the origin check while a login is set, `storage failed` on
  a TC002, that a script is given a key only for requests to its hosts, and that
  the keys are not part of a backup. The hardware tests never send any of the
  routes.

### Observed by hand

No test checks the following.

- In the list of the apps, `config` was true for the built-in apps and was not
  sent for a pushed app, also for one named like a built-in app. A pushed app
  that was not part of an order had `slot` as `null`.
- A name of the order that no app had (`ghost`) was listed with `enabled` true,
  `inLoop` false, its slot, `present` false, `origin` as `null`, and with no
  `config` or `icon`. A pushed app that was deleted while it was in the order
  kept its entry the same way, with `inLoop` false and no icon.
- When a pushed app that took the place of a built-in app was deleted, the
  built-in one came back in another position of the list than before.
- A new clock had its display on, with neither an overlay nor the mood light,
  and the default overlay settings.
- On a new clock, a request with only a brightness switched on a white light, and
  one with only a color or only `kelvin` a light with the brightness 120.
- After the container was restarted, the mood light was off, whether it had been
  on or off before. The color and the brightness that it had been given were
  gone: switched on again, it started out white with the brightness 120.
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
- A `kelvin` of -1, 0 or 900 led to the color of 1000, and 0 did so also with a
  color beside it. 100000 and 2147483647 led to the color of 40000, but larger
  numbers, such as 2147483648 and 4294967296, to that of 1000. The temperatures
  from 1000 to 1005 gave one color, and so did those from 38643 to 40000.
- A `brightness` of -1 or 511 read as 255, and one of -256 as 0. Numbers beyond
  signed 32 bits, such as 2147483658, -2147483649 and 4294967306, read as 0.
- The clock converted a `brightness` of another type: 99.9 read as 99, -1.5 as
  255, `"50"` as 50 and true as 1, while false, `null`, other strings, lists and
  objects read as 0.
- A `kelvin` of 3500.9 or `"3500"` led to the color of 3500. Other strings,
  true, false, `null`, lists and objects led to the color of 1000, also with a
  color beside them.
- Beside `kelvin`, also a color that is invalid, `null` or `""` was ignored.
- Some values that are no valid color were accepted instead of refused:
  `[256, 10, 20]` read as `#FF0A14`, the packed colors -1 and 16777216 as
  `#000000`, `["HSV", 1, 101, 1]` as `#030000` and the list `[1, 2, 3, 4]` as
  `#010203`.
- Also a body with its keys in capitals, and `[]`, `null` or 5 as the body,
  switched the light on with the remembered values. An empty body was refused
  like `{}`.
- A brightness setting that was changed while the light was on did not change the
  light, and was the brightness of the display after `DELETE`. With the automatic
  brightness switched on, the display state still reported that of the light.

#### Payload text and scrolling

Seen by hand, with raw requests to `PUT /api/v1/apps/pushed/{name}` and the
picture from `GET /api/v1/display/screen`, read several times a second. No
test checks this. Afterwards the app was deleted. The mood light stayed off.

- The periods `textBlinkMs` and `textFadeMs`: -1 and 0 gave plain text, and
  65535 and 1000000 a very slow effect. 2147483647 gave a text that stayed black for
  the whole observation, a fade stayed dim. 2147483648 and 4294967296 gave plain
  text, and 4294967896 acted as 600 in blinking and in fading. A fade together
  with a blink gave the fade.
- `textOffsetX` moved the text by two pixels for each step, although the
  documentation of the firmware says pixels: with the text centered, 0, -1, 1
  and 3 put its left edge at columns 18, 16, 20 and 24. 4294967299 and
  -4294967293 acted as 3. -1000 and 65535 put the text out of the picture.
  Values just beyond 2147483647 and -2147483648 could not be told apart from
  those, as the text was out of the picture.
- `scroll.speed`, `gap` and `holdMs` of -1 led to the status 422 with the field
  `scroll.speed`, `scroll.gap` and `scroll.holdMs`. A speed of 4294967296 acted
  as 0, a gap of 4294967306 as 10 and 4294967296 as 0, and a `holdMs` of
  2147483648 and 4294967296 as a very short one, while 2147483647 held the text
  for the whole observation. Large values up to 2147483647 were accepted.
- `scroll` as `{}` and as `null` changed nothing. `""`, `"bogus"`, `"Loop"` and
  an unknown field of the object led to the status 422 with the field `scroll`
  or `scroll.zzz`, a number to 422 with the field `scroll`.
- `null` as the value of `text`, `textBlinkMs`, `textFadeMs`, `scroll`,
  `textOffsetX` and `textInFront` led to the status 200, and the key acted as if
  it were left out. `textCase`, `font`, `textColor` and `textAlign` led to 422
  with the key as the field.
- `"text": []` and a fragment without `text` led to 200 and an empty text. A
  fragment with `"color": null` led to 422 with the field `text[0].color`. The
  `textColor` beside fragments was ignored, and a fragment without a color was
  white.
- `font` as `""` and as an unknown name led to 422, with the field `font`. The
  library does not check the name, as the fonts depend on the clock.
- A single emoji showed as a question mark.
- `textCase` `upper` and `asTyped` changed the picture of a mixed-case text, and
  `UPPER` led to 422. `textAlign` `start` and `end` put a short text against the
  left and the right border.

Not observed here, and left for a clock: that `textInFront` draws the text over
charts, the colors of a palette in a text, and the position of the text beside
an icon.

#### Payload icons

Seen by hand in the same way as the text and scrolling, on the build named
above (release 1.3.0, commit `8137cee`), with a solid 8 by 8 GIF that was
uploaded to `/ICONS` and sent as a data URL. The display was 52 by 16 pixels
with `enlargeApps` on. No test checks this. Afterwards the app and the
uploaded file were deleted, and the container was removed. The mood light was
not touched.

- An 8 by 8 GIF or JPEG in a data URL, and an uploaded ID, filled the left 16
  by 16 pixels, and the text was centered in the rest. A JPEG of 16 by 16 pixels
  showed a part of 8 by 8 at its own size. A GIF of 16 by 8 pixels filled 32 by
  16, and one of 60 by 8 pixels, which is wider than the display, was not shown.
- An ID that has no file led to the status 200 and a centered text. An ID of 64
  characters led to 200 and one of 65 to 422 with the field `icon`. An ID of 22
  letters of two bytes each was accepted, and one of 40 was refused. Where the
  limit lies in between was not examined.
- A PNG data URL, plain base64 without `data:`, the type `image/jpg`, a type
  with a dot instead of the semicolon (`gif.Base64`) and a newline within the
  base64 led to 422 with the field `icon`. An uppercase `Data:` and `;Base64`
  were accepted, and a missing padding was too. A JPEG sent as `image/gif`, a GIF
  sent as `image/jpeg` and an image of only its first bytes led to 200 and no
  icon. A data URL of 20000 bytes was accepted.
- A web address that cannot be reached led to 200, no icon and the same space
  for the text as an icon has.
- `null`, a number, `true`, a list, a fraction and `""` as the `icon` led to 200
  and no icon.
- `iconMode` took `fixed`, `pushOnce` and `push`. `"Push"`, `""`, a number,
  `true` and `null` led to 422 with the field `iconMode`.
- `iconGap` moved the text by two pixels for each step: with 0, 1 and 5 its left
  edge was at columns 26, 28 and 32, and with 128 it was out of the picture.
  129, -1, 1.5, `"1"`, `null`, `true`, 2147483648, 4294967297, 4294967301 and
  9223372036854775808 led to 422 with the field `iconGap`, so nothing wraps.
- `iconOffsetX` moved the icon by two pixels for each step: with 0, 1 and 3 its
  left edge was at columns 0, 2 and 6, and with -1 two pixels of it were cut off
  at the left. 4294967299 and -4294967293 acted as 3, and 9223372036854775808
  as -1. A value of 1.5 acted as 1, and `"1"`, `true` and `null` as 0. 1000,
  -1000, 2147483647, 2147483648, -2147483648 and -2147483649 put the icon out of
  the picture.
- `icons` took up to four objects, and five led to 422 with the field `icons`.
  `[]` was accepted. `null`, `{}` and a string led to 422 with the field `icons`,
  and a list of strings to 422 with the field `icons[0]`. An object without
  `icon`, with an empty or a `null` icon led to 422 with the field
  `icons[0].icon`, and an unknown key to 422 with `icons[0].zzz`. A position of
  -65535 and 65535 was accepted and put the icon out of the picture. -65536,
  65536, 4294967299, 1.5, `"1"`, `true` and `null` led to 422 with the field
  `icons[0].x` or `icons[0].y`, so nothing wraps. A data URL in an object was
  accepted. How far a step of the position moves an icon, and whether the icons
  leave the text its space, was not measured.
- `{"icon": ""}` and `{"icons": []}` as the whole body of an app or a
  notification led to 200, as did `{}` for a notification.

#### Payload charts, progress, background and effects

Seen by hand on the same build (release 1.3.0, commit `8137cee`) as the icons,
with raw requests to a pushed app and a look at `display.screen()` once the app
was shown. The display was 52 by 16 pixels. For these tests `enlargeApps` and
the automatic transition were switched off in the settings of the container, so
one step of a position is one pixel here, not two. No test checks this.
Afterwards the app was deleted, the global overlay was left as it was, and the
container was removed. The mood light was not touched.

- `barChart` and `lineChart` with 17 and with 40 values were drawn like the
  first 16, with the status 200. A bar chart was drawn at three pixels per bar
  with 16 values. A line chart spread its values over the whole width.
- Of the values of a chart, a fraction was cut to a whole number (1.5 as 1, 3.7
  as 3, 0.9 as 0, -0.5 as 0), and a `str`, `true`, `false`, `null`, a list,
  an object and 1e30 counted as 0. All of them led to 200. The key as `null`
  drew no chart, and a number, a string, an object and `true` instead of a
  list drew none either.
- Values of 32 bits wrapped around: 4294967299 and -4294967293 were drawn as
  3, and 4294967300 as 4. Beyond that, a value of 134217728 or more, and one
  of -134217729 or less, was drawn wrongly: 134217727 gave a full bar,
  134217728 an empty one, and -134217729 a full one. 2147483647 and
  2147483648 were empty, 2000000000 was full. The limit is a 32-bit product
  with the 16 rows of the display, as far as these numbers show, which was
  not tried on another size. With the autoscale on, 2147483647 beside a 1
  emptied both bars.
- With the autoscale off, a bar was twice its value in pixels tall up to 8, and
  higher values and 8 gave a full bar. Negative values drew nothing. With the
  autoscale on, the range went below 0 and a bar of -3 was drawn. `[]` drew
  nothing, a `lineChart` of one value drew nothing, and one of two equal values
  drew a line across the width.
- `chartAutoscale` as 0, 1, 2, `"false"`, `"true"`, `""`, 1.5, `null`, `[]` and
  `{}` acted as true, and was true when it was left out.
- `chartColor` took `#RRGGBB`, `#RGB`, a color without `#`, a list of three
  numbers (300 acted as 255, and a fourth number was ignored) and a number
  such as 16711680. `"palette"` in any case without a palette drew white, and
  with a palette in the payload the colors of that palette. `null`, `""`,
  `"red"`, an HSV object, `true`, a list of two and an invalid hex led to 422
  with the field `chartColor`. 0 was accepted and drew nothing.
- Beside an 8 pixel wide icon, a chart began in column 9 with the default gap
  and in column 11 with `iconGap` 3, and in column 8 with a gap of 0.
- `progress` of 0 and 1 left the row in the track color, 50 filled 26 of 52
  pixels, 99 filled 51, and 100, 101, 150 and 1000 filled all 52. -1, -2 and
  -100 drew no bar. 50.5 filled like 50 and 99.9 like 99. `"50"`, `"50%"`,
  `true`, `false`, `null`, a list, an object and 1e30 drew no bar. All of them
  led to 200.
- Of the 32-bit values, 2147483647 and -2147483649 filled the row, and
  2147483648, -2147483648, 4294967295, 4294967246 and 2147483698 drew no bar.
  4294967346 filled half the row and 4294967397 all of it. So the number
  wraps around.
- `progressColor` as `"palette"` or `"Palette"` drew the default green
  without a palette, and the colors of the palette with one. `null` led to
  422 with the field `progressColor`, while a list of three numbers and
  `#f0f` were accepted. The clock read a word of hex digits, such as `"bad"`,
  as a color, so an invalid color is not always an error there.
- `progressTrackColor` took a color, and `"palette"`, `"Palette"` and `null`
  led to 422 with the field `progressTrackColor`. A track of `#000000`
  showed as no track.
- The bar began right after an 8 pixel wide icon, and `iconGap` of 3 did not
  move it.
- `backgroundColor` took the same forms as a color and filled the whole
  display, also behind a text. `null`, `""`, `"red"`, `"palette"` and an HSV
  object led to 422 with the field `backgroundColor`. `#000000` drew black.
- With an `effect`, `backgroundColor` was not drawn, and with `effect` as `""`
  or `null` it was. A text was drawn over an effect.
- The clock listed the 19 effects of the documentation in `effects` and 16
  of them in `paletteEffects`. Each of the 19 led to 200 and drew something,
  from a few pixels to the whole display. `pacifica` in lowercase, in
  uppercase and in mixed case led to 200 too. `""` drew no effect. `" Plasma"`,
  `"Plasma "`, `"Plasma/"`, `"Nope"` and a name with a newline led to 422
  with the field `effect`. A number, `true`, `null` and `[]` led to 200 and
  no effect.
- `effectSpeed` led to 200 for every value that was tried: 0.1, 0.05, 0, -1, 10,
  10.5, 1e308, 2, `"2"`, `true`, `null`, a string, a list and 0.0999. The pace
  of the effect `MovingLine` was counted as the number of changed pictures in
  three seconds of reads. 0.1 gave 3, 1 gave 29 and 10 gave 57. 0 and -1 gave 3
  like 0.1, so they were moved to 0.1. A speed of 0.5 gave half the changes of 1
  and 2 gave twice as many. Speeds from 3 up reached the rate of the reads, so
  whether a speed above 10 is moved to 10 was not seen. `"2"`, `"0.1"`, `true`,
  `null`, a string and a list gave the pace of 1.
- `overlay` took `drizzle`, `frost`, `rain`, `snow`, `storm` and `thunder`,
  in any case, with 200. `" rain"`, `"rain "` and `"hail"` led to 422 with
  the field `overlay`. `""`, `null`, a number, `true` and `[]` led to 200 and
  no overlay. The overlay of the whole display was changed to `snow` and put
  back to nothing afterwards. Which overlay wins over the other, and whether
  `effectSpeed` changes the overlay of a payload, was not examined, as the
  overlays are animated.
- An icon as wide as the display (52 pixels) was drawn without the background
  color and without the effect, and the rows outside the icon kept what the
  display showed before. An icon of 51 pixels had the background beside it, and
  one of 53 and of 60 was not drawn, so the background was drawn as without an
  icon. With an effect, an icon of 8, 16, 26 and 51 pixels was drawn over the
  effect.
- Of what the upstream documentation says (`reference/payload.md` and
  `reference/limits.md` of awtrix-ng at commit `8137cee`), the count of a
  `progress` above 100 as 100, the drop of chart values after the 16th and
  the move of a speed of 0 or below to 0.1 were seen here. The move of a
  speed above 10 to 10 was not.

#### Payload palettes

Seen by hand on the same build (release 1.3.0, commit `8137cee`) with raw
requests to a pushed app and to the notification route, and a look at
`display.screen()` once the app was shown. A chart of the values 1 to 16 with
`chartColor` as `"palette"` and a text with `textColor` as `"palette"` showed
the colors. No test checks the result for a pushed app. The container was
removed afterwards, and no clock was used.

- A palette of 0, 17, 20 and 100 colors, and of no stops and of 17 and 100 stops,
  led to 422 with the field `palette`, for a pushed app and for a notification.
  1, 2 and 16 colors and stops led to 200. This is what the overlay did too. One
  page of the documentation of the firmware says that colors after the 16th are
  dropped, and another that more than 16 are refused. The second was right here.
- `Ocean`, `ocean`, `OCEAN` and `Rainbow` led to 200 and drew their colors.
  `fff`, `nope`, `a b`, `../x`, a name with a newline and one of 70 letters led to
  422 with the field `palette`. `""` and `null` led to 200 and drew a chart in
  white, as without a palette. A `dict`, a number and `true` as the palette led to
  422.
- Of stops, a position of 0, 100 and 50 led to 200, and -1, 101, 255, 256,
  1000, 65536, 2147483648 and 4294967346 to 422 with the field `palette`, so
  nothing wraps. `"50"`, `null` and `true` as a position led to 422 too.
  Fractions led to 200 and were cut to a whole number: 50.5 drew as 50, 99.9 as
  99, 100.5 and 100.9 as 100, and -0.5 and 0.001 as 0. -1.0 led to 422.
- A stop without `pos`, without `color` or with a `null` color led to 422. An
  extra key in a stop was ignored. A color as `#RRGGBB`, as a list of three
  numbers, as a number and as an HSV list was taken. A color beside stops, in
  either order, led to 422. A list of lists of three
  numbers was taken as colors.
- Two stops with the same position drew an almost hard edge. Stops given from the last
  position to the first drew the same as sorted ones. A single stop drew one
  color. A first stop at 50 filled the part before it with its color.
- `paletteBlend` as `false` drew steps between the colors, and `true` and
  leaving it out drew the mixed ones. `0`, `1`, `"true"`, `"false"`, `null` and
  `{}` led to 200 and drew the mixed colors, as `true` does.
- `paletteSpan` of 0 stretched the palette over the text. 24 and 5 gave shorter
  runs, repeated along the text. 1 drew every column with the first color. 65535,
  65536, 2147483647, 2147483648, 4294967296, 4294967301 and 1099511627776 drew
  the first color nearly all along, so a number does not wrap at 16 or 32 bits.
  -1, -24 and -2147483648 drew like 0. 1.5 and 1.0 drew like 1, and 24.9 like 24.
  `"5"`, `null` and `true` drew like a span that was left out. All led to 200.
- `paletteSpeed` of 0, and leaving it out, kept the colors still. 0.05 moved
  them slowly, and 0.5, 1, 2, 5, 10, 10.5, 20 and 100 moved them. -1 and `"1"`,
  `null` and `true` kept them still. All led to 200. At 10, 20 and 100 the reads
  were too far apart to tell the pace, so what a speed above 10 does was not
  seen. The upstream documentation gives only the range of 0 to 10. 1e9 gave no
  usable picture.
- Without a palette, `paletteBlend`, `paletteSpan` and `paletteSpeed` changed
  nothing, and `palette` as `null` beside `paletteSpan` led to 200. A text with
  `textColor` as `"palette"` and no palette looked like a plain text. A text with
  a palette and no `textColor` looked plain too, and a `textColor` of its own
  beat the palette.
- On the notification route a palette of 17 colors, one of no colors and one
  with a position of 101 led to 422. A position of 100.7, a name and `null` led
  to 200.
- Not looked at: palettes in effects, which gave no usable picture in this
  run, palettes with `textBlinkMs`, a palette file that was uploaded, and
  the same palette on two apps. That a file wins over a built-in palette of the
  same name was not checked.

#### Payload drawing

Seen by hand on the same build (release 1.3.0, commit `8137cee`) with raw
requests to a pushed app and, where it says so, to the notification route, and a
look at `display.screen()` once the app was shown. The display was 52 by 16
pixels. `enlargeApps` and the automatic transition were switched off for most of
this, so one step of a position is one pixel, and `enlargeApps` was switched on
again for the last item. No test checks this. The container was removed
afterwards, and no clock was used. The first reads after changing `enlargeApps`
showed an old picture until the container was restarted.

- Positions: 0 to 51 and 0 to 15 were drawn at that place, -1, 52 and 16 drew
  nothing, and 32767, 32768, 65539, 2147483647, 2147483648 and 2147483651 were
  not drawn either, so there is no wrap at 16 bits. 4294967299, -4294967293 and
  1099511627779 acted as 3, so the numbers wrap at 32 bits. 9223372036854775808
  drew nothing. A fraction was cut toward 0 (1.5 acted as 1, 3.7 as 3 and -0.5
  as 0), and `1.0` and `100.0` acted as whole numbers. `"3"`, `true` and `null`
  led to 422 with the field `draw[0]` and the message `expected numbers`.
- Sizes: a `rect` or `rectFill` of 1 by 1 was one pixel, and of 5 by 4 covered
  columns 5 to 9 and rows 5 to 8. A `w` or `h` of 0 and -1 drew nothing. A
  circle with a radius of 0 was the middle pixel, one of 1 was 4 pixels for the
  outline and 5 for the filled one, and a radius of -1 drew nothing. A `line`
  was the same from either end, a line of one point was one pixel, and one from
  (-5, -5) to (60, 20) showed the part that crosses the display. 4294967299 as a
  width, a height or a radius acted as 3. A string, `true` and `null` as a size
  led to 422 like a position.
- Large sizes: a filled shape took the time that it takes to go over all of its
  pixels, and the clock answered nothing else meanwhile. A `rectFill` of 100000
  by 100000 took 11 seconds. A `circleFill` of 10000 took 1 second, of 30000 4
  seconds, and one of 100000 did not end within 6 seconds. A `rectFill` of
  2147483647 by 2147483647 and a `rect` of that size did not end within the 6 to
  10 seconds that were waited, and a line from (0, 0) to (2147483647, 2147483647)
  took 4 seconds. A line from -2147483648 to 2147483647 took 10 seconds. A
  `rectFill` as wide as 2147483647 but 4 rows high ended at once, so the time
  follows the area. The container had to be restarted after each stall, which
  lost the app and kept the settings.
- Colors: `#RRGGBB`, `RRGGBB`, `#RGB`, `RGB`, a packed number, `[r, g, b]` and
  `["HSV", h, s, v]` were drawn alike. A color of `["HSV", 120, 100, 100]` was
  green. 300 as a channel acted as 255, and -1 as 0. A fourth number in an RGB
  list and a fifth in an HSV list were ignored. 16777216 and -1 as a packed
  number drew nothing. `"red"`, `""`, `"palette"`, `"Palette"`, `null`, `true`,
  1.5, an object, a list of 2, `["HSV", 0, 100]`, `["hsv", 0, 100, 100]`, a hex
  with 4 or 7 digits and a color with a space led to 422 with the field
  `draw[0]` and the message `invalid color`.
- A command that has no color was drawn in the text color of the clock
  (white), and in the `textColor` of the payload when it had one, also when
  that was `"palette"` with a palette, which drew white. For `text` too. `null`
  as the last value led to 422 for `pixel`, `rect` and `text`.
- `pixels`: with no point, with a color and an odd number of numbers, with
  `[1, 2]` as a pair and with a point of a string or `null` it led to 422 with
  the message `expected color and x, y pairs` or `expected numbers`. `null` as
  the color drew in the text color, and a packed number, `[r, g, b]` and an HSV
  list worked as the color. `["pixels", 1, 2, 3]` took 1 as the color and drew
  a pixel of that color at (2, 3). 1000 points were drawn, and a point at
  4294967299 acted as 3. A point at -1 and at 52 drew nothing.
- `bitmap` with bytes in base64: exact data drew all of its pixels. With one,
  two or three bytes too few, a pixel that the bytes did not complete was not
  drawn, and the pixels before it were. With one or three bytes too many, all
  the pixels were drawn and the extra bytes were dropped. All led to 200. A 3 by
  1 bitmap with four pixels of data drew three. `""` and `[]` drew nothing. A
  `w` or `h` of 0, -1 and -2 drew nothing with any data, with `""` and with
  `[]`, with 200. A width of 2.5 acted as 2, and `"2"` led to 422. A width of
  4294967298 acted as 2. The part of a bitmap beyond the display was cut off,
  and one at (-1, -1) showed its last pixel at (0, 0). A bitmap of 52 by 16 was
  drawn whole, also from a notification, and one of 60 by 2 showed 52 columns.
- `bitmap` with a list of colors: any form of color worked, and the list could
  mix forms. A short list left the rest unlit and a long one dropped the rest.
  `null` and `"red"` in the list led to 422 with `invalid color`. A black pixel
  drew nothing.
- Base64 of a bitmap: the standard form and the form without the padding were
  accepted, and an embedded newline or space, a trailing space, a `data:` prefix,
  characters outside the alphabet, the URL form with `-` and `_` and a color such
  as `"#f00"` led to 422 with `invalid base64`. The text `"hello"` was taken as
  base64 for bytes that gave one pixel, so a text that happens to be valid
  base64 is not told from data. Data that decoded to fewer bytes than a pixel
  drew nothing. A number, `null`, `true` and an object as data led to 422 with
  `expected base64 or colors`, and no data and an extra value to 422 with `wrong
  number of values`.
- `text`: it was drawn at `x`, `y` with `y` as its top row, and the same text at
  `y` 0, 1 and 2 moved by one row each. A `y` of 16 drew nothing and one of -3
  cut off the top. A text of 20 or 5000 or 100000 `W` was cut off at the edge of
  the display and not wrapped. An empty text drew nothing. A newline alone
  was drawn as one mark of a letter width, `A`, a newline and `B` were as wide as
  `A`, a mark and `B`, so there was no line break. A tab and a NUL between letters
  were drawn as such a mark too, and so was an emoji. A quote and a backslash
  were drawn. None of them led to an error. A lower case `a` stayed
  lower case, with `textCase` as `"upper"` and with the global `uppercase`
  setting on. The `font` of the payload applied: `Hg` took other sizes in
  the 12 fonts of the capabilities. A number, `null`, `true`,
  a list and an object as the text led to 422 with `expected text`.
- Shapes of the list: `null`, a number, a string, an object and `true` as `draw`
  led to 422 with the field `draw` and the message `expected an array`. A
  command that was not a list, an empty list or a list that began with a number
  led to 422 with `draw[0]` and `expected [name, ...]`, an unknown name, one in
  other case such as `"RECT"` and `"rectfill"` and one with a space to 422 with
  `unknown command`, and a wrong number of values to 422 with `wrong number of
  values`. The field names the place of the bad command (`draw[1]`). `{}` as the
  whole body led to 422 with `body required`.
- A drawing was replaced by a new push of the same app: a body without `draw`
  and one with `draw` as `[]` showed no drawing, and `{"draw": []}` alone was
  accepted. `null` was refused, so it does not remove a drawing.
- Count and size: 3000, 30000 and 100000 commands were drawn up to the last
  one, with 100000 commands in a body of 2.8 MB. A text of 3 MB and a
  bitmap list of 10000 colors were accepted too. No limit of 8192 bytes was
  seen, but it is the limit that the documentation gives for an ESP32.
- Order and layers: of two overlapping `rectFill`, the later one showed in the
  overlap. A drawing as large as the display hid the `backgroundColor`, an
  `effect` and, unless `textInFront` was true, the text. With `textInFront` the
  text was drawn over it. An icon of 8 by 8 pixels, a progress bar, a bar chart
  and a line chart were drawn over the drawing. A weather overlay was drawn over
  it too. A single pixel drawn beside a scrolling text did not move with it.
  The notification route drew a drawing as well.
- `enlargeApps` on, as the build has it by default: a drawing was made on a grid
  of 26 by 8, and each step was a block of 2 by 2 pixels. A pixel at (25, 7)
  was at columns 50 and 51 and rows 14 and 15, and a pixel at (26, 0), (26, 7)
  and (0, 8) drew nothing. A filled rectangle of 40 by 20 filled the whole
  display, a bitmap of 2 by 2 colors one of 4 by 4 pixels, and a `line` from (0,
  0) to (25, 7) crossed the display. A `y` of 1 put an `A` on rows 2 to 11,
  which are the rows of the same text in the `text` of the payload. That the
  grid is 26 by 8 on a TC002 was not seen on one.
- Not looked at: the commands on a TC001 or a TC002, an effect or a palette
  together with `text`, and what a very large bitmap does when the memory of a
  real clock is short, which a note of the release 1.2.2 of the firmware speaks
  of.

#### Notifications

Seen by hand, with raw requests to `POST /api/v1/notifications`, and the screen
capture. No test checks it, apart from what the section above lists.

- `durationMs`: unset, 0, -1, -2147483648, `"5000"`, `null` and `true` all gave
  the time of about 6.9 seconds that a notification has by default. 1500 gave
  about 1.3 seconds, and 2000.0 about 1.9. 1.5 gave a notification that was
  gone after a fraction of a second, so the fraction was cut. 2147483647,
  2147483648, 4294967296, 4294968296, 2^40, 2^63-1 and 2^63 all stayed beyond
  the 12 to 16 seconds that were watched, so nothing wrapped, and each was
  answered with 200. The times were read from the capture every 0.25 to 0.5
  seconds, so they are rough.
- `repeat`, with a long scrolling text: unset, 0, 1, `"1"`, `true` and `null`
  took about 11.2 seconds. 2 took 13.8 seconds. 4294967298 (2^32+2) took 13.8
  seconds as well, so it wrapped to 2, and 2147483648 gave another time, about
  10.7 seconds. A `repeat` of -1 gave 8.5 seconds, -2147483648 gave 17.0 seconds
  and 1.5 gave 10.7 seconds, so a negative number was no off switch and gave no
  steady time. A `repeat` inside `scroll` led to 422 with the field
  `scroll.repeat`. A test with a text that fits was not conclusive.
- Combinations: with fragments in `text`, a `textColor` at the top changed
  nothing on the screen. A `backgroundColor` together with an `effect` showed
  no pixel of the background color, which alone filled the screen. A `blink` and
  a `fade` together could not be told from the capture, which was read too
  coarsely: with only the fade it never went dark, with only the blink it did,
  and with both it went dark once in eight pictures.
- Content: `{"text": "hi"}` drew 64 pixels, and `{"progress": 0}` drew its bar.
  `{}`, a body with only a `name`, only `hold`, and an empty `text`, `icon`,
  `icons`, `draw`, `effect`, `overlay` or `sound` were answered with 200 and drew
  nothing, as did a black `backgroundColor`. A key that is not known led to 422.
- Names: `active` was case sensitive, as `Active` and `ACTIVE` were dismissed by
  their names, while a notification named `active` could not be, as that name
  dismissed the one that was shown. An empty name was queued, but the route
  `/api/v1/notifications/` was unknown and answered 404. A slash, `.` and `..`
  could be dismissed with percent encoding. Names of 1 to 4096 characters, with
  a space, `%`, `?`, `#`, a backslash, characters beyond ASCII and a control
  character, were dismissed with percent encoding, and the clock decoded the path
  once: `a%20b` as a name needed `a%2520b`. A name that was a number, `true`,
  `null`, a list or an object was queued without complaint. Two notifications
  with the same name were dismissed one for each request. `active/` and
  `active/x` were unknown routes.
  Other line separators than the line feed and the carriage return, such as
  U+2028, were tried only once.
- `sound`: `null`, `""`, a name that is not stored, an RTTTL melody, a list and
  `{"file": ...}`, also with `loop`, were answered with 200, not with 503 as
  `audio/play` does, and no sound was heard. `[]` led to 422 with the field
  `sound`, and a lone station to 422 with the field `sound.station`.

What was not seen: that a sound is played, as the container has no audio; what
`hold`, `stack` and `wakeup` do on a clock, which was seen only on the screen of
the container, where `wakeup` was not tried at all; the order of the queue on a
clock; the limit of 32 on a clock; and any of this on a TC001 or a TC002. The
upstream documentation says that `lifetimeMs` and `lifetimeExpiry` are ignored
on the notification route. On `awtrix-linux`, `lifetimeMs` was, but a wrong
`lifetimeExpiry` was refused, see Pushed apps.

#### Pushed apps

Seen by hand, with raw requests to the routes of the apps, the
list from `GET /api/v1/apps` and the screen capture, in a new container. No test
checks it, apart from what the section above lists. Every app was deleted
afterwards.

Lifetime:

- `lifetimeMs` of 1 and 100 removed the app within 0.2 seconds, and 2000 had
  removed it by 3.7 seconds. A negative number (-1, -2147483648), 0,
  2147483647, 2147483648, 4294969296, 2^40, 2^63-1, 2^63 and 2^64+5 all left
  the app there after 8.7 seconds, and each was answered with 200. A wrap at
  32 bits would have removed 4294969296 after 2 seconds.
- A fraction was cut: 1.5 acted as 1. A text (`"2000"`), `true`, `null` and a
  list were answered with 200 and the app stayed, so they were ignored.
- A push of the same name with a new `lifetimeMs` of 3000, 2 seconds after the
  first, started the count again. A push without a lifetime of an app that had
  one of 1500 made it stay for good.
- A `lifetimeExpiry` of `remove` and `mark` was accepted, also without a
  `lifetimeMs`, where the app stayed. `Mark`, `MARK`, `""`, `null`, `keep`, 1
  and `true` were answered with 422, `validationFailed`, the message `must be
  one of: remove mark` and the field `lifetimeExpiry`.
- `remove`: the app was gone from the list. A list of the order that had named
  it still had an entry for it, with `present` false, `origin` null and
  `inLoop` false, and its slot. If the app was the one that was shown, the screen
  showed something else afterwards.
- `mark`: after the lifetime, the list still had the app, as present, without
  another key. On a screen of 52 by 16 pixels, a frame of the color `#6E0700`
  (7210752) was drawn around the app while it was shown, 2 pixels thick, which is
  one pixel of the half-size grid that the program draws on, with 256 pixels
  of that color. The text was drawn
  inside it, and an app with an icon had the same 256 pixels. Pushing the app
  again without `lifetimeExpiry` removed the frame, and none was there before
  the lifetime had passed. This was seen only on `awtrix-linux`, not on a TC001
  or a TC002.
- On the notification route, `lifetimeMs` of 500, -5 and `"abc"` were answered
  with 200 and made no app, and `lifetimeExpiry` of `mark` with 200. A
  `lifetimeExpiry` of `"bogus"` was answered with 422, as above, so the word is
  checked there. This closes the question that was left open for notifications.
  An unknown key such as `duration` was refused with 422 and `unknown field`.

Keys and bodies:

- `name`, `hold`, `stack`, `wakeup`, `sound` and an invented key were answered
  with 422, `unknown field` and that key as the field, and nothing was stored.
- `layout` exists on this platform: `{"layout": {"x": 1}}` with a `text` was
  answered with 422, `not allowed with layout` and the field `text`.
- An empty body and `{}` were answered with 422, `body required`, also for a
  name that had an app, which stayed as it was. `null`, text that is not JSON,
  `"a"` and 5 were answered with 400 and `invalidJson`, and a body that was
  not JSON by its content type (`text/plain`, none) with 415.
- The clock took `{"durationMs": 5000}`, `{"lifetimeMs": 5000}`, `{"repeat": 2}`,
  a `text` of `""`, an `icon` of `""`, a `draw` of `[]` and a lone
  `backgroundColor` of `#000000`, and made an app of each. The library refuses
  the first four kinds, the ones that hold nothing to show, and sends a black
  background.
- More than 4 icons were answered with 422, `at most 4 icons` and the field
  `icons`, and 4 with 200. A text of 8 KB, 100 KB and 1024 KB was answered with
  200 and made one app, and the version route answered afterwards. The
  upstream documentation names 8192 bytes for an ESP32, which was not tried.
- An `[]` made no app and was answered with 200, `[1]` and `["a"]` too, and
  `[{}]` made a blank app `name0`. A list with an element that was not an object
  next to one that was made the object's app only.

Names:

- Refused with 400 and `invalidName`, with the field `name`, on a push and on a
  delete: `a.b`, `.`, `..`, a space, `%20`, a slash and `%2F`, 33 characters,
  `%C3%A4` (a character beyond ASCII), `%00`, `~`, `:` and `+`. 32 characters were
  accepted, and `%41` was decoded to `A`. `%0A` (a line feed) was answered with 404.
  An empty name was refused with 400 on a push and was an unknown route on a
  delete.
- `active`, `next`, `previous` and `order` were refused on a push with 400. A
  delete was answered with 405, `methodNotAllowed`, also written with `%6E` or
  `%61`, since the clock has routes of its own for them. `Active`, `ORDER` and
  `Next` were names like any other, and pushing them was answered with 200.
- `Time`, `Date`, `Temperature`, `Humidity`, `Battery`, `Status` and the names
  `time` and `TIME` were accepted on a push. `Time` and `Date` replaced the
  built-in entry in the list, and a delete brought it back. The others were
  one more pushed app. Nothing was seen go wrong, so the library has no list
  of built-in names.
- A list pushed to `stocks`, after an app `stocks0` had been pushed on its own,
  replaced `stocks0` by the child and added `stocks1`. An object pushed to a name
  after a list left the children and added the app of that name; a list pushed
  after an object did the same.
- The names of the children were taken up to 34 characters: a name of 31
  characters made children of 32 characters for 0 to 9 and of 33 for 10, a name
  of 32 made 33 and 34, all answered with 200. A child with more than 32
  characters could not be deleted by its name (400, `invalidName`), but a
  delete of the base name removed it. The library refuses such a list.

Order, delete and replace:

- The route `PUT /api/v1/apps/order` took `{"disabled": [], "order": [...]}`.
  A bare list and an object with only `order` were answered with 400 and
  `invalidJson`. The library has no method for it yet.
- A pushed app that a list of the order named kept its entry after a delete, with
  `present` false, as above. After a push of the same name, the app had the slot
  it had had. Pushed again after a delete, an app was added at the end of the
  pushed apps: after `a1` had been deleted and pushed, the order was `a2`, `a3`,
  `a1`.
- A delete while the app was shown was answered with 200, and the screen showed
  another app afterwards.
- With 49 or 50 apps in a list, the push was answered with 200, and with 51 with
  507, `insufficientStorage` and `storage full`, which stored none of the apps.
  A list of 50 next to one app was answered with 507 as well, and the app stayed.

By the upstream documentation and not seen: that the pushed apps are in the
memory of the clock and are gone after a restart, which was not tried; that the
frame of `mark` on a clock, as only the program was watched; and
the 50 apps and the 8192 bytes on a clock. Nothing of this was seen on a TC001 or
a TC002, which were only read.

## Hardware read tests of the audio, the files and the icons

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

What no hardware test does on a clock, as the hardware transport refuses it with
every option:

- uploading a file (`files.upload`) or an MP3 file (`audio.mp3.upload`);
- deleting a file (`files.delete`), an MP3 file (`audio.mp3.delete`) or a melody
  (`audio.melodies.delete`);
- renaming an icon (`icons.rename`) or an MP3 file (`audio.mp3.rename`);
- saving a melody (`audio.melodies.save`), and saving or removing the link of an
  icon to its hub (`icons.set_origin`, `icons.delete_origin`);
- replacing the radio stations (`audio.stations.replace`);
- playing or stopping a sound (`audio.play`, `audio.stop`), or playing a clip
  (`audio.play_clip`);
- changing or resetting the settings (`settings.update`, `settings.reset`).

The download of a file (`files.download`) is passed for one flat file of
`/ICONS`, `/MELODIES` or `/PALETTES`, and no hardware test downloads one.

## TC001 (`esp32`, firmware 1.3.0)

Read with `GET` requests only, on 3 December 2026. Nothing was written to the
clock. The display was on, without an overlay and the mood light.

- The display was 32 by 8 pixels, as `capabilities.display` said. That size can
  differ per device: this clock's capabilities said that the width can be
  configured.
- `enlargeApps` was not present in its settings.
- `display.screen()` answered with `width`, `height` and `pixels`, and with no
  other key, in every read. There were 256 values, all ints from 0 to 16777215.
- Black was 0.
- Full white (16777215) was among the values while the brightness setting was
  120, so the numbers are those from before the brightness is applied.
- The answer was about 1.4 kB, with a `Content-Length`, and took 0.1 seconds.
- Not observed: the indicators, the mood light and the display switched off, as
  nothing on the clock was to be changed. Every answer had the status 200.

Checked on a clock by hand, on 7 December 2026. This was the owner's own run,
firmware version not recorded here. The owner ran
`uv run pytest --hardware --hardware-writes` test by test and watched the clock;
all tests passed and every change was visible. The synchronous variants were run
one by one; the asynchronous variants were not reported separately.

- The whole of `tests/hardware/test_writes.py` passed.
- Indicator 1 set blinking green at 500 ms: the green arrow at the right edge
  blinked, and the read-back (on, blink 500 ms) matched.
- A notification was sent and dismissed, and the example of section 3.3 of the
  specification was shown.
- An app was pushed, several apps were pushed with `push_many`, and an app was
  deleted. A pushed app was visible only after the Time app had had its turn:
  with only the Time app in the loop, the clock changed apps every 7 s.
- The display was switched off and on, an overlay was set and removed, and the
  mood light was set and cleared.
- The read-only tests and the guard passed: the platform, a firmware of at least
  1.3.0 and the sizes, as the tests assert them, so the 32 by 8 assumed in
  `tests/hardware/test_read_only.py` held. The read of the app list was added
  later and passed on 2026-12-09, according to the owner, as did the tests that
  switch an `awtrixng-hw-` app off and on, read the settings of `Time` and read the
  settings of the clock.

Still to check by hand on this clock, which no test has done yet:

- that the screen picture matches what was sent, for a text, a drawing and a
  progress bar;
- how the mood light looks with a `kelvin`, and whether the mood light, a
  notification and an app cover each other as they did on `awtrix-linux`;
- the overlay picture, `blend` and the priority of the overlay of an app over
  the global one;
- indicators with `blink_ms` and `fade_ms` both above 0, and the answer of
  `display.screen()` while the display is switched off;
- the frame of a pushed app with `lifetime_expiry` set to `"mark"`, and whether
  `lifetime_expiry` does anything without a lifetime;
- what `hold`, `stack` and `wakeup` do, and whether pushed apps are lost by a
  restart;
- the limit of 50 pushed apps and the answer 507 beyond it;
- a body of more than 8192 bytes, which the client refuses for this platform
  without sending it;
- a `duration_ms` or `lifetime_ms` above 2147483647 ms, which the client
  refuses for this platform without sending it, from the firmware source alone:
  whether such a value is cut to 32 bits, so that a lifetime keeps the app for
  good, a duration falls back to the usual one, or either ends early;
- the reads of phase 4 and the calls of the audio, the melodies, the MP3 files,
  the files and the icons, apart from the six read tests, see "Hardware read
  tests of the audio, the files and the icons"; the stations are refused locally
  on this platform with `UnsupportedFeatureError`, which was seen with mock data
  only;
- the status and the actions of the script host (`script_host.status` and
  `script_host.act`), which the library lets through for this platform, and the
  flags of the gamepad, the MQTT trust, the voice assistant, the activation, the
  sign-in and the API keys, which nothing has read from this clock;
- the audio clip (take care, it makes a noise), if the clock reports the flag
  `audio.clip`;
- the sound, as far as the capabilities say that the clock has audio (take care,
  it can be loud).

Hardware tests of 2026-12-09, run with `--hardware --hardware-writes`, according
to the owner, on this clock and on the other one: the whole set passed, and
everything was visible as the `LOOK` lines described. Run details and the
firmware version are not recorded. This includes the app that was switched off and
on again (`awtrixng-hw-...`), the read of the settings of `Time` and the read of
the settings of the clock. On the TC001, a first asynchronous run failed with a
`ConnectTimeout` on a `DELETE` in the test that pushes several apps, and the
rerun passed; the cause was not recorded. No hardware
test changes or resets the settings, or changes the settings of a built-in app,
so none of that was seen on a clock.

## TC002 (`tc002`, firmware 1.3.0)

Read with `GET` requests only, on 3 December 2026. Nothing was written to the
clock. The display was on, without an overlay and the mood light.

- The display was 52 by 16 pixels, as `capabilities.display` said, and the
  settings had `enlargeApps` on. `display.screen()` answered with `width`,
  `height` and `pixels`, and with no other key, in every read. There were 832
  values, all ints from 0 to 16777215.
- Black was 0.
- Full white (16777215) was among the values while the brightness setting was
  102, so the numbers are those from before the brightness is applied.
- The answer was about 4.7 kB, with a `Content-Length`, and took 0.03 to 0.05
  seconds.
- Not observed: the indicators, the mood light and the display switched off, as
  nothing on the clock was to be changed. Every answer had the status 200.

Checked on a clock by hand, on 7 December 2026. This was the owner's own run,
firmware version and run details not recorded here. The owner watched the clock
and reported that all hardware tests for the TC002 passed, the read-only set with
the guard and the whole of `tests/hardware/test_writes.py`, and that everything
was visible on the screen.

- The read-only tests and the guard passed, so the platform id `tc002`, the size
  of 52 by 16 and the number of indicators held, as the tests assert them. The
  read of the app list was added later and passed on 2026-12-09, according to
  the owner, as did the tests that read the settings of `Time` and the settings
  of the clock.
- The whole of `tests/hardware/test_writes.py` passed: indicator 1 set
  blinking with a read-back of 500 ms, notifications, pushed and deleted apps,
  the display switched off and on, an overlay, the mood light and the example
  of section 3.3 of the specification with its icon.

Still to check by hand on this clock, which no test has done yet:

- that the screen picture matches what was sent, for a text, a drawing and a
  progress bar;
- how the mood light looks with a `kelvin`, and whether the mood light, a
  notification and an app cover each other as they did on `awtrix-linux`;
- the overlay picture, `blend` and the priority of the overlay of an app over
  the global one;
- indicators with `blink_ms` and `fade_ms` both above 0, and the answer of
  `display.screen()` while the display is switched off;
- the frame of a pushed app with `lifetime_expiry` set to `"mark"`, and whether
  `lifetime_expiry` does anything without a lifetime;
- what `hold`, `stack` and `wakeup` do, and whether pushed apps are lost by a
  restart;
- the limit of 50 pushed apps and the answer 507 beyond it;
- the knob and the brightness that it sets;
- the grid of 26 by 8 for drawing with `enlargeApps` on;
- a body between 8192 bytes and 2 MiB, which the client sends to this platform;
- a `duration_ms` or `lifetime_ms` above 2147483647 ms, which the client
  refuses for this platform without sending it, from the firmware source alone
  (a 32-bit ARM build): whether such a value is cut to 32 bits, so that a
  lifetime keeps the app for good, a duration falls back to the usual one, or
  either ends early;
- the reads of phase 4 and the calls of the audio, the melodies, the MP3 files,
  the files and the icons, apart from the six read tests, see "Hardware read
  tests of the audio, the files and the icons";
- the layouts, which the library lets through for this platform and which
  nothing has shown on this clock;
- the audio clip (take care, it makes a noise), the gamepads, the MQTT trust, the
  voice assistant, the speech voice, the activation, the sign-ins and the API
  keys, which were seen on `awtrix-linux` at most, and not at all for the voice
  assistant, the speech voice and the activation;
- the sound, as far as the capabilities say that the clock has audio (take care,
  it can be loud).

Hardware tests of 2026-12-09, run with `--hardware --hardware-writes`, according
to the owner, on this clock and on the other one: the whole set passed, and
everything was visible as the `LOOK` lines described. Run details and the
firmware version are not recorded. This includes the app that was switched off and
on again (`awtrixng-hw-...`), the read of the settings of `Time` and the read of
the settings of the clock. No hardware test changes or resets the settings, or
changes the settings of a built-in app, so none of that was seen on a clock.
