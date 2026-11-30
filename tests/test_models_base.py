"""Tests for the base classes of the models."""

from typing import Annotated, Any, Literal, assert_type

import pytest
from pydantic import SecretStr, ValidationError

import awtrixng
from awtrixng import UNSET, RequestModel, ResponseModel, SecretValue, Unset
from awtrixng.models.base import _NULLABLE, _wire_dump


class _Part(RequestModel):
    some_text: str | None = None
    hold_ms: int | None = None


class _Other(RequestModel):
    other_value: int


class _Request(RequestModel):
    plain_text: str | None = None
    item_count: int | None = None
    is_enabled: bool | None = None
    fill_color: Annotated[str | None, _NULLABLE] = None
    single_part: _Part | None = None
    part_list: list[_Part] | None = None
    text_or_part: str | _Part | None = None
    one_of_parts: _Part | _Other | None = None
    mode_or_parts: Literal["auto"] | list[_Part] | None = None


class _ChildRequest(_Request):
    child_color: Annotated[str | None, _NULLABLE] = None
    child_text: str | None = None


class _RequiredRequest(RequestModel):
    required_text: str


class _Lists(RequestModel):
    text_list: list[str] | None = None
    count_list: list[int] | None = None
    ratio_list: list[float] | None = None
    flag_list: list[bool] | None = None
    part_list: list[_Part] | None = None
    count_lists: list[list[int]] | None = None
    mode_list: list[Literal["auto"]] | None = None


class _Holder(RequestModel):
    child: _Lists | None = None
    child_list: list[_Lists] | None = None
    child_map: dict[str, _Lists] | None = None
    child_holder: "_Holder | None" = None


class _Anything(RequestModel):
    any_map: dict[str, Any] | None = None


class _Login(RequestModel):
    user_name: str | None = None
    pass_word: SecretValue | None = None
    api_key: Annotated[SecretValue | None, _NULLABLE] = None


class _Account(RequestModel):
    login_list: list[_Login] | None = None


class _Keyring(RequestModel):
    key_map: dict[str, SecretValue] | None = None


class _Entry(ResponseModel):
    entry_name: str


class _Response(ResponseModel):
    current_app: str
    message_count: int | None = None
    entry_list: list[_Entry] | None = None


@pytest.mark.parametrize(
    "name", ["RequestModel", "ResponseModel", "SecretValue", "UNSET", "Unset"]
)
def test_base_name_is_exported(name: str) -> None:
    assert name in awtrixng.__all__


def test_unset_fields_are_not_sent() -> None:
    assert _wire_dump(_Request()) == {}
    assert _wire_dump(_Request(item_count=0)) == {"itemCount": 0}


def test_all_wire_names_are_camel_case() -> None:
    request = _Request(
        plain_text="a",
        item_count=1,
        is_enabled=False,
        fill_color="#000000",
        single_part=_Part(some_text="b", hold_ms=2),
        part_list=[_Part(some_text="c")],
        text_or_part=_Part(hold_ms=3),
        one_of_parts=_Other(other_value=4),
        mode_or_parts=[_Part(hold_ms=5)],
    )

    assert _wire_dump(request) == {
        "plainText": "a",
        "itemCount": 1,
        "isEnabled": False,
        "fillColor": "#000000",
        "singlePart": {"someText": "b", "holdMs": 2},
        "partList": [{"someText": "c"}],
        "textOrPart": {"holdMs": 3},
        "oneOfParts": {"otherValue": 4},
        "modeOrParts": [{"holdMs": 5}],
    }


@pytest.mark.parametrize(
    ("request_model", "wire"),
    [
        (_Request(text_or_part="a"), {"textOrPart": "a"}),
        (_Request(mode_or_parts="auto"), {"modeOrParts": "auto"}),
        (_Request(single_part=_Part()), {"singlePart": {}}),
    ],
)
def test_union_and_empty_values_are_sent(
    request_model: _Request, wire: dict[str, object]
) -> None:
    assert _wire_dump(request_model) == wire


def test_assigned_field_is_sent() -> None:
    request = _Request()

    request.plain_text = "a"

    assert _wire_dump(request) == {"plainText": "a"}


