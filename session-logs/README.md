# Session logs

What **happened**, per session. Not what the system is — that belongs in `docs/`.

Two file kinds:

- `session_<YYYY-MM-DD>.md` — a log of one working session. Written by the `end-session`
  skill. Add a suffix (`_evening`) if there is more than one in a day.
- `HANDOFF_<YYYY-MM-DD>.md` — the state a cold session needs in order to resume. Only the
  newest one is current; each says which one it supersedes.

Rules:

- The newest handoff is the only one that counts. Older ones stay for history and are never
  edited after the fact.
- Absolute dates in filenames and in the text.
- A handoff must be readable by someone with no memory of the session. Name files, task IDs,
  and decisions explicitly rather than saying "the thing we fixed".
- Deferred items go in the handoff, not just in someone's head.
- Never delete a log. Supersede it.

Templates: `TEMPLATE_session.md`, `TEMPLATE_handoff.md`.
