# Manual checks on a TC001 and a TC002

This page is a checklist for the owner of a TC001 and a TC002 who wants to run
the read-only steps of the system configuration, the Wi-Fi scan, the log, the
status of the script host, the MQTT trust, the voice assistant and the discovery
by hand, one reboot, the read and the restores of a library backup (on a TC001
or a TC002), the refusal of the script sign-ins on a TC001 that is paired with a
script host, the actions of the script host on a TC001 that is paired with one,
the restart through a pushed app keeper on a TC002 and, on a TC002,
the steps of the gamepad, of the speech voice, of the activation, of the script
sign-in, of the API keys and of the audio clip that change the clock or make a
noise. It is not run by any test, agent or CI job.
*Upstream* is the documentation of the firmware.

Nothing on this page was seen on a TC001 or a TC002. What each step is expected
to show is given only by the upstream description, which the
[README](../README.md) quotes, and the results are for the owner to write down
in [platforms.md](platforms.md).

## Rules

- No agent and no CI job runs any step of this page. A person runs each one, with
  the clock in sight.
- The hardware transport of the hardware tests refuses the system configuration,
  the Wi-Fi scan, the log, the script host, the gamepads, the MQTT trust, the
  voice assistant, the speech voice, the activation, the sign-in of scripts, the
  API keys of scripts, the audio clip and the device routes with every option,
  and that is intended. These steps are run by hand with an ordinary
  `AwtrixClient` in a session of Python, outside `tests/hardware` and outside its
  guard, one clock at a time.
- Never run a factory reset, a firmware upload, a restore or a change of the system
  configuration from automation. This page contains none of them, apart from
  the restores of a library backup in the steps 51 to 53, which are run by
  hand. The steps of the gamepad change the pairing of the clock, those of the
  sign-in and of the API keys change what a script holds, and all are run by
  hand only. The upload and the deletion of the CA of the MQTT broker
  (`mqtt_tls.set_ca` and `mqtt_tls.delete_ca`) are not run on a clock that is in
  use, and none is part of this page.
- The output of the system configuration, the scan, the log and the status of the
  script host is private. It can hold the names of networks, addresses, logins, the
  host of the MQTT broker, the address of the script host and the output of
  scripts. It is not pasted into an issue, a pull request, a chat or
  a file of the repository, and only what is not private is written into
  `docs/platforms.md`, such as which keys were present and the number of lines.
- The address of a clock is kept out of every note.
- `pytest --hardware` is not run as part of this page. The steps are made in a
  session of Python, and what the session prints stays private like the rest.
- A reboot interrupts what the clock is running, such as its apps, until it is
  back.
- The steps of the sign-in, of the API keys and of the voice assistant, apart
  from the read of its state, need an ordinary client made with
  `allow_web_ui_routes=True`. The microphone and the token of the voice assistant
  are not used by any step.

## Steps by kind

The kinds follow from the text of each step. A step can be of more than one
kind. No step has been run.

- Read only: 1 to 9, 13 to 15, 19, 20, 24, 26, 30, 33, 36, 43, 44, 49, 50, 54
  and 57. Step 8 is refused by the library for a `tc002`, and step 57 is refused
  before the request.
- Change the clock or what it holds: 10 and 11 (the pairing), 12 (a restart), 16
  and 18 (the voice pack), 21 (a privacy choice), 25, 27 to 29, 31, 32 and 34
  to 41 (the scripts, the sign-ins and the API keys, where step 37 lets a script
  call a real service), 45 to 48 (the sessions of the virtual gamepad), 51 to
  53 (the restores of a library backup), 55 (a restart, and the pushed apps
  that follow it) and 56 (the rotation and the hold of the display, by the
  actions of the script host).
- Make a noise: 17, 18 and 42. A person is next to the clock for these. The
  `sound` and `notify` acts of step 56 are optional, and only a harmless sound
  is used.
- Never run: 22 and 23.
- For a TC002 only: 9 to 11, 13 to 48, 55 and 57. The steps 1 to 7 and 12 are
  for both clocks, and the steps 8, 54 and 56 for a TC001. The steps 49 to 53
  are for a TC001 or a TC002. Step 57 is optional.

## Read-only steps

Each step is run once per clock, first on the TC001 and then on the TC002.

1. `device.version()`. It confirms that the address is the clock and that the
   library reaches it.
