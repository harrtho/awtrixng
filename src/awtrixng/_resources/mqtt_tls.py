"""The ``mqtt_tls`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.mqtt_tls import get_mqtt_tls
from awtrixng.models.mqtt_tls import MqttTlsState

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class MqttTlsResource:
    """The trust of the clock in its MQTT broker. Use it as ``client.mqtt_tls``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def state(self) -> MqttTlsState:
        """Read the state of the MQTT trust of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``MqttTlsState``. ``ca`` is ``"public"``, ``"uploaded"``
        or ``"unusable"``, and ``pending`` is the fingerprint of the certificate
        of a broker that the clock refused, or ``None``. The fingerprint
        identifies the broker, so an answer that cannot be read raises
        ``InvalidResponseError`` with a message that shows no value.

        The clock must report the capability flag ``mqttTls``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

        Seen on awtrix-linux, which reports ``mqttTls`` also after the scripting
        was switched off: ``{"ca": "public", "pending": None}`` without an
        upload, ``"uploaded"`` after one, ``"unusable"`` after the stored file
        could not be read, and a ``pending`` of 64 lower case digits, the SHA-256
        of the certificate of a broker with a certificate that no authority
        vouched for, which went to ``None`` after the fingerprint was set as
        ``mqtt_tls_pin``. The upstream pages mark the route for the TC002 only.
        Nothing was seen on a TC002.
        """
        return self._client._send(get_mqtt_tls())


class AsyncMqttTlsResource:
    """The trust of the clock in its MQTT broker. Use it as ``client.mqtt_tls``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def state(self) -> MqttTlsState:
        """Read the state of the MQTT trust of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is a ``MqttTlsState``. ``ca`` is ``"public"``, ``"uploaded"``
        or ``"unusable"``, and ``pending`` is the fingerprint of the certificate
        of a broker that the clock refused, or ``None``. The fingerprint
        identifies the broker, so an answer that cannot be read raises
        ``InvalidResponseError`` with a message that shows no value.

        The clock must report the capability flag ``mqttTls``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again.

        Seen on awtrix-linux, which reports ``mqttTls`` also after the scripting
        was switched off: ``{"ca": "public", "pending": None}`` without an
        upload, ``"uploaded"`` after one, ``"unusable"`` after the stored file
        could not be read, and a ``pending`` of 64 lower case digits, the SHA-256
        of the certificate of a broker with a certificate that no authority
        vouched for, which went to ``None`` after the fingerprint was set as
        ``mqtt_tls_pin``. The upstream pages mark the route for the TC002 only.
        Nothing was seen on a TC002.
        """
        return await self._client._send(get_mqtt_tls())
