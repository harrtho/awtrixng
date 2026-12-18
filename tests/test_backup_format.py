"""Tests of the ZIP format of a backup of the library, also with hostile archives."""

import hashlib
import io
import json
import stat
import zipfile
from typing import Any

import pytest

from awtrixng import Backup, BackupError, BackupFormatError
from awtrixng import _backup_format as fmt
from tests.backup_archives import (
    a_backup,
    declared_size,
    flagged,
    make_archive,
    manifest_of,
    names_as_on_windows,
    unicode_path_field,
)
from tests.backups import make_backup

_FILES = {
    "settings.json": b'{"brightness":20}',
    "ICONS/mail.gif": b"GIF89a" + bytes(range(40)),
    "scripts/clock/source.ax": "# ü\r\nreturn nil".encode(),
}
_MARK = "FORMATMARK-3318-qa"


def _reason(data: bytes) -> str:
    with pytest.raises(BackupFormatError) as caught:
        Backup.from_bytes(data)
    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    return caught.value.reason


def test_a_backup_is_written_and_read_again() -> None:
    backup = a_backup(_FILES, contains_secrets=True)

    again = Backup.from_bytes(backup.to_bytes())

    assert again == backup
    assert again.platform == "linux"
    assert again.firmware_version == "1.3.0"
    assert again.library_version == "0.7.0"
    assert again.contains_secrets is True


def test_the_same_backup_gives_the_same_bytes() -> None:
    assert a_backup(_FILES).to_bytes() == a_backup(_FILES).to_bytes()


def test_the_manifest_comes_first_and_describes_every_other_entry() -> None:
    data = a_backup(_FILES).to_bytes()

    import io

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        manifest = json.loads(archive.read("manifest.json"))
        modes = {info.external_attr >> 16 for info in archive.infolist()}
    assert names[0] == "manifest.json"
    assert names[1:] == list(_FILES)
    assert manifest["format"] == "awtrixng-backup"
    assert manifest["formatVersion"] == 1
    assert manifest["createdAt"] == "2026-12-17T09:30:15Z"
    assert manifest["platform"] == "linux"
    assert manifest["containsSecrets"] is False
    assert [entry["name"] for entry in manifest["entries"]] == list(_FILES)
    assert manifest["entries"][0] == {
        "name": "settings.json",
        "size": len(_FILES["settings.json"]),
        "sha256": hashlib.sha256(_FILES["settings.json"]).hexdigest(),
    }
    assert modes == {stat.S_IFREG | 0o600}
    assert "host" not in json.dumps(manifest).lower()


def test_an_empty_backup_is_valid() -> None:
    assert Backup.from_bytes(a_backup().to_bytes()) == a_backup()


@pytest.mark.parametrize("kind", [bytes, bytearray, memoryview])
def test_bytes_like_data_is_read(kind: Any) -> None:
    backup = a_backup(_FILES)

    assert Backup.from_bytes(kind(backup.to_bytes())) == backup


@pytest.mark.parametrize("data", ["a path", 5, None, [b"x"]])
def test_data_of_another_type_is_refused(data: Any) -> None:
    with pytest.raises(ValueError, match="bytes"):
        Backup.from_bytes(data)


