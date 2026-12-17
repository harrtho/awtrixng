"""The plan that puts a ``Backup`` back on a clock. Nothing here does I/O."""

import hashlib
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from awtrixng._backup_format import entry_kind
from awtrixng._backup_plan import Plan, check_kinds
from awtrixng._requests.apps import set_app_order
from awtrixng._requests.audio import replace_stations
from awtrixng._requests.base import require_confirmation
from awtrixng._requests.files import upload_file
from awtrixng._requests.icons import set_icon_origin
from awtrixng._requests.scripts import (
    install_script,
    update_script_config,
    update_script_data,
    upload_script_sound,
)
from awtrixng._requests.settings import update_settings
from awtrixng._requests.system import update_system
from awtrixng.backup import Backup
from awtrixng.exceptions import BackupFormatError, PayloadTooLargeError
from awtrixng.models.audio import RadioStation
from awtrixng.models.backup import (
    BackupKind,
    BackupRestoreResult,
    BackupSkipped,
)
from awtrixng.models.settings_update import SettingsUpdate
from awtrixng.models.system import SystemUpdate

_RESTORE_ACTION = "Restoring a backup"
_SCRIPT_FILES = ("source.ax", "config.json", "data.json")


@dataclass
class ScriptData:
    """The validated parts of one script of a backup.

    ``hashes`` holds the SHA-256 of every sound, so that the plan, which runs on
    the event loop of the asynchronous client, does not hash anything. Nothing of
    the content is shown by ``repr``.
    """

    source: str | None = field(default=None, repr=False)
    config: dict[str, object] = field(default_factory=dict, repr=False)
    data: dict[str, object] = field(default_factory=dict, repr=False)
    sounds: dict[str, bytes] = field(default_factory=dict, repr=False)
    hashes: dict[str, str] = field(default_factory=dict, repr=False)


@dataclass
class Prepared:
    """What a backup holds for the kinds that are asked for, checked and typed.

    Every part of the backup has been checked against the builders of the
    requests, so that a backup that cannot be sent is refused before the first
    request. What is built from an answer of the clock, such as the merged list of
    radio stations, is checked when it is built, and a value that cannot be sent is
    recorded as a failure with the reason ``"invalid"``. ``repr`` shows no content.
    """

    settings: SettingsUpdate | None = field(default=None, repr=False)
    system: SystemUpdate | None = field(default=None, repr=False)
    app_order: tuple[list[str], list[str]] | None = field(default=None, repr=False)
    stations: list[RadioStation] | None = field(default=None, repr=False)
    origins: list[dict[str, str]] = field(default_factory=list, repr=False)
    files: dict[BackupKind, dict[str, bytes]] = field(default_factory=dict, repr=False)
    scripts: dict[str, ScriptData] = field(default_factory=dict, repr=False)

    def counts(self) -> dict[BackupKind, int]:
        """Return the number of items of each kind that is held."""
        counts: dict[BackupKind, int] = {}
        if self.settings is not None:
            counts["settings"] = 1
        if self.system is not None:
            counts["system"] = 1
        if self.app_order is not None:
            counts["app_order"] = 1
        if self.stations is not None:
            counts["radio_stations"] = len(self.stations)
        for kind, files in self.files.items():
            if files:
                counts[kind] = len(files)
        if self.origins:
            counts["icon_origins"] = len(self.origins)
        if self.scripts:
            counts["scripts"] = len(self.scripts)
        return counts


def _json(content: bytes) -> object:
    """Return the JSON in ``content``, or raise ``BackupFormatError``."""
    try:
        return json.loads(content)
    except (ValueError, RecursionError):
        pass
    raise BackupFormatError("bad_content")


def _model(model: Any, document: object) -> Any:
    """Return ``model`` validated from ``document``, or raise ``BackupFormatError``."""
    try:
        return model.model_validate(document)
    except ValidationError:
        pass
    raise BackupFormatError("bad_content")


def _strings(value: object) -> list[str]:
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    raise BackupFormatError("bad_content")


def _build(builder: Any, *arguments: Any) -> None:
    """Call a builder of a request only to see whether it accepts the values."""
    try:
        builder(*arguments)
    except (ValueError, PayloadTooLargeError):
        # The second is a request that is too large for the clock, which a builder
        # refuses before anything is sent.
        pass
    else:
        return
    raise BackupFormatError("bad_content")


