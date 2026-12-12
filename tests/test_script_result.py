"""Tests for the answer to the installation of a script."""

from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import (
    ConfigWriteResult,
    ResponseModel,
    ScriptError,
    ScriptErrorInfo,
    ScriptResult,
)
from tests.unknown_fields import unknown_fields


def test_the_names_in_python_are_those_on_the_wire() -> None:
    names = {
        name: field.alias or name for name, field in ScriptResult.model_fields.items()
    }

    assert names == {"ok": "ok", "name": "name", "error": "error"}


def test_it_is_a_response_model_of_its_own() -> None:
    assert issubclass(ScriptResult, ResponseModel)
    assert not issubclass(ScriptResult, ConfigWriteResult)
    assert not issubclass(ConfigWriteResult, ScriptResult)


def test_a_script_that_works_has_no_error() -> None:
    result = ScriptResult.model_validate_json('{"ok":true,"name":"clock","error":null}')

    assert result.ok is True
    assert result.name == "clock"
    assert result.error is None
    assert unknown_fields(result) == []
    result.raise_for_error()


def test_a_missing_error_is_none() -> None:
    result = ScriptResult.model_validate({"ok": True, "name": "clock"})

    assert result.error is None
    result.raise_for_error()


def test_a_compile_error_has_a_line_and_no_hook() -> None:
    result = ScriptResult.model_validate_json(
        '{"ok":true,"name":"clock","error":'
        '{"message":"syntax_error: expected \')\' before \'end\'","line":3}}'
    )

    assert result.error == ScriptErrorInfo(
        message="syntax_error: expected ')' before 'end'", line=3
    )
    assert result.error is not None
    assert result.error.hook is None
    assert unknown_fields(result) == []


def test_an_error_of_a_hook_has_a_line_and_the_hook() -> None:
    result = ScriptResult.model_validate_json(
        '{"ok":true,"name":"clock","error":'
        '{"message":"attribute_error","line":4,"hook":"setup"}}'
    )

    assert result.error == ScriptErrorInfo(
        message="attribute_error", line=4, hook="setup"
    )


def test_an_error_can_have_a_message_only() -> None:
    result = ScriptResult.model_validate(
        {"ok": True, "name": "clock", "error": {"message": "broken"}}
    )

    assert result.error == ScriptErrorInfo(message="broken")
    assert result.error is not None
    assert (result.error.line, result.error.hook) == (None, None)


def test_unknown_keys_are_kept() -> None:
    result = ScriptResult.model_validate({"ok": True, "name": "clock", "more": 1})

    assert result.model_extra == {"more": 1}
    assert unknown_fields(result) == ["more"]


def test_unknown_keys_of_the_error_are_kept() -> None:
    result = ScriptResult.model_validate(
        {"ok": True, "name": "clock", "error": {"message": "x", "code": 5}}
    )

    assert result.error is not None
    assert result.error.model_extra == {"code": 5}


def test_raise_for_error_raises_script_error_with_the_details() -> None:
    result = ScriptResult.model_validate(
        {
            "ok": True,
            "name": "clock",
            "error": {"message": "nil value", "line": 7, "hook": "draw"},
        }
    )

    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()

    assert (raised.value.message, raised.value.line, raised.value.hook) == (
        "nil value",
        7,
        "draw",
    )


def test_raise_for_error_keeps_a_missing_line_and_hook() -> None:
    result = ScriptResult.model_validate(
        {"ok": True, "name": "clock", "error": {"message": "broken"}}
    )

    with pytest.raises(ScriptError) as raised:
        result.raise_for_error()

    assert (raised.value.line, raised.value.hook) == (None, None)


def test_raise_for_error_does_not_look_at_ok() -> None:
    failed = ScriptResult.model_validate({"ok": False, "name": "clock"})
    failed_with_error = ScriptResult.model_validate(
        {"ok": False, "name": "clock", "error": {"message": "broken"}}
    )

    failed.raise_for_error()
    with pytest.raises(ScriptError):
        failed_with_error.raise_for_error()


@pytest.mark.parametrize(
    "answer",
    [
        {"name": "clock"},
        {"ok": True},
        {},
        {"ok": None, "name": "clock"},
        {"ok": True, "name": 5},
        {"ok": True, "name": "clock", "error": "broken"},
        {"ok": True, "name": "clock", "error": {"line": 3}},
    ],
)
def test_an_answer_without_ok_or_name_is_refused(answer: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ScriptResult.model_validate(answer)


def test_the_model_is_exported() -> None:
    assert "ScriptResult" in awtrixng.__all__
