"""Tests for the list of the apps."""

import json
from typing import Any

import pytest

import awtrixng
from awtrixng import (
    AppInfo,
    InvalidResponseError,
    ResponseModel,
    ScriptDisplayRequirement,
    ScriptErrorInfo,
    ScriptMeta,
    ScriptNeed,
    ScriptRequirement,
)
from awtrixng._requests.apps import list_apps
from awtrixng._requests.base import read_answer
from awtrixng.models.base import UNSET
from tests.answers import (
    ABSENT_APP,
    APP_LIST,
    BUILTIN_APP,
    FAILED_SCRIPT_APP,
    HEADLESS_SCRIPT_APP,
    MODULE_APP,
    ON_DEMAND_SCRIPT_APP,
    PUSHED_APP,
    SCRIPT_APP,
)
from tests.unknown_fields import unknown_fields

# The names in Python and on the wire.
_WIRE_NAMES: dict[type[ResponseModel], dict[str, str]] = {
    AppInfo: {
        "name": "name",
        "enabled": "enabled",
        "in_loop": "inLoop",
        "slot": "slot",
        "present": "present",
        "origin": "origin",
        "import_name": "import",
        "icon": "icon",
        "skipped": "skipped",
        "headless": "headless",
        "ondemand": "ondemand",
        "config": "config",
        "error": "error",
        "meta": "meta",
    },
    ScriptErrorInfo: {"message": "message", "line": "line", "hook": "hook"},
    ScriptMeta: {
        "name": "name",
        "desc": "desc",
        "author": "author",
        "version": "version",
        "icons": "icons",
        "requires": "requires",
        "needs": "needs",
        "display": "display",
    },
    ScriptRequirement: {"name": "name", "hub": "hub", "missing": "missing"},
    ScriptNeed: {"name": "name", "missing": "missing"},
    ScriptDisplayRequirement: {
        "width": "width",
        "height": "height",
        "fits": "fits",
    },
}
_ENTRIES = [
    BUILTIN_APP,
    PUSHED_APP,
    ABSENT_APP,
    MODULE_APP,
    SCRIPT_APP,
    FAILED_SCRIPT_APP,
    HEADLESS_SCRIPT_APP,
    ON_DEMAND_SCRIPT_APP,
]
_ENTRY_IDS = [
    "builtin",
    "pushed",
    "absent",
    "module",
    "script",
    "failed-script",
    "headless-script",
    "on-demand-script",
]


def _parse(answer: dict[str, Any]) -> AppInfo:
    return AppInfo.model_validate_json(json.dumps(answer))


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_wire_names(model: type[ResponseModel]) -> None:
    names = {name: field.alias for name, field in model.model_fields.items()}

    assert names == _WIRE_NAMES[model]


@pytest.mark.parametrize("model", _WIRE_NAMES)
def test_model_is_exported(model: type[ResponseModel]) -> None:
    assert model.__name__ in awtrixng.__all__


@pytest.mark.parametrize("answer", _ENTRIES, ids=_ENTRY_IDS)
def test_every_key_of_an_entry_is_known(answer: dict[str, Any]) -> None:
    assert unknown_fields(_parse(answer)) == []


@pytest.mark.parametrize("answer", _ENTRIES, ids=_ENTRY_IDS)
def test_entry_is_read_completely(answer: dict[str, Any]) -> None:
    dumped = _parse(answer).model_dump(mode="json", by_alias=True, exclude_unset=True)

    assert dumped == answer


def test_built_in_app_is_read() -> None:
    app = _parse(BUILTIN_APP)

    assert app.name == "Date"
    assert app.origin == "builtin"
    assert app.slot is None
    assert (app.enabled, app.in_loop, app.present, app.config) == (True,) * 4
    assert app.icon is None


def test_pushed_app_is_read_with_its_icon() -> None:
    app = _parse(PUSHED_APP)

    assert app.origin == "pushed"
    assert app.slot == 2
    assert app.icon == "4711"
    assert app.config is None


def test_absent_app_has_no_origin() -> None:
    app = _parse(ABSENT_APP)

    assert app.origin is None
    assert "origin" in app.model_fields_set
    assert app.present is False
    assert app.in_loop is False
    assert app.enabled is True


def test_module_is_read_with_few_fields() -> None:
    module = _parse(MODULE_APP)

    assert module.import_name == "mathx"
    assert module.origin == "module"
    assert module.enabled is None
    assert module.error is None
    assert module.meta is not None
    assert module.meta.display is None
    assert module.meta.icons == []


def test_script_is_read_with_its_header() -> None:
    meta = _parse(SCRIPT_APP).meta

    assert meta == ScriptMeta(
        name="Clock face",
        desc="Draws the time",
        author="Tester",
        version="0.3",
        icons=["sun", "moon"],
        requires=[
            ScriptRequirement(name="mathx", hub="AbCdEf123456", missing=False),
            ScriptRequirement(name="helper", missing=True),
        ],
        needs=[ScriptNeed(name="audio.rtttl", missing=True)],
        display=ScriptDisplayRequirement(width=32, height=8, fits=True),
    )