# The names that a backup has.
_VALID = [
    "settings.json",
    "system.json",
    "apploop.json",
    "radio.json",
    "icon-origins.json",
    "ICONS/a.gif",
    "ICONS/a b.gif",
    "ICONS/ü.jpg",
    "MELODIES/tune.txt",
    "PALETTES/warm",
    "MP3/ding.mp3",
    "scripts/clock/source.ax",
    "scripts/clock/config.json",
    "scripts/clock/data.json",
    "scripts/clock/sounds/ding.mp3",
]
# The names that it never has.
_INVALID = [
    "",
    "manifest.json",
    "../x",
    "ICONS/../x.gif",
    "ICONS/..",
    "ICONS/a..gif",
    "/etc/passwd",
    "/ICONS/a.gif",
    "ICONS\\a.gif",
    "ICONS/",
    "ICONS",
    "ICONS/sub/a.gif",
    "ICONS/a\x00.gif",
    "ICONS/a\n.gif",
    'ICONS/a".gif',
    "ICONS/" + "a" * 129,
    "icons/a.gif",
    "MP3/ding",
    "MP3/ding.wav",
    "MP3/sub/ding.mp3",
    "MP3/" + "a" * 33 + ".mp3",
    "settings.json/",
    "Settings.json",
    "scripts/clock",
    "scripts/clock/",
    "scripts/clock/other.ax",
    "scripts/clock/sounds/ding.wav",
    "scripts/clock/sounds/sub/ding.mp3",
    "scripts/../source.ax",
    "scripts/next/source.ax",
    "scripts/a b/source.ax",
    "scripts//source.ax",
    "scripts/clock/sounds",
]


@pytest.mark.parametrize("name", _VALID)
def test_a_name_of_the_format_is_taken(name: str) -> None:
    assert fmt.entry_kind(name) is not None
    assert Backup.from_bytes(a_backup({name: b"x"}).to_bytes())


@pytest.mark.parametrize("name", _INVALID)
def test_a_name_that_a_backup_never_has_is_refused(name: str) -> None:
    assert fmt.entry_kind(name) is None
    with pytest.raises(ValueError, match="never has"):
        a_backup({name: b"x"})


@pytest.mark.parametrize("name", [n for n in _INVALID if n != "manifest.json"])
def test_a_hostile_name_is_refused_also_when_the_manifest_lists_it(name: str) -> None:
    data = make_archive([(name, b"x")], listed={name: b"x"})

    assert _reason(data) in {"bad_entry_name", "unsupported_entry"}


