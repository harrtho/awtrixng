"""A transport that keeps the hardware tests from sending anything dangerous.

It wraps the transport of httpx and is passed to the clients, so it sits below
the library and no test can go around it. A request that it refuses raises
``RefusedRequestError`` before one byte is sent.

The rules are numbered. Rules 21 and 27 are applied first of all, in that order
and before the path is read, and the others follow in the order of their numbers:

1. The path is normalized: percent-encoding is decoded, case is ignored, the
   query is dropped, and repeated slashes, trailing slashes and dot segments
   are resolved.
2. A path outside of the API of the library, or one that names something that
   cannot be undone, is always refused, with every option.
3. Reading (GET and HEAD) is then allowed for the GET routes of
   ``tests/routes.py`` only. A name in a path, such as that of a pushed app, is
   one of the tests there, except for the settings of a built-in app (F27),
   which may be read for any name, as no change comes with it. The settings of
   the clock (F29) may be read at exactly ``/api/v1/settings``: this is the only
   path that is let past the refused word ``settings``, and only for GET and
   HEAD. Nothing else is widened.
4. Anything else needs ``writes`` and a route from ``tests/routes.py`` that is
   known to be reversible.
5. The body of a change to what is shown and played is read. It must be an
   object, with no sound and no wake-up. To show an app (F22) it must have
   exactly the keys ``name`` and ``fast``, ``fast`` a bool and ``name`` one of
   the tests, so that no built-in app and no app of the owner is shown, and these
   three have no query. Only F22 is restricted to the apps of the tests. Moving
   to the next or the previous app (F23, F24) has no body and no name: it moves
   the display to whatever app is next, which can be Time, Date or an app of the
   owner. It can be undone, as the rotation goes on.
6. To switch an app on or off (F26) the path must name an app of the tests, which
   the pattern of the route checks, and the body must be exactly ``true`` or
   ``false``. It has no query. The route that sets the order and the switched-off
   apps for all apps (F25) is always refused, as it can change the apps of the
   owner and cannot be limited to the apps of the tests. The route that changes
   the settings of a built-in app (F28) is always refused too: the settings are
   global and are not owned by an app of the tests. The route that changes the
   settings of the clock (F30) is always refused as well, with every option, for
   the same reason, and so is the route that resets them (F31), which also
   restarts the clock.
7. The routes that play a sound (F33), play a recording (F35), stop one (F34),
   replace the radio stations (F44), save a melody (F37) and delete one (F38),
   upload an MP3 file (F40), delete one (F41) and rename one (F42), and anything
   else that changes the audio, are always refused, with every option. Replacing
   the list would erase the stations of the owner, a play, also of a recording,
   makes a noise, a stop can cut off what the owner is hearing, and a save, an
   upload, a delete or a rename would change or erase a melody or an MP3 file of
   the owner. Any request under ``/api/v1/audio`` (normalized path) that is not a
   GET or a HEAD is refused by a rule of its own, even if a feature of it were
   added to ``REVERSIBLE_FEATURES`` by mistake. Reading the audio state (F32), the
   stations (F43), the melodies (F36) and the MP3 files (F39) is allowed.
8. The files of the clock follow the same pattern. Any request under
   ``/api/v1/files`` (normalized path) that is not a GET or a HEAD is refused by
   a rule of its own, with every option: an upload (F46) or a delete (F47)
   could replace or erase an icon, a melody, a palette or an MP3 file of the
   owner. A listing of the files (F45) is allowed only with no query at all, or
   with the single parameter ``dir`` set to exactly ``/ICONS``, ``/MELODIES``,
   ``/PALETTES`` or ``/MP3``. The value is compared as it is decoded once, with
   the case kept, so a folder written in another case, with a slash behind it,
   encoded twice or empty is refused, and so is any other parameter, a repeated
   one included. The clock lists any folder, which is why the folder is
   restricted here: the names of the scripts of the owner are never read.
9. The stored files that are served outside of the API (F48) are guarded before
   anything else is looked at, by the first segment of the normalized path:
   ``/ICONS``, ``/MELODIES``, ``/PALETTES``, ``/MP3``, ``/SCRIPTS``,
   ``/radio.json`` and ``/apploop.json``, in any case and encoding. Such a
   request is refused with every option, unless it is a GET or a HEAD of ONE
   flat file of ``/ICONS``, ``/MELODIES`` or ``/PALETTES``, with no query, no
   body and a raw path that is exactly ``/FOLDER/name``: the folder in capital
   letters, the name of letters, digits, dots, underscores and hyphens, with no
   ``..``, nothing encoded and no slash behind it. ``/MP3``, ``/SCRIPTS``,
   ``/radio.json`` and ``/apploop.json`` are never read, as they hold the
   stations with their addresses, the scripts and the sounds of the owner. The
   message of a refusal never holds the path, and neither does that of any other
   path outside of the API, as it can be a stored file written in an encoding.
   These routes are not in the routes that are read by the table of
   ``tests/routes.py``: no path outside of the API is.
10. The icons of the clock and their links to the icon hubs. Any request under
   ``/api/v1/icons`` (normalized path) that is not a GET is refused by a rule of
   its own, with every option, even if a feature of it were added to
   ``REVERSIBLE_FEATURES`` by mistake: renaming an icon (F49) would break the
   apps of the owner that name it, and saving (F51) or removing (F52) a link
   would replace or erase one of the owner. The links may be read (F50) at
   exactly ``/api/v1/icons/origins``, with a GET, no query and no body, and
   a raw path that is exactly that: another case, a double slash, a dot
   segment, an encoding or a slash behind it is refused. Any other path under
   ``/api/v1/icons``, a GET of ``/api/v1/icons/rename`` among them, and a HEAD,
   is refused. The message of such a refusal never holds the
   path, as it can hold the name of an icon.
11. The scripts of the clock: their source, and their installation and update.
   Any request, with any method, whose normalized path starts with
   ``/api/v1/apps/script/`` or ``/api/v1/apps/script-update/``, or is one of
   these two paths without the slash, is refused by a rule of its own, with every
   option and before the table of routes is looked at. Reading a source (F53) is
   refused as well as installing (F54) and updating a script, as the scripts and
   their source are the property of the owner and no test reads them. The sounds
   of a script lie below the same path: listing them (F60) is refused as well as
   uploading (F61) and deleting one or all of them (F62, F63). The
   message of such a refusal never holds the path, as it holds the name of a
   script.
12. The settings of a script. Any request, with any method, whose normalized path
   is ``/api/v1/apps/{one segment}/config`` is refused by a rule of its own, with
   every option and before the table of routes is looked at. Reading them (F56)
   is refused as well as changing them (F57), as the settings of a script are
   the property of the owner and saving them restarts the script. The paths of the
   settings of a built-in app have two segments below the apps and are not
   matched. The message of such a refusal never holds the path, as it holds the
   name of a script.
13. The data of a script. Any request, with any method, whose normalized path
   starts with ``/api/v1/apps/``, has at least one segment after that and ends
   in the segment ``data`` is refused by a rule of its own, with every option and
   before the table of routes is looked at. Reading the data (F58) is refused as
   well as changing it (F59), as the data of a script is the property of the
   owner, can hold secrets, and saving it restarts the script. The rule is wider
   than the path of the route, so that no path of another depth gets past it.
   The path ``/api/v1/apps/data`` has no segment before ``data`` and is no
   match. The message of such a refusal never holds the path, as it holds the
   name of a script.
14. The values that scripts share. Any request, with any method, whose
   normalized path is ``/api/v1/scripts`` or starts with ``/api/v1/scripts/`` is
   refused by a rule of its own, with every option, before the table of routes
   and the list of forbidden words are looked at. Reading them (F64) is refused,
   as they come from the scripts of the owner and can hold secrets. The message
   of such a refusal never holds the path.
15. The configuration of the system. Any request, with any method, whose
   normalized path is ``/api/v1/system`` or starts with ``/api/v1/system/`` is
   refused by a rule of its own, with every option, before the table of routes
   and the list of forbidden words are looked at. Reading it (F65) is refused as
   well as changing it, as it holds the Wi-Fi, MQTT and login data of the owner,
   and a query can ask for the passwords. Changing it (F66) is refused too, as
   a body can hold the passwords and a change of the network or the login can
   make the clock unreachable. The scan for Wi-Fi networks (F67) is refused too,
   as the names of the networks around the clock can tell where it is, and it is
   unknown whether a scan disturbs the Wi-Fi link of a real clock. No test reads
   or changes the configuration, or scans, with or without the passwords. The
   message of such a refusal never holds the path or a query, or the body.
16. Restarting, sleeping and resetting. Any request, with any method, whose
   normalized path starts with ``/api/v1/device/`` is refused by a rule of its
   own, with every option, before the table of routes and the list of forbidden
   words are looked at. The restart (F05) would interrupt what the clock shows,
   the deep sleep (F06) leaves the clock out of reach of the network, from where
   it cannot be woken, and the factory reset (F07) is described upstream as
   erasing the settings, the Wi-Fi details and all files, and cannot be undone.
   On a TC002, the sleep only restarts the program. The state of the clock (F01)
   is at ``/api/v1/device`` without a slash and is still read. Every other route
   below that path, such as any that a later firmware adds, is refused on purpose,
   whatever it does. The message of such a refusal never holds the path, a query
   or a body.
17. The log. Any request, with any method, whose normalized path starts with
   ``/api/v1/logs``, whatever follows, such as a slash, a dot, a space or a
   semicolon, is refused by a rule of its own, with every option, before the
   table of routes and the list of forbidden words are looked at. Reading it
   (F08) is refused, as a line of the log can hold the names of networks,
   addresses, the host of the MQTT broker and the output of scripts, and no test
   needs it. The message of such a refusal never holds the path or a query.
18. The script host. Any request, with any method, whose normalized path starts
   with ``/api/v1/scripthost``, whatever follows, such as a slash, a dot, a space,
   a semicolon or more letters, is refused by a rule of its own, with every
   option, before the table of routes and the list of forbidden words are looked
   at. Reading the status (F70) is refused, as it names the address of the host
   that the clock is paired with and, if asked for the secrets, the pairing key,
   and the actions below the path (F71) act for the scripts of the host: they
   play sounds, show notifications and move the rotation, and they are only
   taken with the pairing key. The message of such a refusal never holds the path
   or a query.
19. The gamepads. Any request, with any method, whose normalized path starts with
   ``/api/v1/gamepad``, whatever follows, such as a slash, a dot, a space, a
   semicolon or more letters, is refused by a rule of its own, with every option,
   before the table of routes and the list of forbidden words are looked at.
   Reading the state (F72) is refused, as it names the controllers and the
   phones with their addresses, pairing (F73) and forgetting (F74) change
   what is paired with the clock, opening a session for a phone (F75) gives out
   a token that lets anyone on the network play, and ending one (F76) stops a
   phone that plays. The message of such a refusal never holds the path, a query
   or a body.
20. The MQTT trust. Any request, with any method, whose normalized path starts
   with ``/api/v1/mqtt``, whatever follows, such as a slash, a dot, a space, a
   semicolon or more letters, is refused by a rule of its own, with every option,
   before the table of routes and the list of forbidden words are looked at.
   Reading the state (F77) is refused, as the fingerprint of a refused broker
   identifies it, and uploading (F78) and deleting (F79) the certificate of the
   authority change whom the clock trusts, which cannot be undone. The message
   of such a refusal never holds the path, a query or a body.
21. The routes that act like the web UI of the clock. Any request that has an
   ``Origin`` header, or a header whose name starts with ``x-awtrix-`` in any case,
   is refused by a rule of its own, with every option, written to be the first of
   all rules, before the path is read. Such headers are sent only by the library
   for the routes that need ``allow_web_ui_routes=True``: the voice assistant, the
   OAuth sign-in and the secrets. These routes are only for a check by hand on a
   clock, never for a test that is run by the hardware transport, and no file under
   ``tests/hardware`` passes that option. The message of such a refusal never holds
   the name or the value of a header, the path, a query or a body.
22. The voice assistant. Any request, with any method, whose normalized path starts
   with ``/api/v1/voice``, whatever follows, such as a slash, a dot, a space, a
   semicolon or more letters, is refused by a rule of its own, with every option,
   before the table of routes and the list of forbidden words are looked at.
   Reading the state (F80) is refused, as it names the address of Home Assistant,
   the devices and the apps of a home, and changing the settings (F81) and
   starting the assistant (F82) change or start an assistant that listens through
   the microphone of the clock. The message of such a refusal never holds the path,
   a query, a body or a token.
23. The speech voice. Any request, with any method, whose normalized path starts
   with ``/api/v1/speech``, whatever follows, is refused by a rule of its own, with
   every option, before the table of routes and the list of forbidden words are
   looked at. Reading the voice, uploading a voice pack and removing the uploaded
   one, which by the upstream description brings the built-in pack back, would
   read or change what the clock says aloud. The message of such a refusal never
   holds the path, a query or a body.
24. The activation answer. Any request, with any method, whose normalized path
   starts with ``/api/v1/activation``, whatever follows, is refused by a rule of its
   own, with every option, before the table of routes and the list of forbidden
   words are looked at. By the upstream description, answering yes makes the clock
   report once to a third party, which cannot be taken back, and answering no
   changes a choice that a test cannot restore. The message of such a refusal never
   holds the path, a query or a body.
25. The script sign-ins. Any request, with any method, whose normalized path starts
   with ``/api/v1/oauth``, whatever follows, such as a name, ``/start``, ``/code``,
   a slash or more letters, is refused by a rule of its own, with every option,
   after the activation and before the table of routes and the list of forbidden
   words are looked at. Reading the sign-ins (F88 and F89) names scripts, the
   hosts of providers and client IDs, and saving a client (F90), starting (F91),
   finishing (F92) and signing out (F93) change a login to a third party or send
   a code to it, which a test cannot restore. The message of such a refusal never
   holds the path, a query or a body.
26. The API keys. Any request, with any method, whose normalized path starts with
   ``/api/v1/secrets``, whatever follows, such as a name of a script, a key, a slash
   or more letters, is refused by a rule of its own, with every option, after the
   script sign-ins and before the table of routes and the list of forbidden words are
   looked at. Listing the scripts with keys (F94) and reading the keys of one (F95)
   name scripts and keys, and saving (F96) and deleting (F97) change what a script
   sends to a host as its login, which a test cannot restore. The message of such a
   refusal never holds the path, a query, a body or the name of a key.
27. The pairing key. Any request that has an ``Authorization`` header whose scheme is
   ``Bearer``, in any case of the name of the header and of the scheme, also one that
   follows another scheme in the same value after a comma, is refused by a rule of its
   own, with every option, written to be applied right after rule 21 and before the
   path is read. The pairing key of a script host, sent that way, lets a caller act
   for the scripts of the host (F71), and some clocks take it for the login on other
   routes as well. No test sends it. The message of such a refusal never holds a
   header, the value of one, the path, a query or a body.
"""

