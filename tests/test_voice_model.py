"""Tests for the models of the voice assistant."""

import copy
import json
import pickle
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from awtrixng import RequestModel, ResponseModel
from awtrixng.models.voice import VoiceConfig, VoiceState, VoiceUpdate

# A text that is no real value, and that no other value of a test holds.
_MARK = "VOICEMARK-4417-qz"
_PRIVATE = ["assistant", "url", "pipeline", "device"]


def _config(**changes: Any) -> dict[str, Any]:
    return {
        "enabled": True,
        "wakeWord": False,
        "wakeSensitivity": "normal",
        "wakeCutoff": None,
        "assistant": f"app:{_MARK}",
        "url": f"http://{_MARK}:8123",
        "pipeline": f"{_MARK}-pipeline",
        "device": f"{_MARK}device",
        "tokenSet": True,
        **changes,
    }


def _state(**changes: Any) -> dict[str, Any]:
    return {
        "config": _config(),
        "state": "ready",
        "error": "",
        "lastError": "nothingUnderstood",
        "wakeWordAvailable": True,
        "wakeListening": False,
        "assistantApps": [f"{_MARK}-app"],
        "pipelines": [{"id": f"{_MARK}-id", "name": f"{_MARK}-name"}],
        **changes,
    }


def _make(**fields: Any) -> VoiceUpdate:
    """Build an update from fields that are named by a variable."""
    return VoiceUpdate(**fields)


def _dump(update: VoiceUpdate) -> dict[str, Any]:
    return update.model_dump(mode="json", by_alias=True, exclude_unset=True)


def test_the_models_have_their_base_classes() -> None:
    assert issubclass(VoiceConfig, ResponseModel)
    assert issubclass(VoiceState, ResponseModel)
    assert issubclass(VoiceUpdate, RequestModel)


# The state.


def test_reads_the_config() -> None:
    config = VoiceConfig.model_validate(_config(wakeCutoff=0.5))

    assert config.enabled is True
    assert config.wake_word is False
    assert config.wake_sensitivity == "normal"
    assert config.wake_cutoff == 0.5
    assert config.assistant == f"app:{_MARK}"
    assert config.url == f"http://{_MARK}:8123"
    assert config.pipeline == f"{_MARK}-pipeline"
    assert config.device == f"{_MARK}device"
    assert config.token_set is True


def test_reads_the_state() -> None:
    state = VoiceState.model_validate(_state())

    assert state.config.token_set is True
    assert state.state == "ready"
    assert state.error == ""
    assert state.last_error == "nothingUnderstood"
    assert state.wake_word_available is True
    assert state.wake_listening is False
    assert state.assistant_apps == [f"{_MARK}-app"]
    assert state.pipelines == [{"id": f"{_MARK}-id", "name": f"{_MARK}-name"}]


def test_reads_the_state_from_json() -> None:
    state = VoiceState.model_validate_json(json.dumps(_state(pipelines=[])))

    assert state.pipelines == []
    assert state.config.wake_cutoff is None


def test_the_cutoff_is_none_or_a_float() -> None:
    assert VoiceConfig.model_validate(_config()).wake_cutoff is None
    assert VoiceConfig.model_validate(_config(wakeCutoff=None)).wake_cutoff is None


def test_a_whole_cutoff_is_read_as_a_float() -> None:
    config = VoiceConfig.model_validate_json(json.dumps(_config(wakeCutoff=1)))

    assert config.wake_cutoff == 1.0
    assert type(config.wake_cutoff) is float


@pytest.mark.parametrize("cutoff", [True, False, "0.5", [0.5]])
def test_a_cutoff_that_is_no_number_is_an_error(cutoff: Any) -> None:
    with pytest.raises(ValidationError):
        VoiceConfig.model_validate(_config(wakeCutoff=cutoff))


@pytest.mark.parametrize("key", list(_config()))
def test_a_missing_field_of_the_config_is_an_error(key: str) -> None:
    data = _config()
    del data[key]

    with pytest.raises(ValidationError):
        VoiceConfig.model_validate(data)


@pytest.mark.parametrize("key", list(_state()))
def test_a_missing_field_of_the_state_is_an_error(key: str) -> None:
    data = _state()
    del data[key]

    with pytest.raises(ValidationError):
        VoiceState.model_validate(data)


