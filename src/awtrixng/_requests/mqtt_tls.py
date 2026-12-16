"""Requests about the trust of the clock in its MQTT broker."""

from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.mqtt_tls import MqttTlsState

_PATH: Final = "/api/v1/mqtt/tls"
# The route exists only where the capability flag mqttTls is true, and no
# platform is named, as the flag tells whether the clock has it. The upstream
# pages mark the route for the tc002 only, and awtrix-linux reports the flag.
_STATE: Final = Requirement("the MQTT TLS state", flags=frozenset({"mqttTls"}))


def get_mqtt_tls() -> Operation[MqttTlsState]:
    """Read the state of the MQTT trust of the clock.

    The request is a ``GET`` without a body and without a query. The answer is
    read as a ``MqttTlsState``, whose errors show no value, as the fingerprint
    identifies the broker. The clock must report the capability flag ``mqttTls``,
    and no platform is named.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=model_parser(MqttTlsState),
        requires=_STATE,
    )