def test_nullable_none_is_sent_as_null() -> None:
    assert _wire_dump(_Request(fill_color=None)) == {"fillColor": None}


def test_nullable_none_can_be_assigned() -> None:
    request = _Request(fill_color="#000000")

    request.fill_color = None

    assert _wire_dump(request) == {"fillColor": None}


def test_nullable_marker_is_inherited() -> None:
    request = _ChildRequest(fill_color=None, child_color=None)

    assert _wire_dump(request) == {"fillColor": None, "childColor": None}


@pytest.mark.parametrize(
    "field",
    [name for name in _ChildRequest.model_fields if not name.endswith("_color")],
)
def test_none_is_rejected_for_other_fields(field: str) -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _ChildRequest.model_validate({field: None})


def test_none_cannot_be_assigned_to_other_fields() -> None:
    request = _Request(plain_text="a")

    with pytest.raises(ValidationError, match="None is not allowed"):
        request.plain_text = None
    with pytest.raises(ValidationError, match="None is not allowed"):
        request.item_count = None

    assert request.plain_text == "a"
    assert _wire_dump(request) == {"plainText": "a"}


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _Request(plain_txt="a")  # type: ignore[call-arg]


def test_unknown_field_cannot_be_assigned() -> None:
    request = _Request()

    with pytest.raises(ValidationError, match="no attribute"):
        request.plain_txt = "a"  # type: ignore[attr-defined]


