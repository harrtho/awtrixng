"""Tests for the checks that run before a request about files is built."""

from typing import Any

import pytest

from awtrixng._requests.files import (
    check_asset_folder,
    check_file_name,
    check_file_path,
    check_listed_folder,
)

_SECRET = "SECRET-VALUE-7731"
_FOLDERS = ["/ICONS", "/MELODIES", "/PALETTES", "/MP3"]
_NOT_TEXT = [None, 1, 1.5, b"/ICONS", bytearray(b"/ICONS"), ["/ICONS"], ("/ICONS",)]
_CONTROL = ["\x00", "\x01", "\t", "\n", "\r", "\x1b", "\x7f", "\x85", "\x9f"]


def _refused(check: Any, *arguments: object) -> str:
    with pytest.raises(ValueError, match=r".") as caught:
        check(*arguments)
    return str(caught.value)


# The folder of a listing.


@pytest.mark.parametrize(
    "folder",
    [
        "/ICONS",
        "/ICONS/",
        "/icons",
        "ICONS",
        "/SCRIPTS",
        "/",
        "",
        "/a/b/c",
        "/ICONS/sub",
        "/a..b",
        "/..a",
        "/a../b",
        "/.",
        "/ICONS/.",
        "/a b",
        "/a+b",
        "/a%20b",
        "/a:b",
        "/ä",
        "/\U0001f600",
        "/" + "x" * 5000,
    ],
)
def test_any_folder_that_can_be_a_path_is_listed(folder: str) -> None:
    assert check_listed_folder(folder) == folder


@pytest.mark.parametrize("value", _NOT_TEXT)
def test_a_folder_that_is_no_text_is_refused(value: object) -> None:
    assert "a folder must be a str" in _refused(check_listed_folder, value)


@pytest.mark.parametrize(
    "folder",
    [
        "..",
        "/..",
        "../ICONS",
        "/ICONS/..",
        "/ICONS/../MP3",
        "/ICONS/../../x",
        "/a/../b",
        "..//x",
    ],
)
def test_a_dotdot_segment_in_a_folder_is_refused(folder: str) -> None:
    assert "a .. segment" in _refused(check_listed_folder, folder)


@pytest.mark.parametrize("control", _CONTROL)
def test_a_control_character_in_a_folder_is_refused(control: str) -> None:
    assert "control character" in _refused(check_listed_folder, f"/ICONS{control}x")
    assert "control character" in _refused(check_listed_folder, control)


@pytest.mark.parametrize("folder", ["\\", "\\ICONS", "/ICONS\\sub", "/a\\..\\b"])
def test_a_backslash_in_a_folder_is_refused(folder: str) -> None:
    assert "backslash" in _refused(check_listed_folder, folder)


@pytest.mark.parametrize("folder", ["\ud800", "/\udfff", "/ICONS/\ud83d"])
def test_a_folder_that_is_not_utf_8_is_refused(folder: str) -> None:
    assert "not valid text" in _refused(check_listed_folder, folder)


# The folder of an upload or a delete.


@pytest.mark.parametrize("folder", _FOLDERS)
def test_an_asset_folder_is_taken(folder: str) -> None:
    assert check_asset_folder(folder) == folder


@pytest.mark.parametrize(
    "folder",
    [
        "",
        "/",
        "ICONS",
        "/icons",
        "/Icons",
        "/ICONS/",
        "//ICONS",
        "/ICONS/sub",
        "/ICONS/.",
        "/ICONS ",
        " /ICONS",
        "/ICONS\n",
        "/ICONS\x00",
        "/ICONSX",
        "/ICONS2",
        "/MP3/x",
        "/mp3",
        "/SCRIPTS",
        "/SCRIPTS/app",
        "/ICONS/..",
        "..",
        "\\ICONS",
        "/ICONS%2F",
        "%2FICONS",
        "/I\u0421ONS",
        "/ICONS\u200b",
        "/ICONS\ud800",
    ],
)
def test_any_other_folder_is_refused(folder: str) -> None:
    message = _refused(check_asset_folder, folder)

    assert "exactly" in message or "not valid text" in message


@pytest.mark.parametrize("value", _NOT_TEXT)
def test_an_asset_folder_that_is_no_text_is_refused(value: object) -> None:
    assert "a folder must be a str" in _refused(check_asset_folder, value)


# The name of a file.


