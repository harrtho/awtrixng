"""Finds the fields of an answer that no model knows."""

from collections.abc import Mapping

from pydantic import BaseModel


def unknown_fields(value: object) -> list[str]:
    """Return the names of the unknown fields in a model and in what it holds.

    Models are also found in lists, tuples and the values of mappings.
    """
    unknown: list[str] = []
    items: list[object] = []
    if isinstance(value, BaseModel):
        unknown = list(value.model_extra or {})
        items = [getattr(value, name) for name in type(value).model_fields]
    elif isinstance(value, Mapping):
        items = list(value.values())
    elif isinstance(value, list | tuple):
        items = list(value)
    return unknown + [name for item in items for name in unknown_fields(item)]
