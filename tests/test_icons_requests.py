"""Tests for the requests about the icons of the clock."""

import json
from typing import Any

import httpx
import pytest

from awtrixng import InvalidResponseError, NotFoundError
from awtrixng._requests.base import BodyLimit, encode_json, read_answer
from awtrixng._requests.icons import (
    delete_icon_origin,
    list_icon_origins,
    rename_icon,
    set_icon_origin,
)
from awtrixng._requests.limits import SizeCheck, check_size, payload_too_large
from awtrixng._transport import client_config, request_arguments
from awtrixng.exceptions import PayloadTooLargeError
from awtrixng.models.base import UNSET
from awtrixng.models.icon_origins import IconOrigin

_SECRET = "SECRET-VALUE-7731"
_HUB = "https://icons.example.org/icons/"
_SHA = "0123456789abcdef" * 4
_BAD_TEXTS: list[Any] = [None, 1, b"a.gif", ["a.gif"], "a\ud800", _SECRET + "\ud800"]


def _config() -> Any:
    return client_config(
        "clock.invalid",
        port=None,
        username=None,
        password=None,
        timeout=10.0,
        upload_timeout=120.0,
        max_retries=3,
        allow_web_ui_routes=False,
    )


def _set(**changes: str) -> Any:
    values = {"name": "a.gif", "hub": _HUB, "slug": "a", "sha256": _SHA}
    return set_icon_origin(**{**values, **changes})


def test_rename_is_a_post_with_the_two_names_in_the_body() -> None:
    operation = rename_icon("old.gif", "new.gif")

    assert operation.method == "POST"
    assert operation.path == "/api/v1/icons/rename"
    assert operation.json_body == {"from": "old.gif", "to": "new.gif"}
    assert list(operation.json_body) == ["from", "to"]
    assert dict(operation.query) == {}
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.requires is None


def test_rename_sends_json_with_its_content_type() -> None:
    arguments = request_arguments(_config(), rename_icon("old.gif", "new.gif"))

    assert arguments["content"] == b'{"from":"old.gif","to":"new.gif"}'
    assert arguments["headers"] == {"Content-Type": "application/json"}
    assert arguments["params"] is None


def test_rename_leaves_the_form_of_a_name_to_the_clock() -> None:
    operation = rename_icon("a b.png", "../x/ä")

    assert operation.json_body == {"from": "a b.png", "to": "../x/ä"}


def test_rename_to_the_same_name_is_not_a_special_case() -> None:
    assert rename_icon("a.gif", "a.gif").json_body == {"from": "a.gif", "to": "a.gif"}


@pytest.mark.parametrize("bad", _BAD_TEXTS)
@pytest.mark.parametrize("position", [0, 1])
def test_rename_refuses_a_name_that_is_no_text(bad: Any, position: int) -> None:
    names = ["a.gif", "b.gif"]
    names[position] = bad

    with pytest.raises(ValueError, match=r".") as error:
        rename_icon(*names)

    assert _SECRET not in str(error.value)


def test_origins_are_read_with_a_get_without_body_and_query() -> None:
    operation = list_icon_origins()

    assert operation.method == "GET"
    assert operation.path == "/api/v1/icons/origins"
    assert dict(operation.query) == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.requires is None


def _answer(icons: object) -> bytes:
    return json.dumps({"icons": icons}).encode()


def test_origins_are_read_in_the_order_of_the_clock() -> None:
    entry = {"name": "b.gif", "hub": _HUB, "slug": "b", "sha256": _SHA}
    other = {"name": "a.jpg", "hub": _HUB, "slug": "a", "sha256": _SHA}

    result = read_answer(list_icon_origins(), 200, {}, _answer([entry, other]))

    assert [origin.name for origin in result] == ["b.gif", "a.jpg"]
    assert result[0] == IconOrigin(**entry)
    assert result[0].model_fields_set == {"name", "hub", "slug", "sha256"}


def test_no_origins_are_an_empty_list() -> None:
    assert read_answer(list_icon_origins(), 200, {}, _answer([])) == []


