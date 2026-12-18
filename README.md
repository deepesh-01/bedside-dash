# bedside-dash

An always-on bedside screen for a Mac: phone notifications from an Android phone show up on a
full-screen dashboard next to WiZ smart-bulb controls and a music visualizer synced to the bulb.

Local only. Python 3 standard library, plain HTML/JS/CSS, no build step, no cloud. Notification
content stays in memory on the Mac and is never written to disk or sent anywhere else.

Status: in development (v1). See `tracking/STATUS.md`.

## How it works

- An Android forwarder app POSTs each notification as JSON to the Mac over home WiFi, with a
  shared token.
- `server.py` keeps the last 50 in memory, relays bulb commands to the WiZ bulb over UDP, and
  serves the dashboard.
- The dashboard runs full screen in a browser on the Mac and polls the server.
- `./run.sh` opens the dashboard in a Brave app window (no tabs, no address bar). Option+F
  fills the screen and Esc goes back to the window (the full-screen button does the same).
  Cmd+Q quits Brave and stops the server; closing the window with the red button leaves the
  server running until Ctrl-C in the terminal.

Only the token-guarded ingest endpoint answers the LAN. Everything else is loopback-only.
See `docs/decisions/ADR-003-lan-exposure-model.md`.

## Docs

- `docs/01-requirements.md`: what v1 must do
- `docs/02-architecture.md`: components and the API contract
- `docs/decisions/`: architecture decision records
- `docs/04-agents.md`: the Claude Code subagents that build it
- `docs/STARTER-README.md`: the project-starter scaffold this repo came from
