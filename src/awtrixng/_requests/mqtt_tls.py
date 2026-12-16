"""Requests about the trust of the clock in its MQTT broker."""

import re
from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.mqtt_tls import MqttTlsState

_PATH: Final = "/api/v1/mqtt/tls"
_CA_PATH: Final = "/api/v1/mqtt/tls/ca"
# The route exists only where the capability flag mqttTls is true, and no
# platform is named, as the flag tells whether the clock has it. The upstream
# pages mark the route for the tc002 only, and awtrix-linux reports the flag.
_STATE: Final = Requirement("the MQTT TLS state", flags=frozenset({"mqttTls"}))
_SET_CA: Final = Requirement("uploading the broker CA", flags=frozenset({"mqttTls"}))
_DELETE_CA: Final = Requirement("deleting the broker CA", flags=frozenset({"mqttTls"}))
# What the clock takes as the certificate, in bytes of UTF-8. Seen on
# awtrix-linux: 65536 bytes were taken, 65537 were refused with 422.
_CERTIFICATE_MAX_BYTES: Final = 65536
# The body is the certificate as JSON, with the key. A control character takes
# six bytes there (``\u0001``), a newline, a quote and a backslash two, so the
# worst case for a text of the longest size is six bytes for each of its bytes,
# and the key and the braces take less than 64. A text that passes the checks
# below makes no larger body, so the limit is a guard that holds the transport to
# what the checks allow.
_CA_BODY_LIMIT: Final = 6 * _CERTIFICATE_MAX_BYTES + 64
# The text of a private key in any case: awtrix-linux took and stored one in
# lower case beside a certificate as well.
_PRIVATE_KEY: Final = re.compile("private key", re.IGNORECASE)
# A lone surrogate, which has no UTF-8 form and cannot be sent.
_SURROGATE: Final = re.compile("[\ud800-\udfff]")
# One block of a certificate. Seen on awtrix-linux, the text was refused when a
# marker did not start a line, when text followed the END marker on its line,
# when the labels of the two markers differed, when the body held no base64 or
# a character that is none, and when a marker was not followed by a line end;
# white space after a marker and inside the body, CRLF and the labels
# CERTIFICATE and X509 CERTIFICATE were taken, and TRUSTED CERTIFICATE was not.
# The pattern asks for no more than that: the two markers stand at the start of
# a line, with the same label, around base64 and white space with at least one
# character of base64. Whether the base64 is a certificate is left to the clock.
_CERTIFICATE_BLOCK: Final = re.compile(
    r"^-----BEGIN (?P<label>(?:X509 )?CERTIFICATE)-----[ \t]*\r?\n"
    r"(?:[ \t\r\n]*[A-Za-z0-9+/=])+[ \t\r\n]*"
    r"^-----END (?P=label)-----[ \t]*\r?$",
    re.MULTILINE,
)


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


def _check_certificate(pem: object) -> str:
    """Return ``pem`` if it can hold a certificate and no private key.

    ``ValueError`` is raised otherwise, from nothing, with a message that names
    the argument and the type or a fixed reason and never shows the content.
    """
    if not isinstance(pem, str):
        raise ValueError(  # noqa: TRY004
            f"pem must be a str, not {type(pem).__name__}"
        )
    if _SURROGATE.search(pem):
        raise ValueError("pem must not hold a lone surrogate, which has no UTF-8 form")
    if not pem.strip():
        raise ValueError("pem must not be empty: the clock refuses it")
    if len(pem.encode()) > _CERTIFICATE_MAX_BYTES:
        raise ValueError(
            f"pem must have at most {_CERTIFICATE_MAX_BYTES} bytes in UTF-8"
        )
    # The clock stored a private key that stood beside a certificate, so none is
    # sent, whatever its kind.
    if _PRIVATE_KEY.search(pem):
        raise ValueError("pem must not hold a private key")
    if _CERTIFICATE_BLOCK.search(pem) is None:
        raise ValueError("pem must hold at least one certificate in PEM form")
    return pem


def set_mqtt_tls_ca(pem: str) -> Operation[MqttTlsState]:
    """Make the certificates of ``pem`` the only authorities for the MQTT broker.

    The request is a ``PUT`` whose body is exactly ``{"certificate": pem}``, as
    JSON, and ``pem`` is sent as it is, without trimming or changing its line
    ends. The answer is read as a ``MqttTlsState``. By the upstream description
    the upload replaces the public authorities and a fingerprint that was pinned
    from the next connection attempt on, without a restart, and the request can
    be repeated. The clock never returns the PEM, so the earlier one cannot be
    read back.

    ``ValueError`` is raised before anything is sent, with a message that never
    shows the content, for a ``pem`` that is no ``str``, holds a lone surrogate,
    is empty or only white space, has more than 65536 bytes in UTF-8, holds a
    private key (the text ``PRIVATE KEY`` in any case) or holds no certificate block. A
    block is a line ``-----BEGIN CERTIFICATE-----`` (or ``X509 CERTIFICATE``),
    lines after it that hold base64 and white space only, with at least one
    character of base64, and a line ``-----END CERTIFICATE-----`` with the same
    label, both markers at the start of their line. That is all that is checked,
    so a block whose content is no certificate is left to the clock, which
    answers 422 for it. No text that passes these checks makes a body of more
    than 393280 bytes, the limit of the request. The clock must report the
    capability flag ``mqttTls``, and no platform is named.

    Seen on awtrix-linux: the labels ``CERTIFICATE`` and ``X509 CERTIFICATE``
    were taken and ``TRUSTED CERTIFICATE`` was refused with 422 ``invalid
    certificate``; more than one block, text before and after a block, CRLF
    line ends, a certificate that is no authority, one that was expired and one
    that was not yet valid were taken; a block of one line, a marker that did not
    start its line, markers with different labels, a body without base64 and one
    with a character that is none were refused with 422; and a private key
    beside a certificate was taken and stored, also with its text in lower
    case.
    """
    return Operation(
        method="PUT",
        path=_CA_PATH,
        json_body={"certificate": _check_certificate(pem)},
        parse=model_parser(MqttTlsState),
        requires=_SET_CA,
        body_limit=_CA_BODY_LIMIT,
    )


def delete_mqtt_tls_ca() -> Operation[MqttTlsState]:
    """Delete the uploaded CA, so that the clock trusts the public authorities.

    The request is a ``DELETE`` without a body and without a query, and the
    answer is read as a ``MqttTlsState``. By the upstream description it also
    removes a stored CA that cannot be read (``ca`` is ``"unusable"``), and the
    request can be repeated: without an upload the clock answers with the same
    state. The clock must report the capability flag ``mqttTls``, and no
    platform is named. 507 (``InsufficientStorageError``) says that the clock
    could not save the change.

    Seen on awtrix-linux: ``ca`` was ``"public"`` after the delete of an upload
    and of an unusable file, and after a second delete.
    """
    return Operation(
        method="DELETE",
        path=_CA_PATH,
        parse=model_parser(MqttTlsState),
        requires=_DELETE_CA,
    )
