# The idea

STATUS: CAPTURED

---

## Captured on: 2026-12-17

Prior context (verbatim, earlier in the build):

> can you create some presets? and can you do one thing can you make he server listen to sound and then light changes accordingly?

> can you prevent mac from sleeping when this webpage is on?

> also can you update the ui to be full screen?

> add scanning to run automatically for me

> let's add one more thing the music sync box should become like a visual generator like it used to be in windows media player and should be in sync with bulb

> I have problem with two things / 1. music sync doesn't respect bulb on off / 2. the page is scrollable (even be it full screen or not it should not be scrollable)

The vision that triggered this repo (verbatim):

> That full screen of bulb control I was thinking of making my always on setup screens with all the notifications to be displayed. (I want a service to capture all the notifications from my phone and send it to that service so that it's visible there too.)

Framing (verbatim):

> I feel this is going to be a good build and long once so let's create a dedicated project repo for this with vision journey and adrs tracking in place. Let's use our template for this

---

## What was unclear on first read

- Which phone forwards the notifications. Android can forward arbitrary notifications; iOS blocks apps from reading other apps' notifications, so full capture is not possible there. This is the single biggest feasibility fork.
- Layout intent for an always-on screen: is the notification feed the primary surface with bulb controls secondary, or a balanced grid, or current bulb UI with a notification strip added.
- Which physical screen is "always on" (the Samsung display mentioned from bed? a spare laptop? a tablet?). Affects resolution, orientation, and whether the Mac is the host or just the browser.
- How notifications reach the Mac: server must bind the LAN IP (0.0.0.0), not just 127.0.0.1, so the phone on the same WiFi can POST to it. Security scope of that needs a decision (home LAN only).
- Retention/limits of the notification feed (how many kept, auto-expire, dismiss, grouping by app).
- Whether the existing ~/wiz/wiz_control.py (Python stdlib server + HTML/JS single page) is the base to extend, or a rewrite.

## Prior art to fold in

- ~/wiz/wiz_control.py — working WiZ bulb control panel. Python stdlib ThreadingHTTPServer on 127.0.0.1:8099 bridging JSON-over-UDP (port 38899) to the bulb; single-page HTML/JS UI with power/brightness/temp/color/scenes/speed, 8 presets, mic music-sync (Web Audio), WMP-style canvas visualizer synced to bulb RGB, Screen Wake Lock, fullscreen, auto-scan, no-scroll grid layout.
- Bulb pairing to the home 2.4 GHz network is the standing precondition for the bulb half to light up.
