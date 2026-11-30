"""Shared pytest configuration."""

import os

import pytest

# A test with one of these markers runs only if at least one variable is set.
_REQUIRED_VARIABLES = {
    "integration": ("AWTRIX_LINUX_URL",),
    "hardware": ("AWTRIX_TC001_URL", "AWTRIX_TC002_URL"),
}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip marked tests whose environment variables are not set."""
    for marker, variables in _REQUIRED_VARIABLES.items():
        if any(os.environ.get(variable) for variable in variables):
            continue
        skip = pytest.mark.skip(reason=f"{' or '.join(variables)} is not set")
        for item in items:
            if item.get_closest_marker(marker):
                item.add_marker(skip)
