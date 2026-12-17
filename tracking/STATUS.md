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

- T-001 done (reviewed, committed 964991e). T-006 done (MacroDroid).
- T-002 notification backend (feed-server), running.
- T-004 dashboard layout (screen-builder), running in parallel. The two touch separate files.

## Blocked

Nothing.

## Next action

Review T-002 and T-004, then run T-003 (tests) and T-008 (run.sh) in parallel with T-005
(feed UI). Then T-007 (phone guide) and T-009 (real-phone end-to-end).

## Open questions for the user

- None blocking. The forwarder app choice is pending T-006.
