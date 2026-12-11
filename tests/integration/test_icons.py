"""Tests of ``icons`` against awtrix-linux.

They rename icons and save, read and remove their links to an icon hub, and
never play anything: no route of the sound is used. Only what was seen on
awtrix-linux is asserted, not what a clock does.

A test on the shared program uploads icons whose names begin with ``it41`` and
saves links for them, and removes every icon of that prefix and every link of
that prefix in a ``finally`` block, so that none is left. Only the entries of
that prefix are looked at, as the program may hold links of other icons. The
test of a login starts a container of its own, as it changes the system
settings.

The tests that change the clock carry the comment ``WRITE``, as a convention of
this folder: they change the clock in ``AWTRIX_LINUX_URL`` and put it back, or
change a container of their own.
"""

import json
import re
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from awtrixng import (
    AsyncAwtrixClient,
    AuthenticationError,
    AwtrixClient,
    BadRequestError,
    ConflictError,
    IconOrigin,
    NotFoundError,
    PayloadTooLargeError,
)
from tests.clients import resolve
from tests.integration.containers import start_container
from tests.integration.guard import check_target
from tests.unknown_fields import unknown_fields

_Clock = AwtrixClient | AsyncAwtrixClient

_PREFIX = "it41"
_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00"
    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)
_HUB = "https://icons.example.org/icons/"
_SHA = "0123456789abcdef" * 4
# What a link can be saved for. An icon with another name has no link to remove.
_LINKABLE = re.compile(r"[A-Za-z0-9_-]{1,32}\.(?:gif|jpg)")
_UPLOADED = _GIF + b"\x00\x00"
# What awtrix-linux took as the body that saves a link, and refused with 413.
_LIMIT = 1024


async def _upload(clock: _Clock, name: str, data: bytes = _GIF) -> None:
    await resolve(clock.files.upload(data, "/ICONS", name))


async def _delete_file(clock: _Clock, name: str) -> None:
    await resolve(clock.files.delete(f"/ICONS/{name}"))


async def _names(clock: _Clock) -> list[str]:
    files = await resolve(clock.files.list("/ICONS"))
    return [f.name for f in files.files if f.name and f.name.startswith(_PREFIX)]


async def _mine(clock: _Clock) -> list[IconOrigin]:
    """Return the links of the tests, and no other."""
    origins = await resolve(clock.icons.origins())
    return [o for o in origins if o.name is not None and o.name.startswith(_PREFIX)]


async def _set(clock: _Clock, name: str, **changes: str) -> None:
    values = {"hub": _HUB, "slug": "it41", "sha256": _SHA, **changes}
    await resolve(clock.icons.set_origin(name, **values))


async def _rename(clock: _Clock, old: str, new: str) -> None:
    await resolve(clock.icons.rename(old, new))


async def _call(clock: _Clock, which: int, name: str, new: str) -> None:
    """Call one of the four methods of the icons, by its number."""
    if which == 0:
        await resolve(clock.icons.origins())
    elif which == 1:
        await _rename(clock, name, new)
    elif which == 2:
        await _set(clock, name)
    else:
        await resolve(clock.icons.delete_origin(name))


def _http(method: str, url: str, **options: Any) -> httpx.Response:
    """Send a request without the library."""
    return httpx.request(method, url, timeout=30, **options)


async def _remove_leftovers(clock: _Clock) -> None:
    """Remove every icon and every link of the tests, and raise failures."""
    errors: list[Exception] = []
    try:
        names = {o.name for o in await _mine(clock) if o.name} | set(
            await _names(clock)
        )
    except Exception as error:  # noqa: BLE001
        raise ExceptionGroup("icons were left on the clock", [error]) from None
    for name in sorted(names):
        for what in ("link", "file"):
            try:
                if what == "link":
                    if _LINKABLE.fullmatch(name) is None:
                        continue
                    await resolve(clock.icons.delete_origin(name))
                else:
                    await _delete_file(clock, name)
            except NotFoundError:
                pass
            except Exception as error:  # noqa: BLE001
                errors.append(error)
    if errors:
        raise ExceptionGroup("icons were left on the clock", errors)


@pytest.fixture
async def icons(clock: _Clock) -> AsyncIterator[_Clock]:
    """Return the client, and remove every icon and link of the tests.

    What an earlier run that crashed left is removed before the test as well.
    """
    await _remove_leftovers(clock)
    try:
        yield clock
    finally:
        await _remove_leftovers(clock)


