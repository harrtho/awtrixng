"""Tests of the choice of the address that a worker of the integration tests takes.

The helper reads the environment only, and nothing here uses the network.
"""

import pytest

from tests.integration.conftest import _own_url

_VARIABLES = ("AWTRIX_LINUX_URL", "AWTRIX_LINUX_URLS", "PYTEST_XDIST_WORKER")
_A = "http://127.0.0.1:1"
_B = "http://127.0.0.1:2"
_C = "http://127.0.0.1:3"


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in _VARIABLES:
        monkeypatch.delenv(variable, raising=False)


@pytest.mark.parametrize(
    ("worker", "expected"), [("gw0", _A), ("gw1", _B), ("gw2", _C)]
)
def test_a_worker_takes_the_address_at_its_number(
    monkeypatch: pytest.MonkeyPatch, worker: str, expected: str
) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URLS", f"{_A},{_B},{_C}")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", worker)
    assert _own_url() == expected


def test_a_worker_without_an_address_of_its_own_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URLS", f"{_A},{_B}")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw2")
    with pytest.raises(pytest.fail.Exception, match="no program of its own"):
        _own_url()


def test_a_second_worker_does_not_share_the_single_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URL", _A)
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    assert _own_url() == _A
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw1")
    with pytest.raises(pytest.fail.Exception, match="no program of its own"):
        _own_url()


def test_empty_entries_are_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URLS", f", {_A} ,,{_B},")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw1")
    assert _own_url() == _B
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw2")
    with pytest.raises(pytest.fail.Exception, match="no program of its own"):
        _own_url()


def test_a_process_without_xdist_takes_the_first_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URLS", f"{_A},{_B}")
    assert _own_url() == _A


def test_the_list_takes_precedence_over_the_single_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URL", _C)
    monkeypatch.setenv("AWTRIX_LINUX_URLS", f"{_A},{_B}")
    assert _own_url() == _A


def test_the_single_address_is_used_without_a_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URL", _C)
    monkeypatch.setenv("AWTRIX_LINUX_URLS", " , ")
    assert _own_url() == _C


def test_an_address_that_is_listed_twice_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URLS", f"{_A},{_B},{_A}")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw1")
    with pytest.raises(pytest.fail.Exception, match="names an address twice"):
        _own_url()


@pytest.mark.parametrize("worker", ["master", "gw", "gwx", "gw-1", "worker1", ""])
def test_a_worker_with_another_name_fails(
    monkeypatch: pytest.MonkeyPatch, worker: str
) -> None:
    monkeypatch.setenv("AWTRIX_LINUX_URLS", f"{_A},{_B}")
    monkeypatch.setenv("PYTEST_XDIST_WORKER", worker)
    with pytest.raises(pytest.fail.Exception, match="not named gw"):
        _own_url()
