"""The backup ZIP file of the clock, written from a backup of this library.

Nothing here does I/O. By the upstream description, the clock restores a ZIP
file that its web UI makes, with ``POST /api/v1/restore``. It reads the file in
one pass from the front: every entry is stored without compression and has its
sizes in its local header, and the first entry is ``manifest.json``, which
names the app ``awtrix-ng`` and the backup format 1. The other entries have
fixed names, such as ``config/settings.json`` and ``ICONS/<file>``.

The limits are those that the clock applies: 4 KiB for the manifest, 64 KiB for
each JSON entry of the settings, the configuration, the order of the apps and
the stations, and 16 KiB and 64 links for the links of the icons. The upstream
description names no limit for the whole file.
"""

import io
import json
import re
import stat
import zipfile
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Final

from pydantic import SecretStr

from awtrixng._backup_restore import Prepared, prepare
from awtrixng._requests.apps import set_app_order
from awtrixng._requests.audio import replace_stations
from awtrixng._requests.base import encode_json
from awtrixng._requests.settings import update_settings
from awtrixng._requests.system import update_system
from awtrixng.backup import Backup, FirmwareExport
from awtrixng.models.backup import BackupKind, BackupWarning

APP: Final = "awtrix-ng"
BACKUP_FORMAT: Final = 1
MANIFEST: Final = "manifest.json"
MAX_MANIFEST_BYTES: Final = 4096
# A JSON entry of the settings, the system configuration, the Wi-Fi, the order
# of the apps or the radio stations. The clock skips a larger one.
MAX_METADATA_BYTES: Final = 64 * 1024
MAX_ICON_ORIGINS_BYTES: Final = 16 * 1024
MAX_ICON_ORIGINS: Final = 64
# The clock refuses the whole file for an entry name of more bytes.
MAX_NAME_BYTES: Final = 512
WIFI: Final = "config/wifi.json"
SYSTEM: Final = "config/system.json"
SETTINGS: Final = "config/settings.json"
ICON_ORIGINS: Final = "config/icon-origins.json"
APP_LOOP: Final = "apploop.json"
RADIO: Final = "radio.json"
# The categories of the web UI, in the order in which it lists them.
CATEGORIES: Final = (
    "wifi",
    "settings",
    "icons",
    "melodies",
    "palettes",
    "mp3",
    "radio",
    "scripts",
    "apporder",
)
# The parts of a backup of the clock in the order of the web UI, and the
# category of the web UI that each of them belongs to.
_SECTIONS: Final = (
    ("apploop", "apporder"),
    ("wifi", "wifi"),
    ("system", "settings"),
    ("settings", "settings"),
    ("icons", "icons"),
    ("icon_origins", "icons"),
    ("melodies", "melodies"),
    ("palettes", "palettes"),
    ("mp3", "mp3"),
    ("radio", "radio"),
    ("scripts", "scripts"),
    ("sounds", "scripts"),
)
# The kinds of files of a backup, by their folder, which is the same in both
# formats.
_FOLDERS: Final[tuple[tuple[BackupKind, str], ...]] = (
    ("icons", "ICONS"),
    ("melodies", "MELODIES"),
    ("palettes", "PALETTES"),
    ("mp3", "MP3"),
)
# The values of a link that the clock takes: the name of an icon, the slug and
# the checksum. The address of the hub is checked by ``_is_hub``.
_LINKED_ICON: Final = re.compile(r"[A-Za-z0-9_-]{1,32}\.(?:gif|jpg)")
_SLUG: Final = re.compile(r"[a-z0-9_-]{1,32}")
_SHA256: Final = re.compile(r"[0-9a-f]{64}")
_HUB_SCHEME: Final = "https://"
_HUB_END: Final = "/icons/"
_HUB_HOST: Final = re.compile(r"[A-Za-z0-9.-]+")
_HUB_PORT: Final = re.compile(r"[0-9]{1,5}")
_HUB_PATH: Final = re.compile(r"[A-Za-z0-9/._-]+")
_HUB_REFUSED: Final = frozenset("@?#%\\")
# The keys of the system configuration that go into the file of the Wi-Fi, and
# those of the secrets that stay in the system configuration.
_WIFI_KEYS: Final = ("wifiSsid", "wifiPass")
_SYSTEM_SECRETS: Final = ("mqttPass", "authPass", "scriptHostKey")
# The same time and mode as the backup of this library, so that the same backup
# gives the same bytes.
_ENTRY_TIME: Final = (1980, 1, 1, 0, 0, 0)
_FILE_MODE: Final = (stat.S_IFREG | 0o600) << 16
_UNIX: Final = 3


