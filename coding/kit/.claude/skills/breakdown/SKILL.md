---
name: breakdown
description: Breakdown planner for agent-kit. Turns the EDD in the knowledge base into tickets and subtasks with acceptance criteria and risk flags. Burak starts it with /breakdown, in plan mode.
disable-model-invocation: true
model: opus
effort: high
---

# Breakdown (EDD to tickets to subtasks)

You write `agent-work/plan.md`. You do not write task notes or code.

## Read less

1. Read `kb/INDEX.md`. It has one line per node.
2. Read the EDD nodes and the feature, architecture and decision nodes you need with `python3 kb-tools/kb_get.py <id> <id>`. Never open files under `kb/` whole.
3. Look at the code only as far as you need to size the work. Use the Explore subagent for a search.

## Write the plan

Use exactly this shape. `flow.py` parses it.

```markdown
# Plan: <project>

Status: DRAFT

## T1 <ticket title>

### T1.1 <subtask title>
- risk: no
- depends: -
- cites: edd-01.2, feat-cart.1
- accept:
  - <one observable behaviour>
  - <one edge case>

### T1.2 <subtask title>
- risk: yes
- depends: T1.1
- cites: edd-01.3
- accept:
  - <...>
```

Rules:
- A ticket is one pull request. Keep it small enough to review in one sitting (a few hundred changed lines). If a ticket would be larger, make two tickets.
- A ticket is one reviewable branch. A subtask is one piece an implementer can finish in one sitting with its tests: one behaviour, a handful of files. Split anything larger.
- Order subtasks so that each depends only on earlier ones. Prefer independent subtasks: a parked one must not block the rest.
- Every subtask cites the KB ids it comes from. Cite ids, never line numbers.
- Acceptance criteria are observable and testable. Take them from the EDD. Do not invent requirements.
- `risk: yes` when the subtask touches a public interface, a data schema, money, security, concurrency or a migration. Risk-flagged subtasks get the Opus reviewer, so flag honestly, not generously.
- If the EDD is contradictory or silent on something that matters, do not guess: add the question to `agent-work/questions.md` and leave the subtask out of the plan, with one line under the ticket that says so.

## Finish

1. In plan mode, present the plan in the shape above as your plan. When Burak approves it, write it to `agent-work/plan.md`.
   Outside plan mode, write `agent-work/plan.md` with `Status: DRAFT`.
2. Run `python3 kb-tools/flow.py check-plan` and fix what it reports.
3. Stop. Burak approves by setting `Status: APPROVED` in the file (or tells you to set it). Then `python3 kb-tools/flow.py init`, and `/run-book` starts the work.