@pytest.fixture(params=["sync", "async"])
async def own_clock(
    request: pytest.FixtureRequest,
) -> AsyncIterator[tuple[str, _Clock]]:
    """Return the address of a container of its own and a client with a login."""
    with start_container("awtrixng-icons-test") as container:
        url = container.wait_until_answering()
        check_target(url, allow_remote=False)
        answer = _http(
            "PUT",
            f"{url}/api/v1/system",
            json={"authEnabled": True, "authUser": "it41", "authPass": "it41-pass"},
        )
        assert answer.status_code == 200
        login: Any = {"username": "it41", "password": "it41-pass"}
        if request.param == "sync":
            with AwtrixClient(url, **login) as sync_client:
                yield url, sync_client
        else:
            async with AsyncAwtrixClient(url, **login) as async_client:
                yield url, async_client


# The round trip.


async def test_an_icon_is_linked_renamed_unlinked_and_deleted(icons: _Clock) -> None:
    # WRITE: uploads, links, renames and deletes an icon of the tests.
    old, new = f"{_PREFIX}-a.gif", f"{_PREFIX}-b.gif"
    await _upload(icons, old)
    assert await _mine(icons) == []

    await _set(icons, old, slug="it41-a")
    (origin,) = await _mine(icons)
    assert origin == IconOrigin(name=old, hub=_HUB, slug="it41-a", sha256=_SHA)
    assert origin.model_fields_set == {"name", "hub", "slug", "sha256"}
    assert unknown_fields(origin) == []

    await _rename(icons, old, new)
    assert await _names(icons) == [new]
    (moved,) = await _mine(icons)
    assert moved == IconOrigin(name=new, hub=_HUB, slug="it41-a", sha256=_SHA)

    await resolve(icons.icons.delete_origin(new))
    assert await _mine(icons) == []
    assert await _names(icons) == [new]

    await _delete_file(icons, new)
    assert await _names(icons) == []


async def test_a_link_is_replaced_as_a_whole_and_can_be_sent_again(
    icons: _Clock,
) -> None:
    # WRITE: links an icon of the tests twice.
    name = f"{_PREFIX}-r.gif"
    await _upload(icons, name)

    await _set(icons, name)
    await _set(icons, name)
    assert len(await _mine(icons)) == 1

    other = "https://other.example.net/icons/"
    await _set(icons, name, hub=other, slug="other", sha256="f" * 64)
    (origin,) = await _mine(icons)
    assert origin == IconOrigin(name=name, hub=other, slug="other", sha256="f" * 64)


async def test_a_link_that_does_not_exist_is_deleted_without_an_error(
    icons: _Clock,
) -> None:
    # WRITE: removes a link that does not exist.
    name = f"{_PREFIX}-n.gif"
    await _upload(icons, name)

    await resolve(icons.icons.delete_origin(name))
    await resolve(icons.icons.delete_origin(f"{_PREFIX}-none.gif"))
    assert await _names(icons) == [name]


# The files and the links.


async def test_deleting_the_file_removes_the_link(icons: _Clock) -> None:
    # WRITE: links, deletes and uploads an icon of the tests.
    name = f"{_PREFIX}-d.gif"
    await _upload(icons, name)
    await _set(icons, name)
    assert len(await _mine(icons)) == 1

    await _delete_file(icons, name)
    assert await _mine(icons) == []

    await _upload(icons, name)
    assert await _mine(icons) == []


async def test_uploading_over_an_icon_keeps_the_link_and_the_old_checksum(
    icons: _Clock,
) -> None:
    # WRITE: links an icon of the tests and uploads other bytes over it.
    name = f"{_PREFIX}-u.gif"
    await _upload(icons, name)
    await _set(icons, name, sha256=_SHA)

    await _upload(icons, name, _UPLOADED)

    (origin,) = await _mine(icons)
    assert origin.sha256 == _SHA
    assert origin.slug == "it41"
    files = await resolve(icons.files.list("/ICONS"))
    assert {f.name: f.size for f in files.files}[name] == len(_UPLOADED)


# What the clock refuses.


