"""The ``activation`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.activation import get_activation
from awtrixng.models.activation import Activation

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class ActivationResource:
    """The activation answer of the clock. Use it as ``client.activation``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def get(self) -> Activation:
        """Read the answer that was given to the activation question.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a clock, and may still change.

        The answer is an ``Activation``. ``consent`` is ``True`` or ``False``
        once the question was answered, and ``None`` while it was not, which is
        not the same as ``False``. Nothing is changed and nothing is reported.

        The clock must report the capability flag ``activation``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached. A clock
        that does not have the route answers 404, which raises
        ``NotFoundError``. ``AuthenticationError`` is raised for a wrong login,
        and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: the capabilities had no flag
        for the route, and a request to it was answered with 404 and the code
        ``notFound``. The answer is the upstream description and was not seen.
        Nothing was seen on a TC002.
        """
        return self._client._send(get_activation())


class AsyncActivationResource:
    """The activation answer of the clock. Use it as ``client.activation``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def get(self) -> Activation:
        """Read the answer that was given to the activation question.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a clock, and may still change.

        The answer is an ``Activation``. ``consent`` is ``True`` or ``False``
        once the question was answered, and ``None`` while it was not, which is
        not the same as ``False``. Nothing is changed and nothing is reported.

        The clock must report the capability flag ``activation``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached. A clock
        that does not have the route answers 404, which raises
        ``NotFoundError``. ``AuthenticationError`` is raised for a wrong login,
        and a busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: the capabilities had no flag
        for the route, and a request to it was answered with 404 and the code
        ``notFound``. The answer is the upstream description and was not seen.
        Nothing was seen on a TC002.
        """
        return await self._client._send(get_activation())
