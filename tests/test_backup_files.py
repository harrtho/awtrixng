"""Tests of ``Backup.save`` and ``Backup.load`` on a temporary folder."""

import errno
import os
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any, Self

import pytest

import awtrixng._backup_format as fmt
import awtrixng.backup as backup_module
from awtrixng import Backup, BackupError, BackupFormatError
from tests.backup_archives import a_backup
from tests.windows_open import refuse_folders_as_on_windows

_MARK = "FILEMARK-5531-ks"
_FILES = {"system.json": b'{"wifiPass":"secret"}', "ICONS/a.gif": b"GIF89a"}
_posix = pytest.mark.skipif(
    sys.platform == "win32", reason="the rights of a file are those of Unix"
)


def _everything(error: BaseException) -> str:
    return f"{error!s} {error!r} {error.args!r} {getattr(error, 'filename', '')}"


def _left_over(folder: Path) -> list[str]:
    return sorted(entry.name for entry in folder.iterdir())


@_posix
def test_the_file_has_the_rights_of_its_owner_only(tmp_path: Path) -> None:
    previous = os.umask(0)
    try:
        a_backup(_FILES).save(tmp_path / "backup.zip")
    finally:
        os.umask(previous)

    assert stat.S_IMODE((tmp_path / "backup.zip").stat().st_mode) == 0o600
    assert _left_over(tmp_path) == ["backup.zip"]


def test_a_saved_backup_is_loaded_again(tmp_path: Path) -> None:
    backup = a_backup(_FILES, contains_secrets=True)
    backup.save(tmp_path / "backup.zip")

    assert Backup.load(tmp_path / "backup.zip") == backup
    assert Backup.load(str(tmp_path / "backup.zip")) == backup
    assert (tmp_path / "backup.zip").read_bytes() == backup.to_bytes()


def test_an_existing_file_is_kept_without_overwrite(tmp_path: Path) -> None:
    target = tmp_path / f"{_MARK}.zip"
    target.write_bytes(b"old")

    with pytest.raises(FileExistsError) as caught:
        a_backup(_FILES).save(target)

    assert _MARK not in _everything(caught.value)
    assert target.read_bytes() == b"old"
    assert _left_over(tmp_path) == [target.name]


@_posix
def test_an_existing_file_is_replaced_with_overwrite_and_closed_up(
    tmp_path: Path,
) -> None:
    target = tmp_path / "backup.zip"
    target.write_bytes(b"old")
    target.chmod(0o644)

    a_backup(_FILES).save(target, overwrite=True)

    assert Backup.load(target) == a_backup(_FILES)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert _left_over(tmp_path) == ["backup.zip"]


@pytest.mark.parametrize("overwrite", [False, True])
@pytest.mark.skipif(sys.platform == "win32", reason="links need rights on Windows")
def test_a_link_is_never_followed_or_replaced(tmp_path: Path, overwrite: bool) -> None:
    real = tmp_path / f"{_MARK}-real.zip"
    real.write_bytes(b"real")
    (tmp_path / "link.zip").symlink_to(real)

    with pytest.raises(BackupError) as caught:
        a_backup(_FILES).save(tmp_path / "link.zip", overwrite=overwrite)

    assert _MARK not in _everything(caught.value)
    assert real.read_bytes() == b"real"
    assert (tmp_path / "link.zip").is_symlink()
    assert _left_over(tmp_path) == [real.name, "link.zip"]


@pytest.mark.parametrize("overwrite", [False, True])
@pytest.mark.skipif(sys.platform == "win32", reason="links need rights on Windows")
def test_a_link_to_nothing_is_refused(tmp_path: Path, overwrite: bool) -> None:
    (tmp_path / "link.zip").symlink_to(tmp_path / "nothing")

    with pytest.raises(BackupError):
        a_backup(_FILES).save(tmp_path / "link.zip", overwrite=overwrite)

    assert not (tmp_path / "nothing").exists()


@pytest.mark.parametrize("overwrite", [False, True])
def test_a_folder_is_not_replaced(tmp_path: Path, overwrite: bool) -> None:
    (tmp_path / "folder").mkdir()

    with pytest.raises(OSError, match=r"\[Errno") as caught:
        a_backup(_FILES).save(tmp_path / "folder", overwrite=overwrite)

    assert "folder" not in str(caught.value)
    assert _left_over(tmp_path) == ["folder"]


def test_a_missing_folder_raises_without_its_name(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError) as caught:
        a_backup(_FILES).save(tmp_path / _MARK / "backup.zip")

    assert _MARK not in _everything(caught.value)


@pytest.mark.parametrize("overwrite", [False, True])
def test_a_failure_of_the_disk_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, overwrite: bool
) -> None:
    target = tmp_path / "backup.zip"
    target.write_bytes(b"old")

    def fail(descriptor: int) -> None:
        raise OSError(errno.EIO, "disk")

    monkeypatch.setattr(os, "fsync", fail)
    with pytest.raises(OSError, match="Input/output error"):
        a_backup(_FILES).save(target, overwrite=overwrite)

    assert target.read_bytes() == b"old"
    assert _left_over(tmp_path) == ["backup.zip"]


def test_a_failure_to_move_the_file_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*arguments: Any) -> None:
        raise PermissionError(errno.EACCES, "no", str(tmp_path / _MARK))

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(PermissionError) as caught:
        a_backup(_FILES).save(tmp_path / "backup.zip", overwrite=True)

    assert _MARK not in _everything(caught.value)
    assert _left_over(tmp_path) == []


