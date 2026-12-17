---
name: end-session
description: Close out a working session. Writes the session log and a handoff, updates status and backlog, and lists what was deferred. Trigger on "wrap up", "done for today", "end session", or before context runs out. Run it even for short sessions.
---

# End session

A session that ends without a written handoff costs the next one an hour of rediscovery.
Run this every time, including short sessions and sessions where nothing worked.

## Step 1 — establish what actually happened

Do not write the log from memory of intent. Check:

- `git status` and `git diff --stat` for what really changed, plus `git log --oneline` for
  what was committed this session.
- `tracking/BACKLOG.md` for tasks whose state moved, and any left `in-progress`.
- Whether any test or build was actually run, and what it actually printed.

A task is done only if a reviewer verified it. Anything unverified is `in-review`, not done.

## Step 2 — write the session log

`session-logs/session_<YYYY-MM-DD>.md` from `TEMPLATE_session.md`. Add a suffix if it is the
second log of the day.

Fill it honestly. The "Not done, and why" section is the one that matters most to the next
session — include the real failure output where a command failed, quoted to the shortest
decisive line.

Move anything durable that was learned this session out of the log and into `docs/`. A fact
about how the system works belongs in the architecture, not buried in a log.

## Step 3 — write the handoff

`session-logs/HANDOFF_<YYYY-MM-DD>.md` from `TEMPLATE_handoff.md`. Name the file it supersedes
in its first line.

Write it for a session with no memory. Name files, task IDs, and commands explicitly. "Fixed
the parser bug" is useless; "T-014 fixed the CSV parser's quote handling in `src/ingest.py`,
verified by `pytest tests/test_ingest.py`" is usable.

The gotchas section earns its place: anything that will waste the next session's time. A
flaky command, a path that is not where it looks, a decision already settled that should not
be reopened.

Skip the handoff only if a session produced literally no change and no new knowledge. Say so
in the log instead.

## Step 4 — update tracking

- `tracking/STATUS.md` — phase, in flight, blocked, next action, open questions for the user.
  Correct anything that is now stale.
- `tracking/BACKLOG.md` — move states, move finished tasks into the Done section with the date
  and verifier, and append notes to any task left mid-flight so it can be resumed.

## Step 5 — commit, if this is a repo

Stage and commit the docs, logs, and tracking updates alongside whatever code changed. Ask
before pushing. Never push without being asked.

## Step 6 — tell the user

Two lists, plain prose, no tables:

**Done** — what actually finished, with task IDs.
**Deferred** — what did not, each with its next action and what blocks it.

Then name the single first thing the next session should do.