@pytest.mark.parametrize("folder", ["/ICONS", "/MELODIES", "/PALETTES"])
@pytest.mark.parametrize(
    "name",
    [
        "a.gif",
        "1234.jpg",
        "a",
        "no extension",
        "UPPER.GIF",
        "a b.gif",
        "a+b.gif",
        "a%41.gif",
        "a:b.gif",
        "a*b.gif",
        ".hidden",
        "trailing.",
        "ä.gif",
        "\U0001f600.gif",
        "x" * 200,
    ],
)
def test_a_name_that_is_a_name_is_taken(folder: str, name: str) -> None:
    assert check_file_name(name, folder) == name


@pytest.mark.parametrize("folder", _FOLDERS)
@pytest.mark.parametrize("value", _NOT_TEXT)
def test_a_name_that_is_no_text_is_refused(folder: str, value: object) -> None:
    assert "a file name must be a str" in _refused(check_file_name, value, folder)


@pytest.mark.parametrize("folder", ["/ICONS", "/MELODIES", "/PALETTES"])
@pytest.mark.parametrize(
    "name", ["a..b.gif", "..a", "a..", "...", "....", "a...b", "x..", "..\u00e4"]
)
def test_two_dots_in_a_name_are_refused(folder: str, name: str) -> None:
    assert "two dots" in _refused(check_file_name, name, folder)


@pytest.mark.parametrize("path", ["/ICONS/a..b", "/MELODIES/..a", "/PALETTES/a.."])
def test_two_dots_in_the_name_of_a_path_are_refused(path: str) -> None:
    assert "two dots" in _refused(check_file_path, path)


@pytest.mark.parametrize("folder", ["/ICONS", "/MELODIES", "/PALETTES"])
@pytest.mark.parametrize("name", ["", ".", ".."])
def test_an_empty_name_and_the_dots_are_refused(folder: str, name: str) -> None:
    assert "empty" in _refused(check_file_name, name, folder)


@pytest.mark.parametrize("folder", _FOLDERS)
@pytest.mark.parametrize(
    "name",
    [
        "/a.gif",
        "/ICONS/a.gif",
        "/MELODIES/a",
        "/SCRIPTS/a",
        "/a",
        "/",
        "a/b.gif",
        "sub/a.gif",
        "a/",
        "../a.gif",
        "a/../b.gif",
        "/ICONS/../a.gif",
        "\\a.gif",
        "a\\b.gif",
        "..\\a.gif",
        "a\\",
        "\\",
    ],
)
def test_a_name_that_is_a_path_is_refused(folder: str, name: str) -> None:
    assert "slash or a backslash" in _refused(check_file_name, name, folder)


@pytest.mark.parametrize("folder", ["/ICONS", "/MELODIES", "/PALETTES"])
@pytest.mark.parametrize("name", ['"', 'a"b.gif', '"a.gif', 'a.gif"', '""'])
def test_a_quote_in_a_name_is_refused(folder: str, name: str) -> None:
    assert "quote" in _refused(check_file_name, name, folder)


@pytest.mark.parametrize("folder", ["/ICONS", "/MELODIES", "/PALETTES"])
@pytest.mark.parametrize("control", _CONTROL)
def test_a_control_character_in_a_name_is_refused(folder: str, control: str) -> None:
    for name in (f"a{control}b.gif", f"{control}a.gif", f"a.gif{control}", control):
        assert "control character" in _refused(check_file_name, name, folder)


@pytest.mark.parametrize("folder", _FOLDERS)
@pytest.mark.parametrize("name", ["\ud800", "a\udfffb.gif", "x.gif\ud83d"])
def test_a_name_that_is_not_utf_8_is_refused(folder: str, name: str) -> None:
    assert "not valid text" in _refused(check_file_name, name, folder)


@pytest.mark.parametrize(
    "name",
    ["a.mp3", "ding.mp3", "A-b_9.mp3", "-.mp3", "_.mp3", "x" * 32 + ".mp3"],
)
def test_an_mp3_name_that_matches_is_taken(name: str) -> None:
    assert check_file_name(name, "/MP3") == name


@pytest.mark.parametrize(
    "name",
    [
        "ding",
        "ding.MP3",
        "ding.Mp3",
        "ding.mp3.mp3",
        "ding.mp3 ",
        " ding.mp3",
        "d ing.mp3",
        "d.ing.mp3",
        ".mp3",
        "x" * 33 + ".mp3",
        "x" * 100 + ".mp3",
        "ding.wav",
        "ding.gif",
        "ding.txt",
        "d\u00eeng.mp3",
        "ding\u200b.mp3",
        "\uff44ing.mp3",
        "ding.mp3x",
        "ding.mp",
        "ding+.mp3",
        "ding%41.mp3",
        "ding:.mp3",
        "ding*.mp3",
    ],
)
def test_an_mp3_name_that_does_not_match_is_refused(name: str) -> None:
    assert "[A-Za-z0-9_-]{1,32}.mp3" in _refused(check_file_name, name, "/MP3")


