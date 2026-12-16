"""The activation answer of the clock."""

from pydantic import StrictBool

from awtrixng.models.base import ResponseModel


class Activation(ResponseModel):
    """The answer to the activation question, as the clock describes it.

    ``consent`` is ``True`` or ``False`` once the question was answered, and
    ``None`` while it was not (``null`` on the wire). ``None`` is never turned
    into ``False``: an unanswered question and a refusal are different states.

    ``consent`` is required and strict, so a missing key, or a value that is
    no boolean (``1``, ``"true"``), fails the whole answer. The messages of
    errors show no value.

    By the upstream description, ``True`` makes the clock report one code to
    the AWTRIX Hub as soon as it is online, and ``False`` makes it report
    nothing. This is the upstream description. It was not seen on a TC002.
    """

    consent: StrictBool | None
