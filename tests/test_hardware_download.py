"""Tests for what the safe transport does with the stored files of a clock.

Nothing here opens a socket. The files are served outside of the API, and the
files of the owner must stay unread: only one flat file of the folders of icons,
melodies and palettes may be read.
"""

import httpx
import pytest

from tests.hardware.transport import READ_METHODS, RefusedRequestError, check_request

_HOST = "http://clock.invalid"
_SECRET = "SECRET-FILE-NAME-5521"
_ALLOWED = [
    "/ICONS/a.gif",
    "/MELODIES/x.txt",
    "/PALETTES/p.txt",
    "/ICONS/A_b-1.GIF",
    "/MELODIES/tune",
    "/ICONS/a.b.c",
    "/ICONS/.a",
    "/ICONS/a.",
]
_REFUSED = [
    "/icons/a.gif",
    "/Icons/a.gif",
    "/ICONS/a/b.gif",
    "/ICONS//a.gif",
    "//ICONS/a.gif",
    "/ICONS/",
    "/ICONS",
    "/ICONS/%61.gif",
    "/ICONS/a%2Egif",
    "/ICONS/a.gif/",
    "/ICONS/a.gif?x=1",
    "/ICONS/a.gif?",
    "/ICONS/..%2fSCRIPTS/x",
    "/ICONS/../SCRIPTS/x",
    "/ICONS/..",
    "/ICONS/a..gif",
    "/ICONS/a.gif%00",
    "/ICONS/a.gif%0A",
    "/ICONS/a%20b.gif",
    "/ICONS/a b.gif",
    "/ICONS/a+b.gif",
    "/ICONS/a:b.gif",
    "/ICONS/%5Ca.gif",
    "/ICONS\\a.gif",
    "/ICONS/%C3%A4.gif",
    "/ICONS/%252e%252e/a.gif",
    "/ICONS%2Fa.gif",
    "/%49CONS/a.gif",
    "/MELODIES/a/b.txt",
    "/PALETTES/",
    "/MP3/x.mp3",
    "/MP3/",
    "/mp3/x.mp3",
    "/SCRIPTS/x.ax",
    "/SCRIPTS/x/y.mp3",
    "/SCRIPTS/",
    "/scripts/x.ax",
    "/%53CRIPTS/x.ax",
    "/radio.json",
    "/Radio.json",
    "/RADIO.JSON",
    "/radio%2Ejson",
    "/%72adio.json",
    "/radio.json?x=1",
    "/radio.json/",
    "/radio.json/x",
    "/radio.json%2F",
    "/./radio.json",
    "//radio.json",
    "/apploop.json",
    "/AppLoop.json",
    "/apploop.json?x",
    "/api/v1/../radio.json",
    "/api/v1/..%2fradio.json",
    "/api/v1/../ICONS/a.gif",
    "/api/v1/files/../../radio.json",
    "/ICONS/../radio.json",
    "/ICONS/%2e%2e/radio.json",
    "/device.json",
    "/version.json",
    "/",
    "/identity",
]
# httpx resolves "." and ".." segments and drops a fragment before the guard sees
# the request, so those forms are not in the lists. The guard resolves them too.
_MESSAGE = r"refused, (only a|it cannot|the method|the body|a read)"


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
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("path", _ALLOWED)
def test_one_flat_file_of_icons_melodies_and_palettes_may_be_read(
    path: str, method: str, writes: bool
) -> None:
    _check(method, path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("path", _REFUSED)
def test_every_other_path_is_refused_with_every_option(
    path: str, method: str, writes: bool
) -> None:
    with pytest.raises(RefusedRequestError):
        _check(method, path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
@pytest.mark.parametrize("path", [*_ALLOWED, "/MP3/x.mp3", "/radio.json"])
def test_a_file_is_never_changed(path: str, method: str, writes: bool) -> None:
    with pytest.raises(RefusedRequestError, match=r"only a GET or a HEAD"):
        _check(method, path, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
@pytest.mark.parametrize("path", ["/radio.json", "/MP3/x.mp3", "/SCRIPTS/x.ax"])
def test_a_secret_file_is_refused_in_every_case_and_encoding(
    path: str, writes: bool
) -> None:
    variants = {
        path,
        path.upper(),
        path.lower(),
        "/" + path[1:].replace("/", "%2F"),
        "/api/v1/.." + path,
        "/api/v1/%2e%2e" + path,
        path.replace("o", "%6F"),
        path + "?a=b",
        path + "/",
        "/." + path,
        "/" + path,
    }
    for variant in variants:
        with pytest.raises(RefusedRequestError):
            _check("GET", variant, writes=writes)


@pytest.mark.parametrize("writes", [False, True])
def test_a_doubled_slash_before_a_secret_file_is_refused(writes: bool) -> None:
    for path in ("//radio.json", "//MP3/x.mp3", "//SCRIPTS/x.ax"):
        with pytest.raises(RefusedRequestError):
            _check("GET", path, writes=writes)


@pytest.mark.parametrize(
    "template",
    [
        "/api/v1/..%2fSCRIPTS/{}/y.mp3",
        "/api/v1/..%2fradio.json%20{}",
        "/radio.json%20{}",
        "/api/v1/%2e%2e/MP3/{}.mp3",
        "/device.json/{}",
        "/{}",
    ],
)
def test_a_path_outside_of_the_api_is_refused_without_the_path(template: str) -> None:
    with pytest.raises(RefusedRequestError) as caught:
        _check("GET", template.replace("{}", _SECRET), writes=True)

    assert _SECRET.casefold() not in str(caught.value).casefold()
    assert str(caught.value) in {
        "GET: refused, not a path of the API",
        "GET: refused, only a flat file of /ICONS, /MELODIES or /PALETTES may be read",
    }


@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "DELETE"])
@pytest.mark.parametrize(
    "template",
    [
        "/ICONS/{}",
        "/ICONS/{}?x=1",
        "/ICONS/{}/",
        "/ICONS/a/{}",
        "/icons/{}",
        "/ICONS/%{}",
        "/MELODIES/{}.txt",
        "/MP3/{}.mp3",
        "/SCRIPTS/{}/y.mp3",
        "/SCRIPTS/{}.ax",
        "/radio.json/{}",
    ],
)
def test_no_message_holds_the_name_of_a_file(method: str, template: str) -> None:
    path = template.replace("{}", _SECRET)

    with pytest.raises(RefusedRequestError) as caught:
        _check(method, path, writes=True)

    assert _SECRET.casefold() not in str(caught.value).casefold()


@pytest.mark.parametrize("path", ["/ICONS/a.gif", "/MELODIES/x.txt", "/MP3/x.mp3"])
def test_a_message_names_what_is_allowed_not_the_path(path: str) -> None:
    with pytest.raises(RefusedRequestError) as caught:
        _check("GET", path + "?x=1", writes=False)

    assert str(caught.value) == (
        "GET: refused, only a flat file of /ICONS, /MELODIES or /PALETTES may be read"
    )


def test_a_name_with_a_refused_word_is_refused_without_the_name() -> None:
    with pytest.raises(RefusedRequestError) as caught:
        _check("GET", "/ICONS/update.gif", writes=False)

    assert str(caught.value) == "GET: refused, it cannot be undone"


def test_asking_for_the_content_as_it_is_stored_is_allowed() -> None:
    _check("GET", "/ICONS/a.gif", writes=False, headers={"Accept-Encoding": "identity"})


@pytest.mark.parametrize(
    "headers",
    [
        {"X-HTTP-Method-Override": "DELETE"},
        {"X-Method-Override": "POST"},
        {"X-HTTP-Method": "PUT"},
        {"X-Original-Method": "PATCH"},
        {"Content-Encoding": "gzip"},
        {"Transfer-Encoding": "chunked"},
    ],
)
def test_a_header_that_changes_the_request_is_refused(
    headers: dict[str, str],
) -> None:
    with pytest.raises(RefusedRequestError, match=_MESSAGE):
        _check("GET", "/ICONS/a.gif", writes=False, headers=headers)


@pytest.mark.parametrize("method", sorted(READ_METHODS))
@pytest.mark.parametrize("content", [b"x", b"{}"])
def test_a_read_with_a_body_is_refused(method: str, content: bytes) -> None:
    with pytest.raises(RefusedRequestError, match=r"a read has a body"):
        _check(method, "/ICONS/a.gif", writes=False, content=content)


def test_a_path_with_a_control_character_is_refused() -> None:
    with pytest.raises(RefusedRequestError):
        _check("GET", "/ICONS/a%00.gif", writes=False)
