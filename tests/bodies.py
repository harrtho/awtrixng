"""Request bodies of an exact size, for the tests of the size checks."""

from awtrixng._requests.base import encode_json


def text_size(text: str) -> int:
    """Return how many bytes a text takes inside a JSON string."""
    return len(encode_json(text)) - 2


def json_body(size: int, filler: str = "a") -> dict[str, str]:
    """Return an object whose compact JSON has exactly ``size`` bytes.

    The text of the object is made of ``filler``, and of ``a`` for what remains.
    """
    free = size - len(encode_json({"t": ""}))
    count, rest = divmod(free, text_size(filler))
    body = {"t": filler * count + "a" * rest}
    assert len(encode_json(body)) == size
    return body
