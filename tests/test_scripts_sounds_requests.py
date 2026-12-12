"""Tests for the requests that list, store and delete the sounds of a script."""

import json
from collections.abc import Callable
from typing import Any

import pytest

from awtrixng import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ForbiddenError,
    InsufficientStorageError,
    InvalidResponseError,
    NotFoundError,
    PayloadTooLargeError,
    ScriptSoundList,
    UnavailableError,
)
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.scripts import (
    delete_script_sound,
    delete_script_sounds,
    list_script_sounds,
    upload_script_sound,
)
from awtrixng._transport import client_config, request_arguments
from awtrixng.models.base import UNSET

_SECRET = "SECRET VALUE 7731"
_RESERVED = ["active", "next", "previous", "order"]
_DATA = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 4
_BAD_NAMES: list[Any] = [
    "",
    ".",
    "..",
    "a/b",
    "a b",
    "a.b",
    "ä",
    "a" * 33,
    "a\n",
    "a\ud800",
    None,
    1,
    b"a",
]
_BAD_SOUNDS: list[Any] = [
    "",
    "a" * 33,
    "a b",
    "a/b",
    "a%2Fb",
    ".",
    "..",
    "a.b",
    "ä",
    "a\n",
    "a\x00",
    "a?x=1",
    "ding.mp3",
    "DING.MP3",
    ".mp3",
    None,
    1,
    b"a",
]
_ANSWER = (
    b'{"files":[{"name":"boost.mp3","size":834,"sha256":"' + b"a" * 64 + b'"}],'
    b'"usedBytes":950,"totalBytes":8388608}'
)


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


def _every_refusal(
    builds: tuple[Callable[[], object], ...], match: str
) -> list[ValueError]:
    """Call every build, expect a plain ``ValueError`` of each and return them."""
    raised: list[ValueError] = []
    for build in builds:
        with pytest.raises(ValueError, match=match) as caught:
            build()
        assert type(caught.value) is ValueError
        raised.append(caught.value)
    return raised


def _error(code: str, message: str = "reason", field: str | None = None) -> bytes:
    error = {"code": code, "message": message}
    if field is not None:
        error["field"] = field
    return json.dumps({"error": error}).encode()


# Listing the sounds.


def test_the_list_is_a_get_without_a_body() -> None:
    operation = list_script_sounds("clock")

    assert operation.method == "GET"
    assert operation.path == "/api/v1/apps/script/clock/sounds"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.requires is None
    assert operation.body_limit is BodyLimit.PLATFORM
    arguments = request_arguments(_config(), operation)
    assert arguments["method"] == "GET"
    assert arguments["content"] is None
    assert arguments["params"] is None


def test_the_answer_is_a_list_of_sounds_with_their_hashes() -> None:
    sounds = read_answer(list_script_sounds("clock"), 200, {}, _ANSWER)

    assert isinstance(sounds, ScriptSoundList)
    assert [(s.name, s.size, s.sha256) for s in sounds.files] == [
        ("boost.mp3", 834, "a" * 64)
    ]
    assert (sounds.used_bytes, sounds.total_bytes) == (950, 8388608)


def test_a_script_without_sounds_is_an_empty_list() -> None:
    answer = b'{"files":[],"usedBytes":116,"totalBytes":8388608}'

    assert read_answer(list_script_sounds("clock"), 200, {}, answer).files == []


@pytest.mark.parametrize(
    "content", [b"", b"[]", b"null", b"7", b'"x"', b"x", b'{"files":', b"{}", b"\xff"]
)
def test_an_answer_that_holds_no_list_of_files_is_invalid(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(list_script_sounds("clock"), 200, {}, content)


# Storing a sound.


def test_an_upload_is_one_multipart_file_in_the_field_file() -> None:
    operation = upload_script_sound("clock", _DATA, "boost-2_x")

    assert operation.method == "POST"
    assert operation.path == "/api/v1/apps/script/clock/sounds"
    assert operation.json_body is UNSET
    assert operation.content is None
    assert [
        (part.field_name, part.filename, part.content, part.content_type)
        for part in operation.files
    ] == [("file", "boost-2_x.mp3", _DATA, "audio/mpeg")]
    assert operation.requires is None


def test_the_multipart_body_has_exactly_these_bytes() -> None:
    arguments = request_arguments(
        _config(), upload_script_sound("clock", _DATA, "boost")
    )

    content_type = arguments["headers"]["Content-Type"]
    assert content_type.startswith("multipart/form-data; boundary=")
    boundary = content_type.partition("boundary=")[2]
    assert arguments["method"] == "POST"
    assert arguments["content"] == (
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="boost.mp3"\r\n'
            "Content-Type: audio/mpeg\r\n\r\n"
        ).encode()
        + _DATA
        + f"\r\n--{boundary}--\r\n".encode()
    )


