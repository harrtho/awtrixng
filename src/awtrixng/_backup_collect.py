"""The plan that reads a clock into a ``Backup``. Nothing here does I/O."""

from collections import Counter
from collections.abc import Collection, Iterator
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _library_version
from typing import Any

from awtrixng._backup_format import (
    MAX_ENTRIES,
    MAX_ENTRY_BYTES,
    MAX_TOTAL_BYTES,
    is_file_name,
)
from awtrixng._backup_plan import Plan, check_kinds, printable
from awtrixng._requests.base import encode_json
from awtrixng._requests.capabilities import get_capabilities
from awtrixng._requests.device import get_version
from awtrixng._requests.files import download_file, list_files
from awtrixng._requests.icons import list_icon_origins
from awtrixng._requests.settings import get_settings, update_settings
from awtrixng.backup import Backup
from awtrixng.exceptions import (
    ConflictError,
    NotFoundError,
    UnavailableError,
    UnsupportedFeatureError,
)
from awtrixng.models.backup import BackupKind, BackupSkipped, BackupWarning
from awtrixng.models.capabilities import Capabilities

# The order in which the kinds are read and written.
_ORDER: tuple[BackupKind, ...] = (
    "settings",
    "system",
    "app_order",
    "radio_stations",
    "icons",
    "icon_origins",
    "melodies",
    "palettes",
    "mp3",
    "scripts",
)


def _installed_version() -> str:
    """Return the version of this library, or ``"unknown"`` if it is not installed."""
    try:
        return printable(_library_version("awtrixng"))
    except PackageNotFoundError:
        return "unknown"


def _now() -> datetime:
    """Return the time of the backup. Tests replace this."""
    return datetime.now(UTC)


class _Collection:
    """What has been read so far: the entries, the kinds left out and the notes."""

    def __init__(self, include_secrets: bool, capabilities: Capabilities) -> None:
        self.include_secrets = include_secrets
        self.capabilities = capabilities
        self.files: dict[str, bytes] = {}
        self.total = 0
        self.skipped: list[BackupSkipped] = []
        self._warnings: Counter[tuple[BackupKind, str]] = Counter()

    def skip(self, kind: BackupKind, reason: str) -> None:
        self.skipped.append(BackupSkipped(kind=kind, reason=reason))

    def warn(self, kind: BackupKind, code: str) -> None:
        self._warnings[(kind, code)] += 1

    def add(self, kind: BackupKind, name: str, content: bytes) -> bool:
        """Keep an entry, unless a limit of a backup is reached, and tell whether it was kept.

        A file that does not fit is counted as a warning, never named.
        """
        if (
            len(content) > MAX_ENTRY_BYTES
            or len(self.files) >= MAX_ENTRIES
            or self.total + len(content) > MAX_TOTAL_BYTES
        ):
            self.warn(kind, "too_large")
            return False
        self.files[name] = content
        self.total += len(content)
        return True

    @property
    def warnings(self) -> Iterator[BackupWarning]:
        for (kind, code), count in self._warnings.items():
            yield BackupWarning(kind=kind, code=code, count=count)


def _collect_settings(found: _Collection) -> Plan[None]:
    """Read the settings, in the form in which the clock takes them back."""
    settings = yield get_settings()
    body: object | None = None
    try:
        body = update_settings(settings.to_update()).json_body
    except ValueError:
        # A value that this version of the library cannot send again. The
        # message names a field and may not be kept, as it could hold a value.
        pass
    if body is None:
        found.skip("settings", "unreadable")
        return
    found.add("settings", "settings.json", encode_json(body))


# What a clock answers for a route that it does not have or cannot serve now.
_UNAVAILABLE = (NotFoundError, UnavailableError, ConflictError, UnsupportedFeatureError)


def _collect_folder(found: _Collection, kind: BackupKind, folder: str) -> Plan[None]:
    """Read every file of one of the four folders of assets.

    A name that this library cannot send again is counted as a warning, and so is
    a file that was listed and is gone when it is read.
    """
    skipped = False
    try:
        listing = yield list_files(f"/{folder}")
    except _UNAVAILABLE:
        skipped = True
    if skipped:
        found.skip(kind, "unavailable")
        return
    for entry in listing.files:
        name = entry.name
        if not isinstance(name, str) or not is_file_name(name, folder):
            found.warn(kind, "name_not_portable")
            continue
        if entry.size is not None and entry.size > MAX_ENTRY_BYTES:
            found.warn(kind, "too_large")
            continue
        vanished = False
        content = b""
        try:
            content = yield download_file(f"/{folder}/{name}")
        except NotFoundError:
            vanished = True
        if vanished:
            found.warn(kind, "file_vanished")
        else:
            found.add(kind, f"{folder}/{name}", content)


def _collect_icons(found: _Collection) -> Plan[None]:
    yield from _collect_folder(found, "icons", "ICONS")


def _collect_melodies(found: _Collection) -> Plan[None]:
    yield from _collect_folder(found, "melodies", "MELODIES")


def _collect_palettes(found: _Collection) -> Plan[None]:
    yield from _collect_folder(found, "palettes", "PALETTES")


def _collect_mp3(found: _Collection) -> Plan[None]:
    yield from _collect_folder(found, "mp3", "MP3")


def _collect_icon_origins(found: _Collection) -> Plan[None]:
    """Read the links of the icons to their hubs, as they are stored.

    The checksum is the stored one, which can be stale: it is not computed again.
    """
    origins = yield list_icon_origins()
    links = [
        {
            "name": origin.name,
            "hub": origin.hub,
            "slug": origin.slug,
            "sha256": origin.sha256,
        }
        for origin in origins
        if all(
            isinstance(value, str)
            for value in (origin.name, origin.hub, origin.slug, origin.sha256)
        )
    ]
    if links:
        found.add("icon_origins", "icon-origins.json", encode_json(links))


_COLLECTORS = {
    "settings": _collect_settings,
    "icons": _collect_icons,
    "icon_origins": _collect_icon_origins,
    "melodies": _collect_melodies,
    "palettes": _collect_palettes,
    "mp3": _collect_mp3,
}


def plan_create_backup(
    *, include_secrets: bool, kinds: Collection[str] | None
) -> Plan[Backup]:
    """Return the plan that reads the kinds of a backup, after checking the arguments.

    ``ValueError`` is raised at once, before anything is read, for an
    ``include_secrets`` that is no ``bool`` and for ``kinds`` that is not valid.
    """
    if not isinstance(include_secrets, bool):
        raise ValueError("include_secrets must be a bool")  # noqa: TRY004
    return _create(include_secrets, check_kinds(kinds))


def _create(include_secrets: bool, wanted: frozenset[str]) -> Plan[Backup]:
    capabilities = yield get_capabilities()
    firmware = printable((yield get_version()))
    platform = printable(capabilities.platform.id)
    found = _Collection(include_secrets, capabilities)
    for kind in _ORDER:
        collector: Any = _COLLECTORS.get(kind)
        if kind in wanted and collector is not None:
            yield from collector(found)
    return Backup(
        found.files,
        created_at=_now(),
        library_version=_installed_version(),
        platform=platform,
        firmware_version=firmware,
        contains_secrets=False,
        skipped=found.skipped,
        warnings=found.warnings,
    )
