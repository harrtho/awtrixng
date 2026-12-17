"""Tests that both clients offer the same methods."""

import importlib
import inspect
import pkgutil
from collections.abc import AsyncGenerator, AsyncIterator, Callable, Generator, Iterator
from typing import Any

import pytest

from awtrixng import AsyncAwtrixClient, AwtrixClient, _resources

_PREFIX = "Async"
# Methods that the asynchronous client calls differently.
_OTHER_NAMES = {"aclose": "close"}
# The one method that is no coroutine on either client: it returns a generator, and
# the asynchronous one an asynchronous generator, which is used with ``async for``.
_GENERATORS = {"follow_logs"}
# The methods that are context managers: ``with`` on one client and ``async with`` on
# the other. Neither is a coroutine, and each returns an iterator that the decorator
# of ``contextlib`` turns into the manager.
_CONTEXT_MANAGERS = {"remote"}


def _resource_classes() -> dict[str, type]:
    """Return all resource classes by name."""
    classes: dict[str, type] = {}
    for info in pkgutil.iter_modules(_resources.__path__):
        module = importlib.import_module(f"{_resources.__name__}.{info.name}")
        for name, value in vars(module).items():
            if inspect.isclass(value) and value.__module__ == module.__name__:
                assert name.endswith("Resource"), f"{name} is not named as one"
                assert name not in classes, f"{name} is defined twice"
                classes[name] = value
    return classes


_CLASSES = _resource_classes()
_SYNC_NAMES = sorted(name for name in _CLASSES if not name.startswith(_PREFIX))


def _public_members(cls: type) -> dict[str, Any]:
    return {
        name: value
        for name, value in inspect.getmembers_static(cls)
        if not name.startswith("_")
    }


def _signature(method: Callable[..., Any]) -> inspect.Signature:
    # With the annotations evaluated, so that their spelling does not matter.
    return inspect.signature(method, eval_str=True)


def _assert_generators(
    method: Callable[..., Any], counterpart: Callable[..., Any]
) -> None:
    """Check a pair that returns a generator and an asynchronous generator."""
    name = method.__name__
    assert not inspect.iscoroutinefunction(counterpart), name
    assert not inspect.isasyncgenfunction(counterpart), name
    synchronous = _signature(method)
    asynchronous = _signature(counterpart)
    assert synchronous.return_annotation == Generator[str, None, None], name
    assert asynchronous.return_annotation == AsyncGenerator[str, None], name
    assert synchronous.replace(return_annotation=None) == asynchronous.replace(
        return_annotation=None
    ), name


def _assert_context_managers(
    method: Callable[..., Any], counterpart: Callable[..., Any]
) -> None:
    """Check a pair of methods that are a context manager and an async one."""
    name = method.__name__
    assert not inspect.iscoroutinefunction(counterpart), name
    synchronous = _signature(method)
    asynchronous = _signature(counterpart)
    assert synchronous.return_annotation.__origin__ is Iterator, name
    assert asynchronous.return_annotation.__origin__ is AsyncIterator, name
    assert synchronous.replace(return_annotation=None) == asynchronous.replace(
        return_annotation=None
    ), name


def _resource_tree(owner: object) -> dict[str, str]:
    """Return the class of every group of methods, by attribute path."""
    tree: dict[str, str] = {}
    for name, value in vars(owner).items():
        if name.startswith("_") or type(value).__name__ not in _CLASSES:
            continue
        tree[name] = type(value).__name__
        for path, class_name in _resource_tree(value).items():
            tree[f"{name}.{path}"] = class_name
    return tree


def test_every_resource_has_a_counterpart() -> None:
    asynchronous = sorted(name for name in _CLASSES if name.startswith(_PREFIX))

    assert _SYNC_NAMES
    assert asynchronous == [f"{_PREFIX}{name}" for name in _SYNC_NAMES]


@pytest.mark.parametrize("name", _SYNC_NAMES)
def test_methods_of_a_pair_are_alike(name: str) -> None:
    synchronous = _public_members(_CLASSES[name])
    asynchronous = _public_members(_CLASSES[f"{_PREFIX}{name}"])

    assert synchronous
    assert sorted(synchronous) == sorted(asynchronous)
    for method_name, method in synchronous.items():
        counterpart = asynchronous[method_name]
        assert inspect.isfunction(method), method_name
        assert inspect.isfunction(counterpart), method_name
        assert not inspect.iscoroutinefunction(method), method_name
        if method_name in _GENERATORS:
            _assert_generators(method, counterpart)
            continue
        if method_name in _CONTEXT_MANAGERS:
            _assert_context_managers(method, counterpart)
            continue
        assert inspect.iscoroutinefunction(counterpart), method_name
        assert _signature(method) == _signature(counterpart), method_name


def test_clients_have_the_same_groups() -> None:
    # No request is sent, so the connections need no closing.
    synchronous = _resource_tree(AwtrixClient("clock.invalid"))
    asynchronous = _resource_tree(AsyncAwtrixClient("clock.invalid"))

    assert synchronous
    assert asynchronous == {
        path: f"{_PREFIX}{name}" for path, name in synchronous.items()
    }
    # Every group can be reached from the clients.
    assert sorted(synchronous.values()) == _SYNC_NAMES


def test_clients_offer_the_same_methods() -> None:
    synchronous = _public_members(AwtrixClient)
    asynchronous = _public_members(AsyncAwtrixClient)

    assert synchronous
    assert sorted(_OTHER_NAMES.get(name, name) for name in asynchronous) == sorted(
        synchronous
    )
    for name, counterpart in asynchronous.items():
        method = synchronous[_OTHER_NAMES.get(name, name)]
        assert inspect.isfunction(method), name
        assert inspect.isfunction(counterpart), name
        assert not inspect.iscoroutinefunction(method), name
        assert inspect.iscoroutinefunction(counterpart), name
        assert _signature(method) == _signature(counterpart), name


def test_a_group_inside_a_group_is_found_on_both_clients() -> None:
    synchronous = _resource_tree(AwtrixClient("clock.invalid"))
    asynchronous = _resource_tree(AsyncAwtrixClient("clock.invalid"))

    assert synchronous["audio.stations"] == "AudioStationsResource"
    assert asynchronous["audio.stations"] == "AsyncAudioStationsResource"
    assert synchronous["audio.melodies"] == "AudioMelodiesResource"
    assert asynchronous["audio.melodies"] == "AsyncAudioMelodiesResource"
    assert synchronous["audio.mp3"] == "AudioMp3Resource"
    assert asynchronous["audio.mp3"] == "AsyncAudioMp3Resource"
