# Status

Read this first, every session. Update it after each meaningful step, not at end of day.

---

Phase: **BUILD**, Milestone 1.
Last updated: 2026-12-17

## Where things stand

Requirements were approved on 2026-12-17, with v1 as browser-only. The architecture, three
ADRs (browser runtime, code home and layout, LAN exposure), the backlog T-001 to T-009, and
five agents are written. The build starts with T-001 (port the bulb panel into the repo) and
T-006 (forwarder research), running in parallel.

Repo is **public** at https://github.com/deepesh-01/bedside-dash (created 2026-12-17). The first
commit holds only the planning docs. Code is committed only after privacy-reviewer passes it.
Never commit tokens, real notification samples, LAN IPs or WiFi names.

## In flight

- T-001 port to server.py plus web/ (feed-server).
- T-006 Android forwarder research (forwarder-researcher).

## Blocked

Nothing.

## Next action

Review T-001, then run T-002 (server backend) and T-004 (dashboard layout) in parallel.

## Open questions for the user

- None blocking. The forwarder app choice is pending T-006.
