# Documentation index

`docs/` describes what the system **is**. `session-logs/` records what **happened**.
If a document here is out of date with the code, it is a bug — fix it in the same run.

- [00-idea.md](00-idea.md) — the user's original idea, verbatim, before any interpretation.
- [01-requirements.md](01-requirements.md) — outcome of the intake interview. Source of truth for scope.
- [02-architecture.md](02-architecture.md) — components, data flow, storage, external services.
- [04-agents.md](04-agents.md) — which specialized subagent owns what.
- [decisions/](decisions/) — one ADR per choice that is expensive to reverse.

Conventions:
- Absolute dates, never relative ones.
- Cross-link with `[[file-name]]`.
- No pipe tables. Prose or plain lists.
- State open questions as open questions. Do not fill a gap with a guess and leave it unmarked.
