"""A fake of ``os.open`` that refuses a folder as Windows does."""

import errno
import os
from pathlib import Path
from typing import Any

import pytest


def refuse_folders_as_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let ``os.open`` raise ``PermissionError`` with the path for a folder.

    Windows refuses to open a folder this way, where Linux raises
    ``IsADirectoryError``. Every other path is opened as before.
    """
    real = os.open

    def like_windows(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if Path(path).is_dir():
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", like_windows)
