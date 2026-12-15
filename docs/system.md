# System configuration

This guide shows how to read and change the configuration of the system of a
clock, how to scan for Wi-Fi networks and how to give a new clock its network. It
points to the [README](../README.md) for the details and to
[platforms.md](platforms.md) for what was seen on each platform, and does not
repeat them. *Upstream* is the documentation of the firmware, and *awtrix-linux*
is the firmware as a Linux program.

No hardware test reads or changes the configuration of the system or scans for
Wi-Fi networks: the hardware transport refuses every request to `/api/v1/system`
and below it with every option. What is known about the system was seen on
`awtrix-linux` only, and nothing on this page was seen on a TC001 or a TC002.

All methods are on `clock.system`. The asynchronous client has the same methods,
which are awaited.

## Reading

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    config = clock.system.get()
    print(len(config.model_fields_set), "keys were sent")
```

`get()` returns a `SystemConfig`. A clock sends only the keys that it has, so a
field is `None` when its key was not sent. Test a switch with `is True` or
`is False`. See [System configuration](../README.md#system-configuration).

## Secrets

The passwords and the key of the script host are read only with
`include_secrets=True`, which can only be given by keyword.

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    config = clock.system.get(include_secrets=True)
    print(config.wifi_pass)  # a mask, never the text
    text = config.wifi_pass.get_secret_value() if config.wifi_pass else None
```

A secret shows a mask in `repr`, `str` and the dumps of a model, and the text
comes only from `get_secret_value()`. The answer of a change never has the
secrets. The details are under
[System configuration](../README.md#system-configuration).

## Changing

```python
from awtrixng import AwtrixClient, SystemUpdate

with AwtrixClient("awtrix.local") as clock:
    config = clock.system.update(SystemUpdate(mqtt_host="broker.local", mqtt_port=1883))
```

`update()` sends only the fields that are set and returns the new
`SystemConfig`. Unknown fields, a wrong type and an empty secret are refused
before a request is sent, and the clock ignores an empty secret, so a secret
cannot be cleared. A change of the network or the login can make the clock
unreachable, and most changes need a restart, which the library does not do. By
the upstream description, a clock in setup mode accepts only `wifi_ssid`,
`wifi_pass` and `hostname`, which was not seen. See
[System configuration](../README.md#system-configuration).

## Scanning for networks

```python
from awtrixng import AwtrixClient

with AwtrixClient("awtrix.local") as clock:
    for network in clock.system.wifi_scan(timeout=30.0, interval=1.0):
        print(network.rssi, network.enc)
```

`wifi_scan()` returns a list of `WifiNetwork` and repeats the request while the
clock answers that it is scanning. A scan that is not done within `timeout`
raises `RequestTimeout`. The `ssid` is left out of `repr` and of the errors, so
the example prints no name. See
[System configuration](../README.md#system-configuration).

## Setting up a new clock

```python
from awtrixng import AwtrixClient

# 192.168.4.1 is the setup address that the upstream description names.
with AwtrixClient("192.168.4.1") as clock:
    clock.system.configure_wifi("net-a", "made-up-password", hostname="kitchen")

with AwtrixClient("kitchen.local") as clock:
    version = clock.device.wait_until_online()
```

`configure_wifi()` stores the network and asks the clock to restart, unless
`reboot` is `False`. The clock then has another address, and a new client waits
for it. An empty `password` raises `ValueError`. A `password` of `None` is an open
network: no `wifiPass` is sent and the clock keeps the password that it holds, so
it may still join the new network with the old one, as only a factory reset or a
restore clears it. The address of the setup mode is by the upstream description,
and the setup mode was not seen on a clock. See
[Setting up a new clock](../README.md#setting-up-a-new-clock) and, for finding
the clock again, [discovery.md](discovery.md).

## Privacy

The configuration holds the Wi-Fi details, the network, MQTT, the login and
more, and a scan lists the networks around the clock. Nothing of it is to be
pasted into an issue, a log or a chat.
The library keeps the secrets, the `ssid` of a scan and the values of an answer
that cannot be read out of `repr` and of its error messages. What was seen on
`awtrix-linux` is in [platforms.md](platforms.md).
