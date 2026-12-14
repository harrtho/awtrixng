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
