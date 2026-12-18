# Backlog

One line block per task. Tasks are sized so a single subagent finishes one in a single run.
If a task cannot be finished in one run, split it before assigning it.

States: `todo`, `in-progress`, `in-review`, `done`, `blocked`, `dropped`.

A task moves to `done` only after a reviewer agent verified it. Never on the builder's own word.

Contract every task builds against: the "Interface contract" section of
[[02-architecture]]. Python must run on system python3 3.9.6, stdlib only.

---

## Milestone 1 — Server and feed backend

- **T-001** — Port the bulb panel into this repo: `server.py` serves the page from static
  `web/` files. The behaviour stays identical to `~/wiz/wiz_control.py`.
  Owner: feed-server. State: done. Depends on: nothing.
  Touches: `server.py`, `web/index.html`, `web/style.css`, `web/bulb.js`, `web/shell.js`.
  This is the one-time extraction; after it, `web/` belongs to screen-builder.
  Done when: `python3 server.py` serves `/` and every `/web/*` asset with 200,
  `/api/discover` and `/api/cmd` behave as before, the scene list lives in `bulb.js`,
  `make_server()` exists, `~/wiz/wiz_control.py` is untouched, and the page in a browser
  shows the same controls as before.
  Notes (feed-server, 2026-12-17): server.py written; udp_send, discover and the /api/cmd
  handler are copied verbatim (only change: `import time` moved to module level). PAGE split
  into web/index.html, style.css, bulb.js (SCENES now a JS constant) and shell.js. Static
  route: whitelist of 6 extensions, rejects any '%', '..', '/', or leading dot, then checks
  the resolved path sits directly in web/. make_server(bind, port, token, web_dir) stores
  token unused. main() still binds 127.0.0.1:8099. Verified on port 8187: all assets 200
  with correct types and byte-identical to disk; 9 traversal and bad-name probes 404;
  /api/discover returned the bulb; /api/cmd getPilot relayed. Headless Brave `--screenshot`
  hangs on this machine even for a data: URL, so the page was checked over CDP instead:
  0 JS exceptions, 33 scene options, 8 presets, bulb connected, no page scroll.
  Only console error is /favicon.ico 404, same as the original.
  Verified 2026-12-17 by privacy-reviewer: pass (25 traversal probes 404, assets byte-identical,
  JS diff limited to the SCENES literal and $("fs")). Two minor findings moved to T-002.

- **T-002** — LAN exposure and the notification backend. Bind 0.0.0.0, add the `is_local`
  guard, token bootstrap, `NotificationStore`, `/api/notify`, `/api/notifications`, dismiss,
  clear, caffeinate, and the startup print of the ingest URL (never the content).
  Owner: feed-server. State: done. Depends on: T-001.
  Touches: `server.py`.
  Notes (feed-server, 2026-12-17): Built in server.py only. udp_send, discover and
  static_file are unchanged. Every HTTP method goes through Handler._dispatch (the
  `__getattr__` hook answers any `do_<METHOD>`). POST /api/notify is checked first. After
  that, any other method or route is 404, a known loopback route from a non-local client is
  403, and otherwise the route runs. is_local accepts client IPs 127.0.0.1, ::1 and
  ::ffff:127.0.0.1, and the Host hostname must be 127.0.0.1 or localhost (any case, optional
  numeric port). A bracketed `[::1]` Host is parsed but rejected because the contract lists
  only those two names. A missing Host is not local. NotificationStore has add (returns the
  id, or None on a duplicate), list, dismiss, clear(app=None) and a `seq` property. It takes
  an optional clock argument for tests. Dismiss always bumps seq, even for an unknown id.
  Ingest checks the token, then the 16 KiB cap, then the JSON. Fields are truncated, and the
  ignored check runs after truncation. Server.handle_error is silent. Parse errors,
  including RecursionError from deeply nested JSON, return 400 with fixed messages. Any
  unread request body is drained (up to 1 MiB) before close, so 401/403/413 replies are not
  lost to a TCP reset. Also added: a 15 s socket timeout, `Cache-Control: no-store` on JSON
  replies, and a flushed startup print. The 16 KiB cap applies to /api/cmd too.
  Verified on port 8191 with BEDSIDE_TOKEN=testtoken and --no-caffeinate, against the LAN
  IP and 127.0.0.1. Results: notify 200 with an id (header and ?token=); 401 with no token
  or a wrong one; 400 for bad JSON; 413 for a 20 KB body; ignored for an empty item;
  duplicate on a repeat; truncation to 64/200/1000. A LAN GET of /api/notifications got
  403, as did dismiss and clear from the LAN. Host evil.com, an empty Host and [::1] from
  loopback all got 403. 55 posts kept 50, newest first (n55 down to n5). Dismiss,
  clear-by-app and clear-all each moved seq. From the LAN, HEAD, PUT, OPTIONS, DELETE, PATCH
  and FOO all got 404. stderr was 0 bytes after deep-nesting, bad UTF-8, bad or negative
  Content-Length, a short body and a garbage request line, and the marker string never
  appeared in stdout or stderr. /api/cmd getPilot relayed. /api/discover found the bulb,
  but it returns [] on some tries with both the original wiz_control.discover and the new
  copy, so the bulb's reply is flaky. Token bootstrap was tested in a temp HOME: file 0600,
  dir 0700, token printed only on creation or with --show-token. caffeinate -d -i -w <pid>
  started without the flag and exited when the server was killed, including with kill -9.
  Added 2026-12-17 from the T-001 review: (a) override the server's `handle_error` so
  exceptions never print a traceback or message to stderr (it could carry notification text),
  and wrap handler parsing so bad input returns 400. (b) The access guard must run for every
  HTTP method: define do_HEAD/do_PUT/do_DELETE/do_OPTIONS/do_PATCH (or override at
  `handle_one_request`), so non-loopback clients get 404 for anything other than
  POST /api/notify, never a 501 that bypassed the guard.
  Review 2026-12-17 (privacy-reviewer): FAIL. MAJOR: 270 drip-fed LAN connections exhausted
  threads and fds and locked out the loopback dashboard. MINOR: an existing config dir is not
  chmod 0700. MINOR: /api/cmd with a non-string ip returns 500. Sent back to feed-server: a
  separate LAN concurrency cap, a total per-connection deadline, and the two minor fixes.
  Rework (feed-server, 2026-12-17): server.py only. Server.process_request gives non-loopback
  clients at most LAN_MAX_CONNS = 12 concurrent slots. Over the cap the socket is closed in
  process_request with no thread spawned. Client IPs in LOCAL_IPS are never counted. The slot
  is released in process_request_thread's finally, or in process_request if Thread.start
  fails. Each LAN connection gets a threading.Timer of LAN_DEADLINE = 10 s that calls
  socket.shutdown(SHUT_RDWR) (cut_off), which wakes any blocked read. It covers the request
  line, headers, body and drain, and it is cancelled when the handler ends. The LAN drain
  ceiling is now MAX_BODY + 4096; loopback keeps 1 MiB and the 15 s per-read timeout.
  load_token chmods the config dir to 0700 after makedirs. /api/cmd returns 400 unless ip is a
  non-empty str. Verified on port 8197 under `ulimit -n 256` with BEDSIDE_TOKEN=testtoken,
  --no-caffeinate and a temp HOME. The flood held 270 drip-fed sockets from <a LAN host>
  for 26 s, reconnecting every socket the server closed (162001 connects in total). During
  it, the loopback probe got `ok={'get': 81, 'cmd': 81} failures=0` with real getPilot
  replies from the bulb at <bulb LAN IP>. Thread count peaked at 26 and fds at 50. After the
  flood, threads were back to 1 and a LAN notify with the token returned 200
  `{"ok": true, "id": 1}`. A single slow LAN client was closed at 10.01 s with headers never
  finished, and at 10.01 s with Content-Length 1 MiB (after the 413). A loopback slow client
  was still open at 30 s, which is unchanged. Regressions: 401 x2, 400, 413 (20 KB), 403 from
  the LAN on notifications, dismiss, clear, cmd and /, 404 from the LAN for HEAD, PUT,
  OPTIONS, DELETE, PATCH and FOO, cap 50 (n55 to n6), dismiss, clear-app and clear-all moving
  seq, cmd ip list/int/empty 400. stderr was 0 bytes and the marker string appeared 0 times.
  A pre-created 0755 config dir became drwx------ and the token was -rw-------.
  Added 2026-12-17 from T-006: drop items whose title and body are both empty after strip
  (reply `{"ok": true, "ignored": true}`), since Android 16 posts empty group summaries.
  Done when: every route behaves exactly as in the contract, a curl to the LAN IP with the
  token stores an item, the same call without the token gets 401, and a LAN-IP GET of
  `/api/notifications` gets 403.
  Re-review 2026-12-17 (privacy-reviewer): PASS. Mixed flood under ulimit 256 gave 0 loopback
  failures, threads stayed at about 26, no slot leak, timer and fd race safe, chmod covers
  the run.sh order.

- **T-003** — Server test suite.
  Owner: test-runner. State: done. Depends on: T-002.
  Touches: `tests/test_server.py`.
  Notes (test-runner, 2026-12-17): tests/test_server.py, 63 tests, written against the
  Interface contract. `python3 -m unittest discover -s tests -v` gives "Ran 63 tests ... OK"
  in about 3.5 s. Every server comes from make_server on port 0 in a thread and is shut down
  in cleanup. server.TOKEN_PATH is patched to a temp dir for the whole module. Coverage:
  the is_local truth table (LAN IPs, 127.0.0.2, evil.com, 127.0.0.1@evil.com, [::1], and a
  missing or empty Host all refused); the store used directly (cap 50 and a custom cap,
  dedupe with an injected clock at 9.5 s and 10.5 s, unknown dismiss, clear, seq going up,
  800 concurrent adds); make_server printing nothing; notify with header and query tokens;
  401 for missing, wrong, empty and non-ASCII tokens (header and query, never 500);
  compare_digest spied and forced False; 400 for bad JSON and bad UTF-8; 413 at 16385
  bytes with 16384 accepted; truncation to 64/200/1000 characters, also with multibyte
  input; missing fields become ""; extra fields dropped; empty items ignored without
  moving seq; HTTP dedupe; cap 50 newest first over HTTP; dismiss and clear replies; 403
  for bad Hosts on every loopback route; traversal (raw `..`, `%2e%2e`, `%2f`, double
  encoding, backslash, `//`) is 404 against the real web/ and against a temp web dir that
  has a .js file just outside it; stdout and stderr are captured at both the Python and
  fd level while a unique marker goes through valid, malformed, oversize, bad-length,
  garbage-request-line and handler-exception paths, and nothing at all is written. A LAN
  test binds 0.0.0.0 and connects through the LAN IP (skipped if there is none). It
  confirms the server saw a non-loopback IP, then checks: GET /api/notifications is 403,
  notify with the token is 200, notify without it is 401, and HEAD/PUT/OPTIONS/DELETE/
  PATCH/FOO and unknown routes are 404. On loopback, those 6 methods on 5 routes all
  returned 404 and the store did not change. A mutation run in a scratch script
  monkeypatched server, leaving server.py unedited. The suite caught all five
  mutations: default handle_error, default log_message, `==` in place of compare_digest,
  a naive static resolver, and an is_local that ignores Host. No contract gaps found.
  Done when: `python3 -m unittest discover -s tests -v` passes. It must cover: token
  required and constant-time compare in use; 401, 400 and 413 paths; field truncation;
  cap of 50 with the oldest dropped; 10-second dedupe; dismiss of an unknown id; clear-all
  and clear-by-app; `seq` going up; `is_local` truth table (including a LAN client IP,
  `Host: evil.com` from loopback, Host `[::1]` refused, and a missing Host refused); the static path traversal attempt
  `/web/../server.py` returning 404; and the server never writing notification text to
  stdout or stderr.
  Verified 2026-12-17 by privacy-reviewer: pass (63 tests run, 0 skips; 13 extra mutations all
  caught). The minor findings on `::ffff:127.0.0.1` and the testability hooks were fixed in the
  contract. The exact seq==800 assertion moved to T-010.

