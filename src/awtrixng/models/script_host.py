"""The status of the script host that the clock is paired with."""

from typing import Any

from pydantic import SecretStr, StrictInt, StrictStr, model_validator

from awtrixng.models.base import ResponseModel, _hide_unknown_secrets


class ScriptHostOffer(ResponseModel):
    """A script host that announced itself to the clock, as it was heard.

    ``name`` is the name that the host gave, ``address`` its address and
    ``port`` its port. All three are required, and the types are strict. By the
    upstream description the clock lists at most 4 offers, each of them heard in
    the last 90 seconds. That description was not seen: awtrix-linux answered an
    empty list in every state that was probed. An unknown key that names a
    secret is hidden the same way as in ``ScriptHostStatus``.
    """

    name: StrictStr
    address: StrictStr
    port: StrictInt

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _hide_unknown_secrets(cls, data)


class ScriptHostStatus(ResponseModel):
    """The status of the script host, as ``script_host.status`` reads it.

    EXPERIMENTAL: the route and its answer follow the upstream description,
    which may still change.

    ``mode`` is ``"off"`` while the clock has no script host and ``"remote"``
    while one is set. ``host`` is its address, empty while there is none.
    ``link`` is the state of the connection: ``"off"``, ``"resolving"``,
    ``"notFound"``, ``"down"`` or ``"up"``. The values are plain texts, so that
    a new value of a newer firmware does not break the parsing. ``offers`` lists
    the script hosts that were heard, and is empty if none was. All four are
    required, and a missing one, or one of another type, fails the whole
    answer.

    ``key`` is the pairing key. The clock sends it only if ``mode`` is
    ``"remote"``, the key is not empty and the request asked for the secrets,
    so it is ``None`` in a normal read. It is a ``SecretStr``: ``repr``,
    ``str``, ``model_dump`` and ``model_dump_json`` show a mask, never the text,
    and ``get_secret_value()`` is the deliberate way to it. A key that is not
    known and holds ``pass``, ``key``, ``secret``, ``token``, ``pwd``, ``psk``,
    ``cred``, ``auth`` or ``bearer`` in its name is kept in ``model_extra`` and
    hidden the same way, as ``SystemConfig`` does it. The other unknown keys
    stay in ``model_extra`` as they were sent.

    An error of the validation shows no value.
    """

    mode: StrictStr
    host: StrictStr
    link: StrictStr
    key: SecretStr | None = None
    offers: list[ScriptHostOffer]

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _hide_unknown_secrets(cls, data)