@pytest.mark.parametrize(
    "content",
    [
        b"{}",
        b"[]",
        b'{"icons":null}',
        b'{"icons":{}}',
        b'{"icons":[1]}',
        b'{"files":[]}',
        b"",
        b"nope",
    ],
)
def test_an_answer_without_a_list_of_icons_is_refused(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        read_answer(list_icon_origins(), 200, {}, content)


def test_an_unrelated_answer_does_not_show_its_content() -> None:
    with pytest.raises(InvalidResponseError) as error:
        read_answer(
            list_icon_origins(), 200, {}, _answer([{"name": _SECRET + "\x01"}])[:-3]
        )

    assert _SECRET not in str(error.value)


def test_setting_an_origin_is_a_put_with_the_four_values_in_this_order() -> None:
    operation = _set()

    assert operation.method == "PUT"
    assert operation.path == "/api/v1/icons/origins"
    assert operation.json_body == {
        "name": "a.gif",
        "hub": _HUB,
        "slug": "a",
        "sha256": _SHA,
    }
    assert list(operation.json_body) == ["name", "hub", "slug", "sha256"]
    assert dict(operation.query) == {}
    assert operation.requires is None


def test_setting_an_origin_sends_exactly_this_json() -> None:
    arguments = request_arguments(_config(), _set())

    assert arguments["content"] == (
        b'{"name":"a.gif","hub":"https://icons.example.org/icons/","slug":"a",'
        b'"sha256":"' + _SHA.encode() + b'"}'
    )
    assert arguments["headers"] == {"Content-Type": "application/json"}
    assert arguments["params"] is None


def test_setting_an_origin_keeps_what_the_clock_decides_about() -> None:
    operation = _set(name="x.png", hub="http://h", slug="UP per", sha256="ABC")

    assert operation.json_body == {
        "name": "x.png",
        "hub": "http://h",
        "slug": "UP per",
        "sha256": "ABC",
    }


def test_setting_an_origin_sends_text_as_utf8() -> None:
    content = request_arguments(_config(), _set(slug="ä\U0001f600"))["content"]

    assert content is not None
    assert json.loads(content)["slug"] == "ä\U0001f600"
    assert "\\u" not in content.decode()


@pytest.mark.parametrize("bad", _BAD_TEXTS)
@pytest.mark.parametrize("field", ["name", "hub", "slug", "sha256"])
def test_setting_an_origin_refuses_a_value_that_is_no_text(
    bad: Any, field: str
) -> None:
    with pytest.raises(ValueError, match=r".") as error:
        _set(**{field: bad})

    assert _SECRET not in str(error.value)


def _hub_for(size: int) -> str:
    """Return a hub, which the clock would refuse, that makes a body of ``size``."""
    body = _set(hub="").json_body
    return "h" * (size - len(encode_json(body)))


def test_the_limit_of_the_body_is_1024_bytes() -> None:
    assert _set().body_limit == 1024
    assert type(_set().body_limit) is int


@pytest.mark.parametrize(
    ("size", "check"),
    [(1023, SizeCheck.SEND), (1024, SizeCheck.SEND), (1025, SizeCheck.REFUSE)],
)
def test_the_limit_counts_the_encoded_json_body(size: int, check: SizeCheck) -> None:
    operation = _set(hub=_hub_for(size))
    arguments = request_arguments(_config(), operation)

    assert arguments["content"] is not None
    assert len(arguments["content"]) == size
    assert check_size(operation.body_limit, len(arguments["content"])) is check


def test_the_limit_counts_bytes_and_not_characters() -> None:
    # Characters of 3 bytes each: fewer than 1024 characters, more than 1024 bytes.
    operation = _set(hub="€" * 350)
    arguments = request_arguments(_config(), operation)

    assert arguments["content"] is not None
    assert len(arguments["content"].decode()) < 1024 < len(arguments["content"])
    assert check_size(operation.body_limit, len(arguments["content"])) is (
        SizeCheck.REFUSE
    )


def test_the_error_of_a_body_that_is_too_large_is_the_local_one() -> None:
    error = payload_too_large(_set().body_limit, 1025)

    assert isinstance(error, PayloadTooLargeError)
    assert error.status == 413
    assert "1024" in str(error)
    assert "1025" in str(error)
    assert "not sent" in str(error)


def test_deleting_an_origin_is_a_delete_with_the_name_in_the_query() -> None:
    operation = delete_icon_origin("a.gif")

    assert operation.method == "DELETE"
    assert operation.path == "/api/v1/icons/origins"
    assert dict(operation.query) == {"name": "a.gif"}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.requires is None


@pytest.mark.parametrize(
    "name",
    [
        "a.gif",
        "a b+c%41&d=e#f?g.gif",
        "a/b.gif",
        "../a.gif",
        "ä\U0001f600.gif",
        "a=b&name=c.gif",
        "",
    ],
)
def test_the_name_is_a_query_parameter_that_httpx_encodes(name: str) -> None:
    operation = delete_icon_origin(name)
    arguments = request_arguments(_config(), operation)

    request = httpx.Request("DELETE", arguments["url"], params=arguments["params"])

    assert request.url.path == "/api/v1/icons/origins"
    assert request.url.params["name"] == name
    assert list(request.url.params.keys()) == ["name"]
    assert request.url.fragment == ""
    assert arguments["content"] is None
    assert arguments["method"] == "DELETE"


@pytest.mark.parametrize("bad", _BAD_TEXTS)
def test_deleting_an_origin_refuses_a_name_that_is_no_text(bad: Any) -> None:
    with pytest.raises(ValueError, match=r".") as error:
        delete_icon_origin(bad)

    assert _SECRET not in str(error.value)


@pytest.mark.parametrize(
    "operation",
    [rename_icon("a.gif", "b.gif"), _set(), delete_icon_origin("a.gif")],
)
def test_a_missing_icon_is_not_found(operation: Any) -> None:
    body = b'{"error":{"code":"notFound","message":"icon not found"}}'

    with pytest.raises(NotFoundError):
        read_answer(operation, 404, {}, body)


@pytest.mark.parametrize(
    "operation",
    [rename_icon("a.gif", "b.gif"), _set(), delete_icon_origin("a.gif")],
)
def test_a_change_is_read_from_ok(operation: Any) -> None:
    assert read_answer(operation, 200, {}, b'{"ok":true}') is None
    with pytest.raises(InvalidResponseError):
        read_answer(operation, 200, {}, b'{"ok":false}')
