# Status

Read this first, every session. Update it after each meaningful step, not at end of day.

---

Phase: **BUILD**, milestones 1 and 2 done; milestone 3 (phone) pending.
Last updated: 2026-12-18

## Where things stand

Requirements were approved on 2026-12-17, with v1 as browser-only. The architecture, three
ADRs (browser runtime, code home and layout, LAN exposure), the backlog T-001 to T-009, and
five agents are written. The build starts with T-001 (port the bulb panel into the repo) and
T-006 (forwarder research), running in parallel.

Repo is **public** at https://github.com/deepesh-01/bedside-dash (created 2026-12-17). The first
commit holds only the planning docs. Code is committed only after privacy-reviewer passes it.
Never commit tokens, real notification samples, LAN IPs or WiFi names.

## In flight

- Working end to end since 2026-12-18: a real Android notification reaches the dashboard
  through MacroDroid (generated macros, plain-text body), with the heartbeat feeding
  "phone last seen".
- Done 2026-12-18 and committed locally: T-019, T-021 (pushed earlier), T-022, T-023, T-024,
  T-025, T-026 (outside the repo), T-028, T-009. Local commits not yet pushed.
- T-014 bulb offline indicator: on the LOCAL branch wip/t014 only (aa8d682). Must be rebased
  onto main (it predates T-022's keepalive fix) and re-reviewed with a 5+ minute music soak.
- T-027 (MINOR): chunked text/plain notify is silently ignored. todo.
- Privacy: real LAN IPs are gone from current files; still in old git history pending the
  user's decision.

## Blocked

- T-014's review switches the real bulb; schedule it when the user is not using the room.

## Next action

Push the local commits (ask the user). Then rebase T-014 onto main and review it with the bulb
free. T-027 any time.

## Open questions for the user

- Scrub the LAN IPs from git history (force-push to public main) or leave history as is?
