"""Tests for the request that uploads a file."""

from typing import Any

import pytest

from awtrixng._multipart import encode_multipart
from awtrixng._requests.base import BodyLimit, FilePart
from awtrixng._requests.files import upload_file
from awtrixng.models.base import UNSET
from tests.hardware.transport import REFUSED_FEATURES, REVERSIBLE_FEATURES
from tests.routes import ROUTES

_SECRET = "SECRET-VALUE-7731"
_GIF = b"GIF89a\x01\x00\x01\x00"


def test_the_request_is_a_post_with_the_folder_in_the_query() -> None:
    operation = upload_file(_GIF, "/ICONS", "a.gif")

    assert operation.method == "POST"
    assert operation.path == "/api/v1/files"
    assert dict(operation.query) == {"dir": "/ICONS"}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.body_limit is BodyLimit.NONE
    assert operation.requires is None


def test_the_body_is_one_file_in_the_field_file() -> None:
    operation = upload_file(_GIF, "/MELODIES", "tune")

    assert operation.files == (
        FilePart("file", "tune", _GIF, "application/octet-stream"),
    )


def test_the_multipart_body_is_exactly_this_with_a_fixed_boundary() -> None:
    operation = upload_file(_GIF, "/ICONS", "a b.gif")

    body, content_type = encode_multipart(operation.files, lambda: "BOUNDARY")

    assert content_type == "multipart/form-data; boundary=BOUNDARY"
    assert body == (
        b"--BOUNDARY\r\n"
        b'Content-Disposition: form-data; name="file"; filename="a b.gif"\r\n'
        b"Content-Type: application/octet-stream\r\n\r\n"
        + _GIF
        + b"\r\n--BOUNDARY--\r\n"
    )


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
def test_bytes_like_data_is_sent_as_bytes(kind: Any) -> None:
    operation = upload_file(kind(_GIF), "/ICONS", "a.gif")

    (part,) = operation.files
    assert type(part.content) is bytes
    assert part.content == _GIF


def test_the_data_is_copied_so_that_a_later_change_is_not_sent() -> None:
    data = bytearray(_GIF)
    operation = upload_file(data, "/ICONS", "a.gif")
    data[:] = b"changed afterwards"

    assert operation.files[0].content == _GIF


@pytest.mark.parametrize(
    ("folder", "name"),
    [
        ("/ICONS", "a.gif"),
        ("/ICONS", "A B+C%41.GIF"),
        ("/ICONS", "ä\U0001f600"),
        ("/ICONS", "x" * 200),
        ("/MELODIES", "tune"),
        ("/MELODIES", "tune.txt"),
        ("/PALETTES", "warm"),
        ("/MP3", "ding.mp3"),
        ("/MP3", "x" * 32 + ".mp3"),
        ("/MP3", "A-b_9.mp3"),
    ],
)
def test_a_folder_and_name_that_fit_are_sent(folder: str, name: str) -> None:
    operation = upload_file(_GIF, folder, name)

    assert dict(operation.query) == {"dir": folder}
    assert operation.files[0].filename == name


def test_the_data_is_not_checked_and_not_limited() -> None:
    assert upload_file(b"", "/ICONS", "a.gif").files[0].content == b""
    big = upload_file(b"\x00" * (3 * 1024 * 1024), "/ICONS", "a.gif")
    assert len(big.files[0].content) == 3 * 1024 * 1024


@pytest.mark.parametrize(
    "folder",
    [
        "",
        "/",
        "ICONS",
        "/icons",
        "/ICONS/",
        "/ICONS/sub",
        "/SCRIPTS",
        "/ICONS/..",
        "/ICONS\n",
        None,
        1,
        b"/ICONS",
    ],
)
def test_a_folder_that_is_not_an_asset_folder_is_refused(folder: Any) -> None:
    with pytest.raises(ValueError, match=r"a folder"):
        upload_file(_GIF, folder, "a.gif")


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "/a.gif",
        "/ICONS/a.gif",
        "sub/a.gif",
        "../a.gif",
        "a\\b.gif",
        'a".gif',
        "a\x00.gif",
        "a\n.gif",
        "a\ud800.gif",
        None,
        1,
        b"a.gif",
    ],
)
def test_a_name_that_cannot_be_sent_is_refused(name: Any) -> None:
    with pytest.raises(ValueError, match=r"a file name"):
        upload_file(_GIF, "/ICONS", name)


@pytest.mark.parametrize("name", ["ding", "ding.MP3", "d ing.mp3", "x" * 33 + ".mp3"])
def test_a_name_in_the_mp3_folder_follows_the_pattern(name: str) -> None:
    with pytest.raises(ValueError, match=r"/MP3"):
        upload_file(_GIF, "/MP3", name)


@pytest.mark.parametrize("data", [None, "GIF89a", 1, [1], ("a",)])
def test_data_of_another_type_is_refused(data: Any) -> None:
    with pytest.raises(ValueError, match=r"data must be bytes"):
        upload_file(data, "/ICONS", "a.gif")


@pytest.mark.parametrize(
    "arguments",
    [
        (_SECRET.encode(), "/" + _SECRET, "a.gif"),
        (_SECRET.encode(), "/ICONS", _SECRET + "/a"),
        (_SECRET.encode(), "/ICONS", _SECRET + "\\a"),
        (_SECRET.encode(), "/ICONS", _SECRET + '"'),
        (_SECRET.encode(), "/ICONS", _SECRET + "\x00"),
        (_SECRET.encode(), "/ICONS", _SECRET + "\ud800"),
        (_SECRET.encode(), "/MP3", _SECRET),
        (_SECRET, "/ICONS", "a.gif"),
    ],
)
def test_no_message_holds_a_name_a_folder_or_data(arguments: tuple[Any, ...]) -> None:
    with pytest.raises(ValueError, match=r".") as caught:
        upload_file(*arguments)

    assert _SECRET not in str(caught.value)


def test_a_refused_name_is_found_before_the_data_is_looked_at() -> None:
    with pytest.raises(ValueError, match=r"a file name"):
        upload_file(None, "/ICONS", "/a.gif")  # type: ignore[arg-type]


def test_the_request_does_not_show_the_data() -> None:
    operation = upload_file(_SECRET.encode(), "/ICONS", "a.gif")

    assert _SECRET not in repr(operation)


def test_the_upload_is_a_route_that_the_guard_always_refuses() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F46"]

    assert (route.method, route.path) == ("POST", "/api/v1/files")
    assert "F46" in REFUSED_FEATURES
    assert "F46" not in REVERSIBLE_FEATURES
