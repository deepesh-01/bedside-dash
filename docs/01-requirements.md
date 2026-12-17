# Requirements

STATUS: APPROVED

---

## 1. Who it is for

Primary user: Deepesh, for himself. Single persona.
Secondary users: none.
What they use today instead: the standalone WiZ control page (~/wiz/wiz_control.py) full screen, plus glancing at the phone for notifications.
What makes that painful: two surfaces. The always-on screen shows bulb control only; phone alerts are not visible on it.
Technical level: high (builds and runs the code himself).
Surface: web page in a browser, full screen, on the M1 Mac, viewed from bed. Browser-only for v1; native Mac app deferred (see [[ADR-001-browser-runtime]]).

## 2. What it does

The one job it must do: show phone notifications on an always-on bedside screen, alongside WiZ bulb control.

Primary path, end to end:
1. Android phone forwards each notification (app, title, body) over home WiFi to a local server on the M1.
2. The server holds the recent notifications in memory and exposes them to the page.
3. The full-screen dashboard shows the notification feed as the primary surface, with a large clock, and bulb controls + music visualizer in a side panel.
4. Deepesh glances at the screen from bed and sees alerts; can also drive the bulb.

Secondary capabilities, wanted but not blocking:
- Group notifications by source app (WhatsApp, Gmail, etc).
- Tap to dismiss a single notification, and clear-all.
- Keep the existing bulb features: power, brightness, temp, color, scenes, presets, mic music-sync, WMP-style visualizer synced to bulb, wake lock, auto-scan, no-scroll.

Explicitly out of scope for version one:
- iOS notification capture (iOS blocks it; Android only for v1).
- Replying to notifications or any action back to the phone.
- Boot-survival / auto-start on login (prototype-first; harden later).
- Cloud, accounts, multi-device sync, persistence to disk.

## 3. Definition of done

Version one is finished when:
- An Android notification appears on the M1 full-screen dashboard within a couple of seconds of arriving on the phone, showing app name, title, and body.
- Multiple notifications from the same app group together.
- A notification can be dismissed from the screen, and clear-all works.
- The existing bulb control + music visualizer still work, now inside the dashboard layout, with the notification feed as the primary surface and a clock.
- The page is full screen, does not scroll, and keeps the Mac awake while open.

## 4. Constraints

Seriousness: prototype first. Get it working end-to-end once; harden (boot-survival) later.
Deadline: none.
Stack it must fit: extend ~/wiz/wiz_control.py — Python 3 standard library only, no pip. Single-page HTML/JS/CSS, no build step, no framework. Runs with system python3 (3.9.6 on this Mac, so no 3.10+ syntax). Browser on hand: Brave (Chromium) and Firefox; no Chrome.
Hosting or runtime: M1 Mac, local only. Server must also bind the LAN IP (0.0.0.0) so the phone can POST to it; the dashboard view stays on the Mac.
Data sensitivity: HIGH. Notification bodies carry private content (messages, OTPs). In-memory only, no disk writes. Bind restricted to the home LAN; shared secret token on the ingest endpoint so only the phone can post.
Who else touches the code: solo.
Budget limits: no paid services. Android forwarder app must be free.

## 5. Scale and quality bar

Expected volume: one user, a handful of notifications per minute at most, last ~50 kept.
Must never break: the bulb control must keep working even if the notification feed is empty or the phone is offline.
Must never leak: notification contents must not reach any external service or disk. LAN + token only.
Feel: calm and glanceable from across a room. Dark, high-contrast, large type. Quiet, not busy.

## 6. Open questions

- Android forwarder app choice (MacroDroid vs a dedicated Notification-Forwarder webhook app vs ntfy). Non-blocking: the ingest endpoint is a generic JSON POST, so the app is swappable. Claude will recommend one during build.
- Notification retention cap exact number. Non-blocking: defaulting to last 50 in memory.

## 7. Assumptions

- Last ~50 notifications kept in memory, newest first, oldest fall off. (User did not pick an explicit retention option; this is the default.)
- Phone and Mac are on the same home WiFi. If they are on different SSIDs/bands that cannot route to each other, forwarding will not reach the Mac.
- A shared token in the forwarder's POST protects the ingest endpoint; good enough for a home LAN prototype, not hardened auth.
- The dashboard runs in the M1's own browser, full screen; the Mac drives its own display.

## 8. Approval

Approved by user on: 2026-12-17, with the runtime surface fixed as browser-only for v1 (see [[ADR-001-browser-runtime]]).