2. `system.get()` without secrets. By the upstream description the clock sends
   the keys that it has, and the keys of the panel and the pins belong to hardware
   clocks. Note which keys were present and which were `None`, and nothing of
   their values.
3. `system.wifi_scan()`. By the upstream description the clock answers that it is
   scanning until it has the list, and the call repeats the request. Note the
   number of networks and whether the call ended before its `timeout`, and no name.
4. `device.logs()`, then `device.logs(after=page.next)`. By the upstream description
   the log is a ring buffer of 34 times 81 bytes, numbered from the start of the
   program. Note the numbers `first` and `next` and the number of lines, and no
   line.
5. `device.follow_logs(history=False)` for a few lines, stopped with `close()`.
   Note whether a line arrived, and no line.

## Discovery

Both requests reach every host of the network, so they are run on a network that
holds only the clocks of the owner.

6. `awtrixng.discovery.discover()`. By the upstream description a clock that is
   connected to a network answers with its hostname, and with `:port` if its web
   port is not 80. Note how many clocks answered, and confirm each with
   `device.version()`.
7. `awtrixng.discovery.discover_mdns()` with the extra `awtrixng[mdns]`. By the
   upstream description the ESP32 builds and the TC002 advertise `_awtrixng._tcp`,
   and the TC002 answers only queries from its own subnet. Note how many clocks
   were found and which fields were present, and confirm each with
   `device.version()`.

## Script host

This step needs a clock that is paired with a real script host, which the
firmware calls remote mode. It is not part of the hardware tests: the hardware
transport refuses every request to a path that starts with `/api/v1/scripthost`, so
this step is a check by hand with an ordinary `AwtrixClient`, outside
`tests/hardware`. It only reads. A `tc002` is refused by the library with
`UnsupportedFeatureError`, as the status of the script host is for the platforms
`esp32`, `esp32s3` and `linux`.

8. `script_host.status()`. By the upstream description the status holds `mode`,
   `host`, `link` and `offers`. Note the `mode` (`"remote"` expected with a script
   host), whether the `link` was `"up"`, and the number of entries of `offers` with
   the fields that they had. The `host`, the names and the addresses are private and
   are not written down. The key is not read by this step.

## Gamepad

**These steps change the clock.** They are run by hand on a TC002, never by an
agent, a test or a CI job, and never with `pytest --hardware`. The hardware
transport refuses every request to a path that starts with `/api/v1/gamepad`, with
every option, so the steps use an ordinary `AwtrixClient` in a session of Python,
outside `tests/hardware`. Step 10 starts a search for a Bluetooth controller and
step 11 forgets one. A controller that is paired with the clock can be lost by
step 11, so it is run only for the slot that step 10 returned, and only if that slot
was empty before.

What is expected comes from the upstream description only. On `awtrix-linux` the
route of the state was seen, with two unpaired slots and without Bluetooth, and the
routes to pair and forget were answered with 404. Nothing was seen on a TC002 or with
a real controller. The steps need a TC002 whose `device.capabilities()` reports
`gamepad` and `ble`, a Bluetooth controller in pairing mode and a free slot. The
names and addresses of controllers identify devices of people, so they are not
written down.

9. `gamepad.state()` with a controller that was paired earlier, if there is one.
   By the upstream description `devices` holds two entries, `id` 1 and 2, and the
   state of the slot of the controller is `"ready"`, with its name, its address and
   its player. Note the states of the two slots and whether `remotes` was empty,
   and nothing of the names or addresses. Without a paired controller the states are
   expected to be `"unpaired"`, as on `awtrix-linux`.
10. `gamepad.pair()` while a slot is free, with the controller in pairing mode. By the
    upstream description the call answers with the number of the slot and the clock
    searches for one minute. Note the slot, then call `gamepad.state()` a few times
    and note the state of that slot as it changes, for example from `"pairing"` to
    `"waiting"`, `"connecting"` and `"ready"`, and after how many seconds. If both
    slots are taken, `ConflictError` with the code `gamepadsFull` is expected, and
    `UnavailableError` if Bluetooth is not running. Note which of them was raised.
11. `gamepad.forget(slot)` with the slot of step 10. By the upstream description the
    call answers with success and the slot is `"unpaired"` again in
    `gamepad.state()`, with an empty name and address. Note whether it was.
    `gamepad.forget(slot)` for the other slot is not run, as a controller of someone
    may be in it.