import json
import re
from collections.abc import Iterator
from typing import Final
from urllib.parse import parse_qsl, unquote

import httpx

from tests.routes import ROUTES

# The features of tests/routes.py that change the clock and can be undone. A new
# route that changes something is not allowed until it is added here or to
# REFUSED_FEATURES.
REVERSIBLE_FEATURES: Final = frozenset(
    {
        "F10",
        "F11",
        "F12",
        "F14",
        "F15",
        "F16",
        "F18",
        "F19",
        "F20",
        "F22",
        "F23",
        "F24",
        "F26",
    }
)
# Changes that are decided against: F17 dismisses the notification that is shown,
# which can be one of the owner. F25 replaces the apps that are switched off and
# the order of all apps, and so it can change the apps of the owner, and it is
# refused with every option. F28 changes global settings that cannot be limited
# to the apps of the tests, and is refused with every option as well. F30
# changes the same global settings, and is refused with every option too: no
# hardware test writes settings. F31 resets them and restarts the clock, and is
# refused with every option as well. F33 plays a sound, which makes a noise, and
# F34 stops what is playing, which can be what the owner is hearing; both are
# refused with every option. F35 plays a recording of any content type as an alert,
# which makes a noise and replaces the alert that is playing, and is refused with
# every option as well, by the rule for any change below ``/api/v1/audio``,
# whatever its body or content type. F44 replaces the whole list of radio stations,
# which would erase those of the owner, and is refused with every option too.
# F37 saves a melody, which can replace one of the owner, and F38 deletes one;
# both are refused with every option as well. F40 uploads an MP3 file, which can
# replace one of the owner, F41 deletes one and F42 renames one; all three are
# refused with every option too. F46 uploads a file into one of the asset
# folders, which can replace an icon, a melody, a palette or an MP3 file of the
# owner, and is refused with every option as well. F47 deletes one of these
# files and is refused with every option too. F49 renames an icon, which would
# break the apps of the owner that name it, F51 saves a link of an icon to its hub
# and F52 removes one, so the links of the owner could be replaced or lost; all
# three are refused with every option. F54 installs or replaces a script, which
# can overwrite one of the owner, and is refused with every option too, and so is
# F55, which replaces one of the owner if its source is the one that is given, and
# F57, which changes the settings of a script and restarts it. F53 only reads the
# source of a script, but the source is the property of the owner, so it is refused
# with every option; as it changes nothing, it is in neither of the two sets, like
# F48, and is decided on by its own rule. F56 reads the settings of a script and
# is refused in the same way, by the rule for the settings of a script. F59 changes
# the data of a script and restarts it, and is refused with every option. F58 reads
# the data of a script and F64 the values that scripts share: both are refused by
# the rules for them, and are in neither of the two sets. F61, F62 and F63 store and
# delete the sounds of a script, which belong to the owner, and are refused with
# every option; F60 lists them and is refused by the rule for the scripts, so it is
# in neither of the two sets. F65 reads the configuration of the system, which
# holds the Wi-Fi, MQTT and login data of the owner: it is refused by the rule
# for the system and is in neither of the two sets. F66 changes it, with passwords
# in the body, and is refused with every option as well, and by the same rule. F67
# scans for Wi-Fi networks: it lies below the same path, so the same rule refuses it,
# and it is in neither of the two sets. F08 reads the log, whose lines can hold the
# names of networks, addresses and the output of scripts: it is refused by the rule
# for the log, and is in neither of the two sets. F05 restarts the clock, which
# interrupts what it shows and what the owner is doing with it, and is refused with
# every option.
# F06 puts the clock into deep sleep, from which it cannot be woken over the network,
# and is refused with every option as well. F07 is described upstream as erasing the
# settings, the Wi-Fi details and all files of the clock; it cannot be undone, and is
# refused with every option too.
# F68 uploads a firmware, which the clock installs and restarts into, and which can
# leave it unreachable; it is refused with every option, whatever its method, body or
# query. Its path, /update, is no path of the API, so the rule for any other path
# refuses it, and the forbidden words firmware and update refuse a path of the API
# that names them.
# F69 restores a backup, which overwrites the settings, the system configuration with
# the Wi-Fi details and the login, and the icons, melodies, palettes, MP3 files and
# scripts of the owner, entry by entry and without a way back; it is refused with
# every option, whatever its method, body or query, by the forbidden words restore and
# backup in the path.
# F70 reads the status of the script host, with its address and, if the secrets are
# asked for, the pairing key: it is refused by the rule for the script host, with
# every option, and is in neither of the two sets. F71 acts for the scripts of that host
# with the pairing key as its only authentication: it plays sounds, shows notifications
# and moves the rotation, so it is refused with every option, whatever its method, body
# or query, by the rule for the script host, and by the rule for the pairing key.
# F72 reads the state of the gamepads, with the names and addresses of controllers and
# phones: it is refused by the rule for the gamepads, with every option, and is in
# neither of the two sets. F73 starts the search for a Bluetooth controller and F74
# forgets one, which changes what is paired with the clock: both are refused with every
# option, whatever their method, body or query, by the same rule. F75 opens a session
# for a phone, which gives out a token that lets anyone on the network play, and F76
# ends one: both are refused in the same way. The datagrams of such a session are no
# HTTP and this transport does not see them, so no hardware test may import the sender
# of them.
# F77 reads the state of the MQTT trust, with the fingerprint of a refused broker: it is
# refused by the rule for the MQTT trust, with every option, and is in neither of the
# two sets. F78 uploads the certificate of an authority that the clock trusts for its
# broker, which cannot be undone as the clock never returns it: it is refused with every
# option, whatever its method, body or query, by the same rule. F79 deletes it, which
# changes whom the clock trusts as well: it is refused in the same way.
# F80 reads the state of the voice assistant, with the address of Home Assistant, the
# device and the apps of a home: it is refused by the rule for the voice assistant, with
# every option, and is in neither of the two sets. F81 changes the settings of the
# assistant, with the address of Home Assistant and an access token, from a route that
# acts like the web UI: it is refused with every option, whatever its method, body or
# query, by the same rule. F82 starts the assistant, as if the knob were held, which can
# open the microphone and play sound: it is refused in the same way.
# F83 reads the speech voice of the clock: it is refused by the rule for the speech
# voice, with every option, and is in neither of the two sets. F84 uploads a voice pack,
# which replaces the one that was uploaded and changes what the clock says aloud, and F85
# removes it and loads the built-in one: both are refused with every option, whatever
# their method, body or query, by the same rule.
# F86 reads the activation answer of the clock: it is refused by the rule for the
# activation answer, with every option, and is in neither of the two sets. F87 answers
# the activation question: true makes the clock report once to a third party, which
# cannot be taken back, and false changes a choice that a test cannot restore. It is
# refused with every option, whatever its method, body or query, by the same rule.
# F88 lists the sign-ins of the scripts, with their names, the hosts of the providers and
# the client IDs: it is refused by the rule for the script sign-ins, with every option,
# and is in neither of the two sets. F89 reads one of them, with the host of the provider
# and the client ID, and is decided in the same way.
# F90 saves the client ID and the client secret of a script, which are the credentials
# of a login to a third party: it acts like the web UI and is refused with every option,
# whatever its method, body or query, by the same rule.
# F91 starts a sign-in and returns an address that holds the client ID and the state of
# the login: it acts like the web UI and is refused with every option, whatever its
# method, body or query, by the same rule.
# F92 hands a code and a state to the clock, which sends the code to a provider: it acts
# like the web UI and is refused with every option, whatever its method, body or query,
# by the same rule.
# F93 signs a script out, which clears the tokens that a login at the provider gave: it
# acts like the web UI and is refused with every option, whatever its method, body or
# query, by the same rule.
# F94 lists the names of the scripts that declare API keys: it is refused by the rule for
# the API keys, with every option, and is in neither of the two sets. F95 reads the keys
# of one script, with their labels, hosts and whether a value is saved, and is decided in
# the same way.
# F96 saves the values of API keys of a script, which are the logins that it sends to a
# host: it acts like the web UI and is refused with every option, whatever its method,
# body or query, by the same rule.
# F97 erases the value of an API key of a script, which a person has to type in again: it
# acts like the web UI and is refused with every option, whatever its method, body or
# query, by the same rule.
REFUSED_FEATURES: Final = frozenset(
    {
        "F05",
        "F06",
        "F07",
        "F17",
        "F25",
        "F28",
        "F30",
        "F31",
        "F33",
        "F34",
        "F35",
        "F37",
        "F38",
        "F40",
        "F41",
        "F42",
        "F44",
        "F46",
        "F47",
        "F49",
        "F51",
        "F52",
        "F54",
        "F55",
        "F57",
        "F59",
        "F61",
        "F62",
        "F63",
        "F66",
        "F68",
        "F69",
        "F71",
        "F73",
        "F74",
        "F75",
        "F76",
        "F78",
        "F79",
        "F81",
        "F82",
        "F84",
        "F85",
        "F87",
        "F90",
        "F91",
        "F92",
        "F93",
        "F96",
        "F97",
    }
)
# The features that only read, and that no request may ever reach: each is
# refused with every option by a rule of its own, and no route of them is let
# through the table of the routes that are read.
NEVER_READ_FEATURES: Final = frozenset(
    {
        "F08",
        "F56",
        "F58",
        "F60",
        "F64",
        "F65",
        "F67",
        "F70",
        "F72",
        "F77",
        "F80",
        "F83",
        "F86",
        "F88",
        "F89",
        "F94",
        "F95",
    }
)
# Apps and notifications of the tests have this prefix, and no others may be
# pushed, deleted or dismissed. The path is lower case when it is compared.
NAME_PREFIX: Final = "awtrixng-hw-"
# The routes that may be read for the name of any app, as they only read. The
# name of a change always stays limited to the prefix of the tests.
_ANY_NAME_READ_FEATURES: Final = frozenset({"F27"})
# The routes whose bodies are read: they carry what is shown and played. F22 is
# the app to show, which is checked further by _check_show.
_BODY_FEATURES: Final = frozenset({"F16", "F19", "F22"})
# The routes that take no body, so a body on them is refused: F23 and F24 move
# to the next and the previous app.
_NO_BODY_FEATURES: Final = frozenset({"F23", "F24"})
# F22 to F24 and F26 take no query, so a query on them is refused.
_NO_QUERY_FEATURES: Final = frozenset({"F22", "F23", "F24", "F26"})
# What the body that shows an app (F22) has as keys, and no others.
_SHOW_KEYS: Final = frozenset({"name", "fast"})
# A key of these in a body would make a noise or wake the clock up.
_FORBIDDEN_KEYS: Final = frozenset({"sound", "wakeup"})
_OVERRIDE_HEADERS: Final = frozenset(
    {
        "x-http-method-override",
        "x-http-method",
        "x-method-override",
        "x-original-method",
    }
)
# A body in another coding could not be read by the check of its keys.
_CODING_HEADERS: Final = frozenset({"content-encoding", "transfer-encoding"})
READ_METHODS: Final = frozenset({"GET", "HEAD"})