def test_an_upload_has_no_local_limit_and_the_timeout_of_uploads() -> None:
    operation = upload_script_sound("clock", b"ID3", "boost")

    assert operation.body_limit is BodyLimit.NONE
    assert request_arguments(_config(), operation)["timeout"] == 120.0


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
def test_bytes_like_data_is_copied_to_bytes(kind: Any) -> None:
    operation = upload_script_sound("clock", kind(_DATA), "boost")

    assert type(operation.files[0].content) is bytes
    assert operation.files[0].content == _DATA


def test_data_that_is_changed_afterwards_is_not_sent() -> None:
    data = bytearray(_DATA)
    operation = upload_script_sound("clock", data, "boost")
    data[:3] = b"XXX"

    assert operation.files[0].content == _DATA


@pytest.mark.parametrize("data", [None, "ID3", 5, ["a"], {"a": 1}])
def test_data_that_is_no_bytes_is_refused(data: Any) -> None:
    with pytest.raises(ValueError, match="data must be bytes"):
        upload_script_sound("clock", data, "boost")


def test_an_empty_upload_is_built_and_left_to_the_clock() -> None:
    operation = upload_script_sound("clock", b"", "boost")

    assert operation.files[0].content == b""


# Deleting sounds.


def test_a_delete_of_one_sound_names_it_without_the_ending() -> None:
    operation = delete_script_sound("clock", "a" * 32)

    assert operation.method == "DELETE"
    assert operation.path == "/api/v1/apps/script/clock/sounds/" + "a" * 32
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert request_arguments(_config(), operation)["content"] is None


def test_a_delete_of_all_sounds_is_a_delete_of_the_folder() -> None:
    operation = delete_script_sounds("clock")

    assert operation.method == "DELETE"
    assert operation.path == "/api/v1/apps/script/clock/sounds"
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.body_limit is BodyLimit.PLATFORM


@pytest.mark.parametrize("name", ["a", "a" * 32, "Ab-09_x", "-", "_"])
def test_a_name_that_matches_is_in_the_path(name: str) -> None:
    assert list_script_sounds(name).path == f"/api/v1/apps/script/{name}/sounds"
    assert delete_script_sounds(name).path == f"/api/v1/apps/script/{name}/sounds"
    assert delete_script_sound("clock", name).path.endswith(f"/sounds/{name}")
    assert upload_script_sound("clock", _DATA, name).files[0].filename == f"{name}.mp3"


@pytest.mark.parametrize("name", _RESERVED)
def test_a_reserved_name_of_a_script_is_refused_by_all_four(name: str) -> None:
    _every_refusal(
        (
            lambda: list_script_sounds(name),
            lambda: upload_script_sound(name, _DATA, "boost"),
            lambda: delete_script_sound(name, "boost"),
            lambda: delete_script_sounds(name),
        ),
        "reserved",
    )


# What is refused before anything is sent.


@pytest.mark.parametrize("name", _BAD_NAMES)
def test_a_name_of_a_script_that_is_refused_is_refused_by_all_four(name: Any) -> None:
    _every_refusal(
        (
            lambda: list_script_sounds(name),
            lambda: upload_script_sound(name, _DATA, "boost"),
            lambda: delete_script_sound(name, "boost"),
            lambda: delete_script_sounds(name),
        ),
        "name",
    )


@pytest.mark.parametrize("sound", _BAD_SOUNDS)
def test_a_sound_that_is_refused_is_refused_by_the_upload_and_the_delete(
    sound: Any,
) -> None:
    _every_refusal(
        (
            lambda: upload_script_sound("clock", _DATA, sound),
            lambda: delete_script_sound("clock", sound),
        ),
        "sound",
    )


@pytest.mark.parametrize("sound", ["a b", "boost.mp3", "a" * 33, 5, None])
def test_the_refusal_of_a_sound_speaks_of_a_sound_and_not_of_a_name(
    sound: Any,
) -> None:
    for error in _every_refusal(
        (
            lambda: upload_script_sound("clock", _DATA, sound),
            lambda: delete_script_sound("clock", sound),
        ),
        "sound",
    ):
        assert "a name" not in str(error)
        assert "name must" not in str(error)


