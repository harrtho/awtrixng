"""Tests that the folder of the hardware tests opens no connection by itself.

The real folder is copied into a project of its own, which runs with a plugin
that fails on any attempt to resolve a name or to connect. Variables with
addresses are set, as an owner would have them, but ``--hardware`` is not given
or the configuration is wrong, so that nothing may be sent.
"""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from awtrixng import NotFoundError
from tests.hardware.conftest import Names, remove_names
from tests.hardware.transport import check_request

pytest_plugins = ["pytester"]

_TESTS = Path(__file__).parent
_COPIED_FILES = (
    "__init__.py",
    "clients.py",
    "conftest.py",
    "discovery_fake.py",
    "mdns_fake.py",
    "pems.py",
    "routes.py",
    "unknown_fields.py",
)
_PYPROJECT = _TESTS.parent / "pyproject.toml"
_VARIABLES = tuple(
    f"AWTRIX_{clock}_{name}"
    for clock in ("TC001", "TC002")
    for name in ("URL", "USERNAME", "PASSWORD")
)
# The addresses are reserved for documentation, and nothing listens there.
_CONFIGURED = {
    "AWTRIX_TC001_URL": "http://tc001.invalid",
    "AWTRIX_TC001_USERNAME": "admin",
    "AWTRIX_TC001_PASSWORD": "hunter2",
    "AWTRIX_TC002_URL": "http://tc002.invalid",
}
_NO_NETWORK = """
import socket


def _refuse(*args: object, **kwargs: object) -> None:
    raise AssertionError("the network was used")


socket.socket.connect = _refuse
socket.socket.connect_ex = _refuse
socket.create_connection = _refuse
socket.getaddrinfo = _refuse
"""
_REPLACED_FIXTURES = """
import pytest


@pytest.fixture
def clock() -> object:
    return object()


def test_with_its_own_clock(clock: object) -> None:
    raise AssertionError("ran")
"""


