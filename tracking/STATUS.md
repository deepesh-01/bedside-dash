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

- Done, reviewed and pushed: T-000 to T-006, T-008, T-010 to T-013, T-015 to T-018, T-020,
  T-021 (b3c2c05). Session-close docs a540fc9 are committed locally, not pushed.
- T-022 music sync stopping after about a minute: cause found 2026-12-17 (keepalive budget on
  cmdFast). The hotfix is applied UNCOMMITTED in web/bulb.js and the user is running it. On
  2026-12-18 screen-builder is verifying it formally; privacy-reviewer next.
- T-019 "phone last seen" line: screen-builder building (2026-12-18). It now goes BEFORE T-014.
- T-014 bulb offline indicator: rework 3 moved out of the working tree on 2026-12-17 (it made
  music drop out). It lives on the LOCAL branch wip/t014 (aa8d682). It must be rebased on T-022
  and T-019, then re-reviewed with a 5+ minute music run (see BACKLOG T-022's second finding).
- Privacy: real LAN IPs removed from BACKLOG text; still in git history pending the user's
  decision.

## Blocked

- T-014 review and T-009 need the bulb or the user's time, so not while the user is using the
  room.

## Next action

Review and commit T-022 and T-019. Then rebase T-014 onto them and re-review it with the bulb
free. Then T-009 with the user.

## Open questions for the user

- Scrub the LAN IPs from git history (force-push to public main) or leave history as is?
