---
name: start-session
description: Orient at the start of a working session. Reads current status, the newest handoff, and the backlog, then reports where things stand and what the next action is before any work begins.
---

# Start session

Do this before touching anything. A session that starts by guessing at state redoes work or
breaks something already fixed.

## Step 1 — read, in this order

1. `tracking/STATUS.md` — phase, in flight, blocked, next action.
2. The newest `session-logs/HANDOFF_*.md` by date. Only the newest counts. If it says it
   supersedes an older one, do not read the older one unless something is missing.
3. `tracking/BACKLOG.md` — anything in `in-progress` or `in-review`.
4. `docs/04-agents.md` if the project is staffed.

If `docs/01-requirements.md` still reads `NOT YET GATHERED`, the project is in intake. Say so
and stop here — the next move is the `intake` skill once the user shares their idea.

## Step 2 — check reality against the notes

A handoff records what someone believed at the time. Verify the parts the session depends on:

- `git status` and `git log --oneline -5` if this is a repo, so uncommitted work is not lost.
- Any task marked `in-progress` — check whether the files actually reflect it. A task left
  mid-run is the most common way a session breaks things.
- Any path or command the handoff's gotchas section names.

Where reality and the notes disagree, trust the code and say plainly what was stale.

## Step 3 — report

Six lines or fewer:

- Phase, and what the last session finished.
- What is in flight and how far it got.
- What is blocked and on what.
- Open questions the user needs to answer.
- The next concrete action.

Then ask whether to proceed with that action or do something else. Do not start work in this
skill.

## Step 4 — fix the record

If anything in `tracking/STATUS.md` was wrong, correct it now, before starting work. A status
file nobody trusts is worse than none.
