# Agents

Empty until the project is staffed. The `spawn-agents` skill writes definitions here from the
approved requirements and architecture, after intake and shaping.

`_templates/` holds the three starting shapes:

- `AGENT-TEMPLATE.md` — a builder that owns one bounded slice and edits code.
- `REVIEWER-TEMPLATE.md` — read-only, adversarial, verifies before a task can be marked done.
- `RESEARCHER-TEMPLATE.md` — read-only, answers one question with a recommendation.

Copy a template, do not edit the templates in place.

Every agent file here has a matching line in `docs/04-agents.md`, and nothing is listed there
without a file here. If the two disagree, the files are the truth and the roster is stale.

Rules that hold for every agent regardless of template:

- One task ID per run, from `tracking/BACKLOG.md`.
- Declared paths only. Scope creep is refused and reported, not absorbed.
- A short structured report back to the orchestrator, never a transcript.
- Backlog state updated before returning.
- Failures reported with the real output.
- No agent marks its own work done.
