"""Builds the backup ZIP files of the tests.

A backup of the clock is a ZIP file without compression whose first entry is
``manifest.json``. The tests build theirs here and never read one of a clock.
This module is only for the tests and is not part of the library.
"""

import io
import json
import zipfile
from collections.abc import Iterable

_MANIFEST = {"app": "awtrix-ng", "backupFormat": 1}


def make_backup(
    entries: Iterable[tuple[str, bytes | str]] = (),
    *,
    manifest: object | None = _MANIFEST,
    manifest_first: bool = True,
    compressed: Iterable[str] = (),
) -> bytes:
    """Return a ZIP file with the ``entries``, which are pairs of a name and data.

    ``manifest`` is written as JSON as ``manifest.json``, first unless
    ``manifest_first`` is false, and is left out if it is ``None``. An entry whose
    name is in ``compressed`` is deflated, which the clock does not accept.
    """
    deflated = set(compressed)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        if manifest is not None and manifest_first:
            archive.writestr("manifest.json", json.dumps(manifest))
        for name, data in entries:
            archive.writestr(
                name,
                data,
                compress_type=zipfile.ZIP_DEFLATED
                if name in deflated
                else zipfile.ZIP_STORED,
            )
        if manifest is not None and not manifest_first:
            archive.writestr("manifest.json", json.dumps(manifest))
    return output.getvalue()
