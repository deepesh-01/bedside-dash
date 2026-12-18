# Status

Read this first, every session. Update it after each meaningful step, not at end of day.

---

Phase: **BUILD**, v1 working end to end (phone to dashboard); T-014 open.
Last updated: 2026-12-18 (session 2)

## Where things stand

Requirements approved 2026-12-17 (v1 browser-only). Five agents staffed (docs/04-agents.md).
v1 works end to end since 2026-12-18. Repo is **public** at
https://github.com/deepesh-01/bedside-dash. Code is committed only after privacy-reviewer
passes it. Never commit tokens, real notification samples, LAN IPs or WiFi names.

## In flight

- Working end to end since 2026-12-18: a real Android notification reaches the dashboard
  through MacroDroid (generated macros, plain-text body), with the heartbeat feeding
  "phone last seen".
- Done 2026-12-18, committed and pushed: T-019, T-021 (pushed earlier), T-022, T-023, T-024,
  T-025, T-026 (outside the repo), T-028, T-009.
- T-014 bulb offline indicator: on the LOCAL branch wip/t014 only (aa8d682). Must be rebased
  onto main (it predates T-022's keepalive fix) and re-reviewed with a 5+ minute music soak.
- T-027 done 2026-12-18: chunked text/plain notify gets 411. 17 tests (Ran 162, OK),
  privacy-reviewer PASS, committed and pushed.
- Privacy: real LAN IPs are gone from current files. Old git history keeps them; user
  decided 2026-12-18 to leave it (no rewrite).
- run.sh still showed a kiosk window: cause is a Brave started with --kiosk before T-028,
  still running on the dashboard profile; run.sh hands it the URL. User to Cmd+Q it and
  rerun. No code change needed.

## Blocked

- T-014's review switches the real bulb; schedule it when the user is not using the room.

## Next action

Finish T-027 (tests, review, commit, push). Then T-014, only after the user gives explicit
permission, because its review drives the real bulb they are using for music sync.

## Open questions for the user

- Answered 2026-12-18: the warning triangle on the forward trigger shows nothing when
  tapped and the macro fires regardless (closed; revisit only if forwarding stops while
  idle); DHCP reservation done on the home router (Mac keeps its address,
  so the MacroDroid macros need no regeneration); LAN-IP history left as is; MacroDroid battery Unrestricted and
  Alarms & reminders allowed.
