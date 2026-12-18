# Status

Read this first, every session. Update it after each meaningful step, not at end of day.

---

Phase: **BUILD**, v1 working end to end (phone to dashboard); no open tasks except T-029 (minor).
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
- T-014 done 2026-12-18: bulb offline indicator, power retry, failure messages, redone on
  main; privacy-reviewer PASS with a 330 s real-bulb music soak; committed and pushed;
  wip/t014 deleted locally and on GitHub.
- T-031 done 2026-12-18: the phone stopped posting because MacroDroid lacked background
  location, so the WiFi constraint always failed. User fixed the phone; a scheduled post
  reached the server at 19:31. docs/05-phone-setup.md updated; privacy-reviewer PASS.
- T-030 done 2026-12-18: the dashboard went blank about 36 minutes into music because
  unread fetch replies leaked one Mach port each in Brave (renderer exits at about 16,400).
  Every fetch now reads its reply. privacy-reviewer PASS with a 50-minute soak (ports flat;
  the unfixed control died at 35:55). The user's open window needs one Cmd+R to load it.
- T-028 confirmed by the user: ./run.sh opens an app window with normal window controls.
- T-029 (MINOR, todo): during music the page can show OFF while the bulb is on after a
  stray colour packet. Needs the real bulb for review: ask the user first.
- T-027 done 2026-12-18: chunked text/plain notify gets 411. 17 tests (Ran 162, OK),
  privacy-reviewer PASS, committed and pushed.
- Privacy: real LAN IPs are gone from current files. Old git history keeps them; user
  decided 2026-12-18 to leave it (no rewrite).
- run.sh still showed a kiosk window: cause is a Brave started with --kiosk before T-028,
  still running on the dashboard profile; run.sh hands it the URL. User to Cmd+Q it and
  rerun. No code change needed.

## Blocked

(none)

## Next action

User presses Cmd+R in the dashboard window to load the T-030 fix. Still to confirm with the
user: Option+F and Esc in the app window. T-029 when wanted (needs the bulb, ask first).

## Open questions for the user

- Answered 2026-12-18: the warning triangle on the forward trigger shows nothing when
  tapped and the macro fires regardless (closed; revisit only if forwarding stops while
  idle); DHCP reservation done on the home router (Mac keeps its address,
  so the MacroDroid macros need no regeneration); LAN-IP history left as is; MacroDroid battery Unrestricted and
  Alarms & reminders allowed.
