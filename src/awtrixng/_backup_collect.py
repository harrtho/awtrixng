"""The plan that reads a clock into a ``Backup``. Nothing here does I/O."""

from collections import Counter
from collections.abc import Collection, Iterator
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _library_version
from typing import Any

from awtrixng._backup_plan import Plan, check_kinds, printable
from awtrixng._requests.base import encode_json
from awtrixng._requests.capabilities import get_capabilities
from awtrixng._requests.device import get_version
from awtrixng._requests.settings import get_settings, update_settings
from awtrixng.backup import Backup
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
        self.skipped: list[BackupSkipped] = []
        self._warnings: Counter[tuple[BackupKind, str]] = Counter()

    def skip(self, kind: BackupKind, reason: str) -> None:
        self.skipped.append(BackupSkipped(kind=kind, reason=reason))

    def warn(self, kind: BackupKind, code: str) -> None:
        self._warnings[(kind, code)] += 1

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
    found.files["settings.json"] = encode_json(body)


_COLLECTORS = {
    "settings": _collect_settings,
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
