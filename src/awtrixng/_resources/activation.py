"""The ``activation`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.activation import get_activation, set_activation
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

    def set(self, consent: bool) -> Activation:
        """Answer the activation question.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a clock, and may still change.

        WARNING: by the upstream description a report that was sent cannot be
        taken back. With ``consent=True`` the clock sends one code to the AWTRIX
        Hub, a third party, as soon as it is online, normally right after the
        answer, and it tries again later by itself if the Hub cannot be reached.
        Nothing here asks for a confirmation: the call is the decision, and
        ``consent`` must be exactly ``True`` or ``False``.

        By the upstream description ``consent=False`` sends nothing and stops a
        report that was not sent yet, a report that was sent stays sent, and a
        factory reset deletes the answer, so that the web UI asks again. A clock
        that reports again after a factory reset still counts once. No feature
        of the clock depends on the answer.

        The answer is the stored ``Activation``. ``ValueError`` is raised before
        anything is sent for a ``consent`` that is no ``bool`` (``1``, ``0``,
        ``"true"``, ``None``), with a message that names the type and never the
        value. By the upstream description 422 is answered for a body that holds
        no boolean (``InvalidValueError``), and 507 (``InsufficientStorageError``,
        not ``NotPersistedError``) says that the answer was not saved.

        The clock must report the capability flag ``activation``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A clock that does not have the route answers 404,
        which raises ``NotFoundError``. ``AuthenticationError`` is raised for a
        wrong login. A busy clock (``serviceBusy``) is asked again with the same
        body, which is safe as the answer is set and not added.

        Seen on awtrix-linux in a plain container: the capabilities had no flag
        for the route, and a PUT to it was answered with 404 and the code
        ``notFound``. The answers of the route are the upstream description and
        were not seen. Nothing was seen on a TC002.
        """
        return self._client._send(set_activation(consent))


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

    async def set(self, consent: bool) -> Activation:
        """Answer the activation question.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a clock, and may still change.

        WARNING: by the upstream description a report that was sent cannot be
        taken back. With ``consent=True`` the clock sends one code to the AWTRIX
        Hub, a third party, as soon as it is online, normally right after the
        answer, and it tries again later by itself if the Hub cannot be reached.
        Nothing here asks for a confirmation: the call is the decision, and
        ``consent`` must be exactly ``True`` or ``False``.

        By the upstream description ``consent=False`` sends nothing and stops a
        report that was not sent yet, a report that was sent stays sent, and a
        factory reset deletes the answer, so that the web UI asks again. A clock
        that reports again after a factory reset still counts once. No feature
        of the clock depends on the answer.

        The answer is the stored ``Activation``. ``ValueError`` is raised before
        anything is sent for a ``consent`` that is no ``bool`` (``1``, ``0``,
        ``"true"``, ``None``), with a message that names the type and never the
        value. By the upstream description 422 is answered for a body that holds
        no boolean (``InvalidValueError``), and 507 (``InsufficientStorageError``,
        not ``NotPersistedError``) says that the answer was not saved.

        The clock must report the capability flag ``activation``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. A clock that does not have the route answers 404,
        which raises ``NotFoundError``. ``AuthenticationError`` is raised for a
        wrong login. A busy clock (``serviceBusy``) is asked again with the same
        body, which is safe as the answer is set and not added.

        Seen on awtrix-linux in a plain container: the capabilities had no flag
        for the route, and a PUT to it was answered with 404 and the code
        ``notFound``. The answers of the route are the upstream description and
        were not seen. Nothing was seen on a TC002.
        """
        return await self._client._send(set_activation(consent))
