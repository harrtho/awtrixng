"""Tests for the requests about the speech voice of the clock."""

import ctypes
import json
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    InsufficientStorageError,
    InvalidResponseError,
    NotFoundError,
    PayloadTooLargeError,
    SpeechVoice,
)
from awtrixng._multipart import encode_multipart
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.limits import LARGE_LIMIT
from awtrixng._requests.requirements import is_met
from awtrixng._requests.speech import (
    delete_speech_voice,
    get_speech_voice,
    upload_speech_voice,
)
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET
from awtrixng.models.capabilities import Capabilities
from tests.answers import ESP32_CAPABILITIES, LINUX_CAPABILITIES, TC002_CAPABILITIES

_MARK = "MARKER-3518-sv"
_PATH = "/api/v1/speech/voice"
_BODY: dict[str, Any] = {
    "name": "example",
    "language": "en",
    "version": "1",
    "bytes": 1000,
    "uploaded": True,
    "maxBytes": 2000000,
}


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


def _answer(body: object) -> bytes:
    return json.dumps(body).encode()


def _error(code: str, message: str = "reason") -> bytes:
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def _capabilities(platform: str) -> Capabilities:
    return Capabilities.model_validate(
        {**TC002_CAPABILITIES, "platform": {"id": platform}}
    )


def test_the_read_is_a_get_without_a_body_and_without_a_query() -> None:
    operation = get_speech_voice()

    assert operation.method == "GET"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "GET"
    assert arguments["content"] is None
    assert arguments["params"] is None
    assert arguments["headers"] == {}


def test_the_read_needs_the_platform_tc002_and_no_flag() -> None:
    requirement = get_speech_voice().requires

    assert requirement is not None
    assert requirement.feature == "a speech voice"
    assert requirement.platforms == {"tc002"}
    assert requirement.flags == frozenset()


def test_the_read_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        get_speech_voice(1)  # type: ignore[call-arg]


@pytest.mark.parametrize("platform", ["esp32", "esp32s3", "linux"])
def test_a_known_platform_other_than_tc002_is_unsupported(platform: str) -> None:
    requirement = get_speech_voice().requires

    assert requirement is not None
    assert not is_met(requirement, _capabilities(platform))


def test_the_platforms_of_the_plain_answers_are_unsupported() -> None:
    requirement = get_speech_voice().requires

    assert requirement is not None
    for answer in (ESP32_CAPABILITIES, LINUX_CAPABILITIES):
        assert not is_met(requirement, Capabilities.model_validate(answer))


@pytest.mark.parametrize("platform", ["tc002", "newplatform"])
def test_the_tc002_and_a_platform_that_is_not_known_pass(platform: str) -> None:
    requirement = get_speech_voice().requires

    assert requirement is not None
    assert is_met(requirement, _capabilities(platform))


def test_the_answer_is_a_speech_voice() -> None:
    voice = read_answer(get_speech_voice(), 200, {}, _answer(_BODY))

    assert isinstance(voice, SpeechVoice)
    assert voice.name == "example"
    assert voice.max_bytes == 2000000
    assert voice.size_bytes == 1000


def test_a_voice_that_is_not_there_is_read() -> None:
    voice = read_answer(
        get_speech_voice(), 200, {}, _answer({"name": None, "maxBytes": 2000000})
    )

    assert voice.name is None
    assert voice.max_bytes == 2000000
    assert voice.uploaded is None


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"null",
        b"[]",
        b'"text"',
        b"5",
        b"{}",
        b"not json",
        b'{"a": ',
        b"<html>" + _MARK.encode() + b"</html>",
        _answer({"name": "x"}),
        _answer({"maxBytes": 5}),
    ],
)
def test_an_answer_that_is_no_voice_is_an_invalid_response(content: bytes) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_speech_voice(), 200, {}, content)

    assert _MARK not in str(caught.value)
    assert _PATH in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "body",
    [
        {**_BODY, "name": [_MARK]},
        {**_BODY, "maxBytes": f"{_MARK}-x"},
        {**_BODY, "uploaded": _MARK},
        {**_BODY, "bytes": {"a": _MARK}},
    ],
)
def test_a_value_of_the_wrong_type_is_an_invalid_response_without_any_value(
    body: object,
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        read_answer(get_speech_voice(), 200, {}, _answer(body))

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
        (418, "teapot", ApiError),
    ],
)
def test_the_errors_of_the_clock_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(get_speech_voice(), status, {}, _error(code))

    assert caught.value.status == status


# The removal.


def test_the_removal_is_a_delete_without_a_body_and_without_a_query() -> None:
    operation = delete_speech_voice()

    assert operation.method == "DELETE"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert dict(operation.headers) == {}
    assert operation.drops_capabilities is False
    assert operation.web_ui_header is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "DELETE"
    assert arguments["content"] is None
    assert arguments["params"] is None
    assert arguments["headers"] == {}


def test_the_removal_needs_the_platform_tc002_and_no_flag() -> None:
    requirement = delete_speech_voice().requires

    assert requirement is not None
    assert requirement.feature == "a speech voice"
    assert requirement.platforms == {"tc002"}
    assert requirement.flags == frozenset()


def test_the_removal_takes_no_argument() -> None:
    with pytest.raises(TypeError):
        delete_speech_voice(1)  # type: ignore[call-arg]


