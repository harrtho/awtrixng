# Review findings: feature specification and source code

- **Date:** 2026-12-18
- **Reviewed:** `feature-specification.md` and `src/awtrixng/` at commit
  `a1f9357` (branch `development`)
- **Reference:** AWTRIX NG firmware tag `v1.3.0` (commit `8137cee`, 2026-11-28).
  This is still the latest release. The website
  <https://blueforcer.github.io/awtrix-ng/> is generated from `docs/` of this
  tag (per clock, through `tools/docs/variants.py`), so the reference pages,
  `docs/api/openapi.yaml` and, where the docs say nothing, the firmware source
  were used as the authority.

## Implementation

The open decisions were taken, and one finding was withdrawn:

- D-01: option B. The library backup can be exported to the backup ZIP of the
  web UI; the library format is kept.
- C-05: the limit of 2147483647 ms applies to `esp32`, `esp32s3` and
  `tc002`, from the firmware source, without a hardware check. The first
  decision limited only `esp32` and `esp32s3`, on the assumption that TC002 and
  `awtrix-linux` accept longer values. The firmware source shows that the TC002
  build is 32-bit ARM (armv7l, `cmake/toolchains/tc002-common.cmake:11-12`),
  where `long` (`src/core/payload/AppSpec.h:95,97`) is 32 bits as well, so the
  decision now includes `tc002`. `linux` stays open: it normally runs on 64-bit
  hosts, and a 32-bit `awtrix-linux` host is not protected by the limit.
