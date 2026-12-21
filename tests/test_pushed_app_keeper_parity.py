"""Tests that the two keepers offer the same methods, and what the package exports."""

import inspect
from typing import Any

import pytest

import awtrixng
from awtrixng import AsyncPushedAppKeeper, PushedAppKeeper
from awtrixng import pushed_app_keeper as module

# The methods that the memory alone answers, which are plain methods on both.
_PLAIN = {"forget", "clear", "names"}


def _public(cls: type) -> dict[str, Any]:
    return {
        name: value
        for name, value in inspect.getmembers_static(cls)
        if not name.startswith("_")
    }


def _signature(method: Any) -> inspect.Signature:
    return inspect.signature(method, eval_str=True)


def test_both_keepers_have_the_same_public_names() -> None:
    assert sorted(_public(PushedAppKeeper)) == sorted(_public(AsyncPushedAppKeeper))
    assert {
        "clear",
        "delete",
        "forget",
        "names",
        "push",
        "push_many",
        "repush",
    } <= set(_public(PushedAppKeeper))


@pytest.mark.parametrize("name", sorted(_public(PushedAppKeeper)))
def test_the_methods_of_a_pair_are_alike(name: str) -> None:
    method = _public(PushedAppKeeper)[name]
    counterpart = _public(AsyncPushedAppKeeper)[name]

    assert inspect.isfunction(method)
    assert inspect.isfunction(counterpart)
    assert not inspect.iscoroutinefunction(method)
    assert inspect.iscoroutinefunction(counterpart) is (name not in _PLAIN)
    # The clients differ in the annotation of the client, which is not a method.
    assert _signature(method) == _signature(counterpart)


def test_the_constructors_take_one_client() -> None:
    assert list(_signature(PushedAppKeeper.__init__).parameters) == ["self", "client"]
    assert list(_signature(AsyncPushedAppKeeper.__init__).parameters) == [
        "self",
        "client",
    ]


@pytest.mark.parametrize(
    "name",
    ["PushedAppKeeper", "AsyncPushedAppKeeper", "RepushResult", "RepushError"],
)
def test_the_names_are_exported(name: str) -> None:
    assert name in awtrixng.__all__
    assert getattr(awtrixng, name) is getattr(module, name)
    assert name in module.__all__
    assert getattr(awtrixng, name).__module__ == "awtrixng.pushed_app_keeper"


def test_the_error_is_an_awtrix_error() -> None:
    assert issubclass(awtrixng.RepushError, awtrixng.AwtrixError)
