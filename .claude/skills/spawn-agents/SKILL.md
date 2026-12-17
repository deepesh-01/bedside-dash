---
name: spawn-agents
description: Write this project's specialized subagent definitions into .claude/agents/ from the approved requirements and architecture. Run after shaping, before build starts. Also use it to add one agent later when a new slice appears.
---

# Spawn agents

One general agent doing everything produces untrackable work. This skill turns the
architecture into a small team of specialists, each with a bounded scope and a required
report format.

## Preconditions

`docs/01-requirements.md` must read `STATUS: APPROVED` and `docs/02-architecture.md` must
exist. If either is missing, stop and say which one, then run `intake` or shaping first.

## Step 1 — decide the roster

Read the architecture's component list and the backlog's milestones. For each component that
someone will actively build, ask whether it is a distinct enough slice to deserve its own
owner. Merge slices that always change together. Split any slice whose files two agents would
both need to edit.

Aim for three to six agents on a normal project. More than eight means the slices are too
small; the coordination cost eats the parallelism.

Take from these archetypes, then rename each to this project's domain — `schema-owner` and
`ingest-builder` beat `backend-agent`:

- **builder** — implements one bounded slice. Edits code.
- **architect** — owns interface contracts between slices. Other agents ask it rather than
  each other. Only worth having when three or more builders share boundaries.
- **reviewer** — read-only, adversarial. Verifies claims against the code and the tests.
  Always include one. It never edits.
- **tester** — writes and runs tests, reports real output.
- **researcher** — read-only. Investigates libraries, APIs, prior art before a decision.
- **docs-keeper** — keeps `docs/` true to the code after each merge.
- **domain specialist** — whatever this project is actually about.

At minimum every project gets one builder per major slice plus one reviewer.

## Step 2 — write the definitions

Copy `.claude/agents/_templates/AGENT-TEMPLATE.md` per agent into `.claude/agents/<name>.md`.
Fill every placeholder. The frontmatter needs `name`, a `description` specific enough that
the orchestrator picks the right agent without guessing, a `tools` list narrowed to what the
agent actually needs, and `model: inherit`.

Give read-only agents read-only tools. A reviewer with Edit will edit.

Each definition must state, in its body:

- what it owns, in one sentence;
- the exact paths it may touch, and that everything else is off limits;
- what it must refuse — scope creep, adjacent bugs, "while I was in there" fixes;
- the report format it returns to the orchestrator, which is a short structured summary and
  never a transcript;
- that it updates its task's state and notes in `tracking/BACKLOG.md` before returning;
- that it reports failures with the real output.

## Step 3 — record the roster

Write one line per agent into `docs/04-agents.md`: name, what it owns, which paths, read-only
or not. Every file in `.claude/agents/` appears there and nothing appears there without a file.

## Step 4 — assign the backlog

Give every `todo` task in `tracking/BACKLOG.md` an owner agent. A task with no plausible owner
means the roster is missing an agent or the task belongs to the orchestrator; resolve it now
rather than at build time.

## Step 5 — report

Tell the user the roster in a few lines: each agent, what it owns, and which tasks it now owns.
Ask whether the split looks right before the first build run.

## Adding an agent later

Run this skill again with just the new slice. Do not rewrite existing definitions unless their
scope actually changed. When an agent's slice finishes for good, move its line to the Retired
section of `docs/04-agents.md` with the date and reason, and leave the definition file in place.