- C-07 and C-08: change the code; the spec stays as it is.
- N-01: withdrawn, as it did not hold on a second check; the reason is under
  [Candidate findings that did not hold up](#candidate-findings-that-did-not-hold-up)
  at the end. The handling of a folder given to `Backup.load` gets its own
  branch, see
  [N-04](#n-04-a-folder-given-to-backupload-raises-permissionerror-on-windows).

These decisions were taken while the findings were fixed:

- C-04: the error message names `progress (0 or more)`.
- C-02: the `not_persisted` warning counts entries (files), while `applied`
  counts scripts and stations.
- C-09: `_check_notes` raises `ValueError`, as the constructor does for its
  other arguments, requires the exact class (`type(note) is not kind`), and
  limits the notes to `MAX_SKIPPED = len(BACKUP_KINDS)` and
  `MAX_WARNINGS = 64`.
- N-02: `icon_data_url` is included in the fix.
- N-03: names are judged by `orig_filename`, a folder is a stored name that
  ends in `/`, and a test covers the Unicode Path Extra Field (0x7075).
- N-05: the scope includes `_write_atomically` in `Backup.save`, beside
  `Backup.load`.
- T-02: the fix includes three more changes: the fake clock is kept off the
  reply port, `DatagramReceiver` binds port 0 itself, and the free-port probes
  use the wildcard address.
- T-03: flow control in the test with batches of 8 and a window of 32; no
  change of `SO_RCVBUF`, and `tests/discovery_fake.py` stays untouched.
- Follow-up to T-03 (pacing of the fake clock): recorded only, no branch.

The findings are addressed on these branches (not merged into `development`),
each created from `a1f9357`:

| Branch | Findings |
| --- | --- |
| `fix/c01-oauth-secrets-platform` | C-01 |
| `fix/c02-restore-not-persisted` | C-02 |
| `fix/c03-discovery-oversized-datagram` | C-03 |
| `fix/c04-progress-content` | C-04 |
| `fix/c05-duration-limit` | C-05 |
| `fix/c06-palette-span-limit` | C-06 |
| `fix/c07-layout-period-timedelta` | C-07 |
| `fix/c08-basic-auth-secretstr` | C-08 |
| `fix/c09-backup-check-items` | C-09 |
| `feat/d01-firmware-backup-export` | D-01 |
| `docs/d02-layout-display-size` | D-02 |
| `fix/d03-layout-error-message` | D-03 |
| `test/t01-windows-tests` | T-01 |
| `test/t02-discovery-free-ports` | T-02 |
| `test/t03-gamepad-burst` | T-03 |
| `fix/n02-directory-error-windows` | N-02 |
| `fix/n03-backup-backslash-names` | N-03 |
| `fix/n04-backup-load-folder` | N-04 |
| `fix/n05-backup-load-fd-leak` | N-05 |
| `docs/spec-corrections` | S-01 to S-12 |

## Method and baseline

| Check | Result |
| --- | --- |
| `scripts/check_upstream_routes.py` against `openapi.yaml` of v1.3.0 | Only difference: `POST /api/v1/scripthost/act` (F71, optional and not implemented, as the spec says) |
| `ruff check`, `mypy --strict src`, unit tests (Linux container, Python 3.12) | Clean; 61159 passed, 4 skipped |
| Unit tests on Windows | Every test errors in setup, see [T-01](#t-01-the-unit-tests-cannot-run-on-windows) |
| Spec sections 1 to 6 against the firmware docs | 12 findings (S-01 to S-12) |
| Code review of all modules in `src/awtrixng/` | 9 code findings (C-01 to C-09), 3 documentation findings (D-01 to D-03) |
| Checks on Windows 11 with CPython 3.14, made while planning the fixes | 2 code findings (N-02, N-04) |
| Windows test run of T-01 (Windows 11, CPython 3.14) | 1 code finding (N-03) |
| Checks made while the fixes were reviewed (Linux container, CPython 3.12.12) | 1 code finding (N-05) |
| Gate runs of the fix branches (Linux container, Python 3.12) | 2 test findings (T-02, T-03) |

Every finding below was checked against the code and the firmware docs or
source. Findings from reading the firmware source only, without a test on a
device, are marked **from source**. Candidate findings that failed this check
are listed at the end, so they are not raised again.

## Summary

| ID | Type | Severity | Title |
| --- | --- | --- | --- |
| [C-01](#c-01-oauth-and-secrets-calls-pass-the-capability-check-on-a-paired-esp32-clock) | Bug | High | OAuth and secrets calls pass the capability check on a paired ESP32 clock |
| [C-02](#c-02-restore_backup-records-applied-not-saved-yet-as-rejected) | Bug | High | `restore_backup` records "applied, not saved yet" as "rejected" |
| [C-03](#c-03-one-oversized-datagram-aborts-discover-on-windows) | Bug | High (Windows) | One oversized datagram aborts `discover()` on Windows |
| [C-04](#c-04-a-negative-progress-counts-as-content-q9) | Bug | Medium | A negative `progress` counts as content (Q9) |
| [C-05](#c-05-durations-above-2147483647-ms-wrap-around-on-esp32-and-tc002-clocks) | Bug | Medium | Durations above 2147483647 ms wrap around on ESP32 and TC002 clocks (from source) |
| [C-06](#c-06-palettespan-above-65535-is-clamped-silently) | Spec deviation | Low | `paletteSpan` above 65535 is clamped silently |
| [C-07](#c-07-layout-region-periods-do-not-accept-a-timedelta) | Spec deviation | Low | Layout region periods do not accept a `timedelta` |
| [C-08](#c-08-the-basic-auth-password-is-not-kept-as-secretstr) | Spec deviation | Low | The Basic-auth password is not kept as `SecretStr` |
| [C-09](#c-09-backup__init__-does-not-check-skipped-and-warnings) | Bug | Low | `Backup.__init__` does not check `skipped` and `warnings` |
| [N-02](#n-02-a-folder-passed-as-a-file-raises-permissionerror-on-windows) | Bug | Low | A folder passed as a file raises `PermissionError` on Windows |
| [N-03](#n-03-backup-entry-names-are-judged-after-zipfile-rewrites-them) | Bug | Low | Backup entry names are judged after `zipfile` rewrites them |
| [N-04](#n-04-a-folder-given-to-backupload-raises-permissionerror-on-windows) | Bug | Low | A folder given to `Backup.load` raises `PermissionError` on Windows |
| [N-05](#n-05-backupload-and-backupsave-can-leak-a-file-descriptor) | Bug | Low | `Backup.load` and `Backup.save` can leak a file descriptor |
| [D-01](#d-01-the-docs-say-the-library-cannot-make-the-backup-zip-of-the-web-ui) | Documentation, decided: option B | Medium | The docs say the library cannot make the backup ZIP of the web UI |
| [D-02](#d-02-layout-docstrings-give-the-tc001-a-52--16-display) | Documentation | Low | Layout docstrings give the TC001 a 52 × 16 display |
| [D-03](#d-03-the-layout-error-message-names-too-few-allowed-fields) | Documentation | Low | The layout error message names too few allowed fields |
| [T-01](#t-01-the-unit-tests-cannot-run-on-windows) | Tests | Medium | The unit tests cannot run on Windows |
| [T-02](#t-02-a-discovery-test-can-draw-the-same-port-twice) | Tests | Low | A discovery test can draw the same port twice |
| [T-03](#t-03-a-gamepad-test-loses-datagrams-under-load) | Tests | Low | A gamepad test loses datagrams under load |
| [S-01](#s-01-the-source-links-open-a-clock-chooser) | Spec | Low | The source links open a clock chooser |
| [S-02](#s-02-restore-errors-also-use-the-normal-error-body-23) | Spec | Medium | Restore errors also use the normal error body (2.3) |
| [S-03](#s-03-q10-does-not-name-the-restore-message) | Spec | Low | Q10 does not name the restore message |
| [S-04](#s-04-the-port-rule-is-incomplete-for-t-and-l-22) | Spec | Low | The port rule is incomplete for T and L (2.2) |
| [S-05](#s-05-reboot-sleep-and-factory-reset-end-awtrix-linux) | Spec | Medium | Reboot, sleep and factory reset end `awtrix-linux` |
| [S-06](#s-06-the-409-and-413-rows-hide-codes-that-do-not-fit-their-names-35) | Spec | Low | The 409 and 413 rows hide codes that do not fit their names (3.5) |
| [S-07](#s-07-f75-and-f76-are-also-available-on-l) | Spec | Low | F75 and F76 are also available on L |
| [S-08](#s-08-f88-to-f97-are-also-available-on-l-but-not-on-a-paired-e-or-s) | Spec | Medium | F88 to F97 are also available on L, but not on a paired E or S |
| [S-09](#s-09-the-platform-mark-in-49-covers-more-than-the-pins) | Spec | Low | The platform mark in 4.9 covers more than the pins |
| [S-10](#s-10-loop-is-not-allowed-with-station) | Spec | Low | `loop` is not allowed with `station` |
| [S-11](#s-11-the-p10-layout-keys-are-incomplete) | Spec | Low | The P10 layout keys are incomplete |
| [S-12](#s-12-updateimage-comes-from-the-device-state-not-the-capabilities) | Spec | Low | `updateImage` comes from the device state, not the capabilities |

Suggested order: C-01, C-02, C-03 and T-01 first, then D-01 (option B was
chosen), then the rest. Spec findings can be done in one documentation change.

---

## Part 1: Code

### C-01: OAuth and secrets calls pass the capability check on a paired ESP32 clock

**Where:** [src/awtrixng/_requests/oauth.py:26](src/awtrixng/_requests/oauth.py#L26),
[src/awtrixng/_requests/secrets.py:26](src/awtrixng/_requests/secrets.py#L26);
tests [tests/test_oauth_requests.py:125-138](tests/test_oauth_requests.py#L125-L138),
[tests/test_secrets_requests.py:113](tests/test_secrets_requests.py#L113)

**Description:** Both requirements check only the capability flag
(`Requirement(..., flags=frozenset({"oauth"}))`, and the same with `secret`),
and the comment above them says that the flag alone tells whether the clock has
the routes. That is not true on ESP32 and ESP32-S3. A clock paired with a
script host reports the modules of the script host in its capabilities:

- firmware `src/main.cpp:138-142`: with a non-empty `scriptHost`, every entry of
  `kHostModules` is written as `true`.
- firmware `src/core/remote/HostModules.h:7`: the list of host modules is
  `oauth`, `secret` and `tcp`.
- firmware `docs/reference/http.md:1856-1857`: on a paired clock, the
  capabilities list the modules that the script host offers to scripts
  (`oauth`, `secret`, `tcp`), and not modules of the clock itself.
- The routes exist only in `src/platform/linux/oauth/OAuthApi.cpp` and
  `src/platform/linux/secrets/SecretApi.cpp`.

**Failure scenario:** On a TC001 paired with a script host,
`clock.oauth.list()` passes the check and sends the request. The clock answers
`404`, the client reads the capabilities again, still sees `oauth: true`, and
raises `NotFoundError` instead of `UnsupportedFeatureError` (spec 3.5 and
4.10). With `allow_web_ui_routes=True`, `oauth.set_client()`, `oauth.finish()`
and `secrets.set()` send a client secret, a sign-in code or API keys to a clock
that cannot use them. The request goes to the same clock only, so nothing leaks
to a third party, but the error is wrong and the data is sent for nothing.

The tests `test_the_flag_decides_and_the_platform_does_not` assert the wrong
behavior for `esp32` and `esp32s3`, so they did not catch it.

**Fix plan:**

1. Add `platforms=frozenset({"tc002", "linux"})` to `_OAUTH` and `_SECRETS`,
   and keep the flags. Both are needed: `awtrix-linux` serves the routes only
   while scripting is on (`LinuxRuntime.cpp:371`, `LinuxCapabilities.h:19`).
2. Correct the comments above both requirements.
3. Change both parametrized tests: with the flag, `esp32` and `esp32s3` must
   not meet the requirement, `tc002` and `linux` must. Keep the test that the
   flag missing on `tc002` fails.
4. Add a resource test (sync and async) that a paired ESP32 raises
   `UnsupportedFeatureError` without sending a request.
5. Check the other requirements based on flags for the same issue. Only `oauth`,
   `secret` and `tcp` are host modules, and the library has no `tcp` feature,
   so no other change is expected.
6. Update the platform columns of F88 to F97 in the spec (see S-08) and the
   CHANGELOG.

---

### C-02: `restore_backup` records "applied, not saved yet" as "rejected"

**Where:** [src/awtrixng/_backup_restore.py:390-414](src/awtrixng/_backup_restore.py#L390-L414)
(`_try`, `_record`),
[src/awtrixng/_backup_restore.py:808-817](src/awtrixng/_backup_restore.py#L808-L817)
(`_restore_system`), and `_write` at line 435

**Description:** `_try` catches every `ApiError`, including
`NotPersistedError`, and `_record` then records the entry as failed with the
reason `"rejected"`. `_write` returns `done=False`, so `_restore_system` returns
before it counts `applied["system"]` and sets `restart_needed`, `login_changed`
and `wifi_changed`. The same mislabeling hits the app order, the radio
stations and, if the clock answers them so, the writes of scripts.

The firmware answers `507 insufficientStorage, "applied, not saved yet"` when
the change **is** active but could not be saved:

- `PUT /api/v1/system`: firmware `src/persistence/SystemConfigApi.cpp:32-34`
- app order, app enabled, radio stations:
  `src/persistence/CommandPersistence.h:9-13` and
  `src/core/api/CommandResponse.cpp:10-12`
- `docs/reference/errors.md:158-160`, spec Q10

**Failure scenario:** The storage of the clock is full, and
`restore_backup(..., system=True)` restores a backup that holds `authPass`. The
clock applies the configuration (system.md: a change of the login takes
effect right away) and answers 507. The library raises `BackupRestoreError`
with the reason `rejected`, `login_changed=False` and `restart_needed=False`.
The login of the clock has changed, so the next call of the caller fails with
401, and a reboot undoes the change. Nothing in the result says so.

There is no test with a 507 in `tests/test_backup_restore_*.py`.

**Fix plan:**

1. In `_write` and in `_script_write`, treat `NotPersistedError` as applied:
   count the entry as applied and go on with the follow-up flags.
2. Record it as well. The branch chose a warning `"not_persisted"` in the
   result model (`models/backup.py`), not a failure reason, so the caller
   knows a reboot would undo it. Add the new value to the `Literal` and to the
   docs.
3. In `_restore_system`, set `applied["system"]`, `restart_needed`,
   `login_changed` and `wifi_changed` also in this case.
4. Tests: a 507 "applied, not saved yet" for system, app order, radio stations
   and scripts, sync and async, checking the counts, flags and recorded
   reason. A 507 with another message (`storage full`) must still count as
   rejected.
5. Document the behavior in README (library backup section) and CHANGELOG.

---

### C-03: One oversized datagram aborts `discover()` on Windows

**Where:** [src/awtrixng/discovery.py:369-378](src/awtrixng/discovery.py#L369-L378)

**Description:** The receive loop reads `MAX_REPLY_BYTES + 1` bytes and only
continues on `TimeoutError` and `ConnectionError`. Every other `OSError` raises
`DiscoveryError`. On Windows, a datagram larger than the buffer raises
`OSError` with `winerror 10040` (`WSAEMSGSIZE`) instead of being truncated. On
Linux it is truncated and then ignored by the length check, as intended.

**Failure scenario (reproduced on this machine):** `discover(1.0, "127.0.0.1",
request_port=47210, reply_port=47211)` while another socket sends
`b"goodclock"` and then 200 bytes to port 47211. The result is
`DiscoveryError: the discovery cannot listen on UDP port 47211 (OSError)`. The
valid answer that already came is lost. Any device on the network can break
discovery on Windows with one packet to port 4211. The docstring says that
invalid answers are ignored. `discover_async` is not affected.

**Fix plan:**

1. In the `except OSError` branch, `continue` when
   `getattr(error, "winerror", None) == 10040` or
   `error.errno == errno.EMSGSIZE`.
2. Add a unit test that monkeypatches `recvfrom` to raise that error between
   two valid answers, and checks that both valid answers are returned. This also
   runs on Linux CI.
3. Optional: run `tests/test_discovery*.py` on a Windows CI runner (see T-01).

---

### C-04: A negative `progress` counts as content (Q9)

**Where:** [src/awtrixng/models/payload.py:130-161](src/awtrixng/models/payload.py#L130-L161)
(`_CONTENT_FIELDS` with `"progress"`, `_filled_fields`); tests
`tests/test_notifications.py:40`, `tests/test_pushed_app.py:26`

**Description:** `_filled_fields` counts every number as content, so
`progress=-1` passes the Q9 check. The firmware default is `progress = -1`
(`src/core/payload/AppSpec.h:56`), and `docs/reference/payload.md:507,513`
states that a negative value turns the bar off and draws nothing. The library's
own docstring at `payload.py:257` says the same.

**Failure scenario:** `notifications.send(Notification(progress=-1))` sends
`{"progress":-1}`, which the clock handles like `{}`: an empty notification is
queued (Q9 says to refuse it). `apps.push("x", PushedApp(progress=-5))` creates
an empty pushed app the same way. The tests list `{"progress": -5}` as content,
so the behavior is fixed by tests.

**Fix plan:**

1. In `_filled_fields`, or in the content check of notifications and pushed
   apps, count `progress` only if it is `>= 0`.
2. Change the two test entries so that a negative `progress` alone is refused,
   and add a test that `progress=0` alone is accepted (it draws the track).
3. Update the docstring and the CHANGELOG.

---

### C-05: Durations above 2147483647 ms wrap around on ESP32 and TC002 clocks

**From source, not tried on a device.**

**Where:** [src/awtrixng/models/payload.py:51](src/awtrixng/models/payload.py#L51)
(`_Duration`, no maximum),
[src/awtrixng/models/pushed_app.py:148](src/awtrixng/models/pushed_app.py#L148)
(`_Lifetime`, no maximum); docstrings `payload.py:307-309`,
`pushed_app.py:166-167` say that there is no upper limit

**Description:** The firmware stores `long durationMs` and `long lifetimeMs`
(`src/core/payload/AppSpec.h:95,97`) and fills them with `static_cast<T>(v)`
from a `long long` (`src/core/payload/PayloadParser.cpp:354-357`).
`core/` is part of both ESP32 builds (`platformio.ini:118,180`), and `long` is
32 bits on the ESP32 and ESP32-S3. The TC002 build is 32-bit ARM as well
(`cmake/toolchains/tc002-common.cmake:11-12`), so `long` is 32 bits there too.
The "no upper limit" finding in the docstrings was made on `awtrix-linux` on a
64-bit host, where `long` is 64 bits.

**Failure scenario:** `PushedApp(text="x", lifetime_ms=timedelta(days=25))`
sends `2160000000`. On a TC001 that becomes a negative number, and
payload.md:425 defines a lifetime of 0 or below as unlimited: the app never
expires, and nothing reports it. A large `duration_ms` turns negative too, with
undefined display time. Spec 3.4 asks for local checks of values the firmware
accepts silently.

**Fix plan:**

1. Not done and not required: confirm on the TC001 with a hardware test (write
   test, opt-in) by pushing an app with `lifetime_ms = 2**31` and checking that
   it is still there after the expected lifetime. The limit is implemented from
   the firmware source, without a hardware check.
2. Limit `duration_ms` and `lifetime_ms` to 2147483647 ms for `esp32`,
   `esp32s3` and `tc002`. `awtrix-linux` on a 64-bit host accepts longer
   values; a 32-bit host is not covered (see [Implementation](#implementation)).
   The limit is checked where the platform is known (the request builder,
   through the capabilities), and a longer value raises
   `UnsupportedFeatureError`.
3. Correct the docstrings and add tests for the boundary.

---

### C-06: `paletteSpan` above 65535 is clamped silently

**Where:** [src/awtrixng/models/types.py:63](src/awtrixng/models/types.py#L63)
(`_PaletteSpan = Annotated[int, Field(ge=0)]`); docstring `payload.py:357-359`

**Description:** In the firmware, values above 65535 are set to 65535
(`src/core/payload/PayloadParser.cpp:456-462`), so `palette_span=70000` is sent
and silently becomes 65535. The layout model already limits the same setting to
65535 (`models/layout.py:37`, `_SPAN_MAX`), so the two models disagree. Spec
3.4 asks for local checks of what the firmware accepts silently.

**Fix plan:** Add `le=65535` to `_PaletteSpan` (or reuse `_SPAN_MAX`), correct
the docstring, and add boundary tests (65535 accepted, 65536 refused).

---

### C-07: Layout region periods do not accept a `timedelta`

**Where:** [src/awtrixng/models/layout.py:44](src/awtrixng/models/layout.py#L44)
(`_Period = Annotated[int, ...]`), used for `text_blink_ms` and `text_fade_ms`;
docstring `layout.py:155-159`

**Description:** Spec 3.4: "Durations: accept `int` milliseconds or
`timedelta`." `Notification(text_blink_ms=timedelta(milliseconds=500))` works,
`LayoutRegion(..., text_blink_ms=timedelta(milliseconds=500))` raises "Input
should be a valid integer". The docstring states the deviation but gives no
reason.

**Fix plan:** Build `_Period` on the duration type of `models/types.py` with
the range 0 to 1000000, so it accepts `timedelta` like the other `*_ms` fields.
Leave `repeat` as an `int` (it is a count). Update the docstring and add tests.
If keeping `int` only is intended, record that as an exception in spec 3.4
instead.

---

### C-08: The Basic-auth password is not kept as `SecretStr`

**Where:** [src/awtrixng/_transport.py:64](src/awtrixng/_transport.py#L64)
(`ClientConfig.auth: httpx.BasicAuth | None`),
[src/awtrixng/_transport.py:145-153](src/awtrixng/_transport.py#L145-L153)

**Description:** The password is wrapped in `SecretStr` and then right away
turned into `httpx.BasicAuth(username, password.get_secret_value())`, which is
kept for the life of the client. `vars(client._config.auth)` shows
`{'_auth_header': 'Basic dTpodW50ZXIy'}` (base64 of `u:hunter2`). Spec 3.6:
"Store them as `SecretStr` and reveal them only when building the request."
It is not logged or shown in a `repr`, so the effect is small. A crash dump,
`pickle` of the config or a debugger shows it.

**Fix plan:** Keep `username` and the `SecretStr` in `ClientConfig`, and build
the `httpx.BasicAuth` when the request is built (for example in
`request_arguments`, as is already done for `Operation.auth`). Add a test that
the stored config holds no cleartext or base64 of the password. If the current
design is intended, change spec 3.6 to say that the HTTP auth object is the
exception.

---

### C-09: `Backup.__init__` does not check `skipped` and `warnings`

**Where:** [src/awtrixng/backup.py:173-174](src/awtrixng/backup.py#L173-L174)

**Description:** All other arguments are validated, but `skipped` and
`warnings` are stored as `tuple(...)` without a check.
`Backup({}, ..., skipped=["oops"])` works, and `to_bytes()` fails later with
`AttributeError: 'str' object has no attribute 'model_dump'` in
`_backup_format.py`.

**Fix plan:** Check that each item is exactly a `BackupSkipped` or
`BackupWarning`, and that there are not too many of them, and raise
`ValueError` naming the argument otherwise, as for the other arguments (see
[Implementation](#implementation)). Add tests.

---

### N-02: A folder passed as a file raises `PermissionError` on Windows

**Reproduced on Windows 11 with CPython 3.14.**

**Where:**
[src/awtrixng/_resources/audio.py:59-63](src/awtrixng/_resources/audio.py#L59-L63)
(`_read_clip_file`),
[src/awtrixng/_resources/audio.py:124](src/awtrixng/_resources/audio.py#L124),
[src/awtrixng/_resources/files.py:65](src/awtrixng/_resources/files.py#L65),
[src/awtrixng/_resources/maintenance.py:89](src/awtrixng/_resources/maintenance.py#L89)
and
[src/awtrixng/_resources/maintenance.py:171](src/awtrixng/_resources/maintenance.py#L171)
for the sync reads, the async twins `asyncio.to_thread(resolved.read_bytes)` at
`audio.py:134`, `files.py:75`, `maintenance.py:99` and `:180`, and
`asyncio.to_thread(_read_clip_file, resolved)` at `audio.py:83`; and
[src/awtrixng/models/icons.py:38-40](src/awtrixng/models/icons.py#L38-L40)
(`_read_file`, used by `icon_data_url`)

**Description:** Opening a folder for reading (`Path.read_bytes()`,
`Path.open("rb")`) raises `PermissionError` on Windows. The docstrings of the
uploads promise `IsADirectoryError` for a directory, which is what Linux
raises. `_read_clip_file` is reached by `audio.play_clip` (`audio.py:466` sync,
`:815` async) and `speech.upload_voice` (`speech.py:137`, `:254`), whose
docstrings promise `IsADirectoryError` as well.

**Failure scenario:** On Windows, a directory passed as the file of an upload,
a clip or a voice raises `PermissionError`, so a caller that catches
`IsADirectoryError` as documented does not catch it.

**Fix plan:** Catch `PermissionError` around the read, and raise
`IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), str(path))` if the
path `is_dir()`; otherwise pass the `PermissionError` on. Checking after the
failure avoids a race between a check and the read, and the path stays in the
message as in the error of the system. Add tests for the sync and async
methods.

---

### N-03: Backup entry names are judged after zipfile rewrites them

**Reproduced on Windows 11 with CPython 3.14, and checked in the CPython 3.14
source of `zipfile`.** Found by the Windows test run of T-01.

**Where:**
[src/awtrixng/_backup_format.py:282-309](src/awtrixng/_backup_format.py#L282-L309)
(`_check_infos`),
[src/awtrixng/_backup_format.py:366-379](src/awtrixng/_backup_format.py#L366-L379)
(`read_archive`)

**Description:** The reader of the library backup judges every entry by
`ZipInfo.filename`: the duplicate check, the check that the manifest comes
first, `info.is_dir()`, `entry_kind`, the size limit, and the comparison with
the manifest. `zipfile` keeps the name as stored in `orig_filename` and
rewrites `filename`: it cuts the name at the first NUL on every system,
replaces `os.sep` and `os.altsep` with `/` (on Windows, `\` becomes `/`), and
takes the name from a Unicode Path Extra Field (0x7075) instead. CPython 3.12
and 3.14 do this; 3.11 was not checked.
`ZipFile.open(info)` compares the local header with `orig_filename`, so the
content is still read from the stored entry.

**Failure scenario:** An archive that stores `ICONS\a.gif`, with a manifest
that lists `ICONS/a.gif`, is accepted on Windows and refused with
`bad_entry_name` on Linux. A stored `ICONS\` gives `unsupported_entry` on
Windows and `bad_entry_name` on Linux, and the pair `ICONS\a.gif` and
`ICONS/a.gif` gives `duplicate_entry` on Windows and `bad_entry_name` on
Linux. The same file is judged differently by system, and a name that the
library refuses on Linux is read on Windows under another name. The NUL cut
and the 0x7075 field rewrite the name on every system, so a stored name that
the library refuses is read under another name on Linux as well. The library
backup is not released yet, so no released version is affected.

**Fix plan:**

1. Judge every name by `orig_filename`, the name as stored, in `_check_infos`
   and `read_archive`, and keep passing the `ZipInfo` object to
   `archive.open`.
2. Replace `info.is_dir()` with a check that the stored name ends in `/`; a
   name that ends in `\` falls to `bad_entry_name`.
3. Tests: write the names of hostile archives exactly as given (the test
   builder now has them cleaned by `zipfile` on Windows), and simulate the
   Windows clean-up of `filename` on Linux, so that every case gives the same
   reason with and without the simulation.
4. A test for an entry whose 0x7075 field names another entry: it is judged
   and returned under its stored name.

---

### N-04: A folder given to `Backup.load` raises `PermissionError` on Windows

**Reproduced on Windows 11 with CPython 3.14.**

**Where:** [src/awtrixng/backup.py:324-331](src/awtrixng/backup.py#L324-L331)
(`Backup.load`), reached by `maintenance.restore_backup` through
`_read_backup_of` at
[src/awtrixng/_resources/maintenance.py:127](src/awtrixng/_resources/maintenance.py#L127)
and its async twin (`maintenance.py:137`)

**Description:** `Backup.load` opens the path with `os.open` and wraps the
descriptor with `os.fdopen(descriptor, "rb")`. For a folder, on Windows
`os.open` raises `PermissionError [Errno 13]`; on Linux `os.open` succeeds and
`os.fdopen` raises `IsADirectoryError`. The `except OSError` path passes the
error on through `_nameless`, so both come without the path, but the class
depends on the system. The same happens for `maintenance.restore_backup` with
the path of a folder.
[N-02](#n-02-a-folder-passed-as-a-file-raises-permissionerror-on-windows)
covers the same case for other files, but not for the backup file. The file
descriptor that leaks on Linux in this case is a separate finding,
[N-05](#n-05-backupload-and-backupsave-can-leak-a-file-descriptor).

**Failure scenario:** On Windows, `Backup.load(<folder>)` or
`clock.maintenance.restore_backup(<folder>, confirm=True)` raises
`PermissionError`. A caller that catches `IsADirectoryError` for a folder, as
Linux raises it and as the uploads document it, does not catch it.

**Fix plan:** In the `except OSError` path of `load`, turn a `PermissionError`
whose source `is_dir()` into a nameless
`IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR))`, and pass every
other error on as today. On Linux the error is already an `IsADirectoryError`,
so nothing changes there. Checking after the failure avoids a race between a
check and the open, and the message stays without the path, as for every other
error of `load`. Add tests for `Backup.load` and for `restore_backup` (sync and
async) with a simulated `PermissionError` on a folder, and correct the
docstrings of `load` and `restore_backup` and the README (library backup
section) to name `IsADirectoryError` for a folder.

---

### N-05: `Backup.load` and `Backup.save` can leak a file descriptor

**Reproduced in a Linux container with CPython 3.12.12** (the `Backup.load`
part). The `Backup.save` part was found in the code.

**Where:** [src/awtrixng/backup.py:325-326](src/awtrixng/backup.py#L325-L326)
(`Backup.load`), reached by `maintenance.restore_backup` through
`_read_backup_of` at
[src/awtrixng/_resources/maintenance.py:127](src/awtrixng/_resources/maintenance.py#L127)
and its async twin (`maintenance.py:137`);
[src/awtrixng/backup.py:92-107](src/awtrixng/backup.py#L92-L107)
(`_write_atomically`, used by `Backup.save`)

**Description:** On Linux, `os.open` on a folder succeeds and returns a
descriptor. `os.fdopen(descriptor, "rb")` then raises `IsADirectoryError`
without closing the descriptor it was given, and `load` does not close it
either. Every call leaks one file descriptor. 50 calls of
`Backup.load(<folder>)` left 50 more open descriptors in the process.
`maintenance.restore_backup` with the path of a folder leaks the same way.

`_write_atomically` in `Backup.save` has the same gap: `tempfile.mkstemp`
returns an open handle of the temporary file, and if
`os.fdopen(handle, "wb")` fails, the handle is not closed. The `finally` block
then tries to unlink the temporary file. On Windows a file with an open handle
cannot be removed, so the temporary file stays beside the target, and the
handle leaks on every system.

**Failure scenario:** A long-running program that tries a folder path again
and again, for example from a user setting, runs out of file descriptors and
then fails with `OSError [Errno 24]` (too many open files) in unrelated code.
On Windows, a failed `os.fdopen` in `Backup.save` leaves a
`.awtrixng-backup-*.tmp` file in the folder of the target.

**Fix plan:** Close the descriptor when `os.fdopen` fails (or check it with
`os.fstat` before it is wrapped, and close it for anything but a regular
file), and pass the error on as today. Add a test that counts the open file
descriptors of the process around repeated calls of `Backup.load` with a
folder, on systems where they can be counted. In `_write_atomically`, close the
handle when `os.fdopen` fails, before the temporary file is unlinked, and add a
test that makes `os.fdopen` fail and checks that the handle is closed and the
temporary file is gone. The branch `fix/n05-backup-load-fd-leak` does both.

**Merge order:** the branches of N-04 and N-05 both change the `try` block of
`Backup.load` (`backup.py:323-331`): `fix/n04-backup-load-folder` the `except`
branch, `fix/n05-backup-load-fd-leak` the lines that open the file, which move
into a helper. A trial merge of the two branch tips (3214e86 and 0d7a60e) with
`git merge-tree` gave no conflict, so either can be merged first. The merged
tree was not tested.

---

## Part 2: Documentation of the library

### D-01: The docs say the library cannot make the backup ZIP of the web UI

**Decided: option B, see [Decisions](#decisions).**

**Where:** [README.md:2652-2656](README.md#L2652-L2656),
[docs/maintenance.md:82-84](docs/maintenance.md#L82-L84)

**Description:** Both say that the clock has no backup route, "so the library
cannot make that file". The first part is right; the conclusion is not. The web
UI builds the backup in the browser from normal API reads (firmware
`webui/src/shared/backup.js:45-78`: `GET /api/v1/system?secrets=1`,
`/api/v1/settings`, `/api/v1/files`, `/api/v1/icons/origins`,
`/api/v1/audio/melodies`, `/api/v1/audio/stations`, `/apploop.json`, then
`manifest.json` with `{app: "awtrix-ng", backupFormat: 1, ...}`). The format is
documented in `docs/reference/http.md:3820-3838`. The library could build the
same file.

The library backup is a different format, which `POST /api/v1/restore` refuses:

| | Firmware restore expects | Library backup writes |
| --- | --- | --- |
| Manifest | `manifest.json` first, `app: "awtrix-ng"`, `backupFormat: 1` (`RestoreApplier.cpp:197`) | `format: "awtrixng-backup"` (`_backup_format.py:40`) |
| Compression | stored entries only, "compressed entries unsupported" (`ZipReader.cpp:52`) | `ZIP_DEFLATED` (`_backup_format.py:242,248`) |
| Entry names | `config/settings.json`, `config/system.json`, `config/wifi.json`, `config/icon-origins.json`, `ICONS/…`, `SCRIPTS/…` | `settings.json`, `system.json`, `icon-origins.json`, `scripts/<name>/source.ax`, … |

**Consequence:** A library backup can be restored only through normal API
writes (`restore_backup`). A clock in setup mode refuses those with 403 (spec
2.4: only `POST /api/v1/restore` is a permitted write), so a factory-reset clock
cannot get a library backup back until Wi-Fi is set up some other way.

**Fix plan (option B chosen):**

- **Option A (docs only), not chosen:** correct the sentence to say that the
  library chose its own format, and why. Mention the setup-mode limit.
- **Option B (export), chosen:** add `Backup.to_firmware_zip()` (or a
  `format="firmware"` option) that writes the documented layout: stored entries,
  `manifest.json` first, `config/…` names, `config/wifi.json` split from
  `config/system.json`. This lets `maintenance.restore(..., confirm=True)`
  restore a library backup in setup mode. Test it with the integration
  container (`POST /api/v1/restore` on `awtrix-linux`).
- **Option C (both ways), not chosen:** B, plus reading a web UI ZIP into a
  `Backup`.

---

### D-02: Layout docstrings give the TC001 a 52 × 16 display

**Where:** [src/awtrixng/models/layout.py:60](src/awtrixng/models/layout.py#L60),
[src/awtrixng/models/layout.py:295](src/awtrixng/models/layout.py#L295)

**Description:** "The display of a TC001 or TC002 is 52 pixels wide and 16
high." The TC001 is 32 × 8 (firmware `docs/reference/http.md:637-660`), and
layouts exist only on TC002 and `awtrix-linux`.

**Fix plan:** Write "The display of a TC002 is 52 × 16; on `awtrix-linux` it
is set by `--width`/`--height`". Check `tests/test_docs.py` in case it quotes
the sentence.

---

### D-03: The layout error message names too few allowed fields

**Where:** [src/awtrixng/models/payload.py:100-110](src/awtrixng/models/payload.py#L100-L110),
docstring at `payload.py:397-399`

**Description:** The message says that every field beside a layout is refused
"except duration_ms and repeat". The check correctly also allows `lifetime_ms`,
`lifetime_expiry` and the notification options (spec line 312), so the message
misleads the user.

**Fix plan:** Build the list in the message from `_BESIDE_LAYOUT` (filtered to
what the model has), and correct the docstring. Adjust tests that match the
message text.

---

## Part 3: Tests and tooling

### T-01: The unit tests cannot run on Windows

**Where:** [tests/discovery_fake.py:58](tests/discovery_fake.py#L58), used by
the autouse fixture in [tests/conftest.py:34](tests/conftest.py#L34)

**Description:** `guard_sends` reads `socket.socket.sendmsg`, which does not
exist on Windows. Every test errors in setup with `AttributeError: type object
'socket' has no attribute 'sendmsg'`. CI runs only on `ubuntu-latest`, so this
is not seen there. The package says "Operating System :: OS Independent", and
C-03 shows that Windows has its own failures that tests would catch.

**Fix plan:**

1. In `guard_sends`, patch `sendmsg` only if
   `hasattr(socket.socket, "sendmsg")`.
2. Skip the `sendmsg` tests in `tests/test_datagram_guard.py` on Windows
   (`pytest.mark.skipif(not hasattr(socket.socket, "sendmsg"), ...)`).
3. Add a `windows-latest` job (one Python version) to `.github/workflows/ci.yml`
   for the unit tests, and fix what it finds.
4. Document in `docs/releasing.md` or the README which systems are tested.

---

### T-02: A discovery test can draw the same port twice

**Seen once in a gate run; the same commit passed on the next run.**

**Where:** [tests/test_discovery.py:216-219](tests/test_discovery.py#L216-L219)
(`test_a_failing_read_raises_and_closes_the_socket`), helper
[tests/discovery_fake.py:22-26](tests/discovery_fake.py#L22-L26)
(`free_udp_port`)

**Description:** The test calls `free_udp_port()` twice, once for the reply
port and once for the request port. The helper binds a socket to port 0, reads
the port and closes the socket before it returns, so nothing holds the port,
and the system can hand out the same port to the second call.
`discover` then refuses the call with "request_port and reply_port must
differ", and the test fails instead of reaching the read error it checks. The
same pattern appears in other discovery tests, for example
`tests/test_discovery.py:184` and `tests/test_discovery_async.py:211`.

**Failure scenario:** A CI run or a gate run fails at random in
`test_a_failing_read_raises_and_closes_the_socket`, and passes when it runs
again.

**Fix plan:** Add a helper that returns two (or n) distinct free UDP ports,
for example by keeping the probe sockets bound until all ports are read, and
use it wherever a test needs a request port and a reply port. Check the other
callers of `free_udp_port` for the same pattern.

---

### T-03: A gamepad test loses datagrams under load

**Seen in gate runs of the fix branches.**

**Where:**
[tests/test_virtual_gamepad_sender.py:470-492](tests/test_virtual_gamepad_sender.py#L470-L492)
(`test_four_threads_send_unique_and_increasing_sequences`)

**Description:** Four threads send 100 datagrams each, 400 in all, over the
loopback address to a `DatagramReceiver`, without any pacing. Under the load
of a gate run the receiver thread falls behind, the receive buffer of its
socket fills up, and the system drops datagrams. UDP does not resend them, so
fewer than 400 arrive and `receiver.wait_for(400)` fails.

**Failure scenario:** A CI run or a gate run fails at random in this test, and
passes when it runs again. The sender is not at fault: the datagrams are lost
between the sender and the receiver of the test.

**Fix plan:** Add flow control to the test (`_BATCH = 8`, `_WINDOW = 32`):
after each batch of 8 sends, a thread waits until at most 32 of the datagrams
up to its own last sequence number are missing. Four threads then keep up to
`_WINDOW + 4 * _BATCH` = 64 datagrams in flight. The test also checks that no
worker thread raised and that none hung, with a limit of 10 s for each wait
and of 15 s for joining a thread. The receive buffer (`SO_RCVBUF`) is not
changed, and `tests/discovery_fake.py` stays as it is. The checks of the test
(unique and increasing sequence numbers, the order of arrival) stay the same.

---

### Follow-up to T-03: the fake clock paces its replies with a fixed sleep

**Low. Recorded only: no branch, and no fix now.**

**Where:** [tests/discovery_fake.py:172-176](tests/discovery_fake.py#L172-L176)
(`FakeClock`)

**Description:** The fake clock of the discovery tests sends its replies in a
burst and waits a fixed 2 ms after every 16 replies, so that the reader keeps
up. That is the same kind of race as in T-03: under load a fixed pause need
not be long enough, and a reply can be dropped. The pause is reached:
`test_a_flood_of_clocks_is_cut_at_the_limit` sends `range(1, MAX_RESULTS + 150)`
replies, 405 with `MAX_RESULTS = 256` (`tests/test_discovery.py:85`,
`tests/test_discovery_async.py:88`), so the pause runs about 25 times per run.
The risk is still low, because those tests only check
`len(found) == MAX_RESULTS`: up to 149 dropped replies are tolerated. The
decision was to record it and not to change it now.

---

## Part 4: Specification against the firmware docs

### S-01: The source links open a clock chooser

**Spec lines 10-17 and 519-522.** The links such as
`https://blueforcer.github.io/awtrix-ng/reference/http/` now open a page where
the clock has to be selected first. The site is built per clock
(`tools/docs/variants.py`), with the pages under `/esp32/…`, `/esp32-s3/…`
and `/tc002/…`.

**Fix:** Link the per-clock pages, for example
`https://blueforcer.github.io/awtrix-ng/tc002/reference/http/` and
`…/esp32/reference/http/`, or say that the root link opens a chooser. Do the
same for "Building from source". Optionally mention that the firmware repo
`docs/reference/*.md` holds all variants in one file with
`<!-- only … -->` marks.

### S-02: Restore errors also use the normal error body (2.3)

**Spec lines 78-80:** "`POST /api/v1/restore` is the exception: it answers
`{"ok", "error"?, "applied", "warnings"}`."

**Docs:** `errors.md:52-61`: the special body comes with 200 (`ok: true`) and
400 (`ok: false`, backup refused). These use the normal error body: an upload
without a file (`400 badRequest`, "no file received"), `507` "restored, not
saved yet", `401`. `http.md:3857-3871` adds `403`, and `404` (E, S) or `405`
(T).

**Fix:** "`POST /api/v1/restore` answers `{"ok", "error"?, "applied",
"warnings"}` with 200, or with 400 when the backup is refused; `error` is then
a plain message. A missing file (400 `badRequest`), 401, 403, 404/405 and 507
use the normal error body." The code already handles this
(`RestoreRejectedError` and the normal error mapping), so this is text only.

### S-03: Q10 does not name the restore message

**Spec line 101 and line 231.** Q10 names `507 applied, not saved yet`.
Restore uses `restored, not saved yet` (`errors.md:58-59`,
`RestoreApi.cpp:15`), and on TC002 the clock tries to save again by itself
(`errors.md:160-161`).

**Fix:** "`507` with the message `applied, not saved yet` (app order, enabled,
radio stations, system) or `restored, not saved yet` (restore) …; on T the
clock retries saving by itself." The code matches on `"not saved yet"`
([_requests/errors.py:75](src/awtrixng/_requests/errors.py#L75)), so both are
already handled.

### S-04: The port rule is incomplete for T and L (2.2)

**Spec lines 61-62:** "The port is 80 unless `webPort` was changed (E, S)."

**Docs:** `http.md:33-35`: TC002 always uses port 80.
`developers/linux/index.md:93`: `--port NUMBER`, default `8080`.

**Fix:** "… unless `webPort` was changed (E, S). T always uses 80. L uses its
`--port` option (default 8080)."

### S-05: Reboot, sleep and factory reset end `awtrix-linux`

**Spec line 51 (2.1, platform L) and lines 525-526 (section 6).**

**Docs:** `developers/linux/index.md:143-144`: the reboot and sleep commands end
the process, and a factory reset clears the data directory (the lock file stays)
and then ends the process.

**Fix:** Add to section 6: "Reboot and sleep stop the process, and factory reset
empties the data directory and exits. Integration tests of these routes and of
`wait_until_online()` need a container restart policy." Check that
`tests/integration/containers.py` already does this (the existing reboot and
factory-reset integration tests suggest it does), and say so in the spec.

### S-06: The 409 and 413 rows hide codes that do not fit their names (3.5)

**Spec lines 228-229.**

**Docs (`errors.md:94-111`):** On T, `POST /update` answers `409
insufficientStorage` for an update that does not fit, `409 updateBusy`,
`409 notNewer`, and `413 insufficientMemory` (not a body size problem). Also
409: `scriptsOnHost` (E, S), `gamepadsFull`, `voiceUnavailable` (T).

**Fix:** List them: "409 (`nameTaken`, `scriptChanged`, `scriptsOnHost`; T:
`notNewer`, `updateBusy`, `gamepadsFull`, `voiceUnavailable`, and
`insufficientStorage` for an update that does not fit)" and "413, also raised
locally before sending; on T also `insufficientMemory` from `POST /update`".
Check that the docstring of `PayloadTooLargeError` and of
`maintenance.update_firmware()` mention the 413 `insufficientMemory` case.

### S-07: F75 and F76 are also available on L

**From source.** **Spec lines 431-432** give platform `T`.

**Evidence:** `http.md:3245-3260`: the route exists while `gamepadRemote` is
true, and it works without Bluetooth.
`src/platform/linux/LinuxCapabilities.h:22` (`gamepadRemote_(scripting)`) and
`src/platform/linux/ble/GamepadApi.cpp:47-59` serve `/gamepad/remote` without
Bluetooth on every `awtrix-linux` build.

**Fix:** Platforms `T, L` for F75 and F76. The code checks the flag, not the
platform, so no code change is needed. Optionally add an integration test of
the virtual gamepad in the container.

### S-08: F88 to F97 are also available on L, but not on a paired E or S

**From source.** **Spec lines 444-453** give platform `T`.

**Evidence:** `src/platform/linux/LinuxRuntime.cpp:359-374` serves OAuth and
secrets on every `awtrix-linux` build while scripting is on.
`LinuxCapabilities.h:19` reports the flags. On E and S the flags appear when the
clock is paired with a script host, but the routes do not exist (see C-01).

**Fix:** Platforms `T, L` for F88 to F97. Add to the notes of 4.10: "On E and S,
the flags `oauth`, `secret` and `tcp` name the modules of the script host, not
routes of the clock." Fix the code with C-01.

### S-09: The platform mark in 4.9 covers more than the pins

**Spec lines 415-419.** "(E, S)" reads as if it applied only to panel wiring and
GPIO pins.

**Docs:** `http.md:2997-3007` and `openapi.yaml:4401-4427` (`x-only: [esp32,
esp32-s3]`): sensor calibration (`tempOffset`, `humOffset`,
`batteryDividerRatio`), auto-brightness tuning (`minBrightness`,
`maxBrightness`, `ldrFactor`, `ldrGamma`, `ldrOnGround`,
`brightnessSmoothing`), `webPort`, `wifiConnectTimeout`, `wifiRoamRssi`,
`dfplayer`, `artnet` and `tempDecimals` are E, S only. `invalidPinConfig` is E,
S only (`http.md:2917-2920`); on T the pin fields are ignored. T adds `mqttTls`
and `mqttTlsPin` (`http.md:2980-2983`).

**Fix:** "System fields cover Wi-Fi and static IP, MQTT (with TLS on T) and
Home Assistant discovery, time server and time zone, hostname and web login,
mirroring, and switches such as `scriptingEnabled`. Only on E, S: sensor
calibration, auto-brightness tuning, panel wiring and GPIO pins, `webPort`,
DFPlayer and Art-Net. Pin errors (E, S) answer `400 invalidPinConfig`."

### S-10: `loop` is not allowed with `station`

**Spec lines 366-369.** The docs (`http.md:2135`) exclude `loop` in combination
with `station`. The code already prevents it (`Sound.station` has no `loop`, see
`models/sound.py:33-37`).

**Fix:** Add "`loop` is not allowed with `station`."

### S-11: The P10 layout keys are incomplete

**Spec line 310:** "`layout`: `version`, `regions`, background, effect,
overlay, palette".

**Docs:** `guides/layouts.md:262-270` and `openapi.yaml:3825-3868`
(NativeLayout, `additionalProperties: false`): `backgroundColor`, `effect`,
`effectSpeed`, `overlay`, `palette`, `paletteBlend`, `paletteSpan`,
`paletteSpeed`. The code has `effect_speed` (`models/layout.py:310`).

**Fix:** List the keys exactly: "`layout`: `version`, `regions`,
`backgroundColor`, `effect`, `effectSpeed`, `overlay`, `palette`,
`paletteBlend`, `paletteSpan`, `paletteSpeed`".

### S-12: `updateImage` comes from the device state, not the capabilities

**Spec line 412 (F68)** and section 2.1. F68 says the image is "checked against
`updateImage`", and 2.1 lists what the capabilities report, so it reads as a
capability. The firmware puts `updateImage` in `GET /api/v1/device`
(`http.md:225`, `device.md:289`), and the code reads it there
(`_resources/maintenance.py:568-569`, `:1012-1013`).

**Fix:** "Firmware upload, image checked against `updateImage` of
`GET /api/v1/device`."

---

## Decisions

All three decisions were taken, see [Implementation](#implementation).

| # | Question | Options | Recommendation | Decision |
| --- | --- | --- | --- | --- |
| 1 | D-01: Should the library also write (and read) the backup ZIP of the web UI, so `maintenance.restore()` can restore a library backup, also in setup mode? | A: docs only. B: export to the firmware format. C: export and import | B. It removes the setup-mode gap, and the format is documented upstream. C can follow later | B: export, the library format is kept |
| 2 | C-05: Limit `duration_ms` and `lifetime_ms` to 2147483647 for all platforms? | All platforms / ESP32 only / no limit | All platforms, after a hardware check on the TC001 | `esp32`, `esp32s3` and `tc002`, from the firmware source, no hardware check (first `esp32`/`esp32s3` only; the TC002 build is 32-bit ARM) |
| 3 | C-07 and C-08: Change the code, or record the exceptions in the spec? | Change code / change spec | Change code. Both are small | Change code |

## Checked and found correct

- Route coverage against `openapi.yaml` v1.3.0 (automated). The status line
  "Analyzed: firmware 1.3.0, commit `8137cee`" is still current.
- 2.1 platforms and `platform.id` values; 2.2 auth, JSON, 415, content types,
  durations, colors, `null`; 2.3 error body; 2.4 the setup-mode allowlist;
  Q1 to Q18; all limits in 2.6; `serviceBusy` with `Retry-After`; the error
  codes named in 3.5; discovery ports and message; mDNS service name;
  `--lan --listen 0.0.0.0`.
- 4.1 to 4.8, 4.10 notes: routes, query parameters (`?secrets=1`, `dir`,
  `path`, `name`), P01 to P09 wire names (compared with `PayloadParser.cpp`),
  all settings keys and their platform marks, sound source rules, F48 paths,
  `scriptsOnHost`, script sounds kept on removal, D4 header names
  (`X-Awtrix-Voice`, `X-Awtrix-OAuth`, `X-Awtrix-Secret`) and the `Origin`
  value, virtual gamepad datagram (32 bytes, ≤ 100 ms).
- Code: retries only on `503 serviceBusy` and never after a transport error;
  one request at a time (sync and async, also on cancellation); error mapping
  including `NotPersistedError` and `UnsupportedFeatureError`; no redirects, no
  cookies, `trust_env=False`; web UI gating before anything is sent; body size
  limits; name, melody and color validation; Q2 to Q9, Q11, Q13, Q15, Q16;
  unset compared to `None` in nested models; multipart field names (`file`,
  `firmware`); zip-slip and zip-bomb protection when reading backups; no
  secrets in logs; sync and async parity.

## Candidate findings that did not hold up

So they are not raised again:

- "`PATCH /api/v1/settings` can answer 507, so the docstring in
  `_resources/settings.py:79` is wrong": not true. `commandPending()`
  (`src/persistence/CommandPersistence.h:9-13`) covers only app order, app
  enabled and radio stations.
- "`LogPage` uses strict types although response models are not strict":
  strict field types are used about 90 times across the response models. It is
  a deliberate pattern, not a deviation of this model.
- "A library backup restored with `system=True` can unpair the target from its
  script host or change its Wi-Fi": that is what restoring the system
  configuration of the source clock means, and the web UI backup does the same.
  It is a design point to document, not a defect.
- JSON nesting deeper than 16 is not checked locally: the firmware answers
  `400 invalidJson` (not silent), and spec 3.4 does not ask for a local check.
- Upload sizes on T are not checked locally: the clock answers 413, and the
  spec leaves this to the device.
- N-01, "`Backup.load` corrupts a backup on Windows" (withdrawn; the id is not
  reused): `Backup.load` opens the file with `os.open`
  ([src/awtrixng/backup.py:325-326](src/awtrixng/backup.py#L325-L326)). The
  descriptor that `os.open` returns without `os.O_BINARY` is in text mode on
  Windows, and the first check read it with plain `os.read()` (`\r\n` becomes
  `\n`, `0x1A` ends the read). But `Backup.load` wraps the descriptor with
  `os.fdopen(descriptor, "rb")`, which switches it to binary mode on Windows.
  A second check on Windows 11 with CPython 3.14.7 read `b"a\r\nb\x1ac"` back
  exactly through `Backup.load`'s way of opening the file. Other Python
  versions were not checked.
