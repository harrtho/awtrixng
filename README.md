# awtrixng

A Python package for interacting with pixel clocks that run
[AWTRIX NG](https://blueforcer.github.io/awtrix-ng/), a free firmware for LED
matrix clocks that can show the time, messages, smart-home data and small custom
apps.

> **Note:** This is not an official project and it is not related to the
> AWTRIX NG project.

## Requirements

- Python 3.11 or newer

## Development

The project uses [uv](https://docs.astral.sh/uv/). Set up the environment with:

```sh
uv sync
```

These checks must pass before a change is complete:

```sh
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest
uv build
```

Some tests are skipped unless an environment variable is set:

| Marker | Runs when set |
| --- | --- |
| `integration` | `AWTRIX_LINUX_URL` |
| `hardware` | `AWTRIX_TC001_URL` or `AWTRIX_TC002_URL` |

## License

This package is released under the [MIT License](LICENSE). The license covers
this package only, not the AWTRIX NG firmware, which has its
[own license](https://github.com/Blueforcer/awtrix-ng/blob/main/LICENSE.md).