def _prepare_json(wanted: Collection[str], files: Mapping[str, bytes]) -> Prepared:
    prepared = Prepared()
    if "settings" in wanted and "settings.json" in files:
        prepared.settings = _model(SettingsUpdate, _json(files["settings.json"]))
        _build(update_settings, prepared.settings)
    if "system" in wanted and "system.json" in files:
        prepared.system = _model(SystemUpdate, _json(files["system.json"]))
        _build(update_system, prepared.system)
    if "app_order" in wanted and "apploop.json" in files:
        document = _json(files["apploop.json"])
        if not isinstance(document, dict):
            raise BackupFormatError("bad_content")
        disabled = _strings(document.get("disabled"))
        order = _strings(document.get("order"))
        _build(set_app_order, disabled, order)
        prepared.app_order = (disabled, order)
    if "radio_stations" in wanted and "radio.json" in files:
        document = _json(files["radio.json"])
        if not isinstance(document, dict) or not isinstance(
            document.get("stations"), list
        ):
            raise BackupFormatError("bad_content")
        stations = [_model(RadioStation, item) for item in document["stations"]]
        if any(
            not isinstance(station.name, str) or not isinstance(station.url, str)
            for station in stations
        ):
            raise BackupFormatError("bad_content")
        _build(replace_stations, stations)
        prepared.stations = stations
    if "icon_origins" in wanted and "icon-origins.json" in files:
        document = _json(files["icon-origins.json"])
        if not isinstance(document, list):
            raise BackupFormatError("bad_content")
        for link in document:
            if not isinstance(link, dict) or set(link) != {
                "name",
                "hub",
                "slug",
                "sha256",
            }:
                raise BackupFormatError("bad_content")
            _build(
                set_icon_origin,
                link["name"],
                link["hub"],
                link["slug"],
                link["sha256"],
            )
            prepared.origins.append({key: link[key] for key in link})
    return prepared


def _prepare_script_part(
    scripts: dict[str, ScriptData], name: str, part: str, content: bytes
) -> None:
    script = scripts.setdefault(name, ScriptData())
    if part == "source.ax":
        text: str | None = None
        try:
            text = content.decode()
        except UnicodeDecodeError:
            pass
        if text is None:
            raise BackupFormatError("bad_content")
        _build(install_script, name, text)
        script.source = text
        return
    document = _json(content)
    if not isinstance(document, dict) or not document:
        raise BackupFormatError("bad_content")
    if part == "config.json":
        _build(update_script_config, name, document)
        script.config = document
    else:
        _build(update_script_data, name, document)
        script.data = document


def prepare(backup: Backup, wanted: Collection[str]) -> Prepared:
    """Check what the backup holds for the kinds in ``wanted``, and type it.

    ``BackupFormatError`` with the reason ``"bad_content"`` is raised for an entry
    that cannot be sent: nothing is sent before this has passed.
    """
    files = backup._files
    prepared = _prepare_json(wanted, files)
    for name, content in files.items():
        kind = entry_kind(name)
        if kind is None or kind not in wanted:
            continue
        parts = name.split("/")
        if kind in ("icons", "melodies", "palettes", "mp3"):
            _build(upload_file, content, f"/{parts[0]}", parts[1])
            prepared.files.setdefault(kind, {})[parts[1]] = content
        elif kind == "scripts" and len(parts) == 3:
            _prepare_script_part(prepared.scripts, parts[1], parts[2], content)
        elif kind == "scripts":
            _build(
                upload_script_sound, parts[1], content, parts[3].removesuffix(".mp3")
            )
            script = prepared.scripts.setdefault(parts[1], ScriptData())
            script.sounds[parts[3]] = content
            script.hashes[parts[3]] = hashlib.sha256(content).hexdigest()
    return prepared


def check_restore_arguments(
    *, confirm: object, kinds: Collection[str] | None, system: object, dry_run: object
) -> frozenset[str]:
    """Check the arguments of a restore, before any file is read, and return the kinds.

    ``ConfirmationRequiredError`` is raised unless ``confirm`` is ``True`` itself,
    which a dry run, as it sends nothing, does not need. ``ValueError`` is raised
    for a ``system`` or ``dry_run`` that is no ``bool`` and for ``kinds`` that is
    not valid.
    """
    if not isinstance(system, bool) or not isinstance(dry_run, bool):
        raise ValueError("system and dry_run must be bool")  # noqa: TRY004
    wanted = check_kinds(kinds)
    if not dry_run:
        require_confirmation(confirm, _RESTORE_ACTION)
    return wanted


def plan_restore_backup(
    backup: Backup,
    wanted: frozenset[str],
    *,
    explicit: bool,
    system: bool,
    dry_run: bool,
) -> Plan[BackupRestoreResult]:
    """Return the plan that restores the backup, after checking all of it first.

    ``BackupFormatError`` is raised for an entry that cannot be sent, before the
    first request. ``explicit`` says that the kinds were named by the caller.
    """
    applied = wanted if system else wanted - {"system"}
    prepared = prepare(backup, applied)
    skipped = _left_out(backup, explicit, wanted, system)
    if dry_run:
        return _finished(
            BackupRestoreResult(
                dry_run=True, applied=prepared.counts(), skipped=tuple(skipped)
            )
        )
    raise NotImplementedError("restoring a backup on a clock is not implemented yet")


def _finished(result: BackupRestoreResult) -> Plan[BackupRestoreResult]:
    """Return a plan that sends nothing and returns ``result``."""
    yield from ()
    return result


def _left_out(
    backup: Backup, explicit: bool, wanted: frozenset[str], system: bool
) -> list[BackupSkipped]:
    """Return the kinds that are asked for or held and that are not restored."""
    held = {kind for name in backup._files if (kind := entry_kind(name)) is not None}
    skipped: list[BackupSkipped] = []
    if "system" in held and "system" in wanted and not system:
        skipped.append(BackupSkipped(kind="system", reason="not_requested"))
    if explicit:
        skipped.extend(
            BackupSkipped(kind=kind, reason="not_in_backup")  # type: ignore[arg-type]
            for kind in sorted(wanted - held)
        )
    return skipped