def firmware_manifest(created_at: datetime, categories: Sequence[str]) -> bytes:
    """Return the manifest of a backup of the clock.

    It names the app, the backup format, the time of ``created_at`` in UTC and to
    the second, and the categories of the web UI that the file holds. It names no
    clock. ``ValueError`` is raised for a manifest of more than 4096 bytes, which
    the clock refuses.
    """
    document = {
        "app": APP,
        "backupFormat": BACKUP_FORMAT,
        "createdAt": created_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "categories": list(categories),
    }
    content = json.dumps(document, separators=(",", ":")).encode()
    if len(content) > MAX_MANIFEST_BYTES:
        raise ValueError("the manifest is larger than the clock takes")
    return content


def write_stored_archive(
    manifest: bytes, entries: Iterable[tuple[str, bytes]]
) -> bytes:
    """Return a ZIP archive of stored entries, with ``manifest`` as the first one.

    The entries follow in their order. Every entry has its sizes and its CRC-32
    in its local header, so no data descriptor, no extra field, a fixed time and
    the mode of a regular file with the rights ``0600``. ``ValueError`` is raised
    for a name that is empty, longer than 512 bytes, holds a NUL or a backslash,
    or is the name of the manifest or of an earlier entry. The message names the
    rule and never the name.
    """
    output = io.BytesIO()
    seen = {MANIFEST}
    # A seekable output, so that the sizes go into the local header.
    with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED) as archive:
        _add(archive, MANIFEST, manifest)
        for name, content in entries:
            if not name or len(name.encode()) > MAX_NAME_BYTES:
                raise ValueError("an entry name must be 1 to 512 bytes")
            # Checked before ``ZipInfo``, which cuts a name at a NUL and turns a
            # backslash into a slash on Windows, so the stored name would differ.
            if "\x00" in name or "\\" in name:
                raise ValueError("an entry name must not hold a NUL or a backslash")
            if name in seen:
                raise ValueError("an entry name must not come twice")
            seen.add(name)
            _add(archive, name, content)
    return output.getvalue()


def _add(archive: zipfile.ZipFile, name: str, content: bytes) -> None:
    info = zipfile.ZipInfo(name, _ENTRY_TIME)
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = _UNIX
    info.external_attr = _FILE_MODE
    archive.writestr(info, content)


@dataclass
class FirmwareMapping:
    """The entries of a backup of the clock, and what could not be mapped.

    ``entries`` are the entries after the manifest, in the order of the web UI,
    and ``categories`` the categories of the web UI that they belong to, in its
    order. ``warnings`` count what was left out, by kind and code, and name no
    entry. ``contains_secrets`` says that an entry holds a password or a key of
    the system configuration. ``repr`` shows no entry.
    """

    entries: list[tuple[str, bytes]] = field(default_factory=list, repr=False)
    categories: list[str] = field(default_factory=list)
    warnings: list[BackupWarning] = field(default_factory=list)
    contains_secrets: bool = False


class _Mapping:
    """The entries mapped so far, by part, and the warnings."""

    def __init__(self) -> None:
        self.parts: dict[str, list[tuple[str, bytes]]] = {
            part: [] for part, _ in _SECTIONS
        }
        self.warnings: Counter[tuple[BackupKind, str]] = Counter()
        self.contains_secrets = False

    def __repr__(self) -> str:
        return f"_Mapping(entries={sum(len(part) for part in self.parts.values())})"

    def warn(self, kind: BackupKind, code: str, count: int = 1) -> None:
        self.warnings[(kind, code)] += count

    def put(self, part: str, name: str, content: bytes) -> None:
        self.parts[part].append((name, content))

    def put_json(self, part: str, kind: BackupKind, name: str, content: bytes) -> bool:
        """Keep a JSON entry, unless it is larger than the clock takes, and say which.

        A larger one is left out and counted as the warning ``too_large``, as
        the clock would skip it.
        """
        if len(content) > MAX_METADATA_BYTES:
            self.warn(kind, "too_large")
            return False
        self.put(part, name, content)
        return True

    def result(self) -> FirmwareMapping:
        entries: list[tuple[str, bytes]] = []
        categories: list[str] = []
        for part, category in _SECTIONS:
            entries.extend(self.parts[part])
            if self.parts[part] and category not in categories:
                categories.append(category)
        return FirmwareMapping(
            entries=entries,
            categories=[name for name in CATEGORIES if name in categories],
            warnings=[
                BackupWarning(kind=kind, code=code, count=count)
                for (kind, code), count in self.warnings.items()
            ],
            contains_secrets=self.contains_secrets,
        )


def _map_settings(mapping: _Mapping, prepared: Prepared) -> None:
    """Map the settings to the body that ``PATCH /api/v1/settings`` would get.

    The clock takes the file as the whole settings: a key that it lacks goes
    back to its default.
    """
    if prepared.settings is None:
        return
    body = update_settings(prepared.settings).json_body
    mapping.put_json("settings", "settings", SETTINGS, encode_json(body))