def test_missing_required_field_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Field required"):
        _RequiredRequest()  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "values",
    [
        {"plain_text": 1},
        {"plain_text": b"a"},
        {"item_count": "1"},
        {"item_count": 1.0},
        {"item_count": True},
        {"is_enabled": 1},
        {"is_enabled": "true"},
        {"part_list": (_Part(),)},
        {"single_part": _Other(other_value=1)},
        {"mode_or_parts": "manual"},
    ],
)
def test_wrong_type_is_rejected(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _Request.model_validate(values)


def test_wrong_type_is_rejected_by_the_type_checker_too() -> None:
    with pytest.raises(ValidationError):
        _Request(item_count="1")  # type: ignore[arg-type]


def test_wrong_type_cannot_be_assigned() -> None:
    request = _Request(item_count=1)

    with pytest.raises(ValidationError):
        request.item_count = "2"  # type: ignore[assignment]

    assert request.item_count == 1


def test_validation_error_text_hides_the_input() -> None:
    with pytest.raises(ValidationError) as caught:
        _Request.model_validate({"item_count": "hidden-value"})

    assert "hidden-value" not in str(caught.value)
    assert "hidden-value" not in repr(caught.value)


def test_wire_names_are_accepted_as_input() -> None:
    request = _Request.model_validate({"plainText": "a"})

    assert request.plain_text == "a"


def test_nested_model_instance_is_kept() -> None:
    part = _Part(some_text="a")

    assert _Request(single_part=part).single_part is part


def test_strict_mode_accepts_a_dict_for_a_nested_model() -> None:
    # Only type checkers insist on an instance.
    request = _Request(single_part={"some_text": "a"})  # type: ignore[arg-type]

    assert request.single_part == _Part(some_text="a")


@pytest.mark.parametrize(
    "part",
    [{"some_text": 1}, {"unknown": "a"}, {"some_text": None}],
)
def test_nested_dict_is_validated_like_a_model(part: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _Request.model_validate({"single_part": part})


def test_response_is_read_by_wire_names() -> None:
    response = _Response.model_validate(
        {"currentApp": "Time", "messageCount": 2, "entryList": [{"entryName": "a"}]}
    )

    assert response.current_app == "Time"
    assert response.message_count == 2
    assert response.entry_list == [_Entry(entry_name="a")]


def test_response_fields_can_be_omitted() -> None:
    response = _Response.model_validate({"currentApp": "Time"})

    assert response.message_count is None


def test_response_converts_types() -> None:
    response = _Response.model_validate({"currentApp": "Time", "messageCount": "2"})

    assert response.message_count == 2


def test_response_keeps_unknown_fields() -> None:
    response = _Response.model_validate(
        {
            "currentApp": "Time",
            "newKey": 1,
            "entryList": [{"entryName": "a", "newEntryKey": "b"}],
        }
    )

    assert response.model_extra == {"newKey": 1}
    assert response.entry_list is not None
    assert response.entry_list[0].model_extra == {"newEntryKey": "b"}


def test_response_error_text_hides_the_input() -> None:
    with pytest.raises(ValidationError) as caught:
        _Response.model_validate({"currentApp": "Time", "messageCount": "hidden-value"})

    assert "hidden-value" not in str(caught.value)
    assert "hidden-value" not in repr(caught.value)


def test_copy_with_update_sets_the_fields() -> None:
    request = _Request(plain_text="a", item_count=1)

    copied = request.model_copy(update={"item_count": 2, "fill_color": None})

    assert copied.model_fields_set == {"plain_text", "item_count", "fill_color"}
    assert _wire_dump(copied) == {"plainText": "a", "itemCount": 2, "fillColor": None}
    assert _wire_dump(request) == {"plainText": "a", "itemCount": 1}


@pytest.mark.parametrize("deep", [False, True])
@pytest.mark.parametrize("update", [None, {}])
def test_copy_without_changes_is_equal(
    update: dict[str, object] | None, deep: bool
) -> None:
    request = _Request(plain_text="a", part_list=[_Part(some_text="b")])

    copied = request.model_copy(update=update, deep=deep)

    assert copied == request
    assert copied is not request
    assert copied.model_fields_set == request.model_fields_set


@pytest.mark.parametrize("update", [None, {"item_count": 2}])
def test_deep_copy_does_not_share_nested_models(
    update: dict[str, object] | None,
) -> None:
    part = _Part(some_text="a")

    copied = _Request(single_part=part).model_copy(update=update, deep=True)

    assert copied.single_part == part
    assert copied.single_part is not part


@pytest.mark.parametrize(
    "update",
    [
        {"unknown": 1},
        {"plainText": "b"},
        {"itemCount": 2},
        {"_private": 1},
        {"model_dump": 1},
        {"plain_text": None},
        {"item_count": "2"},
        {"single_part": {"someText": "b"}},
    ],
)
def test_copy_rejects_an_invalid_update(update: dict[str, object]) -> None:
    request = _Request(plain_text="a")

    with pytest.raises(ValidationError):
        request.model_copy(update=update)

    assert _wire_dump(request) == {"plainText": "a"}


def test_copy_with_update_validates_values_changed_in_place() -> None:
    request = _Request(part_list=[])
    assert request.part_list is not None
    request.part_list.append("a")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        request.model_copy(update={"item_count": 1})


@pytest.mark.parametrize(
    "request_model",
    [
        _Request(part_list=[]),
        _Request(mode_or_parts=[]),
    ],
)
def test_wrong_value_added_in_place_is_not_sent(request_model: _Request) -> None:
    parts = request_model.part_list
    if parts is None:
        assert isinstance(request_model.mode_or_parts, list)
        parts = request_model.mode_or_parts
    parts.append("hidden-value")  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="_Request holds an invalid value") as caught:
        _wire_dump(request_model)

    # The error of pydantic shows the value, so it must not come along.
    assert "hidden-value" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        *((field, None) for field in _Lists.model_fields),
        ("mode_list", "hidden-value"),
        ("part_list", _Other(other_value=1)),
        ("count_list", True),
        ("ratio_list", True),
        ("text_list", str),
        ("count_list", int),
        ("part_list", _Part),
        ("part_list", _Other),
    ],
)
def test_invalid_value_appended_to_a_list_is_not_sent(
    field: str, value: object
) -> None:
    request = _Lists.model_validate({field: []})
    getattr(request, field).append(value)

    with pytest.raises(ValueError, match="_Lists holds an invalid value") as caught:
        _wire_dump(request)

    assert "hidden-value" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "request_model",
    [
        _Request.model_construct(plain_text=None),
        _Request.model_construct(item_count="hidden-value"),  # type: ignore[arg-type]
        _RequiredRequest.model_construct(),  # type: ignore[call-arg]
    ],
)
def test_invalid_constructed_model_is_not_sent(request_model: RequestModel) -> None:
    with pytest.raises(ValueError, match="holds an invalid value") as caught:
        _wire_dump(request_model)

    assert "hidden-value" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def _holders(child: _Lists) -> list[_Holder]:
    """Return holders that have ``child`` in each place a model can be."""
    return [
        _Holder(child=child),
        _Holder(child_list=[child]),
        _Holder(child_map={"a": child}),
        _Holder(child_holder=_Holder(child_list=[child])),
    ]


