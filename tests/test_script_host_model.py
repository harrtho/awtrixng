"""Tests for the models of the status of the script host."""

from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

import awtrixng
from awtrixng import ResponseModel, ScriptHostOffer, ScriptHostStatus

_MARK = "MARKER-5519-zk"
_OFFER = {"name": "bench", "address": "192.0.2.7", "port": 8765}
_UNPAIRED: dict[str, Any] = {"mode": "off", "host": "", "link": "off", "offers": []}
_PAIRED: dict[str, Any] = {
    "mode": "remote",
    "host": "host.invalid:9",
    "link": "notFound",
    "offers": [],
}


def _status(**changes: Any) -> ScriptHostStatus:
    return ScriptHostStatus.model_validate({**_PAIRED, **changes})


@pytest.mark.parametrize("name", ["ScriptHostStatus", "ScriptHostOffer"])
def test_the_models_are_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_the_models_are_response_models() -> None:
    assert issubclass(ScriptHostStatus, ResponseModel)
    assert issubclass(ScriptHostOffer, ResponseModel)


def test_the_status_has_exactly_the_documented_fields() -> None:
    assert list(ScriptHostStatus.model_fields) == [
        "mode",
        "host",
        "link",
        "key",
        "offers",
    ]
    assert list(ScriptHostOffer.model_fields) == ["name", "address", "port"]


def test_an_unpaired_answer_is_read_by_its_wire_names() -> None:
    status = ScriptHostStatus.model_validate(_UNPAIRED)

    assert status.mode == "off"
    assert status.host == ""
    assert status.link == "off"
    assert status.key is None
    assert status.offers == []
    assert status.model_extra == {}


def test_a_paired_answer_with_the_key_holds_it_as_a_secret() -> None:
    status = _status(key=f"{_MARK}-key")

    assert status.mode == "remote"
    assert status.host == "host.invalid:9"
    assert status.link == "notFound"
    assert isinstance(status.key, SecretStr)
    assert status.key.get_secret_value() == f"{_MARK}-key"


def test_a_key_that_was_not_sent_and_one_that_is_null_are_none() -> None:
    assert _status().key is None
    assert _status(key=None).key is None
    assert "key" not in _status().model_fields_set
    assert "key" in _status(key=None).model_fields_set


def test_an_empty_key_is_an_empty_secret() -> None:
    status = _status(key="")

    assert status.key is not None
    assert status.key.get_secret_value() == ""


@pytest.mark.parametrize("link", ["off", "resolving", "notFound", "down", "up", "new"])
def test_every_value_of_the_link_is_kept_as_text(link: str) -> None:
    assert _status(link=link).link == link


@pytest.mark.parametrize("mode", ["off", "remote", "other"])
def test_every_value_of_the_mode_is_kept_as_text(mode: str) -> None:
    assert _status(mode=mode).mode == mode


@pytest.mark.parametrize("missing", ["mode", "host", "link", "offers"])
def test_a_field_that_is_missing_fails_the_answer(missing: str) -> None:
    body = {key: value for key, value in _PAIRED.items() if key != missing}

    with pytest.raises(ValidationError) as caught:
        ScriptHostStatus.model_validate(body)

    assert missing in str(caught.value)


@pytest.mark.parametrize("name", ["name", "address", "port"])
def test_a_field_of_an_offer_that_is_missing_fails_the_answer(name: str) -> None:
    offer = {key: value for key, value in _OFFER.items() if key != name}

    with pytest.raises(ValidationError):
        _status(offers=[offer])


