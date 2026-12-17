# ADR-002: Code lives in this repo as server.py plus static web/ files

Date: 2026-12-17
Status: accepted
Decided by: Claude, within the approved requirements

## Context

[[01-requirements]] says to extend `~/wiz/wiz_control.py`. That file keeps its whole page in a
Python string. The dashboard roughly doubles the page, and two builders (server and page)
need to work at the same time without editing one file.

## Options considered

- **Edit `~/wiz/wiz_control.py` in place.** This means one file and no copy. But the working
  panel breaks while the build is under way, the file sits outside this repo's history, and
  every page change is an edit inside a Python string.
- **Copy into this repo and split the page into `web/` static files.** The bulb panel in
  `~/wiz` stays as a known-good fallback, the work is version-controlled here, and the server
  and page can be built in parallel. The cost is two copies of the bulb bridge.

## Decision

Copy into this repo as `server.py`, and serve the page from `web/` (`index.html`,
`style.css`, `shell.js`, `bulb.js`, `feed.js`). There is still no build step: the files are
served as they are. `~/wiz/wiz_control.py` stays untouched.

## Why

Two builders can work at once, there is a fallback that keeps working, and git history
covers the work.

## Cost of reversing

It is low. The files can be inlined back into one Python string with a short script.

## Consequences

- The scene list moves from Python into `bulb.js`, because the server no longer templates
  the page.
- `~/wiz/wiz_control.py` will drift from this repo. Treat it as frozen.
