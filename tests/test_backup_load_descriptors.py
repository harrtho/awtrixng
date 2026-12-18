"""Tests of the descriptors that ``Backup.load`` opens and closes."""

import errno
import gc
import os
from pathlib import Path
from typing import Any

import pytest

from awtrixng import Backup, BackupError
from tests.backup_archives import a_backup
from tests.backup_clock import BackupClock
from tests.clients import Connect, resolve

_MARK = "FDMARK-4417-qz"
_proc = pytest.mark.skipif(
    not os.path.isdir("/proc/self/fd"), reason="needs /proc/self/fd"
)


def _everything(error: BaseException) -> str:
    return f"{error!s} {error!r} {error.args!r} {getattr(error, 'filename', '')}"


def _open_descriptors() -> int:
    return len(os.listdir("/proc/self/fd"))


class _Recorder:
    """Wrap ``os.open`` and ``os.close`` and note the descriptors of one file."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, source: Path) -> None:
        self.opened: list[int] = []
        self.closed: list[int] = []
        real_open = os.open
        real_close = os.close

        def opening(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
            descriptor = real_open(path, flags, *args, **kwargs)
            if Path(path) == source:
                self.opened.append(descriptor)
            return descriptor

        def closing(descriptor: int) -> None:
            self.closed.append(descriptor)
            real_close(descriptor)

        monkeypatch.setattr(os, "open", opening)
        monkeypatch.setattr(os, "close", closing)


@_proc
def test_a_folder_leaves_no_descriptor_open(tmp_path: Path) -> None:
    gc.collect()
    before = _open_descriptors()
    for _ in range(20):
        with pytest.raises(IsADirectoryError):
            Backup.load(tmp_path)
    after = _open_descriptors()

    assert after == before


@_proc
@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_a_pipe_leaves_no_descriptor_open(tmp_path: Path) -> None:
    os.mkfifo(tmp_path / "pipe")

    gc.collect()
    before = _open_descriptors()
    for _ in range(20):
        with pytest.raises(BackupError, match="regular file"):
            Backup.load(tmp_path / "pipe")
    after = _open_descriptors()

    assert after == before


def test_a_descriptor_that_fdopen_refuses_is_closed_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "backup.zip"
    a_backup().save(source)
    recorder = _Recorder(monkeypatch, source)

    def refusing(*args: Any, **kwargs: Any) -> Any:
        raise IsADirectoryError(
            errno.EISDIR, "Is a directory", str(tmp_path / f"{_MARK}.zip")
        )

    monkeypatch.setattr(os, "fdopen", refusing)

    with pytest.raises(IsADirectoryError) as caught:
        Backup.load(source)
    monkeypatch.undo()

    assert len(recorder.opened) == 1
    assert recorder.closed.count(recorder.opened[0]) == 1
    assert caught.value.errno == errno.EISDIR
    assert _MARK not in _everything(caught.value)


def test_a_descriptor_is_not_closed_after_another_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "backup.zip"
    a_backup().save(source)
    recorder = _Recorder(monkeypatch, source)

    def failing(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("fdopen failed")

    monkeypatch.setattr(os, "fdopen", failing)

    try:
        with pytest.raises(RuntimeError, match="fdopen failed"):
            Backup.load(source)
        assert len(recorder.opened) == 1
        assert recorder.opened[0] not in recorder.closed
    finally:
        monkeypatch.undo()
        for descriptor in recorder.opened:
            if descriptor not in recorder.closed:
                os.close(descriptor)


@_proc
async def test_a_restore_from_a_folder_leaves_no_descriptor_open(
    connect: Connect, tmp_path: Path
) -> None:
    clock = BackupClock()
    driver = connect(clock)

    gc.collect()
    before = _open_descriptors()
    for _ in range(10):
        with pytest.raises(OSError):
            await resolve(
                driver.client.maintenance.restore_backup(tmp_path, dry_run=True)
            )
    after = _open_descriptors()

    assert after == before
    assert clock.requests == []