## By hand only

12. `device.reboot()`, followed by `device.wait_until_online()` on a new call. By
   the upstream description the clock restarts, and it is expected to be away for
   seconds. Note whether the clock came back, after how long and at the same
   address.

A `device.sleep()` is not part of this page: a clock that sleeps cannot be reached
over the network by the upstream description, and the sleep cannot be cancelled.

## MQTT trust

The read of the state is the only step. The hardware transport refuses every request
to a path that starts with `/api/v1/mqtt`, with every option, so the step uses an
ordinary `AwtrixClient` in a session of Python, outside `tests/hardware`. What is
expected comes from the upstream description only: the routes are marked for the
TC002, and nothing was seen on a TC002. The step needs a TC002 whose
`device.capabilities()` reports `mqttTls`.

13. `mqtt_tls.state()`. By the upstream description `ca` is `"public"` without an
    upload, `"uploaded"` after one and `"unusable"` if the stored CA cannot be read,
    and `pending` is `None` or the fingerprint of a broker that the clock refused.
    Note the value of `ca` and whether `pending` was `None`, and nothing of a
    fingerprint, as it identifies the broker.

`mqtt_tls.set_ca()` and `mqtt_tls.delete_ca()` are never run on a clock that is in
use. An upload replaces what the clock trusts for its MQTT broker, a wrong authority
stops the MQTT connection until another one is uploaded or the CA is deleted, and the
clock never returns what was uploaded, so the earlier state cannot be read back. No
manual hardware test of either has been run, and no step on this page uploads or
deletes a CA.

## Speech voice

**These steps make a noise and change the voice of the clock.** They are run by hand
on a TC002 that has a speaker, never by an agent, a test or a CI job, and never with
`pytest --hardware`. The hardware transport refuses every request to a path that
starts with `/api/v1/speech`, with every option, so the steps use an ordinary
`AwtrixClient` in a session of Python, outside `tests/hardware`. By the upstream
description the route exists on a clock with a speaker only, and an uploaded pack
replaces an uploaded one that is already there, so the steps are run on a clock
that holds no pack of a person, or with a copy of the pack that is kept elsewhere.

What is expected comes from the upstream description only. A plain `awtrix-linux`
container answered 404 to the route, and a container with the board `tc002` did not
start there, so nothing of the answers was seen, and nothing was seen on a TC002.

14. The platform check. Note `device.capabilities().platform.id` of the TC002. The
    library sends the speech calls to the platform `tc002` and to a platform that it
    does not know, and raises `UnsupportedFeatureError` for `esp32`, `esp32s3` and
    `linux`. If the id differs from `tc002`, the check of the library is wrong for
    that clock and the steps below are not run.
15. `speech.voice()`. By the upstream description the answer holds `name`,
    `language`, `version`, `size_bytes`, `uploaded` and `max_bytes` (2000000), or
    only `max_bytes` with a `name` of `None` if there is no pack. Note whether
    `uploaded` was `False` (the built-in pack), the language, the version and the
    size. `NotFoundError` is expected on a clock without a speaker. Note which was
    raised.
16. `speech.upload_voice()` with a pack that is known to be good, such as the
    built-in pack of the firmware, kept as a file. By the upstream description the
    answer describes the new pack with `uploaded` as `True`, and the clock speaks
    with it from the next speech on. Note the answer, then read `speech.voice()`
    again and note whether it agrees. A pack of more than 2000000 bytes, an empty
    file and a file that is no pack are not uploaded by this step.
17. Make the clock speak a short text, for example with a script or an app that
    does so, and note whether the voice that spoke was the uploaded one. This
    makes a noise, and it is done with the clock in sight.
18. `speech.delete_voice()`. By the upstream description the clock removes the
    uploaded pack and loads the built-in one, and the answer shows `uploaded` as
    `False`. Note the answer, make the clock speak again and note whether the
    built-in voice came back. Calling `delete_voice()` a second time is expected to
    answer 200 again; note whether it did.

## Activation

**Step 22 would report the clock to a third party, which cannot be taken back, and
it is not part of the check.** These steps are run by hand on a TC002, never by an
agent, a test or a CI job, and never with `pytest --hardware`. The hardware
transport refuses every request to a path that starts with `/api/v1/activation`,
with every option, so the steps use an ordinary `AwtrixClient` in a session of
Python, outside `tests/hardware`. By the upstream description the routes exist
only while the capabilities say `"activation": true`.

