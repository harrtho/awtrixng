"""The speech voice of the clock."""

from pydantic import Field, StrictBool, StrictInt, StrictStr

from awtrixng.models.base import ResponseModel


class SpeechVoice(ResponseModel):
    """The voice pack that the clock speaks with, as the clock describes it.

    ``name`` is the name of the pack, or ``None`` when the clock has no voice
    pack, in which case the clock gives only ``max_bytes`` by the upstream
    description. ``language`` and ``version`` come from the pack, ``version``
    is ``""`` if the pack has none. ``size_bytes`` is the size of the pack
    (``bytes`` on the wire), and ``uploaded`` tells whether the pack is one
    that was uploaded, as against the built-in one. ``max_bytes`` is the
    largest pack that the clock takes.

    ``name`` and ``max_bytes`` are required and the types are strict, so a
    missing one, or one of another type, fails the whole answer. The other
    fields are ``None`` when the key is missing or ``null``, and nothing is
    filled in for them; ``model_fields_set`` tells them apart. The messages of
    errors show no value.

    This is the upstream description. It was not seen on a TC002.
    """

    name: StrictStr | None
    max_bytes: StrictInt
    language: StrictStr | None = None
    version: StrictStr | None = None
    size_bytes: StrictInt | None = Field(default=None, alias="bytes")
    uploaded: StrictBool | None = None
