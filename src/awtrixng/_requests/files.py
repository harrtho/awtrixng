"""Requests about the files of the clock: icons, melodies, palettes and MP3 files."""

import re
import unicodedata
from typing import Final

from awtrixng._requests.base import (
    BodyLimit,
    FilePart,
    Operation,
    model_parser,
    parse_bytes,
    parse_ok,
    quote_segment,
)
from awtrixng.models.files import FileList

_PATH: Final = "/api/v1/files"
_FIELD: Final = "file"
# The clock decides by the content, so the true type of a file is not needed.
_CONTENT_TYPE: Final = "application/octet-stream"
# The folders that a file can be uploaded to or deleted from, exactly as the
# clock writes them.
_ASSET_FOLDERS: Final = ("/ICONS", "/MELODIES", "/PALETTES", "/MP3")
_MP3_FOLDER: Final = "/MP3"
# What a download can name: any file below one of these folders, and the two
# files of the clock that are outside of them.
_DOWNLOAD_FOLDERS: Final = (*_ASSET_FOLDERS, "/SCRIPTS")
_DOWNLOAD_FILES: Final = frozenset({"/apploop.json", "/radio.json"})
# The most segments of a path to download, the folder included.
_MAX_DOWNLOAD_SEGMENTS: Final = 8
# What the clock takes as the name of a file in /MP3, with the ending.
_MP3_FILE_NAME: Final = re.compile(r"[A-Za-z0-9_-]{1,32}\.mp3")


def _has_control_character(text: str) -> bool:
    return any(unicodedata.category(char) == "Cc" for char in text)


def _is_text_for_the_wire(value: object, what: str) -> str:
    """Return ``value`` if it is a ``str`` that can be written as UTF-8.

    ``ValueError`` is raised otherwise; the message never holds the value.
    """
    if not isinstance(value, str):
        raise ValueError(  # noqa: TRY004
            f"{what} must be a str, not {type(value).__name__}"
        )
    try:
        value.encode()
    except UnicodeEncodeError:
        # A lone surrogate cannot be written as UTF-8.
        raise ValueError(f"{what} is not valid text") from None
    return value


def check_listed_folder(directory: str) -> str:
    """Return the folder that is listed, after it has been checked.

    Most folders are listed, as the clock answers a folder that does not exist
    with an empty list. Only what cannot be a path is refused: a value that is no
    text or cannot be written as UTF-8, one with a control character or a
    backslash, and one with a ``..`` segment. The message of ``ValueError``
    never holds the folder.
    """
    checked = _is_text_for_the_wire(directory, "a folder")
    if _has_control_character(checked):
        raise ValueError("a folder must not hold a control character")
    if "\\" in checked:
        raise ValueError("a folder must not hold a backslash")
    if ".." in checked.split("/"):
        raise ValueError("a folder must not hold a .. segment")
    return checked


def check_asset_folder(directory: str) -> str:
    """Return the folder of a file that is uploaded or deleted, after a check.

    It must be exactly ``/ICONS``, ``/MELODIES``, ``/PALETTES`` or ``/MP3``, in
    capital letters and without a slash at the end. The message of ``ValueError``
    never holds the folder.
    """
    checked = _is_text_for_the_wire(directory, "a folder")
    if checked not in _ASSET_FOLDERS:
        raise ValueError(
            "a folder must be one of " + ", ".join(_ASSET_FOLDERS) + " exactly"
        )
    return checked