async def test_an_icon_that_does_not_exist_is_not_found(icons: _Clock) -> None:
    # WRITE: asks for changes of icons that do not exist.
    missing = f"{_PREFIX}-missing.gif"

    with pytest.raises(NotFoundError) as renamed:
        await _rename(icons, missing, f"{_PREFIX}-other.gif")
    with pytest.raises(NotFoundError) as linked:
        await _set(icons, missing)

    assert (renamed.value.status, renamed.value.code) == (404, "notFound")
    assert (linked.value.status, linked.value.code) == (404, "notFound")
    assert await _mine(icons) == []


async def test_a_name_that_is_taken_is_a_conflict(icons: _Clock) -> None:
    # WRITE: renames an icon of the tests onto another.
    first, second = f"{_PREFIX}-c1.gif", f"{_PREFIX}-c2.gif"
    await _upload(icons, first)
    await _upload(icons, second)

    with pytest.raises(ConflictError) as caught:
        await _rename(icons, first, second)

    assert (caught.value.status, caught.value.code) == (409, "nameTaken")
    assert caught.value.field == "to"
    assert sorted(await _names(icons)) == [first, second]


async def test_the_same_name_with_the_other_extension_is_a_conflict(
    icons: _Clock,
) -> None:
    # WRITE: renames an icon of the tests onto the name part of a JPEG icon.
    await _upload(icons, f"{_PREFIX}-x.gif")
    await _upload(icons, f"{_PREFIX}-e.jpg")

    with pytest.raises(ConflictError) as caught:
        await _rename(icons, f"{_PREFIX}-x.gif", f"{_PREFIX}-e.gif")

    assert (caught.value.status, caught.value.code) == (409, "nameTaken")
    assert caught.value.field == "to"
    assert sorted(await _names(icons)) == [f"{_PREFIX}-e.jpg", f"{_PREFIX}-x.gif"]


async def test_a_changed_extension_is_a_bad_request(icons: _Clock) -> None:
    # WRITE: asks to change the extension of an icon of the tests.
    name = f"{_PREFIX}-x.gif"
    await _upload(icons, name)

    with pytest.raises(BadRequestError) as caught:
        await _rename(icons, name, f"{_PREFIX}-x.jpg")

    assert (caught.value.status, caught.value.code) == (400, "invalidName")
    assert caught.value.field == "to"
    assert await _names(icons) == [name]


async def test_a_name_that_does_not_fit_is_a_bad_request(icons: _Clock) -> None:
    # WRITE: asks for changes with names that do not fit.
    name = f"{_PREFIX}-f.gif"
    await _upload(icons, name)

    with pytest.raises(BadRequestError) as renamed:
        await _rename(icons, name, f"{_PREFIX}.f.gif")
    with pytest.raises(BadRequestError) as source:
        await _rename(icons, f"{_PREFIX}-f.png", name)
    with pytest.raises(BadRequestError) as unlinked:
        await resolve(icons.icons.delete_origin(f"{_PREFIX}-f.png"))

    assert (renamed.value.code, renamed.value.field) == ("invalidName", "to")
    assert (source.value.code, source.value.field) == ("invalidName", "from")
    assert unlinked.value.code == "invalidName"
    assert await _names(icons) == [name]


@pytest.mark.parametrize(
    "changes",
    [
        {"sha256": "A" * 64},
        {"sha256": "a" * 63},
        {"sha256": "a" * 65},
        {"sha256": ""},
        {"hub": "http://icons.example.org/icons/"},
        {"hub": "https://icons.example.org/"},
        {"hub": "https://user@icons.example.org/icons/"},
        {"hub": "https://icons.example.org/icons/?a=1"},
        {"slug": "Upper"},
        {"slug": ""},
        {"slug": "a" * 33},
    ],
    ids=lambda changes: "-".join(f"{k}={str(v)[:12]}" for k, v in changes.items()),
)
async def test_a_value_that_does_not_fit_is_refused_and_nothing_is_stored(
    icons: _Clock, changes: dict[str, str]
) -> None:
    # WRITE: asks to save links with values that do not fit.
    name = f"{_PREFIX}-v.gif"
    await _upload(icons, name)

    with pytest.raises(BadRequestError) as caught:
        await _set(icons, name, **changes)

    assert (caught.value.status, caught.value.code) == (400, "invalidOrigin")
    assert await _mine(icons) == []


async def test_a_name_that_is_no_icon_name_is_refused_for_a_link(
    icons: _Clock,
) -> None:
    # WRITE: uploads an icon that has a name that no link can have.
    name = f"{_PREFIX}-p.png"
    await resolve(icons.files.upload(_GIF, "/ICONS", name))

    with pytest.raises(BadRequestError) as caught:
        await _set(icons, name)

    assert caught.value.code == "invalidOrigin"
    assert name in await _names(icons)


