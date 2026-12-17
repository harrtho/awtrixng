"""The plan that reads a clock into a ``Backup``. Nothing here does I/O."""

import json
from collections import Counter
from collections.abc import Collection, Iterator
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _library_version
from typing import Any, Final

from pydantic import SecretStr

from awtrixng._backup_format import (
    MAX_ENTRIES,
    MAX_ENTRY_BYTES,
    MAX_TOTAL_BYTES,
    is_file_name,
    is_script_name,
    is_sound_name,
)
from awtrixng._backup_plan import (
    Plan,
    check_kinds,
    is_app_name,
    is_sendable_text,
    printable,
    scripts_unavailable,
)
from awtrixng._requests.apps import list_apps
from awtrixng._requests.audio import get_stations
from awtrixng._requests.base import encode_json
from awtrixng._requests.capabilities import get_capabilities
from awtrixng._requests.device import get_version
from awtrixng._requests.files import download_file, list_files
from awtrixng._requests.icons import list_icon_origins
from awtrixng._requests.scripts import (
    get_script_config,
    get_script_data,
    get_script_source,
    list_script_sounds,
)
from awtrixng._requests.settings import get_settings, update_settings
from awtrixng._requests.system import get_system, update_system
from awtrixng.backup import Backup
from awtrixng.exceptions import (
    ConflictError,
    InvalidResponseError,
    NotFoundError,
    UnavailableError,
    UnsupportedFeatureError,
)
from awtrixng.models.backup import BackupKind, BackupSkipped, BackupWarning
from awtrixng.models.capabilities import Capabilities
from awtrixng.models.system import SystemConfig, SystemUpdate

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
        self.contains_secrets = False
        self.skipped: list[BackupSkipped] = []
        self._warnings: Counter[tuple[BackupKind, str]] = Counter()

    def skip(self, kind: BackupKind, reason: str) -> None:
        self.skipped.append(BackupSkipped(kind=kind, reason=reason))

    def warn(self, kind: BackupKind, code: str) -> None:
        self._warnings[(kind, code)] += 1

    def merge_warnings(self, other: "_Collection") -> None:
        """Take over the warnings of ``other``."""
        self._warnings.update(other._warnings)

    def add_group(self, kind: BackupKind, group: dict[str, bytes]) -> bool:
        """Keep the entries of one item together, or none of them.

        An item whose entries do not all fit within the limits of a backup, such as
        a script, is left out as a whole and counted as one ``too_large`` warning,
        so that no item is kept with parts missing.
        """
        size = sum(len(content) for content in group.values())
        if (
            any(len(content) > MAX_ENTRY_BYTES for content in group.values())
            or len(self.files) + len(group) > MAX_ENTRIES
            or self.total + size > MAX_TOTAL_BYTES
        ):
            self.warn(kind, "too_large")
            return False
        self.files.update(group)
        self.total += size
        return True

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


# The fields of the system configuration that hold a secret.
_SECRETS: Final = ("wifi_pass", "mqtt_pass", "auth_pass", "script_host_key")


def _system_update(
    config: SystemConfig, include_secrets: bool
) -> tuple[SystemUpdate | None, int]:
    """Return the update that sets what the clock sent, and the fields left out.

    A field is left out if it is ``None``, if it is a secret and ``include_secrets``
    is false (whatever the clock sent), if it is an empty secret, which the clock
    ignores, if it is an empty ``wifi_ssid``, which the clock refuses, if it is a
    ``script_host_key`` without a ``script_host``, which the clock ignores, or if
    ``SystemUpdate`` refuses its value. The number of fields that were left out
    because of their value is the second result, and nothing about them is kept.
    The update is ``None`` if nothing is left.
    """
    values: dict[str, object] = {}
    for name in config.model_fields_set:
        if name not in SystemUpdate.model_fields:
            continue
        value = getattr(config, name)
        if value is None:
            continue
        if name in _SECRETS and (
            not include_secrets
            or not isinstance(value, SecretStr)
            or not value.get_secret_value()
        ):
            continue
        if name == "wifi_ssid" and not value:
            continue
        if name == "script_host_key" and not config.script_host:
            continue
        values[name] = value
    refused = 0
    accepted: dict[str, object] = {}
    for name, value in values.items():
        try:
            SystemUpdate.model_validate({name: value}, by_name=True)
        except ValueError:
            refused += 1
        else:
            accepted[name] = value
    if not accepted:
        return None, refused
    return SystemUpdate.model_validate(accepted, by_name=True), refused


def _collect_system(found: _Collection) -> Plan[None]:
    """Read the configuration of the system, with the secrets only if they are asked for."""
    config = yield get_system(include_secrets=found.include_secrets)
    update, refused = _system_update(config, found.include_secrets)
    for _ in range(refused):
        found.warn("system", "value_not_portable")
    body: object | None = None
    if update is not None:
        try:
            body = update_system(update).json_body
        except ValueError:
            pass
    if body is None:
        found.skip("system", "unreadable")
        return
    found.add("system", "system.json", encode_json(body))
    found.contains_secrets = any(
        isinstance(getattr(update, name, None), SecretStr) for name in _SECRETS
    )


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


