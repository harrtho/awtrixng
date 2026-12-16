"""Tests for the request that uploads the CA of the MQTT broker."""

import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    InsufficientStorageError,
    InvalidResponseError,
    InvalidValueError,
    MqttTlsState,
    NotFoundError,
    NotPersistedError,
)
from awtrixng._requests.base import read_answer
from awtrixng._requests.mqtt_tls import set_mqtt_tls_ca
from awtrixng._transport import client_config, request_arguments
from tests.pems import CA, OTHER_CA

_MARK = "MARKER-8842-vt"
_PATH = "/api/v1/mqtt/tls/ca"
_LIMIT = 6 * 65536 + 64
_ONE_BLOCK = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"


def _config() -> Any:
    return client_config(
        "clock.invalid",
        port=None,
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=False,
    )


def _error(code: str, message: str = "reason", field: str | None = None) -> bytes:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return json.dumps({"error": error}).encode()


def _padded(size: int) -> str:
    """Return a certificate of exactly ``size`` bytes, padded by new lines."""
    return CA + "\n" * (size - len(CA.encode()))


def _body_size(pem: str) -> int:
    content = request_arguments(_config(), set_mqtt_tls_ca(pem))["content"]
    assert content is not None
    return len(content)


def test_the_upload_is_a_put_with_exactly_the_certificate_as_json() -> None:
    operation = set_mqtt_tls_ca(CA)

    assert operation.method == "PUT"
    assert operation.path == _PATH
    assert operation.json_body == {"certificate": CA}
    assert dict(operation.query) == {}
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "PUT"
    assert arguments["params"] is None
    assert arguments["headers"] == {"Content-Type": "application/json"}
    assert (
        arguments["content"]
        == json.dumps(
            {"certificate": CA}, separators=(",", ":"), ensure_ascii=False
        ).encode()
    )


def test_the_upload_needs_the_flag_mqtt_tls_and_no_platform() -> None:
    requirement = set_mqtt_tls_ca(CA).requires

    assert requirement is not None
    assert requirement.feature == "uploading the broker CA"
    assert requirement.flags == {"mqttTls"}
    assert requirement.platforms == frozenset()


def test_the_body_limit_is_a_number_of_bytes() -> None:
    assert set_mqtt_tls_ca(CA).body_limit == _LIMIT


@pytest.mark.parametrize(
    "pem",
    [
        CA,
        CA + OTHER_CA,
        CA.replace("\n", "\r\n"),
        "# a comment\nsubject=x\n" + CA,
        CA + "\ntrailing text\n",
        CA.rstrip("\n"),
        "\n\n" + CA,
        CA.replace("BEGIN CERTIFICATE", "BEGIN X509 CERTIFICATE").replace(
            "END CERTIFICATE", "END X509 CERTIFICATE"
        ),
        "äöü\n" + CA,
        CA + "\x00",
        "\t\n" + CA + "  \n",
    ],
    ids=[
        "one",
        "bundle",
        "crlf",
        "text-before",
        "text-after",
        "no-final-newline",
        "blank-lines",
        "x509-label",
        "unicode-before",
        "nul-after",
        "white-space",
    ],
)
def test_the_text_is_sent_unchanged(pem: str) -> None:
    arguments = request_arguments(_config(), set_mqtt_tls_ca(pem))

    assert arguments["content"] is not None
    assert json.loads(arguments["content"]) == {"certificate": pem}
    assert set_mqtt_tls_ca(pem).json_body == {"certificate": pem}


def test_the_text_is_sent_as_utf8_and_not_as_escapes_of_unicode() -> None:
    content = request_arguments(_config(), set_mqtt_tls_ca("äöü\n" + CA))["content"]

    assert content is not None
    assert "äöü".encode() in content
    assert b"\\u00" not in content