def check_file_name(name: str, directory: str) -> str:
    """Return the name of a file in ``directory``, after it has been checked.

    ``directory`` must be a folder that ``check_asset_folder`` takes. A name is
    refused if it is no text or cannot be written as UTF-8, is empty, ``.`` or
    ``..``, holds a slash, a backslash, a quote or a control character, or holds
    two dots in a row anywhere, as the clock refuses ``..`` in a path. A name
    without a slash cannot be read as a full path, which the clock does for a
    name that starts with a slash. A name in ``/MP3`` must be 1 to 32 letters,
    digits, underscores or hyphens followed by ``.mp3``. The message of
    ``ValueError`` never holds the name.
    """
    checked = _is_text_for_the_wire(name, "a file name")
    if checked in ("", ".", ".."):
        raise ValueError("a file name must not be empty, . or ..")
    if "/" in checked or "\\" in checked:
        raise ValueError("a file name must not hold a slash or a backslash")
    if ".." in checked:
        raise ValueError("a file name must not hold two dots in a row")
    if '"' in checked:
        raise ValueError("a file name must not hold a quote")
    if _has_control_character(checked):
        raise ValueError("a file name must not hold a control character")
    if directory == _MP3_FOLDER and _MP3_FILE_NAME.fullmatch(checked) is None:
        raise ValueError("a file name in /MP3 must match [A-Za-z0-9_-]{1,32}.mp3")
    return checked


def check_file_path(path: str) -> str:
    """Return the full path of a file, ``/FOLDER/name``, after it has been checked.

    The folder must be one that ``check_asset_folder`` takes and the name one that
    ``check_file_name`` takes for it, so a path with more folders, a ``..`` or an
    empty name is refused. The message of ``ValueError`` never holds the path.
    """
    checked = _is_text_for_the_wire(path, "a path")
    folder, separator, name = checked.rpartition("/")
    if not separator or not folder:
        raise ValueError("a path must be /FOLDER/name")
    check_asset_folder(folder)
    check_file_name(name, folder)
    return checked


def check_download_path(path: str) -> str:
    """Return the path of a file to download, after it has been checked.

    The path is one of ``/apploop.json`` and ``/radio.json``, or it starts with
    ``/ICONS/``, ``/MELODIES/``, ``/PALETTES/``, ``/MP3/`` or ``/SCRIPTS/``, in
    capital letters, followed by a name, which may lie in folders of its own. It
    has at most 8 segments, the folder included. A path is refused if it is no
    text or cannot be written as UTF-8, holds a control character or a backslash,
    has an empty segment (a double slash or a slash at its end), a ``.`` or ``..``
    segment, or two dots in a row anywhere. The message of ``ValueError`` never
    holds the path.
    """
    checked = _is_text_for_the_wire(path, "a path")
    if _has_control_character(checked):
        raise ValueError("a path must not hold a control character")
    if "\\" in checked:
        raise ValueError("a path must not hold a backslash")
    if checked in _DOWNLOAD_FILES:
        return checked
    folder = next((f for f in _DOWNLOAD_FOLDERS if checked.startswith(f + "/")), None)
    if folder is None:
        raise ValueError(
            "a path must be /apploop.json, /radio.json or start with one of "
            + ", ".join(folder + "/" for folder in _DOWNLOAD_FOLDERS)
        )
    segments = checked.split("/")[1:]
    if len(segments) > _MAX_DOWNLOAD_SEGMENTS:
        raise ValueError(f"a path must have at most {_MAX_DOWNLOAD_SEGMENTS} segments")
    if "" in segments:
        raise ValueError("a path must not have an empty segment")
    if ".." in checked:
        raise ValueError("a path must not hold two dots in a row")
    if "." in segments:
        raise ValueError("a path must not have a . segment")
    return checked


def list_files(directory: str = "/ICONS") -> Operation[FileList]:
    """Read the files of the folder ``directory`` and the storage in use.

    The query always holds ``dir``, also for the default ``/ICONS``. Any folder
    can be listed, as the clock answers one that does not exist, or that is a
    file, with an empty list. A folder that holds ``..`` is refused by the clock
    as well. The files of a folder inside the listed one are not reported, and
    the order of the files is not specified. A folder may be written with or
    without the slash at its start. The answer must hold a list of files,
    otherwise ``InvalidResponseError`` is raised.

    ``ValueError`` is raised for a ``directory`` that is no text or cannot be
    written as UTF-8, or that holds a control character, a backslash or a ``..``
    segment; the message never holds the folder. Everything else is left to the
    clock.
    """
    return Operation(
        method="GET",
        path=_PATH,
        query={"dir": check_listed_folder(directory)},
        parse=model_parser(FileList),
    )