@pytest.mark.parametrize(
    "changes",
    [
        {"enabled": 1},
        {"enabled": "true"},
        {"wakeWord": 0},
        {"wakeSensitivity": 1},
        {"assistant": None},
        {"url": 5},
        {"pipeline": None},
        {"device": 5},
        {"tokenSet": "yes"},
    ],
)
def test_a_wrong_type_in_the_config_is_an_error(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        VoiceConfig.model_validate(_config(**changes))


@pytest.mark.parametrize(
    "changes",
    [
        {"state": 1},
        {"error": None},
        {"lastError": 1},
        {"wakeWordAvailable": 1},
        {"wakeListening": "no"},
        {"assistantApps": "a"},
        {"assistantApps": [1]},
        {"pipelines": {}},
        {"pipelines": ["a"]},
        {"config": []},
    ],
)
def test_a_wrong_type_in_the_state_is_an_error(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        VoiceState.model_validate(_state(**changes))


def test_the_open_texts_keep_a_value_that_is_not_known() -> None:
    state = VoiceState.model_validate(
        _state(
            state="somethingNew",
            error="newCode",
            config=_config(wakeSensitivity="loud", assistant="other"),
        )
    )

    assert state.state == "somethingNew"
    assert state.error == "newCode"
    assert state.config.wake_sensitivity == "loud"
    assert state.config.assistant == "other"


def test_unknown_keys_are_kept() -> None:
    state = VoiceState.model_validate(_state(extra=1, config=_config(nested=2)))

    assert state.model_extra == {"extra": 1}
    assert state.config.model_extra == {"nested": 2}


def test_an_unknown_key_that_names_a_secret_is_kept_hidden() -> None:
    state = VoiceState.model_validate(
        _state(apiKey=_MARK, config=_config(accessToken=_MARK))
    )

    assert isinstance(state.model_extra, dict)
    assert isinstance(state.model_extra["apiKey"], SecretStr)
    assert isinstance(state.config.model_extra, dict)
    assert isinstance(state.config.model_extra["accessToken"], SecretStr)
    assert _MARK not in repr(state)
    assert _MARK not in str(state)
    assert "tokenSet" not in state.config.model_extra


def test_token_set_is_a_known_field_and_not_hidden() -> None:
    config = VoiceConfig.model_validate(_config(tokenSet=True))

    assert config.token_set is True
    assert "token_set=True" in repr(config)


@pytest.mark.parametrize("name", _PRIVATE)
def test_the_config_hides_what_names_a_home(name: str) -> None:
    config = VoiceConfig.model_validate(_config())

    for shown in (repr(config), str(config), repr([config])):
        assert _MARK not in shown
        assert f"{name}=" not in shown
    assert getattr(config, name)
    assert _MARK in config.model_dump()[name]


def test_the_state_hides_what_names_a_home() -> None:
    state = VoiceState.model_validate(_state())

    for shown in (repr(state), str(state), repr([state])):
        assert _MARK not in shown
        assert "assistant_apps=" not in shown
        assert "pipelines=" not in shown
        assert "state='ready'" in shown
        assert "last_error='nothingUnderstood'" in shown
        assert "token_set=True" in shown
    assert _MARK in json.dumps(state.model_dump())


def test_the_errors_of_the_validation_show_no_value() -> None:
    data = _state(
        config=_config(url=5, tokenSet=f"{_MARK}-wrong"),
        assistantApps=[f"{_MARK}-app", 1],
    )

    with pytest.raises(ValidationError) as caught:
        VoiceState.model_validate(data)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert all(_MARK not in str(error.get("msg")) for error in caught.value.errors())


# The update.


def test_nothing_is_set_by_default() -> None:
    update = VoiceUpdate()

    assert update.model_fields_set == set()
    assert _dump(update) == {}


_WIRE = {
    "assistant": ("assistant", "ha"),
    "enabled": ("enabled", True),
    "wake_word": ("wakeWord", True),
    "wake_sensitivity": ("wakeSensitivity", "high"),
    "wake_cutoff": ("wakeCutoff", 0.5),
    "url": ("url", "http://home:8123"),
    "pipeline": ("pipeline", "abc"),
    "device": ("device", "abc123"),
    "clear_token": ("clearToken", True),
}


@pytest.mark.parametrize(("name", "wire_and_value"), list(_WIRE.items()))
def test_every_field_has_its_wire_name(
    name: str, wire_and_value: tuple[str, Any]
) -> None:
    wire, value = wire_and_value

    update = _make(**{name: value})

    assert _dump(update) == {wire: value}
    assert VoiceUpdate.model_validate({wire: value}) == update


def test_the_token_has_its_wire_name() -> None:
    assert _dump(_make(token="abc")) == {"token": "**********"}


def test_an_unknown_field_is_refused() -> None:
    with pytest.raises(ValidationError):
        VoiceUpdate.model_validate({"wakeWords": True})


@pytest.mark.parametrize(
    "name", [name for name in _WIRE if name != "wake_cutoff"] + ["token"]
)
def test_none_is_refused_except_for_the_cutoff(name: str) -> None:
    with pytest.raises(ValidationError):
        _make(**{name: None})


def test_a_cutoff_of_none_is_sent_as_null() -> None:
    update = _make(wake_cutoff=None)

    assert update.model_fields_set == {"wake_cutoff"}
    assert _dump(update) == {"wakeCutoff": None}


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("assistant", 1),
        ("enabled", 1),
        ("enabled", "true"),
        ("wake_word", 0),
        ("wake_word", "yes"),
        ("wake_sensitivity", 1),
        ("wake_cutoff", "0.5"),
        ("wake_cutoff", True),
        ("url", 5),
        ("pipeline", b"a"),
        ("device", 5),
        ("token", 5),
        ("token", b"a"),
        ("clear_token", 1),
        ("clear_token", "true"),
    ],
)
def test_the_types_are_strict(name: str, bad: Any) -> None:
    with pytest.raises(ValidationError):
        _make(**{name: bad})


