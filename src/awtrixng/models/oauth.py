"""The sign-ins of the scripts with an OAuth provider."""

from typing import Any

from pydantic import Field, StrictBool, StrictStr, model_validator

from awtrixng.models.base import ResponseModel, _hide_unknown_secrets


class OAuthStatus(ResponseModel):
    """The sign-in of one script, as the clock describes it.

    ``name`` is the name of the script and ``provider`` the host of the
    provider, taken from its ``@oauth`` line. ``scope`` is the scope that the
    script asks for, and ``pkce`` says that the script signs in with a code
    verifier and needs no client secret. ``client_id`` is the saved client ID,
    ``""`` while none is saved. ``client_secret_set`` says that a client secret
    is saved: the clock never returns the secret, nor a token. ``state`` is a
    plain text, so that a new value of a newer firmware does not break the
    parsing. By the upstream description it is ``"signedOut"``, ``"pending"``,
    ``"signedIn"`` or ``"error"``.

    ``error`` is the reason of the last failure and ``invalid`` tells why the
    ``@oauth`` line of the script cannot be used. By the upstream description
    each is sent only while it is set, so both are ``None`` otherwise.

    The keys ``name``, ``provider``, ``scope``, ``pkce``, ``clientId``,
    ``clientSecretSet`` and ``state`` are required and the types are strict, so
    a missing one, or one of another type, fails the whole answer. ``client_id``
    is left out of ``repr`` and ``str``, and the messages of errors show no
    value. A key that is not known and names a secret is kept in
    ``model_extra`` with a mask instead of its value.

    Seen on awtrix-linux in a plain container with these keys and states. A
    TC002 was not asked.
    """

    name: StrictStr
    provider: StrictStr
    scope: StrictStr
    pkce: StrictBool
    client_id: StrictStr = Field(repr=False)
    client_secret_set: StrictBool
    state: StrictStr
    error: StrictStr | None = None
    invalid: StrictStr | None = None

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _hide_unknown_secrets(cls, data)


class OAuthList(ResponseModel):
    """The sign-ins of all scripts that declare an ``@oauth`` line.

    ``redirect_uri`` is the address that the provider sends the browser back
    to, and that has to be entered as the redirect address of the client at the
    provider. ``apps`` lists one ``OAuthStatus`` for each script with such a
    line, and none for a script without one. A line that cannot be used is
    listed with ``invalid`` set.

    Both keys are required and the types are strict, so a missing one, or one
    of another type, fails the whole answer. The messages of errors show no
    value. A key that is not known and names a secret is kept in
    ``model_extra`` with a mask instead of its value.
    """

    redirect_uri: StrictStr
    apps: list[OAuthStatus]

    @model_validator(mode="before")
    @classmethod
    def _mask_unknown_secrets(cls, data: Any) -> Any:
        return _hide_unknown_secrets(cls, data)