_KNOWN_PREFIXES: Final = ("/api/v1/",)
_KNOWN_PATHS: Final = frozenset({"/version"})
# Names of things that cannot be undone, or that concern secrets or the system.
# Any path with one of them in it is refused, as a substring, so the name of an
# app or a notification of a test must not contain one either. The only way
# past is a read of exactly _SETTINGS_READ_PATH, see check_request.
_FORBIDDEN_WORDS: Final = (
    "reboot",
    "restart",
    "reset",
    "factory",
    "firmware",
    "update",
    "upload",
    "ota",
    "restore",
    "backup",
    "system",
    "settings",
    "secret",
    "script",
    "wifi",
    "login",
    "password",
)
# The one path whose read is let past the word "settings": the settings of the
# clock (F29). Every later check still applies to it, and the path must be that
# of a GET route of tests/routes.py to be read.
_SETTINGS_READ_PATH: Final = "/api/v1/settings"
# Nothing under this path may be changed, whatever REVERSIBLE_FEATURES holds.
_AUDIO_PATH: Final = "/api/v1/audio"
# Nothing under this path may be changed either, and only the asset folders may
# be listed.
_FILES_PATH: Final = "/api/v1/files"
_ASSET_FOLDERS: Final = frozenset({"/ICONS", "/MELODIES", "/PALETTES", "/MP3"})
# Nothing under this path may be changed, and only the links may be read.
_ICONS_PATH: Final = "/api/v1/icons"
_ICONS_READ_PATH: Final = "/api/v1/icons/origins"
# The paths of the scripts, as the first segments of a normalized path after the
# apps. Nothing under them is ever sent, whatever the method.
_APPS_PATH: Final = "/api/v1/apps"
_SCRIPT_SEGMENTS: Final = frozenset({"script", "script-update"})
# The settings of a script: one segment, the name, between the apps and "config".
# The settings of a built-in app have a second segment and are not matched.
_SCRIPT_CONFIG: Final = re.compile(re.escape(_APPS_PATH) + r"/[^/]+/config")
# The data of a script: whatever lies between the apps and a last segment "data".
_SCRIPT_DATA: Final = re.compile(re.escape(_APPS_PATH) + r"/.+/data")
# The values that scripts share, and everything else under the scripts.
_SCRIPTS_PATH: Final = "/api/v1/scripts"
# The configuration of the system, and everything else under it.
_SYSTEM_PATH: Final = "/api/v1/system"
# The restart and the sleep, and everything else below the state of the clock. The
# state itself, at _DEVICE_PATH without the slash, is read.
_DEVICE_PATH: Final = "/api/v1/device"
# The log of the clock, and everything else below it.
_LOGS_PATH: Final = "/api/v1/logs"
# The script host, and everything else that starts like it.
_SCRIPT_HOST_PATH: Final = "/api/v1/scripthost"
# The gamepads, and everything else that starts like it.
_GAMEPAD_PATH: Final = "/api/v1/gamepad"
# The MQTT trust, and everything else that starts like it.
_MQTT_TLS_PATH: Final = "/api/v1/mqtt"
# The voice assistant, and everything else that starts like it.
_VOICE_PATH: Final = "/api/v1/voice"
# The speech voice, and everything else that starts like it.
_SPEECH_PATH: Final = "/api/v1/speech"
# The activation answer, and everything else that starts like it.
_ACTIVATION_PATH: Final = "/api/v1/activation"
# The script sign-ins, and everything else that starts like it.
_OAUTH_PATH: Final = "/api/v1/oauth"
# The API keys of the scripts, and everything else that starts like it.
_SECRETS_PATH: Final = "/api/v1/secrets"
_MAX_DECODINGS: Final = 5
# The first segments of the paths that are served outside of the API and that
# hold files of the owner, in the form of a normalized path (F48).
_DOWNLOAD_ROOTS: Final = frozenset(
    {"icons", "melodies", "palettes", "mp3", "scripts", "radio.json", "apploop.json"}
)
# The one form of a path of a file that may be read: a flat file in a folder
# whose files are no secret, with the folder in capital letters.
_READABLE_FILE: Final = re.compile(r"/(?:ICONS|MELODIES|PALETTES)/[A-Za-z0-9._-]+")


