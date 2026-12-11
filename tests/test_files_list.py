"""Tests for the request that lists the files of a folder."""

import httpx
import pytest
from pydantic import ValidationError

from awtrixng import FileList, StoredFile
from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.files import list_files
from awtrixng.exceptions import InvalidResponseError
from awtrixng.models.base import UNSET

_ANSWER = (
    b'{"files":[{"name":"b.gif","size":43},{"name":"a.gif","size":43}],'
    b'"usedBytes":8609,"totalBytes":8388608}'
)


def test_the_request_is_a_get_with_the_folder_in_the_query() -> None:
    operation = list_files("/MELODIES")

    assert operation.method == "GET"
    assert operation.path == "/api/v1/files"
    assert dict(operation.query) == {"dir": "/MELODIES"}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.requires is None


def test_the_default_folder_is_sent_too() -> None:
    assert dict(list_files().query) == {"dir": "/ICONS"}


@pytest.mark.parametrize(
    "folder", ["/a b", "/a+b", "/a&dir=/SCRIPTS", "/a#b", "/a?b", "/ä", "/a%2Fb", "x"]
)
def test_the_folder_is_sent_as_it_is_and_httpx_encodes_it(folder: str) -> None:
    operation = list_files(folder)

    request = httpx.Request("GET", "http://clock.invalid/x", params=operation.query)

    assert dict(operation.query) == {"dir": folder}
    assert request.url.params["dir"] == folder
    # The folder never changes the path or adds a parameter.
    assert list(request.url.params.keys()) == ["dir"]
    assert operation.path == "/api/v1/files"


@pytest.mark.parametrize(
    "folder", ["/ICONS\n", "/ICONS\\x", "/a/../b", "..", "/\ud800", None, 1, b"/ICONS"]
)
def test_a_folder_that_cannot_be_a_path_is_refused(folder: object) -> None:
    with pytest.raises(ValueError, match=r"a folder"):
        list_files(folder)  # type: ignore[arg-type]


def test_the_answer_is_read_as_a_list_of_files() -> None:
    result = list_files().parse(200, {}, _ANSWER)

    assert result == FileList(
        files=[StoredFile(name="b.gif", size=43), StoredFile(name="a.gif", size=43)],
        used_bytes=8609,
        total_bytes=8388608,
    )
    assert [file.name for file in result.files] == ["b.gif", "a.gif"]


@pytest.mark.parametrize("content", [b"{}", b'{"files":null}', b'{"usedBytes":1}'])
def test_an_answer_without_files_is_not_read_as_an_empty_list(content: bytes) -> None:
    with pytest.raises(ValidationError):
        list_files().parse(200, {}, content)


def test_an_unrelated_answer_is_an_invalid_response() -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(list_files(), 200, {}, b'{"ok":true}')
