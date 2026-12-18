# Architecture

STATUS: CURRENT 2026-12-17. server.py (T-002) and the web/ layout (T-004) match this document.
The feed UI (T-005) is in review and run.sh (T-008) is not built yet.

Source of scope: [[01-requirements]]. Decisions: [[ADR-001-browser-runtime]],
[[ADR-002-code-home-and-layout]], [[ADR-003-lan-exposure-model]].

---

## Shape in one paragraph

One Python process on the M1 Mac, using only the standard library. It does three things. It
relays bulb commands from the page to the WiZ bulb over UDP, which is the existing
`~/wiz/wiz_control.py` behaviour. It accepts notifications that an Android forwarder app
POSTs over home WiFi and keeps the last 50 in memory. It serves a full-screen dashboard page
from static files in `web/`. That page polls the server for notifications and shows them as
the main surface, with a clock, and keeps the bulb controls and music visualizer in a side
panel. Nothing is written to disk except the ingest token.

## Components

- **server.py** owns HTTP routing, the bulb UDP bridge, the notification store, the access
  rules, the token, and caffeinate. It depends on the Python 3.9 stdlib only. Owner:
  `feed-server`.
- **web/** is the dashboard page, split into plain files with no build step:
  - `index.html` holds the layout skeleton: clock, feed region, side panel.
  - `style.css` holds the dark, high-contrast, no-scroll layout.
  - `shell.js` holds the clock, Screen Wake Lock and the full-screen toggle.
  - `bulb.js` holds scan, controls, presets, scenes (the scene list moves here from Python),
    music sync and the visualizer.
  - `feed.js` polls, groups by app, dismisses and clears.
  Owner: `screen-builder`.
- **run.sh** starts the server and opens Brave as a chromeless full-screen app window with
  its own profile. Owner: `feed-server`.
- **tests/** holds stdlib `unittest` tests against server.py. Owner: `test-runner`.
- **Android forwarder app** is external and swappable. It turns each phone notification into
  a JSON POST. The choice comes from T-006 and the setup lives in `docs/05-phone-setup.md`.

## Interface contract (server.py and web/)

Base URL for the page: `http://127.0.0.1:8099`. All JSON.

Loopback-only routes. These return 403 unless the client IP is `127.0.0.1`, `::1` or
`::ffff:127.0.0.1` and
the Host header's hostname is `127.0.0.1` or `localhost`. A Host of `[::1]` is refused,
because the server binds IPv4 only, and a missing Host header is refused too:
- `GET /` serves `web/index.html`.
- `GET /web/<name>` serves a file from `web/`. Only `.html .css .js .svg .png .ico` are
  served, with no subdirectories and no `..`. Anything else returns 404.
- `GET /api/discover` returns a list of bulbs. The shape is unchanged from wiz_control.py.
- `POST /api/cmd` takes `{ip, params, method?, fast?}` and returns the bulb reply. Unchanged.
- `GET /api/notifications` returns `{"seq": int, "items": [ {id, app, title, body, ts} ],
  "phone_seen": float or null}`. `phone_seen` is the epoch time of the last valid-token
  POST /api/notify (a notification, a duplicate, an ignored empty item or a ping), or null
  if none has arrived since the server started. It is kept in memory only, and changing it
  does not bump `seq`.
  Items are newest first, 50 at most. `ts` is epoch seconds as a float. `seq` goes up on
  every add, dismiss or clear, so the page re-renders only when `seq` changes.
- `POST /api/notifications/dismiss` takes `{"id": int}` and returns `{"ok": true}`. An
  unknown id is not an error.
- `POST /api/notifications/clear` takes `{}` to clear everything or `{"app": "..."}` to clear
  one app's group. An optional int `upto` limits the clear to items with `id <= upto`, so
  a notification that arrived after the page's last poll survives. The page always sends
  it. `upto` must be a non-negative int (a bool is
  rejected), or else the server returns 400 `{"error": "bad upto"}`. A missing or null
  `upto` means no limit. Every successful clear bumps `seq`. It returns `{"ok": true}`.

LAN route. Any client may call it, and it needs the token:
- `POST /api/notify`. The token goes in the header `X-Bedside-Token: <token>` or the query
  string `?token=<token>`. The server compares it with `hmac.compare_digest`. The body is
  `{"app": str, "title": str, "body": str}`; missing fields become `""` and extra fields
  are ignored. Values are truncated to 64, 200 and 1000 characters. A request larger than
  16 KiB returns 413. Bad JSON returns 400 and a bad or missing token returns 401. If the
  same (app, title, body) arrives again within 10 seconds, it is not stored again: the
  reply is `{"ok": true, "duplicate": true}`. A body of `{"ping": true}` (a heartbeat, where
  only a JSON boolean true counts) stores nothing, updates `phone_seen`, and replies
  `{"ok": true, "ping": true}`. If title and body are both empty after stripping whitespace (Android 16 posts empty
  group summaries), it is not stored and the reply is `{"ok": true, "ignored": true}`.
  Otherwise the reply is `{"ok": true, "id": n}`.
  Plain-text form (T-024): when Content-Type starts with `text/plain` (any case, any
  parameters), the body is read as lines instead of JSON. It is decoded as UTF-8 with
  undecodable bytes replaced (a charset parameter is ignored), CRLF and lone CR become LF,
  line 1 is app, line 2 is title, and everything after the second line break is body,
  line breaks included. Missing lines are `""`, and nothing is trimmed. The fields then
  follow exactly the JSON rules above (limits, empty-ignored, dedupe across both forms,
  `phone_seen`, reply shape). A text body is never a ping. Token, 401 and 413 are decided
  before the body is read, as for JSON. A text body sent without a `Content-Length` header,
  or with any `Transfer-Encoding` header (chunked), returns 411 `{"error": "length
  required"}` after the token check and before any body byte is read, and does not update
  `phone_seen` (T-027). MacroDroid uses this form because it inserts
  notification text into a body unescaped, which would break a hand-written JSON body. A
  title containing a line break shifts the rest into body.
- Any other method or route returns 404 to non-loopback clients.

LAN connection limits. These exist so a device on the WiFi cannot starve the dashboard or the
bulb:
- At most 12 non-loopback connections are open at once (`LAN_MAX_CONNS`). Connections over
  the cap are closed before any thread starts. Loopback connections are never counted.
- Each non-loopback connection has a 10-second total deadline (`LAN_DEADLINE`) covering
  headers, body and response. A timer shuts the socket down when it fires.
- At most about 20 KiB of an unread LAN body is drained (`LAN_DRAIN`). Loopback keeps
  1 MiB.
- `/api/cmd` returns 400 unless `ip` is a non-empty string.

Testability hooks, which the tests rely on:
- `is_local(client_ip, host_header) -> bool` is a pure function.
- `make_server(bind, port, token, web_dir) -> ThreadingHTTPServer` builds the server without
  starting caffeinate or printing anything. `main()` does those.
- `NotificationStore(cap=50, dedupe_seconds=10, clock=time.time)` is a class with `add`,
  `list`, `dismiss`, `clear` and `seq`. It is thread-safe under one `threading.Lock`.
  `add()` returns the new int id, or `None` for a duplicate. `seq` is a property, and
  `dismiss()` bumps it even for an unknown id. `clock` exists so dedupe can be tested
  without sleeping.
- The server built by `make_server` exposes the store as `srv.store`.
- The tests also patch `server.hmac` (to prove `compare_digest` is used),
  `server.Handler.parse_request` and `server.TOKEN_PATH`. Renaming any of these means
  updating `tests/test_server.py` in the same change.

## Data flow

1. The Android forwarder fires on a phone notification and POSTs JSON to
   `http://<mac-lan-ip>:8099/api/notify` with the token.
2. server.py checks the token and size, normalises and truncates the fields, de-duplicates,
   and adds the item to `NotificationStore`. The oldest item falls off past 50, and `seq`
   goes up.
3. `feed.js` polls `GET /api/notifications` every 1.5 seconds. When `seq` changes, it
   groups the items by `app` and renders them using `textContent` only.
4. When Deepesh dismisses something, `feed.js` POSTs dismiss or clear, `seq` goes up, and
   the next poll re-renders.
5. The bulb path is unchanged: `bulb.js` POSTs to `/api/cmd`, and server.py sends UDP to
   bulb port 38899.

## Storage

- Notifications live in process memory only: at most 50 items, lost on restart, never logged
  and never written to disk.
- The ingest token comes from the environment variable `BEDSIDE_TOKEN`, or else from
  `~/.config/bedside-dash/token` (mode 0600). If neither exists, the token is created on
  first run with `secrets.token_urlsafe(24)`. It must survive restarts so the phone config
  keeps working. The token is not notification content.
- `run.sh` gives Brave its own profile at `~/.config/bedside-dash/browser-profile`, so the mic
  permission and app-window flags persist without touching the main Brave profile.

## External services

None. There are no network calls off the LAN. The forwarder app runs on the phone and talks
only to the Mac's LAN IP.

## Failure modes

- **The phone can't reach the Mac.** This happens if the phone is on a different SSID or
  band, if the macOS firewall blocks incoming python3 connections, or if the Mac's LAN IP
  changes. The feed just stays empty and the bulb half is unaffected. The fixes are to allow
  python3 in the firewall prompt and to give the Mac a DHCP reservation. The server prints
  its ingest URL at startup.
- **The bulb is offline.** Auto-scan keeps retrying and the feed is unaffected.
- **The browser drops full screen or the wake lock.** caffeinate run by server.py keeps the
  Mac awake while the server runs. run.sh opens a Brave app window (T-028, no longer a
  kiosk); Option+F puts it back to full screen, since a page may only enter full screen
  after a key press or click.

## Security notes

- Notification text is untrusted: anyone can send Deepesh a message. The page never uses
  `innerHTML` with item fields.
- The server never prints, logs or forwards notification fields.
- The token travels as plain HTTP on the home LAN, so a device on the same WiFi could sniff
  it. That is accepted for the prototype (see [[ADR-003-lan-exposure-model]]).

## Deliberately deferred

- Native Mac shell (a WKWebView wrapper). Decide this when we need a menu bar app, lock
  screen display, or starting before login.
- Starting at boot (LaunchAgent). Decide this after v1 has worked end-to-end for a few days.
- Server push (SSE) instead of polling. Decide this only if 1.5-second polling is too slow
  or too busy.
- Exclusive port binding. On macOS, server.py's 0.0.0.0 bind can succeed even when another
  process already holds 127.0.0.1 on the same port (found in T-015). Loopback requests then
  reach the other process, while LAN posts reach bedside-dash. run.sh detects this (its
  `/web/feed.js` probe fails and it exits), but `python3 server.py` run directly does not.
  Decide this if it ever bites; the fix would be to refuse to start when 127.0.0.1:<port>
  already answers.
- Remote access, meaning ingest when the phone is off the home WiFi. On 2026-12-17 the user
  chose to stay home-WiFi only for v1. A Cloudflare Tunnel was considered and rejected
  because Cloudflare terminates TLS at its edge, so notification text (including OTPs)
  would pass through its servers. That breaks requirement 5 ("must not reach any external
  service"), and a misconfigured tunnel could expose the loopback-only routes. If remote
  access is ever needed, the preferred route is Tailscale (end-to-end WireGuard between the
  phone and the Mac, optionally with `tailscale serve` for HTTPS). A tunnel of any kind must
  route only `/api/notify`. Decide this when the user actually misses notifications while
  away.
- TLS or stronger ingest auth. Decide this if the Mac ever leaves the trusted home LAN.