def test_two_dots_in_an_mp3_name_are_refused() -> None:
    assert "two dots" in _refused(check_file_name, "ding..mp3", "/MP3")


def test_the_mp3_name_may_not_end_with_a_newline() -> None:
    # A pattern that is not matched completely would let this through.
    _refused(check_file_name, "ding.mp3\n", "/MP3")


# The path of a file.


@pytest.mark.parametrize(
    "path",
    ["/ICONS/a.gif", "/MELODIES/a", "/PALETTES/a b", "/MP3/ding.mp3"],
)
def test_a_path_of_a_file_is_taken(path: str) -> None:
    assert check_file_path(path) == path


@pytest.mark.parametrize("value", _NOT_TEXT)
def test_a_path_that_is_no_text_is_refused(value: object) -> None:
    assert "a path must be a str" in _refused(check_file_path, value)


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/",
        "ICONS",
        "/ICONS",
        "/ICONS/",
        "ICONS/a.gif",
        "a.gif",
        "/a.gif",
        "//a.gif",
        "//ICONS/a.gif",
        "/ICONS//a.gif",
        "/ICONS/./a.gif",
        "/ICONS/sub/a.gif",
        "/icons/a.gif",
        "/Icons/a.gif",
        "/SCRIPTS/a",
        "/SCRIPTS/app/a.mp3",
        "/identity",
        "/.lock",
        "/ICONS/..",
        "/ICONS/../ICONS/a.gif",
        "/ICONS/%2e%2e/a.gif",
        "/../ICONS/a.gif",
        "..",
        "../ICONS/a.gif",
        "/ICONS/a.gif/",
        "/ICONS/a.gif/b",
        "\\ICONS\\a.gif",
        "/ICONS\\a.gif",
        "/ICONS/a\\b.gif",
        "/ICONS/a\x00.gif",
        "/ICONS/a\n.gif",
        "/ICONS/a\t",
        "/ICONS/a\x7f",
        '/ICONS/a".gif',
        "/MP3/ding",
        "/MP3/ding.MP3",
        "/MP3/" + "x" * 33 + ".mp3",
        "/MP3/.mp3",
        "/MP3/d ing.mp3",
        "/MP3/ding.mp3\n",
        "/MP3/\ud800.mp3",
        "/ICONS/\ud800",
    ],
)
def test_a_path_that_is_not_a_file_of_an_asset_folder_is_refused(path: str) -> None:
    _refused(check_file_path, path)


@pytest.mark.parametrize(
    ("check", "argument"),
    [
        (check_listed_folder, "/a/..\x00" + _SECRET),
        (check_listed_folder, "/a\\" + _SECRET),
        (check_listed_folder, "/a\ud800" + _SECRET),
        (check_listed_folder, "/../" + _SECRET),
        (check_asset_folder, "/" + _SECRET),
        (check_asset_folder, _SECRET + "\ud800"),
        (check_file_path, "/ICONS/" + _SECRET + "/x"),
        (check_file_path, "/ICONS/" + _SECRET + '"'),
        (check_file_path, "/ICONS/" + _SECRET + "\x00"),
        (check_file_path, "/MP3/" + _SECRET),
        (check_file_path, _SECRET),
        (check_file_path, _SECRET + "\ud800"),
    ],
)
def test_no_message_holds_the_value(check: Any, argument: str) -> None:
    assert _SECRET not in _refused(check, argument)


@pytest.mark.parametrize("folder", _FOLDERS)
@pytest.mark.parametrize(
    "name",
    [
        _SECRET + "/",
        _SECRET + "\\",
        _SECRET + '"',
        _SECRET + "\x00",
        _SECRET + "\ud800",
    ],
)
def test_no_message_about_a_name_holds_the_value(folder: str, name: str) -> None:
    assert _SECRET not in _refused(check_file_name, name, folder)


def test_no_message_holds_a_value_that_is_no_text() -> None:
    class Secret:
        def __repr__(self) -> str:
            return _SECRET

        __str__ = __repr__

    for check in (check_listed_folder, check_asset_folder, check_file_path):
        assert _SECRET not in _refused(check, Secret())
    assert _SECRET not in _refused(check_file_name, Secret(), "/ICONS")
