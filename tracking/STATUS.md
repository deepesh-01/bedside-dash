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

- Done and committed: T-001 (964991e), T-004 (dd7ccd7), T-006.
- T-002 backend: built; privacy-reviewer review running. server.py is uncommitted until it
  passes.
- T-005 feed UI (screen-builder) and T-003 tests (test-runner): running in parallel.
- T-007 phone guide: drafted in docs/05-phone-setup.md.

## Blocked

Nothing.

## Next action

Review T-002, T-003 and T-005. Then T-008 (run.sh), then T-009 (real-phone test with the
user).

## Open questions for the user

- None blocking. The forwarder app choice is pending T-006.
