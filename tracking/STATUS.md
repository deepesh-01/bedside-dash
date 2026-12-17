# Status

Read this first, every session. Update it after each meaningful step, not at end of day.

---

Phase: **BUILD**, milestones 1 and 2 done; milestone 3 (phone) pending.
Last updated: 2026-12-17 (evening)

## Where things stand

Requirements were approved on 2026-12-17, with v1 as browser-only. The architecture, three
ADRs (browser runtime, code home and layout, LAN exposure), the backlog T-001 to T-009, and
five agents are written. The build starts with T-001 (port the bulb panel into the repo) and
T-006 (forwarder research), running in parallel.

Repo is **public** at https://github.com/deepesh-01/bedside-dash (created 2026-12-17). The first
commit holds only the planning docs. Code is committed only after privacy-reviewer passes it.
Never commit tokens, real notification samples, LAN IPs or WiFi names.

## In flight

- Done, reviewed and pushed: T-000 to T-006, T-008, T-010 to T-013, T-015 to T-018, T-020,
  T-021 (latest b3c2c05). Suite: 102 tests OK.
- T-014 bulb offline indicator: rework 3 built (offline polling about 11/min, was 56).
  Re-review 3 was started twice and stopped at the user's request; no verdict. Uncommitted in
  web/bulb.js and web/style.css; backed up on LOCAL wip/t014 (aa8d682). GitHub's wip/t014 is
  still rework 2.
- T-019 dashboard "phone last seen" line: todo, after T-014 is committed.
- T-007 phone guide: drafted.
- Privacy: real LAN IPs were in committed tracking/BACKLOG.md (public). Redacted 2026-12-17;
  git history still has them pending the user's decision.

## Blocked

T-009 (real phone) needs the user: MacroDroid with both macros, a DHCP reservation, the
firewall prompt allowed. The first check is whether MacroDroid allows plain HTTP to a LAN IP.

## Next action

Read session-logs/HANDOFF_2026-12-17_2.md. Ask the user whether the bulb may be switched,
then re-review T-014, commit, delete wip/t014 (local and GitHub), then T-019, then T-009.

## Open questions for the user

- Scrub the LAN IPs from git history (force-push to public main) or leave history as is?
