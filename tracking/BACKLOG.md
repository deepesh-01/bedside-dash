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
  Owner: feed-server. State: todo. Depends on: T-001.
  Touches: `server.py`.
  Added 2026-12-17 from the T-001 review: (a) override the server's `handle_error` so
  exceptions never print a traceback or message to stderr (it could carry notification text),
  and wrap handler parsing so bad input returns 400. (b) The access guard must run for every
  HTTP method: define do_HEAD/do_PUT/do_DELETE/do_OPTIONS/do_PATCH (or override at
  `handle_one_request`), so non-loopback clients get 404 for anything other than
  POST /api/notify, never a 501 that bypassed the guard.
  Added 2026-12-17 from T-006: drop items whose title and body are both empty after strip
  (reply `{"ok": true, "ignored": true}`), since Android 16 posts empty group summaries.
  Done when: every route behaves exactly as in the contract, a curl to the LAN IP with the
  token stores an item, the same call without the token gets 401, and a LAN-IP GET of
  `/api/notifications` gets 403.

- **T-003** — Server test suite.
  Owner: test-runner. State: todo. Depends on: T-002.
  Touches: `tests/test_server.py`.
  Done when: `python3 -m unittest discover -s tests -v` passes. It must cover: token
  required and constant-time compare in use; 401, 400 and 413 paths; field truncation;
  cap of 50 with the oldest dropped; 10-second dedupe; dismiss of an unknown id; clear-all
  and clear-by-app; `seq` going up; `is_local` truth table (including a LAN client IP,
  `Host: evil.com` from loopback, and `[::1]`); the static path traversal attempt
  `/web/../server.py` returning 404; and the server never writing notification text to
  stdout or stderr.

## Milestone 2 — Dashboard

- **T-004** — Dashboard layout. A large clock header, a feed region as the main surface
  (about two thirds of the width), and a side panel holding the bulb status, power,
  brightness, presets, a compact temp/color/scene/speed area, music sync and the
  visualizer. The scan card collapses once a bulb connects. Dark, high contrast, large
  type, no page scroll at 1280x800 or larger.
  Owner: screen-builder. State: todo. Depends on: T-001. Can run alongside T-002.
  Touches: `web/index.html`, `web/style.css`, `web/shell.js`, `web/bulb.js` (DOM wiring
  only, with the music and bulb logic unchanged).
  Done when: every bulb feature from wiz_control.py still works in the new layout, the
  feed region shows a static empty state, the clock ticks, and
  `document.documentElement.scrollHeight <= innerHeight` at 1280x800 and 1920x1080.

- **T-005** — Feed UI. Poll every 1.5 seconds and render only when `seq` changes. Group
  by app with the newest group first. Each item shows title, body (clamped to 2 lines) and
  relative time. Add dismiss per item, clear per group, and clear-all. Use `textContent`
  only. Older groups that don't fit are hidden behind a "+N more" line, with no scrolling.
  Show a calm empty state.
  Owner: screen-builder. State: todo. Depends on: T-002, T-004.
  Touches: `web/feed.js`, `web/index.html` (feed region only), `web/style.css` (feed rules).
  Done when: posting test notifications with curl makes them appear within 2 seconds and
  group correctly, dismiss and clear work, an HTML payload like `<img src=x onerror=alert(1)>`
  renders as literal text, and the page still does not scroll with 50 items.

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
  Owner: orchestrator. State: todo. Depends on: T-006, T-002.

- **T-008** — `run.sh` launcher. It starts server.py (or reuses a running one), waits for
  the port, and opens Brave with `--app=http://127.0.0.1:8099`, `--kiosk` and
  `--user-data-dir=~/.config/bedside-dash/browser-profile`. When Brave exits, it stops the
  server only if it started it.
  Owner: feed-server. State: todo. Depends on: T-002.
  Touches: `run.sh`.
  Done when: running `./run.sh` from a cold start opens the dashboard full screen with no
  clicks, and quitting Brave leaves no stray server process.

- **T-009** — End-to-end check. Simulate the phone with a curl to the LAN IP, confirm the
  item renders on the dashboard, then do a real-phone test with the user.
  Owner: test-runner (simulated half), user (phone half). State: todo.
  Depends on: T-005, T-007, T-008.
  Done when: one real Android notification shows on the screen within 2 seconds.

---

## Done

Move finished tasks here with the date and who verified them, so the file stays short.

- **T-000** — Captured the idea and ran the requirements interview. Done 2026-12-17.
  Approved by the user.

## Dropped

(none)
