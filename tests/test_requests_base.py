"""Tests for operations, request bodies and the reading of answers."""

import json
import traceback
from collections.abc import Mapping
from typing import Any, assert_type

import pytest
from pydantic import SecretStr, ValidationError

from awtrixng import (
    AwtrixError,
    BadRequestError,
    InvalidResponseError,
    NotFoundError,
    ResponseModel,
)
from awtrixng._requests.base import (
    BasicAuth,
    BodyLimit,
    FilePart,
    Operation,
    Parser,
    RawContent,
    encode_json,
    list_parser,
    model_parser,
    parse_bytes,
    parse_ok,
    parse_text,
    quote_segment,
    read_answer,
)
from awtrixng.models.base import UNSET

# Not written into a call, as a traceback shows the source line.
_SECRET_BODY = b'{"password":"hunter2"}'


class _Item(ResponseModel):
    item_name: str
    item_count: int | None = None


def _read(parser: Parser[object], content: bytes, status: int = 200) -> object:
    operation = Operation(method="GET", path="/a", parse=parser)
    return read_answer(operation, status, {}, content)


def _chain_text(error: BaseException) -> str:
    """Return all that a traceback shows about an error."""
    return "".join(traceback.format_exception(error))


def test_operation_defaults() -> None:
    operation = Operation(method="GET", path="/a", parse=parse_ok)

    assert operation.query == {}
    assert operation.json_body is UNSET
    assert operation.content is None
    assert operation.files == ()
    assert operation.headers == {}
    assert operation.auth is None
    assert operation.success == {200}
    assert operation.map_error is None
    assert operation.requires is None
    assert operation.drops_capabilities is False
    assert operation.body_limit is BodyLimit.PLATFORM
    assert operation.timeout is None
    assert operation.web_ui_header is None


@pytest.mark.parametrize(
    "name",
    ["X-Awtrix-Voice", "x-awtrix-voice", "X-AWTRIX-A.b_c", "x-awtrix-K", "X-AWTRIX-s"],
)
def test_operation_takes_an_awtrix_marker_header(name: str) -> None:
    operation = Operation(method="POST", path="/a", parse=parse_ok, web_ui_header=name)

    assert operation.web_ui_header == name


@pytest.mark.parametrize(
    "name",
    [
        "Origin",
        "origin",
        "X-Header",
        "X-Awtrix",
        "X-Awtrix-",
        "Y-Awtrix-Voice",
        " X-Awtrix-Voice",
        "X-Awtrix-Voice ",
        "X-Awtrix-Voice\n",
        "X-Awtrix-Vo:ice",
        "X-Awtrix-Vo ice",
        "X-Awtrix-Vöice",
        "x-awtrix-\u212a",
        "x-awtrix-\u017f",
        "X-Awtrix-Voice\u212a",
        "X-Awtr\u0131x-Voice",
        "",
        b"X-Awtrix-Voice",
        1,
    ],
)
def test_operation_refuses_a_marker_header_that_is_not_an_awtrix_header(
    name: Any,
) -> None:
    with pytest.raises(ValueError, match="must be a header name") as caught:
        Operation(method="POST", path="/a", parse=parse_ok, web_ui_header=name)

    assert type(caught.value) is ValueError


def test_refusal_of_a_marker_header_does_not_show_its_name() -> None:
    with pytest.raises(ValueError, match="must be a header name") as caught:
        Operation(
            method="POST", path="/a", parse=parse_ok, web_ui_header="X-Hunter2-Voice"
        )

    assert "hunter2" not in str(caught.value).lower()


def test_operation_repr_hides_what_can_hold_secrets() -> None:
    common: dict[str, Any] = {
        "method": "PUT",
        "path": "/a",
        "parse": parse_ok,
        "query": {"key": "hidden-query"},
        "headers": {"Authorization": "hidden-header"},
        "auth": BasicAuth("admin", SecretStr("hidden-password")),
    }
    operations = [
        Operation(**common, json_body={"key": "hidden-body"}),
        Operation(**common, content=RawContent(b"hidden-content", "text/plain")),
        Operation(**common, files=(FilePart("file", "a.bin", b"hidden-file"),)),
    ]

    for operation in operations:
        assert "hidden" not in repr(operation)
        assert "path='/a'" in repr(operation)


