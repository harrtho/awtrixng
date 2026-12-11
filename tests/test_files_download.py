"""Tests for the request that downloads a file."""

from typing import Any

import pytest

from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.files import check_download_path, download_file
from awtrixng.exceptions import NotFoundError
from awtrixng.models.base import UNSET

_SECRET = "SECRET-VALUE-7731"
_FOLDERS = ("ICONS", "MELODIES", "PALETTES", "MP3", "SCRIPTS")


def test_the_request_is_a_get_without_a_body_and_a_query() -> None:
    operation = download_file("/ICONS/a.gif")

    assert operation.method == "GET"
    assert operation.path == "/ICONS/a.gif"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.requires is None
    assert operation.timeout is None


def test_the_content_is_asked_for_as_it_is_stored() -> None:
    operation = download_file("/ICONS/a.gif")

    assert dict(operation.headers) == {"Accept-Encoding": "identity"}


@pytest.mark.parametrize("folder", _FOLDERS)
def test_a_flat_file_of_every_folder_is_sent_as_it_is(folder: str) -> None:
    assert download_file(f"/{folder}/a.bin").path == f"/{folder}/a.bin"


@pytest.mark.parametrize("folder", _FOLDERS)
def test_a_nested_file_of_every_folder_is_sent_segment_by_segment(folder: str) -> None:
    assert download_file(f"/{folder}/sub/deep/a.bin").path == (
        f"/{folder}/sub/deep/a.bin"
    )


@pytest.mark.parametrize("path", ["/apploop.json", "/radio.json"])
def test_the_two_files_outside_the_folders_can_be_downloaded(path: str) -> None:
    assert download_file(path).path == path


def test_a_path_of_eight_segments_is_taken() -> None:
    path = "/SCRIPTS/a/b/c/d/e/f/g.mp3"

    assert len(path.split("/")) - 1 == 8
    assert download_file(path).path == path


@pytest.mark.parametrize(
    ("path", "sent"),
    [
        ("/ICONS/a b.gif", "/ICONS/a%20b.gif"),
        ("/ICONS/a?b.gif", "/ICONS/a%3Fb.gif"),
        ("/ICONS/a#b.gif", "/ICONS/a%23b.gif"),
        ("/ICONS/a%41.gif", "/ICONS/a%2541.gif"),
        ("/ICONS/a+b&c=d.gif", "/ICONS/a%2Bb%26c%3Dd.gif"),
        ("/ICONS/a:b.gif", "/ICONS/a%3Ab.gif"),
        ('/ICONS/a"b', "/ICONS/a%22b"),
        ("/ICONS/ä\U0001f600", "/ICONS/%C3%A4%F0%9F%98%80"),
        ("/SCRIPTS/s p/a b.mp3", "/SCRIPTS/s%20p/a%20b.mp3"),
        ("/ICONS/a.b.gif", "/ICONS/a.b.gif"),
        ("/ICONS/.hidden", "/ICONS/.hidden"),
    ],
)
def test_every_segment_is_encoded_on_its_own(path: str, sent: str) -> None:
    assert download_file(path).path == sent


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/",
        "a.gif",
        "ICONS/a.gif",
        "/ICONS",
        "/ICONS/",
        "/ICONS//a.gif",
        "//ICONS/a.gif",
        "/ICONS/a.gif/",
        "/ICONS/sub//a.gif",
        "/ICONS/sub/",
        "/ICONS/.",
        "/ICONS/./a.gif",
        "/ICONS/..",
        "/ICONS/../MELODIES/a.txt",
        "/ICONS/sub/../a.gif",
        "/ICONS/a..b",
        "/ICONS/..a",
        "/ICONS/a..",
        "/SCRIPTS/../radio.json",
        "/icons/a.gif",
        "/Icons/a.gif",
        "/mp3/a.mp3",
        "/scripts/a.ax",
        "/Radio.json",
        "/APPLOOP.json",
        "/radio.json/",
        "/radio.json/a",
        "/apploop.json/x",
        "/radio.jsonx",
        "/device.json",
        "/version",
        "/api/v1/files",
        "/api/v1/version",
        "/identity",
        "/ICONS\\a.gif",
        "/ICONS/a\\b",
        "\\ICONS\\a.gif",
        "/ICONS/a\x00b",
        "/ICONS/a\nb",
        "/ICONS/a\tb",
        "/ICONS/a\x7fb",
        "/ICONS/a\ud800",
        "/SCRIPTS/a/b/c/d/e/f/g/h.mp3",
        None,
        1,
        b"/ICONS/a.gif",
        ["/ICONS/a.gif"],
    ],
)
def test_a_path_that_cannot_be_downloaded_is_refused(path: Any) -> None:
    with pytest.raises(ValueError, match=r"."):
        download_file(path)


@pytest.mark.parametrize(
    "path",
    [
        "/" + _SECRET,
        _SECRET,
        "/ICONS/" + _SECRET + "/..",
        "/ICONS/" + _SECRET + "//x",
        "/ICONS/" + _SECRET + "/",
        "/ICONS/" + _SECRET + "\\x",
        "/ICONS/" + _SECRET + "\x00",
        "/ICONS/" + _SECRET + "\ud800",
        "/ICONS/" + _SECRET + "/a..b",
        "/ICONS/" + _SECRET + "/./x",
        "/SCRIPTS/" + "/".join([_SECRET] * 9),
        "/radio.json/" + _SECRET,
    ],
)
def test_no_message_holds_the_path(path: str) -> None:
    with pytest.raises(ValueError, match=r".") as caught:
        download_file(path)

    assert _SECRET not in str(caught.value)


def test_a_checked_path_is_returned_as_it_is() -> None:
    assert check_download_path("/ICONS/a b.gif") == "/ICONS/a b.gif"


def test_the_content_is_returned_whatever_it_is() -> None:
    operation = download_file("/ICONS/a.gif")
    content = b"\xff\x00GIF89a\n"

    assert read_answer(operation, 200, {"content-type": "image/gif"}, content) == (
        content
    )


def test_the_content_of_a_file_that_looks_like_json_is_not_read() -> None:
    operation = download_file("/radio.json")

    assert read_answer(operation, 200, {}, b"{") == b"{"


def test_an_empty_file_is_a_valid_answer() -> None:
    assert read_answer(download_file("/ICONS/a.gif"), 200, {}, b"") == b""


def test_a_file_that_does_not_exist_raises_not_found() -> None:
    body = b'{"error":{"code":"notFound","message":"file not found"}}'

    with pytest.raises(NotFoundError):
        read_answer(download_file("/ICONS/a.gif"), 404, {}, body)
