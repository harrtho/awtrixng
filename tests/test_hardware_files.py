"""Tests for what the safe transport does with the files of a clock.

Nothing here opens a socket. Every listing here is refused because of its folder
or its query; that a listing of an asset folder is allowed is checked where the
route of the listing is part of the table of routes.
"""

import httpx
import pytest

from tests.hardware.transport import (
    READ_METHODS,
    RefusedRequestError,
    check_request,
    normalize_path,
)

_HOST = "http://clock.invalid"
_PATH = "/api/v1/files"
_FOLDER_REFUSED = r"only an asset folder|query cannot be read"
_BODIES = [None, b"", b"{}", b"null", b"--B\r\n\r\n--B--\r\n"]
_CHANGING_PATHS = [
    "/api/v1/files",
    "/api/v1/files/",
    "/API/V1/Files",
    "/api/v1/%66iles",
    "/api/v1/fil%65s",
    "/api/v1/files//",
    "/api/v1//files",
    "/api/v1/./files",
    "/api/v1/audio/../files",
    "/api/v1/files?dir=/ICONS",
    "/api/v1/files?path=/ICONS/a.gif",
    "/api/v1/files?path=/MP3/ding.mp3",
    "/api/v1/files?dir=/SCRIPTS",
    "/api/v1/files/ICONS",
    "/api/v1/files/ICONS/a.gif",
    "/api/v1/files%2fICONS",
    "/api/v1/files%2Fa.gif",
    "/api/v1/%2e/files",
]


def _check(
    method: str,
    path: str,
    *,
    writes: bool,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> None:
    check_request(
        httpx.Request(method, f"{_HOST}{path}", content=content, headers=headers),
        writes=writes,
    )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE", "OPTIONS"])
@pytest.mark.parametrize("content", _BODIES)
@pytest.mark.parametrize("path", _CHANGING_PATHS)
def test_changing_the_files_is_refused_with_every_option(
    path: str, method: str, content: bytes | None, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match="the files are never changed"):
        _check(method, path, writes=writes, content=content)


@pytest.mark.parametrize("writes", [False, True])
def test_a_multipart_upload_is_refused_with_every_option(writes: bool) -> None:
    body = (
        b'--B\r\nContent-Disposition: form-data; name="file"; filename="a.gif"\r\n'
        b"Content-Type: application/octet-stream\r\n\r\nGIF89a\r\n--B--\r\n"
    )

    with pytest.raises(RefusedRequestError, match="the files are never changed"):
        _check(
            "POST",
            "/api/v1/files?dir=/ICONS",
            writes=writes,
            content=body,
            headers={"Content-Type": "multipart/form-data; boundary=B"},
        )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("header", ["X-HTTP-Method-Override", "x-method-override"])
@pytest.mark.parametrize("override", ["POST", "DELETE"])
def test_a_listing_with_an_override_header_is_refused(
    header: str, override: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(
            "GET",
            "/api/v1/files?dir=/ICONS",
            writes=writes,
            headers={header: override},
        )


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize(
    "query",
    [
        "?dir=/SCRIPTS",
        "?dir=/SCRIPTS/app",
        "?dir=/",
        "?dir=",
        "?dir",
        "?dir=%2F",
        "?dir=/icons",
        "?dir=/Icons",
        "?dir=/melodies",
        "?dir=/mp3",
        "?dir=/ICONS/",
        "?dir=//ICONS",
        "?dir=ICONS",
        "?dir=MP3",
        "?dir=/ICONS/.",
        "?dir=/ICONS/sub",
        "?dir=/MP3/x",
        "?dir=/ICONSX",
        "?dir=/ICONS%20",
        "?dir=/ICONS+",
        "?dir=%20/ICONS",
        "?dir=/ICONS%00",
        "?dir=/ICONS%0A",
        "?dir=/ICONS/..",
        "?dir=/ICONS/%2e%2e/SCRIPTS",
        "?dir=/ICONS/../SCRIPTS",
        "?dir=%2fSCRIPTS",
        "?dir=/%53CRIPTS",
        "?dir=%252FICONS",
        "?dir=%2FICONS%2F",
        "?dir=/ICONS&dir=/SCRIPTS",
        "?dir=/SCRIPTS&dir=/ICONS",
        "?dir=/ICONS&dir=/ICONS",
        "?dir=/ICONS&x=1",
        "?x=1",
        "?x=1&dir=/ICONS",
        "?path=/ICONS",
        "?Dir=/ICONS",
        "?DIR=/ICONS",
        "?dir=/ICONS;dir=/SCRIPTS",
        "?dir=/ICONS&",
        "?&dir=/ICONS",
        "?=/ICONS",
        "?dir=/ICONS%FF",
        "?dir=/Ä",
        "?dir=/%C3%84",
    ],
)
def test_only_an_asset_folder_may_be_listed(
    method: str, query: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_FOLDER_REFUSED):
        _check(method, f"{_PATH}{query}", writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize(
    "query",
    [
        "?dir=/SCRIPTS",
        "?dir=/",
        "?dir=",
        "?dir=/icons",
        "?dir=/ICONS/",
        "?dir=/ICONS&dir=/SCRIPTS",
        "?dir=%252FICONS",
        "?x=1",
        "?dir=/ICONS&x=1",
    ],
)
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/files",
        "/api/v1/files/",
        "/API/V1/FILES",
        "/api/v1/%66iles",
        "/api/v1/./files",
        "/api/v1//files",
        "/api/v1/audio/../files",
    ],
)
def test_the_folder_is_checked_for_every_way_to_write_the_path(
    path: str, query: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError, match=_FOLDER_REFUSED):
        _check("GET", f"{path}{query}", writes=writes)


@pytest.mark.parametrize("method", sorted(READ_METHODS))
def test_a_listing_with_a_body_is_refused(method: str) -> None:
    with pytest.raises(RefusedRequestError, match="a read has a body"):
        _check(method, f"{_PATH}?dir=/ICONS", writes=False, content=b"x")


def test_the_path_of_the_files_is_normalized_like_every_other() -> None:
    assert normalize_path("/API/V1/%46iles/?dir=/SCRIPTS") == _PATH