- **T-010** — Regression tests for the LAN connection limits added in the T-002 rework:
  over-cap LAN connections are closed while loopback still answers, a slow LAN connection is
  cut at the deadline, and slots are released (fresh LAN connections are accepted after a
  flood). Keep it fast (shrink the cap and deadline through module constants in the test).
  Owner: test-runner. State: done. Depends on: T-002, T-003.
  Touches: `tests/test_server.py`.
  Also: relax `assertEqual(snap["seq"], 800)` (test_server.py, about line 434) to assert that
  seq increased, because the contract only says seq goes up.
  Done when: the suite passes, and each new test fails against a copy of server.py with that
  limit removed.
  Notes (test-runner, 2026-12-17): added class `LanLimitTests` (3 tests, about 3.9 s, skips
  with no LAN IP). It patches `server.LAN_MAX_CONNS` to 3 and `server.LAN_DEADLINE` per test;
  server.py reads both at call time, so the patch works. Tests:
  `test_over_cap_lan_closed_while_loopback_answers`, `test_slow_lan_connection_cut_at_deadline`
  (drips one byte every 0.25 s so only a wall-clock limit can end it),
  `test_no_leaked_slots_after_flood`. The seq assertion is now
  `assertGreaterEqual(snap["seq"] - seq0, 800)`. Full suite: 66 run, 66 passed. Mutation runs
  in /private/tmp/claude-501/s/757133540835/scratchpad/t010mut/ against copies of server.py,
  each caught: nocap (`full = False`) fails the over-cap test; nodeadline (timer never
  started) fails the deadline test and the flood test; norelease (no `_lan_release()` in
  `process_request_thread`) fails the leaked-slots test with `[None, None, None] != [200,
  200, 200]`; loopcounted (loopback bypass removed) fails the over-cap test and others.
  LAN_DRAIN and LOCAL_DRAIN are not covered by these tests.

## Milestone 2 — Dashboard
  Verified 2026-12-17 by privacy-reviewer: pass (66 tests; stable across 6 sequential runs and 18
  runs under CPU load; 4 independent mutants caught). The minor on the untested LAN_DRAIN cap
  moved to T-016.