@pytest.mark.parametrize(
    "pem",
    [
        pytest.param(None, id="none"),
        pytest.param(b"-----BEGIN CERTIFICATE-----", id="bytes"),
        pytest.param(5, id="int"),
        pytest.param(True, id="bool"),
        pytest.param(["x"], id="list"),
        pytest.param({"certificate": CA}, id="dict"),
        pytest.param(bytearray(CA.encode()), id="bytearray"),
    ],
)
def test_a_pem_that_is_no_text_is_refused_with_the_name_of_its_type(pem: Any) -> None:
    with pytest.raises(ValueError, match="pem must be a str") as caught:
        set_mqtt_tls_ca(pem)

    assert type(pem).__name__ in str(caught.value)
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("pem", ["\ud800", CA + "\udfff", "\ud83d" + CA])
def test_a_lone_surrogate_is_refused_and_never_a_unicode_error(pem: str) -> None:
    with pytest.raises(ValueError, match="lone surrogate") as caught:
        set_mqtt_tls_ca(pem)

    assert not isinstance(caught.value, UnicodeEncodeError)
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("pem", ["", " ", "\n", "  \r\n\t \n", "\u00a0", "\u2003\n"])
def test_an_empty_text_or_white_space_is_refused(pem: str) -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        set_mqtt_tls_ca(pem)


def test_65536_bytes_are_sent() -> None:
    pem = _padded(65536)

    assert len(pem.encode()) == 65536
    assert set_mqtt_tls_ca(pem).json_body == {"certificate": pem}
    assert _body_size(pem) <= _LIMIT


def test_65537_bytes_are_refused_with_the_limit_in_the_message() -> None:
    with pytest.raises(ValueError, match="at most 65536 bytes") as caught:
        set_mqtt_tls_ca(_padded(65537))

    assert caught.value.__cause__ is None


def test_the_bytes_are_counted_and_not_the_characters() -> None:
    # 65536 characters, of which one is of two bytes.
    pem = CA + "ä" + "\n" * (65536 - len(CA) - 1)

    assert len(pem) == 65536
    with pytest.raises(ValueError, match="at most 65536 bytes"):
        set_mqtt_tls_ca(pem)
    shorter = pem[:-1]
    assert len(shorter.encode()) == 65536
    assert set_mqtt_tls_ca(shorter).json_body == {"certificate": shorter}


@pytest.mark.parametrize(
    "pem",
    [
        "-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n",
        "-----BEGIN RSA PRIVATE KEY-----\nAAAA\n-----END RSA PRIVATE KEY-----\n",
        "-----BEGIN EC PRIVATE KEY-----\nAAAA\n-----END EC PRIVATE KEY-----\n",
        "-----BEGIN ENCRYPTED PRIVATE KEY-----\nAAAA\n",
        "-----BEGIN OPENSSH PRIVATE KEY-----\nAAAA\n",
        CA + "-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n",
        "-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n" + CA,
        "# PRIVATE KEY\n" + CA,
        CA + OTHER_CA + "PRIVATE KEY",
        CA + "-----BEGIN private key-----\nAAAA\n-----END private key-----\n",
        "-----BEGIN private key-----\nAAAA\n-----END private key-----\n" + CA,
        CA + "-----BEGIN Private Key-----\nAAAA\n-----END Private Key-----\n",
        CA + "-----BEGIN rsa private key-----\nAAAA\n",
        CA + "pRiVaTe kEy",
    ],
)
def test_any_private_key_is_refused_also_beside_a_certificate_in_any_case(
    pem: str,
) -> None:
    with pytest.raises(ValueError, match="must not hold a private key") as caught:
        set_mqtt_tls_ca(pem)

    assert str(caught.value) == "pem must not hold a private key"
    assert caught.value.__cause__ is None


