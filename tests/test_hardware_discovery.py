"""Tests that keep the discoveries away from the hardware tests.

The UDP discovery is a broadcast and the mDNS discovery a multicast query, and
both reach every host of the network, so no hardware test may send them. Nothing
here is sent anywhere.
"""

import ast
from pathlib import Path

_HARDWARE = Path(__file__).parent / "hardware"


def _modules() -> list[Path]:
    return sorted(_HARDWARE.rglob("*.py"))


def test_there_are_hardware_modules_to_check() -> None:
    assert _modules()


def test_no_hardware_module_imports_the_discovery() -> None:
    for path in _modules():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                names = [base, *(f"{base}.{alias.name}" for alias in node.names)]
            else:
                continue
            assert not any(
                name == "awtrixng.discovery" or name.startswith("awtrixng.discovery.")
                for name in names
            ), path.name


def test_no_hardware_module_names_the_request_of_the_discovery() -> None:
    for path in _modules():
        text = path.read_text(encoding="utf-8")
        assert "FIND_AWTRIXNG" not in text, path.name
        assert "discover_async" not in text, path.name
        assert "discover(" not in text, path.name


def test_no_hardware_module_reaches_the_discovery_by_name() -> None:
    # This catches importlib.import_module("awtrixng.discovery"), `import awtrixng`
    # followed by `awtrixng.discovery`, and `__import__`.
    for path in _modules():
        text = path.read_text(encoding="utf-8").lower()
        assert "discovery" not in text, path.name


def test_no_hardware_module_mentions_the_mdns_discovery() -> None:
    # The query of mDNS goes to the multicast group that every host reads, so it
    # is kept away from the hardware tests like the broadcast of the UDP one.
    for path in _modules():
        text = path.read_text(encoding="utf-8").lower()
        for word in ("zeroconf", "mdns", "discover_mdns", "_awtrixng._tcp"):
            assert word not in text, (path.name, word)