What is expected comes from the upstream description only. A plain `awtrix-linux`
container reported no flag and answered 404 to the route, so nothing of the answers
was seen, and nothing was seen on a TC002.

19. The flag check. Note whether `device.capabilities()` reports `activation` as
    `True`. If it does not, the library raises `UnsupportedFeatureError` for the
    steps below, and they are not run.
20. `activation.get()`. By the upstream description the answer is `True` or `False`
    once the question was answered, and `None` while it was not. Note the answer and
    compare it with the question **Help AWTRIX** in the web UI, which is shown under
    System. Nothing is changed by this step.
21. `activation.set(False)`, then `activation.get()` again. By the upstream
    description nothing is reported and the answer is `False` afterwards. Note
    whether both answers agree, and whether the web UI shows the same. Optionally
    restart the clock and read the answer again, and note whether it is kept. This
    changes a privacy choice of the clock, so the earlier answer is noted first. An
    earlier `None` cannot be set again by this library, as `set` takes `True` or
    `False` only.
22. `activation.set(True)` is not run unless the person who runs these steps decides
    that the clock may be counted. By the upstream description the clock then sends
    one code to the AWTRIX Hub, a third party, as soon as it is online, and a report
    that was sent cannot be taken back; `set(False)` afterwards does not take it
    back. Nothing on this page needs it.
23. A factory reset is not run for this check. By the upstream description it
    deletes the answer, so that the web UI asks again, and a clock that reports
    again after a reset still counts once. This is the upstream text only.

## Script sign-in

**These steps are run by hand on a TC002, never by an agent, a test or a CI job,
and never with `pytest --hardware`.** They need an account at a real provider of
the person who runs them, which is the only reason that they are not part of an
automatic check. The hardware transport refuses every request to a path that
starts with `/api/v1/oauth`, with every option, and every request that has an
`Origin` header or a header that starts with `x-awtrix-`. The steps therefore use
an ordinary `AwtrixClient` made with `allow_web_ui_routes=True` in a session of
Python, outside `tests/hardware`. The address that `start` returns, and the code
and the state of the provider, are secrets of the sign-in: they are not written
into notes, tickets or logs, and the client ID and the client secret are not
either. By the upstream description a started sign-in lasts 10 minutes.

What is expected comes from the upstream description, except where the page
[platforms.md](platforms.md) names `awtrix-linux`. A plain `awtrix-linux`
container could not save a client (422 `storage failed`), and nothing was seen on
a TC002.

24. The flag check. Note whether `device.capabilities()` reports `oauth` as `True`.
    By the upstream description it is true only while scripting is on. If it is
    not, the library raises `UnsupportedFeatureError` for the steps below, and
    they are not run.
25. Install a script with an `@oauth` line for the provider that is used, with
    `scripts.install`, and note the answer. A script without such a line is
    answered with 404, and one with a line that cannot be used is listed with
    `invalid` set.
26. `oauth.list()` and `oauth.get(name)`. Note the redirect address, enter it as
    the redirect address of the client at the provider, and note whether the
    script is listed with the right provider and scope, with the state
    `signedOut`, an empty client ID and no secret. Nothing is changed by this step.
27. `oauth.set_client(name, client_id=..., client_secret=...)`, with the client
    secret left out for a script with `pkce`. Then `oauth.get(name)` again, and
    note whether the client ID and the flag `client_secret_set` are as saved and
    whether the secret is not part of the answer. Note whether they are still
    there after a restart of the clock.
28. `oauth.start(name)`, and open the address that it returns in a browser by hand.
    Note whether the page of the provider shows the right client and scope. A
    second `start` is expected to replace the first address, so only the newest
    one is used.
29. After the person has agreed at the provider, note the address that the browser
    was sent to. `oauth.finish(name, code=..., state=...)` is called by hand with
    the `code` and the `state` that the address holds, within the 10 minutes. Note
    that the call returns at once, without a result. A wrong state is expected to
    be answered with 422 and `sign-in expired or unknown`, and the sign-in then
    has to be started again.
30. `oauth.get(name)` again until the state is no longer `pending`. Note whether it
    became `signedIn`, or `error` with the reason, and whether the script can use
    the tokens as its line says.