class RefusedRequestError(Exception):
    """A hardware test tried to send a request that is not allowed."""


def normalize_path(raw_path: bytes | str) -> str:
    """Return the path of a request in the form that the rules are applied to.

    ``raw_path`` may hold a query, which is dropped. ``ValueError`` is raised for
    a path that cannot be read safely: one that is encoded more than a few times
    over, or that holds a control character.
    """
    text = (
        raw_path.decode("ascii", "replace") if isinstance(raw_path, bytes) else raw_path
    )
    path = text.split("?", 1)[0].split("#", 1)[0]
    for _ in range(_MAX_DECODINGS):
        decoded = unquote(path)
        if decoded == path:
            break
        path = decoded
    else:
        raise ValueError("the path is encoded too often")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in path):
        raise ValueError("the path holds a control character")
    segments: list[str] = []
    for segment in path.replace("\\", "/").casefold().split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if segments:
                segments.pop()
            continue
        segments.append(segment)
    return "/" + "/".join(segments)


# What a name in braces stands for. A name is limited to the prefix of the tests.
_PLACEHOLDERS: Final = {"{id}": "[0-9]+", "{name}": f"{re.escape(NAME_PREFIX)}[^/]+"}


def _template_pattern(path: str, *, any_name: bool = False) -> re.Pattern[str]:
    """Return the pattern of a route, with any name in it if ``any_name`` is set."""
    pattern = re.escape(path.casefold())
    placeholders = {**_PLACEHOLDERS, "{name}": "[^/]+"} if any_name else _PLACEHOLDERS
    for placeholder, expression in placeholders.items():
        pattern = pattern.replace(re.escape(placeholder), expression)
    return re.compile(pattern)


