# Status

Read this first, every session. Update it after each meaningful step, not at end of day.

---

Phase: **BUILD**, milestones 1 and 2 done; milestone 3 (phone) pending.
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

- Done, reviewed and pushed: T-000 to T-006, T-008, T-010 to T-013, T-015 to T-017 (latest
  6db0e9c). Suite: 82 tests at the last commit.
- T-014 bulb offline indicator: reworked; the re-review was running at session end.
  Uncommitted web/bulb.js and web/style.css.
- T-018 phone_seen and ping: review PASS, uncommitted server.py, waiting for T-020.
- T-020 tests for ping and phone_seen: running at session end (also fixes
  tests/test_server.py:672).
- T-019 dashboard "phone last seen" line: todo, after T-014 is committed.
- T-007 phone guide: drafted.

## Blocked

T-009 (real phone) needs the user: MacroDroid with both macros, a DHCP reservation, and the
firewall prompt allowed.

## Next action

Read session-logs/HANDOFF_2026-12-17.md, then close out T-014, T-018 and T-020.

## Open questions for the user

- None blocking. The forwarder app choice is pending T-006.