@pytest.mark.parametrize(
    "pem",
    [
        "hello",
        "-----BEGIN CERTIFICATE-----",
        "-----BEGIN CERTIFICATE-----\n",
        "-----BEGIN CERTIFICATE-----\n-----END CERTIFICATE-----\n",
        "-----BEGIN CERTIFICATE-----\nAAAA",
        "AAAA\n-----END CERTIFICATE-----\n",
        CA.replace("\n", ""),
        CA.replace("\n", " "),
        CA.replace("CERTIFICATE", "TRUSTED CERTIFICATE"),
        CA.replace("CERTIFICATE", "CERTIFICATE REQUEST"),
        CA.replace("CERTIFICATE", "PUBLIC KEY"),
        CA.replace("CERTIFICATE", "certificate"),
        CA.replace("-----BEGIN", "----BEGIN"),
        CA.replace("MII", "MI!"),
        CA.replace("-----END CERTIFICATE-----", ""),
        "-----BEGIN CERTIFICATE----- AAAA -----END CERTIFICATE-----",
        # Structure that awtrix-linux refused with 422.
        "x" + CA,
        " " + CA,
        CA.replace("-----END", "x-----END"),
        CA.replace("-----END", " -----END"),
        CA.strip() + "x\n",
        CA.replace("-----END CERTIFICATE", "-----END X509 CERTIFICATE"),
        CA.replace("-----BEGIN CERTIFICATE", "-----BEGIN X509 CERTIFICATE"),
        "-----BEGIN CERTIFICATE-----\n\n\n-----END CERTIFICATE-----\n",
        "-----BEGIN CERTIFICATE-----\n\n-----END CERTIFICATE-----\n",
        "-----BEGIN CERTIFICATE-----\n \t\r\n-----END CERTIFICATE-----\n",
        CA.replace("CERTIFICATE-----\nMII", "CERTIFICATE-----MII"),
        CA.replace("\n-----END", "-----END"),
        CA.replace("MIIBfTCC", "MIIBf!CC"),
        CA.replace("MIIBfTCC", "MIIBf-CC"),
        CA.replace("\n", "\r"),
    ],
)
def test_a_text_without_a_block_of_a_certificate_is_refused(pem: str) -> None:
    with pytest.raises(ValueError, match="at least one certificate") as caught:
        set_mqtt_tls_ca(pem)

    assert caught.value.__cause__ is None


def test_a_block_that_is_no_certificate_is_left_to_the_clock() -> None:
    assert set_mqtt_tls_ca(_ONE_BLOCK).json_body == {"certificate": _ONE_BLOCK}


@pytest.mark.parametrize(
    "pem",
    [
        CA.strip(),
        CA.replace("\n", "\r\n"),
        CA.replace("-----BEGIN CERTIFICATE", "-----BEGIN X509 CERTIFICATE").replace(
            "-----END CERTIFICATE", "-----END X509 CERTIFICATE"
        ),
        CA.replace("CERTIFICATE-----\nMII", "CERTIFICATE----- \nMII"),
        CA.replace("-----END CERTIFICATE-----", "-----END CERTIFICATE-----\t"),
        CA.strip() + " ",
        CA.replace("\nGzEZ", "\n GzEZ"),
        CA.replace("MIIBfTCC", "MIIBf TCC"),
        CA.replace("CERTIFICATE-----\nMII", "CERTIFICATE-----\n\nMII"),
        "# a comment\n" + CA + "text after\n" + OTHER_CA,
        # A first block that has no valid marker does not count as a block, and
        # awtrix-linux took such a bundle.
        "x" + CA + OTHER_CA,
        CA.replace("-----END CERTIFICATE", "-----END X509 CERTIFICATE") + OTHER_CA,
        "-----BEGIN CERTIFICATE-----\n\n-----END CERTIFICATE-----\n" + OTHER_CA,
        CA + "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n",
    ],
)
def test_a_text_that_awtrix_linux_took_is_not_refused_by_its_structure(
    pem: str,
) -> None:
    assert set_mqtt_tls_ca(pem).json_body == {"certificate": pem}


_BAD = [
    (None, "pem must be a str"),
    (5, "pem must be a str"),
    ("", "must not be empty"),
    (f"{_MARK}\ud800", "lone surrogate"),
    (f"# {_MARK}\n-----BEGIN PRIVATE KEY-----\nAAAA\n", "private key"),
    (f"{_MARK} " + CA.replace("\n", ""), "at least one certificate"),
    (f"{_MARK}\n" * 7000, "at most 65536 bytes"),
    (f"{_MARK}", "at least one certificate"),
    (f"-----BEGIN CERTIFICATE-----\n{_MARK}!\n-----END CERTIFICATE-----", "at least"),
]