# What a request may read, and what it may change, from the table of routes.
_READ_ROUTES: Final = tuple(
    _template_pattern(route.path, any_name=route.feature in _ANY_NAME_READ_FEATURES)
    for route in ROUTES
    # The stored files are guarded by _is_readable_file, not by their pattern, and
    # the settings and the data of a script and the shared values are never read.
    if route.method == "GET"
    and route.feature != "F48"
    and route.feature not in NEVER_READ_FEATURES
)
_WRITE_ROUTES: Final = tuple(
    (route.method, _template_pattern(route.path), route.feature)
    for route in ROUTES
    if route.method not in READ_METHODS and route.feature in REVERSIBLE_FEATURES
)


def _refuse(method: str, path: str, why: str) -> RefusedRequestError:
    return RefusedRequestError(f"{method} {path}: refused, {why}")


class _Object(list[tuple[str, object]]):
    """A JSON object as the list of all its pairs, so that no key is lost."""


def _refuse_constant(name: str) -> object:
    raise ValueError(f"{name} is not JSON")


def _keys(body: object) -> Iterator[str]:
    """Yield every key of the objects in a JSON value, repeated ones too."""
    pending = [body]
    while pending:
        value = pending.pop()
        if isinstance(value, _Object):
            for key, member in value:
                yield key
                pending.append(member)
        elif isinstance(value, list):
            pending.extend(value)


