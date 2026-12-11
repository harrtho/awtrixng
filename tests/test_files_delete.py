"""Tests for the request that deletes a file."""

from typing import Any

import httpx
import pytest

from awtrixng._requests.base import BodyLimit, read_answer
from awtrixng._requests.files import delete_file
from awtrixng.exceptions import NotFoundError
from awtrixng.models.base import UNSET
from tests.hardware.transport import REFUSED_FEATURES, REVERSIBLE_FEATURES
from tests.routes import ROUTES

_SECRET = "SECRET-VALUE-7731"


def test_the_request_is_a_delete_with_the_path_in_the_query() -> None:
    operation = delete_file("/ICONS/a.gif")

    assert operation.method == "DELETE"
    assert operation.path == "/api/v1/files"
    assert dict(operation.query) == {"path": "/ICONS/a.gif"}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.requires is None


@pytest.mark.parametrize(
    "path",
    [
        "/ICONS/a.gif",
        "/ICONS/a b+c%41&d=e#f?g.gif",
        "/ICONS/ä\U0001f600",
        "/MELODIES/tune",
        "/MELODIES/tune.txt",
        "/PALETTES/warm",
        "/MP3/ding.mp3",
        "/MP3/" + "x" * 32 + ".mp3",
    ],
)
def test_a_path_that_fits_is_sent_and_httpx_encodes_it(path: str) -> None:
    operation = delete_file(path)

    request = httpx.Request(
        "DELETE", "http://clock.invalid/api/v1/files", params=operation.query
    )

    assert request.url.params["path"] == path
    assert list(request.url.params.keys()) == ["path"]
    assert operation.path == "/api/v1/files"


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
        "/ICONS/./a.gif",
        "/ICONS/../ICONS/a.gif",
        "/ICONS/..",
        "/ICONS/sub/a.gif",
        "/icons/a.gif",
        "/SCRIPTS/a",
        "/identity",
        "/ICONS\\a.gif",
        "/ICONS/a\\b",
        '/ICONS/a"b',
        "/ICONS/a\x00b",
        "/ICONS/a\nb",
        "/ICONS/a\ud800",
        "/MP3/ding",
        "/MP3/ding.MP3",
        "/MP3/" + "x" * 33 + ".mp3",
        None,
        1,
        b"/ICONS/a.gif",
        ["/ICONS/a.gif"],
    ],
)
def test_a_path_that_is_not_a_file_of_an_asset_folder_is_refused(path: Any) -> None:
    with pytest.raises(ValueError, match=r"."):
        delete_file(path)


@pytest.mark.parametrize(
    "path",
    [
        "/" + _SECRET,
        "/ICONS/" + _SECRET + "/x",
        "/ICONS/" + _SECRET + "\\x",
        "/ICONS/" + _SECRET + '"',
        "/ICONS/" + _SECRET + "\x00",
        "/ICONS/" + _SECRET + "\ud800",
        "/MP3/" + _SECRET,
        _SECRET,
    ],
)
def test_no_message_holds_the_path(path: str) -> None:
    with pytest.raises(ValueError, match=r".") as caught:
        delete_file(path)

    assert _SECRET not in str(caught.value)


def test_the_answer_ok_is_read_as_nothing() -> None:
    assert read_answer(delete_file("/ICONS/a.gif"), 200, {}, b'{"ok":true}') is None


def test_a_file_that_does_not_exist_raises_not_found() -> None:
    body = b'{"error":{"code":"notFound","message":"file not found"}}'

    with pytest.raises(NotFoundError):
        read_answer(delete_file("/ICONS/a.gif"), 404, {}, body)


def test_the_delete_is_a_route_that_the_guard_always_refuses() -> None:
    (route,) = [route for route in ROUTES if route.feature == "F47"]

    assert (route.method, route.path) == ("DELETE", "/api/v1/files")
    assert "F47" in REFUSED_FEATURES
    assert "F47" not in REVERSIBLE_FEATURES