def test_the_simulation_of_windows_reports_a_backslash_as_a_slash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = make_archive([("ICONS\\a.gif", b"x")])
    names_as_on_windows(monkeypatch)
    patched = zipfile.ZipFile.infolist
    calls: list[zipfile.ZipFile] = []

    def spy(self: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
        calls.append(self)
        return patched(self)

    monkeypatch.setattr(zipfile.ZipFile, "infolist", spy)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        info = archive.infolist()[1]
    calls.clear()
    fmt.read_archive(a_backup(_FILES).to_bytes())

    assert info.filename == "ICONS/a.gif"
    assert info.orig_filename == "ICONS\\a.gif"
    assert calls, "read_archive does not take the entries from infolist()"


@pytest.mark.parametrize("on_windows", [False, True])
def test_a_backslash_name_is_refused_when_the_manifest_lists_it_with_a_slash(
    monkeypatch: pytest.MonkeyPatch, on_windows: bool
) -> None:
    data = make_archive([("ICONS\\a.gif", b"x")], listed={"ICONS/a.gif": b"x"})
    if on_windows:
        names_as_on_windows(monkeypatch)

    assert _reason(data) == "bad_entry_name"


@pytest.mark.parametrize("name", [n for n in _INVALID if n != "manifest.json"])
def test_a_hostile_name_is_refused_for_the_same_reason_on_windows(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    data = make_archive([(name, b"x")], listed={name: b"x"})
    reason = _reason(data)
    names_as_on_windows(monkeypatch)

    assert _reason(data) == reason


@pytest.mark.parametrize("on_windows", [False, True])
def test_a_backslash_name_beside_its_slash_name_is_refused(
    monkeypatch: pytest.MonkeyPatch, on_windows: bool
) -> None:
    files = {"ICONS\\a.gif": b"x", "ICONS/a.gif": b"x"}
    data = make_archive(files.items())
    if on_windows:
        names_as_on_windows(monkeypatch)

    assert _reason(data) == "bad_entry_name"


@pytest.mark.parametrize("on_windows", [False, True])
def test_a_folder_name_with_a_backslash_is_refused(
    monkeypatch: pytest.MonkeyPatch, on_windows: bool
) -> None:
    data = make_archive([("ICONS\\", b"")])
    if on_windows:
        names_as_on_windows(monkeypatch)

    assert _reason(data) == "bad_entry_name"


def test_a_valid_backup_is_read_again_on_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backups = [a_backup(_FILES), *(a_backup({name: b"x"}) for name in _VALID)]
    names_as_on_windows(monkeypatch)

    for backup in backups:
        assert Backup.from_bytes(backup.to_bytes()) == backup


@pytest.mark.parametrize("alternative", ["ICONS/b.gif", "../x"])
def test_a_unicode_path_field_that_names_another_entry_is_ignored(
    alternative: str,
) -> None:
    name = "ICONS/a.gif"
    data = make_archive(
        [(name, b"x")], extra={name: unicode_path_field(name, alternative)}
    )
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        reported = archive.infolist()[1].filename
    if reported == name:
        pytest.skip("the zipfile of this Python ignores the Unicode path field")
    assert reported == alternative

    _, files = fmt.read_archive(data)

    assert files == {name: b"x"}


def test_the_kinds_of_the_names() -> None:
    assert {fmt.entry_kind(name) for name in _VALID} == {
        "settings",
        "system",
        "app_order",
        "radio_stations",
        "icon_origins",
        "icons",
        "melodies",
        "palettes",
        "mp3",
        "scripts",
    }


def test_a_name_of_a_non_string_has_no_kind() -> None:
    assert fmt.entry_kind(5) is None  # type: ignore[arg-type]


def test_two_entries_of_one_name_are_refused() -> None:
    data = make_archive(
        [("settings.json", b"{}"), ("settings.json", b"{}")],
        listed={"settings.json": b"{}"},
    )

    assert _reason(data) == "duplicate_entry"


def test_an_encrypted_entry_is_refused() -> None:
    data = flagged(make_archive([("settings.json", b"{}")]), "settings.json", 0x1)

    assert _reason(data) == "encrypted"


@pytest.mark.parametrize(
    "mode", [stat.S_IFLNK | 0o777, stat.S_IFDIR | 0o755, stat.S_IFCHR, stat.S_IFIFO]
)
def test_an_entry_that_is_no_regular_file_is_refused(mode: int) -> None:
    data = make_archive([("settings.json", b"{}")], mode={"settings.json": mode})

    assert _reason(data) == "unsupported_entry"


def test_a_folder_entry_is_refused() -> None:
    data = make_archive([("ICONS/", b"")], listed={})

    assert _reason(data) == "unsupported_entry"


def test_an_unknown_compression_is_refused() -> None:
    data = make_archive([("settings.json", b"{}" * 500)], compression=zipfile.ZIP_BZIP2)

    assert _reason(data) == "unsupported_entry"


def test_a_stored_archive_is_taken() -> None:
    data = make_archive([("settings.json", b"{}")], compression=zipfile.ZIP_STORED)

    assert Backup.from_bytes(data).to_bytes()


def test_the_declared_size_of_an_entry_above_the_limit_is_refused() -> None:
    data = make_archive([("settings.json", b"{}")])
    data = declared_size(data, "settings.json", fmt.MAX_ENTRY_BYTES + 1)

    assert _reason(data) == "too_large"


def test_a_declared_size_that_is_a_lie_is_refused() -> None:
    data = make_archive([("settings.json", b"{}" * 50)])
    data = declared_size(data, "settings.json", 7)

    assert _reason(data) in {"damaged_entry", "entry_mismatch"}


def test_an_entry_that_inflates_beyond_the_limit_is_never_read_in_full(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fmt, "MAX_ENTRY_BYTES", 1000)
    content = bytes(100_000)
    data = make_archive([("settings.json", content)], listed={"settings.json": b"x"})

    assert _reason(data) == "too_large"


def test_an_entry_larger_than_its_manifest_size_is_refused() -> None:
    data = make_archive(
        [("settings.json", b"x" * 5000)], listed={"settings.json": b"x" * 10}
    )

    assert _reason(data) == "entry_mismatch"


def test_the_total_of_the_declared_sizes_is_limited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fmt, "MAX_TOTAL_BYTES", 150)
    files = {"MELODIES/a": b"x" * 100, "MELODIES/b": b"x" * 100}

    assert _reason(make_archive(files.items())) == "too_large"
    with pytest.raises(ValueError, match="larger"):
        a_backup(files)


def test_the_number_of_entries_is_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fmt, "MAX_ENTRIES", 2)
    files = {f"MELODIES/m{index}": b"x" for index in range(3)}

    assert _reason(make_archive(files.items())) == "too_many_entries"
    with pytest.raises(ValueError, match="at most"):
        a_backup(files)


