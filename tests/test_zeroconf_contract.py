"""Check that the real zeroconf has the names that the mDNS discovery uses.

The tests of the discovery use a fake. This file is the one place that looks at
the real package, and it only reads names and signatures: nothing is built and no
socket is opened.
"""

import inspect

import pytest

zeroconf = pytest.importorskip("zeroconf")
zeroconf_asyncio = pytest.importorskip("zeroconf.asyncio")


# The guard of the tests replaces the constructors while a test runs, so their
# signatures are read once, when the module is imported.
_CORE_PARAMETERS = list(inspect.signature(zeroconf_asyncio.AsyncZeroconf).parameters)


def _parameters(function: object) -> list[str]:
    return list(inspect.signature(function).parameters)  # type: ignore[arg-type]


def test_the_core_takes_the_ip_version() -> None:
    assert "ip_version" in _CORE_PARAMETERS
    assert inspect.iscoroutinefunction(zeroconf_asyncio.AsyncZeroconf.async_close)
    assert zeroconf.IPVersion.V4Only


def test_the_browser_takes_the_core_the_type_and_handlers() -> None:
    parameters = _parameters(zeroconf_asyncio.AsyncServiceBrowser.__init__)

    assert parameters[1:3] == ["zeroconf", "type_"]
    assert "handlers" in parameters
    assert inspect.iscoroutinefunction(
        zeroconf_asyncio.AsyncServiceBrowser.async_cancel
    )


def test_the_service_info_has_the_calls_of_the_resolution() -> None:
    info = zeroconf_asyncio.AsyncServiceInfo

    assert _parameters(info.async_request)[:3] == ["self", "zc", "timeout"]
    assert inspect.iscoroutinefunction(info.async_request)
    assert _parameters(info.load_from_cache)[:2] == ["self", "zc"]
    assert _parameters(info.parsed_addresses) == ["self", "version"]
    for attribute in ("port", "server", "properties", "name"):
        assert hasattr(info, attribute)


def test_the_handler_is_called_with_the_state_changes_of_zeroconf() -> None:
    changes = {change.name for change in zeroconf.ServiceStateChange}

    assert {"Added", "Removed", "Updated"} <= changes
