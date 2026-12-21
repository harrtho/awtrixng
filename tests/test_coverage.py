"""Tests that every routed feature is complete: in the code, the docs and the guard.

The features are those of ``tests/routes.py``, and their names in Python are
those of section 4 of the feature specification. A feature that is added to the
table of routes must be a method of both clients, be named in the README and the
changelog, have been decided on by the transport of the hardware tests, and have
a row in the table of routes in ``docs/platforms.md``.
"""

import inspect
import re
from pathlib import Path

import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient
from tests.hardware import transport
from tests.hardware.transport import (
    NEVER_READ_FEATURES,
    READ_METHODS,
    REFUSED_FEATURES,
    REVERSIBLE_FEATURES,
)
from tests.routes import ROUTES
from tests.test_docs import _prose
from tests.test_hardware_transport import _concrete, _passes
from tests.test_routes import _SPECIFICATION

_ROOT = Path(__file__).parent.parent
_README = _prose((_ROOT / "README.md").read_text(encoding="utf-8"))
_CHANGELOG = _prose((_ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
_PLATFORMS = (_ROOT / "docs" / "platforms.md").read_text(encoding="utf-8")
_FEATURES = sorted({route.feature for route in ROUTES})


def _python_names() -> dict[str, list[str]]:
    """Return the names of the calls of each feature in section 4 of the spec.

    A name without a dot continues the one before it (``display.on()``,
    ``off()``). One with no earlier name is no call of the clients and is left
    out.
    """
    text = _SPECIFICATION.read_text(encoding="utf-8")
    section = text.split("\n## 4. ")[1].split("\n## 5. ")[0]
    names: dict[str, list[str]] = {}
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if not cells or re.fullmatch(r"F[0-9]{2}", cells[0]) is None:
            continue
        owner = ""
        names[cells[0]] = []
        for call in re.findall(r"`([^`]+)`", cells[3]):
            name = call.split("(")[0]
            if "." in name:
                owner = name.rpartition(".")[0]
            elif owner:
                name = f"{owner}.{name}"
            else:
                continue
            names[cells[0]].append(name)
    return names


_NAMES = _python_names()
_CALLS = [(feature, name) for feature in _FEATURES for name in _NAMES[feature]]


def _mentioned(text: str) -> set[str]:
    """Return the calls in backticks of a text, without their arguments."""
    return {
        span.split("(")[0].removeprefix("clock.")
        for span in re.findall(r"`([^`\n]+)`", text)
    }


_IN_README = _mentioned(_README)
_IN_CHANGELOG = _mentioned(_CHANGELOG)


def test_every_routed_feature_has_a_call_in_the_specification() -> None:
    assert [feature for feature in _FEATURES if not _NAMES[feature]] == []


@pytest.mark.parametrize(("feature", "name"), _CALLS)
def test_the_call_of_a_feature_is_a_method_of_the_sync_client(
    feature: str, name: str
) -> None:
    with AwtrixClient("http://clock.invalid") as client:
        target = client
        for part in name.split("."):
            target = getattr(target, part)

        assert inspect.ismethod(target), feature
        assert not inspect.iscoroutinefunction(target), feature


@pytest.mark.parametrize(("feature", "name"), _CALLS)
def test_the_call_of_a_feature_is_a_coroutine_of_the_async_client(
    feature: str, name: str
) -> None:
    client = AsyncAwtrixClient("http://clock.invalid")
    target = client
    for part in name.split("."):
        target = getattr(target, part)

    if name == "device.follow_logs":
        # It returns an asynchronous generator, which is used with ``async for``.
        assert not inspect.iscoroutinefunction(target), feature
        assert callable(target), feature
        return
    assert inspect.iscoroutinefunction(target), feature


@pytest.mark.parametrize(("feature", "name"), _CALLS)
def test_the_call_of_a_feature_is_named_in_the_readme(feature: str, name: str) -> None:
    assert name in _IN_README, feature


@pytest.mark.parametrize(("feature", "name"), _CALLS)
def test_the_call_of_a_feature_is_named_in_the_changelog(
    feature: str, name: str
) -> None:
    assert name in _IN_CHANGELOG, feature


# What the transport of the hardware tests decided.


def _read_path(feature: str) -> str:
    """Return a path of a read of the feature, as the tests of the transport send it."""
    route = next(route for route in ROUTES if route.feature == feature)
    path = _concrete(route.path)
    if feature == "F45":
        # The listing passes with no query or a folder of the four.
        return f"{path}?dir=/ICONS"
    if feature == "F48":
        return "/ICONS/a.gif"
    return path


@pytest.mark.parametrize("feature", _FEATURES)
def test_every_routed_feature_is_decided_on_by_the_transport(feature: str) -> None:
    routes = [route for route in ROUTES if route.feature == feature]
    changes = any(route.method not in READ_METHODS for route in routes)

    if feature == "F53" or feature in NEVER_READ_FEATURES:
        # The source and the settings and the data of a script and the values that
        # scripts share are only read, but the transport refuses them with every
        # option: they are decided on by a rule of their own.
        assert feature not in REVERSIBLE_FEATURES | REFUSED_FEATURES
        assert not _passes("GET", _read_path(feature), writes=False)
        assert not _passes("GET", _read_path(feature), writes=True)
    elif changes:
        assert (feature in REVERSIBLE_FEATURES) != (feature in REFUSED_FEATURES)
    else:
        assert feature not in REVERSIBLE_FEATURES | REFUSED_FEATURES
        assert _passes("GET", _read_path(feature), writes=False)


def _explanations() -> list[str]:
    """Return the paragraphs of the docstring and the comments of the transport.

    A comment is a paragraph of its own for every run of comment lines.
    """
    blocks = (transport.__doc__ or "").split("\n\n")
    run: list[str] = []
    for line in [*inspect.getsource(transport).splitlines(), ""]:
        if line.strip().startswith("#"):
            run.append(line.strip().removeprefix("#").strip())
        elif run:
            blocks.append(" ".join(run))
            run = []
    return blocks


@pytest.mark.parametrize("feature", sorted(REFUSED_FEATURES))
def test_a_refused_feature_is_explained_in_the_transport(feature: str) -> None:
    # The feature must be named in a paragraph that says that it is refused.
    assert any(
        re.search(rf"\b{feature}\b", block) and "refused" in block
        for block in _explanations()
    ), feature


# The table of routes of docs/platforms.md.


def _table() -> dict[str, set[tuple[str, str]]]:
    """Return the methods and paths of the rows of the table of the routes."""
    section = _PLATFORMS.split("### Checked by the integration tests")[1]
    section = section.split("\n#### ")[0]
    rows: dict[str, set[tuple[str, str]]] = {}
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if not cells or re.fullmatch(r"F[0-9]{2}", cells[0]) is None:
            continue
        assert cells[0] not in rows, f"{cells[0]} has two rows"
        method = ""
        rows[cells[0]] = set()
        for operation in re.findall(r"`([^`]+)`", cells[1]):
            *given, path = operation.split()
            method = given[0] if given else method
            rows[cells[0]].add((method, path))
    return rows


@pytest.mark.parametrize("feature", _FEATURES)
def test_every_routed_feature_has_a_row_in_the_table_of_routes(feature: str) -> None:
    expected = {
        (route.method, route.path) for route in ROUTES if route.feature == feature
    }

    assert _table().get(feature) == expected


def test_the_table_of_routes_has_rows_of_routed_features_only() -> None:
    assert sorted(_table()) == _FEATURES


# The hardware read tests that were run on the clocks, which three pages list alike.

_UNRUN_FIRST = "Six hardware tests are written and were not run"
_FIRST = "The owner reported that all tests of `tests/hardware` passed"
_LAST = "hardware test plays, uploads, deletes, renames or saves anything."
_PAGES = ("README.md", "docs/releasing.md", "docs/platforms.md")
_READ_TESTS = (
    "test_the_audio_state_is_read",
    "test_the_stations_are_read",
    "test_the_melodies_are_read",
    "test_the_mp3s_are_read",
    "test_the_files_are_read",
    "test_the_icon_origins_are_read",
)


def _run_block(page: str) -> str:
    """Return the block about the tests that were run, on one line."""
    text = (_ROOT / page).read_text(encoding="utf-8")
    start = text.find(_FIRST)
    assert start >= 0, f"{page} does not hold the block, which starts '{_FIRST}'"
    end = text.find(_LAST, start)
    assert end >= 0, f"the block of {page} does not end with '{_LAST}'"
    end += len(_LAST)
    return " ".join(text[start:end].split())


@pytest.mark.parametrize("page", _PAGES[1:])
def test_the_tests_that_were_run_are_listed_alike_on_every_page(page: str) -> None:
    assert _run_block(page) == _run_block("README.md")


def test_the_tests_that_were_run_exist_and_are_listed() -> None:
    """Check that each named test is an ``async def name(`` of the read tests."""
    source = (_ROOT / "tests" / "hardware" / "test_read_only.py").read_text("utf-8")
    named = re.findall(r"`(test_[a-z0-9_]+)`", _run_block("README.md"))

    assert tuple(named) == _READ_TESTS
    for name in named:
        assert f"async def {name}(" in source


@pytest.mark.parametrize("page", _PAGES)
def test_no_page_claims_that_the_read_tests_were_not_run(page: str) -> None:
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())

    assert _UNRUN_FIRST not in text


def test_only_the_sections_up_to_0_4_0_of_the_changelog_keep_the_old_block() -> None:
    """Check that the unreleased section and that of 0.5.0 lack the old block."""
    text = (_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    unreleased = text[text.index("## [Unreleased]") : text.index("## [0.4.0]")]

    assert _UNRUN_FIRST not in " ".join(unreleased.split())


def test_the_docstrings_of_the_read_tests_do_not_claim_they_were_not_run() -> None:
    source = (_ROOT / "tests" / "hardware" / "test_read_only.py").read_text("utf-8")

    assert "NOT run on a clock" not in source


_SCRIPTS_SENTENCE = (
    "No hardware test reads or writes a script: the hardware transport refuses every "
    "script request (F53 to F64) with every option, and everything about the scripts "
    "was seen on `awtrix-linux` only."
)


_SYSTEM_SENTENCE = (
    "No hardware test reads or changes the configuration of the system or scans for "
    "Wi-Fi networks: the hardware transport refuses every request to `/api/v1/system` "
    "and below it (F65 to F67) with every option, whatever its method, body or query. "
    "What is known about the system was seen on `awtrix-linux` only, and the scan could "
    "only be seen there with an empty list."
)


_DEVICE_SENTENCE = (
    "No hardware test reboots the clock, puts it to sleep or resets it to its "
    "factory state: the hardware transport refuses every request below "
    "`/api/v1/device/` (F05 to F07) with every option, whatever its method, body or "
    "query. What is known about the reboot, the sleep and the factory reset was seen "
    "on `awtrix-linux` only."
)


_LOGS_SENTENCE = (
    "No hardware test reads the log: the hardware transport refuses every request to "
    "a path that starts with `/api/v1/logs` (F08) with every option, whatever its "
    "method, body or query. What is known about the log was seen on `awtrix-linux` "
    "only."
)


_SCRIPT_HOST_SENTENCE = (
    "No hardware test reads the status of the script host or acts for it: the "
    "hardware transport refuses every request to a path that starts with "
    "`/api/v1/scripthost` (F70 and F71) with every option, whatever its method, "
    "body or query. What is known about the script host was seen on `awtrix-linux` "
    "only."
)


_GAMEPAD_SENTENCE = (
    "No hardware test reads or changes the gamepads: the hardware transport refuses "
    "every request to a path that starts with `/api/v1/gamepad` (F72 to F76) with "
    "every option, whatever its method, body or query. What is known about the "
    "gamepads was seen on `awtrix-linux` only, and without Bluetooth."
)


_MQTT_TLS_SENTENCE = (
    "No hardware test reads or changes the MQTT trust: the hardware transport refuses "
    "every request to a path that starts with `/api/v1/mqtt` (F77 to F79) with every "
    "option, whatever its method, body or query. What is known about it was seen on "
    "`awtrix-linux` only."
)


_VOICE_SENTENCE = (
    "No hardware test reads or changes the voice assistant: the hardware transport "
    "refuses every request to a path that starts with `/api/v1/voice` (F80 to F82) "
    "with every option, whatever its method, body or query. The routes of the voice "
    "assistant were not seen on a clock."
)


_SPEECH_SENTENCE = (
    "No hardware test reads or changes the speech voice: the hardware transport "
    "refuses every request to a path that starts with `/api/v1/speech` (F83 to F85) "
    "with every option, whatever its method, body or query. The routes of the "
    "speech voice were not seen on a clock."
)


_ACTIVATION_SENTENCE = (
    "No hardware test reads or changes the activation answer: the hardware "
    "transport refuses every request to a path that starts with "
    "`/api/v1/activation` (F86 and F87) with every option, whatever its method, "
    "body or query. The routes of the activation were not seen on a clock."
)


_OAUTH_SENTENCE = (
    "No hardware test reads or changes the script sign-ins: the hardware "
    "transport refuses every request to a path that starts with "
    "`/api/v1/oauth` (F88 to F93) with every option, whatever its method, "
    "body or query. What is known about them was seen on `awtrix-linux` only."
)


_SECRETS_SENTENCE = (
    "No hardware test reads or changes the API keys: the hardware transport "
    "refuses every request to a path that starts with `/api/v1/secrets` "
    "(F94 to F97) with every option, whatever its method, body or query. What "
    "is known about them was seen on `awtrix-linux` only."
)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_scripts_follows_the_block_on_every_page(
    page: str,
) -> None:
    """Check that no hardware test of scripts is claimed, beside the block."""
    text = (_ROOT / page).read_text(encoding="utf-8")
    end = text.index(_LAST, text.index(_FIRST)) + len(_LAST)

    assert " ".join(text[end:].split()).startswith(_SCRIPTS_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_system_follows_the_one_about_the_scripts(
    page: str,
) -> None:
    """Check that no hardware test of the system is claimed, beside the block."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_SCRIPTS_SENTENCE) + len(_SCRIPTS_SENTENCE)

    assert text[start:].lstrip().startswith(_SYSTEM_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_device_follows_the_one_about_the_system(
    page: str,
) -> None:
    """Check that no hardware test reboots or sleeps, beside the system sentence."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_SYSTEM_SENTENCE) + len(_SYSTEM_SENTENCE)

    assert text[start:].lstrip().startswith(_DEVICE_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_log_follows_the_one_about_the_device(
    page: str,
) -> None:
    """Check that no hardware test reads the log, beside the device sentence."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_DEVICE_SENTENCE) + len(_DEVICE_SENTENCE)

    assert text[start:].lstrip().startswith(_LOGS_SENTENCE)


def test_the_guide_of_the_scripts_has_no_table_of_refusals() -> None:
    guide = (_ROOT / "docs" / "scripts.md").read_text(encoding="utf-8")

    assert "| Input | Error |" not in guide


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_script_host_follows_the_one_about_the_log(
    page: str,
) -> None:
    """Check that no hardware test reads the script host, beside the log sentence."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_LOGS_SENTENCE) + len(_LOGS_SENTENCE)

    assert text[start:].lstrip().startswith(_SCRIPT_HOST_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_gamepads_follows_the_one_about_the_script_host(
    page: str,
) -> None:
    """Check that no hardware test reads the gamepads, beside the script host."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_SCRIPT_HOST_SENTENCE) + len(_SCRIPT_HOST_SENTENCE)

    assert text[start:].lstrip().startswith(_GAMEPAD_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_mqtt_trust_follows_the_one_about_the_gamepads(
    page: str,
) -> None:
    """Check that no hardware test changes the MQTT trust, beside the gamepads."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_GAMEPAD_SENTENCE) + len(_GAMEPAD_SENTENCE)

    assert text[start:].lstrip().startswith(_MQTT_TLS_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_voice_assistant_follows_the_one_about_the_mqtt_trust(
    page: str,
) -> None:
    """Check that no hardware test uses the voice assistant, beside the MQTT trust."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_MQTT_TLS_SENTENCE) + len(_MQTT_TLS_SENTENCE)

    assert text[start:].lstrip().startswith(_VOICE_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_speech_voice_follows_the_one_about_the_voice_assistant(
    page: str,
) -> None:
    """Check that no hardware test reads the speech voice, beside the assistant."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_VOICE_SENTENCE) + len(_VOICE_SENTENCE)

    assert text[start:].lstrip().startswith(_SPEECH_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_activation_follows_the_one_about_the_speech_voice(
    page: str,
) -> None:
    """Check that no hardware test reads the activation, beside the speech voice."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_SPEECH_SENTENCE) + len(_SPEECH_SENTENCE)

    assert text[start:].lstrip().startswith(_ACTIVATION_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_script_sign_ins_follows_the_one_about_the_activation(
    page: str,
) -> None:
    """Check that no hardware test reads the sign-ins, beside the activation."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_ACTIVATION_SENTENCE) + len(_ACTIVATION_SENTENCE)

    assert text[start:].lstrip().startswith(_OAUTH_SENTENCE)


@pytest.mark.parametrize("page", _PAGES)
def test_the_sentence_about_the_api_keys_follows_the_one_about_the_script_sign_ins(
    page: str,
) -> None:
    """Check that no hardware test reads the API keys, beside the sign-ins."""
    text = " ".join((_ROOT / page).read_text(encoding="utf-8").split())
    start = text.index(_OAUTH_SENTENCE) + len(_OAUTH_SENTENCE)

    assert text[start:].lstrip().startswith(_SECRETS_SENTENCE)
