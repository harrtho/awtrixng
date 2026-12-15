"""Tests for the result of installing a firmware."""

import dataclasses

import pytest

from awtrixng import FirmwareUpdateResult, ResponseModel


def test_holds_both_versions() -> None:
    result = FirmwareUpdateResult(previous_version="1.2.0", version="1.3.0")

    assert result.previous_version == "1.2.0"
    assert result.version == "1.3.0"


def test_is_no_response_model() -> None:
    assert not issubclass(FirmwareUpdateResult, ResponseModel)


def test_is_frozen() -> None:
    result = FirmwareUpdateResult("1.2.0", "1.3.0")

    with pytest.raises(dataclasses.FrozenInstanceError):
        result.version = "1.4.0"  # type: ignore[misc]


def test_equal_results_are_equal_and_hashable() -> None:
    first = FirmwareUpdateResult("1.2.0", "1.2.0")

    assert first == FirmwareUpdateResult("1.2.0", "1.2.0")
    assert first != FirmwareUpdateResult("1.2.0", "1.3.0")
    assert len({first, FirmwareUpdateResult("1.2.0", "1.2.0")}) == 1


def test_the_repr_shows_both_versions() -> None:
    assert repr(FirmwareUpdateResult("1.2.0", "1.3.0")) == (
        "FirmwareUpdateResult(previous_version='1.2.0', version='1.3.0')"
    )
