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


def set_activation(consent: bool) -> Operation[Activation]:
    """Answer the activation question with ``True`` or ``False``.

    The request is a ``PUT`` whose body is exactly ``{"consent": consent}``, as
    JSON. The answer is read as an ``Activation`` that holds the stored answer.
    ``consent`` must be exactly ``True`` or ``False``: ``1``, ``0``, ``"true"``,
    ``None`` and a NumPy boolean raise ``ValueError`` before anything is sent,
    with a message that names the type and never the value.

    By the upstream description ``True`` makes the clock report one code to the
    AWTRIX Hub as soon as it is online, and a report that was sent cannot be
    taken back. The clock must report the capability flag ``activation``, and no
    platform is named.
    """
    if type(consent) is not bool:
        raise ValueError(f"consent must be True or False, not {type(consent).__name__}")
    return Operation(
        method="PUT",
        path=_PATH,
        json_body={"consent": consent},
        parse=model_parser(Activation),
        requires=_ACTIVATION,
    )