@pytest.mark.parametrize("platform", ["esp32", "esp32s3", "linux"])
def test_a_known_platform_other_than_tc002_cannot_remove(platform: str) -> None:
    requirement = delete_speech_voice().requires

    assert requirement is not None
    assert not is_met(requirement, _capabilities(platform))


def test_the_answer_of_the_removal_is_the_voice_in_use() -> None:
    body = {**_BODY, "uploaded": False, "name": "built-in"}

    voice = read_answer(delete_speech_voice(), 200, {}, _answer(body))

    assert isinstance(voice, SpeechVoice)
    assert voice.name == "built-in"
    assert voice.uploaded is False


def test_an_answer_of_the_removal_that_is_no_voice_is_an_invalid_response() -> None:
    for content in (b"", b"{}", b'{"ok": true}', b"[]", b"<html></html>"):
        with pytest.raises(InvalidResponseError):
            read_answer(delete_speech_voice(), 200, {}, content)


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (500, "internalError", ApiError),
    ],
)
def test_the_errors_of_the_removal_are_mapped_as_for_every_route(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(delete_speech_voice(), status, {}, _error(code))

    assert caught.value.status == status


# The upload.


def test_the_upload_is_a_multipart_post_with_the_file_in_the_field_voice() -> None:
    operation = upload_speech_voice(b"pack")

    assert operation.method == "POST"
    assert operation.path == _PATH
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    (part,) = operation.files
    assert part.field_name == "voice"
    assert part.filename == "voice.atts"
    assert part.content == b"pack"
    assert part.content_type == "application/octet-stream"
    assert operation.web_ui_header is None
    assert operation.drops_capabilities is False


def test_the_upload_counts_the_whole_body_against_two_mib() -> None:
    operation = upload_speech_voice(b"pack")

    assert operation.body_limit == LARGE_LIMIT == 2 * 1024 * 1024


def test_the_body_is_built_for_the_wire_with_its_own_content_type() -> None:
    operation = upload_speech_voice(b"pack")

    arguments = request_arguments(_config(), operation)

    content = arguments["content"]
    assert arguments["method"] == "POST"
    assert content is not None
    assert b'name="voice"; filename="voice.atts"' in content
    assert b"pack" in content
    assert arguments["headers"]["Content-Type"].startswith("multipart/form-data")


def test_a_pack_of_the_limit_of_the_clock_fits_with_its_framing() -> None:
    operation = upload_speech_voice(bytes(2000000))

    assert len(encode_multipart(operation.files)[0]) < LARGE_LIMIT


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
def test_every_kind_of_data_is_sent_as_bytes(kind: Any) -> None:
    (part,) = upload_speech_voice(kind(b"pack")).files

    assert type(part.content) is bytes
    assert part.content == b"pack"


def test_the_upload_needs_the_platform_tc002_and_no_flag() -> None:
    requirement = upload_speech_voice(b"x").requires

    assert requirement is not None
    assert requirement.feature == "a speech voice"
    assert requirement.platforms == {"tc002"}
    assert requirement.flags == frozenset()


@pytest.mark.parametrize("platform", ["esp32", "esp32s3", "linux"])
def test_a_known_platform_other_than_tc002_cannot_upload(platform: str) -> None:
    requirement = upload_speech_voice(b"x").requires

    assert requirement is not None
    assert not is_met(requirement, _capabilities(platform))


@pytest.mark.parametrize("data", [None, "text", 5, ["a"], {"a": 1}, 1.5])
def test_data_that_is_no_bytes_is_refused_without_showing_it(data: Any) -> None:
    with pytest.raises(ValueError, match="data must be bytes") as caught:
        upload_speech_voice(data)

    assert "text" not in str(caught.value).replace("data must be bytes", "")


@pytest.mark.parametrize("data", [b"", bytearray(), memoryview(b"")])
def test_empty_data_is_refused(data: Any) -> None:
    with pytest.raises(ValueError, match="a voice pack needs data"):
        upload_speech_voice(data)


def test_a_memoryview_that_is_not_one_dimensional_is_refused() -> None:
    with pytest.raises(ValueError, match="one-dimensional"):
        upload_speech_voice(memoryview(ctypes.c_ubyte(1)))


def test_a_message_never_holds_the_data() -> None:
    with pytest.raises(ValueError) as caught:
        upload_speech_voice([_MARK])  # type: ignore[arg-type]

    assert _MARK not in str(caught.value)


def test_the_representation_of_the_operation_shows_nothing_of_the_pack() -> None:
    assert _MARK not in repr(upload_speech_voice(_MARK.encode()))


def test_the_answer_of_the_upload_is_the_new_voice() -> None:
    voice = read_answer(upload_speech_voice(b"x"), 200, {}, _answer(_BODY))

    assert isinstance(voice, SpeechVoice)
    assert voice.uploaded is True
    assert voice.size_bytes == 1000


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, "validationFailed", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (404, "notFound", NotFoundError),
        (405, "methodNotAllowed", ApiError),
        (413, "payloadTooLarge", PayloadTooLargeError),
        (500, "internalError", ApiError),
        (507, "insufficientStorage", InsufficientStorageError),
    ],
)
def test_the_errors_of_the_upload_are_mapped(
    status: int, code: str, error: type[ApiError]
) -> None:
    with pytest.raises(error) as caught:
        read_answer(upload_speech_voice(b"x"), status, {}, _error(code, "the reason"))

    assert caught.value.status == status
    assert "the reason" in str(caught.value)