31. `oauth.sign_out(name)`, then `oauth.get(name)`. By the upstream description the
    state is `signedOut`, and the client ID and the flag of the saved secret are
    kept. Note whether that is so, and that a second `sign_out` is answered as well.
32. Remove the script and the client again if they are no longer needed: the client
    secret is removed with `oauth.set_client(name, clear_secret=True)`. Revoke the
    access at the provider if the account is used for anything else.

## API keys

**These steps are run by hand on a TC002, never by an agent, a test or a CI job,
and never with `pytest --hardware`.** They need an account and an API key at a
real service of the person who runs them, which is the only reason that they are
not part of an automatic check. The hardware transport refuses every request to
a path that starts with `/api/v1/secrets`, with every option, and every request
that has an `Origin` header or a header that starts with `x-awtrix-`. The steps
therefore use an ordinary `AwtrixClient` made with `allow_web_ui_routes=True` in
a session of Python, outside `tests/hardware`.

**The value of the key is typed in by the person who owns it, at a prompt such
as `getpass.getpass()`.** It is never pasted into notes, tickets, a chat or a
file, never entered by an agent, and never printed or logged. The clock never
returns a value, so no step reads one back.

What is expected comes from the upstream description, except where the page
[platforms.md](platforms.md) names `awtrix-linux`. A plain `awtrix-linux`
container could not save a value (422 `storage failed`), and nothing was seen on
a TC002.

33. The flag check. Note whether `device.capabilities()` reports `secret` as
    `True`. By the upstream description it is true only while scripting is on. If
    it is not, the library raises `UnsupportedFeatureError` for the steps below,
    and they are not run.
34. Install a script with an `@secret` line whose `hosts` names the host of the
    real service, with `scripts.install`, and note the answer. Then
    `secrets.list()` and `secrets.get(name)`. Note whether the script is listed,
    and whether the key is shown with its label, its help text and its hosts, and
    with `is_set` false. A script without such a line is answered with 404, and
    one whose line cannot be used is answered with `invalid` and no keys.
35. `secrets.set(name, {"key": value})`, with the value typed in by a person.
    Note the answer, which has no content, and that nothing was shown or logged.
36. `secrets.get(name)` again. Note whether `is_set` is true and whether no part
    of the answer holds the value.
37. Let the script call the real service. Note whether the call is accepted with
    the key. By the upstream description a script is given a key only for
    requests to the hosts of its line, so note also that a request of the script
    to another host is sent without it.
38. Install the script again with a different `hosts=`. By the upstream
    description the key is erased, which was seen on `awtrix-linux`. Note whether
    `secrets.get(name)` shows `is_set` as false, and type the value in again for
    the next steps. A new label or help text is expected to keep the key.
39. `secrets.set(name, {"key": ""})`, then `secrets.get(name)`. Note whether
    `is_set` is false. Type the value in again, and call
    `secrets.delete(name, "key")` twice. Note that both calls are answered, that
    `is_set` is false afterwards, and that a key that the script does not declare
    is answered with 422.
40. Type the value in once more, restart the clock, and call `secrets.get(name)`.
    Note whether `is_set` is still true. This was seen on `awtrix-linux` with a
    writable data folder, and not on a TC002.
41. Remove the script and erase the key with `secrets.delete`. Revoke the key at
    the service if it was made for these steps only.

## Audio clip

**This step makes a noise.** It is run by hand on a TC002, with a person next to
the clock, and that person decides when it is run. It is never run by an agent, a
test or a CI job, and never with `pytest --hardware`. The hardware transport
refuses every request to the path `/api/v1/audio/clip`, with every option, so the
step uses an ordinary `AwtrixClient` in a session of Python, outside
`tests/hardware`.

What is expected comes from the upstream description only. `awtrix-linux` has no
audio and answered 503 for every clip that it read, and nothing was seen on a
TC002.

42. `audio.play_clip(source)` with a short, quiet WAV recording, after a check
    that `device.capabilities()` reports `audio.clip` as `True`. Without the
    flag the library raises `UnsupportedFeatureError` and the step is not run.
    By the upstream description the clip plays like an alert, at the volume of
    the clock times the alert volume. Note whether the call returned, which is
    the answer 200, or raised `UnavailableError`, which is the answer 503, whether
    a sound was heard, and whether the volume was as quiet as the recording.

## Voice assistant