def test_an_archive_larger_than_the_limit_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = a_backup(_FILES).to_bytes()
    monkeypatch.setattr(fmt, "MAX_ARCHIVE_BYTES", len(data) - 1)

    assert _reason(data) == "too_large"


@pytest.mark.parametrize("data", [b"", b"PK", b"not a zip", b"PK\x05\x06" + bytes(18)])
def test_data_that_is_no_archive_is_refused(data: bytes) -> None:
    assert _reason(data) in {"not_an_archive", "manifest_missing"}


@pytest.mark.parametrize("keep", [0.2, 0.5, 0.9, -1, -30])
def test_a_truncated_archive_is_refused(keep: float) -> None:
    data = a_backup(_FILES).to_bytes()
    cut = data[:keep] if isinstance(keep, int) else data[: int(len(data) * keep)]

    assert _reason(cut) in {"not_an_archive", "damaged_entry"}


def test_an_archive_with_a_damaged_entry_is_refused() -> None:
    data = bytearray(a_backup({"MELODIES/a": b"abcdefg" * 100}).to_bytes())
    position = data.find(b"MELODIES/a") + len("MELODIES/a")
    data[position + 8] ^= 0xFF

    assert _reason(bytes(data)) in {"damaged_entry", "entry_mismatch"}


def test_the_zip_file_of_the_web_ui_is_refused() -> None:
    data = make_backup([("settings.json", b"{}")])

    assert _reason(data) == "wrong_format"


def test_a_manifest_of_another_app_is_refused() -> None:
    data = make_archive([], manifest=manifest_of({}, format="awtrix-ng"))

    assert _reason(data) == "wrong_format"


def test_a_manifest_without_a_format_is_refused() -> None:
    manifest = manifest_of({})
    del manifest["format"]

    assert _reason(make_archive([], manifest=manifest)) == "wrong_format"


@pytest.mark.parametrize("version", [0, 2, "1", None, 1.5, True])
def test_a_format_version_other_than_1_is_refused(version: Any) -> None:
    data = make_archive([], manifest=manifest_of({}, formatVersion=version))

    assert _reason(data) == "unsupported_version"


def test_a_manifest_that_is_not_the_first_entry_is_refused() -> None:
    data = make_archive([("settings.json", b"{}")], manifest_first=False)

    assert _reason(data) == "manifest_not_first"


def test_an_archive_without_a_manifest_is_refused() -> None:
    assert _reason(make_archive([("settings.json", b"{}")], manifest=None)) == (
        "manifest_missing"
    )


@pytest.mark.parametrize("content", [b"", b"not json", b"[]", b"5", b"null", b"\xff"])
def test_a_manifest_that_is_no_object_is_refused(content: bytes) -> None:
    data = make_archive([], manifest=None)
    import io

    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("manifest.json", content)

    assert _reason(output.getvalue()) in {"bad_manifest", "wrong_format"}
    assert data