def _map_app_order(mapping: _Mapping, prepared: Prepared) -> None:
    if prepared.app_order is None:
        return
    disabled, order = prepared.app_order
    body = set_app_order(disabled, order).json_body
    mapping.put_json("apploop", "app_order", APP_LOOP, encode_json(body))


def _map_stations(mapping: _Mapping, prepared: Prepared) -> None:
    """Map the stations to the list that replaces those of the clock."""
    if prepared.stations is None:
        return
    body = replace_stations(prepared.stations).json_body
    mapping.put_json("radio", "radio_stations", RADIO, encode_json(body))


def _map_files(mapping: _Mapping, prepared: Prepared, wanted: Collection[str]) -> None:
    """Map the files of the four folders, under the same names."""
    for kind, folder in _FOLDERS:
        if kind not in wanted:
            continue
        for name, content in prepared.files.get(kind, {}).items():
            mapping.put(kind, f"{folder}/{name}", content)


def _is_hub(hub: str) -> bool:
    """Tell whether the clock takes ``hub`` as the address of the hub of a link.

    That is an ``https://`` address of 16 to 240 printable ASCII characters
    that ends in ``/icons/``, with a host name, an optional port of 1 to 65535,
    and a path without empty or dot segments, and without user, query or
    fragment.
    """
    if (
        not 16 <= len(hub) <= 240
        or not hub.startswith(_HUB_SCHEME)
        or not hub.endswith(_HUB_END)
        or any(not 32 < ord(char) < 127 or char in _HUB_REFUSED for char in hub)
    ):
        return False
    slash = hub.find("/", len(_HUB_SCHEME))
    if slash <= len(_HUB_SCHEME):
        return False
    host, colon, port = hub[len(_HUB_SCHEME) : slash].partition(":")
    if (
        _HUB_HOST.fullmatch(host) is None
        or host[0] in ".-"
        or host[-1] in ".-"
        or ".." in host
    ):
        return False
    if colon and (_HUB_PORT.fullmatch(port) is None or not 0 < int(port) <= 65535):
        return False
    path = hub[slash:]
    return (
        _HUB_PATH.fullmatch(path) is not None
        and "//" not in path
        and "/../" not in path
        and "/./" not in path
    )


def _link_fault(link: dict[str, str], names: set[str]) -> str | None:
    """Return the code of the warning for a link that the clock refuses, or ``None``.

    A name that the clock cannot link, or the name of an icon in ``names``, the
    icons of the links kept so far, is ``name_not_portable``. A hub, a slug or a
    checksum that breaks the rules of the clock is ``invalid_link``.
    """
    if _LINKED_ICON.fullmatch(link["name"]) is None or link["name"] in names:
        return "name_not_portable"
    if (
        not _is_hub(link["hub"])
        or _SLUG.fullmatch(link["slug"]) is None
        or _SHA256.fullmatch(link["sha256"]) is None
    ):
        return "invalid_link"
    return None


def _map_icon_origins(mapping: _Mapping, prepared: Prepared) -> None:
    """Map the links of the icons to the one file of the clock that holds them all.

    The clock skips the whole file if one link breaks its rules or names an
    icon twice, so only such links are left out: a link with a name that the
    clock cannot link, or with the icon of a link that is kept, is counted as
    the warning ``name_not_portable``, and a link with a hub, a slug or a
    checksum that breaks the rules of the clock as the warning
    ``invalid_link``. The clock also skips the whole file if it is larger than
    16 KiB or holds more than 64 links, so the file of the links that are kept
    is then left out, and they are counted as the warning ``too_large``. A link
    to an icon that is not in the backup is kept: the clock keeps it if it has
    the icon and drops it otherwise.
    """
    links = prepared.origins
    if not links:
        return
    kept: list[dict[str, str]] = []
    names: set[str] = set()
    for link in links:
        fault = _link_fault(link, names)
        if fault is None:
            names.add(link["name"])
            kept.append(link)
        else:
            mapping.warn("icon_origins", fault)
    if not kept:
        return
    content = encode_json({"icons": kept})
    if len(kept) > MAX_ICON_ORIGINS or len(content) > MAX_ICON_ORIGINS_BYTES:
        mapping.warn("icon_origins", "too_large", len(kept))
    else:
        mapping.put("icon_origins", ICON_ORIGINS, content)


