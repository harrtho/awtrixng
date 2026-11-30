"""Tests for skipping integration and hardware tests."""

from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

_TESTS = Path(__file__).parent
# The conftest and what it imports.
_COPIED_FILES = ("__init__.py", "clients.py", "conftest.py")
_PYPROJECT = _TESTS.parent / "pyproject.toml"
_VARIABLES = ("AWTRIX_LINUX_URL", "AWTRIX_TC001_URL", "AWTRIX_TC002_URL")
_MARKED_TESTS = """
import pytest


def test_unmarked() -> None:
    pass


@pytest.mark.integration
def test_integration() -> None:
    pass


@pytest.mark.hardware
def test_hardware() -> None:
    pass
"""


@pytest.mark.parametrize(
    ("environment", "integration", "hardware"),
    [
        ({}, "SKIPPED", "SKIPPED"),
        ({"AWTRIX_LINUX_URL": ""}, "SKIPPED", "SKIPPED"),
        ({"AWTRIX_LINUX_URL": "http://linux.invalid"}, "PASSED", "SKIPPED"),
        ({"AWTRIX_TC001_URL": "http://tc001.invalid"}, "SKIPPED", "PASSED"),
        ({"AWTRIX_TC002_URL": "http://tc002.invalid"}, "SKIPPED", "PASSED"),
    ],
)
def test_marked_tests_run_only_with_their_variables(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
    environment: dict[str, str],
    integration: str,
    hardware: str,
) -> None:
    for variable in _VARIABLES:
        monkeypatch.delenv(variable, raising=False)
    for variable, value in environment.items():
        monkeypatch.setenv(variable, value)
    # Run the real hook with the real configuration in a separate project.
    pytester.makepyprojecttoml(_PYPROJECT.read_text(encoding="utf-8"))
    tests = pytester.mkdir("tests")
    for name in _COPIED_FILES:
        text = (_TESTS / name).read_text(encoding="utf-8")
        (tests / name).write_text(text, encoding="utf-8")
    (tests / "test_marked.py").write_text(_MARKED_TESTS, encoding="utf-8")

    result = pytester.runpytest_subprocess("--verbose")

    assert result.ret == pytest.ExitCode.OK
    result.stdout.fnmatch_lines(
        [
            "*::test_unmarked PASSED*",
            f"*::test_integration {integration}*",
            f"*::test_hardware {hardware}*",
        ]
    )
