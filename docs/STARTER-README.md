# Project starter pack

An empty project scaffold wired for Claude Code: documentation, session logs, an
intake interview, subagent staffing, and session close-out.

Nothing here knows what the project is yet. That is on purpose.

## How to start

1. Open Claude Code in this directory.
2. Describe your idea in your own words. It does not need to be well formed.
3. Claude will interview you — who it is for, what it must do, constraints — and write
   `docs/01-requirements.md`. Approve it before it builds anything.
4. It then shapes an architecture and a backlog, and writes the specialized subagents this
   project needs into `.claude/agents/`.
5. Work runs through those subagents, tracked by task ID in `tracking/BACKLOG.md`.
6. Say "wrap up" at the end of a session. It writes a handoff so the next session resumes cold.

## Layout

```
CLAUDE.md              operating instructions for Claude in this project
docs/
  00-idea.md           your original idea, verbatim
  01-requirements.md   the interview outcome (source of truth for scope)
  02-architecture.md   components, data flow, storage
  04-agents.md         roster: which subagent owns what
  decisions/           ADRs for choices that are costly to reverse
session-logs/          what happened, per session, plus handoffs
tracking/
  STATUS.md            current state, read first every session
  BACKLOG.md           tasks by ID, owner agent, state
.claude/
  skills/              intake, spawn-agents, start-session, end-session
  agents/              specialized subagents (written during staffing)
```

## Skills

- `/intake` — run the requirements interview on a raw idea.
- `/spawn-agents` — write the project's specialized subagents from the requirements.
- `/start-session` — orient at the start of a session.
- `/end-session` — write the session log and handoff, update status, list deferrals.

## Renaming

Rename this directory to the project once it has a name, and update the title line of
`docs/README.md`. Nothing else hardcodes the path.
