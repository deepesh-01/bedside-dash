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

- Done and committed: T-001, T-002, T-003, T-004, T-006 (latest commit 3c8dcd3).
- T-005 feed UI: built; privacy-reviewer review running.
- T-011 bulb power-state fix (user-reported; screen-builder): running. It toggles the real
  bulb during testing.
- T-008 run.sh (feed-server) and T-010 LAN-limit regression tests (test-runner): running.
- T-007 phone guide: drafted.

## Blocked

Nothing.

## Next action

Review T-005, T-011, T-008 and T-010, and commit each as it passes. Then T-009, the
real-phone test with the user.

## Open questions for the user

- None blocking. The forwarder app choice is pending T-006.