def _check_body(request: httpx.Request, method: str, path: str, feature: str) -> object:
    """Refuse a body that asks for a sound or for waking the clock up.

    The body must be an object, or for the push of a list of apps (F19) an array
    of objects. Anything else, such as ``null``, a number or ``NaN``, is refused.
    The body that was read is returned.
    """
    try:
        body = json.loads(
            request.content,
            object_pairs_hook=_Object,
            parse_constant=_refuse_constant,
        )
        found = {key.casefold() for key in _keys(body)}
    except (httpx.RequestNotRead, RecursionError, ValueError):
        raise _refuse(method, path, "the body is not JSON that can be read") from None
    objects = isinstance(body, _Object) or (
        feature == "F19"
        and isinstance(body, list)
        and bool(body)
        and all(isinstance(item, _Object) for item in body)
    )
    if not objects:
        raise _refuse(method, path, "the body is not an object")
    if found & _FORBIDDEN_KEYS:
        raise _refuse(method, path, "the body asks for a sound or a wake-up")
    return body


def _check_show(method: str, path: str, body: object) -> None:
    """Refuse a body that shows anything but an app of the tests.

    Showing changes what the clock displays, and the app that is shown must be
    one that a test pushed. The name is compared as it is written in the body,
    with the case ignored, and is not decoded. It must not hold a control
    character or a word that is refused in a path, as a name of the tests never
    does.
    """
    if not isinstance(body, _Object):
        raise _refuse(method, path, "the body is not an object")
    keys = [key for key, _ in body]
    if len(keys) != len(_SHOW_KEYS) or set(keys) != _SHOW_KEYS:
        raise _refuse(method, path, "the body has other keys than name and fast")
    members = dict(body)
    if not isinstance(members["fast"], bool):
        raise _refuse(method, path, "fast is not a bool")
    name = members["name"]
    if not (
        isinstance(name, str)
        and name.casefold().startswith(NAME_PREFIX)
        and len(name) > len(NAME_PREFIX)
        and not any(ord(char) < 0x20 or ord(char) == 0x7F for char in name)
        and not any(word in name.casefold() for word in _FORBIDDEN_WORDS)
    ):
        raise _refuse(method, path, "only an app of the tests may be shown")


def _check_enabled(method: str, path: str, request: httpx.Request) -> None:
    """Refuse a body that is not exactly ``true`` or ``false`` in plain ASCII.

    The route switches the app that the path names on or off. Anything else,
    such as a number, a text, ``null``, an object, an empty body or ``NaN``, is
    refused.
    """
    try:
        # Bytes are read as plain ASCII only: json.loads would detect a byte
        # order mark and UTF-16 or UTF-32 in them, which no bool needs.
        text = request.content.decode("ascii")
        body = json.loads(text, parse_constant=_refuse_constant)
    except (httpx.RequestNotRead, RecursionError, ValueError):
        raise _refuse(method, path, "the body is not JSON that can be read") from None
    if not isinstance(body, bool):
        raise _refuse(method, path, "the body is not true or false")


def _check_listed_folder(method: str, path: str, request: httpx.Request) -> None:
    """Refuse a listing of anything but one of the asset folders.

    The query must be empty, or hold the one parameter ``dir`` with the name of a
    folder exactly as it is written in ``_ASSET_FOLDERS``. Nothing else is
    passed, so no script name is read and no part of the query is guessed.
    """
    try:
        pairs = parse_qsl(
            request.url.query.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=bool(request.url.query),
            errors="strict",
        )
    except (UnicodeError, ValueError):
        raise _refuse(method, path, "the query cannot be read") from None
    if not pairs:
        return
    if len(pairs) != 1 or pairs[0][0] != "dir" or pairs[0][1] not in _ASSET_FOLDERS:
        raise _refuse(method, path, "only an asset folder may be listed")


def _has_body(request: httpx.Request) -> bool:
    # A body could hide another request from the check.
    # A length that is not 0 announces a body, whatever was read.
    if request.headers.get("content-length", "0").strip() != "0":
        return True
    try:
        return bool(request.content)
    except httpx.RequestNotRead:
        return True


