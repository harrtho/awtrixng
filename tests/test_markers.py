"""Tests for skipping marked tests and for guarding the integration tests."""

from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

_TESTS = Path(__file__).parent
# The conftest and what it imports.
_COPIED_FILES = ("__init__.py", "clients.py", "conftest.py")
# The same for the folder of the integration tests.
_INTEGRATION_FILES = ("__init__.py", "conftest.py", "guard.py")
_PYPROJECT = _TESTS.parent / "pyproject.toml"
_VARIABLES = (
    "AWTRIX_LINUX_URL",
    "AWTRIX_LINUX_ALLOW_REMOTE",
    "AWTRIX_TC001_URL",
    "AWTRIX_TC002_URL",
)
_MARKED_TESTS = """
import pytest


def test_unmarked() -> None:
    pass


@pytest.mark.hardware
def test_hardware() -> None:
    pass
"""
_INTEGRATION_TEST = """
import pytest


@pytest.mark.integration
def test_integration() -> None:
    pass
"""
# Tests without a marker, which must not run all the same.
_NEW_TESTS = """
def test_first() -> None:
    raise AssertionError("ran")


def test_second() -> None:
    raise AssertionError("ran")
"""
_FUNCTION_MARKER = """
import pytest


@pytest.mark.integration
def test_outside() -> None:
    raise AssertionError("ran")
"""
_MODULE_MARKER = """
import pytest

pytestmark = pytest.mark.integration


def test_outside() -> None:
    raise AssertionError("ran")
"""
# Added to the guard: it notes what it is asked to check, and accepts it.
_NOTING_GUARD = """

def check_target(url: str, *, allow_remote: bool) -> None:
    from pathlib import Path

    Path("checked").write_text(f"{url} {allow_remote}")
"""
_CLIENT_TEST = """
async def test_client(clock: object) -> None:
    pass
"""
_REDEFINED_URL = """
import pytest


@pytest.fixture(scope="session")
def linux_url() -> str:
    return "http://clock.invalid"


async def test_client(clock: object) -> None:
    raise AssertionError("ran")
"""
_PARAMETRIZED_URL = """
import pytest


@pytest.mark.parametrize("linux_url", ["http://clock.invalid"])
async def test_client(linux_url: str, clock: object) -> None:
    raise AssertionError("ran")
"""
# Nothing listens there, and nothing is sent to it.
_UNUSED_URL = "http://127.0.0.1:1"


def _make_project(pytester: pytest.Pytester) -> Path:
    """Create a project with the real configuration and return its tests folder."""
    pytester.makepyprojecttoml(_PYPROJECT.read_text(encoding="utf-8"))
    tests = pytester.mkdir("tests")
    for name in _COPIED_FILES:
        text = (_TESTS / name).read_text(encoding="utf-8")
        (tests / name).write_text(text, encoding="utf-8")
    (tests / "test_marked.py").write_text(_MARKED_TESTS, encoding="utf-8")
    return tests


def _make_integration_folder(
    tests: Path, source: str, guard_addition: str = ""
) -> None:
    """Create the integration folder of a project, with a module of tests."""
    folder = tests / "integration"
    folder.mkdir()
    for name in _INTEGRATION_FILES:
        text = (_TESTS / "integration" / name).read_text(encoding="utf-8")
        if name == "guard.py":
            text += guard_addition
        (folder / name).write_text(text, encoding="utf-8")
    (folder / "test_new.py").write_text(source, encoding="utf-8")


def _set_environment(
    monkeypatch: pytest.MonkeyPatch, environment: dict[str, str]
) -> None:
    for variable in _VARIABLES:
        monkeypatch.delenv(variable, raising=False)
    for variable, value in environment.items():
        monkeypatch.setenv(variable, value)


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
    _set_environment(monkeypatch, environment)
    # Run the real hook with the real configuration in a separate project.
    folder = _make_project(pytester) / "integration"
    # Without the guard of the real folder, which needs a server.
    folder.mkdir()
    (folder / "__init__.py").touch()
    (folder / "test_integration.py").write_text(_INTEGRATION_TEST, encoding="utf-8")

    result = pytester.runpytest_subprocess("--verbose")

    assert result.ret == pytest.ExitCode.OK
    result.stdout.fnmatch_lines_random(
        [
            "*::test_unmarked PASSED*",
            f"*::test_integration {integration}*",
            f"*::test_hardware {hardware}*",
        ]
    )


