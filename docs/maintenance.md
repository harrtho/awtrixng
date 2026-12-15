# Maintenance

This guide shows the calls that restart a clock, reset it, restore a backup,
install a firmware and read its log. Most of them cannot be undone. The guide
points to the [README](../README.md) for the details and to
[platforms.md](platforms.md) for what was seen on each platform, and does not
repeat them. *Upstream* is the documentation of the firmware, and *awtrix-linux*
is the firmware as a Linux program.

Everything on this page was seen on `awtrix-linux` only, and nothing was seen on
a TC001 or a TC002. No hardware test reboots the clock, puts it to sleep, resets
it, restores a backup, installs a firmware or reads the log: the hardware
transport refuses every one of these requests with every option. No agent and no
CI job sends them to a clock.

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

The backup is the ZIP file that the web UI of the clock makes. A restore
overwrites what the backup holds, entry by entry, and a backup that the clock
rejects raises `RestoreRejectedError` with entries that stay applied. Skipped
entries are no error, so the warnings are worth a look. See
[Restoring a backup](../README.md#restoring-a-backup).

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