def test_the_refusal_of_a_script_still_speaks_of_a_name() -> None:
    (error,) = _every_refusal((lambda: delete_script_sound("a b", "boost"),), "name")

    assert "sound" not in str(error)


def test_the_ending_of_a_sound_is_named_as_the_reason() -> None:
    with pytest.raises(ValueError, match=r"no \.mp3 ending"):
        upload_script_sound("clock", _DATA, "boost.mp3")
    with pytest.raises(ValueError, match=r"no \.mp3 ending"):
        delete_script_sound("clock", "BOOST.MP3")


@pytest.mark.parametrize("secret", [_SECRET, "../" + _SECRET, _SECRET + ".mp3"])
def test_no_refusal_holds_a_name_or_the_data(secret: str) -> None:
    data = _SECRET.encode()
    raised = _every_refusal(
        (
            lambda: list_script_sounds(secret),
            lambda: upload_script_sound(secret, data, "boost"),
            lambda: upload_script_sound("clock", data, secret),
            lambda: delete_script_sound(secret, "boost"),
            lambda: delete_script_sound("clock", secret),
            lambda: delete_script_sounds(secret),
        ),
        ".",
    )
    for error in raised:
        assert "SECRET" not in str(error)
        assert "7731" not in str(error)


def test_data_that_is_a_text_is_refused_without_holding_it() -> None:
    with pytest.raises(ValueError, match="data must be bytes") as caught:
        upload_script_sound("clock", _SECRET, "boost")  # type: ignore[arg-type]

    assert "7731" not in str(caught.value)


def test_the_name_of_the_script_is_checked_before_the_sound_and_the_data() -> None:
    with pytest.raises(ValueError, match="a name must match") as first:
        upload_script_sound("a b", None, "c d")  # type: ignore[arg-type]
    assert "data" not in str(first.value)

    with pytest.raises(ValueError, match="a sound must match"):
        upload_script_sound("clock", None, "c d")  # type: ignore[arg-type]


# What the clock answers.


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalidName", BadRequestError),
        (400, "badRequest", BadRequestError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", ForbiddenError),
        (404, "notFound", NotFoundError),
        (413, "payloadTooLarge", PayloadTooLargeError),
        (415, "unsupportedMediaType", ApiError),
        (507, "insufficientStorage", InsufficientStorageError),
        (503, "unavailable", UnavailableError),
    ],
)
@pytest.mark.parametrize(
    "operation",
    [
        list_script_sounds("clock"),
        upload_script_sound("clock", _DATA, "boost"),
        delete_script_sound("clock", "boost"),
        delete_script_sounds("clock"),
    ],
    ids=["list", "upload", "delete", "delete_all"],
)
def test_an_error_answer_raises_its_exception(
    operation: Any, status: int, code: str, expected: type[ApiError]
) -> None:
    with pytest.raises(expected) as raised:
        read_answer(operation, status, {}, _error(code))

    assert type(raised.value) is expected
    assert raised.value.status == status
    assert raised.value.code == code


def test_a_sound_that_is_no_mp3_raises_an_error_of_the_status_415() -> None:
    with pytest.raises(ApiError) as raised:
        read_answer(
            upload_script_sound("clock", b"text", "boost"),
            415,
            {},
            _error("unsupportedMediaType", "expected MP3"),
        )

    assert type(raised.value) is ApiError
    assert raised.value.status == 415
    assert raised.value.message == "expected MP3"


def test_a_missing_sound_and_a_missing_script_are_both_not_found() -> None:
    for message in ("no such MP3", "no such script"):
        with pytest.raises(NotFoundError) as raised:
            read_answer(
                delete_script_sound("clock", "boost"),
                404,
                {},
                _error("notFound", message),
            )
        assert raised.value.message == message


@pytest.mark.parametrize(
    "operation",
    [
        upload_script_sound("clock", _DATA, "boost"),
        delete_script_sound("clock", "boost"),
        delete_script_sounds("clock"),
    ],
    ids=["upload", "delete", "delete_all"],
)
def test_an_answer_that_is_not_ok_is_invalid(operation: Any) -> None:
    for content in (b"", b"[]", b'{"ok":false}', b"{}", b"x"):
        with pytest.raises(InvalidResponseError):
            read_answer(operation, 200, {}, content)
    assert read_answer(operation, 200, {}, b'{"ok":true}') is None
