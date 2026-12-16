"""Tests for the models of the script sign-ins."""

import json
import pickle
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

import awtrixng
from awtrixng import OAuthList, OAuthStatus, ResponseModel
from tests.unknown_fields import unknown_fields

# A text that is no real value, and that no other value of a test holds.
_MARK = "OAUTHMARK-6024-hn"


def _status(**changes: Any) -> dict[str, Any]:
    return {
        "name": "script-a",
        "provider": "accounts.example.invalid",
        "scope": "read write",
        "pkce": True,
        "clientId": "client-id",
        "clientSecretSet": False,
        "state": "signedOut",
        **changes,
    }


def _list(**changes: Any) -> dict[str, Any]:
    return {
        "redirectUri": "https://redirect.example.invalid/callback",
        "apps": [_status()],
        **changes,
    }


def _parse_status(answer: object) -> OAuthStatus:
    return OAuthStatus.model_validate_json(json.dumps(answer))


def _parse_list(answer: object) -> OAuthList:
    return OAuthList.model_validate_json(json.dumps(answer))


def test_the_models_are_response_models_and_are_exported() -> None:
    for model in (OAuthStatus, OAuthList):
        assert issubclass(model, ResponseModel)
        assert model.__name__ in awtrixng.__all__


def test_the_fields_have_their_wire_names() -> None:
    names = {name: field.alias for name, field in OAuthStatus.model_fields.items()}

    assert names == {
        "name": "name",
        "provider": "provider",
        "scope": "scope",
        "pkce": "pkce",
        "client_id": "clientId",
        "client_secret_set": "clientSecretSet",
        "state": "state",
        "error": "error",
        "invalid": "invalid",
    }
    assert {name: field.alias for name, field in OAuthList.model_fields.items()} == {
        "redirect_uri": "redirectUri",
        "apps": "apps",
    }


def test_a_status_is_read_as_it_is() -> None:
    status = _parse_status(_status())

    assert status.name == "script-a"
    assert status.provider == "accounts.example.invalid"
    assert status.scope == "read write"
    assert status.pkce is True
    assert status.client_id == "client-id"
    assert status.client_secret_set is False
    assert status.state == "signedOut"
    assert status.error is None
    assert status.invalid is None
    assert unknown_fields(status) == []


def test_error_and_invalid_are_optional_and_none_when_the_clock_leaves_them_out() -> (
    None
):
    status = _parse_status(_status())

    assert {"error", "invalid"}.isdisjoint(status.model_fields_set)
    assert (
        status.model_dump(mode="json", by_alias=True, exclude_unset=True) == _status()
    )


def test_error_and_invalid_are_read_when_they_are_sent() -> None:
    status = _parse_status(
        _status(state="error", error="no connection", invalid="@oauth: broken")
    )

    assert status.error == "no connection"
    assert status.invalid == "@oauth: broken"
    assert {"error", "invalid"} <= status.model_fields_set


@pytest.mark.parametrize(
    "state", ["signedOut", "pending", "signedIn", "error", "somethingNew", ""]
)
def test_every_state_is_read_as_a_plain_text(state: str) -> None:
    assert _parse_status(_status(state=state)).state == state


def test_the_secret_flag_and_pkce_are_read_both_ways() -> None:
    for flag in (True, False):
        status = _parse_status(_status(clientSecretSet=flag, pkce=not flag))

        assert status.client_secret_set is flag
        assert status.pkce is (not flag)


