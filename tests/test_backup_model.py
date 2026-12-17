"""Tests of the ``Backup`` class: what it shows, refuses and keeps."""

import copy
import pickle
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import Backup, BackupSkipped, BackupWarning
from tests.backup_archives import CREATED, a_backup

_MARK = "BACKUPMARK-9027-wz"
_FILES = {
    f"ICONS/{_MARK}.gif": f"content {_MARK}".encode(),
    "system.json": f'{{"wifiPass":"{_MARK}"}}'.encode(),
}


@pytest.mark.parametrize(
    "name",
    [
        "Backup",
        "BackupError",
        "BackupFormatError",
        "BackupKind",
        "BackupSkipped",
        "BackupWarning",
    ],
)
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_repr_and_str_show_counts_and_no_name_or_content() -> None:
    backup = a_backup(_FILES, contains_secrets=True)

    for text in (repr(backup), str(backup), f"{backup}", f"{backup!r}"):
        assert _MARK not in text
        assert "entries=2" in text
        assert "contains_secrets=True" in text


def test_the_notes_have_a_plain_repr() -> None:
    assert repr(BackupSkipped(kind="mp3", reason="unsupported")) == (
        "BackupSkipped(kind='mp3', reason='unsupported')"
    )


def test_a_backup_cannot_be_pickled_or_copied() -> None:
    backup = a_backup(_FILES)

    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        with pytest.raises(TypeError, match="secrets"):
            pickle.dumps(backup, protocol)
    with pytest.raises(TypeError, match="secrets"):
        copy.copy(backup)
    with pytest.raises(TypeError, match="secrets"):
        copy.deepcopy(backup)


def test_a_backup_has_no_dump_and_no_dict() -> None:
    backup = a_backup(_FILES)

    assert not hasattr(backup, "model_dump")
    assert not hasattr(backup, "__dict__")
    assert _MARK not in repr(vars(type(backup)).get("__slots__"))


def test_backups_are_equal_by_their_content_and_cannot_be_hashed() -> None:
    assert a_backup(_FILES) == a_backup(_FILES)
    assert a_backup(_FILES) != a_backup({"system.json": b"{}"})
    assert a_backup(_FILES) != a_backup(_FILES, platform="tc002")
    assert a_backup(_FILES) != "backup"
    with pytest.raises(TypeError):
        hash(a_backup(_FILES))


def test_the_details_are_read_back() -> None:
    backup = a_backup(
        _FILES,
        created_at=datetime(
            2026, 1, 2, 3, 4, 5, 999, tzinfo=timezone(timedelta(hours=2))
        ),
    )

    assert backup.created_at == datetime(2026, 1, 2, 1, 4, 5, tzinfo=UTC)
    assert backup.platform == "linux"
    assert backup.firmware_version == "1.3.0"
    assert backup.library_version == "0.7.0"
    assert backup.contains_secrets is False
    assert backup.skipped == ()
    assert backup.warnings == ()


def test_the_entries_are_copied() -> None:
    files = {"system.json": b"{}"}
    backup = a_backup(files)
    files["settings.json"] = b"{}"

    assert Backup.from_bytes(backup.to_bytes()) == a_backup({"system.json": b"{}"})


@pytest.mark.parametrize(
    "changes",
    [
        {"created_at": datetime(2026, 1, 1)},
        {"created_at": "2026-01-01"},
        {"library_version": ""},
        {"library_version": "x" * 65},
        {"platform": "lin\nux"},
        {"platform": "ü"},
        {"platform": None},
        {"firmware_version": 5},
        {"contains_secrets": 1},
    ],
)
def test_details_that_are_not_valid_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="must be"):
        a_backup(_FILES, **changes)


def test_content_that_is_no_bytes_is_refused() -> None:
    with pytest.raises(ValueError, match="bytes"):
        a_backup({"system.json": "{}"})  # type: ignore[dict-item]


def test_the_messages_of_a_refusal_hold_no_name() -> None:
    with pytest.raises(ValueError) as caught:
        a_backup({f"../{_MARK}": b"x"})

    assert _MARK not in str(caught.value)


def test_a_note_checks_its_values() -> None:
    with pytest.raises(ValidationError):
        BackupSkipped(kind="other", reason="unsupported")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        BackupSkipped(kind="mp3", reason="Has Spaces")
    with pytest.raises(ValidationError):
        BackupWarning(kind="mp3", code="x", count=0)
    with pytest.raises(ValidationError):
        BackupWarning(kind="mp3", code="x", count="1")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        BackupSkipped(kind="mp3", reason="x", extra=1)  # type: ignore[call-arg]


def test_a_note_is_frozen() -> None:
    note = BackupSkipped(kind="mp3", reason="unsupported")

    with pytest.raises(ValidationError):
        note.reason = "other"  # type: ignore[misc]
    assert hash(note) == hash(BackupSkipped(kind="mp3", reason="unsupported"))


def test_the_creation_time_of_the_helpers_is_in_utc() -> None:
    assert CREATED.tzinfo is UTC
