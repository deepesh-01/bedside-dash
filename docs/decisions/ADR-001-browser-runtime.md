# ADR-001: Browser page as the v1 runtime surface

Date: 2026-12-17
Status: accepted
Decided by: user, on Claude's recommendation

## Context

The dashboard has to run full screen and always on, on the M1 Mac. The user asked whether to
keep it as a browser page or move it to a native Mac app. [[01-requirements]] fixes the stack
as Python stdlib plus a single page with no build step, and the existing bulb panel already
works in the browser.

## Options considered

- **Browser page served by the local Python server.** This reuses working code (bulb UDP
  bridge, Web Audio mic sync, visualizer, Wake Lock, full screen) and needs no build. The
  costs are that full screen needs a gesture unless the page is launched as an app window,
  and the Wake Lock drops when the tab is hidden.
- **Native Mac app (Swift or SwiftUI).** This gives a real power assertion, launch at login
  and no browser chrome. It would mean rewriting working features, adding Xcode, signing and
  mic entitlements, and breaking the no-build-step constraint.
- **Thin native shell (a WKWebView wrapper around the same page).** This keeps the page and
  adds native window control. It is still an Xcode project and isn't needed until one of
  the triggers below shows up.

## Decision

v1 is a browser page served by `server.py`. Brave is launched by `run.sh` in app mode with
a dedicated profile, and server.py runs `caffeinate` so the Mac stays awake at the OS level.

## Why

The new value is the notification feed, and that is server work that native would not help
with. Every known browser limitation has a fix that costs a few lines (the app-window launch
and caffeinate), while native costs a rewrite.

## Cost of reversing

It is low. Wrapping `web/` in a WKWebView shell later leaves the server and page unchanged.
The signals that it is time are: needing a menu bar app, showing over the lock screen, or
starting before login.

## Consequences

- Full screen without a click depends on `run.sh` launching Brave with `--app` and kiosk
  flags.
- The mic permission is granted once in the dedicated Brave profile.
- The page must stay usable when opened as a plain tab, because the full-screen button and
  the Wake Lock remain.