@pytest.mark.parametrize(
    "changes",
    [
        {"createdAt": "yesterday"},
        {"createdAt": "2026-13-17T09:30:15Z"},
        {"createdAt": 5},
        {"libraryVersion": ""},
        {"libraryVersion": "x" * 65},
        {"platform": "li\nnux"},
        {"firmwareVersion": None},
        {"containsSecrets": "no"},
        {"entries": "none"},
        {"skipped": [{"kind": "unknown", "reason": "x"}]},
        {"skipped": [{"kind": "mp3", "reason": "Bad Reason"}]},
        {"warnings": [{"kind": "mp3", "code": "x", "count": 0}]},
        {"unknown": 1},
        {"host": "192.0.2.1"},
    ],
)
def test_a_manifest_that_is_not_valid_is_refused(changes: dict[str, Any]) -> None:
    data = make_archive([], manifest=manifest_of({}, **changes))

    assert _reason(data) == "bad_manifest"


def test_an_entry_record_that_is_not_valid_is_refused() -> None:
    record = {"name": "settings.json", "size": -1, "sha256": "0" * 64}
    data = make_archive(
        [("settings.json", b"{}")], manifest=manifest_of({}, entries=[record])
    )

    assert _reason(data) == "bad_manifest"


def test_a_checksum_that_differs_is_refused() -> None:
    manifest = manifest_of({"settings.json": b"{}"})
    manifest["entries"][0]["sha256"] = hashlib.sha256(b"[]").hexdigest()

    assert _reason(make_archive([("settings.json", b"{}")], manifest=manifest)) == (
        "entry_mismatch"
    )


def test_content_of_the_listed_size_but_another_checksum_is_refused() -> None:
    data = make_archive([("settings.json", b"{}")], listed={"settings.json": b"[]"})

    assert _reason(data) == "entry_mismatch"


def test_a_size_that_differs_is_refused() -> None:
    manifest = manifest_of({"settings.json": b"{}"})
    manifest["entries"][0]["size"] = 3

    assert _reason(make_archive([("settings.json", b"{}")], manifest=manifest)) == (
        "entry_mismatch"
    )


def test_an_entry_that_the_manifest_does_not_list_is_refused() -> None:
    data = make_archive(
        [("settings.json", b"{}"), ("system.json", b"{}")],
        listed={"settings.json": b"{}"},
    )

    assert _reason(data) == "entry_mismatch"


def test_an_entry_that_the_manifest_lists_but_the_archive_lacks_is_refused() -> None:
    data = make_archive(
        [("settings.json", b"{}")],
        listed={"settings.json": b"{}", "system.json": b"{}"},
    )

    assert _reason(data) == "entry_mismatch"


def test_the_manifest_cannot_list_a_name_twice() -> None:
    manifest = manifest_of({"settings.json": b"{}"})
    manifest["entries"] *= 2

    assert _reason(make_archive([("settings.json", b"{}")], manifest=manifest)) == (
        "entry_mismatch"
    )


def test_a_manifest_above_the_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fmt, "MAX_MANIFEST_BYTES", 50)

    assert _reason(a_backup(_FILES).to_bytes()) == "too_large"


def test_the_notes_are_kept() -> None:
    from awtrixng import BackupSkipped, BackupWarning

    backup = a_backup(
        _FILES,
        skipped=[BackupSkipped(kind="mp3", reason="unsupported")],
        warnings=[BackupWarning(kind="icons", code="file_vanished", count=2)],
    )

    again = Backup.from_bytes(backup.to_bytes())

    assert again.skipped == (BackupSkipped(kind="mp3", reason="unsupported"),)
    assert again.warnings == (
        BackupWarning(kind="icons", code="file_vanished", count=2),
    )


def test_the_error_is_a_backup_error_with_a_fixed_message() -> None:
    error = BackupFormatError("wrong_format")

    assert isinstance(error, BackupError)
    assert error.reason == "wrong_format"
    assert "no backup of this library" in str(error)
    assert str(BackupFormatError("new_reason")) == "the backup is not valid"