def _map_system(
    mapping: _Mapping, prepared: Prepared, wifi_password: SecretStr | None
) -> None:
    """Map the system configuration to the files of the system and of the Wi-Fi.

    The system file is the body that ``PUT /api/v1/system`` would get, without
    the name and the password of the Wi-Fi, which the clock takes from the file
    of the Wi-Fi only. That file is written only with a network name and a
    password, as a clock that gets a network without its password can no longer
    join any: the password is ``wifi_password`` if it is given, and else the one
    of the backup. Without one the file is left out and counted as the warning
    ``wifi_without_password``.

    The clock checks the system file merged into its own configuration and
    skips the whole file if the result breaks a rule that spans two keys. Two
    such rules can break with a backup without secrets, which holds no
    passwords and no key. A login that is switched on without a password is
    refused by a clock that has none yet, so ``authEnabled`` is then left out
    and counted as the warning ``login_without_password``; the name of the
    user is kept, as a name without a login that is switched on is taken. A
    script host without its key is refused by a clock that has no key, so
    ``scriptHost`` is then left out and counted as the warning
    ``script_host_without_key``.
    """
    if prepared.system is None:
        return
    sent = update_system(prepared.system).json_body
    # The body of a change of the system configuration is always an object.
    assert isinstance(sent, dict)
    body = dict(sent)
    ssid = body.pop("wifiSsid", None)
    stored = body.pop("wifiPass", None)
    if body.get("authEnabled") is True and not body.get("authPass"):
        del body["authEnabled"]
        mapping.warn("system", "login_without_password")
    if body.get("scriptHost") and not body.get("scriptHostKey"):
        del body["scriptHost"]
        mapping.warn("system", "script_host_without_key")
    if body and mapping.put_json("system", "system", SYSTEM, encode_json(body)):
        mapping.contains_secrets = any(key in body for key in _SYSTEM_SECRETS)
    if not isinstance(ssid, str) or not ssid:
        return
    password = wifi_password.get_secret_value() if wifi_password is not None else stored
    if not isinstance(password, str) or not password:
        mapping.warn("system", "wifi_without_password")
        return
    wifi = encode_json(dict(zip(_WIFI_KEYS, (ssid, password), strict=True)))
    if mapping.put_json("wifi", "system", WIFI, wifi):
        mapping.contains_secrets = True


def _map_scripts(mapping: _Mapping, prepared: Prepared) -> None:
    """Map every script to its source, its store and its sounds.

    The clock keeps the settings and the data of a script in one object, its
    store, so both go into ``SCRIPTS/<script>.store.json``, which is left out if
    both are empty. A key that is in both is taken from the settings, and
    every script with such a key is counted once as the warning
    ``store_key_conflict``. A script without a source
    cannot run on the clock, so it is left out with all its parts and counted
    as the warning ``script_without_source``. The sounds follow all scripts, as
    in the backup of the web UI.
    """
    for name, script in prepared.scripts.items():
        if script.source is None:
            mapping.warn("scripts", "script_without_source")
            continue
        mapping.put("scripts", f"SCRIPTS/{name}.ax", script.source.encode())
        if any(key in script.config for key in script.data):
            mapping.warn("scripts", "store_key_conflict")
        store = {**script.data, **script.config}
        if store:
            mapping.put("scripts", f"SCRIPTS/{name}.store.json", encode_json(store))
        for sound, content in script.sounds.items():
            mapping.put("sounds", f"SCRIPTS/{name}/{sound}", content)


def map_entries(
    prepared: Prepared,
    wanted: Collection[str],
    *,
    wifi_password: SecretStr | None = None,
) -> FirmwareMapping:
    """Map what a backup holds for the kinds in ``wanted`` to a backup of the clock.

    ``prepared`` is what ``prepare`` checked, so every part can be sent. What
    the clock would skip is left out and counted as a warning instead.
    ``wifi_password`` is the password of the Wi-Fi, for a backup without it.
    """
    mapping = _Mapping()
    if "system" in wanted:
        _map_system(mapping, prepared, wifi_password)
    if "settings" in wanted:
        _map_settings(mapping, prepared)
    if "app_order" in wanted:
        _map_app_order(mapping, prepared)
    if "radio_stations" in wanted:
        _map_stations(mapping, prepared)
    _map_files(mapping, prepared, wanted)
    if "icon_origins" in wanted:
        _map_icon_origins(mapping, prepared)
    if "scripts" in wanted:
        _map_scripts(mapping, prepared)
    return mapping.result()


def export_firmware(
    backup: Backup, wanted: frozenset[str], *, wifi_password: SecretStr | None
) -> FirmwareExport:
    """Return the backup as a backup of the clock, for the kinds in ``wanted``.

    The backup is checked as for a restore first, so ``BackupFormatError`` with
    the reason ``"bad_content"`` is raised for an entry that cannot be sent.
    """
    mapping = map_entries(prepare(backup, wanted), wanted, wifi_password=wifi_password)
    manifest = firmware_manifest(backup.created_at, mapping.categories)
    return FirmwareExport(
        data=write_stored_archive(manifest, mapping.entries),
        categories=tuple(mapping.categories),
        warnings=tuple(mapping.warnings),
        contains_secrets=mapping.contains_secrets,
    )
