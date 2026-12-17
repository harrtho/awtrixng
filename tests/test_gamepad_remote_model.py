"""Tests for the model of the session of a phone that plays through the clock."""

import json
import pickle
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

import awtrixng
from awtrixng import GamepadRemoteSession, ResponseModel

_TOKEN = "00112233445566778899aabbccddeeff"
_ANSWER: dict[str, Any] = {
    "port": 4214,
    "token": _TOKEN,
    "player": 2,
    "session": 7,
}


def _session(**changes: Any) -> GamepadRemoteSession:
    return GamepadRemoteSession.model_validate({**_ANSWER, **changes})


def test_the_model_is_exported_and_is_a_response_model() -> None:
    assert "GamepadRemoteSession" in awtrixng.__all__
    assert issubclass(GamepadRemoteSession, ResponseModel)
    assert awtrixng.GamepadRemoteSession is GamepadRemoteSession


def test_the_model_has_exactly_the_documented_fields() -> None:
    assert list(GamepadRemoteSession.model_fields) == [
        "port",
        "token",
        "player",
        "session",
    ]


def test_the_answer_of_a_clock_is_read() -> None:
    session = _session()

    assert (session.port, session.player, session.session) == (4214, 2, 7)
    assert isinstance(session.token, SecretStr)
    assert session.token.get_secret_value() == _TOKEN
    assert session.model_extra == {}


@pytest.mark.parametrize("key", ["port", "token", "player", "session"])
def test_every_field_is_required(key: str) -> None:
    data = {k: v for k, v in _ANSWER.items() if k != key}

    with pytest.raises(ValidationError):
        GamepadRemoteSession.model_validate(data)


@pytest.mark.parametrize(
    "token", [_TOKEN, _TOKEN.upper(), "0A1b2C3d4E5f6A7b8C9d0E1f2A3b4C5d"]
)
def test_a_token_of_32_hexadecimal_digits_is_read_in_both_cases(token: str) -> None:
    assert _session(token=token).token.get_secret_value() == token


def test_a_token_that_is_a_secret_str_is_read() -> None:
    assert _session(token=SecretStr(_TOKEN)).token.get_secret_value() == _TOKEN


@pytest.mark.parametrize(
    "token",
    [
        "",
        _TOKEN[:-1],
        _TOKEN + "0",
        "g" + _TOKEN[1:],
        " " + _TOKEN[1:],
        _TOKEN + "\n",
        "\u0660" * 32,
        "0x" + _TOKEN[2:],
        "**********",
        None,
        7,
        True,
        b"00112233445566778899aabbccddeeff",
        [_TOKEN],
        SecretStr("**********"),
    ],
)
def test_a_token_that_is_not_32_hexadecimal_digits_is_refused(token: object) -> None:
    with pytest.raises(ValidationError):
        _session(token=token)


@pytest.mark.parametrize(
    "changes",
    [
        {"port": 0},
        {"port": 65536},
        {"port": -1},
        {"port": True},
        {"port": 4214.0},
        {"port": "4214"},
        {"port": None},
        {"player": 0},
        {"player": 3},
        {"player": True},
        {"player": 1.0},
        {"player": "1"},
        {"player": None},
        {"session": 0},
        {"session": -1},
        {"session": 2**32},
        {"session": True},
        {"session": 1.0},
        {"session": "7"},
        {"session": None},
    ],
)
def test_a_port_a_player_or_a_session_that_is_not_valid_is_refused(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        _session(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"port": 1},
        {"port": 65535},
        {"player": 1},
        {"player": 2},
        {"session": 1},
        {"session": 2**32 - 1},
    ],
)
def test_the_limits_of_the_port_the_player_and_the_session_are_read(
    changes: dict[str, Any],
) -> None:
    _session(**changes)


def test_the_token_is_masked_in_repr_str_and_every_dump() -> None:
    session = _session()

    shown = [
        repr(session),
        str(session),
        repr(session.token),
        str(session.token),
        str(session.model_dump()),
        json.dumps(session.model_dump(mode="json")),
        session.model_dump_json(),
        repr(session.model_dump()["token"]),
    ]

    for text in shown:
        assert _TOKEN not in text
        assert _TOKEN.upper() not in text
    assert "**********" in repr(session)
    assert session.model_dump(mode="json")["token"] == "**********"


def test_the_token_is_not_given_away_by_a_copy_or_a_pickle_text() -> None:
    session = _session()

    assert _TOKEN not in repr(session.model_copy())
    assert _TOKEN not in repr(session.model_copy(deep=True))
    assert _TOKEN not in repr(pickle.loads(pickle.dumps(session)))


def test_a_dump_is_not_read_again_as_the_token() -> None:
    dumped = _session().model_dump(mode="json")

    with pytest.raises(ValidationError):
        GamepadRemoteSession.model_validate(dumped)


def test_an_unknown_key_is_kept_and_one_that_names_a_secret_is_hidden() -> None:
    session = _session(extra="plain", authKey=f"{_TOKEN}-other", nested={"a": 1})

    assert session.model_extra is not None
    assert session.model_extra["extra"] == "plain"
    assert isinstance(session.model_extra["authKey"], SecretStr)
    assert f"{_TOKEN}-other" not in repr(session)
    assert f"{_TOKEN}-other" not in session.model_dump_json()


@pytest.mark.parametrize(
    "changes",
    [
        {"token": "short" + "marker-5531"},
        {"token": "marker-5531"},
        {"port": 99999, "token": "marker-5531"},
        {"player": 9},
        {"session": -4242},
    ],
)
def test_no_error_shows_a_value(changes: dict[str, Any]) -> None:
    data = {**_ANSWER, **changes, "other": "marker-5531"}
    with pytest.raises(ValidationError) as error:
        GamepadRemoteSession.model_validate(data)

    shown = [
        str(error.value),
        repr(error.value),
        str(error.value.__cause__),
        str(error.value.__context__),
    ]
    for text in shown:
        assert "marker-5531" not in text
        assert _TOKEN not in text
        assert "99999" not in text
        assert "4242" not in text


def test_a_token_that_is_wrong_gives_an_error_without_the_good_part_of_it() -> None:
    with pytest.raises(ValidationError) as error:
        _session(token=_TOKEN + "x")

    assert _TOKEN not in str(error.value)
    assert "32 hexadecimal digits" in str(error.value)


def test_a_json_answer_is_read_and_a_json_answer_without_a_token_is_refused() -> None:
    text = json.dumps(_ANSWER)

    assert GamepadRemoteSession.model_validate_json(text).session == 7
    with pytest.raises(ValidationError):
        GamepadRemoteSession.model_validate_json(
            json.dumps({k: v for k, v in _ANSWER.items() if k != "token"})
        )
