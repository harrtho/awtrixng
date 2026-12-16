"""Tests for the models of the voice assistant."""

import json
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from awtrixng import ResponseModel
from awtrixng.models.voice import VoiceConfig, VoiceState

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


def test_the_models_are_response_models() -> None:
    assert issubclass(VoiceConfig, ResponseModel)
    assert issubclass(VoiceState, ResponseModel)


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
