"""Tests for the models of the state of the gamepads."""

from typing import Any

import pytest
from pydantic import ValidationError

import awtrixng
from awtrixng import GamepadDevice, GamepadRemote, GamepadState, ResponseModel

_MARK = "MARKER-8842-vt"
_EMPTY: dict[str, Any] = {
    "id": 1,
    "state": "unpaired",
    "name": "",
    "address": "",
    "player": None,
}
_READY: dict[str, Any] = {
    "id": 2,
    "state": "ready",
    "name": f"{_MARK}-pad",
    "address": "00:00:5E:00:53:01",
    "player": 1,
}
_REMOTE: dict[str, Any] = {"session": 4, "name": "Phone", "player": 2}


def _device(**changes: Any) -> GamepadDevice:
    return GamepadDevice.model_validate({**_READY, **changes})


@pytest.mark.parametrize("name", ["GamepadState", "GamepadDevice", "GamepadRemote"])
def test_the_models_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


@pytest.mark.parametrize("model", [GamepadState, GamepadDevice, GamepadRemote])
def test_the_models_are_response_models(model: type[ResponseModel]) -> None:
    assert issubclass(model, ResponseModel)


def test_the_models_have_exactly_the_documented_fields() -> None:
    assert list(GamepadState.model_fields) == ["devices", "remotes"]
    assert list(GamepadDevice.model_fields) == [
        "id",
        "state",
        "name",
        "address",
        "player",
    ]
    assert list(GamepadRemote.model_fields) == ["session", "name", "player"]


def test_the_answer_of_a_clock_without_a_controller_is_read() -> None:
    state = GamepadState.model_validate(
        {"devices": [_EMPTY, {**_EMPTY, "id": 2}], "remotes": []}
    )

    assert [device.id for device in state.devices] == [1, 2]
    assert {device.state for device in state.devices} == {"unpaired"}
    assert {device.name for device in state.devices} == {""}
    assert {device.address for device in state.devices} == {""}
    assert {device.player for device in state.devices} == {None}
    assert state.remotes == []
    assert state.model_extra == {}


def test_a_ready_controller_and_a_phone_are_read() -> None:
    state = GamepadState.model_validate({"devices": [_READY], "remotes": [_REMOTE]})

    assert state.devices[0].player == 1
    assert state.devices[0].name == f"{_MARK}-pad"
    assert state.remotes == [GamepadRemote(session=4, name="Phone", player=2)]


def test_the_remotes_are_an_empty_list_if_the_clock_does_not_send_them() -> None:
    state = GamepadState.model_validate({"devices": []})

    assert state.remotes == []
    assert "remotes" not in state.model_fields_set


def test_the_devices_are_not_checked_for_their_number() -> None:
    assert GamepadState.model_validate({"devices": []}).devices == []
    three = GamepadState.model_validate({"devices": [_EMPTY, _EMPTY, _EMPTY]})
    assert len(three.devices) == 3


def test_the_devices_are_required() -> None:
    with pytest.raises(ValidationError):
        GamepadState.model_validate({"remotes": []})


@pytest.mark.parametrize("key", ["id", "state", "name", "address", "player"])
def test_every_field_of_a_device_is_required_also_the_player(key: str) -> None:
    data = {k: v for k, v in _EMPTY.items() if k != key}

    with pytest.raises(ValidationError):
        GamepadDevice.model_validate(data)


@pytest.mark.parametrize("key", ["session", "name", "player"])
def test_every_field_of_a_remote_is_required(key: str) -> None:
    data = {k: v for k, v in _REMOTE.items() if k != key}

    with pytest.raises(ValidationError):
        GamepadRemote.model_validate(data)


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "1"},
        {"id": True},
        {"id": 1.0},
        {"state": 1},
        {"state": None},
        {"name": None},
        {"name": 7},
        {"address": None},
        {"player": "1"},
        {"player": True},
        {"player": 1.0},
    ],
)
def test_a_device_with_a_value_of_another_type_is_refused(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        _device(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"session": "4"},
        {"session": True},
        {"name": None},
        {"name": 7},
        {"player": None},
        {"player": "2"},
        {"player": True},
    ],
)
def test_a_remote_with_a_value_of_another_type_is_refused(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        GamepadRemote.model_validate({**_REMOTE, **changes})


def test_a_state_that_is_not_known_is_kept_as_a_text() -> None:
    assert _device(state="something-new").state == "something-new"


def test_unknown_keys_are_kept_in_the_extra_data() -> None:
    state = GamepadState.model_validate({"devices": [], "later": 1})

    assert state.model_extra == {"later": 1}


@pytest.mark.parametrize(
    "data",
    [
        {"devices": [{**_READY, "name": 5}]},
        {"devices": [{**_READY, "address": 5}]},
        {"devices": [{**_READY, "state": 5}]},
        {"devices": [_READY], "remotes": [{**_REMOTE, "name": 5}]},
        {"devices": [{**_READY, "player": f"{_MARK}-x"}]},
        {"devices": f"{_MARK}-x"},
    ],
)
def test_an_error_of_the_validation_shows_no_value(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as error:
        GamepadState.model_validate(data)

    text = str(error.value)
    assert _MARK not in text
    assert "00:00:5E" not in text
    assert "input_value" not in text
