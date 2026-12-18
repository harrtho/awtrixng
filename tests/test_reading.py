"""Tests for ``read_file``, the read of a file that a caller passes."""

import errno
import os
import sys
from pathlib import Path

import pytest

from awtrixng._reading import read_file
from tests.windows_folders import open_folders_as_on_windows


def test_a_file_is_read_completely(tmp_path: Path) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"a\r\nb\x1ac")

    assert read_file(path) == b"a\r\nb\x1ac"


def test_a_limit_is_honoured(tmp_path: Path) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"0123456789")

    assert read_file(path, 4) == b"0123"
    assert read_file(path, 20) == b"0123456789"


def test_a_folder_raises_is_a_directory_error(tmp_path: Path) -> None:
    with pytest.raises(IsADirectoryError) as caught:
        read_file(tmp_path)

    assert caught.value.errno == errno.EISDIR
    assert caught.value.filename == str(tmp_path)


def test_a_folder_refused_as_on_windows_raises_is_a_directory_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_folders_as_on_windows(monkeypatch)

    with pytest.raises(IsADirectoryError) as caught:
        read_file(tmp_path, 4)

    assert caught.value.errno == errno.EISDIR
    assert caught.value.strerror == os.strerror(errno.EISDIR)
    assert caught.value.filename == str(tmp_path)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


def test_a_refused_file_raises_the_same_permission_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"data")
    refused = PermissionError(errno.EACCES, "Permission denied", str(path))

    def refusing(self: Path, *args: object, **kwargs: object) -> None:
        raise refused

    monkeypatch.setattr(Path, "open", refusing)

    with pytest.raises(PermissionError) as caught:
        read_file(path)

    assert caught.value is refused


def test_a_failing_check_of_the_folder_keeps_the_error_of_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "data.bin"
    refused = PermissionError(errno.EACCES, "Permission denied", str(path))

    def refusing(self: Path, *args: object, **kwargs: object) -> None:
        raise refused

    def failing_check(self: Path) -> bool:
        # Python 3.11 and 3.12 raise the error of the stat here.
        raise PermissionError(errno.EACCES, "Permission denied", str(self))

    monkeypatch.setattr(Path, "open", refusing)
    monkeypatch.setattr(Path, "is_dir", failing_check)

    with pytest.raises(PermissionError) as caught:
        read_file(path)

    assert caught.value is refused
    assert caught.value.__context__ is None


def test_a_file_is_read_without_a_check_of_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"data")

    def unexpected(self: Path) -> bool:
        raise AssertionError("the read of a file looked for a folder")

    monkeypatch.setattr(Path, "is_dir", unexpected)

    assert read_file(path) == b"data"
    assert read_file(path, 2) == b"da"


@pytest.mark.skipif(sys.platform == "win32", reason="chmod does not lock a folder")
def test_a_folder_that_cannot_be_read_raises_is_a_directory_error(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "locked"
    folder.mkdir()
    folder.chmod(0)

    try:
        if os.access(folder, os.R_OK):
            pytest.skip("the folder can be read by this user")
        with pytest.raises(IsADirectoryError) as caught:
            read_file(folder)
    finally:
        folder.chmod(0o700)

    assert caught.value.errno == errno.EISDIR
    assert caught.value.filename == str(folder)
