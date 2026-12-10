"""Tests of the encoding of a multipart request body."""

from collections.abc import Iterator

import pytest

from awtrixng._multipart import encode_multipart
from awtrixng._requests.base import FilePart


def _boundaries(*names: str) -> Iterator[str]:
    yield from names


def test_one_file_is_framed_with_crlf() -> None:
    part = FilePart("file", "ding.mp3", b"\xff\xfbdata", "audio/mpeg")

    body, content_type = encode_multipart([part], lambda: "BOUND")

    assert content_type == "multipart/form-data; boundary=BOUND"
    assert body == (
        b"--BOUND\r\n"
        b'Content-Disposition: form-data; name="file"; filename="ding.mp3"\r\n'
        b"Content-Type: audio/mpeg\r\n"
        b"\r\n"
        b"\xff\xfbdata\r\n"
        b"--BOUND--\r\n"
    )


def test_several_files_follow_each_other() -> None:
    parts = [FilePart("a", "one.bin", b"1"), FilePart("b", "two.bin", b"22")]

    body, _ = encode_multipart(parts, lambda: "B")

    assert body == (
        b"--B\r\n"
        b'Content-Disposition: form-data; name="a"; filename="one.bin"\r\n'
        b"Content-Type: application/octet-stream\r\n\r\n"
        b"1\r\n"
        b"--B\r\n"
        b'Content-Disposition: form-data; name="b"; filename="two.bin"\r\n'
        b"Content-Type: application/octet-stream\r\n\r\n"
        b"22\r\n"
        b"--B--\r\n"
    )


def test_content_with_line_breaks_and_dashes_is_kept_as_it_is() -> None:
    data = b"\r\n--B\r\n--\r\n\x00"

    body, _ = encode_multipart([FilePart("f", "x", data)], lambda: "other")

    assert data in body


def test_a_name_with_letters_beyond_ascii_is_written_as_utf_8() -> None:
    body, _ = encode_multipart([FilePart("f", "ä.mp3", b"")], lambda: "B")

    assert 'filename="ä.mp3"'.encode() in body


def test_a_boundary_inside_the_content_is_replaced() -> None:
    names = _boundaries("first", "second")
    part = FilePart("f", "x", b"abc first def")

    body, content_type = encode_multipart([part], lambda: next(names))

    assert content_type.endswith("boundary=second")
    assert b"--second--\r\n" in body
    assert b"--first" not in body


def test_a_boundary_inside_any_file_is_replaced() -> None:
    names = _boundaries("first", "second")
    parts = [FilePart("a", "x", b"1"), FilePart("b", "y", b"first")]

    _, content_type = encode_multipart(parts, lambda: next(names))

    assert content_type.endswith("boundary=second")


def test_no_free_boundary_is_an_error() -> None:
    part = FilePart("f", "x", b"same")

    with pytest.raises(ValueError, match="no boundary was found"):
        encode_multipart([part], lambda: "same")


def test_the_random_boundary_is_new_for_every_body() -> None:
    part = FilePart("f", "x", b"")

    assert encode_multipart([part])[1] != encode_multipart([part])[1]


@pytest.mark.parametrize(
    "text", ["a\r\nb", "a\nb", "a\rb", 'a"b', "a\\b", "a\x00b", "a\x7fb", "", "\ud800"]
)
@pytest.mark.parametrize("attribute", ["field_name", "filename"])
def test_a_name_that_could_break_the_framing_is_refused(
    attribute: str, text: str
) -> None:
    values = {"field_name": "file", "filename": "x.mp3", attribute: text}
    part = FilePart(values["field_name"], values["filename"], b"")

    with pytest.raises(ValueError, match="of a file part cannot be sent") as error:
        encode_multipart([part])

    assert repr(text) not in str(error.value)
    assert error.value.__cause__ is None


@pytest.mark.parametrize("content_type", ["a\r\nb", "é", "", "a\x00"])
def test_a_content_type_that_could_break_the_framing_is_refused(
    content_type: str,
) -> None:
    part = FilePart("file", "x", b"", content_type)

    with pytest.raises(ValueError, match="content type of a file part"):
        encode_multipart([part])


def test_no_parts_are_refused() -> None:
    with pytest.raises(ValueError, match="at least one part"):
        encode_multipart([])


def test_a_content_type_with_a_parameter_is_written_as_it_is() -> None:
    part = FilePart("f", "x", b"", "text/plain; charset=utf-8")

    body, _ = encode_multipart([part], lambda: "B")

    assert b"Content-Type: text/plain; charset=utf-8\r\n\r\n" in body


def test_the_error_for_a_missing_boundary_does_not_hold_the_content() -> None:
    part = FilePart("f", "x", b"same SECRET-CONTENT")

    with pytest.raises(ValueError, match="no boundary") as error:
        encode_multipart([part], lambda: "same")

    assert "SECRET-CONTENT" not in str(error.value)
    assert error.value.__cause__ is None
