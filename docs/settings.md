# Settings

This guide shows how to read, change and reset the settings of a clock. It points
to the [README](../README.md) for the details and to [platforms.md](platforms.md)
for what was seen on each platform, and does not repeat them. Every observation
on this page is attributed as it is there: *upstream* is the documentation of the
firmware, *awtrix-linux* is the firmware as a Linux program, and nothing here was
seen on a TC001 or a TC002 unless it says so.

On a TC001 and a TC002, the owner reported that the hardware test that reads the
settings passed on 2026-12-09; run details are not recorded. No test changes or
resets the settings, so changing and resetting them was not seen on a clock. What
was seen of that is from `awtrix-linux`, and the rest comes from the upstream
documentation.

All methods are on `clock.settings`. The asynchronous client has the same methods,
which are awaited.

## Reading

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    settings = clock.settings.get()
    if settings.auto_transition is True:
        print("the apps change by themselves")
```

`get()` returns a `Settings`. A clock sends only the settings that it has, so a
field that was not sent is `None`: test a switch with `is True` or `is False`.
`model_fields_set` tells a key that was not sent from a `null` that was sent.
These are the same global settings that `apps.update_builtin_config` changes, see
[apps.md](apps.md). See [Settings of the clock](../README.md#settings-of-the-clock).

## Changing

```python
from datetime import timedelta

from awtrixng import AwtrixClient, SettingsUpdate, WeekdayBarUpdate

with AwtrixClient("awtrix.local") as clock:
    clock.settings.update(
        SettingsUpdate(
            auto_transition=False,
            app_duration_ms=timedelta(seconds=10),
            weekday_bar=WeekdayBarUpdate(show=False),
        )
    )
```

`update()` sends a `PATCH` and returns all settings. A field that is left out is
not sent, so the clock keeps it, and an update has to set at least one field. The
idiom for a change of what the clock has is to read the settings, turn them into
an update with `to_update()`, change it and send it:

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    update = clock.settings.get().to_update()
    update.auto_transition = False
    clock.settings.update(update)
```

The change is all or nothing: one wrong value raises `InvalidValueError`, whose
`field` names the first wrong key, and nothing is changed. The library checks no
ranges, apart from two numbers that awtrix-linux took without an error and read
back as other values: an `app_duration_ms` above 9223372036854775807 and a `gamma`
of 3.4028235677973366e38 or more, which are refused with the `ValidationError` of
pydantic.
Upstream gives no upper limit for either. A `gamma` is a 32-bit float on
awtrix-linux, so compare it with a tolerance. `enlarge_apps` is documented
upstream for the TC002, where it draws pushed apps and notifications at double
size; this was not seen on a clock. See
[Changing the settings](../README.md#changing-the-settings) and
[Inputs that the library refuses](../README.md#inputs-that-the-library-refuses).

The changes persist: upstream says that they survive a restart, and on
awtrix-linux they were still there after one. However, a 200 was no proof that
a change was saved: with a data folder that could not be written to, the old
value came back. `NotPersistedError` exists for the answer
507 "applied, not saved yet", which other routes give, and was not seen on this
route.

## Resetting

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.settings.reset(confirm=True)
```

`reset()` sets all settings back to their defaults and restarts the clock. Without
`confirm=True` itself, `ConfirmationRequiredError` is raised and nothing is sent.
The clock answers before it restarts, and the library waits for nothing, so the
next call can fail with `ConnectionFailed` until the clock is back. By the
upstream description, the system configuration, such as Wi-Fi and MQTT, stays as
it is. On awtrix-linux, the settings read back as those of a new clock, while the
`/system` configuration, the scripts and the order lists were kept and a pushed
app was gone. A 200 is no proof that the settings were reset: with a data folder
that could not be written to, awtrix-linux answered 200 and restarted, and the
saved settings stayed. No test resets a clock. See
[Resetting the settings](../README.md#resetting-the-settings) and the block "Reset
of the settings" in [platforms.md](platforms.md).

## Errors

An error answer raises an `ApiError` or a subclass: `AuthenticationError` for a
401, `InvalidValueError` for a 422, `DeviceBusyError` for a 503 that stays after
the retries, and `InsufficientStorageError` for a 507. A 403 in the setup mode is
described upstream for the routes of the settings and was not seen on a clock.
An answer that cannot be read raises `InvalidResponseError`. See
[Errors](../README.md#errors).
