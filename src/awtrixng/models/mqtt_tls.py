"""The trust of the MQTT connection of the clock to its broker."""

from pydantic import StrictStr

from awtrixng.models.base import ResponseModel


class MqttTlsState(ResponseModel):
    """The state of the MQTT trust, as ``mqtt_tls.state`` reads it.

    ``ca`` says which authorities the clock trusts for the broker: ``"public"``
    for the public ones, ``"uploaded"`` for the one that was sent with
    ``mqtt_tls.set_ca``, and ``"unusable"`` if the stored one cannot be read.
    ``pending`` is the fingerprint of the certificate of a broker that the clock
    refused, as 64 lower case hexadecimal digits of its SHA-256, or ``None`` if
    there is none. Trusting that broker is done by sending the fingerprint as
    ``mqtt_tls_pin`` with ``system.update``. ``ca`` is a plain text, so that a new
    value of a newer firmware does not break the parsing, and the form of
    ``pending`` is left to the clock.

    Both keys are required, and the types are strict: a missing one, or one of
    another type, fails the whole answer, and ``pending`` has to be sent as a text
    or as ``null``. The three values of ``ca`` and a ``pending`` of 64 digits that
    equals the SHA-256 of the certificate of a broker were seen on
    ``awtrix-linux``; nothing was seen on a TC002.
    """

    ca: StrictStr
    pending: StrictStr | None