@pytest.mark.parametrize("holder", _holders(_Lists.model_construct(text_list=None)))
def test_invalid_constructed_nested_model_is_not_sent(holder: _Holder) -> None:
    with pytest.raises(ValueError, match="_Holder holds an invalid value") as caught:
        _wire_dump(holder)

    assert caught.value.__context__ is None


@pytest.mark.parametrize("place", range(len(_holders(_Lists()))))
@pytest.mark.parametrize("value", [None, True, int])
def test_invalid_value_in_a_nested_model_is_not_sent(place: int, value: object) -> None:
    child = _Lists(count_list=[])
    holder = _holders(child)[place]
    assert child.count_list is not None
    child.count_list.append(value)  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="_Holder holds an invalid value") as caught:
        _wire_dump(holder)

    assert caught.value.__context__ is None


def test_valid_value_added_in_place_is_sent() -> None:
    child = _Lists(part_list=[])
    holder = _Holder(child=child)
    assert child.part_list is not None

    child.part_list.append(_Part(hold_ms=1))

    assert _wire_dump(holder) == {"child": {"partList": [{"holdMs": 1}]}}


def test_list_that_contains_itself_is_not_sent() -> None:
    loop: list[object] = []
    loop.append(loop)

    with pytest.raises(ValueError, match="_Anything holds an invalid value"):
        _wire_dump(_Anything(any_map={"a": loop}))


@pytest.mark.parametrize("secret", ["hunter2", SecretStr("hunter2")])
def test_secret_is_stored_as_secret_str(secret: str | SecretStr) -> None:
    constructed = _Login(pass_word=secret)
    assigned = _Login()
    assigned.pass_word = secret

    assert constructed.pass_word == SecretStr("hunter2")
    assert assigned.pass_word == SecretStr("hunter2")


def test_secret_is_masked_in_repr() -> None:
    account = _Account(login_list=[_Login(pass_word="hunter2")])

    assert "hunter2" not in repr(account)
    assert "hunter2" not in str(account)


def test_secret_is_masked_in_dumps() -> None:
    account = _Account(login_list=[_Login(pass_word="hunter2")])

    assert "hunter2" not in str(account.model_dump())
    assert "hunter2" not in str(account.model_dump(mode="json"))
    assert "hunter2" not in account.model_dump_json()
    assert _wire_dump(account) == {"loginList": [{"passWord": "**********"}]}


def test_secret_is_revealed_for_a_request() -> None:
    account = _Account(login_list=[_Login(pass_word="hunter2", api_key=None)])

    assert _wire_dump(account, reveal_secrets=True) == {
        "loginList": [{"passWord": "hunter2", "apiKey": None}]
    }


def test_empty_secret_is_sent_as_an_empty_string() -> None:
    login = _Login(api_key="")

    assert _wire_dump(login, reveal_secrets=True) == {"apiKey": ""}


@pytest.mark.parametrize("value", [8472, b"8472", ["8472"]])
def test_secret_of_wrong_type_is_rejected(value: object) -> None:
    with pytest.raises(ValidationError, match="expected a str or SecretStr") as caught:
        _Login.model_validate({"pass_word": value})

    assert "8472" not in str(caught.value)


@pytest.mark.parametrize(
    "values",
    [
        {"pass_wrd": "hunter2"},
        {"user_name": 1, "pass_word": "hunter2"},
        {"pass_word": "hunter2", "api_key": 1},
    ],
)
def test_secret_is_not_in_validation_error_text(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError) as caught:
        _Login.model_validate(values)

    assert "hunter2" not in str(caught.value)
    assert "hunter2" not in repr(caught.value)


