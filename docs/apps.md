# Apps

This guide shows how to work with the apps of a clock: reading the list, pushing
and deleting apps, showing one, switching apps on and off, ordering them, and
reading and changing the settings of the built-in apps. It points to the
[README](../README.md) for the details and to [platforms.md](platforms.md) for what
was seen on each platform, and does not repeat them. Every observation on this
page is attributed as it is there: *upstream* is the documentation of the
firmware, *awtrix-linux* is the firmware as a Linux program, and nothing here was
seen on a TC001 or a TC002 unless it says so.

On a TC001 and a TC002, the owner reported that the hardware tests that read the
list, that show an app and move to the next and the previous one, that switch an
`awtrixng-hw-` app off and on with `set_enabled`, and that read the settings of
`Time` passed on 2026-12-09; run details are not recorded. The other calls on
this page, among them `set_order` and `update_builtin_config`, were not seen on a
clock.

All methods are on `clock.apps`. The asynchronous client has the same methods,
which are awaited.

## Reading the list of apps

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    for app in clock.apps.list():
        print(app.name, app.origin, app.enabled, app.in_loop, app.slot)
```

`list()` returns an `AppInfo` for each app, in the order of the clock. A name that
the order holds, though no app has it, is listed with `present` false. The fields
of scripts and modules follow the upstream documentation and were checked with
mock data only. See [App list](../README.md#app-list).

## Pushing and deleting apps

```python
from awtrixng import AwtrixClient, PushedApp

with AwtrixClient("awtrix.local") as clock:
    clock.apps.push("weather", PushedApp(text="21 C"))
    clock.apps.push_many("stocks", [PushedApp(text="ABC 12"), PushedApp(text="XYZ 34")])
    clock.apps.delete("weather")
```

`push` replaces the app of the same name completely, and `push_many` makes the
names `stocks0`, `stocks1` and so on. `lifetime_ms` and `lifetime_expiry` limit
how long an app stays. `delete` raises nothing for a name that no app has, so a
typo goes unnoticed. By the upstream description, pushed apps are in the memory of
the clock and are gone after a restart; on awtrix-linux, a pushed app was gone
after a reset of the settings, which restarts it. See
[Pushed apps](../README.md#pushed-apps), and
[payload.md](payload.md) for the fields of an app.

## Pushing the apps again after a restart

```python
from awtrixng import AwtrixClient, PushedApp, PushedAppKeeper

with AwtrixClient("awtrix.local") as clock:
    keeper = PushedAppKeeper(clock)
    keeper.push("weather", PushedApp(text="21 C"))
    keeper.reboot()
```

A restart of the clock removes its pushed apps and its held notifications.
`PushedAppKeeper` (and `AsyncPushedAppKeeper`) remembers what is pushed through
it, and `reboot()` restarts the clock, waits until it is back and pushes the
remembered entries again in their order. `repush()` does the push again alone,
for a restart that the keeper did not make, and `repush(only_missing=True)`
leaves alone the apps that the clock still lists. `forget(name)`, `clear()` and
`names()` act on the memory only.

What to keep in mind:

- It is opt-in. The client remembers nothing, a call of `client.device.reboot()`
  is not tracked, and nothing is pushed again after a factory reset.
- Nothing watches the clock. The keeper starts no thread, task or timer, and it
  pushes only when a method is called.
- An app is remembered after the clock answered with success. After a timeout,
  or a cancelled task, the clock may hold an app that the keeper does not know.
- A held notification that is dismissed on the clock itself, and not with
  `keeper.dismiss(name)`, is sent again by the next push again.
- The memory is in the process only. It is not written to a file, and the
  library backup does not include it.
- An app with a lifetime comes back with what is left of it. One that is over is
  dropped, unless it is marked when it ends, which the clock keeps.

See [Pushing the apps again after a
restart](../README.md#pushing-the-apps-again-after-a-restart) for the details,
and [platforms.md](platforms.md) for what was seen.

## Showing an app

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.apps.show("weather", fast=True)
    clock.apps.next()
    clock.apps.previous()
```

`show` takes the name of an app, and `fast` must be a `bool`. A name that no app
has, and an app that is switched off, raise `NotFoundError` on awtrix-linux.
`next` and `previous` skip an app that is switched off there. See
[Showing an app](../README.md#showing-an-app).

## Switching apps on and off, and the order

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    clock.apps.set_enabled("Date", False)
    clock.apps.set_order(["Date"], ["weather", "Time"])
```

**`disabled` of `set_order` is the complete list of the switched-off apps.** Every
app that it does not name is switched on, also one that `set_enabled` switched off
before. `set_order(["Date"])` leaves `Date` as the only app that is off. To change
one app, use `set_enabled`. `disabled` is required, and `order` lists the apps
that come first, in that order. If the clock applied a change but could not save
it, `NotPersistedError` is raised. By the upstream documentation, and not seen on
a clock, the TC002 ignores the apps Date, Temperature, Humidity and Battery in an
order. See [Order and switching apps](../README.md#order-and-switching-apps).

## Settings of the built-in apps

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    config = clock.apps.builtin_config("Time")
    for field in config.fields:
        print(field.key, field.type, field.value)
    clock.apps.update_builtin_config("Time", {"time24h": False})
```

`builtin_config` reads the settings of an app such as `Time` or `Date`, and
`update_builtin_config` changes them, all or nothing. Which settings an app has
depends on the clock, so read them and do not assume them. These are the global
settings of the clock, the same ones that `settings.get()` and `settings.update()`
read and change, see [settings.md](settings.md). By the upstream description, the
TC002 offers the settings of `Time` only, and nothing here was seen on a clock.
See [Settings of the built-in apps](../README.md#settings-of-the-built-in-apps).

## Errors

An error answer raises an `ApiError` or a subclass, such as `NotFoundError`
for an unknown or switched-off app, `InvalidValueError` for a wrong value, and
`InsufficientStorageError` for a push beyond the 50 pushed apps of the clock. A
name or an input that the library refuses raises `ValueError` and sends nothing,
see [Inputs that the library refuses](../README.md#inputs-that-the-library-refuses)
and [Errors](../README.md#errors).