The state is the only step. `voice.update` and `voice.start` are not run: they
change the settings of the assistant and take a token, or can open the
microphone and play a sound. The hardware transport refuses every request to a
path that starts with `/api/v1/voice`, with every option, so the step uses an
ordinary `AwtrixClient` in a session of Python, outside `tests/hardware`.

What is expected comes from the upstream description only. A plain `awtrix-linux`
container reported no flag and answered 404 to the route, so nothing of the
answers was seen, and nothing was seen on a TC002.

43. `voice.state()`, after a check that `device.capabilities()` reports `voice`
    as `True`. Without the flag the library raises `UnsupportedFeatureError` and
    the step is not run. It needs no `allow_web_ui_routes`. Note whether
    `config.enabled` was set, whether `config.token_set` was true, and the
    `state`, and nothing of the address, the pipeline, the device or the lists.
    Nothing is changed by this step.

## Virtual gamepad

**These steps change the clock.** They are run by hand on a TC002 with no phone
connected, never by an agent, a test or a CI job, and never with
`pytest --hardware`. The hardware transport refuses every request to a path that
starts with `/api/v1/gamepad`, with every option, and carries no UDP datagram, so
the steps use an ordinary `AwtrixClient` and a `GamepadSender` in a session of
Python, outside `tests/hardware`. Sending datagrams to a clock is the purpose of
the steps, and they go to that clock only.

What is expected comes from the upstream description for a TC002. On
`awtrix-linux` the start of a session, the listing of the phone, the end of the
session after about a second without a datagram and the 404 for a session that
ended were seen, and nothing was seen on a TC002 or with a phone. The steps need a
TC002 whose `device.capabilities()` reports `gamepad` and `gamepadRemote`. The
token of a session is a secret that travels in clear: it is not written down, and
the steps stay on a network that is trusted. Numbering continues after step 43,
and nothing is renumbered.

44. `device.capabilities()` and a look at its flags. Note whether `gamepad` and
    `gamepadRemote` were reported. Without `gamepadRemote` the library raises
    `UnsupportedFeatureError` for the calls below and the steps are not run.
45. `gamepad.start_remote("Check", 2)`. By the upstream description the answer
    holds the UDP `port` (4214 unless the clock says otherwise), a token of 32
    hexadecimal digits, the player and a number for the session. Note the port,
    the player and the session, and not the token. Then `gamepad.state()` and note
    whether `remotes` lists the session with the name `"Check"` and the player 2,
    and for how many seconds it stays listed without a datagram (about one is
    expected).
46. Start a session again and keep it alive with a `GamepadSender` to the address
    of the clock and the port of step 45, sending `GamepadControls()` every 50 ms
    for 5 seconds. During that time `gamepad.state().remotes` is expected to list
    the session, and the web UI of the clock (System, Gamepad) is expected to show
    the phone. Note both. The sender is closed with `close()` afterwards, and
    `stop_remote(session)` ends the session if it is still listed.
47. With a script on the clock that reads `gamepad.ready(2)`, `gamepad.state(2)`,
    `gamepad.buttons(2)` and `gamepad.down("A", 2)`, which the upstream guide to
    the gamepad lists (the Python of the package has no state per player), send
    datagrams for 5 seconds as in step 46 with one button held, for example
    `GamepadControls(buttons=["A"])`. Note whether the script saw the player 2 as
    `ready` (state `ready`), which buttons it saw held, and whether the bit of the
    button matches its name (`gamepad.bit("A")`). Repeat with `START` and with
    `dpad=2` (`gamepad.hat(2)`) if wanted.
48. Stop sending for 2 seconds. Note whether the entry is gone from `remotes`, and
    that `gamepad.stop_remote(session)` for that session is then answered with 404
    (`NotFoundError`). Then start a new session, send datagrams, and call
    `stop_remote` for it while they go on. Note whether the entry is gone and
    whether a Bluetooth controller of the same player, if there is one, counts
    again. As a second part, start two sessions for the same player one after the
    other, send with the token of each, and note that only the second is listed and
    that the first token stops working without a message, as the upstream
    description says.

## Library backup