@pytest.mark.parametrize("overwrite", [False, True])
def test_a_temporary_file_that_cannot_be_opened_is_closed_and_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, overwrite: bool
) -> None:
    handles: list[int] = []
    closed: list[int] = []
    real_mkstemp = tempfile.mkstemp
    real_close = os.close

    def making(*args: Any, **kwargs: Any) -> tuple[int, str]:
        handle, name = real_mkstemp(*args, **kwargs)
        handles.append(handle)
        return handle, name

    def closing(descriptor: int) -> None:
        closed.append(descriptor)
        real_close(descriptor)

    def refusing(*args: Any, **kwargs: Any) -> Any:
        raise PermissionError(errno.EACCES, "no", str(tmp_path / _MARK))

    monkeypatch.setattr(tempfile, "mkstemp", making)
    monkeypatch.setattr(os, "close", closing)
    monkeypatch.setattr(os, "fdopen", refusing)
    with pytest.raises(PermissionError) as caught:
        a_backup(_FILES).save(tmp_path / "backup.zip", overwrite=overwrite)
    monkeypatch.undo()

    assert len(handles) == 1
    assert closed.count(handles[0]) == 1
    assert caught.value.errno == errno.EACCES
    assert _MARK not in _everything(caught.value)
    assert _left_over(tmp_path) == []


def test_a_file_system_without_links_still_saves_and_still_keeps_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_links(*arguments: Any) -> None:
        raise OSError(errno.EPERM, "no links")

    monkeypatch.setattr(os, "link", no_links)
    a_backup(_FILES).save(tmp_path / "backup.zip")

    assert Backup.load(tmp_path / "backup.zip") == a_backup(_FILES)
    with pytest.raises(FileExistsError):
        a_backup().save(tmp_path / "backup.zip")
    assert Backup.load(tmp_path / "backup.zip") == a_backup(_FILES)
    assert _left_over(tmp_path) == ["backup.zip"]


@pytest.mark.parametrize("path", [5, None, b"backup.zip", ["a"], "", "/"])
def test_a_path_that_is_not_valid_is_refused(path: Any) -> None:
    with pytest.raises(ValueError, match="path"):
        a_backup(_FILES).save(path)
    with pytest.raises(ValueError, match="path"):
        Backup.load(path)


@pytest.mark.parametrize("overwrite", [1, None, "yes"])
def test_overwrite_must_be_a_bool(tmp_path: Path, overwrite: Any) -> None:
    with pytest.raises(ValueError, match="overwrite"):
        a_backup(_FILES).save(tmp_path / "backup.zip", overwrite=overwrite)

    assert _left_over(tmp_path) == []


def test_a_missing_file_raises_without_its_name(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError) as caught:
        Backup.load(tmp_path / f"{_MARK}.zip")

    assert _MARK not in _everything(caught.value)


def test_a_folder_is_not_read(tmp_path: Path) -> None:
    folder = tmp_path / _MARK
    folder.mkdir()

    with pytest.raises(IsADirectoryError) as caught:
        Backup.load(folder)

    assert caught.value.errno == errno.EISDIR
    assert _MARK not in _everything(caught.value)


def test_a_folder_refused_as_on_windows_raises_is_a_directory_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / _MARK
    folder.mkdir()
    refuse_folders_as_on_windows(monkeypatch)

    with pytest.raises(IsADirectoryError) as caught:
        Backup.load(folder)

    assert caught.value.errno == errno.EISDIR
    assert caught.value.__context__ is None
    assert _MARK not in _everything(caught.value)


@pytest.mark.skipif(sys.platform == "win32", reason="chmod does not lock a folder")
def test_a_folder_that_cannot_be_read_raises_is_a_directory_error(
    tmp_path: Path,
) -> None:
    folder = tmp_path / _MARK
    folder.mkdir()
    folder.chmod(0)

    try:
        if os.access(folder, os.R_OK):
            pytest.skip("the folder can be read by this user")
        with pytest.raises(IsADirectoryError) as caught:
            Backup.load(folder)
    finally:
        folder.chmod(0o700)

    assert caught.value.errno == errno.EISDIR
    assert _MARK not in _everything(caught.value)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_a_pipe_is_refused_without_waiting_for_it(tmp_path: Path) -> None:
    os.mkfifo(tmp_path / "pipe")

    with pytest.raises(BackupError, match="regular file"):
        Backup.load(tmp_path / "pipe")


def test_a_file_that_is_no_backup_is_refused(tmp_path: Path) -> None:
    (tmp_path / "other.zip").write_bytes(b"not a backup")

    with pytest.raises(BackupFormatError) as caught:
        Backup.load(tmp_path / "other.zip")

    assert caught.value.reason == "not_an_archive"


def test_a_file_above_the_limit_is_refused_and_not_read_in_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "big.zip").write_bytes(bytes(10_000))
    monkeypatch.setattr(backup_module, "MAX_ARCHIVE_BYTES", 100)
    monkeypatch.setattr(fmt, "MAX_ARCHIVE_BYTES", 100)
    read: list[int] = []
    real = os.fdopen

    class Spy:
        def __init__(self, stream: Any) -> None:
            self.stream = stream

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc_info: object) -> None:
            self.stream.close()

        def fileno(self) -> int:
            return int(self.stream.fileno())

        def read(self, size: int) -> bytes:
            read.append(size)
            return bytes(self.stream.read(size))

    monkeypatch.setattr(os, "fdopen", lambda *a, **k: Spy(real(*a, **k)))

    with pytest.raises(BackupFormatError) as caught:
        Backup.load(tmp_path / "big.zip")

    assert caught.value.reason == "too_large"
    assert read == [101]