def _is_download(path: str) -> bool:
    """Tell whether a normalized path is one of a stored file or its folder."""
    return path.split("/", 2)[1] in _DOWNLOAD_ROOTS


def _is_readable_file(request: httpx.Request, path: str) -> bool:
    """Tell whether a request is for one flat file that may be read.

    The raw path is compared as it was sent, so nothing in it is encoded and it
    holds no query. It must be the normalized path as well, apart from its case.
    """
    raw = request.url.raw_path.decode("ascii", "replace")
    return (
        _READABLE_FILE.fullmatch(raw) is not None
        and ".." not in raw
        and raw.casefold() == path
    )


def _check_download(request: httpx.Request, method: str, path: str) -> None:
    """Refuse everything but a read of one flat file that may be read.

    Every message leaves the path out, as it would hold the name of a file of the
    owner.
    """
    why = None
    if method not in READ_METHODS:
        why = "only a GET or a HEAD is allowed"
    elif not _is_readable_file(request, path):
        why = "only a flat file of /ICONS, /MELODIES or /PALETTES may be read"
    elif any(word in path for word in _FORBIDDEN_WORDS):
        why = "it cannot be undone"
    elif any(name.casefold() in _OVERRIDE_HEADERS for name in request.headers):
        why = "the method is overridden by a header"
    elif any(name.casefold() in _CODING_HEADERS for name in request.headers):
        why = "the body has a coding that is not read"
    elif _has_body(request):
        why = "a read has a body"
    if why is not None:
        raise RefusedRequestError(f"{method}: refused, {why}")


def _check_icons(request: httpx.Request, method: str, path: str) -> None:
    """Refuse everything under the icons but a plain read of their links.

    Only a GET of exactly the path of the links, with no query and no body, is
    let through to the later checks. Every message leaves the path out, as it
    can hold the name of an icon.
    """
    why = None
    if method != "GET":
        why = "the icons are never changed and only read with a GET"
    elif path != _ICONS_READ_PATH:
        why = "only the links of the icons may be read"
    elif b"?" in request.url.raw_path:
        why = "the links are read without a query"
    elif request.url.raw_path != _ICONS_READ_PATH.encode():
        # The path as it was sent, so no other spelling of it passes.
        why = "only the links of the icons may be read, written as they are"
    elif _has_body(request):
        why = "a read has a body"
    if why is not None:
        raise RefusedRequestError(f"{method}: refused, {why}")


def _is_script_path(path: str) -> bool:
    """Tell whether a normalized path is below the routes of the scripts."""
    prefix = _APPS_PATH + "/"
    return path.startswith(prefix) and path[len(prefix) :].split("/")[0] in (
        _SCRIPT_SEGMENTS
    )


def _is_script_config_path(path: str) -> bool:
    """Tell whether a normalized path is that of the settings of a script."""
    return _SCRIPT_CONFIG.fullmatch(path) is not None


def _is_script_data_path(path: str) -> bool:
    """Tell whether a normalized path is that of the data of a script, at any depth."""
    return _SCRIPT_DATA.fullmatch(path) is not None


def _is_scripts_path(path: str) -> bool:
    """Tell whether a normalized path is below the routes of the shared values."""
    return path == _SCRIPTS_PATH or path.startswith(_SCRIPTS_PATH + "/")


def _is_system_path(path: str) -> bool:
    """Tell whether a normalized path is that of the system or below it."""
    return path == _SYSTEM_PATH or path.startswith(_SYSTEM_PATH + "/")


def _is_below_the_device_path(path: str) -> bool:
    """Tell whether a normalized path lies below the state of the clock."""
    return path.startswith(_DEVICE_PATH + "/")


def _is_logs_path(path: str) -> bool:
    """Tell whether a normalized path is that of the log, or starts like it."""
    return path.startswith(_LOGS_PATH)


def _is_script_host_path(path: str) -> bool:
    """Tell whether a normalized path is that of the script host, or starts like it."""
    return path.startswith(_SCRIPT_HOST_PATH)


def _is_gamepad_path(path: str) -> bool:
    """Tell whether a normalized path is that of the gamepads, or starts like it."""
    return path.startswith(_GAMEPAD_PATH)


def _is_mqtt_tls_path(path: str) -> bool:
    """Tell whether a normalized path is that of the MQTT trust, or starts like it."""
    return path.startswith(_MQTT_TLS_PATH)


def _is_voice_path(path: str) -> bool:
    """Tell whether a normalized path is that of the voice assistant, or starts like it."""
    return path.startswith(_VOICE_PATH)


def _is_speech_path(path: str) -> bool:
    """Tell whether a normalized path is that of the speech voice, or starts like it."""
    return path.startswith(_SPEECH_PATH)


def _is_activation_path(path: str) -> bool:
    """Tell whether a normalized path is that of the activation, or starts like it."""
    return path.startswith(_ACTIVATION_PATH)


def _is_oauth_path(path: str) -> bool:
    """Tell whether a normalized path is that of the sign-ins, or starts like it."""
    return path.startswith(_OAUTH_PATH)


def _is_secrets_path(path: str) -> bool:
    """Tell whether a normalized path is that of the API keys, or starts like it."""
    return path.startswith(_SECRETS_PATH)


def _is_web_ui_header(name: str) -> bool:
    lower = name.casefold()
    return lower == "origin" or lower.startswith("x-awtrix-")


def _is_bearer(request: httpx.Request) -> bool:
    """Tell whether any Authorization header of the request uses the Bearer scheme."""
    # A header may hold several schemes, separated by commas.
    for value in request.headers.get_list("authorization", split_commas=True):
        parts = value.split(maxsplit=1)
        if parts and parts[0].casefold() == "bearer":
            return True
    return False


