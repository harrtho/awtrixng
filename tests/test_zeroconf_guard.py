"""Tests for the guard that keeps every test from starting the real zeroconf.

The guard replaces the constructors before they can bind a socket, so nothing
here reaches the network.
"""

import importlib.util

import pytest

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("zeroconf") is None, reason="zeroconf is not installed"
)


def test_the_core_of_zeroconf_refuses_to_start(refused_zeroconf: list[str]) -> None:
    import zeroconf

    with pytest.raises(AssertionError, match="opens the network"):
        zeroconf.Zeroconf()

    assert refused_zeroconf == ["Zeroconf"]
    refused_zeroconf.clear()


def test_the_asyncio_form_refuses_to_start(refused_zeroconf: list[str]) -> None:
    from zeroconf import IPVersion
    from zeroconf.asyncio import AsyncZeroconf

    with pytest.raises(AssertionError, match="opens the network"):
        AsyncZeroconf(ip_version=IPVersion.V4Only)

    assert refused_zeroconf == ["AsyncZeroconf"]
    refused_zeroconf.clear()


@pytest.mark.parametrize(
    ("module", "function", "name"),
    [
        ("zeroconf._core", "create_sockets", "create_sockets"),
        ("zeroconf._utils.net", "create_sockets", "net.create_sockets"),
        ("zeroconf._utils.net", "new_socket", "new_socket"),
    ],
)
def test_the_functions_that_make_the_sockets_refuse_to_run(
    refused_zeroconf: list[str], module: str, function: str, name: str
) -> None:
    owner = importlib.import_module(module)

    with pytest.raises(AssertionError, match="opens the network"):
        getattr(owner, function)(("127.0.0.1", 5353))

    assert refused_zeroconf == [name]
    refused_zeroconf.clear()


def test_a_change_of_the_internals_of_zeroconf_fails_with_a_clear_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import zeroconf._utils.net

    from tests.mdns_fake import guard_zeroconf

    monkeypatch.delattr(zeroconf._utils.net, "new_socket")

    with pytest.raises(pytest.fail.Exception, match="internals of zeroconf 0"):
        guard_zeroconf(monkeypatch)
