"""Tests of the ``Backup`` class: what it shows, refuses and keeps."""

import copy
import pickle
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import Backup, BackupSkipped, BackupWarning
from awtrixng.models.backup import BACKUP_KINDS
from tests.backup_archives import CREATED, a_backup

_MARK = "BACKUPMARK-9027-wz"
_FILES = {
    f"ICONS/{_MARK}.gif": f"content {_MARK}".encode(),
    "system.json": f'{{"wifiPass":"{_MARK}"}}'.encode(),
}
_SKIPPED = BackupSkipped(kind="mp3", reason="unsupported")
_WARNING = BackupWarning(kind="icons", code="too_large", count=1)
# As many skipped kinds as there are kinds, and the most warnings.
_ALL_SKIPPED = [
    BackupSkipped.model_validate({"kind": kind, "reason": "unsupported"})
    for kind in BACKUP_KINDS
]
_ALL_WARNINGS = [_WARNING] * 64


class _OtherSkipped(BackupSkipped):
    """A note of another class that looks like a skipped kind."""


class _OtherWarning(BackupWarning):
    """A note of another class that looks like a warning."""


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


_SKIPPED_REFUSED = "skipped must hold BackupSkipped notes"
_WARNINGS_REFUSED = "warnings must hold BackupWarning notes"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"created_at": datetime(2026, 1, 1)}, "must be"),
        ({"created_at": "2026-01-01"}, "must be"),
        ({"library_version": ""}, "must be"),
        ({"library_version": "x" * 65}, "must be"),
        ({"platform": "lin\nux"}, "must be"),
        ({"platform": "ü"}, "must be"),
        ({"platform": None}, "must be"),
        ({"firmware_version": 5}, "must be"),
        ({"contains_secrets": 1}, "must be"),
        ({"skipped": ["oops"]}, _SKIPPED_REFUSED),
        ({"skipped": "oops"}, _SKIPPED_REFUSED),
        ({"skipped": 5}, _SKIPPED_REFUSED),
        ({"skipped": [_WARNING]}, _SKIPPED_REFUSED),
        (
            {"skipped": [_OtherSkipped(kind="mp3", reason="unsupported")]},
            _SKIPPED_REFUSED,
        ),
        ({"warnings": "oops"}, _WARNINGS_REFUSED),
        ({"warnings": 5}, _WARNINGS_REFUSED),
        ({"warnings": [_SKIPPED]}, _WARNINGS_REFUSED),
        (
            {"warnings": [_OtherWarning(kind="icons", code="too_large", count=1)]},
            _WARNINGS_REFUSED,
        ),
        (
            {"warnings": [{"kind": "icons", "code": "x", "count": 1}]},
            _WARNINGS_REFUSED,
        ),
    ],
)
def test_details_that_are_not_valid_are_refused(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        a_backup(_FILES, **changes)


def test_the_notes_can_come_from_a_generator() -> None:
    def skipped() -> Iterator[BackupSkipped]:
        yield _SKIPPED

    def warnings() -> Iterator[BackupWarning]:
        yield _WARNING

    backup = a_backup(_FILES, skipped=skipped(), warnings=warnings())

    assert backup.skipped == (_SKIPPED,)
    assert backup.warnings == (_WARNING,)


def test_the_most_notes_are_kept_and_read_again() -> None:
    backup = a_backup(_FILES, skipped=_ALL_SKIPPED, warnings=_ALL_WARNINGS)

    assert backup.skipped == tuple(_ALL_SKIPPED)
    assert backup.warnings == tuple(_ALL_WARNINGS)
    assert Backup.from_bytes(backup.to_bytes()) == backup


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"skipped": [*_ALL_SKIPPED, _SKIPPED]}, "skipped must hold at most 10 notes"),
        (
            {"warnings": [*_ALL_WARNINGS, _WARNING]},
            "warnings must hold at most 64 notes",
        ),
    ],
)
def test_more_notes_than_the_format_holds_are_refused(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        a_backup(_FILES, **changes)


def test_content_that_is_no_bytes_is_refused() -> None:
    with pytest.raises(ValueError, match="bytes"):
        a_backup({"system.json": "{}"})  # type: ignore[dict-item]


def test_the_messages_of_a_refusal_hold_no_name() -> None:
    with pytest.raises(ValueError) as caught:
        a_backup({f"../{_MARK}": b"x"})

    assert _MARK not in str(caught.value)


@pytest.mark.parametrize("argument", ["skipped", "warnings"])
def test_the_messages_of_a_refused_note_hold_no_value(argument: str) -> None:
    with pytest.raises(ValueError) as caught:
        a_backup(_FILES, **{argument: [_MARK]})

    assert _MARK not in str(caught.value)
    assert argument in str(caught.value)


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