@pytest.mark.parametrize("value", ["low", "normal", "high"])
def test_a_sensitivity_takes_the_three_words(value: str) -> None:
    assert _make(wake_sensitivity=value).wake_sensitivity == value


@pytest.mark.parametrize("value", ["Low", "NORMAL", "loud", "", " high", "high "])
def test_a_sensitivity_takes_nothing_else(value: str) -> None:
    with pytest.raises(ValidationError):
        _make(wake_sensitivity=value)


@pytest.mark.parametrize("value", [0.3, 0.31, 0.5, 0.98, 0.99])
def test_a_cutoff_takes_the_range_with_its_ends(value: float) -> None:
    assert _make(wake_cutoff=value).wake_cutoff == value


@pytest.mark.parametrize(
    "value",
    [
        0.29999,
        0.2,
        0.0,
        -1.0,
        0.99001,
        1.0,
        2,
        float("nan"),
        float("inf"),
        -float("inf"),
    ],
)
def test_a_cutoff_takes_no_other_number(value: float) -> None:
    with pytest.raises(ValidationError) as caught:
        _make(wake_cutoff=value)

    assert "nan" not in str(caught.value).lower().replace("finite", "")


@pytest.mark.parametrize(
    "value", ["off", "ha", "app:a", "app:A_b-9", "app:" + "a" * 32]
)
def test_an_assistant_takes_off_ha_and_an_app(value: str) -> None:
    assert _make(assistant=value).assistant == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "OFF",
        "Ha",
        "on",
        "app:",
        "app",
        "app:" + "a" * 33,
        "app:a b",
        "app:a.b",
        "app:ä",
        "app:a\n",
        "off\n",
        " ha",
        "app:active",
        "app:next",
        "app:previous",
        "app:order",
        "app::a",
        "App:a",
    ],
)
def test_an_assistant_takes_nothing_else(value: str) -> None:
    with pytest.raises(ValidationError) as caught:
        _make(assistant=value)

    assert "assistant" in str(caught.value)


@pytest.mark.parametrize(
    "value", ["app:Active", "app:ORDER", "app:next2", "app:orders"]
)
def test_only_the_reserved_names_in_lower_case_are_refused(value: str) -> None:
    assert _make(assistant=value).assistant == value


def test_the_digits_of_other_scripts_are_no_digits_of_a_name() -> None:
    with pytest.raises(ValidationError):
        _make(assistant="app:٣")