@pytest.mark.parametrize(
    "key",
    ["name", "provider", "scope", "pkce", "clientId", "clientSecretSet", "state"],
)
def test_a_missing_key_of_a_status_is_an_error(key: str) -> None:
    answer = _status()
    del answer[key]

    with pytest.raises(ValidationError):
        _parse_status(answer)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("name", 1),
        ("name", None),
        ("provider", ["x"]),
        ("scope", 1.5),
        ("pkce", 1),
        ("pkce", "true"),
        ("pkce", None),
        ("clientId", 5),
        ("clientId", None),
        ("clientSecretSet", 0),
        ("clientSecretSet", "false"),
        ("state", 3),
        ("state", None),
        ("error", 4),
        ("invalid", ["x"]),
    ],
)
def test_a_value_of_another_type_is_an_error(key: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _parse_status(_status(**{key: value}))


def test_the_list_holds_the_redirect_address_and_the_statuses() -> None:
    listed = _parse_list(
        _list(apps=[_status(), _status(name="script-b", pkce=False, state="signedIn")])
    )

    assert listed.redirect_uri == "https://redirect.example.invalid/callback"
    assert [status.name for status in listed.apps] == ["script-a", "script-b"]
    assert all(isinstance(status, OAuthStatus) for status in listed.apps)
    assert unknown_fields(listed) == []


def test_the_list_can_be_empty() -> None:
    assert _parse_list(_list(apps=[])).apps == []


@pytest.mark.parametrize("key", ["redirectUri", "apps"])
def test_a_missing_key_of_the_list_is_an_error(key: str) -> None:
    answer = _list()
    del answer[key]

    with pytest.raises(ValidationError):
        _parse_list(answer)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("redirectUri", 1),
        ("redirectUri", None),
        ("apps", None),
        ("apps", {}),
        ("apps", ["x"]),
        ("apps", [{"name": "only"}]),
    ],
)
def test_a_value_of_another_type_in_the_list_is_an_error(
    key: str, value: object
) -> None:
    with pytest.raises(ValidationError):
        _parse_list(_list(**{key: value}))


def test_unknown_keys_are_kept_in_model_extra() -> None:
    status = _parse_status(_status(newField=1))
    listed = _parse_list(_list(newField=[2]))

    assert status.model_extra == {"newField": 1}
    assert listed.model_extra == {"newField": [2]}
    assert unknown_fields(status) == ["newField"]
    assert unknown_fields(listed) == ["newField"]


@pytest.mark.parametrize("key", ["accessToken", "refreshToken", "clientSecret", "auth"])
def test_an_unknown_key_that_names_a_secret_is_masked(key: str) -> None:
    status = _parse_status(_status(**{key: _MARK}))
    listed = _parse_list(_list(**{key: _MARK}))

    for model in (status, listed):
        extra = model.model_extra
        assert extra is not None
        assert isinstance(extra[key], SecretStr)
        assert extra[key].get_secret_value() == _MARK
        assert _MARK not in repr(model)
        assert _MARK not in str(model)
        assert _MARK not in model.model_dump_json()


def test_the_client_id_is_left_out_of_repr_and_str_but_is_there() -> None:
    status = _parse_status(_status(clientId=_MARK))

    assert status.client_id == _MARK
    assert _MARK not in repr(status)
    assert _MARK not in str(status)
    assert _MARK not in repr(_parse_list(_list(apps=[_status(clientId=_MARK)])))
    assert status.model_dump(by_alias=True)["clientId"] == _MARK


@pytest.mark.parametrize("value", [_MARK, 7, [_MARK], {"k": _MARK}])
def test_the_errors_of_the_validation_show_no_value(value: object) -> None:
    for parse, answer in (
        (_parse_status, _status(clientId=value, pkce=value, clientSecretSet=value)),
        (
            _parse_list,
            _list(redirectUri=value, apps=[_status(clientId=value, pkce=value)]),
        ),
    ):
        with pytest.raises(ValidationError) as caught:
            parse(answer)

        assert _MARK not in str(caught.value)
        assert _MARK not in repr(caught.value)
        assert all(
            _MARK not in str(error.get("msg")) for error in caught.value.errors()
        )


def test_the_models_can_be_copied_and_pickled() -> None:
    listed = _parse_list(_list(apps=[_status(error="no connection", state="error")]))

    assert pickle.loads(pickle.dumps(listed)) == listed
    assert listed.model_copy() == listed
