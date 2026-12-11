"""The files that the clock stores: icons, melodies, palettes and MP3 files."""

from awtrixng.models.base import ResponseModel


class StoredFile(ResponseModel):
    """A file in a folder of the clock, as the list of files reports it.

    ``name`` is the name of the file alone, without its folder, and ``size`` its
    size in bytes. A folder that lies inside the listed one is not reported, only
    files are, as seen on ``awtrix-linux``. A missing key and ``null`` both give
    ``None``; ``model_fields_set`` tells them apart.
    """

    name: str | None = None
    size: int | None = None


class FileList(ResponseModel):
    """The files of one folder of the clock and the storage that they share.

    ``used_bytes`` and ``total_bytes`` count the whole storage of the clock, not
    only the listed folder. ``files`` is required, so that an unrelated answer
    never reads as an empty list. The order of the files is not specified: the
    list of ``awtrix-linux`` was neither sorted by name nor by size, and the
    upstream documentation leaves the order open. A missing key and ``null`` both
    give ``None`` for the other fields; ``model_fields_set`` tells them apart.
    """

    files: list[StoredFile]
    used_bytes: int | None = None
    total_bytes: int | None = None
