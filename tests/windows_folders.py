"""A fake of the way that Windows refuses to open a folder as a file.

Windows raises ``PermissionError`` where Linux raises ``IsADirectoryError``, so
the tests that use this fake check the Windows behaviour on every system.
"""

import errno
from pathlib import Path
from typing import Any

import pytest


def open_folders_as_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make ``Path.open`` raise ``PermissionError`` for a folder, as Windows does.

    Every other path is opened as before.
    """
    original = Path.open

    def refusing(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.is_dir():
            raise PermissionError(errno.EACCES, "Permission denied", str(self))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refusing)