@pytest.mark.parametrize(
    "changes",
    [
        {"mode": 1},
        {"mode": None},
        {"host": 5},
        {"host": ["x"]},
        {"link": True},
        {"link": {"a": 1}},
        {"offers": None},
        {"offers": "none"},
        {"offers": {"name": "x"}},
        {"offers": [1]},
        {"offers": [{**_OFFER, "port": "8765"}]},
        {"offers": [{**_OFFER, "port": 1.5}]},
        {"offers": [{**_OFFER, "name": 3}]},
        {"offers": [{**_OFFER, "address": None}]},
        {"key": 5},
        {"key": ["x"]},
    ],
)
def test_a_value_of_the_wrong_type_fails_the_answer(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _status(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"mode": [_MARK]},
        {"host": {"a": _MARK}},
        {"link": [_MARK]},
        {"offers": [{**_OFFER, "port": f"{_MARK}-port"}]},
        {"offers": [{**_OFFER, "name": [_MARK]}]},
        {"offers": f"{_MARK}-offers"},
        {"key": [_MARK]},
        {"key": {"a": _MARK}},
        {f"{_MARK}-token": [1], "mode": [_MARK]},
    ],
)
def test_the_error_of_a_wrong_type_shows_no_value(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as caught:
        _status(**changes)

    assert _MARK not in str(caught.value)
    assert _MARK not in repr(caught.value)


def test_a_body_that_is_not_an_object_fails_without_a_value() -> None:
    for body in (None, [_MARK], f"{_MARK}-text", 5):
        with pytest.raises(ValidationError) as caught:
            ScriptHostStatus.model_validate(body)

        assert _MARK not in str(caught.value)


@pytest.mark.parametrize("count", [0, 1, 4, 5])
def test_any_number_of_offers_is_read(count: int) -> None:
    offers = [{**_OFFER, "port": 8000 + index} for index in range(count)]

    status = _status(offers=offers)

    assert [offer.port for offer in status.offers] == [8000 + i for i in range(count)]
    assert all(isinstance(offer, ScriptHostOffer) for offer in status.offers)


def test_an_offer_is_read_with_all_three_fields() -> None:
    (offer,) = _status(offers=[_OFFER]).offers

    assert (offer.name, offer.address, offer.port) == ("bench", "192.0.2.7", 8765)


def test_an_unknown_key_of_an_offer_is_kept() -> None:
    (offer,) = _status(offers=[{**_OFFER, "extra": 1}]).offers

    assert offer.model_extra == {"extra": 1}


def test_an_unknown_key_of_an_offer_that_names_a_secret_is_masked() -> None:
    (offer,) = _status(offers=[{**_OFFER, "pairKey": f"{_MARK}-text"}]).offers

    assert offer.model_extra is not None
    assert isinstance(offer.model_extra["pairKey"], SecretStr)
    assert offer.model_extra["pairKey"].get_secret_value() == f"{_MARK}-text"
    for shown in (repr(offer), str(offer), offer.model_dump_json()):
        assert _MARK not in shown


def test_an_unknown_key_is_kept_in_the_extra_fields() -> None:
    status = _status(lastSeen=12, nested={"a": [1]})

    assert status.model_extra == {"lastSeen": 12, "nested": {"a": [1]}}


@pytest.mark.parametrize(
    "name",
    [
        "pairKey",
        "newKey",
        "apiToken",
        "clientSecret",
        "passphrase",
        "pwd",
        "psk",
        "credential",
        "authHeader",
        "bearer",
        "PASSWORD",
        "Key2",
    ],
)
def test_an_unknown_key_that_names_a_secret_is_masked(name: str) -> None:
    status = _status(**{name: f"{_MARK}-text"})

    assert status.model_extra is not None
    assert isinstance(status.model_extra[name], SecretStr)
    assert status.model_extra[name].get_secret_value() == f"{_MARK}-text"
    for shown in (
        repr(status),
        str(status),
        str(status.model_dump()),
        str(status.model_dump(mode="json")),
        status.model_dump_json(),
        repr(status.model_extra),
    ):
        assert _MARK not in shown


def test_an_unknown_secret_that_is_no_text_is_masked_too() -> None:
    status = _status(apiToken={"a": [_MARK]}, listKey=[_MARK, 1], numKey=7)

    assert _MARK not in repr(status)
    assert _MARK not in str(status)
    assert _MARK not in status.model_dump_json()
    assert _MARK not in str(status.model_dump())


def test_a_null_of_an_unknown_secret_stays_none() -> None:
    status = _status(apiToken=None)

    assert status.model_extra == {"apiToken": None}


def test_the_known_key_is_not_taken_for_an_unknown_one() -> None:
    status = _status(key=f"{_MARK}-key", pairKey=f"{_MARK}-pair")

    assert status.key is not None
    assert status.model_extra is not None
    assert list(status.model_extra) == ["pairKey"]


def test_an_unknown_key_without_a_secret_word_is_not_masked() -> None:
    status = _status(note=f"{_MARK}-note")

    assert status.model_extra == {"note": f"{_MARK}-note"}
    assert f"{_MARK}-note" in repr(status)


def test_the_key_is_masked_in_repr_str_and_every_dump() -> None:
    status = _status(key=f"{_MARK}-key")

    for shown in (
        repr(status),
        str(status),
        str(status.model_dump()),
        str(status.model_dump(by_alias=True)),
        str(status.model_dump(mode="json")),
        status.model_dump_json(),
        status.model_dump_json(by_alias=True),
        repr(status.key),
        str(status.key),
    ):
        assert _MARK not in shown
    assert "**********" in repr(status)
    assert status.model_dump_json().count("**********") == 1


def test_an_empty_key_shows_no_mask_as_there_is_nothing_to_hide() -> None:
    status = _status(key="")

    assert "**********" not in repr(status)
    assert "key=SecretStr('')" in repr(status)


def test_a_status_without_a_key_shows_none_for_it() -> None:
    assert "key=None" in repr(_status())
    assert _status().model_dump()["key"] is None


def test_an_answer_that_was_dumped_is_the_same_after_a_round_trip_of_the_rest() -> None:
    status = _status(offers=[_OFFER])

    again = ScriptHostStatus.model_validate(status.model_dump(exclude={"key"}))

    assert again.offers == status.offers
    assert (again.mode, again.host, again.link) == (
        "remote",
        "host.invalid:9",
        "notFound",
    )
