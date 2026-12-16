"""Requests about the activation answer of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.activation import Activation

_PATH: Final = "/api/v1/activation"
# The route exists only where the capability flag activation is true, and no
# platform is named, as the flag tells whether the clock has it. The upstream
# pages mark the route for the tc002 only.
_ACTIVATION: Final = Requirement(
    "the activation answer", flags=frozenset({"activation"})
)


def get_activation() -> Operation[Activation]:
    """Read the answer that was given to the activation question.

    The request is a ``GET`` without a body and without a query. The answer is
    read as an ``Activation``, whose ``consent`` is ``None`` while the question
    is unanswered. The clock must report the capability flag ``activation``, and
    no platform is named.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=model_parser(Activation),
        requires=_ACTIVATION,
    )
