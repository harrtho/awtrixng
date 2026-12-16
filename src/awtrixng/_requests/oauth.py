"""Requests about the sign-ins of the scripts with an OAuth provider."""

from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.oauth import OAuthList

_PATH: Final = "/api/v1/oauth"
# The routes exist only where the capability flag oauth is true, and no platform
# is named, as the flag tells whether the clock has them. By the upstream
# description they need scripting, and the flag is true only while it is on. The
# upstream pages mark the routes for the tc002 only.
_OAUTH: Final = Requirement("the script sign-ins", flags=frozenset({"oauth"}))


def list_sign_ins() -> Operation[OAuthList]:
    """Read the sign-ins of all scripts that declare an ``@oauth`` line.

    The request is a ``GET`` without a body and without a query. The answer is
    read as an ``OAuthList``, which holds the redirect address and one
    ``OAuthStatus`` for each script with such a line, and none for a script
    without one. Neither a client secret nor a token is returned. The clock must
    report the capability flag ``oauth``, and no platform is named.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=model_parser(OAuthList),
        requires=_OAUTH,
    )
