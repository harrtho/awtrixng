"""Tests that the errors of ``SystemUpdate`` never show a secret."""

import json
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError
from pydantic.alias_generators import to_camel

from awtrixng import SystemUpdate
from tests.test_voice_model import _shown_by

_SECRET_FIELDS = ["wifi_pass", "mqtt_pass", "auth_pass", "script_host_key"]


def _mark(name: str) -> str:
    """Return a text that is no real secret and that is unique to the field."""
    return f"SYSMARK-5290-{name}"


def _assert_hidden(error: ValidationError, mark: str) -> None:
    assert not any(mark in text for text in _shown_by(error))
    assert {line["input"] for line in error.errors()} == {"**********"}
    assert error.__cause__ is None
    assert error.__context__ is None


def _make(fields: dict[str, Any]) -> SystemUpdate:
    """Build an update from fields that are named by a variable."""
    return SystemUpdate(**fields)


def _raises(action: Callable[[], object]) -> ValidationError:
    with pytest.raises(ValidationError) as caught:
        action()
    return caught.value


@pytest.mark.parametrize("name", _SECRET_FIELDS)
@pytest.mark.parametrize(
    "form",
    [
        "bytes",
        "int",
        "list",
        "bytes with a bad field",
        "text with a bad field",
        "camel text with a bad field",
        "text with an unknown field",
        "misspelled name",
        "misspelled camel name",
        "empty",
        "the mask",
    ],
)
def test_no_error_of_the_constructor_shows_a_secret(name: str, form: str) -> None:
    mark = _mark(name)
    camel = to_camel(name)
    cases: dict[str, dict[str, Any]] = {
        "bytes": {name: mark.encode()},
        "int": {name: 12345},
        "list": {name: [mark]},
        "bytes with a bad field": {name: mark.encode(), "hostname": 5},
        "text with a bad field": {name: mark, "hostname": 5},
        "camel text with a bad field": {camel: mark, "hostname": 5},
        "text with an unknown field": {name: mark, "nonsense": mark},
        "misspelled name": {f"{name}s": mark},
        "misspelled camel name": {f"{camel}s": mark},
        "empty": {name: "", "hostname": mark},
        "the mask": {name: "**********", "hostname": mark},
    }
    fields = cases[form]

    constructed = _raises(lambda: _make(fields))
    validated = _raises(lambda: SystemUpdate.model_validate(fields))
    _assert_hidden(constructed, mark)
    _assert_hidden(validated, mark)
    # JSON has no bytes, so the text of a secret of that form is a valid secret.
    if form != "bytes":
        text = json.dumps(fields, default=lambda value: value.decode())
        _assert_hidden(_raises(lambda: SystemUpdate.model_validate_json(text)), mark)


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_the_errors_name_the_place_and_the_kind_of_a_secret_of_the_wrong_type(
    name: str,
) -> None:
    error = _raises(lambda: _make({name: _mark(name).encode()}))

    (line,) = error.errors()
    assert line["loc"] == (name,)
    assert line["type"] == "value_error"
    assert line["input"] == "**********"


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_the_errors_of_a_misspelled_name_hold_the_name_and_a_mask(name: str) -> None:
    error = _raises(lambda: SystemUpdate.model_validate({f"{name}s": _mark(name)}))

    (line,) = error.errors()
    assert line["loc"] == (f"{name}s",)
    assert line["type"] == "extra_forbidden"
    assert line["input"] == "**********"


@pytest.mark.parametrize("name", _SECRET_FIELDS)
@pytest.mark.parametrize("kind", ["bytes", "empty", "mask", "bad other field"])
def test_no_error_of_an_assignment_shows_a_secret(name: str, kind: str) -> None:
    mark = _mark(name)
    update = _make({name: mark})
    field, value = {
        "bytes": (name, mark.encode()),
        "empty": (name, ""),
        "mask": (name, "**********"),
        "bad other field": ("hostname", 5),
    }[kind]

    error = _raises(lambda: setattr(update, field, value))

    _assert_hidden(error, mark)


@pytest.mark.parametrize("name", _SECRET_FIELDS)
@pytest.mark.parametrize(
    "kind", ["bytes", "empty", "bad other field", "unknown field", "misspelled name"]
)
def test_no_error_of_a_copy_shows_a_secret(name: str, kind: str) -> None:
    mark = _mark(name)
    update = _make({name: mark, "hostname": "clock"})
    cases: dict[str, dict[str, Any]] = {
        "bytes": {name: mark.encode()},
        "empty": {name: ""},
        "bad other field": {"hostname": 5},
        "unknown field": {"nonsense": mark},
        "misspelled name": {f"{name}s": mark},
    }
    changes = cases[kind]

    error = _raises(lambda: update.model_copy(update=changes))

    _assert_hidden(error, mark)


_MALFORMED = [
    '{{"{name}": "{mark}"',
    '{{"{name}": "{mark}" "hostname": "a"}}',
    '{{"{name}": "{mark}",}}',
    '{{"{name}": "{mark}"}} trailing',
    "{{'{name}': '{mark}'}}",
    '["{mark}"',
]


@pytest.mark.parametrize("name", _SECRET_FIELDS)
@pytest.mark.parametrize("template", _MALFORMED)
@pytest.mark.parametrize("as_bytes", [False, True])
def test_no_error_of_malformed_json_shows_a_secret(
    name: str, template: str, as_bytes: bool
) -> None:
    mark = _mark(name)
    text = template.format(name=to_camel(name), mark=mark)

    error = _raises(
        lambda: SystemUpdate.model_validate_json(text.encode() if as_bytes else text)
    )

    assert [line["type"] for line in error.errors()] == ["json_invalid"]
    _assert_hidden(error, mark)


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_no_error_of_json_that_is_not_utf8_shows_a_secret(name: str) -> None:
    mark = _mark(name)
    text = b'{"' + to_camel(name).encode() + b'": "' + mark.encode() + b'\xff"}'

    error = _raises(lambda: SystemUpdate.model_validate_json(text))

    assert [line["type"] for line in error.errors()] == ["json_invalid"]
    _assert_hidden(error, mark)


@pytest.mark.parametrize("name", _SECRET_FIELDS)
@pytest.mark.parametrize("key", ["snake", "camel"])
def test_no_error_of_strings_shows_a_secret(name: str, key: str) -> None:
    mark = _mark(name)
    fields = {name if key == "snake" else to_camel(name): mark, "webPort": "80"}

    error = _raises(lambda: SystemUpdate.model_validate_strings(fields))
    not_a_dict = _raises(lambda: SystemUpdate.model_validate_strings(mark))

    _assert_hidden(error, mark)
    _assert_hidden(not_a_dict, mark)


@pytest.mark.parametrize("name", _SECRET_FIELDS)
def test_valid_json_is_read_as_before(name: str) -> None:
    mark = _mark(name)
    camel = to_camel(name)

    update = SystemUpdate.model_validate_json(
        json.dumps({camel: mark, "hostname": "clock"}).encode()
    )

    assert getattr(update, name).get_secret_value() == mark
    assert update.hostname == "clock"
    assert update.model_fields_set == {name, "hostname"}