# What the clock stores as it was sent.


@pytest.mark.parametrize(
    "changes",
    [
        {"hub": "https://icons.example.org:8443/icons/"},
        {"hub": "https://icons.example.org/a/b/icons/"},
        {"hub": "https://ICONS.Example.ORG/icons/"},
        {"hub": "https://127.0.0.1/icons/"},
        {"slug": "a" * 32},
        {"slug": "_-_-"},
        {"sha256": "f" * 64},
    ],
    ids=lambda changes: "-".join(f"{k}={str(v)[:20]}" for k, v in changes.items()),
)
async def test_an_accepted_value_is_stored_as_it_was_sent(
    icons: _Clock, changes: dict[str, str]
) -> None:
    # WRITE: saves links with values that were accepted.
    name = f"{_PREFIX}-s.gif"
    await _upload(icons, name)

    await _set(icons, name, **changes)

    (origin,) = await _mine(icons)
    expected = {"hub": _HUB, "slug": "it41", "sha256": _SHA, **changes}
    assert (origin.hub, origin.slug, origin.sha256) == (
        expected["hub"],
        expected["slug"],
        expected["sha256"],
    )


# The size of the body.


def _body_of(size: int, name: str) -> bytes:
    """Return the JSON body of a link that has exactly ``size`` bytes.

    The body is valid: it is padded with a key that the clock ignores.
    """
    values = {"name": name, "hub": _HUB, "slug": "it41", "sha256": _SHA, "p": ""}
    pad = size - len(json.dumps(values, separators=(",", ":")))
    values["p"] = "x" * pad
    body = json.dumps(values, separators=(",", ":")).encode()
    assert len(body) == size
    return body


async def test_a_body_of_1024_bytes_is_taken_and_one_of_1025_is_refused(
    icons: _Clock, linux_url: str
) -> None:
    # WRITE: sends a body that the library does not send, with httpx.
    name = f"{_PREFIX}-l.gif"
    await _upload(icons, name)
    headers = {"Content-Type": "application/json"}
    url = f"{linux_url}/api/v1/icons/origins"

    over = _http("PUT", url, content=_body_of(_LIMIT + 1, name), headers=headers)
    assert over.status_code == 413
    assert over.json()["error"]["code"] == "payloadTooLarge"
    assert await _mine(icons) == []

    at_limit = _http("PUT", url, content=_body_of(_LIMIT, name), headers=headers)
    assert at_limit.status_code == 200
    (origin,) = await _mine(icons)
    assert origin == IconOrigin(name=name, hub=_HUB, slug="it41", sha256=_SHA)


async def test_the_library_refuses_a_body_of_1025_bytes_itself(icons: _Clock) -> None:
    # WRITE: asks for a link whose body is too large; nothing is sent.
    name = f"{_PREFIX}-l.gif"
    values = {"name": name, "hub": "", "slug": "it41", "sha256": _SHA}
    pad = _LIMIT + 1 - len(json.dumps(values, separators=(",", ":")))

    with pytest.raises(PayloadTooLargeError) as caught:
        await _set(icons, name, hub="h" * pad)

    assert (caught.value.status, caught.value.code) == (413, "payloadTooLarge")
    assert "not sent" in str(caught.value)


# A clock with a login.


async def test_a_login_is_needed_for_every_call(
    own_clock: tuple[str, _Clock],
) -> None:
    # WRITE: sets a login on a container of its own.
    url, clock = own_clock
    name = f"{_PREFIX}-login.gif"
    await _upload(clock, name)
    new = f"{_PREFIX}-login2.gif"
    anonymous: _Clock = (
        AwtrixClient(url) if isinstance(clock, AwtrixClient) else AsyncAwtrixClient(url)
    )
    try:
        for which in range(4):
            with pytest.raises(AuthenticationError) as caught:
                await _call(anonymous, which, name, new)
            assert (caught.value.status, caught.value.code) == (401, "unauthorized")
    finally:
        if isinstance(anonymous, AwtrixClient):
            anonymous.close()
        else:
            await anonymous.aclose()

    await _set(clock, name)
    assert [o.name for o in await _mine(clock)] == [name]
    await _rename(clock, name, new)
    assert [o.name for o in await _mine(clock)] == [new]
