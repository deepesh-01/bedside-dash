# Agent roster

STATUS: STAFFED 2026-12-17

One line per specialized subagent saying what it owns. Definitions live in `.claude/agents/`.
Every agent listed here has a file there, and every file there is listed here (the
`_templates/` folder is not an agent).

---

## Active agents

- **feed-server**: owns server.py (routes, WiZ UDP bridge, notification store, token,
  loopback guard, caffeinate) and run.sh. Touches `server.py`, `run.sh`, and `web/` only
  for the T-001 extraction. Edits code. Tasks: T-001, T-002, T-008.
- **screen-builder**: owns the dashboard page (layout, clock, feed UI, bulb controls,
  visualizer). Touches `web/`. Edits code. Tasks: T-004, T-005.
- **test-runner**: owns the stdlib unittest suite and the simulated end-to-end check.
  Touches `tests/`. Edits tests only, never the code under test. Tasks: T-003, T-009
  (simulated half).
- **privacy-reviewer**: adversarial reviewer for every task, with a focus on the never-leak
  and LAN-exposure rules. Read-only: yes.
- **forwarder-researcher**: picks the free Android notification forwarder and its exact
  config. Read-only: yes. Task: T-006.
- **orchestrator** (main session, not a subagent): owns `docs/`, `tracking/`, `tools/` (dev helpers such as `tools/cdp_check.py`, the headless browser check), and T-007
  (the phone setup guide).

## Retired agents

(none)

## Rules that apply to every agent

- One task ID per run, taken from `tracking/BACKLOG.md`.
- Refuse scope creep. If the task turns out to need files outside the agent's declared
  paths, stop and report rather than widening.
- Return a short structured report to the orchestrator, not a transcript.
- Update the task's state in `tracking/BACKLOG.md` before returning. The read-only reviewer
  is the exception: the orchestrator records its verdict.
- Report failures with the real output. Never summarise a failing test as "mostly passing".