def upload_file(
    data: bytes | bytearray | memoryview, directory: str, filename: str
) -> Operation[None]:
    """Upload ``data`` as the file ``filename`` in the folder ``directory``.

    ``directory`` is exactly ``/ICONS``, ``/MELODIES``, ``/PALETTES`` or ``/MP3``.
    The query holds it as ``dir``, and the body is multipart with one file in the
    field ``file`` that is called ``filename`` and has the type
    ``application/octet-stream``. A file of that name is replaced. The body is
    built in memory: while it is sent, ``bytes`` are held twice and ``bytearray``
    and ``memoryview`` data three times, as they are copied first.

    ``ValueError`` is raised for a ``directory`` that is not one of the four, for
    a ``filename`` that ``check_file_name`` refuses, and for ``data`` that is no
    ``bytes``, ``bytearray`` or ``memoryview``. The messages never hold the
    values. Nothing about the content is checked here and the size is not
    limited: the clock refuses what does not fit the folder with 415, and a body
    that is too large with 413.
    """
    checked_directory = check_asset_folder(directory)
    checked_name = check_file_name(filename, checked_directory)
    if not isinstance(data, bytes | bytearray | memoryview):
        raise ValueError(  # noqa: TRY004
            f"data must be bytes, not {type(data).__name__}"
        )
    return Operation(
        method="POST",
        path=_PATH,
        query={"dir": checked_directory},
        files=(FilePart(_FIELD, checked_name, bytes(data), _CONTENT_TYPE),),
        parse=parse_ok,
        body_limit=BodyLimit.NONE,
    )


def delete_file(path: str) -> Operation[None]:
    """Delete the file at ``path``, which is ``/FOLDER/name``.

    The folder is exactly ``/ICONS``, ``/MELODIES``, ``/PALETTES`` or ``/MP3`` and
    the name is checked as ``check_file_name`` does for that folder, so a path with
    more folders, a ``..`` or an empty name is refused. The query holds the path
    as ``path``, the request has no body, and it is a real ``DELETE``.

    ``ValueError`` is raised for a ``path`` that is refused; the message never
    holds the path. A file that does not exist is answered with 404 and raised as
    ``NotFoundError``, so a delete is not idempotent. Deleting an icon also
    removes its link to the icon hub, according to the upstream documentation.
    """
    return Operation(
        method="DELETE",
        path=_PATH,
        query={"path": check_file_path(path)},
        parse=parse_ok,
    )


def download_file(path: str) -> Operation[bytes]:
    """Download the file at ``path`` and return its content as ``bytes``.

    ``path`` is checked by ``check_download_path``: ``/apploop.json``,
    ``/radio.json``, or a file below ``/ICONS/``, ``/MELODIES/``, ``/PALETTES/``,
    ``/MP3/`` or ``/SCRIPTS/``, which may lie in folders of its own. Every segment
    is encoded, so a character such as ``?``, ``#`` or ``%`` is part of a name and
    never ends the path. The request is a ``GET`` without a body and a query, and
    asks for the content as it is stored with ``Accept-Encoding: identity``. The
    whole file is read into memory, and no size limit applies. The content is
    never read as JSON or text, whatever its type, and an empty file is a valid
    answer.

    ``ValueError`` is raised for a ``path`` that is refused; the message never
    holds the path. A file that does not exist, and a folder, are answered with 404
    and raised as ``NotFoundError``.
    """
    checked = check_download_path(path)
    encoded = "/".join(quote_segment(segment) for segment in checked.split("/")[1:])
    return Operation(
        method="GET",
        path="/" + encoded,
        headers={"Accept-Encoding": "identity"},
        parse=parse_bytes,
    )