def _make_project(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copy the real hardware tests into a project and return their folder."""
    for variable in _VARIABLES:
        monkeypatch.delenv(variable, raising=False)
    for variable, value in _CONFIGURED.items():
        monkeypatch.setenv(variable, value)
    pytester.makepyprojecttoml(_PYPROJECT.read_text(encoding="utf-8"))
    pytester.makepyfile(no_network=_NO_NETWORK)
    tests = pytester.mkdir("tests")
    for name in _COPIED_FILES:
        (tests / name).write_text(
            (_TESTS / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
    folder = tests / "hardware"
    folder.mkdir()
    for source in (_TESTS / "hardware").glob("*.py"):
        (folder / source.name).write_text(
            source.read_text(encoding="utf-8"), encoding="utf-8"
        )
    return folder


def test_a_plain_run_with_all_variables_set_skips_every_hardware_test(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _make_project(pytester, monkeypatch)
    count = len(list(folder.glob("test_*.py")))
    assert count >= 2

    result = pytester.runpytest_subprocess("-p", "no_network", "-rs")

    assert result.ret == pytest.ExitCode.OK
    outcomes = result.parseoutcomes()
    assert set(outcomes) == {"skipped"}
    assert outcomes["skipped"] > 0
    result.stdout.fnmatch_lines(["SKIPPED*needs --hardware*"])


def test_the_tests_are_collected_with_the_marker(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    _make_project(pytester, monkeypatch)

    result = pytester.runpytest_subprocess(
        "-p", "no_network", "-m", "hardware", "--collect-only", "-q"
    )

    assert result.ret == pytest.ExitCode.OK
    result.stdout.fnmatch_lines(["*test_read_only.py::test_the_state_is_read*"])
    result.stdout.fnmatch_lines(["*test_writes.py::test_an_indicator_is_set_*"])


@pytest.mark.parametrize(
    "options",
    [[], ["--hardware-writes"]],
    ids=["no option", "writes only"],
)
def test_the_hardware_folder_alone_sends_nothing_without_the_option(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, options: list[str]
) -> None:
    _make_project(pytester, monkeypatch)

    result = pytester.runpytest_subprocess(
        "-p", "no_network", "tests/hardware", *options
    )

    # Without --hardware, --hardware-writes is a usage error, and nothing runs.
    if options:
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        result.stderr.fnmatch_lines(["ERROR: --hardware-writes needs --hardware"])
    else:
        assert result.ret == pytest.ExitCode.OK
        assert set(result.parseoutcomes()) == {"skipped"}


def test_a_test_that_replaces_a_fixture_is_still_skipped(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _make_project(pytester, monkeypatch)
    (folder / "test_replaced.py").write_text(_REPLACED_FIXTURES, encoding="utf-8")

    result = pytester.runpytest_subprocess(
        "-p", "no_network", "tests/hardware/test_replaced.py"
    )

    assert result.ret == pytest.ExitCode.OK
    assert result.parseoutcomes() == {"skipped": 1}


def test_a_half_login_fails_before_anything_is_sent(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    _make_project(pytester, monkeypatch)
    monkeypatch.delenv("AWTRIX_TC001_PASSWORD")

    result = pytester.runpytest_subprocess(
        "-p", "no_network", "--hardware", "-k", "tc001"
    )

    # The network plugin would turn a connection into an error of its own.
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(["*AWTRIX_TC001_USERNAME*AWTRIX_TC001_PASSWORD*"])
    output = result.stdout.str() + result.stderr.str()
    assert "the network was used" not in output
    assert not any(secret in output for secret in ("hunter2", "tc001.invalid"))


async def test_every_name_is_cleaned_up_although_one_fails() -> None:
    done: list[str] = []

    def fails_for(prefix: str) -> Any:
        def act(name: str) -> None:
            done.append(f"{prefix} {name}")
            if name.endswith("-bad"):
                raise ValueError(name)

        return act

    clock = SimpleNamespace(
        notifications=SimpleNamespace(dismiss=fails_for("dismiss")),
        apps=SimpleNamespace(delete=fails_for("delete")),
    )
    handed_out = Names(
        apps=["awtrixng-hw-bad", "awtrixng-hw-a"],
        notifications=["awtrixng-hw-bad", "awtrixng-hw-n"],
    )

    with pytest.raises(ValueError, match="awtrixng-hw-bad"):
        await remove_names(clock, handed_out)  # type: ignore[arg-type]

    assert done == [
        "dismiss awtrixng-hw-bad",
        "dismiss awtrixng-hw-n",
        "delete awtrixng-hw-bad",
        "delete awtrixng-hw-a",
    ]


async def test_a_name_that_is_gone_does_not_stop_the_cleanup() -> None:
    done: list[str] = []

    def act(name: str) -> None:
        done.append(name)
        if name.endswith("-gone"):
            raise NotFoundError(404, "not_found")

    clock = SimpleNamespace(
        notifications=SimpleNamespace(dismiss=act), apps=SimpleNamespace(delete=act)
    )
    handed_out = Names(
        apps=["awtrixng-hw-gone", "awtrixng-hw-a"],
        notifications=["awtrixng-hw-gone", "awtrixng-hw-n"],
    )

    await remove_names(clock, handed_out)  # type: ignore[arg-type]

    assert done == [
        "awtrixng-hw-gone",
        "awtrixng-hw-n",
        "awtrixng-hw-gone",
        "awtrixng-hw-a",
    ]


def test_the_names_that_are_handed_out_pass_the_safety_transport() -> None:
    names = Names()
    app = names.app("many")
    notification = names.notification("note")
    switched = names.switched_app("many-switch")

    for method, path, content in [
        ("PUT", f"/api/v1/apps/pushed/{app}", b"{}"),
        ("DELETE", f"/api/v1/apps/{app}", None),
        ("DELETE", f"/api/v1/notifications/{notification}", None),
        ("PUT", f"/api/v1/apps/{switched}/enabled", b"true"),
    ]:
        request = httpx.Request(method, f"http://clock.invalid{path}", content=content)
        check_request(request, writes=True)


async def test_an_app_that_was_switched_off_is_switched_on_before_it_is_deleted() -> (
    None
):
    done: list[str] = []

    def switch(name: str, enabled: bool) -> None:
        done.append(f"switch {name} {enabled}")

    def delete(name: str) -> None:
        done.append(f"delete {name}")

    clock = SimpleNamespace(
        notifications=SimpleNamespace(dismiss=lambda name: None),
        apps=SimpleNamespace(set_enabled=switch, delete=delete),
    )
    handed_out = Names()
    handed_out.switched_app("off")
    handed_out.app("plain")

    await remove_names(clock, handed_out)  # type: ignore[arg-type]

    assert done == [
        "switch awtrixng-hw-off True",
        "delete awtrixng-hw-off",
        "delete awtrixng-hw-plain",
    ]


async def test_a_failed_switch_on_does_not_stop_the_deletion() -> None:
    done: list[str] = []

    def switch(name: str, enabled: bool) -> None:
        raise ValueError(name)

    clock = SimpleNamespace(
        notifications=SimpleNamespace(dismiss=lambda name: None),
        apps=SimpleNamespace(set_enabled=switch, delete=lambda name: done.append(name)),
    )
    handed_out = Names()
    handed_out.switched_app("off")

    with pytest.raises(ValueError, match="awtrixng-hw-off"):
        await remove_names(clock, handed_out)  # type: ignore[arg-type]

    assert done == ["awtrixng-hw-off"]