def test_script_without_a_display_requirement_has_none() -> None:
    answer = {**SCRIPT_APP, "meta": {**SCRIPT_APP["meta"], "display": None}}

    meta = _parse(answer).meta

    assert meta is not None
    assert meta.display is None


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (SCRIPT_APP, None),
        (
            FAILED_SCRIPT_APP,
            ScriptErrorInfo(message="bad argument", line=12, hook="draw"),
        ),
        (
            {**FAILED_SCRIPT_APP, "error": {"message": "stopped"}},
            ScriptErrorInfo(message="stopped"),
        ),
    ],
    ids=["null", "object", "message-only"],
)
def test_error_of_a_script_is_read(
    answer: dict[str, Any], error: ScriptErrorInfo | None
) -> None:
    assert _parse(answer).error == error


def test_error_that_was_not_sent_differs_from_null_by_the_fields_set() -> None:
    sent = _parse(SCRIPT_APP)
    omitted = _parse(HEADLESS_SCRIPT_APP)

    assert sent.error is None
    assert omitted.error is None
    assert "error" in sent.model_fields_set
    assert "error" not in omitted.model_fields_set


def test_flags_of_scripts_are_read() -> None:
    assert _parse(FAILED_SCRIPT_APP).skipped is True
    assert _parse(HEADLESS_SCRIPT_APP).headless is True
    assert _parse(ON_DEMAND_SCRIPT_APP).ondemand is True


def test_numbers_in_text_are_coerced_as_by_all_response_models() -> None:
    # Deliberately lenient: the models do not refuse what pydantic can convert.
    assert _parse({"name": "a", "slot": "1"}).slot == 1


def test_parts_of_a_header_are_optional() -> None:
    # Deliberately lenient: the clock may leave out what a script does not use.
    requirement = ScriptRequirement(name="a")
    need = ScriptNeed(name="a")
    display = ScriptDisplayRequirement()

    assert requirement.missing is None
    assert requirement.hub is None
    assert need.missing is None
    assert (display.width, display.height, display.fits) == (None, None, None)


def test_entry_can_be_made_with_the_python_name_of_import() -> None:
    app = AppInfo(name="mathx", import_name="mathx")

    assert app.model_dump(by_alias=True, exclude_unset=True) == {
        "name": "mathx",
        "import": "mathx",
    }


def test_only_the_name_is_needed() -> None:
    app = _parse({"name": "a"})

    others = set(AppInfo.model_fields) - {"name"}
    assert app.model_fields_set == {"name"}
    assert [getattr(app, name) for name in others] == [None] * len(others)


def test_unknown_keys_are_kept() -> None:
    app = _parse(
        {
            **SCRIPT_APP,
            "newKey": 1,
            "origin": "somethingNew",
            "error": {"message": "m", "extra": True},
            "meta": {"newPart": [], "display": {"width": 1, "height": 1, "x": 2}},
        }
    )

    assert app.model_extra == {"newKey": 1}
    assert app.origin == "somethingNew"
    assert app.error is not None
    assert app.error.model_extra == {"extra": True}
    assert app.meta is not None
    assert app.meta.model_extra == {"newPart": []}
    assert app.meta.display is not None
    assert app.meta.display.model_extra == {"x": 2}


def test_builder_reads_the_list() -> None:
    operation = list_apps()

    assert (operation.method, operation.path) == ("GET", "/api/v1/apps")
    assert operation.query == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.headers == {}
    assert operation.requires is None


def test_list_is_read() -> None:
    apps = read_answer(list_apps(), 200, {}, json.dumps(APP_LIST).encode())

    assert [app.name for app in apps] == [entry["name"] for entry in APP_LIST]
    assert all(isinstance(app, AppInfo) for app in apps)
    assert unknown_fields(apps) == []


def test_empty_list_is_read() -> None:
    assert read_answer(list_apps(), 200, {}, b"[]") == []


@pytest.mark.parametrize(
    "content",
    [
        b"{}",
        b'{"name":"a"}',
        b"[1]",
        b'[{"enabled":true}]',
        b'[{"name":"a","slot":"first"}]',
        b'[{"name":"a","error":{"line":1}}]',
        b'[{"name":"a","meta":"text"}]',
        b'[{"name":"a","meta":{"requires":[{"missing":true}]}}]',
        b"",
        b"<html></html>",
    ],
    ids=[
        "object",
        "entry-instead-of-list",
        "no-object",
        "no-name",
        "text-slot",
        "error-without-message",
        "text-meta",
        "requirement-without-name",
        "empty",
        "html",
    ],
)
def test_invalid_list_is_refused(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(list_apps(), 200, {}, content)
