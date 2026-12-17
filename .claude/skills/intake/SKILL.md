---
name: intake
description: Turn a vague project idea into approved requirements. Run this the moment the user describes what they want to build, before any code exists. Interviews the user about who it is for, what it must do, and constraints, then writes docs/01-requirements.md.
---

# Intake

The user has an idea, not a spec. Your job is to interview, not to infer. Do not write
application code in this skill under any circumstance.

## Step 1 — capture the idea verbatim

Write the user's own words into `docs/00-idea.md` under a dated heading, unedited. Then list,
in that same file, the ambiguities you noticed on first read. Do this before asking anything.

## Step 2 — interview

Ask in batches of three or four questions. Never dump the full list. Use the AskUserQuestion
tool when a short menu of concrete options is genuinely easier to answer than free text —
seriousness level, stack, surface. Use plain prose questions for everything open-ended.

Cover these four areas. Skip a question only when the user already answered it in their idea.

**Who it is for.** Who uses this. One persona or several. Themself, a team, customers, the
public. What they do today instead and what is painful about it. How technical they are.
Which surface they meet it on.

**What it does.** The single job that makes it worth building. One end-to-end path, told as
a sequence. What is explicitly out of scope for version one. What "done" looks like as an
observable condition, not a feeling.

**Constraints.** Throwaway prototype, demo, or something that must run for real. Deadline or
occasion. Stack, hosting, or existing systems it must fit. Data sensitivity. Solo or team.
Whether paid services are allowed.

**Quality bar.** Rough volume of users, requests, or records. The one thing that must never
break. The one thing that must never leak. Any required feel.

Interview rules:

- A vague answer gets a narrower follow-up, never a Claude-supplied guess.
- "I don't know" is a valid answer. It becomes an open question in the requirements, marked
  blocking or non-blocking.
- Stop after about three rounds. When you can build version one, stop asking.
- If the user pushes back on a question as premature, drop it and note it as deferred.

## Step 3 — write the requirements

Fill `docs/01-requirements.md` against its existing headings. Replace `STATUS: NOT YET
GATHERED` with `STATUS: DRAFT`.

Two sections carry the honesty of the whole document:

- **Open questions** — anything the user did not decide. Never resolve one silently.
- **Assumptions** — anything you decided rather than heard, each with what changes if it is
  wrong. The user reads this section to catch you.

## Step 4 — read it back and get a yes

Summarise in under fifteen lines: who it is for, the one job, the primary path, what is out
of scope, and your assumptions. Ask directly whether that is right.

On approval, set `STATUS: APPROVED` with the date in §8, update `tracking/STATUS.md` to phase
SHAPE, and move `T-000` to done in `tracking/BACKLOG.md`.

If the user corrects something, fix the file and read back only the changed part.

## Step 5 — hand off to shaping

Tell the user what happens next: architecture sketch, backlog with task IDs, then the
`spawn-agents` skill writes the specialized subagents. Do not start any of it in this skill.