def test_enabled_can_be_set_with_an_assistant() -> None:
    update = _make(enabled=False, assistant="ha")

    assert _dump(update) == {"enabled": False, "assistant": "ha"}


@pytest.mark.parametrize(
    "value", ["", "http://a", "a" * 512, "!" + "~" * 100, "[]^_`{|}"]
)
def test_an_address_takes_safe_characters_up_to_512(value: str) -> None:
    assert _make(url=value).url == value


@pytest.mark.parametrize(
    "value",
    ["a" * 513, "a b", "a\\b", "a\tb", "a\nb", "a\x7f", "ä", "a\u00a0", "a\x00"],
)
def test_an_address_takes_nothing_else(value: str) -> None:
    with pytest.raises(ValidationError):
        _make(url=value)


def test_the_library_leaves_the_grammar_of_the_address_to_the_clock() -> None:
    for value in ["http://user:pw@home", "http://home/path", "nonsense", "http://"]:
        assert _make(url=value).url == value


@pytest.mark.parametrize("value", ["", "a", "a" * 128, "!a~"])
def test_a_pipeline_takes_safe_characters_up_to_128(value: str) -> None:
    assert _make(pipeline=value).pipeline == value


@pytest.mark.parametrize("value", ["a" * 129, "a b", "a\\", "ä", "a\n"])
def test_a_pipeline_takes_nothing_else(value: str) -> None:
    with pytest.raises(ValidationError):
        _make(pipeline=value)


@pytest.mark.parametrize("value", ["", "a", "Az09", "a" * 64])
def test_a_device_takes_letters_and_digits_up_to_64(value: str) -> None:
    assert _make(device=value).device == value


@pytest.mark.parametrize(
    "value", ["a" * 65, "a-b", "a_b", "a b", "ä", "a\n", "٣", "a.b"]
)
def test_a_device_takes_nothing_else(value: str) -> None:
    with pytest.raises(ValidationError):
        _make(device=value)


@pytest.mark.parametrize("value", ["a", "a" * 4096, "!~[]^"])
@pytest.mark.parametrize("form", [str, SecretStr])
def test_a_token_takes_safe_characters_up_to_4096(value: str, form: Any) -> None:
    update = _make(token=form(value))

    assert isinstance(update.token, SecretStr)
    assert update.token.get_secret_value() == value


@pytest.mark.parametrize("value", ["a" * 4097, "a b", "a\\b", "ä", "a\n", "a\x00"])
def test_a_token_takes_nothing_else(value: str) -> None:
    with pytest.raises(ValidationError):
        _make(token=value)


@pytest.mark.parametrize("empty", ["", SecretStr("")], ids=["str", "secret"])
def test_an_empty_token_is_refused_and_clear_token_is_named(empty: Any) -> None:
    with pytest.raises(ValidationError, match="clear_token=True"):
        _make(token=empty)


def test_the_mask_is_refused_as_a_token() -> None:
    with pytest.raises(ValidationError, match="mask of a secret"):
        _make(token="**********")


def test_a_dump_with_the_mask_cannot_be_read_back_as_the_token() -> None:
    with pytest.raises(ValidationError, match="mask of a secret"):
        VoiceUpdate.model_validate(_dump(_make(token=_MARK)))


def test_clear_token_takes_true_only() -> None:
    assert _make(clear_token=True).clear_token is True
    with pytest.raises(ValidationError):
        _make(clear_token=False)


def test_a_token_and_clear_token_cannot_be_set_together() -> None:
    with pytest.raises(ValidationError, match="cannot be set together") as caught:
        _make(token=_MARK, clear_token=True)

    assert _MARK not in str(caught.value)


def _shown_by(error: BaseException | None) -> list[str]:
    """Return every text that the error and the errors it hangs on can show."""
    shown: list[str] = []
    while error is not None:
        shown += [str(error), repr(error)]
        if isinstance(error, ValidationError):
            shown += [
                repr(error.errors()),
                repr(error.errors(include_input=False)),
                repr(error.errors(include_url=False, include_context=False)),
                error.json(),
                error.json(include_input=True),
            ]
        shown += [str(arg) for arg in error.args]
        error = error.__cause__ or error.__context__
    return shown