- **T-004** — Dashboard layout. A large clock header, a feed region as the main surface
  (about two thirds of the width), and a side panel holding the bulb status, power,
  brightness, presets, a compact temp/color/scene/speed area, music sync and the
  visualizer. The scan card collapses once a bulb connects. Dark, high contrast, large
  type, no page scroll at 1280x800 or larger.
  Owner: screen-builder. State: done. Depends on: T-001. Can run alongside T-002.
  Touches: `web/index.html`, `web/style.css`, `web/shell.js`, `web/bulb.js` (DOM wiring
  only, with the music and bulb logic unchanged).
  Done when: every bulb feature from wiz_control.py still works in the new layout, the
  feed region shows a static empty state, the clock ticks, and
  `document.documentElement.scrollHeight <= innerHeight` at 1280x800 and 1920x1080.
  Notes (screen-builder, 2026-12-17): index.html rebuilt as a 2fr/1fr grid: main column
  holds the clock header (#clock-hm, #clock-ampm, #clock-date) and `<section id="feed">`
  with #feed-list (empty), #feed-more (hidden) and #feed-empty ("No notifications"); the
  feed.js script tag is a comment. Side panel: status line, #scancard, then #controls
  (power, brightness, 8 presets in a 4x2 grid, temp/color/scene/speed rows, music + viz).
  bulb.js diff is two spots: on connect it enables #controls and sets #scancard.hidden
  (replacing the three old card ids), and a ResizeObserver calls the existing sizeCanvas
  because the canvas now flexes to fill the panel. shell.js gains the clock (Intl
  formatters, re-render each second scheduled on the second boundary) and the full-screen
  button is now an SVG icon, so fullscreenchange updates aria-label/title not text. The
  music hint moved to the music button's title. Side panel type scales with viewport.
  Verified with tools/cdp_check.py on port 8231 at 1280x800 and 1920x1080: JS EXCEPTIONS 0,
  noScroll true, 8 presets, 33 scene options, empty state present, bulb connected, controls
  enabled, scan card hidden. Music-on layout checked with getUserMedia and fetch stubbed (no
  commands reached the bulb): canvas 361x200 at 1280, 556x349 at 1920, no scroll; one
  synthetic drawViz frame drew the orb in the set colour. Clock: 3 renders in 3.2 s.
  Not checked: live mic audio (headless keeps AudioContext suspended), real full-screen
  and wake lock (need a user gesture / visible window); their code is unchanged.
  Verified 2026-12-17 by privacy-reviewer: pass, no findings (noScroll at 1280x800 and
  1920x1080 in the searching and music-on states, no external loads, bulb.js logic unchanged).

- **T-005** — Feed UI. Poll every 1.5 seconds and render only when `seq` changes. Group
  by app with the newest group first. Each item shows title, body (clamped to 2 lines) and
  relative time. Add dismiss per item, clear per group, and clear-all. Use `textContent`
  only. Older groups that don't fit are hidden behind a "+N more" line, with no scrolling.
  Show a calm empty state.
  Owner: screen-builder. State: done. Depends on: T-002, T-004.
  Touches: `web/feed.js`, `web/index.html` (feed region only), `web/style.css` (feed rules).
  Notes (screen-builder, 2026-12-17): web/feed.js is new (one IIFE, no globals). It polls
  GET /api/notifications with a setTimeout chain: the next poll is scheduled 1.5 s after the
  previous one ends, an in-flight guard blocks overlap, and an AbortController drops a hung
  request after 5 s. It re-renders when seq or the id list changes (the id list catches a
  server restart where seq happens to repeat). After 2 failed polls #feed gets class "stale",
  which shows a 7 px dim dot in the feed header and nothing else. Items are grouped by the
  exact app string, and groups are ordered by their newest item. Each group has a header
  with the app name (trimmed, or "Unknown app" if blank), a count pill and a quiet "Clear".
  It shows the latest 3 items, then "+k more from <app>". Each item has a title (one line,
  ellipsis; the body stands in if the title is blank), a body clamped to 2 lines with
  newlines kept, a relative time and a × button. Relative times refresh every 30 s
  from the stored ts, with no refetch. Fit: every group is laid out with "+N more" reserved,
  then measured in order. A group that overflows is retried with 2, then 1 item. If even 1
  will not fit, that group and every later one are hidden, and #feed-more says "+N more",
  where N counts the hidden items. The first group is always kept, clipped if it has to be.
  A ResizeObserver on #feed re-fits. Dismiss and clear are optimistic: a pending filter
  hides the items at once, then the POST is sent with keepalive. The filter is dropped once
  a poll that started after the POST finished comes back, so a poll already in flight
  cannot bring a dismissed item back. Clear filters use the max id seen, so newer arrivals
  still show. New items (not on first load) get one 4 s amber fade, and a re-render
  continues it with a negative animation-delay rather than restarting it. It is turned off
  under prefers-reduced-motion. Item data reaches the DOM only through textContent, and
  aria-label/title use fixed strings. index.html: added .feed-head (a "Notifications"
  label, #feed-count, the stale dot, and #feed-clear "Clear all", hidden when empty) and
  enabled the feed.js script tag. style.css: feed rules only. The feed's padding-top is now
  0.7 x gap, and the feed-more font is clamp(16px, 1.2vw, 22px).
  Verified on port 8263 with BEDSIDE_TOKEN=testtoken, using tools/cdp_check.py; the
  screenshots are in the session scratchpad. At 1280x800 and 1920x1080: noScroll true, JS
  EXCEPTIONS 0 (the only console error is the favicon 404), 8 presets, 33 scenes. Group
  order matched server recency, including the app "  zeta chat", which sorts by recency and
  shows trimmed (all 5 groups listed at 1600x2600). The XSS body `<img src=x
  onerror=alert(1)>` with quotes and a newline, and the app `Probe<b>App</b>`, rendered as
  literal text: textContent included "<img", and #feed had 0 img elements. With 50 items
  across 8 apps: "+43 more" at 1280 (Bravo 3 of 7 shown) and "+36 more" at 1920 (Bravo 3,
  Alpha 1). Latency: posted at ts 144.30, the next poll response came at 145.35, and the
  item was in the DOM (marked fresh) at the eval, 1.99 s after the post. Over 68 s there
  were 46 polls, none overlapping, and the time read "1m" while seq stayed at 3. Clicking ×
  removed the item at once, and curl confirmed id 58 was gone. A group Clear removed Alpha
  (count 49 -> 42 on the page and on the server). Clear-all gave the empty state, and the
  server returned items []. A group Clear on "  zeta chat" removed exactly that app on the
  server. Killing the server mid-run kept the last items on screen and set the stale dot.
  After a restart the dot cleared and a new post rendered.
  Not verified: a live window resize (cdp_check evals cannot await a ResizeObserver frame;
  only fresh loads at each size were checked), and the "yesterday"/"Nh" strings (the
  server stamps ts, so old items cannot be seeded).
  Done when: posting test notifications with curl makes them appear within 2 seconds and
  group correctly, dismiss and clear work, an HTML payload like `<img src=x onerror=alert(1)>`
  renders as literal text, and the page still does not scroll with 50 items.
  Verified 2026-12-17 by privacy-reviewer: pass (no sinks, fit counts exact at 0, 1, 7, 9 and 50
  items, survives server restarts, no dismiss races, latency 1.53 s). Three minors were moved to
  T-012 and T-013.

- **T-011** — Fix bulb power state going stale (user-reported 2026-12-17). Turning the bulb
  off means it can't be turned on again until a reload, and pressing power while a scene runs
  only stops the scene. Root cause: a setPilot reply is `{"success": true}` with no `state`,
  so `cmd()` never calls `reflect()`. The power button keeps its page-load state and sends
  the wrong command next time. The same bug exists in `~/wiz/wiz_control.py`, which is frozen
  under ADR-002.
  Owner: screen-builder. State: done. Depends on: T-004.
  Touches: `web/bulb.js` only.
  Done when: power toggles reliably in both directions any number of times without a reload.
  Power off during a running scene turns the bulb off. The button, brightness, temp and scene
  select show the bulb's real state after every command and after changes made elsewhere (the
  WiZ app). Music sync behaviour is unchanged.
  Notes (2026-12-17, screen-builder): `cmd()` now shows the sent `state` at once (optimistic),
  then after every setPilot re-reads the bulb with getPilot and reflects it. On a failed
  setPilot (empty reply, `error` reply, non-ok response or fetch error) it undoes the
  optimistic power state, re-syncs, and shows "Bulb didn't answer." or "Bulb refused that." in
  `#msg`; the next successful command clears it. Power decides from `bulbOn`, not the CSS class.
  `reflect()` also sets the scene select (sceneId, or "—" when 0 or absent). Periodic getPilot
  every 5 s while connected, skipped while music sync runs; one getPilot in flight at most (a
  request during one queues a single re-run); a generation counter drops a getPilot reply that
  was sent before a newer setPilot; dim/temp sliders held by the pointer are not overwritten.
  Music loop untouched. Verified against the real bulb (<bulb LAN IP>) through a scratch CDP
  harness with a direct getPilot after each step: off/on x3, Fireplace then power (bulb really
  off), on again, external off picked up by the periodic sync, dead-IP failure path reverts and
  shows the message, held slider kept, sync paused while musicOn, max 1 getPilot in flight.
  Bulb restored to its initial state (on, temp 3332, dimming 69, no scene). Observed: a bare
  `state:true` after a scene brings the bulb back in white (sceneId 0), not in the scene.
  Review 2026-12-17 (privacy-reviewer): FAIL. MAJOR: a failed setPilot reverts bulbOn, so a lost
  reply to "off" during music lets colour packets wake the bulb (WiZ colour packets with no
  state turn an off bulb on; reproduced 4 of 4 times). MINOR: the false "Bulb didn't answer."
  message stays. MINOR: the gen counter does not cover getPilot sent while a setPilot is
  pending. Sent back to screen-builder. The bulb-offline indicator was moved to T-014.
  Rework (2026-12-17, screen-builder): bulbOn (the music gate) now only becomes true from a
  real getPilot reply (the follow-up, the periodic sync or discovery). An off tap clears it at
  once; an on tap only paints the button (new paintPower/shownOn) and music waits for getPilot.
  A setPilot with `state` and no or error reply sets bulbOn false and is never reverted to
  true. No message or button revert on a failed setPilot: the message is held until the
  follow-up getPilot. If that shows the wanted power state, it counts as success (no message,
  no flicker); if it shows the wrong state, the real state is reflected and the message shown;
  if the check is lost too, it is retried twice 300 ms apart, then power is shown OFF with the
  message. #msg clears on any later successful setPilot or believed getPilot. A `pending`
  count of setPilots in flight: sync() sends nothing while any is pending, the last one to
  settle starts the follow-up, and a getPilot reply is believed only if no setPilot went out
  since it was sent. setPilots from cmd() also go out one at a time in tap order (a promise
  queue), because a quick off/on double tap during music once landed on the bulb in reverse.
  Power toggles from shownOn. cmdFast, the music loop and stopMusic are unchanged (diffed
  against HEAD). Verified on the real bulb (<bulb LAN IP>) via the reviewer's harnesses on port
  18911: (a) lost reply to off during music, bulb off at 0.6 s and 3 s, 4 of 4 runs, twice,
  with 0 music packets sent after the tap; (b) lost reply when the command worked, 6 of 6
  alternating taps with no message ever set (MutationObserver on #msg); (c) tap plus sync()
  in the same tick, 34 off taps across 4 runs: bulbOn never went true while the bulb was
  off; in 1 run the bulb itself stayed on after the off tap (most likely a lost request
  packet) and the page showed that real state; (d) off/on/off/on, scene 5 then power gives
  off, power on again, music double tap 5 of 5, all PASS. The few harness FAIL lines in these
  runs were the harness's own direct getPilot getting no reply (null), with the page right.
  Lost replies were far more common than 1 in 160 during testing (several per 20 direct
  reads). Bulb restored to its starting getPilot state (on, sceneId 0, temp 3332, dimming
  69). Seen: a bare `state:true` resumes the bulb's own schedule (schdPsetId 1, temp drifting).
  Re-review 2026-12-17 (privacy-reviewer): PASS. Both user bugs fixed; lost reply during music never
  wakes the bulb (4 of 4); about 70 real taps; bulb restored. Two minors (power retry, non-power
  failure messages) moved into T-014.

- **T-012** — Feed polish from the T-005 review.
  (a) Build the re-render signature from `id:ts`, not the id alone, so a server restart that
  lands on the same seq and ids still re-renders.
  (b) Fit: when later groups are waiting, cap earlier groups at 1 or 2 items so more apps
  are visible. Make the "+N more" line name the hidden apps (for example "+6 more from
  Mailbox, Calendar").
  (c) Send `upto: maxId` in clear and clear-by-app bodies. The server ignores it until T-013
  lands.
  Owner: screen-builder. State: done. Depends on: T-005.
  Touches: `web/feed.js`, `web/style.css` (feed rules).
  Done when: the restart-same-seq case re-renders; at 1920x1080 with 9 items across 4 apps,
  at least 3 apps are visible; at 1280x800 with 50 items across 8 apps, at least 2 apps are
  visible; noScroll holds and the counts stay exact.
  Notes (2026-12-17, screen-builder): (a) the poll signature is now the JSON of
  [id, ts, app, title, body] per item, and "seen" for the fresh glow is keyed by id:ts.
  (b) fit() rewritten: all groups at 3 if they fit; otherwise every group drops to 1, as many
  apps as fit are shown, and spare room is handed back evenly (all to 2, then to 3). Fit is
  measured with getBoundingClientRect, since rounded offsets let a card overhang by under 1px.
  "+N more from A, B, C and N others" names hidden apps via textContent, trying 3, 2, then 1
  names to stay on one line; `.feed-more` is now nowrap with ellipsis. (c) clear and
  clear-by-app send `upto: maxId`; the local maxId filter is unchanged.
  Measured: 1920x1080 with 9 items/4 apps shows 3 apps; 1280x800 with 50 items/8 apps shows 2
  apps at 2 items each. noScroll true and shown + per-group + "+N" equals the item count at
  0, 1, 9 and 50 items at both sizes. The XSS probe, including hostile names in the "+N more"
  line, renders as literal text.
  Verified 2026-12-17 by privacy-reviewer: pass (exact counts across 0 to 50 items and 1 to 50 apps
  at both sizes; restart re-render; 11 hostile names, nothing injected; no re-fit loop). The bidi
  minor moved to T-017.

- **T-013** — Clear honours `upto`. `POST /api/notifications/clear` accepts an optional int
  `upto` and removes only items with `id <= upto` (in combination with `app` if given), so
  a notification that arrives between the last poll and the clear is not lost. Without
  `upto`, behaviour is unchanged.
  Owner: feed-server. State: done. Depends on: nothing (the contract is already updated).
  Touches: `server.py`.
  Done when: the contract behaviour is verified with curl, and test-runner adds a test (T-014
  or folded into the next test run).
  Notes (2026-12-17, feed-server): `NotificationStore.clear(app=None, upto=None)` filters in
  one pass under the existing lock: an item is removed when it matches `app` (if given) and
  has `id <= upto` (if given). seq still bumps on every clear, even when nothing is removed.
  `_clear` rejects `upto` that is not an int, is a bool, or is negative with 400
  `{"error": "bad upto"}`; missing or null means no limit; 0 is accepted. Validation runs
  before the store is touched, so a 400 does not bump seq. Verified with curl on port 18613
  (temp HOME, BEDSIDE_TOKEN=testtoken, --no-caffeinate): 5 items over A/B, clear upto 3 left
  ids 5 and 4; clear app A upto 7 removed A ids 6 and 5, kept A 8 and all B; clear {} emptied
  the store; upto null bumped seq with nothing removed; true, -1, "5" and 1.5 each gave 400
  bad upto; LAN-IP clear gave 403. Unit suite: Ran 66 tests, OK. Tests for upto are T-016.
  Verified 2026-12-17 by privacy-reviewer: pass (42-case truth table, 0 mismatches; validation;
  400 leaves seq unchanged; LAN 403; concurrent clear loses nothing above upto). The test
  clause was moved to T-016.

- **T-014** — Bulb offline indicator and re-discovery (from the T-011 review). After N
  consecutive failed syncs (for example 3), dim the status dot and show a quiet "Bulb not
  responding". Restart auto-scan, so the bulb is found again if it comes back or changes IP.
  When it answers again, return to normal with no leftover message. Requirement 5: bulb
  control must keep working.
  Owner: screen-builder. State: done (2026-12-18). Depends on: T-011.
  Touches: `web/bulb.js`.
  Also, from the T-011 re-review:
  (a) Bounded power retry. When the follow-up getPilot shows a power state other than the one
  requested and the tap is under about 3 s old, resend `{state: want}` once or twice and
  check again; the message is the final fallback. This covers a lost request packet (the tap
  did nothing) and a cmdFast in flight that lands after an off.
  (b) Failure messages for non-power commands. Show a bulb `error` reply at once ("Bulb
  refused that."), and judge success on the fields actually sent (scene, dimming, temp,
  colour, speed), not only `state`.
  Done when: pointing at a dead IP shows the quiet indicator within about 15 s; when the bulb
  answers again, it clears and controls work without a reload; music sync stops driving
  while the bulb is unreachable; a dropped off packet (simulated) is retried and the bulb
  ends off; a failed scene or speed change shows a message.
  Notes (2026-12-17, screen-builder): web/bulb.js only. Offline: a "failed sync" is a
  getPilot plus one retry 300 ms later (two more when unsure) with no reply at all; any bulb
  reply, including an error or a setPilot answer, resets the count. After a failed sync the
  next check runs 0.5 s later. During music the periodic sync stays paused and a probe
  (getPilot, not reflected) checks liveness instead. At 3 failed syncs: dot loses `ok` (it
  falls back to the existing off colour, which is red), #who reads "Bulb not responding",
  #msg is cleared, power is shown OFF with bulbOn false, and recover() runs rounds 2 s apart:
  getPilot to the last IP, then /api/discover (same mac preferred, else the first bulb).
  On any answer: dot and #who restored, #msg cleared, and a real getPilot decides power.
  Controls stay enabled throughout. (a) When a believed getPilot shows the wrong power
  within 3 s of the tap, {state: want} is resent up to twice without repainting the button;
  the message ("Bulb didn't answer." or "Bulb didn't change.") is the last resort. `want`
  is now cleared once judged, so a later wall-switch change never produces a message.
  (b) A setPilot `error` reply shows "Bulb refused that." at once. A no-reply command is
  judged on the fields sent (sceneId, temp, r/g/b, dimming; speed only while the bulb
  reports one; nothing but power while off or while music runs). Failure messages stay up
  at least 4 s before a routine sync may clear them. cmdFast, startMusic's loop and
  stopMusic are textually unchanged (diffed against HEAD). Verified on the real bulb
  (<bulb LAN IP>), port 18947, harnesses in scratchpad t014/: dead IP indicator at 12.9 s
  and 10.9 s (no music) and 7.8 s and 6.1 s (music); 0 music packets in 5 s while offline,
  15 per 2 s after recovery; recovery at the same IP (discovery stubbed) and through
  discovery both cleared the indicator with an empty #msg, and two taps afterwards matched
  the bulb. Dropped OFF request 8 of 8 and dropped ON 4 of 4 retried and ended right with
  no message; colour packet injected after an OFF during music 6 of 6 ended off. Dropped
  scene, speed and temp requests showed "Bulb didn't answer."; applied-but-reply-lost scene
  and speed showed nothing; refused speed 5 showed "Bulb refused that." at 0.2 s.
  Regressions: rv011/harness.py 18 PASS, 0 FAIL; t011b/harness4.py C 24 taps with 0 bad,
  D now retries (bulb on, no message). 0 JS exceptions in every run. noScroll true at
  1280x800. Bulb restored to on, sceneId 0, temp 3332, dimming 69.
  Review 2026-12-17 (privacy-reviewer): FAIL. Blocker: a bulb that goes silent with 1.5 s
  timeouts (wall switch off, ARP still valid) never showed "Bulb not responding": the 300 ms
  retry landed while a syncAgain getPilot was in flight, the next chain restarted at tries 0,
  and misses stayed at 1 (127.0.0.1 and <router IP>, 0 of 4 runs offline in 45 s). Minor:
  offline dot is red like "no bulb yet"; it should be a dim grey. Observation: 1 of 5
  music double-tap runs showed ON at 3 s with bulbOn false and no message. Back to
  screen-builder.
  Rework (2026-12-17, screen-builder): web/bulb.js and one rule in web/style.css. Offline is
  now counted per getPilot in post(): every unanswered getPilot adds one to `misses`,
  whichever check sent it (sync, its retries, a syncAgain run, probe); any bulb reply to any
  command resets it; at 6 the page goes offline. sync() and probe() only schedule the next
  check 0.5 s after a silent chain (soon()). recover() is unchanged apart from relying on
  post() for heard(). Offline dot gets `.dot.lost` (var(--dim) grey), removed on recovery.
  Observation 3: no persistent cause found. A lost follow-up getPilot reply leaves the
  button ON with bulbOn false for one getPilot timeout (1.5 s) plus the 300 ms retry, so a
  3 s check can land inside that window. The retry then judges it, and if every retry is
  lost the unsure branch shows OFF with a message, so it cannot stay silently. Simulated
  with a dropped follow-up reply after a music double tap: 4 of 4 judged ON by 3 s, no
  message. Verified on the real bulb, port 18973, scratchpad t014r/: silent 127.0.0.1 and
  <router IP> without music offline at 10.8, 12.0, 12.2 and 12.2 s (4 of 4), recovered
  after 1.8 s each; with music offline at 9.4 s (127.0.0.1) and 11.9 s (<router IP>), 0
  music packets in 5 s offline, recovered through discovery after 5.6 s and 24.3 s (the
  server's /api/discover returned [] in 3 of 6 direct calls, so rounds come back empty),
  15 packets per 2 s after recovery; another dead LAN IP offline at 8.1, 10.9 and 12.7 s. h_dt 10 of 10
  PASS at 3 s and 7 s. t014/h_retry.py C1 4/4, C2 2/2, C3 3/3 PASS; D: dropped scene,
  speed and temp show "Bulb didn't answer.", refused speed shows "Bulb refused that." at
  0.2 s, and the applied-but-reply-lost scene and speed set no new message (the text seen
  there is the previous step's message held by the 4 s keepMsg). rv011/harness.py 18 PASS,
  0 FAIL; harness2.py 4 of 4 bulb off at 0.6 s and 3 s with 0 music packets. cmdFast,
  startMusic and stopMusic byte-identical to HEAD. 0 JS exceptions everywhere; noScroll
  true at 1280x800 and 1920x1080 while offline. Screenshot t014r/offline_state.png shows
  the grey dot. Bulb restored to on, sceneId 0, temp 3332, dimming 69.

  Re-review 2026-12-17 (privacy-reviewer): FAIL, one MAJOR. The original blocker is fixed:
  silent IPs go offline at 12-13 s, 4 of 4, recovery takes 1.5-1.8 s, and there were 0 false
  offlines at 30% loss. Everything else passed (music gate, retries, failure messages, grey
  dot, T-011 regressions, frozen music code identical to HEAD).
  MAJOR (bulb.js about line 143): the sync retry chain never stops while offline. When a
  getPilot times out after 1.5 s, the 300 ms retry timer (about line 144) fires while the
  next sync is in flight, sets `syncAgain`, and about line 156 restarts sync at tries 0.
  Neither path checks `offline`, so it runs until the bulb answers: about 56 getPilots a
  minute against about 10 from recover() alone, all night for a bulb switched off at the
  wall. FIX: when `offline` is set, skip the 300 ms retry and the syncAgain restart (unless
  `unsure` still has a tap to judge); or skip arming the retry timer when a syncAgain is
  already queued. Verify with the reviewer's soak harness
  /private/tmp/claude-501/s/757133540835/scratchpad/rr014/h_soak.py (it may be gone): offline
  rate about 10 getPilots a minute.
  The rework-2 changes are UNCOMMITTED in web/bulb.js and web/style.css (`.dot.lost`). Keep
  them; this fix goes on top.
  Rework 3 (2026-12-17, screen-builder): one line in web/bulb.js sync(), line 119:
  `if (offline && !unsure) return;`. While offline, the 300 ms retry and the syncAgain
  restart both re-enter sync() and now stop there, so recover() rounds are the only
  getPilots; a tap made while offline still gets its bounded follow-up (unsure), then
  settles. online() clears `offline` before its sync(), so recovery is unaffected. cmdFast,
  startMusic and stopMusic byte-identical to HEAD; recover(), probe(), soon() and check()
  identical to the rework-2 backup branch. Measured on the real bulb, port 18731, with the
  reviewer's soak scenarios (copy in this run's scratchpad t014c/h_soak3.py), discovery
  stubbed to [] after 2 s like a bulb off at the wall: silent 127.0.0.1 without music
  offline at 12.9 s, then 16 getPilots in 90 s (10.7/min); with music offline at 11.1 s,
  17 in 90 s (11.3/min), 0 music packets; every reply lost after 1.5 s (the reviewer's
  56/min case) offline at 11.7 s, then 10 in 60 s. A power tap while offline showed OFF
  with "Bulb didn't answer." and the rate went back to 11 in 60 s. Recovery through
  discovery 3.8 s, same IP with music 3.8 s, same IP after the dead-reply case 4.1 s
  (slower than rework 2's 1.5-1.8 s because recover() rounds alone now carry it), and two
  taps after each recovery matched the bulb. 30% getPilot loss for 180 s: 0 offline flips,
  max misses 3. Regressions: rv011/harness.py 18 PASS, 0 FAIL; t014/h_retry.py C1 4/4,
  C2 2/2, C3 3/3 PASS, D messages as before; t014r/h_dt_drop.py 4 of 4 PASS at 3 s and 7 s.
  0 JS exceptions and 0 console errors in every run; noScroll true at 1280x800. Bulb left
  as found at the start of this run (on, sceneId 0, white). State stays in-progress.
  Re-review 3 (2026-12-17): started twice and stopped by the orchestrator both times, at the
  user's request (the bulb was being moved, then the user needed the light off). No verdict.
  Restart it from scratch next session with the bulb free to switch. The rework-3 work is
  uncommitted in web/bulb.js and web/style.css and backed up locally on wip/t014.
  Redo on main (2026-12-18, screen-builder): the wip/t014 changes (9f51625, aa8d682 on
  597f329) were applied to the main working tree with `git apply` (clean, no conflicts),
  uncommitted, branch main; wip/t014 untouched. cmdFast, startMusic and stopMusic are
  byte-identical to main, and `grep -rn keepalive web/` is empty. Against wip/t014 the only
  bulb.js change is the second-finding fix below; style.css adds only `.dot.lost`.
  Second finding from T-022 fixed: a new `powerKnown` flag goes false in goOffline() and
  true when sync() reflects a believed getPilot. check() now probes during music only while
  powerKnown is true; otherwise it runs sync(), which reflects. A lost reply after recovery
  is read again through the existing retry and soon() path (one getPilot in flight, back to
  back at worst, about 40 a minute), and 6 misses send the page offline again, so it falls
  back to recover()'s 10 a minute. Nothing new runs while offline.
  False offline under music load: not reachable on a healthy bulb here. Direct to the bulb
  through the test server: 0 of 94 getPilots lost idle, 0 of 284 lost with 904 colour
  sends at 8/s. In the browser, the 5-minute music run below had 61 of 61 probes answered
  (max consecutive misses 0). The threshold was left at 6.
  Verified on the real bulb (<bulb LAN IP>), own server on port 18437 bound to 127.0.0.1
  (pre-fix copy on 18438), headless Brave with --use-mock-keychain and a fake mic,
  harness in this run's scratchpad t014m/py/:
  Second finding: pre-fix code with every getPilot reply lost for 3.4 s after recovery:
  probes answered every 5 s but music never resumed in 60 s (reproduced twice). Fixed code:
  music resumed 4.6 s after recovery (3.4 s window), 3.1 s (2 replies lost), 7.8 s (5
  lost), 20.3 s (8 lost: offline once more, then recovered), 15 sends per 2 s after each.
  Silent IP: 127.0.0.1 offline at 13.8 s without music, 12.6 s with music; dead LAN IP
  7.5 s and 6.2 s; every reply lost 12.7 s and 14.7 s. Grey dot, "Bulb not responding",
  empty #msg each time. Offline getPilot rate: 10/min (127.0.0.1), 11/min (with music),
  13/min (dead LAN IP, which fails fast, so rounds are shorter), 10/min (all lost).
  0 music packets in 60 s offline. Recovery: same IP 0.7 s and 0.9 s; through discovery
  37.9 s and 5.7 s (/api/discover often returns []); after all-lost 2.6 s. With music,
  bulbOn true 0.9 s and 5.7 s after recovery, then 15 sends per 2 s. Two power taps after
  each recovery matched the bulb, no message (8 of 8). A silent tap while offline (setPilot
  and every getPilot lost) showed OFF with "Bulb didn't answer." at 6.7 s and stayed
  offline, then 11 getPilots in 60 s.
  Power retry: dropped OFF 3 of 3 and dropped ON 3 of 3 ended right, no message. A colour
  packet sent together with the OFF during music: 5 of 5 ended off with 0 music packets.
  Failure messages: dropped scene, speed and temp each showed "Bulb didn't answer.";
  refused speed showed "Bulb refused that." at 0.18 s; scene or speed applied with its
  reply lost set no message; applied scene and temp set none.
  T-011 regressions: 31 of 31 PASS. Off/on x3, off during a scene, external off and on seen
  at 3.7 s and 4.7 s, dimming, temp, colour, warm preset, held slider kept and followed
  after release. With music: off tap 4 of 4, two of them with the reply lost; bulb off at
  0.6 s and 3 s with 0 packets after the tap, then back on within 1.4 s; double tap 5 of 5;
  stopMusic settled to 3000 K at 60%.
  5-minute music run: 151 two-second windows, 15 sends in every one (min 15, max 15), 2280
  sent, 2280 ok, 0 failed, 20 distinct bulb colours in 30 direct reads, 0 offline flips.
  0 JS exceptions in every run. The only console error is a 404 for favicon.ico.
  noScroll true while offline at 1280x800 and 1920x1080 (screenshots in t014m/).
  Open edge, not fixed (outside this task): with the colour packet sent only after the
  OFF's reply, so it races the follow-up getPilot, 4 of 5 ended off. In the fifth, the
  follow-up read the bulb before the packet woke it. The page then showed OFF with no
  message while the bulb was on. With music on, probes do not reflect, so this stays until
  music stops. Without music, the 5 s sync corrects it.
  Run incident: an early harness run crashed and left a headless page with music on, driving
  the bulb from about 12:50 to 13:01. Two FAILs taken in that window were discarded and
  every scenario was rerun after it was killed. The harness now always closes its browser.
  Bulb before: on, r 42, g 0, b 0, dimming 28, sceneId 0. Restored to exactly that and read
  back twice. Both test servers stopped. The user's server on 8099 was not contacted.
  Review 2026-12-18 (privacy-reviewer): PASS, with the user's permission to use the real
  bulb. cmdFast, startMusic, stopMusic, reflect, showPower and paintPower byte-identical to
  HEAD; vs wip/t014 only the powerKnown lines and the dropped keepalive differ; keepalive
  grep empty. Reviewer's own 330 s real-bulb music soak: 165 two-second windows, 15 sends in
  every one, 2477 sent and 2477 ok, 66 of 66 liveness getPilots answered (max misses 0),
  0 offline flips, 0 JS exceptions, 14 distinct colours in 17 direct reads. powerKnown:
  music resumed 4.7 s after recovery with 3 replies lost; with 8 lost, offline again at 9 s
  and back at 20.2 s; all lost for 70 s: about 40/min for 9 s, then 11 getPilots and 0 music
  packets in 60 s. Silent 127.0.0.1 offline at 12.0 s (music) and 12.7 s; grey dot, "Bulb
  not responding", empty #msg; recovery 0.7 s and 6.3 s. Power retry, failure messages and
  T-011 regressions hold. Never-leak: only innerHTML is the constant scene list; no logging,
  storage or new hosts; Host evil.com 403. Ran 162, OK. Bulb restored and read back twice.
  The edge case above is pre-existing T-011 behaviour, not a blocker: filed as T-029.
  State: done (2026-12-18).

## Milestone 3 — Phone and launch

- **T-006** — Research the free Android forwarder that can POST JSON with a custom header,
  and pick one (candidates: MacroDroid, a dedicated notification-forwarder app, ntfy).
  Owner: forwarder-researcher. State: done. Depends on: nothing.
  Touches: nothing (report only).
  Notes (2026-12-17): Recommendation: MacroDroid, free tier (5-macro limit; this needs 1).
  Trigger: Notification Received, any app except MacroDroid, ignore ongoing. Constraint:
  connected to the home WiFi. The body is built as a local dictionary `n` (app =
  `{not_app_name}`, title = `{not_title}`, body = `{notification}`) and sent as `{lvjson=n}`,
  so JSON escaping is handled; raw magic text in a hand-written JSON string is not
  documented as escaped. The HTTP Request action supports the `X-Bedside-Token` header.
  Runner-up: SmsForwarder (sideloaded, Umeng analytics, extra permissions). Ruled out: ntfy
  (it has no notification listener), Message487 (HTTPS only), small GitHub forwarders (no
  releases). Unverified: whether MacroDroid allows cleartext HTTP to a LAN IP, so test it
  first in T-007/T-009. Risks: battery optimisation, Android 15+ hiding OTP text, Android
  16 empty group-summary posts.
  Done when: the report names one app, gives the exact variables or fields that map to
  app, title and body, confirms it works on the free tier, and says whether it can send
  the `X-Bedside-Token` header.

- **T-007** — Phone setup guide `docs/05-phone-setup.md`, written from the T-006 findings:
  install the app, set the URL and token, run a test POST, and fix the firewall prompt.
  Owner: orchestrator. State: done (2026-12-18). Depends on: T-006, T-002.
  Notes (2026-12-17): drafted in docs/05-phone-setup.md, covering the main macro, the heartbeat
  macro (2b), leaving and coming back, and the DHCP reservation. Finalise during T-009 once
  MacroDroid cleartext HTTP is confirmed on the real phone.

- **T-008** — `run.sh` launcher. It starts server.py (or reuses a running one), waits for
  the port, and opens Brave with `--app=http://127.0.0.1:8099`, `--kiosk` and
  `--user-data-dir=~/.config/bedside-dash/browser-profile`. When Brave exits, it stops the
  server only if it started it.
  Owner: feed-server. State: done. Depends on: T-002.
  Touches: `run.sh`.
  Done when: running `./run.sh` from a cold start opens the dashboard full screen with no
  clicks, and quitting Brave leaves no stray server process.
  Notes (feed-server, 2026-12-17): run.sh written, executable, bash 3.2 safe. Port from `PORT`
  (default 8099); `--port` in the args is refused (rc 2) so the poll and the server can't
  disagree; other args go to server.py. Reuse = curl 200 on `http://127.0.0.1:$PORT/`.
  Otherwise server.py runs in the background with output on the terminal (no log file), polled
  every 0.25 s for about 10 s; an early exit or a timeout prints an error and exits 1. Brave is
  started in the background and waited on, so INT/TERM run the trap at once; the EXIT trap
  stops Brave (TERM, KILL after 5 s) and the server only if run.sh started it. Brave's own
  stderr goes to /dev/null. `BRAVE` env overrides the binary; when it is missing, the URL is
  printed and the server is kept until Ctrl-C. `--autoplay-policy` left out: bulb.js creates
  the AudioContext inside the music button's click, so it is not needed.
  Verified on port 18731 with a temp HOME each run: cold start (own Brave pid, still alive
  after 3 s with the user's Brave open, curl 200, rc 0 after Brave quit, nothing left), reuse
  (no second server, my server still up afterwards), `nc -lk` on the port (Errno 48, rc 1 in
  0 s), `--bind <LAN ip>` (timeout message, rc 1, server stopped), Brave missing (message,
  rc 130 on Ctrl-C), SIGINT with caffeinate on (rc 130; server, Brave and its
  `caffeinate -w` gone), TERM (rc 143). LAN IP gets 403 on `/` and 401 on `/api/notify`
  without a token. Test caveat: with a temp HOME there is no login keychain, so Brave raised a
  SecurityAgent keychain dialog and ignored SIGTERM. Later runs used a scratch wrapper that adds
  `--use-mock-keychain`. With the real HOME the existing "Brave Safe Storage" item applies.
  Plain `nc -l` is one-shot: run.sh's probe uses up its only connection, and the server then
  binds the free port.
  Verified 2026-12-17 by privacy-reviewer: pass (cold start, SIGINT, TERM, HUP and missing Brave
  all clean; token never in a file or argv; bash 3.2 OK). Four minors moved to T-015.

- **T-015** — run.sh hardening from the T-008 review.
  (a) If Brave exits within about 2 s (a stale instance on the dedicated profile took the
  URL), print a clear warning and keep the server running, or detect the profile's
  SingletonLock before launching.
  (b) The reuse check probes something specific to bedside-dash (200 on `/web/feed.js`), not
  just `/`.
  (c) Refuse abbreviated `--port` forms (`--p`, `--po`, `--por`, and their `=` forms).
  (d) Ignore INT and TERM during cleanup (`trap '' INT TERM`), so a second Ctrl-C can't
  orphan the server.
  Owner: feed-server. State: done. Depends on: T-008.
  Touches: `run.sh`.
  Done when: each case is reproduced before and fixed after, and the cold start and clean
  exit still pass.
  Notes (feed-server, 2026-12-17): Only run.sh changed. (a) uses pre-launch detection:
  `profile_owner()` reads the SingletonLock symlink. It counts the lock only when the pid
  is alive and its argv carries our `--user-data-dir`. If it finds one, run.sh still runs
  Brave to hand over the URL, then keeps its own server up until Ctrl-C. A reused server
  is left alone. A stale lock with a dead pid starts a normal kiosk. (b) `up()` probes
  `/web/feed.js`. A foreign server answering 200 on `/` now ends in the existing "did not
  answer within 10 s" path with rc 1. It does not fail fast, because server.py's 0.0.0.0
  bind succeeds next to a 127.0.0.1 listener. (c) `--p`, `--po`, `--por`, `--port` and
  their `=` forms all give rc 2. (d) cleanup starts with `trap '' INT TERM` and a CLEANED
  guard. The INT and TERM handlers also ignore repeats before they exit. Before the fix,
  each case was reproduced: (a) rc 0 after 0 s with no server, (b) the foreign server was
  reused, (c) six forms reached server.py and timed out, (d) a second group SIGINT
  orphaned the server and the browser. After the fix, all four pass. The cold start, the
  cold start with a stale lock, the SIGINT run with caffeinate and the reuse of a real
  server are all clean, and nothing is left running. Harnesses:
  /private/tmp/claude-501/s/757133540835/scratchpad/t015/h_*.sh.
  Verified 2026-12-17 by privacy-reviewer: pass, no findings (all four cases fail on HEAD and pass
  now; cold start, stale lock, SIGINT and missing Brave clean; token never in argv or a file).

- **T-016** — Tests for clear `upto` (T-013) and the LAN drain cap. A LAN POST with a
  Content-Length well above `LAN_DRAIN` gets 401 or 413, and the server closes without reading
  much more than `LAN_DRAIN`. Clear with `upto` keeps newer items, with and without `app`, and
  clear without `upto` is unchanged.
  Owner: test-runner. State: done. Depends on: T-013.
  Touches: `tests/test_server.py`.
  Done when: the suite passes, and the new tests fail against mutants without `upto` handling
  and without the LAN drain cap.
  Notes (2026-12-17, test-runner): 16 new tests, suite Ran 82, OK, no skips. Classes:
  NotificationStoreUptoTests (store, 6) and ClearUptoRouteTests (HTTP, 6) cover upto without
  app, with app (other apps and newer items survive), inclusive boundary, upto 0 (nothing
  removed, seq bumps), null or missing upto unchanged, a late item surviving a clear, and
  400 `{"error": "bad upto"}` with no seq change for true, false, -1, "5", 1.5, {"n": 1} and
  [3], with and without app. LanDrainTests (2, LAN IP, skip if none) stream a 5 MB body and
  assert 413 (token) or 401/413 (no token), a reset, and at most 20 KiB + 128 KiB sent. Both
  ends use 16 KiB socket buffers so the count is stable (real about 40-57 KB, 1 MiB cap about
  1.07 MB). LoopbackDrainTests (2) send 512 KiB on loopback and require a clean 413/401 with a
  FIN, no reset. Mutants in scratchpad/t016mut: store ignores upto 9 failures, route drops
  upto 5, `<` for `<=` 6, LAN_DRAIN = 1 MiB 2, _drain always LOCAL_DRAIN 2, loopback given
  LAN_DRAIN 2. The new drain and upto classes passed 25 of 25 repeat runs on the real server.
  Verified 2026-12-17 by privacy-reviewer: pass (82 tests; 5 normal runs and 3 under CPU load all
  OK; mutants caught). Accepted limitation: LanDrainTests catches the 1 MiB regression but not a
  cap of about 64 KiB, because tightening it needs fragile socket-buffer tuning. The comment at
  about line 1489 overstates the measured range (measured 24-98 KB); fix it next time tests/ is
  touched.

- **T-017** — Bidi isolation for app names (from the T-012 review). A name containing U+202E
  (RLO) visually reverses the rest of the "+N more" line, counts included, and the `.feed-app`
  header has the same problem. Wrap each name in U+2068 and U+2069 (FSI/PDI) in the more-line
  builder, and set `unicode-bidi: isolate` on `.feed-app` and on any other element showing an
  item field next to app-controlled text.
  Owner: screen-builder. State: done. Depends on: T-012.
  Touches: `web/feed.js`, `web/style.css`.
  Done when: with the app name "\u202eMail" ahead of 12 hidden apps, the more line reads
  correctly with the right counts, and the header shows the group count unreversed.
  Notes (2026-12-17, screen-builder): `feed.js` gains `isoApp(app)`, which returns the display
  name wrapped in U+2068 ... U+2069 after stripping any U+2066-U+2069 already in the name (a
  stray PDI in the name would otherwise close the isolate early). It is used for the names in
  the bottom "+N more from ..." line and in the per-group "+k more from <app>" line. All text
  still goes in via textContent. `style.css` sets `unicode-bidi: isolate` on `.feed-app`,
  `.feed-title` and `.feed-body`. Verified on port 18717 with a temp HOME, made-up items
  (app "\u202eMail" ahead of Old0..Old11, a "\u202eChat 1" group of 4, Hebrew and Arabic
  apps): the more line reads "+13 more from liaM, Old11, Old10 and 10 others" at 1280x800 and
  1920x1080, its visual x order (+, more, from, names, and, others; digit 1 left of 3) is
  correct, the hidden count equals total minus shown, the "\u202eChat 1" header shows count 4
  to the right of the name, noScroll holds, and Hebrew/Arabic names render naturally. Also
  checked a name "\u2069\u202eMail": same correct line. Screenshots:
  /private/tmp/claude-501/s/757133540835/scratchpad/t017-*.png.
  Review 2026-12-17: fail. MAJOR: paragraph and line separators (U+2029, U+0085) and C0
  separators (U+001C, U+001D, U+001E) end the FSI...PDI isolate in Brave, so with hidden apps
  "Extra" and "Mail\u202e" the bottom line rendered as "+17 more from Filler0, Mail srehto 21
  dna Extra ,". Fix asked for: one display-name sanitiser for every displayed app name
  (bottom more line, group more line, .feed-app header) stripping U+202A-U+202E,
  U+2066-U+2069, U+200E, U+200F, U+061C, U+2028, U+2029, U+0085, C0, U+007F and C1, then
  trim, then FSI...PDI where inline. MINOR: a name made only of controls showed blank; fall
  back to "Unknown app" after sanitising. Raw name stays for grouping and Clear.
  Rework notes (2026-12-17, screen-builder): `feed.js` now has one display sanitiser,
  `displayApp(app)`. It removes every character in `UNSAFE_NAME_CHARS` (U+0000-U+001F,
  U+007F-U+009F, U+061C, U+200E, U+200F, U+2028-U+202E, U+2066-U+2069), trims, and falls back
  to "Unknown app" when nothing is left. `isoApp(app)` wraps `displayApp(app)` in FSI...PDI.
  The .feed-app header uses `displayApp`, and both more lines use `isoApp`. Grouping, pending
  hides and Clear still use the raw `it.app` / `g.app`. `style.css` is unchanged. A node
  check over every code point found 0 differences between the regex and the specified set.
  Verified with the reviewer harness (rv017/run.sh, port 18741, temp HOME). Before the fix,
  hidden apps ["Extra", "Mail" + X + U+202E] for X in U+2029, U+0085, U+001C, U+001D, U+001E
  reproduced the reversal at both sizes, e.g. "+17 more from Filler0, Mail<2029>srehto 21 dna
  Extra ," at 1280x800 and "+14 more from Mail<1e>srehto 11 dna Old11 ,Extra ," at 1920x1080.
  After the fix, all 10 runs read "+17 more from Filler0, Mail, Extra and 12 others"
  (1280x800) or "+14 more from Mail, Extra, Old11 and 11 others" (1920x1080), with countOk,
  groupOk and noScroll true and 0 JS exceptions. Also passing: the original "\u202eMail"
  (+16, correct visual order); a visible group "Chat\u2029\u202e 1" shows a header of
  "Chat 1" with the count 5 to its right; the names "\u202e", "\u2069", "\u2066\u2069" and
  " \u2068 " each show "Unknown app" in the bottom line, the header and the group more line;
  Hebrew and Arabic names render naturally at both sizes. Screenshots:
  /private/tmp/claude-501/s/757133540835/scratchpad/t017b-*.png.
  Re-review 2026-12-17 (privacy-reviewer): PASS (14 separator variants, remaining Cf characters,
  surrogates, long RLO names and de-duplication: order and counts always correct). Accepted
  limitation: a name made only of zero-width or Cf characters (U+200B and similar) shows blank
  instead of "Unknown app". Android app labels can't realistically be that, and counts stay
  correct.

- **T-018** — Server side of "phone last seen" (requested by the user 2026-12-17). Track
  `phone_seen` (the time of the last valid-token POST /api/notify, including duplicates,
  ignored empties and pings) and return it in GET /api/notifications without bumping `seq`.
  Accept `{"ping": true}` as a heartbeat that stores nothing and replies
  `{"ok": true, "ping": true}`. Contract: [[02-architecture]].
  Owner: feed-server. State: done. Depends on: nothing.
  Touches: `server.py`.
  Done when: curl shows phone_seen null at start, set after a ping, set after a notify; a
  ping stores no item and doesn't bump seq; a bad token doesn't update it; LAN rules are
  unchanged; the existing suite still passes.
  Notes (feed-server, 2026-12-17): NotificationStore gains `_phone_seen`, `touch()` (sets it
  from `clock()` under the store lock, leaves seq alone) and a `phone_seen` property.
  `store.list()` keeps its {seq, items} shape; the new `_feed` handler adds `phone_seen` to the
  HTTP reply. `_notify` calls `touch()` right after the token check and `_read_json`, so 401,
  400 and 413 never update it, then answers `{"ok": true, "ping": true}` when
  `req.get("ping") is True`. Curl on port 18457 (temp HOME, BEDSIDE_TOKEN=testtoken, LAN IP):
  null at start; LAN ping set it with seq 0 and no items; notify, duplicate and empty each
  moved it; bad token, bad JSON, `[1]` and a 20000-byte body left it unchanged;
  `{"ping":"true","app":"B","title":"t2"}` stored id 2; `{"ping":"true"}` and `{"ping":1}`
  replied ignored; `{"ping":true,"title":...}` stored nothing; LAN GET 403. Unit suite: Ran 82,
  FAILED (failures=1): `FeedRouteTests.test_empty_feed_shape` asserts the HTTP reply keys are
  exactly {seq, items}, which the updated contract now contradicts. tests/ is outside my scope;
  that assertion needs `phone_seen` added (fits T-020).
  Review 2026-12-17 (privacy-reviewer): PASS, no findings. NOT YET COMMITTED: it waits for T-020,
  because tests/test_server.py:672 (test_empty_feed_shape) asserts the old key set and fails
  until T-020 updates it. Commit server.py and tests together.
  Committed 2026-12-17 together with T-020.

- **T-019** — Dashboard "phone last seen" line. A dim, quiet line in the feed header, for
  example "phone · 4m ago", and "phone not seen yet" when null. Past 45 minutes, show it
  slightly stronger but still calm (no red, no animation): with a 15-minute heartbeat, a gap
  that long means the phone is away, off WiFi, or posting to a stale IP. Refresh the
  relative time without refetching.
  Owner: screen-builder. State: done (2026-12-18). Depends on: T-018. (Originally
  after T-014; reordered 2026-12-18 because T-014 left the working tree, so style.css is at
  HEAD and T-014 rebases on T-019 instead.)
  Touches: `web/feed.js`, `web/index.html` (feed header), `web/style.css`.
  Done when: the line shows the right relative time from phone_seen, the null state reads
  correctly, the stale state appears past 45 minutes (simulated), and noScroll and existing
  feed behaviour are unchanged.
  Notes (2026-12-18, screen-builder): #feed-phone span in .feed-head (web/index.html) shows
  "phone · just now", "Nm ago", "Nh ago" or "Nd ago" from phone_seen, or "phone not seen yet"
  when null; hidden if the field is missing or not a number. textContent only. web/feed.js
  reads phone_seen on every good poll, outside the seq re-render check, and re-renders it from
  the existing 30 s refreshTimes timer and on visibilitychange, so it ages with no fetch. Past
  45 minutes (age > 2700 s) it gains .away and goes from --dim to --muted; no red, no
  animation. A future phone_seen is clamped to "just now". web/style.css adds .feed-phone,
  right-aligned before Clear all; no existing rule edited. post() and keepalive untouched.
  Verified in headless Brave against a temp-HOME loopback server with Date.now faked: null;
  just now; 1m to 59m; 1h, 3h, 2d; skew -5, -30, -300 s; 2700 s not away, 2701 s away;
  refresh with polls blocked (1m to 48m, turned away). Feed geometry at 1280x800 and
  1920x1080 matched a HEAD baseline; noScroll true. Dismiss, clear-group, clear-all with upto
  and polling all worked. A fetch guard allowed only getPilot to /api/cmd; nothing blocked.
  0 JS exceptions. Ran 102, OK.
  Review 2026-12-18 (privacy-reviewer): PASS, no findings. Ran 102, OK. Boundaries, bad values
  (markup strings, NaN-ish, missing), calm away state, refresh without refetch, feed actions,
  network surface and noScroll at both sizes all checked independently.

- **T-020** — Tests for ping and phone_seen.
  Owner: test-runner. State: done. Depends on: T-018.
  Touches: `tests/test_server.py`.
  Done when: tests cover the null initial value, updates on notify, duplicate, ignored and
  ping, no update on a bad token or a LAN 403, seq unchanged by ping, and no item stored by
  ping. Each fails against a mutant.
  Notes (test-runner, 2026-12-17): `FeedRouteTests.test_empty_feed_shape` now expects keys
  {seq, items, phone_seen} and phone_seen None (contract change from T-018). New classes
  `PhoneSeenTests` (17 tests, store swapped for one on a FakeClock) and `PhoneSeenLanTests`
  (3 tests, skip without a LAN IP). They cover: null at start; exact clock value on a stored
  notify, duplicate, ignored empty, header ping and query-token ping, rising across all four;
  wall-clock float on the default store; no change on missing, wrong, empty or bad query
  token, bad JSON, a JSON array, 413 and 413 with a bad token, from null and from a set value;
  no change from loopback GET, dismiss or clear; ping replies exactly {"ok": true, "ping":
  true}, stores nothing, keeps seq (also with items present), ignores app/title/body and
  leaves no dedupe key; "true", 1, 1.0, "yes", false, null, [true] and {"v": true} are
  normal bodies; LAN ping works, LAN ping with no or bad token is 401 and leaves it alone,
  LAN GET 403 leaves it alone. Full suite: Ran 102, OK (LAN tests ran, not skipped).
  Mutants (copies under /private/tmp/claude-501/s/757133540835/scratchpad/t020mut/, built by
  make.py there; real server.py untouched), failures out of 102: a_no_touch 25,
  b1_ping_bumps_seq 4, b2_ping_stores_item 5, b3_no_ping_branch 8, c1_truthy_ping 9,
  c2_eq_true_ping (`== True`, which 1 and 1.0 satisfy) 4, d_touch_before_token 23,
  e_touch_before_read_json 10, f_touch_on_every_request 49. Every one of the 20 new tests
  fails against at least one mutant.
  Review 2026-12-17 (privacy-reviewer): PASS, no findings. 102 of 102 OK three times and once
  under CPU load, 0 skips; the c2 mutant re-run and 3 new mutants were all caught; the
  line-672 change matches the contract and is stricter. Committed with T-018.

- **T-021** — Keyboard full screen (requested by the user 2026-12-17). Option+F toggles full
  screen through the same path as the #fs button (enter if not full screen, exit if it is). Esc
  returns to normal (browsers already do this for Fullscreen API mode; a keydown fallback calls
  exitFullscreen when the page still gets the key). Match on `e.code === "KeyF"` with
  `altKey`, since Option+F on macOS gives `e.key` "ƒ". Ignore it when Cmd, Ctrl or Shift is
  also held, on auto-repeat, and when focus is in a field that types text: a textarea, a
  contenteditable, or an input of type text, search, email, url, tel, password or number
  (amended 2026-12-17 by the orchestrator: sliders, colour, select, checkbox, radio and
  buttons do not block it, so it works after dragging a slider). Plain F does nothing. Known
  limit: under run.sh the window is a Brave `--kiosk` window, which Fullscreen API exit does
  not leave; only Cmd+Q does.
  Owner: screen-builder. State: done. Depends on: nothing.
  Touches: `web/shell.js` only.
  Done when: Option+F enters and leaves full screen in a normal Brave window, Esc leaves it,
  the #fs button label stays in sync, typing in a text field is unaffected, and plain F,
  Cmd+F and Ctrl+F do nothing new.
  Notes (2026-12-17, screen-builder): The #fs onclick body became toggleFullscreen(); the
  button and a new document keydown listener both call it. preventDefault when handled.
  Verified in headless Brave at 1280x800, 0 JS exceptions, noScroll true. Real CDP key events
  entered and left real full screen with Option+F (also with focus on the #dim slider),
  Escape left it, the #fs label stayed in sync, and plain F, Cmd+F and Ctrl+F did nothing.
  33 synthetic-event checks with stubbed fullscreen functions passed (each modifier combo,
  auto-repeat, every blocked and allowed input type, select, textarea, contenteditable, both
  #fs click paths, label sync). Not tested in a windowed Brave or the run.sh kiosk window.
  Review 2026-12-17 (privacy-reviewer): PASS. One MINOR on this entry's wording about select,
  fixed above. 102 tests OK. Committed b3c2c05.

- **T-022** — Music sync stops after about a minute (user-reported 2026-12-17). Cause, found
  by the orchestrator with a headless probe (fake mic, colour sends pointed at 127.0.0.1, fetch
  wrapped to count): cmdFast in web/bulb.js used `fetch(..., {keepalive: true})`. Brave keeps a
  64 KB budget for keepalive request bodies and did not free it here, so after 694 sends
  (about 95 bytes each) every cmdFast failed with "TypeError: Failed to fetch", silently, while
  the loop, the visualizer and bulbOn all stayed live. With keepalive stripped, 901 of 901 sends
  succeeded over 120 s. Probe: scratchpad t022/cdp_probe.py and setup.js (this session).
  Fix: drop `keepalive: true` from cmdFast. HOTFIX APPLIED UNCOMMITTED in the working tree on
  2026-12-17 so the user could use music sync that night; not yet built or reviewed through
  the normal path. The working tree is otherwise at HEAD: the T-014 rework-3 files were swapped
  out for the night and live on the local wip/t014 branch (aa8d682), which still has the
  keepalive bug.
  Owner: screen-builder. State: done (2026-12-18). Depends on: nothing.
  Touches: `web/bulb.js` (cmdFast only). This amends the "cmdFast byte-identical" rule from
  T-011/T-014: cmdFast changes by exactly this one property.
  Done when: a 3-minute music run sends without a single failed fetch (headless probe), a real
  run with the bulb keeps changing colour past 3 minutes, and no other line of bulb.js moves.
  Then T-014 must be rebased on it (the same one-line change applied on wip/t014).
  Also check: web/feed.js uses keepalive on one fetch (around line 315); confirm it is a
  one-off and cannot hit the same budget.
  Second, separate finding for T-014 (from the same night): with the rework-3 code, music
  stopped after a while because probe() misses during music can trip goOffline(), and after
  recovery only one getPilot re-reads power; if that reply is lost, check() only probes while
  music runs and probes never reflect, so bulbOn stays false. Unconfirmed: the keepalive bug
  could explain the same symptom. Re-test T-014 with music for 5+ minutes after T-022 lands.

  Notes (2026-12-18, screen-builder): Confirmed the hotfix is correct and the only change
  (`keepalive: true` removed from cmdFast). Keeping keepalive and reading the reply also works
  (1366 of 1366 over 180 s), but dropping it is smaller and removes the 64 KB in-flight cap.
  Headless probe, fake mic, colour sends forced to 127.0.0.1 with a guard refusing any setPilot
  elsewhere (0 blocked), 180 s each: with the fix 1374 sent, 1374 ok, 0 rejected; HEAD 1364
  sent, 695 ok, 669 rejected, first failure at 96 s after 696 sends. The budget is per page and
  released only when the reply is read: sequential 112-byte keepalive POSTs failed at request
  585 (about 64 KB) when replies were never read; 800 of 800 passed when read. feed.js post()
  shares the budget (see T-023). Still open: rebase the same line onto wip/t014.
  Real-bulb check: the user ran the hotfix on their own page on 2026-12-17/18; the server kept
  sending colour in 44 of 45 two-second windows over 90 s, well past the old cutoff.
  Review 2026-12-18 (privacy-reviewer): PASS on the code. One-line diff confirmed; with the fix
  1426 of 1426 sends over 190 s, 0 keepalive; HEAD 696 ok then all failed from 93 s. Unload,
  stopMusic and T-011 invariants unaffected. Ran 102, OK. Real-bulb clause: evidenced by the
  user's own use (continuous sending in a 90 s window measured after several minutes of
  running), and on 2026-12-18 by a formal one: after the user restarted the server, it sent
  colour in 90 of 90 two-second windows over 180 s on the real bulb. Clause met.
  The reviewer's feed.js finding is T-023.

- **T-023** — Drop keepalive from feed.js post() (dismiss and clear), found in T-022. post()
  uses `keepalive: true` and never reads the reply, so each dismiss or clear holds 8 to 25 bytes
  of the page's 64 KB keepalive budget for the life of the page; on HEAD, after music had
  exhausted the budget, 31 of 40 dismisses and a clear-all failed silently while the UI showed
  them done. Fix: remove `keepalive: true` from post() (a live-page click gains nothing from it).
  Owner: screen-builder. State: done (2026-12-18). Depends on: T-019 committed (same file).
  Touches: `web/feed.js` (post() only).
  Done when: dismiss and clear work after a long music run in the headless probe, and no other
  line of feed.js moves. Afterwards `grep -n keepalive web/` returns nothing.
  Notes (2026-12-18, screen-builder): removed `keepalive: true` from post(); no other line
  moved; `grep -rn keepalive web/` is empty. Discriminating probe (budget spent right before
  each click): fix 10/10 dismisses and clear-all ok, server 15 to 0; HEAD 9/10 dismisses and
  clear-all failed, server kept 14. After 130 s of music, 40 dismisses and clear-all all 200.
  Review 2026-12-18 (privacy-reviewer): PASS. Reran the discriminating test (same result);
  4,000 Clear all clicks left the full budget on the fix and used most of it on HEAD; a
  forced failed dismiss reappears on the next poll as before. Ran 145, OK (incl. T-025).

- **T-024** — Plain-text notify body (requested 2026-12-18 so the MacroDroid macro can be
  generated as a file instead of hand-built). POST /api/notify with a Content-Type starting
  with `text/plain` (any parameters, case-insensitive) is parsed as lines instead of JSON:
  normalise CRLF and CR to LF, decode UTF-8 with errors="replace"; line 1 is app, line 2 is
  title, everything after the second newline is body (it may contain newlines). Missing lines
  are "". The parsed fields then go through the exact same path as the JSON fields:
  normalize() limits, empty title-and-body ignored, dedupe, phone_seen touched, same reply
  shape. Token, LAN guard, MAX_BODY/413 and drain rules are unchanged and still checked
  before the body is read. Any other Content-Type (or none) keeps today's JSON parsing, so
  existing clients and the ping `{"ping": true}` are unaffected; a text body cannot be a ping.
  Never echo body content in a reply or log. Why lines: MacroDroid inserts magic text into a
  body unescaped, so a quote or line break in a notification breaks a hand-written JSON body,
  and its dictionary/JSON-encoding steps cannot be generated reliably from outside the app.
  Known limit: a title containing a line break shifts the rest into body.
  Owner: feed-server. State: done (2026-12-18). Depends on: nothing.
  Touches: `server.py` only.
  Done when: curl with text/plain stores the right app/title/body (including a body with
  newlines and quotes, CRLF input, one-line and two-line bodies, non-UTF-8 bytes), JSON
  behaviour and every existing test are unchanged, and T-025's tests pass.
  Notes 2026-12-18 (feed-server): `_read_json` split into `_read_raw` (length checks, 400
  bad length, 413, read) plus the JSON parse; new `_is_text` and `_read_text` build an
  {app, title, body} dict that goes through the unchanged normalize/empty/dedupe/touch/reply
  path in `_notify`. The ping check is skipped for text bodies. Token check still runs first,
  and 413 still fires from Content-Length alone. Verified with curl on a 127.0.0.1 test server
  (made-up text): all listed cases stored the expected fields; a one-line body and a text
  `{"ping": true}` both reply ignored; JSON items, bad JSON 400 and JSON ping unchanged; server
  output stayed silent. Existing suite: 102 tests OK (no T-025 tests present at the time).
  LAN 403 not re-tested from the LAN IP because this run was bound to 127.0.0.1 as instructed;
  the guard code was not touched.

- **T-025** — Tests for T-024. Owner: test-runner. State: done (2026-12-18). Depends on: T-024.
  Touches: `tests/test_server.py`.
  Done when: tests cover each T-024 rule (content-type matching incl. charset and case, the
  line split, CRLF/CR, missing lines, newlines and quotes in body, undecodable bytes, limits,
  empty ignored, dedupe, phone_seen, token and 401 before parsing, 413 before parsing, LAN
  403 unchanged, a text body "{\"ping\": true}" is stored or ignored as text, never a ping,
  JSON path unchanged) and each new test fails against at least one mutant.
  Notes 2026-12-18 (test-runner): added 43 tests in 7 TextNotify* classes in
  tests/test_server.py, written from the T-024 spec. Full suite on server.py with T-024:
  Ran 145 tests, OK, 0 skipped. 34 mutants of server.py were built in a scratch dir (the
  real file was not edited). Every new test fails against at least one of them. One
  mutant (missing lines padded with None) is equivalent, because normalize() maps None to
  "". Spec readings the tests enforce: a one-line text body of {"ping": true} is an
  ignored empty item (reply {"ok": true, "ignored": true}, seq unchanged, phone_seen
  updated), not stored and not a ping. Lines are not stripped, so a trailing newline stays
  in body. A charset parameter does not change the UTF-8 decode. CR followed by CRLF counts
  as two breaks. Not tested because the spec is unclear: whether a type such as
  "text/plainx" counts as "starting with text/plain".
  Review 2026-12-18 (privacy-reviewer, T-024 and T-025 together): PASS. 401 and 413 decided
  before any body byte (raw-socket probes); no echo, no logging, no disk writes; hostile
  bodies (16 KiB of LF or CR, 8190 CRLFs, NULs, invalid UTF-8, 40 concurrent posts) handled;
  JSON, ping, dismiss and clear unchanged. 19 reviewer mutants: 18 caught, 1 equivalent.
  Ran 145, OK three times and once under 8-core load. MINOR filed as T-027.

- **T-027** — Chunked text/plain notify is silently ignored (MINOR from the T-024 review). A
  text/plain POST with no Content-Length (chunked) gets 200 {"ok": true, "ignored": true},
  body unread, phone_seen updated; the same request as JSON gets 400. Fix: 411 (or 400) when
  a text body has no Content-Length. Unlikely in practice (MacroDroid's OkHttp sends a length
  for string bodies). Owner: feed-server, tests by test-runner. State: done (2026-12-18).
  Touches: `server.py`, `tests/test_server.py`.
  Notes (2026-12-18, feed-server): server.py _notify (lines 483-488): after the token check,
  a text/plain notify with no Content-Length header or with any Transfer-Encoding header
  raises BadRequest(411, "length required") before reading, with _body_left zeroed so
  _drain never reads the chunked body. store.touch() is not reached. JSON notify and the
  other routes are unchanged. Unittest: Ran 145, OK. Curl on a throwaway 127.0.0.1 server:
  chunked text with no token 401, with token 411, CL plus TE 411, phone_seen unchanged
  after a 411 (both null and non-null), chunked JSON still 400, text with CL 200,
  ping/dismiss/clear 200. Contract: 411 added to docs/02-architecture.md by the
  orchestrator the same day. Tests by test-runner (below).
  Notes (2026-12-18, test-runner): 16 tests added in tests/test_server.py, class
  TextNotifyLengthRequiredTests (FakeClock store, 127.0.0.1 on port 0). Raw-socket helper
  sends headers only and reads one full reply without half-closing, so a server that waited
  for the body would time out; any chunk body is sent only after the reply is read. Covers:
  chunked text 411 (three content types, token in header or query), any Transfer-Encoding
  411, CL plus TE 411, no CL and no TE 411 (open and half-closed), bad, missing, empty or
  wrong-query token is 401 for all three shapes, phone_seen stays null or keeps a prior
  ping or item value with the feed unchanged, chunk body sent after the 411 is never stored,
  no stdout or stderr output. Regressions: text with CL is 200 with an id, text CL 0 is
  ignored, chunked JSON is 400 bad json, chunked JSON with a bad token is 401. Against
  HEAD's pre-fix server.py, 11 of the 16 fail (23 failures counting subtests). Against
  the current server.py the class passed 5 runs out of 5. Full suite: Ran 161, OK.
  Notes (2026-12-18, test-runner, privacy-reviewer MINOR): added
  test_411_with_content_length_and_te_closes_without_draining (CL 26 + TE, no body: 411,
  then EOF within 1 s). Fails with the `_body_left = 0` line removed in a scratch copy,
  passes 5/5 on current code. Full suite: Ran 162, OK.
  Review 2026-12-18 (privacy-reviewer): PASS. 401 before 411 (header and query token); no
  body byte read or drained on the 411 path; one reply and EOF for CL plus TE pipelining;
  lowercase TE, empty TE, HTTP/1.0 and Expect: 100-continue covered; other routes and the
  access guard unchanged; stdout and stderr empty. 7 mutants, all caught after the
  drain-guard test was added. Ran 162, OK twice. No LAN IPs, tokens or SSIDs in the diff.

- **T-026** — Generate the MacroDroid macros as importable files (orchestrator, with the user).
  Built from the user's own export of a test macro (HttpRequestAction schema taken from it).
  Files carry the token and the Mac's LAN address, so they are kept OUT of the repo (under
  ~/.config/bedside-dash/macros/) and served to the phone over the LAN only briefly.
  State: done (2026-12-18). Depends on: T-024 committed.
  Notes (2026-12-18, orchestrator): generator at ~/.config/bedside-dash/macros/make_macros.py
  (outside the repo). HttpRequestAction copied from the user's export; NotificationTrigger
  fields from community exports, WifiConstraint, RegularIntervalTrigger and
  WifiConnectionTrigger from ruby-macrodroid. MacroDroid parsed all of them (checked in its
  editor: all applications, WiFi constraint, 15-minute interval). Files served once over the
  LAN from a random path with the directory listing suppressed, then the server was stopped
  and the staged copies deleted. Import opens an unsaved draft; it must be saved.

- **T-028** — run.sh opens an app window instead of a kiosk (user decision 2026-12-18). Under
  `--kiosk`, Option+F and Esc (T-021) do nothing visible, and only Cmd+Q leaves. Change the
  Brave launch to `--app=URL` without `--kiosk`: a window with no tabs or address bar but
  normal window controls. Option+F then fills the screen and Esc returns to the window. It no
  longer starts full screen (a page may only enter full screen after a key press or click);
  that is accepted. Keep everything else: the dedicated profile, the "hand the URL to the
  running instance" path, the server lifecycle and trap, PORT/BRAVE env vars. Update run.sh's
  own comments and echo lines so none mention kiosk.
  Owner: feed-server. State: done (2026-12-18). Depends on: T-021.
  Touches: `run.sh` only. (Docs by the orchestrator: README, docs/02-architecture.md.)
  Done when: a stubbed BRAVE shows the new argv (no --kiosk, --app present, same profile),
  both launch paths still work, Ctrl-C still stops server and Brave, bash 3.2 compatible,
  `bash -n run.sh` clean, and no kiosk wording remains in run.sh.
  Notes 2026-12-18 (feed-server): removed the `--kiosk` line from the Brave launch; header
  comment and the three launch echo lines reworded (new message: Option+F for full screen,
  Esc to leave it, Cmd+Q to quit). Nothing else changed. Verified with /bin/bash 3.2.57, a
  stub BRAVE that records argv, a temp HOME and port 18431 (8099 untouched): argv is
  `--app=http://127.0.0.1:18431`, `--user-data-dir=<temp HOME>/.config/bedside-dash/browser-profile`,
  `--no-first-run`, `--no-default-browser-check`. New-instance path: Ctrl-C (SIGINT to the
  process group) exits 130, TERM exits 143, both stop stub, server and caffeinate and free
  the port; stub exiting on its own (Cmd+Q) also stops the server. Hand-off path simulated
  with a fake live process carrying the profile's --user-data-dir and a SingletonLock link
  to its pid: hand-off messages print, server stays up after the stub exits, TERM stops it.
  `bash -n` clean, `grep -in kiosk run.sh` empty. Risk: the window now has a close button;
  closing it without Cmd+Q leaves Brave (and so the server) running, as a macOS app does.
  Review 2026-12-18 (privacy-reviewer): PASS, no findings. Only --kiosk removed plus wording;
  LAN exposure unchanged. Reviewer's own stub driver: argv without --kiosk in every path;
  Ctrl-C 130, TERM 143, stub exit 0, all clean; hand-off path keeps the server up.
  Not checked: a real Brave app window (user to confirm on next ./run.sh).

- **T-009** — End-to-end check. Simulate the phone with a curl to the LAN IP, confirm the
  item renders on the dashboard, then do a real-phone test with the user.
  Owner: test-runner (simulated half), user (phone half). State: done (2026-12-18).
  Depends on: T-005, T-007, T-008.
  Done when: one real Android notification shows on the screen within 2 seconds.
  Progress 2026-12-18 (orchestrator, with the user): first check passed. A manual MacroDroid
  macro POSTed {"ping": true} with the token header over plain http to the Mac's LAN address:
  HTTP 200, reply {"ok": true, "ping": true}, and the server's phone_seen updated. The server
  had been running with --bind 127.0.0.1 and had to be restarted in LAN mode first. MacroDroid
  logs a missing exact-alarm permission, which will make the heartbeat inexact (guide updated).
  Next: build the forward macro (guide section 2) and the heartbeat (2b), then a real
  notification.
  Progress 2026-12-18, later: the user imported the generated macros (T-026), saved them, and
  a real notification (a screenshot notification) was stored by the server through the
  text/plain path with title and body filled (no literal magic text); phone_seen updated by
  the heartbeat. Remaining for done: the user confirms it showed on the dashboard within
  about 2 s. Open: the forward macro's trigger still shows a warning triangle in MacroDroid
  (cause unknown; notification access is granted and it fires).

- **T-029** — During music, the page can show OFF while the bulb is on (MINOR, from the T-014
  build and review, 2026-12-18). If a stray colour packet lands after the OFF follow-up
  getPilot has read the bulb as off, the bulb wakes up but the page keeps showing OFF with
  no message; with music on, probe() never reflects power, so it stays wrong until music
  stops (seen 1 of 5 runs). Pre-existing T-011 behaviour; nothing unsafe (music stops
  driving, one tap fixes it). Fix idea: during music, have probe() reflect power when the
  bulb's state differs from the button. Owner: screen-builder. State: todo.
  Touches: `web/bulb.js`. Review needs the real bulb: ask the user first.

- **T-030** — Dashboard window goes blank after about 37 minutes (user-reported 2026-12-18).
  The ./run.sh app window (main at 01b224b, music sync on) turned empty dark grey: no sad-tab
  page. The macOS power log shows the page's Blink Wake Lock and the mic AudioTap both
  released at the same second, 36:49 after launch, so the page process ended or stopped.
  Brave tab_stats show 0 discards; no crash dump found. A new renderer appeared about 5
  minutes later. Leading hypothesis: unbounded growth during music (T-014 code is new since
  the last long run). Owner: screen-builder (diagnosis first, no edits). State: done (2026-12-18).
  Touches: `web/` (after diagnosis). No real bulb for the diagnosis.

  Diagnosis (2026-12-18, screen-builder): cause found and reproduced. T-014 is not the
  cause. cmdFast in web/bulb.js sends about 8 colour POSTs a second and never reads the
  reply body. In Brave, a fetch whose body is never read never finishes: its whole loader
  (RawResource, ResourceLoader, data pipe, ReadableStream and so on) survives garbage
  collection and keeps holding about one Mach port. The page renderer's port count climbs
  about 450 a minute. When it reaches about 16,400 the renderer exits with no crash dump,
  no jetsam event and no sad tab, which leaves the blank grey window.
  Evidence: a headless soak with a fake mic, a fake bulb on 127.0.0.1 (0 sends blocked by
  the guard) and music on. Current main and the T-022-era bulb.js (40180f8) both exited
  36 min 25 s after music started; the user's AudioTap age was 36:26. All three soak
  servers had received exactly 16,374 colour sends when their renderer died. The JS heap,
  DOM nodes, listeners, timers and in-flight fetches stayed flat; only the leaked loaders
  grew (heap snapshot diff: +4,219 of each loader object in 10 minutes, about 6 KB each).
  A 200-per-second test killed the renderer at about 16,900 unread sends. With the body
  read, 40,180 sends kept ports flat at about 153. The user's relaunched window (renderer
  started 18:50:41) climbed at the same 450 a minute (checked passively with top) and
  exited at 20:06:54 at about 16,500 ports, mic age 36:23. The fontd log shows the
  original renderer exiting at 18:45:03.831, matching the mic stop.
  Why now: T-022 removed keepalive, whose 64 KB budget had made sends fail after about 700,
  which also capped this leak. The 11:42-18:08 run survived because the window was hidden
  from 11:45 (its wake lock was never taken again), and a hidden page runs no
  requestAnimationFrame, so it sent nothing. Measured: hidden gives 0 frames a second and
  no colour sends, and the wake lock is released; visible again gives 60 frames a second.
  Proposed fix (not applied): in cmdFast, read the reply with
  `.then(r => r.arrayBuffer()).catch(() => {})`. Do the same in feed.js post() (dismiss and
  clear, which leak one per tap), and in bulb.js post() read the body when `!r.ok` too.
  Done when: a headless music soak runs past 45 minutes with the renderer's port count flat.

  Fix (2026-12-18, screen-builder): every fetch reply in web/ is now read. bulb.js cmdFast
  adds `.then(r => r.arrayBuffer())` before its catch, and nothing else in it changed.
  bulb.js post() reads the body when `!r.ok`. feed.js post() (dismiss and clear) reads the
  body before marking the action done. feed.js poll() reads the body before throwing on
  `!r.ok`, inside the abort timer, so a stuck body is still cancelled. The two discover
  fetches already read their body with `.json()`, which consumes it even on an error
  status or bad JSON. startMusic and stopMusic are byte-identical and web/ has no keepalive.
  Verified with the fake bulb on 127.0.0.1 only (guard refused 0 sends):
  - 200 sends a second through the real cmdFast. Unfixed main: ports climbed to 15,554 and
    the renderer exited at 16,400 sends. Fixed: 48,520 sends, ports 146 to 153, memory
    flat at 114 to 118 MB after warm-up, 0 failed fetches, 0 exceptions.
  - Real-rate headless music soak, 1,000 s (16.7 min): 7,524 colour sends (about 7.5 a
    second), 8,400 fetches with 0 failed, 0 JS exceptions, port slope +0.18 a minute
    (166 to 176) against about +450 before, memory footprint 58 to 63 MB after the first
    2 minutes.
  - T-014 regression, run twice: offline shown 12.3 s and 12.4 s into a 35 s silence,
    recovery 2.2 s and 2.3 s after it, power taps before and after recovery reach the bulb.
    Feed dismiss, clear group and clear all reach the server and the view.
  - Unit tests: Ran 162, OK.
  Not yet shown: the 45-minute soak in the done line above.
  Review 2026-12-18 (privacy-reviewer): PASS. All six fetch sites in web/ read their body on
  every path; cmdFast changed only by the body read; startMusic and stopMusic byte-identical;
  keepalive grep empty; the later action.done in feed post() only keeps a dismissed item
  hidden one more poll. Reviewer's own real-rate soak, fake bulb, 3000 s: renderer alive,
  25,243 fetches, 0 failed, 0 exceptions, ports 172-180 (slope +0.10/min), memory 54-68 MB,
  7.3-7.5 colour sends/s throughout. Control (unfixed HEAD, same time): renderer died at
  35:55 with 16,520 ports after 16,374 colour sends. JS heap after GC: fixed 1.3 KB/min and
  levelling off (the builder's "10 KB/min in both builds" holds only for unfixed HEAD, 11.0
  KB/min). T-014 regression with the fake bulb: offline at about 9.2 s, recovery 0.5 s,
  12 taps right. Ran 162, OK. No LAN IPs, tokens, SSIDs, MACs or notification text.

- **T-031** — Phone stopped posting (user-reported 2026-12-18). Since the server started at
  18:08 it has had no notify and no heartbeat (phone_seen null) after the user left and came
  back home. Server checked by the orchestrator: listening on all interfaces, a LAN POST
  without token gets 401, firewall off, the Mac kept its reserved address, token unchanged
  since 2026-12-17, and both macro files carry the current token and address. So the posts
  are not leaving the phone or not reaching this network. Suspects: the phone joined a
  different WiFi (the provider router's or the extender's, failing the macros' WiFi
  constraint or landing on another subnet), or Android stopped MacroDroid. Owner:
  orchestrator with the user.
  Cause (2026-12-18, from the user's MacroDroid system log): not the network. The
  heartbeat's WiFi-connection trigger posted at 11:58 (HTTP 200), then every 15-minute run
  from 12:00 to 19:15 logged "did not fire because constraint failed: Wifi Connected",
  while the phone sat on the home WiFi. A background app can only read the SSID with
  location permission "Allow all the time" and Location on; without it Android reports an
  unknown SSID, so the WiFi constraint never matches, on both macros. The constraint stays
  (it keeps the token and notification text off other networks). Fix on the phone: Location
  "Allow all the time" plus precise location for MacroDroid, Location toggle on, unused-app
  permission removal off. Likely also the cause of the warning triangle on the forward
  trigger. Verified 2026-12-18: after the user changed the phone settings, posts arrived at
  19:20 and 19:23 and, with no manual action, at 19:31 (the 19:30 interval, which checks
  the constraint). docs/05-phone-setup.md section 3 updated with the permission, the
  symptom and the check. Review 2026-12-18 (privacy-reviewer): PASS; the guess about the
  warning triangle was removed from the guide. State: done (2026-12-18).

---

## Done

Move finished tasks here with the date and who verified them, so the file stays short.

- **T-000** — Captured the idea and ran the requirements interview. Done 2026-12-17.
  Approved by the user.

- **T-021** — Option+F / Esc full screen. Done 2026-12-17, privacy-reviewer PASS (b3c2c05).
- **T-019** — "phone · Nm ago" line. Done 2026-12-18, privacy-reviewer PASS (d6ca241).
- **T-022** — keepalive removed from music colour sends. Done 2026-12-18, privacy-reviewer
  PASS plus a 180 s real-bulb measurement (40180f8).
- **T-023** — keepalive removed from feed dismiss and clear. Done 2026-12-18,
  privacy-reviewer PASS (f03269a).
- **T-024, T-025** — plain-text notify body and its tests. Done 2026-12-18, privacy-reviewer
  PASS (2bcf7db).
- **T-028** — run.sh app window instead of kiosk. Done 2026-12-18, privacy-reviewer PASS
  (0748f4a). Real Brave window not yet seen by the user.
- **T-014** — bulb offline indicator, power retry, failure messages. Done 2026-12-18,
  privacy-reviewer PASS with a 330 s real-bulb music soak.
- **T-027** — chunked text/plain notify gets 411. Done 2026-12-18, privacy-reviewer PASS.
- **T-030** — dashboard blank after about 36 minutes of music (unread fetch replies leaked
  Mach ports). Done 2026-12-18, privacy-reviewer PASS with a 50-minute soak.
- **T-031** — phone stopped posting: MacroDroid lacked background location, so its WiFi
  constraint always failed. Fixed on the phone and in the setup guide 2026-12-18, verified
  by a scheduled post reaching the server.
- **T-026** — MacroDroid macros generated and imported. Done 2026-12-18, verified on the
  user's phone (files live outside the repo).
- **T-009** — real Android notification on the dashboard. Done 2026-12-18, verified by the
  user (3894a7f).
- **T-007** — phone setup guide. Done 2026-12-18, proven by T-009.
  (Each task's full entry stays above for its notes and review record.)

## Dropped

(none)