**These steps read the whole clock and, from step 51, change it.** They are run by
hand on a TC001 or a TC002, never by an agent, a test or a CI job, and never with
`pytest --hardware`. The hardware transport stops `create_backup` at its first
refused read and `restore_backup` at its first write, so the steps use an ordinary
`AwtrixClient` in a session of Python, outside `tests/hardware`. Nothing was seen
on a TC001 or a TC002. The file that `save` writes is sensitive: it is not
encrypted, and it can hold credentials even without `include_secrets` (the source
and the data of scripts, the addresses of radio stations). It is kept in a folder
that only its owner reads, is not pasted anywhere, and is deleted after the checks.
Numbering continues after step 48, and nothing is renumbered.

49. `maintenance.create_backup()`, then `backup.describe()` and
    `backup.save("clock.backup")`. Note `counts` by kind, `skipped` and
    `warnings` (codes and numbers only), `platform` and `firmware_version`, and
    that `contains_secrets` is false. Nothing is written to the clock.
50. Look at the file: its mode must be 0600 (`ls -l`), and it must hold no Wi-Fi
    password, no password of the login and no password of the MQTT broker. To look,
    open a copy of the ZIP file with an archive tool and search `system.json`
    for the passwords that the clock holds, without printing them. Note the result
    as present or absent only. A second file saved with `include_secrets=True`
    holds them, and is deleted at once.
51. Change a setting by hand, such as the brightness, and call
    `maintenance.restore_backup("clock.backup", confirm=True, kinds=["settings"])`.
    Note that the setting is back, the `applied` counts, and that nothing else
    was changed. A call with `dry_run=True` first must send no request.
52. Change by hand an app order, switch an app off, add an icon and, where there is
    one, change the settings of a script. Call `restore_backup(..., confirm=True)`
    without `system=True`. Note the result: `applied`, `failures`, `skipped` and
    `warnings`, and whether a script restarted. The restore is a merge, so note
    that the icon that was added stays, that the apps that were off stay off, and
    that the radio stations of the clock were all kept. A refused entry raises
    `BackupRestoreError`, whose `result` is to be read.
53. Only after a second look at the Wi-Fi and the login of the clock, with a way
    to reach it again (the web UI, or the button of the setup mode of the clock):
    call `restore_backup(..., confirm=True, kinds=["system"], system=True)` with
    a backup that was taken from this clock. Use the backup of step 49, made
    without `include_secrets`: the four secrets are then not in it, so the
    passwords of the clock are not sent. The flags follow the fields that the
    backup holds, not whether a value differs, so `login_changed` and
    `wifi_changed` are expected to be true if the clock sent its login and
    Wi-Fi fields (the user name, the network name), and `restart_needed` is
    expected to be true. A backup made with `include_secrets=True` also writes
    the passwords, so it is used only if the passwords are known to be those of
    the clock. Note the three flags, whether the client can still reach the
    clock, and what the clock does after it is restarted by hand. The library
    does not restart it. A backup of another platform must be skipped with
    `platform_mismatch`.

## Script sign-ins on a paired TC001

This step needs a TC001 that is paired with a real script host, as for step 8.
By the firmware source such a clock reports the modules of the script host in
its capabilities, `oauth` and `secret` included, but has none of their routes:
the library refuses the sign-ins and the API keys for the platforms `esp32` and
`esp32s3`. The step uses an ordinary `AwtrixClient` in a session of Python,
outside `tests/hardware`. It sends only the read of the capabilities. Numbering
continues after step 53, and nothing is renumbered.

54. Run `logging.basicConfig()` and
    `logging.getLogger("awtrixng").setLevel(logging.DEBUG)` first. The
    `awtrixng` logger then records the method, the path and the status of
    every answered request, while `httpx` and `httpcore` stay at WARNING (see
    Security in the README). Then `device.capabilities()`, then
    `oauth.list()`. Note the platform id and whether `oauth` and `secret` were
    reported as `True`. `oauth.list()` is expected to raise
    `UnsupportedFeatureError` for the feature "the script sign-ins" at once,
    and the log is expected to show no request to `/api/v1/oauth`, only the
    read of `/api/v1/capabilities`. Note the feature and the platform of the
    error and the paths in the log.

## Pushed app keeper

This step restarts a TC002 through `PushedAppKeeper` and looks whether the apps
are back. It is run by hand in a session of Python with an ordinary
`AwtrixClient`, outside `tests/hardware`, never by an agent, a test or a CI job.
The hardware transport refuses the route of the restart. Numbering continues
after step 54, and nothing is renumbered. The apps that it pushes have names of
their own, so that no app of the clock is touched, and they are deleted again at
the end.