@pytest.mark.parametrize(
    "sources",
    [
        {"json_body": {}, "content": RawContent(b"", "text/plain")},
        {"json_body": None, "files": (FilePart("file", "a.bin", b"x"),)},
        {
            "content": RawContent(b"", "text/plain"),
            "files": (FilePart("file", "a.bin", b"x"),),
        },
    ],
    ids=["json+content", "json+files", "content+files"],
)
def test_operation_with_two_bodies_is_refused(sources: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="at most one of json_body"):
        Operation(method="POST", path="/a", parse=parse_ok, **sources)


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/a",
        "/a/",
        "//a",
        "/api/v1/apps/a%2Fb%3F%23%20%25",
        "/api/v1/apps/%2E%2E",
        "/a/.b/b./.../..c",
        "/a/!$&'()*+,;=:@~",
    ],
)
def test_path_is_accepted(path: str) -> None:
    assert Operation(method="GET", path=path, parse=parse_ok).path == path


@pytest.mark.parametrize(
    "path",
    [
        "",
        "a",
        "@other.invalid/a",
        ":81/a",
        ".other.invalid/a",
        "%2F",
        "http://other.invalid/a",
        "/.",
        "/..",
        "/a/.",
        "/a/..",
        "/a/./b",
        "/a/../b",
        "/a?b",
        "/a/..?b",
        "/a#b",
        "/a b",
        "/a\n",
        "/a\x00",
        "/ä",
        "/\ud800",
    ],
)
def test_path_that_could_change_the_request_is_rejected(path: str) -> None:
    with pytest.raises(ValueError, match="a path must start with /"):
        Operation(method="GET", path=path, parse=parse_ok)


@pytest.mark.parametrize(
    ("segment", "encoded"),
    [
        ("doorbell", "doorbell"),
        ("My_App-2.gif", "My_App-2.gif"),
        ("a b", "a%20b"),
        ("a/b", "a%2Fb"),
        ("a?b#c", "a%3Fb%23c"),
        ("100%", "100%25"),
        ("a&b=c;d", "a%26b%3Dc%3Bd"),
        ("ä", "%C3%A4"),
        ("..", ".."),
    ],
)
def test_path_segment_is_quoted(segment: str, encoded: str) -> None:
    assert quote_segment(segment) == encoded


@pytest.mark.parametrize(
    ("value", "encoded"),
    [
        ({"a": 1, "b": [True, None]}, b'{"a":1,"b":[true,null]}'),
        ({"text": 'ä€"\n'}, b'{"text":"\xc3\xa4\xe2\x82\xac\\"\\n"}'),
        ([], b"[]"),
        ({}, b"{}"),
        (True, b"true"),
        (False, b"false"),
        (None, b"null"),
        (1.5, b"1.5"),
        ("a", b'"a"'),
    ],
)
def test_body_is_compact_utf_8_json(value: object, encoded: bytes) -> None:
    assert encode_json(value) == encoded


def _self_containing_list() -> list[object]:
    loop: list[object] = []
    loop.append(loop)
    return loop


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        # A surrogate on its own has no UTF-8 form.
        "\ud800",
        object(),
        b"a",
        {1j},
        _self_containing_list(),
    ],
)
def test_value_without_json_form_is_rejected(value: object) -> None:
    body = {"password": "hunter2", "value": value}

    with pytest.raises(ValueError, match="cannot be written as JSON") as caught:
        encode_json(body)

    # The errors of json and of the encoding hold the body.
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert "hunter2" not in _chain_text(caught.value)


@pytest.mark.parametrize(
    "content", [b'{"ok":true}', b' {"ok": true} \n', b'{"ok":true,"applying":true}']
)
def test_success_is_read(content: bytes) -> None:
    assert _read(parse_ok, content) is None


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"ok",
        b"<html></html>",
        b"{}",
        b"[]",
        b"true",
        b"null",
        b'{"ok":false}',
        b'{"ok":1}',
        b'{"ok":"true"}',
        b'{"OK":true}',
        b"\xff",
        b"[" * 100_000,
    ],
)
def test_anything_else_is_no_success(content: bytes) -> None:
    with pytest.raises(InvalidResponseError):
        _read(parse_ok, content)


@pytest.mark.parametrize(
    ("content", "text"),
    [(b"", ""), (b"1.3.0", "1.3.0"), (b"\xc3\xa4\n", "ä\n")],
)
def test_text_is_read(content: bytes, text: str) -> None:
    assert _read(parse_text, content) == text


def test_text_that_is_not_utf_8_is_invalid() -> None:
    with pytest.raises(InvalidResponseError):
        _read(parse_text, b"\xff")


@pytest.mark.parametrize(
    "content", [b"", b"\xff\x00\xfe", b'{"ok":true}', b"\xc3\xa4", b"x" * 100_000]
)
def test_bytes_are_returned_as_they_are(content: bytes) -> None:
    operation = Operation(method="GET", path="/a", parse=parse_bytes)

    answer = read_answer(operation, 200, {}, content)

    assert_type(answer, bytes)
    assert answer == content


