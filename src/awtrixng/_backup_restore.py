"""The plan that puts a ``Backup`` back on a clock. Nothing here does I/O."""

import hashlib
import json
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from awtrixng._backup_format import entry_kind
from awtrixng._backup_plan import (
    Plan,
    check_kinds,
    is_app_name,
    is_sendable_text,
    printable,
    scripts_unavailable,
)
from awtrixng._requests.apps import set_app_order
from awtrixng._requests.audio import get_stations, replace_stations
from awtrixng._requests.base import Operation, require_confirmation
from awtrixng._requests.capabilities import get_capabilities
from awtrixng._requests.files import download_file, upload_file
from awtrixng._requests.icons import set_icon_origin
from awtrixng._requests.scripts import (
    get_script_config,
    get_script_data,
    get_script_source,
    install_script,
    list_script_sounds,
    update_script_config,
    update_script_data,
    upload_script_sound,
)
from awtrixng._requests.settings import update_settings
from awtrixng._requests.system import update_system
from awtrixng.backup import Backup
from awtrixng.exceptions import (
    ApiError,
    AuthenticationError,
    AwtrixError,
    BackupFormatError,
    BackupRestoreError,
    ForbiddenError,
    InvalidResponseError,
    NotFoundError,
    NotPersistedError,
    PayloadTooLargeError,
    UnsupportedFeatureError,
)
from awtrixng.models.audio import RadioStation
from awtrixng.models.backup import (
    BackupFailure,
    BackupKind,
    BackupRestoreResult,
    BackupSkipped,
    BackupWarning,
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
    return _restore(prepared, skipped, backup.platform)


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


# The folders of files, in the order in which they are restored.
_FOLDERS: tuple[tuple[BackupKind, str], ...] = (
    ("icons", "ICONS"),
    ("melodies", "MELODIES"),
    ("palettes", "PALETTES"),
    ("mp3", "MP3"),
)


class _Outcome:
    """What a restore has done so far.

    ``writes`` counts the requests that changed or may have changed the clock and
    that the clock answered, with an error or not. A restore that stops before the
    first of them has sent nothing that matters, and raises the error itself.
    """

    def __init__(self, skipped: list[BackupSkipped]) -> None:
        self.applied: Counter[BackupKind] = Counter()
        self.failures: list[BackupFailure] = []
        self.skipped = skipped
        self.warnings: Counter[tuple[BackupKind, str]] = Counter()
        self.writes = 0
        self.aborted = False
        self.login_changed = False
        self.wifi_changed = False
        self.restart_needed = False

    def __repr__(self) -> str:
        return f"_Outcome(writes={self.writes}, failures={len(self.failures)})"

    def fail(
        self, kind: BackupKind, entry: str, reason: str, status: int | None
    ) -> None:
        self.failures.append(
            BackupFailure(kind=kind, reason=reason, status=status, name=entry)
        )

    def warn(self, kind: BackupKind, code: str) -> None:
        self.warnings[(kind, code)] += 1

    def result(self) -> BackupRestoreResult:
        return BackupRestoreResult(
            dry_run=False,
            applied=dict(self.applied),
            failures=tuple(self.failures),
            skipped=tuple(self.skipped),
            warnings=tuple(
                BackupWarning(kind=kind, code=code, count=count)
                for (kind, code), count in self.warnings.items()
            ),
            login_changed=self.login_changed,
            wifi_changed=self.wifi_changed,
            restart_needed=self.restart_needed,
            aborted=self.aborted,
        )


def _try(operation: Operation[Any]) -> Plan[tuple[Any, AwtrixError | None]]:
    """Send an operation, and return its answer or the error of the clock.

    An answer with an error that belongs to the entry, and an answer that cannot be
    read, are returned. A login that is refused, a connection that is lost and a
    request that times out leave the plan, as nothing after them can succeed.
    """
    try:
        answer = yield operation
    except (AuthenticationError, ForbiddenError):
        raise
    except (ApiError, InvalidResponseError) as error:
        return None, error
    return answer, None


def _record(
    outcome: _Outcome, kind: BackupKind, entry: str, error: AwtrixError
) -> None:
    if isinstance(error, PayloadTooLargeError):
        outcome.fail(kind, entry, "too_large", error.status)
    elif isinstance(error, ApiError):
        outcome.fail(kind, entry, "rejected", error.status)
    else:
        outcome.fail(kind, entry, "invalid_response", None)


def _built(
    outcome: _Outcome, kind: BackupKind, entry: str, builder: Any, *arguments: Any
) -> Operation[Any] | None:
    """Build a request, or record why it cannot be built and return ``None``.

    A value that the builder refuses is a failure with the reason ``"invalid"``,
    and a request that is too large for the clock one with ``"too_large"``. The
    message of the error is dropped, as it can name a field.
    """
    try:
        return builder(*arguments)  # type: ignore[no-any-return]
    except ValueError:
        outcome.fail(kind, entry, "invalid", None)
    except PayloadTooLargeError as error:
        outcome.fail(kind, entry, "too_large", error.status)
    return None


def _write(
    outcome: _Outcome, kind: BackupKind, entry: str, builder: Any, *arguments: Any
) -> Plan[tuple[bool, Any]]:
    """Build and send a request that changes the clock, and record a failure of it.

    The request is counted once the clock has answered, so that an error that
    stops the restore at the first request is the error of a restore that has
    changed nothing. A change that the clock has applied but not saved counts as
    done, with the warning ``"not_persisted"`` and no answer, as a reboot of the
    clock loses it.
    """
    operation = _built(outcome, kind, entry, builder, *arguments)
    if operation is None:
        return False, None
    answer, error = yield from _try(operation)
    outcome.writes += 1
    if error is None:
        return True, answer
    if isinstance(error, NotPersistedError):
        outcome.warn(kind, "not_persisted")
        return True, None
    _record(outcome, kind, entry, error)
    return False, None


def _restore_files(outcome: _Outcome, prepared: Prepared) -> Plan[None]:
    for kind, folder in _FOLDERS:
        for name, content in prepared.files.get(kind, {}).items():
            done, _ = yield from _write(
                outcome,
                kind,
                f"{folder}/{name}",
                upload_file,
                content,
                f"/{folder}",
                name,
            )
            if done:
                outcome.applied[kind] += 1
            elif kind == "mp3" and _without_mp3(outcome):
                break
        if kind == "icons":
            yield from _restore_origins(outcome, prepared)


def _without_mp3(outcome: _Outcome) -> bool:
    """Turn a refusal of an MP3 file by a clock without MP3 into a skipped kind.

    The clock is asked and not the capabilities: ``awtrix-linux`` takes MP3 files
    although it reports no MP3. The answers ``404``, ``409`` and ``503`` are those
    that ``create_backup`` takes for a clock that has none.
    """
    last = outcome.failures[-1]
    if last.kind != "mp3" or last.status not in (404, 409, 503):
        return False
    outcome.failures.pop()
    outcome.skipped.append(BackupSkipped(kind="mp3", reason="unsupported"))
    return True


def _restore_origins(outcome: _Outcome, prepared: Prepared) -> Plan[None]:
    for link in prepared.origins:
        done, _ = yield from _write(
            outcome,
            "icon_origins",
            "icon-origins.json",
            set_icon_origin,
            link["name"],
            link["hub"],
            link["slug"],
            link["sha256"],
        )
        if done:
            outcome.applied["icon_origins"] += 1


def _same(left: object, right: object) -> bool:
    """Tell whether two values of JSON are the same, a ``bool`` being no number."""
    return left == right and isinstance(left, bool) == isinstance(right, bool)


# What a step of the restore of a script says: it went well, it failed and the
# other steps go on, it failed so that nothing else of the script can be put on
# the clock, or the clock cannot take scripts at all.
_OK, _FAILED, _STOP, _UNAVAILABLE = "ok", "failed", "stop", "unavailable"


def _restore_scripts(outcome: _Outcome, prepared: Prepared) -> Plan[None]:
    for name, script in prepared.scripts.items():
        stop = yield from _restore_script(outcome, name, script)
        if stop:
            outcome.skipped.append(BackupSkipped(kind="scripts", reason="unavailable"))
            return


def _restore_script(outcome: _Outcome, name: str, script: ScriptData) -> Plan[bool]:
    """Restore one script and return whether the clock cannot take scripts.

    The parts go in this order: the source, the settings, the data and the sounds.
    Each of them is written only where it differs from the clock, and each of them
    can restart the script on the clock, so a script restarts up to three times
    after its install. A part that fails does not keep the others from being
    written, unless the script is not on the clock: that is a source that could not
    be installed, or a script that is still absent.
    """
    failed = False
    for step in (_restore_source, _restore_config, _restore_data, _restore_sounds):
        status = yield from step(outcome, name, script)
        if status == _UNAVAILABLE:
            return True
        failed = failed or status != _OK
        if status == _STOP:
            break
    if not failed:
        outcome.applied["scripts"] += 1
    return False


def _script_write(
    outcome: _Outcome, entry: str, builder: Any, *arguments: Any
) -> Plan[str]:
    """Send a write for a script, and say how it went.

    A write that the clock has applied but not saved goes well, with the warning
    ``"not_persisted"``, as a reboot of the clock loses it.
    """
    operation = _built(outcome, "scripts", entry, builder, *arguments)
    if operation is None:
        return _FAILED
    answer, error = yield from _try(operation)
    outcome.writes += 1
    if scripts_unavailable(error):
        return _UNAVAILABLE
    if isinstance(error, NotPersistedError):
        outcome.warn("scripts", "not_persisted")
        return _OK
    if error is not None:
        _record(outcome, "scripts", entry, error)
        return _FAILED
    if answer.error is not None:
        outcome.warn("scripts", "script_error")
    return _OK


def _restore_source(outcome: _Outcome, name: str, script: ScriptData) -> Plan[str]:
    if script.source is None:
        return _OK
    entry = f"scripts/{name}/source.ax"
    current, error = yield from _try(get_script_source(name))
    if scripts_unavailable(error):
        return _UNAVAILABLE
    if error is None and current == script.source:
        return _OK
    if error is not None and not isinstance(error, NotFoundError):
        _record(outcome, "scripts", entry, error)
        return _STOP
    status = yield from _script_write(
        outcome, entry, install_script, name, script.source
    )
    return _STOP if status == _FAILED else status


def _restore_config(outcome: _Outcome, name: str, script: ScriptData) -> Plan[str]:
    if not script.config:
        return _OK
    entry = f"scripts/{name}/config.json"
    current, error = yield from _try(get_script_config(name))
    if scripts_unavailable(error):
        return _UNAVAILABLE
    if error is not None:
        _record(outcome, "scripts", entry, error)
        return _STOP if isinstance(error, NotFoundError) else _FAILED
    values = {field.key: field.value for field in current.fields}
    changes = {}
    for key, value in script.config.items():
        if key not in values:
            outcome.warn("scripts", "setting_not_declared")
        elif not _same(values[key], value):
            changes[key] = value
    if not changes:
        return _OK
    return (
        yield from _script_write(outcome, entry, update_script_config, name, changes)
    )


def _restore_data(outcome: _Outcome, name: str, script: ScriptData) -> Plan[str]:
    if not script.data:
        return _OK
    entry = f"scripts/{name}/data.json"
    current, error = yield from _try(get_script_data(name))
    if scripts_unavailable(error):
        return _UNAVAILABLE
    if error is not None:
        _record(outcome, "scripts", entry, error)
        return _STOP if isinstance(error, NotFoundError) else _FAILED
    changes = {
        key: value
        for key, value in script.data.items()
        if key not in current or not _same(current[key], value)
    }
    if not changes:
        return _OK
    return (yield from _script_write(outcome, entry, update_script_data, name, changes))


def _restore_sounds(outcome: _Outcome, name: str, script: ScriptData) -> Plan[str]:
    if not script.sounds:
        return _OK
    listing, error = yield from _try(list_script_sounds(name))
    known: dict[str, str | None] = {}
    if isinstance(error, NotFoundError):
        # A script that has no sound has no folder of sounds yet.
        pass
    elif scripts_unavailable(error):
        return _UNAVAILABLE
    elif error is not None:
        _record(outcome, "scripts", f"scripts/{name}/sounds", error)
        return _FAILED
    else:
        known = {sound.name: sound.sha256 for sound in listing.files if sound.name}
    status = _OK
    for sound, content in script.sounds.items():
        if known.get(sound) == script.hashes[sound]:
            continue
        done, _ = yield from _write(
            outcome,
            "scripts",
            f"scripts/{name}/sounds/{sound}",
            upload_script_sound,
            name,
            content,
            sound.removesuffix(".mp3"),
        )
        if not done:
            status = _FAILED
    return status


_MAX_STATIONS = 32


def _restore_settings(outcome: _Outcome, prepared: Prepared) -> Plan[None]:
    if prepared.settings is None:
        return
    done, _ = yield from _write(
        outcome, "settings", "settings.json", update_settings, prepared.settings
    )
    if done:
        outcome.applied["settings"] += 1


def _disabled_on_clock(outcome: _Outcome) -> Plan[list[str] | None]:
    """Read the apps that the clock has switched off, or ``None`` if that is unknown.

    A clock that has no file of the order has none switched off. An answer that
    cannot be read is a failure, as a restore must not switch on what it cannot see.
    A name that this library cannot send again is counted as a warning and left out.
    """
    content, error = yield from _try(download_file("/apploop.json"))
    if isinstance(error, NotFoundError):
        return []
    if error is not None:
        _record(outcome, "app_order", "apploop.json", error)
        return None
    document: object = None
    try:
        document = json.loads(content)
    except ValueError:
        pass
    listed = document.get("disabled") if isinstance(document, dict) else None
    if not isinstance(listed, list):
        outcome.fail("app_order", "apploop.json", "invalid_response", None)
        return None
    names: list[str] = []
    for name in listed:
        if isinstance(name, str) and is_app_name(name):
            names.append(name)
        else:
            outcome.warn("app_order", "name_not_portable")
    return names


def _restore_app_order(outcome: _Outcome, prepared: Prepared) -> Plan[None]:
    """Set the order, and switch off the apps of the backup and those switched off already.

    A clock takes the complete list of the apps that are off, so the list that is
    sent is that of the clock and then the apps of the backup that are not in it,
    so a restore does not switch on an app that the backup does not name. The
    one exception is an app of the clock whose name this library cannot send again:
    it is left out of the list, so it is switched on again.
    """
    if prepared.app_order is None:
        return
    disabled, order = prepared.app_order
    current = yield from _disabled_on_clock(outcome)
    if current is None:
        return
    union = [*current, *(name for name in disabled if name not in current)]
    done, _ = yield from _write(
        outcome, "app_order", "apploop.json", set_app_order, union, order
    )
    if done:
        outcome.applied["app_order"] += 1


def _restore_stations(outcome: _Outcome, prepared: Prepared) -> Plan[None]:
    """Merge the stations: those of the clock stay, those of the backup are added.

    A station of the clock whose name is in the backup is taken with the address of
    the backup, in its place. The others of the backup follow, as far as the clock
    has room for them (32 stations): the rest is left out and counted as a warning,
    so that no station of the clock is ever dropped. A station of the clock that
    cannot be sent again, as it holds a control character, is counted as a warning
    and is lost with the replacement of the list.
    """
    if prepared.stations is None:
        return
    try:
        current, error = yield from _try(get_stations())
    except UnsupportedFeatureError:
        outcome.skipped.append(
            BackupSkipped(kind="radio_stations", reason="unsupported")
        )
        return
    if error is not None:
        _record(outcome, "radio_stations", "radio.json", error)
        return
    own: list[RadioStation] = []
    for station in current:
        if is_sendable_text(station.name, station.url):
            own.append(station)
        else:
            outcome.warn("radio_stations", "name_not_portable")
    backup = {station.name: station for station in prepared.stations}
    present = {station.name for station in own}
    merged = [backup.get(station.name, station) for station in own]
    taken = sum(1 for station in own if station.name in backup)
    for station in prepared.stations:
        if station.name in present:
            continue
        if len(merged) >= _MAX_STATIONS:
            outcome.warn("radio_stations", "stations_over_limit")
            continue
        merged.append(station)
        taken += 1
    done, _ = yield from _write(
        outcome, "radio_stations", "radio.json", replace_stations, merged
    )
    if done:
        outcome.applied["radio_stations"] += taken


_LOGIN_FIELDS = frozenset({"auth_enabled", "auth_user", "auth_pass"})
_WIFI_FIELDS = frozenset(
    {
        "wifi_ssid",
        "wifi_pass",
        "net_static",
        "ip",
        "gateway",
        "subnet",
        "dns1",
        "dns2",
        "hostname",
        "web_port",
    }
)


def _restore_system(outcome: _Outcome, prepared: Prepared, platform: str) -> Plan[None]:
    """Write the system configuration, if the clock is of the platform of the backup.

    Nothing is restarted. The result says that a restart is needed, and whether
    the login or the way to reach the clock may have changed. That holds as well
    for a configuration that the clock has applied but not saved, which also has
    the warning ``"not_persisted"``.
    """
    if prepared.system is None:
        return
    capabilities, error = yield from _try(get_capabilities())
    if error is not None:
        _record(outcome, "system", "system.json", error)
        return
    if printable(capabilities.platform.id) != platform:
        outcome.skipped.append(BackupSkipped(kind="system", reason="platform_mismatch"))
        return
    done, _ = yield from _write(
        outcome, "system", "system.json", update_system, prepared.system
    )
    if not done:
        return
    sent = prepared.system.model_fields_set
    outcome.applied["system"] += 1
    outcome.restart_needed = True
    outcome.login_changed = bool(sent & _LOGIN_FIELDS)
    outcome.wifi_changed = bool(sent & _WIFI_FIELDS)


def _restore(
    prepared: Prepared, skipped: list[BackupSkipped], platform: str
) -> Plan[BackupRestoreResult]:
    """Put what the backup holds on the clock, and return what was done."""
    outcome = _Outcome(skipped)
    try:
        yield from _restore_files(outcome, prepared)
        yield from _restore_scripts(outcome, prepared)
        yield from _restore_settings(outcome, prepared)
        yield from _restore_app_order(outcome, prepared)
        yield from _restore_stations(outcome, prepared)
        yield from _restore_system(outcome, prepared, platform)
    except AwtrixError as error:
        outcome.aborted = True
        if outcome.writes == 0:
            raise
        raise BackupRestoreError(outcome.result()) from error
    result = outcome.result()
    if result.failures:
        raise BackupRestoreError(result)
    return result