55. Make a `PushedAppKeeper` of the client and push two apps with `keeper.push`
    under names of their own, one of them with a `lifetime_ms` of 10 minutes,
    and send a notification with `hold=True` and a `name` through `keeper.send`.
    Read `apps.list()` and note the two names and their order. Call
    `keeper.reboot()` with its defaults. By the upstream description the clock
    restarts and is away for seconds, and the pushed apps and the held
    notification are lost with the restart. Note whether the call returned,
    after how long, and the numbers of the returned `RepushResult`. Read
    `apps.list()` again and note whether the two names are back, in the same
    order, and whether the held notification is on the display. Dismiss the
    notification with `keeper.dismiss(name)`. Delete the two apps with
    `keeper.delete`. Note whether `wait_for_offline` of 5 seconds, the default,
    was enough for the restart to be noticed, and whether `RequestTimeout` or
    `RepushError` was raised.

## Script host actions

These steps send the actions of the script host, which `script_host.act` takes
as a low-level call. They are run by hand in a session of Python with an ordinary
`AwtrixClient`, outside `tests/hardware`, never by an agent, a test or a CI job.
The hardware transport refuses every request below `/api/v1/scripthost` and every
request with a Bearer token. Numbering continues after step 55, and nothing is
renumbered. Step 56 needs a TC001 that is paired with a real script host, as the
route exists only on a paired clock.

The pairing key is a secret. It is read with
`script_host.status(include_secrets=True)` into a variable of the session, for
example `key = status.key`, and it is never written down, printed or pasted
anywhere. The `repr` of a `SecretStr` shows a
mask, and the library keeps the key in no log record or error.

56. On a TC001 that is paired with a script host, note the `platform` of the
    clock from `capabilities.get()` first. Send `script_host.act(key, "hold",
    hold=True)`, `script_host.act(key, "next")`, `script_host.act(key,
    "previous")` and `script_host.act(key, "hold", hold=False)`, and look at the
    display after each call. By the upstream description `next` and `previous`
    move the rotation, and a hold stays. Then send `script_host.act(key, "show",
    app=<name>)` with the name of an app that is in the rotation. Note, for each
    call, whether it returned `None` and whether the display moved as described.
    Send `script_host.act(key, "next")` with a wrong key, for example the key with
    a letter changed, and note that `AuthenticationError` was raised. Send
    `script_host.act(key, "show", app="no-such-app")` and note that `NotFoundError`
    was raised. Use `sound` and `notify` only with a harmless sound and a short
    notification, if at all. Note whether the route was reached with the login of
    the clock switched on, which needs a client without a login for the key alone
    and shows the `AuthenticationError` of the read of the capabilities.
57. Optional, on a TC002. Send `script_host.act(key, "next")` with a made-up key,
    and note that `UnsupportedFeatureError` was raised and that no request was
    sent after the read of the capabilities. No key of a real script host is
    needed, as the platform is refused first.

## Web UI routes

The routes of the voice assistant exist on a TC002 only by the upstream description.
On a plain awtrix-linux container they were answered with 404, and nothing of them
was seen on a TC002: a check on a TC002 is still needed. The hardware
transport refuses every request that has an `Origin` header or a header that starts
with `x-awtrix-`, with every option, and no file under `tests/hardware` passes
`allow_web_ui_routes`. A check of these routes therefore uses an ordinary
`AwtrixClient` with `allow_web_ui_routes=True` in a session of Python, outside
`tests/hardware`. The steps of the sign-in of scripts are written under Script
sign-in above, and those of the API keys of scripts under API keys. The read of
the state of the voice assistant is step 43, and the other two routes of the
assistant have no step. No manual hardware test of these routes has been run.

## A fuller test, planned for before 1.0.0

A plan for a later, fuller manual test combines automated and manual validation: the
content of the screen is read through the API with `display.screen()` before and
after, the clock is backed up first with the web UI, which makes the ZIP file that
`maintenance.restore` takes, the settings are changed, and the backup is restored
afterwards. This is not part of the steps above. The only steps that restore a
backup are 51 to 53, with a backup of the library.

## Writing the results down

The results go into the sections of the TC001 and the TC002 in
[platforms.md](platforms.md), with the date, the version of the library and the
version of the firmware, in a neutral voice, for example "The scan returned a
list of 3 entries". A step that was not run is written as not run.