def check_request(request: httpx.Request, *, writes: bool) -> None:
    """Raise ``RefusedRequestError`` unless the request may be sent."""
    method = request.method.upper()
    # First of all, so that nothing else decides on a request of the web UI. Neither
    # a name nor a value of a header is part of the message.
    if any(_is_web_ui_header(name) for name in request.headers):
        raise RefusedRequestError(
            f"{method}: refused, the routes of the web UI are never used"
        )
    # Right after the web UI, for the same reason. The message names neither the
    # header nor the key.
    if _is_bearer(request):
        raise RefusedRequestError(
            f"{method}: refused, the pairing key of a script host is never sent"
        )
    try:
        path = normalize_path(request.url.raw_path)
    except ValueError as error:
        raise RefusedRequestError(f"{method}: refused, {error}") from None
    if _is_download(path):
        _check_download(request, method, path)
        return
    if path not in _KNOWN_PATHS and not path.startswith(_KNOWN_PREFIXES):
        # The message has no path: it can be one that is encoded to hide a name.
        raise RefusedRequestError(f"{method}: refused, not a path of the API")
    # Before the table of routes and the words, so that no message of a refusal can
    # hold the name of a script.
    if _is_script_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the scripts are never read or changed"
        )
    # The same for the settings of a script: its name is in the path.
    if _is_script_config_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the settings of the scripts are never read or changed"
        )
    # The same for the data of a script, written at any depth.
    if _is_script_data_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the data of the scripts is never read or changed"
        )
    # Before the forbidden words, whose message would be the wrong one here.
    if _is_scripts_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the values that the scripts share are never read "
            "or changed"
        )
    # Before the forbidden words, whose message would be the wrong one here. The
    # query, which can ask for the passwords, is not part of the message.
    if _is_system_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the configuration of the system is never read "
            "or changed"
        )
    # Before the forbidden words, whose message would be the wrong one here.
    if _is_below_the_device_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the clock is never rebooted, put to sleep or reset"
        )
    # Before the forbidden words, whose message would be the wrong one here. The
    # query is not part of the message.
    if _is_logs_path(path):
        raise RefusedRequestError(f"{method}: refused, the log is never read")
    # Before the table of routes and the forbidden words. The query, which can ask
    # for the pairing key, is not part of the message.
    if _is_script_host_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the script host is never read or changed"
        )
    # Before the table of routes and the forbidden words. Neither the path nor the
    # query is part of the message.
    if _is_gamepad_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the gamepads are never read or changed"
        )
    # Before the table of routes and the forbidden words. Neither the path nor the
    # query is part of the message.
    if _is_mqtt_tls_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the MQTT trust is never read or changed"
        )
    # Before the table of routes and the forbidden words. Neither the path nor the
    # query is part of the message.
    if _is_voice_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the voice assistant is never read or changed"
        )
    # Before the table of routes and the forbidden words. Neither the path nor the
    # query is part of the message.
    if _is_speech_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the speech voice is never read or changed"
        )
    # Before the table of routes and the forbidden words. Neither the path nor the
    # query is part of the message.
    if _is_activation_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the activation answer is never read or changed"
        )
    # Before the table of routes and the forbidden words. Neither the path nor the
    # query is part of the message.
    if _is_oauth_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the script sign-ins are never read or changed"
        )
    # Before the table of routes and the forbidden words, which hold the word
    # secret. Neither the path nor the query is part of the message.
    if _is_secrets_path(path):
        raise RefusedRequestError(
            f"{method}: refused, the API keys are never read or changed"
        )
    # First, so that no message under the icons can hold a path with a name.
    if path == _ICONS_PATH or path.startswith(_ICONS_PATH + "/"):
        _check_icons(request, method, path)
    # Only the exact path is let by, so /settings/reset and every other path with
    # the word, and every method that changes something, stay refused.
    exempt = method in READ_METHODS and path == _SETTINGS_READ_PATH
    if not exempt and any(word in path for word in _FORBIDDEN_WORDS):
        raise _refuse(method, path, "it cannot be undone")
    if method not in READ_METHODS and (
        path == _AUDIO_PATH or path.startswith(_AUDIO_PATH + "/")
    ):
        raise _refuse(method, path, "the audio is never changed")
    if method not in READ_METHODS and (
        path == _FILES_PATH or path.startswith(_FILES_PATH + "/")
    ):
        raise _refuse(method, path, "the files are never changed")
    if any(name.casefold() in _OVERRIDE_HEADERS for name in request.headers):
        raise _refuse(method, path, "the method is overridden by a header")
    if any(name.casefold() in _CODING_HEADERS for name in request.headers):
        raise _refuse(method, path, "the body has a coding that is not read")
    if method in READ_METHODS:
        if _has_body(request):
            raise _refuse(method, path, "a read has a body")
        if path == _FILES_PATH:
            _check_listed_folder(method, path, request)
        if not any(pattern.fullmatch(path) for pattern in _READ_ROUTES):
            raise _refuse(method, path, "not a route to use")
        return
    if not writes:
        raise _refuse(method, path, "only reading is allowed")
    for allowed, pattern, feature in _WRITE_ROUTES:
        if method == allowed and pattern.fullmatch(path):
            if feature in _NO_QUERY_FEATURES and b"?" in request.url.raw_path:
                raise _refuse(method, path, "the route takes no query")
            if feature in _BODY_FEATURES:
                body = _check_body(request, method, path, feature)
                if feature == "F22":
                    _check_show(method, path, body)
            elif feature == "F26":
                _check_enabled(method, path, request)
            elif feature in _NO_BODY_FEATURES and _has_body(request):
                raise _refuse(method, path, "this route takes no body")
            return
    raise _refuse(method, path, "not a route to use")


class SafeTransport(httpx.BaseTransport):
    """Checks every request before the wrapped transport sees it."""

    def __init__(self, inner: httpx.BaseTransport, *, writes: bool) -> None:
        self._inner = inner
        self._writes = writes

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        check_request(request, writes=self._writes)
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


class SafeAsyncTransport(httpx.AsyncBaseTransport):
    """Checks every request before the wrapped transport sees it."""

    def __init__(self, inner: httpx.AsyncBaseTransport, *, writes: bool) -> None:
        self._inner = inner
        self._writes = writes

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        check_request(request, writes=self._writes)
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


def safe_transport(*, writes: bool) -> SafeTransport:
    """Return a transport that sends over the network, within the rules."""
    return SafeTransport(httpx.HTTPTransport(), writes=writes)


def safe_async_transport(*, writes: bool) -> SafeAsyncTransport:
    """Return an asynchronous transport that sends over the network."""
    return SafeAsyncTransport(httpx.AsyncHTTPTransport(), writes=writes)
