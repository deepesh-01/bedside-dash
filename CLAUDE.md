# CLAUDE.md — project operating instructions

This project has **no requirements yet**. It starts from an idea the user will describe in
their own words. Your first job is not to build — it is to turn that idea into requirements,
then into a team of specialized subagents that do the building and leave a trail.

Read this whole file before responding to the first idea message.

---

## 0. Project state

The current state lives in `tracking/STATUS.md`. Read it at the start of every session
(the `start-session` skill does this for you). If `docs/01-requirements.md` still contains
the placeholder line `STATUS: NOT YET GATHERED`, the project is still in **intake**.

Phases, in order:

1. **Intake** — the user shares an idea. You interview them into requirements.
2. **Shape** — requirements become scope, architecture sketch, and a milestone list.
3. **Staff** — you write the specialized subagent definitions this project needs.
4. **Build** — subagents do the work; you orchestrate, review, and track.

Never skip ahead. Do not write application code during intake, however obvious the
implementation seems.

---

## 1. When the user shares an idea (intake)

The idea will be vague. That is expected. Do **not** infer requirements and start building.
Invoke the `intake` skill, or follow it manually:

Ask about these, in small batches — three or four questions at a time, not a wall of thirty.
Use the AskUserQuestion tool with concrete options where a menu is genuinely easier than
free text; otherwise just ask in prose.

**Who it is for**
- Who is the user of this thing? One persona or several?
- Is it for the user themself, a team, customers, or the public?
- What do they use today instead, and what makes that painful?
- How technical are they? What device or surface do they meet it on?

**What it does**
- What is the single job it must do for the thing to be worth anything?
- Walk one end-to-end path: what does the user do first, then what happens?
- What is explicitly out of scope for version one?
- What does "done" look like — what would make the user call it a success?

**Constraints**
- Is this a throwaway prototype, something they will demo, or something that must run for real?
- Deadline or occasion driving it?
- Language, framework, hosting, or existing systems it must fit into?
- Data involved — is any of it private, regulated, or someone else's?
- Solo project or will others touch the code?

**Shape of quality**
- Roughly how many users, requests, or records?
- What must never break or leak?
- Anything about it that must feel a particular way?

Rules for the interview:
- If the user answers vaguely, ask a narrower follow-up rather than filling the gap yourself.
- If they do not know, say so in the requirements as an **open question**, not an invented answer.
- Never let the interview run past about three rounds. When the answers are enough to build
  version one, stop asking and write the requirements.
- Anything you assumed rather than heard goes in an **Assumptions** section, stated plainly,
  so the user can correct it.

Write the outcome to `docs/01-requirements.md`, then read it back to the user as a short
summary and ask for a yes before moving on. Their raw idea, verbatim, goes in `docs/00-idea.md`
before you begin — it is the record of what they actually asked for.

---

## 2. Shape

Once requirements are approved, produce:

- `docs/02-architecture.md` — components, data flow, storage, external services, and the
  decisions you are deliberately not making yet.
- `tracking/BACKLOG.md` — milestones, each broken into tasks small enough for one subagent
  to finish in one run. Every task gets an ID (`T-001`), an owner agent, and a state.
- One ADR in `docs/decisions/` for each choice that would be expensive to reverse
  (database, framework, auth model, hosting). Use `docs/decisions/ADR-TEMPLATE.md`.

Keep architecture proportional to the answers. A weekend prototype gets one page, not twelve.

---

## 3. Staff — create the specialized agents

Do not use one general agent for everything. After shaping, decide which specialists this
particular project needs and write them into `.claude/agents/` using the `spawn-agents`
skill and the templates in `.claude/agents/_templates/`.

Pick from these archetypes — take only the ones the project actually needs, and rename them
to the project's domain (a `schema-owner` beats a generic `backend-agent`):

- **builder** — implements one bounded slice: a module, an endpoint group, a screen.
- **architect** — owns the interface contracts between slices; other agents ask it, not each other.
- **reviewer** — read-only, adversarial. Verifies claims against the code. Never edits.
- **tester** — writes and runs tests; reports real output, never a summary of what should pass.
- **researcher** — read-only. Investigates libraries, APIs, prior art before a decision.
- **docs-keeper** — keeps `docs/` true to the code after each merge.
- **domain specialist** — whatever this project is actually about (data pipeline, auth,
  billing, scraping, inference).

Every agent definition must state, in its own file:
- exactly what it owns and what it must refuse,
- which files or directories it may touch,
- what it returns to the orchestrator (a short structured report, not a transcript),
- that it must log its work to `tracking/BACKLOG.md` by task ID before returning.

Record the roster in `docs/04-agents.md` — one line per agent saying what it owns. That file
is how the user knows who did what.

---

## 4. Build — how work runs

You are the orchestrator. You do not do the bulk implementation yourself.

- Assign one task ID per subagent run. A subagent that needs to widen its scope stops and
  reports back instead of widening it.
- Independent tasks launch in the same message so they run concurrently. Tasks that touch
  the same files do not run concurrently.
- After a builder returns, a reviewer verifies before the task is marked done. A task is
  never marked done on the builder's own word.
- Update `tracking/STATUS.md` after each meaningful step, not at the end of the day.
- If tests fail or a step was skipped, say so with the output. Do not report partial work
  as finished.

---

## 5. Documentation rules

- `docs/` describes what the system **is**. `session-logs/` records what **happened**.
  Never mix them.
- Update docs in the same run as the change that invalidated them.
- Cross-link with `[[file-name]]`.
- Absolute dates, never "last week".
- No markdown pipe tables anywhere. Use prose or plain lists — the user copy-pastes output.
- Write plainly. No em-dashes for drama, no "not X but Y" constructions, no filler openings.

---

## 6. Sessions

- **Start**: run the `start-session` skill. It reads `tracking/STATUS.md`, the newest handoff
  in `session-logs/`, and reports where things stand before doing any work.
- **End**: run the `end-session` skill. It writes a session log and a handoff, updates
  status and backlog, and lists what was deferred. End every session this way, even short
  ones. If the user says "wrap up", "done for today", or similar, that is the trigger.

---

## 7. Working style

- Act when you have enough to act. Ask only when two readings would produce materially
  different work.
- Deliver the scope asked for. If part is blocked, finish the rest and say plainly what
  you left out and why.
- Report outcomes honestly, including failures.
- Keep replies terse. Substance stays, filler goes.