def _read_script(name: str) -> Plan[tuple[dict[str, bytes], int]]:
    """Read one script, and return its entries and the number of sounds left out.

    The settings and the data are left out if there are none.
    """
    entries: dict[str, bytes] = {}
    source: str = yield get_script_source(name)
    entries[f"scripts/{name}/source.ax"] = source.encode()
    config = yield get_script_config(name)
    values = {field.key: field.value for field in config.fields}
    if values:
        entries[f"scripts/{name}/config.json"] = encode_json(values)
    data = yield get_script_data(name)
    if data:
        entries[f"scripts/{name}/data.json"] = encode_json(data)
    sounds = yield list_script_sounds(name)
    left_out = 0
    for sound in sounds.files:
        if not isinstance(sound.name, str) or not is_sound_name(sound.name):
            left_out += 1
            continue
        entries[f"scripts/{name}/sounds/{sound.name}"] = yield download_file(
            f"/SCRIPTS/{name}/{sound.name}"
        )
    return entries, left_out


def _collect_scripts(found: _Collection) -> Plan[None]:
    """Read the scripts with their source, settings, data and sounds.

    A script that is stored with an error is read all the same, so that it can be
    put back as it was. Scripts that the clock cannot give, as its scripts run on
    a script host or it has no scripting, make the whole kind a skipped one.
    """
    apps = yield list_apps()
    gathered = _Collection(found.include_secrets, found.capabilities)
    groups: list[dict[str, bytes]] = []
    for app in apps:
        if app.origin != "script":
            continue
        if not is_script_name(app.name):
            gathered.warn("scripts", "name_not_portable")
            continue
        outcome: tuple[dict[str, bytes], int] | None = None
        code = ""
        try:
            outcome = yield from _read_script(app.name)
        except NotFoundError:
            code = "file_vanished"
        except InvalidResponseError:
            code = "script_unreadable"
        except (UnavailableError, ConflictError) as error:
            if scripts_unavailable(error):
                found.skip("scripts", "unavailable")
                return
            code = "script_unreadable"
        if outcome is None:
            gathered.warn("scripts", code)
            continue
        entries, left_out = outcome
        for _ in range(left_out):
            gathered.warn("scripts", "name_not_portable")
        if app.error is not None:
            gathered.warn("scripts", "script_error")
        groups.append(entries)
    for group in groups:
        found.add_group("scripts", group)
    found.merge_warnings(gathered)


def _names_of(value: object) -> list[object] | None:
    return value if isinstance(value, list) else None


def _collect_app_order(found: _Collection) -> Plan[None]:
    """Read the order of the apps and the apps that are switched off.

    The file does not exist until an order or a switch has been saved, which is
    no error. A name that this library cannot send again is counted as a warning.
    """
    missing = False
    content = b""
    try:
        content = yield download_file("/apploop.json")
    except NotFoundError:
        missing = True
    if missing:
        return
    document: object = None
    try:
        document = json.loads(content)
    except ValueError:
        pass
    order = _names_of(document.get("order")) if isinstance(document, dict) else None
    disabled = (
        _names_of(document.get("disabled")) if isinstance(document, dict) else None
    )
    if order is None or disabled is None:
        found.skip("app_order", "unreadable")
        return
    kept: dict[str, list[str]] = {"order": [], "disabled": []}
    for key, names in (("order", order), ("disabled", disabled)):
        for name in names:
            if isinstance(name, str) and is_app_name(name):
                kept[key].append(name)
            else:
                found.warn("app_order", "name_not_portable")
    if kept["order"] or kept["disabled"]:
        found.add("app_order", "apploop.json", encode_json(kept))


def _collect_radio_stations(found: _Collection) -> Plan[None]:
    """Read the radio stations, on the platforms that have them.

    The address of a stream can hold a token, so it is kept as a secret of the
    clock would be: in the backup, and in no message or log.
    """
    unsupported = False
    stations = []
    try:
        stations = yield get_stations()
    except UnsupportedFeatureError:
        unsupported = True
    if unsupported:
        found.skip("radio_stations", "unsupported")
        return
    kept = []
    for station in stations:
        if is_sendable_text(station.name, station.url):
            kept.append({"name": station.name, "url": station.url})
        else:
            found.warn("radio_stations", "name_not_portable")
    if kept:
        found.add("radio_stations", "radio.json", encode_json({"stations": kept}))


_COLLECTORS = {
    "system": _collect_system,
    "app_order": _collect_app_order,
    "radio_stations": _collect_radio_stations,
    "scripts": _collect_scripts,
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
        contains_secrets=found.contains_secrets,
        skipped=found.skipped,
        warnings=found.warnings,
    )
