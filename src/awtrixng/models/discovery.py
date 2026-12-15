"""A clock that was found by the discovery on the local network."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DiscoveredClock:
    """A clock that was found by ``awtrixng.discovery``.

    ``hostname`` is the name that the clock sent, ``address`` is the IPv4
    address that the answer came from, as text, and ``port`` is the port of the
    web interface. The port is 80 if the clock did not name one. By the upstream
    description a clock leaves the port out when it is 80, and the ESP32 and
    ESP32-S3 builds name it otherwise. ``id`` is the device id that the clock
    published in the ``id`` entry of its mDNS record, or ``None`` if it was not
    found by mDNS or the record had no usable one. ``id`` takes part in the
    comparison, so the same clock found by both ways is not equal.

    The answer is a single unauthenticated message, so anybody on the network
    can send one, and the values are hints only. The hostname is untrusted text:
    it can be anything that the sender chose, so do not use it unchecked in a
    path, a command or a page. Confirm a clock by asking it, for example with
    ``device.version()``, before sending it anything private. The class is
    frozen and hashable. Build it with keyword arguments: more fields with a
    default may follow, and the order of the fields may change.

    Nothing here was seen on a hardware clock.
    """

    hostname: str
    address: str
    port: int = 80
    id: str | None = None
