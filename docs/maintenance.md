# Maintenance

This guide shows the calls that restart a clock, reset it, restore a backup,
install a firmware and read its log. Most of them cannot be undone. The guide
points to the [README](../README.md) for the details and to
[platforms.md](platforms.md) for what was seen on each platform, and does not
repeat them. *Upstream* is the documentation of the firmware, and *awtrix-linux*
is the firmware as a Linux program.

Everything on this page was seen on `awtrix-linux` only, and nothing was seen on
a TC001 or a TC002. For the library backup, what was not seen on `awtrix-linux`
either is listed in the [README](../README.md#library-backup-experimental) and
in [platforms.md](platforms.md). No hardware test reboots the clock, puts it to
sleep, resets it, restores a backup (of the clock or of the library), installs a
firmware or reads the log: the hardware transport refuses every one of these
requests with every option. No agent and no CI job sends them to a clock.

All methods are on `clock.device` and `clock.maintenance`. The asynchronous client
has the same methods, which are awaited.

## Restarting and waiting

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.device.reboot()
    version = clock.device.wait_until_online(timeout=120, wait_for_offline=5)
```

`reboot()` returns at once, as the clock answers before it restarts, and
`wait_until_online()` polls until it answers again. See
[Restarting the clock](../README.md#restarting-the-clock) and
[Waiting until the clock is online](../README.md#waiting-until-the-clock-is-online).

`sleep()` puts an ESP32 or an ESP32-S3 into deep sleep and raises
`UnsupportedFeatureError` for a `tc002` and for `linux`. A clock that sleeps
cannot be reached over the network by the upstream description.

```python
from datetime import timedelta

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.device.sleep(timedelta(minutes=5))
```

## Confirmation

`maintenance.factory_reset()`, `maintenance.restore()` and
`maintenance.update_firmware()` send nothing, and read no file, unless `confirm`
is `True` itself. `ConfirmationRequiredError` is raised for `False`, `1`, `"yes"`,
`None` and a call without it. There is no second question and no way back. The
cached capabilities are dropped once the request has been sent.

## Factory reset

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.maintenance.factory_reset(confirm=True)
```

The reset erases the settings, the system configuration and the files by the
upstream description, and the clock then starts in its setup mode, off the
network. `device.wait_until_online()` is not the follow-up, and the clock is set
up again as described in [system.md](system.md). See
[Factory reset](../README.md#factory-reset).

## Restoring a backup

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    result = clock.maintenance.restore("backup.zip", confirm=True)
    print(result.applied, len(result.warnings))
```

The backup is the ZIP file that the web UI of the clock makes. The clock has no
route that makes one, and `Backup.to_firmware_zip()` makes a file in the same
layout from a backup of the library (see
[Exporting for the clock's own restore](#exporting-for-the-clocks-own-restore)). A
backup of the library is another format, described next, and each of the two
restores refuses the file of the other.
A restore
overwrites what the backup holds, entry by entry, and a backup that the clock
rejects raises `RestoreRejectedError` with entries that stay applied. Skipped
entries are no error, so the warnings are worth a look. See
[Restoring a backup](../README.md#restoring-a-backup).

## Library backup

```python
from awtrixng import AwtrixClient, BackupRestoreError

with AwtrixClient("awtrix.local") as clock:
    backup = clock.maintenance.create_backup()
    backup.save("clock.backup")
    print(backup.describe().counts)

    result = clock.maintenance.restore_backup("clock.backup", dry_run=True)
    print(result.applied)

    try:
        clock.maintenance.restore_backup(
            "clock.backup", confirm=True, kinds=["settings", "icons"]
        )
    except BackupRestoreError as error:
        print(len(error.result.failures), error.result.aborted)
```

`create_backup` reads the clock into a `Backup` that `save` writes for its owner
only (mode 0600, not on Windows), and `restore_backup` puts it back. The file is
not encrypted and is to be kept like a password file: `contains_secrets` covers only
the four secrets of the system configuration, which `include_secrets=True` asks for,
and the source and data of scripts and the addresses of radio stations can hold
credentials without it. A restore is a merge that deletes nothing, is not atomic
and has no way back. It needs `confirm=True` unless it is a dry run, writes the
system configuration only with `system=True`, last and to a clock of the same
platform, and never restarts the clock, so the login or the Wi-Fi may change and
the client may no longer reach the clock. A script can restart up to three times.
The stations of the clock are all kept and the apps switched off on the clock
stay off, except a station or an app whose name cannot be sent again (a control
character): the clock takes the whole list, so a station like that is lost and
an app like that is switched on again, and each is counted as the warning
`name_not_portable`. An entry that the clock refuses is recorded in a
`BackupRestoreError` at the end. An entry that the clock applied but did not
save counts as applied and as the warning `not_persisted`, and a restart of the
clock before the restore is repeated loses it. See
[Library backup](../README.md#library-backup-experimental) and
[platforms.md](platforms.md).

## Exporting for the clock's own restore

```python
from awtrixng import AwtrixClient, Backup

backup = Backup.load("clock.backup")
export = backup.to_firmware_zip(system=True, wifi_password="wifi-password")
print(export.categories, export.warnings, export.contains_secrets)
export.save("clock-restore.zip")

with AwtrixClient("awtrix.local") as clock:
    result = clock.maintenance.restore(export.data, confirm=True)
    print(result.applied)
    clock.device.reboot()
```

`to_firmware_zip` writes a backup of the library in the layout of the ZIP file of
the web UI, which `maintenance.restore` sends to the clock. By the upstream
description, that is the one write that a clock in setup mode takes, so a library
backup comes back to a clock after a factory reset this way. Nothing is sent or
written by the export itself, and the backup stays as it is. The system
configuration and the Wi-Fi are in the file only with `system=True`, and a
`wifi_password` without `system=True` raises `ValueError`. The clock replaces the
settings as a whole, so missing settings go back to their defaults, and it
replaces the order of the apps, the stations and the links of the icons. It checks
no platform. A restart right after the restore keeps a running script from writing
over its restored store.

What the export leaves out, each with a warning in `export.warnings`:

- The Wi-Fi without its password. `config/wifi.json` is written only with a
  password, from `wifi_password` or from a backup made with
  `include_secrets=True`; without one it is left out (`wifi_without_password`), so
  the clock is never left with a network that it cannot join. This includes an
  open Wi-Fi: a backup leaves an empty password out and an empty `wifi_password`
  raises `ValueError`, so an open network is never exported.
- The switch of a login that is on without its password
  (`login_without_password`). The name of the user is kept.
- A script host without its key (`script_host_without_key`), which the clock
  refuses together with the whole system file.
- Links of icons with a name that the clock cannot link, or with the icon of an
  earlier link (`name_not_portable`), links with a hub, a slug or a checksum that
  the clock refuses (`invalid_link`), and the whole file of the links that are
  kept if it is over 16 KiB or 64 links (`too_large`). A link to an icon that is
  not in the export stays in the file, and the clock drops it at the restore if it
  does not have the icon.

On an ESP32 that is paired with a script host, the web UI sends the sources and
stores of the scripts to the script host, while `maintenance.restore(export.data)`
sends the whole file to the clock; `restore_backup` reports such scripts as 409
`scriptsOnHost` instead. `tests/integration/test_backup_firmware.py` ran against
`awtrix-linux`: 8 tests passed and 2 were skipped: the synchronous and the
asynchronous variant of the test of a clock in setup mode, as `awtrix-linux` has
no setup mode. See
[Export to the format of the clock](../README.md#export-to-the-format-of-the-clock).

## Firmware upload

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    result = clock.maintenance.update_firmware("firmware-awtrix-ng.bin", confirm=True)
    print(result.previous_version, result.version)
```

The image comes from the firmware project. A firmware that does not run can leave
the clock out of reach. The upload is sent once and never repeated, and the call
waits until the clock reports another version or a lower uptime, otherwise it
raises `FirmwareUpdateError`. See [Firmware upload](../README.md#firmware-upload).

## Log

```python
from contextlib import closing

from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    page = clock.device.logs()
    print(page.next, len(page.lines))
    with closing(clock.device.follow_logs(interval=0.5, history=False)) as lines:
        for line in lines:
            print(len(line))
```

`logs()` reads the log once, and `follow_logs()` gives out each new line once and
never ends by itself. The example prints the number of lines and their length,
as every line is private: by the upstream description it can hold the names of
networks, addresses, the host of the MQTT broker and the output of scripts. The
lines are left out of `repr` and of the messages of errors, and are not to be
pasted into an issue. See [Log](../README.md#log).
