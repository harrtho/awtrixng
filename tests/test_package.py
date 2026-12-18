"""Tests for importing the package and its version."""

import tomllib
from pathlib import Path

import awtrixng

_PYPROJECT = Path(__file__).parent.parent / "pyproject.toml"


def test_version_is_the_project_version() -> None:
    project = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))["project"]

    assert awtrixng.__version__ == project["version"]


def test_version_is_exported() -> None:
    assert "__version__" in awtrixng.__all__


def test_the_log_page_is_exported() -> None:
    assert "LogPage" in awtrixng.__all__
    assert awtrixng.LogPage.__module__ == "awtrixng.models.logs"


def test_the_restore_names_are_exported() -> None:
    for name in ("RestoreResult", "RestoreApplied", "RestoreRejectedError"):
        assert name in awtrixng.__all__
    assert awtrixng.RestoreResult.__module__ == "awtrixng.models.restore"
    assert awtrixng.RestoreApplied.__module__ == "awtrixng.models.restore"
    assert awtrixng.RestoreRejectedError.__module__ == "awtrixng.exceptions"


def test_the_firmware_export_is_exported() -> None:
    assert "FirmwareExport" in awtrixng.__all__
    assert awtrixng.FirmwareExport.__module__ == "awtrixng.backup"


def test_the_firmware_names_are_exported() -> None:
    for name in ("FirmwareUpdateResult", "FirmwareUpdateError"):
        assert name in awtrixng.__all__
    assert awtrixng.FirmwareUpdateResult.__module__ == "awtrixng.models.firmware"
    assert awtrixng.FirmwareUpdateError.__module__ == "awtrixng.exceptions"


def test_the_discovery_names_are_exported() -> None:
    for name in ("DiscoveredClock", "DiscoveryError"):
        assert name in awtrixng.__all__
    assert awtrixng.DiscoveredClock.__module__ == "awtrixng.models.discovery"
    assert awtrixng.DiscoveryError.__module__ == "awtrixng.exceptions"


def test_the_discovery_functions_are_not_exported_at_the_root() -> None:
    assert "discover" not in awtrixng.__all__
    assert "discover_async" not in awtrixng.__all__
    assert "discover_mdns" not in awtrixng.__all__
    assert "discover_mdns_async" not in awtrixng.__all__


def test_the_discovery_module_lists_the_four_functions() -> None:
    import awtrixng.discovery

    assert {
        "discover",
        "discover_async",
        "discover_mdns",
        "discover_mdns_async",
    } <= set(awtrixng.discovery.__all__)
