# Discovery

This guide shows how to find the clocks of a network, by a UDP broadcast and by
mDNS, and how to check what was found. It points to the [README](../README.md) for
the details and to [platforms.md](platforms.md) for what was seen on each
platform, and does not repeat them. *Upstream* is the documentation of the
firmware, and *awtrix-linux* is the firmware as a Linux program.

Nothing on this page was seen on a hardware clock, and no mDNS answer was seen on
`awtrix-linux`. The request of either discovery reaches every host of the network:
the UDP broadcast every clock, and the multicast message of mDNS every host. No
hardware test, agent or CI job runs a discovery, and the examples below are
never run by the tests, which only check that the calls match the signatures.

The functions are in `awtrixng.discovery` and are not exported at the top of the
package. A clock that was found is a `DiscoveredClock` with `hostname`, `address`,
`port` and `id`.

## UDP discovery

```python
from awtrixng.discovery import discover, discover_async

for found in discover(timeout=2.0):
    print(found.hostname, found.address, found.port)


async def find() -> None:
    for found in await discover_async(timeout=3.0):
        print(found.hostname, found.address, found.port)
```

`discover()` sends the datagram `FIND_AWTRIXNG` once, to port 4210, and listens on
port 4211 for `timeout` seconds. The call blocks, so async code calls
`discover_async()`. If a router drops `255.255.255.255`, pass `broadcast` with the
broadcast address of the subnet. Clocks in setup mode do not answer. See
[Finding a clock](../README.md#finding-a-clock).

## mDNS discovery

The mDNS discovery needs the package `zeroconf`, which is the extra `mdns`:

```sh
pip install "awtrixng[mdns]"
```

```python
from awtrixng.discovery import discover_mdns, discover_mdns_async

for found in discover_mdns(timeout=2.0):
    print(found.hostname, found.address, found.port, found.id)


async def find() -> None:
    for found in await discover_mdns_async(timeout=3.0):
        print(found.hostname, found.address, found.port, found.id)
```

Without the extra, both functions raise `ImportError` that names the install
command. `discover_mdns()` called in a running event loop raises
`DiscoveryError`. See [Finding a clock by mDNS](../README.md#finding-a-clock-by-mdns).

## Which one

The UDP discovery needs the clock to answer a broadcast on the network of the
computer, and a firewall has to let UDP port 4211 in. The mDNS discovery needs
something that advertises the clock, which the upstream description gives to the
ESP32 builds and the TC002, and a network that passes multicast. Client
isolation can keep either away, and multicast filtering, another subnet or a VLAN
keep the mDNS query or answer away. When one finds nothing, the other may be
tried, and a call can be repeated, as the UDP discovery sends its request once
and the mDNS discovery leaves the repeats within the time to `zeroconf`.

## Combining the results

The two results are not merged by the library. As `id` takes part in the
comparison, the same clock found both ways is not equal, so a caller that wants
one entry per clock compares the address and the port.

```python
from awtrixng.discovery import discover, discover_mdns

clocks = {(found.address, found.port): found for found in discover() + discover_mdns()}
```

## Checking a clock

What is found is a hint and not authenticated: anybody on the network can answer
or advertise. The hostname and the id are untrusted text. A clock is confirmed
with `device.version()` before anything private is sent to it.

```python
from awtrixng import AwtrixClient
from awtrixng.discovery import discover

for found in discover():
    with AwtrixClient(found.address, port=found.port) as clock:
        print(clock.device.version())
```

At most 256 clocks are returned, an address and port once, which is no defense
against spoofing. The package logs nothing and its errors hold no address.