def test_bytes_ignore_the_headers() -> None:
    operation = Operation(method="GET", path="/a", parse=parse_bytes)

    answer = read_answer(operation, 200, {"content-type": "application/json"}, b"{")

    assert answer == b"{"


def test_model_is_read() -> None:
    parser = model_parser(_Item)
    operation = Operation(method="GET", path="/a", parse=parser)

    item = read_answer(operation, 200, {}, b'{"itemName":"a","newKey":1}')

    assert_type(item, _Item)
    assert item.item_name == "a"
    assert item.model_extra == {"newKey": 1}


def test_list_of_models_is_read() -> None:
    parser = list_parser(_Item)
    operation = Operation(method="GET", path="/a", parse=parser)

    items = read_answer(operation, 200, {}, b'[{"itemName":"a"},{"itemName":"b"}]')

    assert_type(items, list[_Item])
    assert [item.item_name for item in items] == ["a", "b"]
    assert read_answer(operation, 200, {}, b"[]") == []


@pytest.mark.parametrize(
    ("parser", "content"),
    [
        (model_parser(_Item), b""),
        (model_parser(_Item), b"<html></html>"),
        (model_parser(_Item), b"[]"),
        (model_parser(_Item), b"{}"),
        (model_parser(_Item), b'{"itemName":"hunter2","itemCount":"hunter2"}'),
        (model_parser(_Item), b'{"hunter2": '),
        (model_parser(_Item), b"[" * 100_000),
        (list_parser(_Item), b"{}"),
        (list_parser(_Item), b'[{"itemName":"a"},{"secret":"hunter2"}]'),
        (parse_ok, b'{"ok":false,"key":"hunter2"}'),
        (parse_text, b"hunter2\xff"),
    ],
)
def test_invalid_answer_does_not_show_its_content(
    parser: Parser[object], content: bytes
) -> None:
    with pytest.raises(InvalidResponseError) as caught:
        _read(parser, content)

    assert str(caught.value) == "GET /a: the answer with status 200 is not valid"
    assert not isinstance(caught.value, ValidationError)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert "hunter2" not in _chain_text(caught.value)


def test_parser_gets_the_whole_answer() -> None:
    def parse(
        status: int, headers: Mapping[str, str], content: bytes
    ) -> tuple[int, Mapping[str, str], bytes]:
        return status, headers, content

    operation = Operation(
        method="PUT", path="/a", parse=parse, success=frozenset({200, 201})
    )

    assert read_answer(operation, 201, {"name": "a"}, b"b") == (
        201,
        {"name": "a"},
        b"b",
    )


def test_status_outside_of_success_is_an_error() -> None:
    operation = Operation(
        method="GET", path="/a", parse=parse_ok, success=frozenset({202})
    )

    with pytest.raises(AwtrixError, match="HTTP 200"):
        read_answer(operation, 200, {}, b'{"ok":true}')


def test_error_answer_is_raised() -> None:
    content = json.dumps({"error": {"code": "notFound", "message": "gone"}})

    with pytest.raises(NotFoundError, match="gone") as caught:
        _read(parse_ok, content.encode(), 404)

    assert caught.value.__context__ is None


def test_error_hook_replaces_the_error() -> None:
    def hook(status: int, headers: Mapping[str, str], content: bytes) -> AwtrixError:
        return AwtrixError(f"{status} {headers['name']} {content.decode()}")

    operation = Operation(method="POST", path="/a", parse=parse_ok, map_error=hook)

    with pytest.raises(AwtrixError, match="400 a b"):
        read_answer(operation, 400, {"name": "a"}, b"b")


def _hook_without_an_error(
    status: int, headers: Mapping[str, str], content: bytes
) -> None:
    return None


def _hook_that_cannot_read(
    status: int, headers: Mapping[str, str], content: bytes
) -> AwtrixError:
    _Item.model_validate_json(content)
    return AwtrixError()


@pytest.mark.parametrize("hook", [_hook_without_an_error, _hook_that_cannot_read])
def test_error_hook_can_leave_the_error(
    hook: Parser[AwtrixError | None],
) -> None:
    operation = Operation(method="POST", path="/a", parse=parse_ok, map_error=hook)

    with pytest.raises(BadRequestError) as caught:
        read_answer(operation, 400, {}, _SECRET_BODY)

    assert caught.value.__context__ is None
    assert "hunter2" not in _chain_text(caught.value)


def test_error_hook_is_not_used_for_success() -> None:
    operation = Operation(
        method="GET", path="/a", parse=parse_ok, map_error=_hook_that_cannot_read
    )

    assert read_answer(operation, 200, {}, b'{"ok":true}') is None