_TOKEN_MIXED_WITH_A_BAD_FIELD: list[dict[str, Any]] = [
    {"token": _MARK, "clear_token": True},
    {"token": _MARK, "clearToken": True},
    {"token": _MARK, "url": f"{_MARK} a"},
    {"token": _MARK, "url": "x" * 513},
    {"token": _MARK, "assistant": "app:order"},
    {"token": _MARK, "wake_cutoff": 0.1},
    {"token": _MARK, "wake_sensitivity": "loud"},
    {"token": _MARK, "device": "a-b"},
    {"token": _MARK, "pipeline": "a" * 129},
    {"token": _MARK, "clear_token": False},
    {"token": _MARK, "unknown": 1},
    {"tokn": _MARK},
    {"Token": _MARK},
    {"token": _MARK + "x" * 4096},
    {"token": f"{_MARK}\\"},
    {"token": f"{_MARK} a"},
    {"token": ""},
]


@pytest.mark.parametrize(
    "fields", [*_TOKEN_MIXED_WITH_A_BAD_FIELD, {"token": _MARK.encode()}]
)
def test_no_error_of_the_constructor_shows_the_token(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as caught:
        VoiceUpdate(**fields)

    assert not any(_MARK in text for text in _shown_by(caught.value))


@pytest.mark.parametrize("fields", _TOKEN_MIXED_WITH_A_BAD_FIELD)
def test_no_error_of_a_validation_shows_the_token(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as caught:
        VoiceUpdate.model_validate(fields)
    with pytest.raises(ValidationError) as from_json:
        VoiceUpdate.model_validate_json(json.dumps(fields))

    for error in (caught.value, from_json.value):
        assert not any(_MARK in text for text in _shown_by(error))


_MALFORMED_JSON: list[str | bytes] = [
    f'{{"token": "{_MARK}"',  # a missing brace
    f'{{"token": "{_MARK}" "url": "a"}}',  # a missing comma
    f'{{"token": "{_MARK}",}}',  # a trailing comma
    f'{{"token": "{_MARK}"}} trailing',  # trailing characters
    f'{{"token": "{_MARK}"}}x'.encode(),
    b'{"token": "' + _MARK.encode() + b'\xff"}',  # not valid UTF-8
    b'{"token": "' + _MARK.encode() + b'", "url": "\xc3"}',
    f'["{_MARK}"',
    f"{{'token': '{_MARK}'}}",  # single quotes
    f'{{"token": "{_MARK}", "clearToken": tru}}',
]


@pytest.mark.parametrize("text", _MALFORMED_JSON)
def test_no_error_of_malformed_json_shows_the_token(text: str | bytes) -> None:
    with pytest.raises(ValidationError) as caught:
        VoiceUpdate.model_validate_json(text)

    assert [error["type"] for error in caught.value.errors()] == ["json_invalid"]
    assert {error["input"] for error in caught.value.errors()} == {"**********"}
    assert not any(_MARK in text for text in _shown_by(caught.value))
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("text", _MALFORMED_JSON)
def test_the_options_of_a_validation_do_not_bring_back_the_input(
    text: str | bytes,
) -> None:
    with pytest.raises(ValidationError) as caught:
        VoiceUpdate.model_validate_json(text, strict=False, by_name=True)

    assert not any(_MARK in text for text in _shown_by(caught.value))


@pytest.mark.parametrize(
    "fields",
    [
        {"token": _MARK, "clear_token": "true"},
        {"tokn": _MARK},
        {"token": _MARK, "url": f"{_MARK} a"},
    ],
)
def test_no_error_of_strings_shows_the_token(fields: dict[str, str]) -> None:
    with pytest.raises(ValidationError) as caught:
        VoiceUpdate.model_validate_strings(fields)
    with pytest.raises(ValidationError) as not_a_dict:
        VoiceUpdate.model_validate_strings(_MARK)

    for error in (caught.value, not_a_dict.value):
        assert not any(_MARK in text for text in _shown_by(error))


def test_a_valid_json_text_is_read_as_before() -> None:
    update = VoiceUpdate.model_validate_json(
        f'{{"token": "{_MARK}", "wakeWord": true, "wakeCutoff": null}}'.encode()
    )

    assert update.wake_word is True
    assert update.wake_cutoff is None
    assert isinstance(update.token, SecretStr)
    assert update.token.get_secret_value() == _MARK


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("clear_token", True),
        ("url", f"{_MARK} a"),
        ("assistant", "app:next"),
        ("token", f"{_MARK}\\"),
        ("token", _MARK + "x" * 4096),
        ("token", ""),
    ],
)
def test_no_error_of_an_assignment_shows_the_token(name: str, value: Any) -> None:
    update = _make(token=_MARK)
    with pytest.raises(ValidationError) as caught:
        setattr(update, name, value)
    with pytest.raises(ValidationError) as copied:
        update.model_copy(update={name: value})

    for error in (caught.value, copied.value):
        assert not any(_MARK in text for text in _shown_by(error))