@pytest.mark.parametrize(
    ("environment", "outcome"),
    [
        ({}, "SKIPPED"),
        # Refused by the guard before anything is sent.
        ({"AWTRIX_LINUX_URL": "http://linux.invalid"}, "ERROR"),
    ],
)
def test_integration_folder_needs_no_markers_and_is_guarded(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
    environment: dict[str, str],
    outcome: str,
) -> None:
    _set_environment(monkeypatch, environment)
    _make_integration_folder(_make_project(pytester), _NEW_TESTS)

    result = pytester.runpytest_subprocess("--verbose")

    result.stdout.fnmatch_lines(
        [f"*::test_first {outcome}*", f"*::test_second {outcome}*"]
    )
    # The tests outside of the folder are not affected.
    result.stdout.fnmatch_lines(["*::test_unmarked PASSED*"])
    if outcome == "ERROR":
        result.stdout.fnmatch_lines(["*RefusedTargetError*AWTRIX_LINUX_ALLOW_REMOTE*"])
        result.assert_outcomes(passed=1, skipped=1, errors=2)
    else:
        result.assert_outcomes(passed=1, skipped=3)


@pytest.mark.parametrize(
    "environment",
    [{}, {"AWTRIX_LINUX_URL": _UNUSED_URL}],
    ids=["no server", "server"],
)
@pytest.mark.parametrize(
    ("folder", "source"),
    [(".", _FUNCTION_MARKER), ("integration_more", _MODULE_MARKER)],
    ids=["function", "module"],
)
def test_integration_marker_outside_of_the_folder_stops_the_run(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
    environment: dict[str, str],
    folder: str,
    source: str,
) -> None:
    _set_environment(monkeypatch, environment)
    outside = _make_project(pytester) / folder
    outside.mkdir(exist_ok=True)
    (outside / "test_outside.py").write_text(source, encoding="utf-8")

    result = pytester.runpytest_subprocess("--verbose")

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(
        ["ERROR: only tests in tests/integration *test_outside.py::test_outside"]
    )
    # No test ran.
    result.stdout.no_fnmatch_line("*PASSED*")
    result.stdout.no_fnmatch_line("*FAILED*")


@pytest.mark.parametrize(
    ("opt_out", "allowed"),
    [(None, False), ("", False), ("0", False), ("true", False), ("1", True)],
)
def test_guard_allows_other_hosts_only_if_the_variable_is_1(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
    opt_out: str | None,
    allowed: bool,
) -> None:
    environment = {"AWTRIX_LINUX_URL": _UNUSED_URL}
    if opt_out is not None:
        environment["AWTRIX_LINUX_ALLOW_REMOTE"] = opt_out
    _set_environment(monkeypatch, environment)
    _make_integration_folder(_make_project(pytester), _CLIENT_TEST, _NOTING_GUARD)

    result = pytester.runpytest_subprocess()

    # The unmarked test and the test with each of the two clients.
    result.assert_outcomes(passed=3, skipped=1)
    checked = (pytester.path / "checked").read_text(encoding="utf-8")
    assert checked == f"{_UNUSED_URL} {allowed}"


@pytest.mark.parametrize(
    "source", [_REDEFINED_URL, _PARAMETRIZED_URL], ids=["redefined", "parametrized"]
)
def test_replacing_the_url_does_not_remove_the_guard(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    _set_environment(monkeypatch, {"AWTRIX_LINUX_URL": "http://linux.invalid"})
    _make_integration_folder(_make_project(pytester), source)

    result = pytester.runpytest_subprocess()

    result.assert_outcomes(passed=1, skipped=1, errors=2)
    result.stdout.fnmatch_lines(["*RefusedTargetError*"])


@pytest.mark.parametrize(
    "source", [_REDEFINED_URL, _PARAMETRIZED_URL], ids=["redefined", "parametrized"]
)
def test_clients_do_not_connect_to_a_replaced_url(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    _set_environment(monkeypatch, {"AWTRIX_LINUX_URL": _UNUSED_URL})
    # The guard accepts the address of the variable, not the one of the test.
    _make_integration_folder(_make_project(pytester), source, _NOTING_GUARD)

    result = pytester.runpytest_subprocess()

    result.assert_outcomes(passed=1, skipped=1, errors=2)
    result.stdout.fnmatch_lines(["*linux_url must not be replaced*"])