def test_failed_assignment_does_not_show_the_secret() -> None:
    login = _Login(pass_word="hunter2")

    with pytest.raises(ValidationError) as caught:
        login.user_name = 1  # type: ignore[assignment]

    assert "hunter2" not in str(caught.value)


def test_secret_cannot_be_none_unless_nullable() -> None:
    with pytest.raises(ValidationError, match="None is not allowed"):
        _Login(pass_word=None)


def test_secret_set_by_a_copy_is_masked() -> None:
    login = _Login().model_copy(update={"pass_word": "hunter2"})

    assert login.pass_word == SecretStr("hunter2")
    assert "hunter2" not in repr(login)
    assert "hunter2" not in login.model_dump_json()
    assert _wire_dump(login, reveal_secrets=True) == {"passWord": "hunter2"}


@pytest.mark.parametrize("secret", ["hunter2", SecretStr("hunter2")])
def test_secret_added_in_place_is_masked_in_dumps(secret: str | SecretStr) -> None:
    keyring = _Keyring(key_map={})
    assert keyring.key_map is not None

    keyring.key_map["name"] = secret

    assert "hunter2" not in str(keyring.model_dump())
    assert "hunter2" not in str(keyring.model_dump(mode="json"))
    assert "hunter2" not in keyring.model_dump_json()
    assert _wire_dump(keyring) == {"keyMap": {"name": "**********"}}
    assert _wire_dump(keyring, reveal_secrets=True) == {"keyMap": {"name": "hunter2"}}


@pytest.mark.parametrize("value", [8472, "**********"])
def test_invalid_secret_added_in_place_is_not_sent(value: object) -> None:
    keyring = _Keyring(key_map={"good": "hunter2"})
    assert keyring.key_map is not None
    keyring.key_map["bad"] = value  # type: ignore[assignment]

    with pytest.raises(ValueError, match="_Keyring holds an invalid value") as caught:
        _wire_dump(keyring, reveal_secrets=True)

    assert "hunter2" not in str(caught.value)
    assert "8472" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("mask", ["**********", SecretStr("**********")])
def test_mask_is_not_accepted_as_a_secret(mask: str | SecretStr) -> None:
    with pytest.raises(ValidationError, match="mask of a secret"):
        _Login(pass_word=mask)
    with pytest.raises(ValidationError, match="mask of a secret"):
        _Login().model_copy(update={"pass_word": mask})


@pytest.mark.parametrize("secret", ["*********", "***********", "********** "])
def test_other_asterisks_are_a_secret(secret: str) -> None:
    login = _Login(pass_word=secret)

    assert _wire_dump(login, reveal_secrets=True) == {"passWord": secret}


def test_json_dump_of_a_secret_cannot_be_read_again() -> None:
    dumped = _Login(pass_word="hunter2").model_dump(mode="json", exclude_unset=True)

    with pytest.raises(ValidationError, match="mask of a secret"):
        _Login.model_validate(dumped)


def test_python_dump_of_a_secret_can_be_read_again() -> None:
    login = _Login(pass_word="hunter2")

    copied = _Login.model_validate(login.model_dump(exclude_unset=True))

    assert copied == login


@pytest.mark.parametrize("mode", ["validation", "serialization"])
def test_secret_has_a_json_schema(mode: Literal["validation", "serialization"]) -> None:
    schema = _Login.model_json_schema(mode=mode)

    assert set(schema["properties"]) == {"userName", "passWord", "apiKey"}


def _describe(color: str | Unset | None = UNSET) -> str:
    if color is UNSET:
        return "omitted"
    # The type checker rules out UNSET from here on.
    assert_type(color, str | None)
    return "null" if color is None else color


def test_unset_differs_from_none() -> None:
    assert _describe() == "omitted"
    assert _describe(UNSET) == "omitted"
    assert _describe(None) == "null"
    assert _describe("#000000") == "#000000"


def test_unset_has_a_short_repr() -> None:
    assert repr(UNSET) == "UNSET"
