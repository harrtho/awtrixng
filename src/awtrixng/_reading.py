"""The read of a file that a caller passes, with the same error on every system."""

import errno
import os
from pathlib import Path


def read_file(path: Path, limit: int | None = None) -> bytes:
    """Return the data of ``path``, all of it or at most ``limit`` bytes.

    The file is opened, read and closed here, so that no handle stays open. A
    folder raises ``IsADirectoryError`` on every system: Windows refuses to open
    a folder with ``PermissionError``, which becomes ``IsADirectoryError`` with
    the path, as the system error holds it. The folder is checked only after
    such an error, so a successful read costs no extra look at the file system,
    and Linux keeps its native ``IsADirectoryError``. Every other ``OSError`` of
    the read is passed on unchanged, also when the check of the folder fails.
    """
    try:
        with path.open("rb") as file:
            return file.read() if limit is None else file.read(limit)
    except PermissionError as error:
        try:
            folder = path.is_dir()
        except OSError:
            # Python 3.11 and 3.12 raise the error of the stat, which would hide
            # the error of the read.
            folder = False
        if folder:
            raise IsADirectoryError(
                errno.EISDIR, os.strerror(errno.EISDIR), error.filename
            ) from None
        raise