def test_the_errors_have_no_cause_and_no_context() -> None:
    with pytest.raises(ValidationError) as caught:
        _make(token=_MARK, clear_token=True)

    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_the_errors_name_the_place_and_the_kind_but_hold_a_mask() -> None:
    with pytest.raises(ValidationError) as caught:
        _make(token=_MARK, url=f"{_MARK} a", wake_cutoff=0.1)

    errors = caught.value.errors()
    assert {error["loc"] for error in errors} == {("url",), ("wake_cutoff",)}
    assert {error["type"] for error in errors} == {"value_error", "greater_than_equal"}
    assert {error["input"] for error in errors} == {"**********"}
    assert "greater than or equal to 0.3" in str(caught.value)


def test_the_token_is_masked_everywhere_but_in_the_request() -> None:
    update = _make(token=f"{_MARK}-a", assistant="ha")

    shown = [
        repr(update),
        str(update),
        str(update.model_dump()),
        str(update.model_dump(by_alias=True)),
        update.model_dump_json(),
        update.model_dump_json(by_alias=True),
        json.dumps(_dump(update)),
        repr(update.model_copy()),
        repr(copy.deepcopy(update)),
        repr(pickle.loads(pickle.dumps(update))),
    ]
    assert not any(_MARK in text for text in shown)
    assert _dump(update)["token"] == "**********"


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("assistant", "app:order"),
        ("url", f"{_MARK} a"),
        ("pipeline", f"{_MARK}\\"),
        ("device", f"{_MARK}-"),
        ("token", f"{_MARK} a"),
    ],
)
def test_no_message_shows_a_value(name: str, bad: str) -> None:
    with pytest.raises(ValidationError) as caught:
        _make(**{name: bad})

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)
    assert all(_MARK not in str(error["msg"]) for error in caught.value.errors())


def test_the_errors_hold_a_mask_for_the_input() -> None:
    with pytest.raises(ValidationError) as caught:
        _make(token="")

    (error,) = caught.value.errors()
    assert error["loc"] == ("token",)
    assert error["input"] == "**********"
    assert str(caught.value).count("input_value") == 0


def test_a_copy_is_validated_again() -> None:
    update = _make(wake_word=True)

    assert update.model_copy(update={"wake_cutoff": 0.5}).wake_cutoff == 0.5
    with pytest.raises(ValidationError):
        update.model_copy(update={"wake_cutoff": 0.1})
    with pytest.raises(ValidationError):
        update.model_copy(update={"assistant": "app:next"})
    with pytest.raises(ValidationError):
        update.model_copy(update={"token": ""})
    with pytest.raises(ValidationError):
        update.model_copy(update={"zzz": 1})


def test_an_assignment_is_validated() -> None:
    update = VoiceUpdate()

    update.device = "abc"
    with pytest.raises(ValidationError):
        update.device = "a-b"
    update.token = f"{_MARK}-a"
    assert isinstance(update.token, SecretStr)
    assert update.model_fields_set == {"device", "token"}
    with pytest.raises(ValidationError, match="cannot be set together"):
        update.clear_token = True
    # The assignment was kept, so a copy, and with it the request, is refused.
    with pytest.raises(ValidationError, match="cannot be set together"):
        update.model_copy(update={})


def test_the_validators_are_idempotent() -> None:
    update = _make(token=f"{_MARK}-a", assistant="app:a", wake_cutoff=0.4)

    assert update.model_copy(update={}) == update
    again = update.model_copy(update={"token": update.token})
    assert isinstance(again.token, SecretStr)
    assert again.token.get_secret_value() == f"{_MARK}-a"
