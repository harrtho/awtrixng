"""The ``mqtt_tls`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.mqtt_tls import (
    delete_mqtt_tls_ca,
    get_mqtt_tls,
    set_mqtt_tls_ca,
)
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

    def set_ca(self, pem: str) -> MqttTlsState:
        """Trust only the authorities of ``pem`` for the MQTT broker of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        ``pem`` is the text of one or more certificates of authorities in PEM
        form. It is sent as it is, and the answer is the new ``MqttTlsState``,
        whose ``ca`` is ``"uploaded"``. By the upstream description the upload
        replaces the public authorities, and a fingerprint that was pinned, from
        the next attempt to connect on, without a restart of the clock. Only the
        trust of the MQTT connection changes, and the access by HTTP does not.
        Sending the same text again is harmless.

        A wrong authority stops the MQTT connection until another one is
        uploaded or ``delete_ca()`` is called. The clock never returns what was
        uploaded, so this library cannot undo an upload or a deletion, and the
        text of an earlier upload has to be kept by the caller.

        ``ValueError`` is raised before anything is sent, with a message that never
        shows the text, for a ``pem`` that is no ``str``, holds a lone
        surrogate, is empty or only white space, has more than 65536 bytes in
        UTF-8, holds the text ``PRIVATE KEY`` in any case (the clock stored a
        private key that stood beside a certificate) or holds no block of a
        certificate: a line ``-----BEGIN CERTIFICATE-----`` or ``-----BEGIN
        X509 CERTIFICATE-----``, lines after it that hold base64 and white space
        only, with at least one character of base64, and a line with the same
        label in ``-----END ...-----``, both markers at the start of their
        line. Whether the block is a certificate is left to the clock, which
        answers 422 (``InvalidValueError`` with the field ``certificate``). The
        text is never part of an exception, a log or the representation of a
        request. No text that passes these checks makes a body of more than
        393280 bytes, the limit of the request. 507
        (``InsufficientStorageError``, not ``NotPersistedError``) says that the
        clock could not save it, and the stored authority is kept.

        The clock must report the capability flag ``mqttTls``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``AuthenticationError`` is raised for a wrong login,
        and a busy clock (``serviceBusy``) is asked again.

        Seen on awtrix-linux: a refused text left the state and the stored file
        as they were, a second upload replaced the first, the upload was still
        there after the program was restarted, and the clock took a bundle of
        certificates, text before and after a block, CRLF line ends, a
        certificate that is no authority, an expired one and one that is not yet
        valid, and it refused a marker that did not start its line, markers with
        different labels, a body without base64 and one with a character that
        is none. 422 named the field ``certificate`` with ``expected a PEM
        string``, ``invalid certificate`` or ``at most 65536 bytes`` (counted in
        bytes), and 507 ``not saved`` was answered when its folder could not be
        written. That the clock then trusts only the uploaded authority is the
        upstream description; what was seen is that the ``pending`` of a
        refused broker went to ``None`` after its certificate was uploaded. The
        upstream pages mark the route for the TC002 only. Nothing was seen on a
        TC002.
        """
        return self._client._send(set_mqtt_tls_ca(pem))

    def delete_ca(self) -> MqttTlsState:
        """Delete the uploaded CA, so that the clock trusts the public authorities.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is the new ``MqttTlsState``, whose ``ca`` is ``"public"``. The
        call also removes a stored CA that cannot be read (``ca`` is
        ``"unusable"``, as when the file was damaged), and so is the way back from
        a wrong upload. By the upstream description the change counts from the
        next attempt to connect on, without a restart, and a clock without an
        upload answers with the same state, so the call can be repeated. Only the
        trust of the MQTT connection changes, and the access by HTTP does not.

        The clock never returns what was uploaded, so this library cannot undo a
        deletion either: the text of an earlier upload has to be kept by the
        caller.

        The clock must report the capability flag ``mqttTls``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``AuthenticationError`` is raised for a wrong login,
        and a busy clock (``serviceBusy``) is asked again. 507
        (``InsufficientStorageError``, not ``NotPersistedError``) says that the
        clock could not save the change.

        Seen on awtrix-linux: ``ca`` was ``"public"`` after the delete of an
        upload and of a stored file that was damaged, also after the program was
        restarted, and a second delete was answered with the same state. A
        request body was ignored. 507 ``not saved`` was answered when the folder
        could not be written, and the state stayed as it was. The upstream pages
        mark the route for the TC002 only. Nothing was seen on a TC002.
        """
        return self._client._send(delete_mqtt_tls_ca())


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

    async def set_ca(self, pem: str) -> MqttTlsState:
        """Trust only the authorities of ``pem`` for the MQTT broker of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        ``pem`` is the text of one or more certificates of authorities in PEM
        form. It is sent as it is, and the answer is the new ``MqttTlsState``,
        whose ``ca`` is ``"uploaded"``. By the upstream description the upload
        replaces the public authorities, and a fingerprint that was pinned, from
        the next attempt to connect on, without a restart of the clock. Only the
        trust of the MQTT connection changes, and the access by HTTP does not.
        Sending the same text again is harmless.

        A wrong authority stops the MQTT connection until another one is
        uploaded or ``delete_ca()`` is called. The clock never returns what was
        uploaded, so this library cannot undo an upload or a deletion, and the
        text of an earlier upload has to be kept by the caller.

        ``ValueError`` is raised before anything is sent, with a message that never
        shows the text, for a ``pem`` that is no ``str``, holds a lone
        surrogate, is empty or only white space, has more than 65536 bytes in
        UTF-8, holds the text ``PRIVATE KEY`` in any case (the clock stored a
        private key that stood beside a certificate) or holds no block of a
        certificate: a line ``-----BEGIN CERTIFICATE-----`` or ``-----BEGIN
        X509 CERTIFICATE-----``, lines after it that hold base64 and white space
        only, with at least one character of base64, and a line with the same
        label in ``-----END ...-----``, both markers at the start of their
        line. Whether the block is a certificate is left to the clock, which
        answers 422 (``InvalidValueError`` with the field ``certificate``). The
        text is never part of an exception, a log or the representation of a
        request. No text that passes these checks makes a body of more than
        393280 bytes, the limit of the request. 507
        (``InsufficientStorageError``, not ``NotPersistedError``) says that the
        clock could not save it, and the stored authority is kept.

        The clock must report the capability flag ``mqttTls``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``AuthenticationError`` is raised for a wrong login,
        and a busy clock (``serviceBusy``) is asked again.

        Seen on awtrix-linux: a refused text left the state and the stored file
        as they were, a second upload replaced the first, the upload was still
        there after the program was restarted, and the clock took a bundle of
        certificates, text before and after a block, CRLF line ends, a
        certificate that is no authority, an expired one and one that is not yet
        valid, and it refused a marker that did not start its line, markers with
        different labels, a body without base64 and one with a character that
        is none. 422 named the field ``certificate`` with ``expected a PEM
        string``, ``invalid certificate`` or ``at most 65536 bytes`` (counted in
        bytes), and 507 ``not saved`` was answered when its folder could not be
        written. That the clock then trusts only the uploaded authority is the
        upstream description; what was seen is that the ``pending`` of a
        refused broker went to ``None`` after its certificate was uploaded. The
        upstream pages mark the route for the TC002 only. Nothing was seen on a
        TC002.
        """
        return await self._client._send(set_mqtt_tls_ca(pem))

    async def delete_ca(self) -> MqttTlsState:
        """Delete the uploaded CA, so that the clock trusts the public authorities.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        and may still change.

        The answer is the new ``MqttTlsState``, whose ``ca`` is ``"public"``. The
        call also removes a stored CA that cannot be read (``ca`` is
        ``"unusable"``, as when the file was damaged), and so is the way back from
        a wrong upload. By the upstream description the change counts from the
        next attempt to connect on, without a restart, and a clock without an
        upload answers with the same state, so the call can be repeated. Only the
        trust of the MQTT connection changes, and the access by HTTP does not.

        The clock never returns what was uploaded, so this library cannot undo a
        deletion either: the text of an earlier upload has to be kept by the
        caller.

        The clock must report the capability flag ``mqttTls``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``AuthenticationError`` is raised for a wrong login,
        and a busy clock (``serviceBusy``) is asked again. 507
        (``InsufficientStorageError``, not ``NotPersistedError``) says that the
        clock could not save the change.

        Seen on awtrix-linux: ``ca`` was ``"public"`` after the delete of an
        upload and of a stored file that was damaged, also after the program was
        restarted, and a second delete was answered with the same state. A
        request body was ignored. 507 ``not saved`` was answered when the folder
        could not be written, and the state stayed as it was. The upstream pages
        mark the route for the TC002 only. Nothing was seen on a TC002.
        """
        return await self._client._send(delete_mqtt_tls_ca())