@pytest.mark.parametrize(("pem", "reason"), _BAD)
def test_no_refusal_shows_the_text_or_keeps_its_cause(pem: Any, reason: str) -> None:
    with pytest.raises(ValueError, match=reason) as caught:
        set_mqtt_tls_ca(pem)

    error = caught.value
    assert _MARK not in str(error)
    assert _MARK not in repr(error)
    assert "BEGIN" not in str(error)
    assert error.__cause__ is None
    assert error.__context__ is None
    assert error.__traceback__ is not None
    assert _MARK not in "".join(map(str, error.args))


def test_the_representation_of_the_request_shows_no_text() -> None:
    operation = set_mqtt_tls_ca(f"# {_MARK}\n" + CA)

    assert _MARK not in repr(operation)
    assert "BEGIN" not in repr(operation)
    assert "MII" not in repr(operation)


def test_the_largest_body_that_the_checks_allow_is_within_the_limit() -> None:
    # A control character takes six bytes in JSON, as ``\u0001``, the most that
    # a byte of the text can take. The shortest block leaves the most of them.
    block = "-----BEGIN CERTIFICATE-----\nA\n-----END CERTIFICATE-----\n"
    pem = block + "\x01" * (65536 - len(block))
    assert len(pem.encode()) == 65536

    assert set_mqtt_tls_ca(pem).json_body == {"certificate": pem}
    assert 6 * 65000 < _body_size(pem) <= _LIMIT


@pytest.mark.parametrize("pem", [CA, _padded(65536)])
def test_the_answer_is_a_mqtt_tls_state(pem: str) -> None:
    body = json.dumps({"ca": "uploaded", "pending": None}).encode()

    state = read_answer(set_mqtt_tls_ca(pem), 200, {}, body)

    assert isinstance(state, MqttTlsState)
    assert (state.ca, state.pending) == ("uploaded", None)


@pytest.mark.parametrize(
    "content",
    [b"", b"null", b"{}", b'{"ca": "uploaded"}', b"not json", b'{"ok": true}'],
)
def test_an_answer_that_is_no_state_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(set_mqtt_tls_ca(CA), 200, {}, content)

    assert _PATH in str(caught.value)
    assert "BEGIN" not in str(caught.value)


@pytest.mark.parametrize(
    ("status", "code", "message", "field", "error"),
    [
        (401, "unauthorized", "authentication required", None, AuthenticationError),
        (404, "notFound", "unknown route", None, NotFoundError),
        (415, "unsupportedMediaType", "expected application/json", None, ApiError),
        (400, "invalidJson", "invalid JSON", None, ApiError),
        (
            422,
            "validationFailed",
            "invalid certificate",
            "certificate",
            InvalidValueError,
        ),
        (
            422,
            "validationFailed",
            "expected a PEM string",
            "certificate",
            InvalidValueError,
        ),
        (
            422,
            "validationFailed",
            "at most 65536 bytes",
            "certificate",
            InvalidValueError,
        ),
        (507, "insufficientStorage", "not saved", None, InsufficientStorageError),
        (500, "internal", "failed", None, ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, message: str, field: str | None, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(set_mqtt_tls_ca(CA), status, {}, _error(code, message, field))

    assert caught.value.status == status
    assert caught.value.code == code
    assert message in str(caught.value)


def test_a_507_is_an_insufficient_storage_error_and_no_not_persisted_error() -> None:
    with pytest.raises(InsufficientStorageError) as caught:
        read_answer(
            set_mqtt_tls_ca(CA), 507, {}, _error("insufficientStorage", "not saved")
        )

    assert not isinstance(caught.value, NotPersistedError)


def test_a_422_names_the_field_certificate() -> None:
    with pytest.raises(InvalidValueError) as caught:
        read_answer(
            set_mqtt_tls_ca(CA),
            422,
            {},
            _error("validationFailed", "invalid certificate", "certificate"),
        )

    assert caught.value.field == "certificate"


def test_the_body_of_the_request_is_no_part_of_an_error_that_is_raised() -> None:
    pem = f"# {_MARK}\n" + CA
    with pytest.raises(InvalidValueError) as caught:
        read_answer(
            set_mqtt_tls_ca(pem),
            422,
            {},
            _error("validationFailed", "invalid certificate", "certificate"),
        )

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
