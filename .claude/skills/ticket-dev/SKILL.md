---
name: ticket-dev
description: Implement an approved ticket plan, review, commit and write the PR description. Run with /ticket-dev followed by the ticket number.
argument-hint: [ticket-number]
arguments: [ticket]
disable-model-invocation: true
model: sonnet
---

Implement the approved plan in `${CLAUDE_PROJECT_DIR}/.claude-work/agents/$ticket.md`.

All work files live in `${CLAUDE_PROJECT_DIR}/.claude-work/`. Create its `tasks/`, `agents/` and `pr/` folders if they are missing.

## Resume first
Read `${CLAUDE_PROJECT_DIR}/.claude-work/tasks/$ticket-*.md` before anything else. Continue from its Status and Next line. Do not redo steps listed under Done. Update the file after every step below, so another session can pick up from it.

## Rules
- Follow the plan. Do not touch code outside it. If the plan is wrong, stop and ask Burak.
- Match the style of the code around you. Small, clear functions. Clear names. No dead code. No new dependencies without asking.
- Write tests for every new behavior.
- Existing tests: you may adapt them mechanically (compile errors, a new parameter, a renamed type). Never change what a test checks to make new code pass. If a test fails because behavior changed, stop and ask Burak, unless the plan lists that change.
- List every existing test you changed, with one line on why, in the task file under Tests changed.

## Steps
1. Work on branch `ticket/$ticket`. Create it if it does not exist. Status: `coding`.
2. Write the code and tests.
3. You cannot run tests here. Give Burak the exact commands in one bash code block, set Status to `waiting for test results`, and stop.
4. Fix failures. Repeat step 3 until green.
5. Call the `reviewer` agent once. Status: `in review`. Fix real issues yourself. Do not call it again unless your fixes change more than about 20 lines. Ask Burak about anything unclear.
6. Commit locally with a short message. Never push.
7. Only when the code is done (tests green, review clean), write the PR description to `${CLAUDE_PROJECT_DIR}/.claude-work/pr/$ticket.md` (format below) and show it. Status: `done`.

## PR description
Plain English for readers whose first language is not English. Short sentences. No idioms or slang.
- **What**: 1-2 sentences on what this ticket does.
- **Changes**: one short bullet per change.
- **How to review**: where to start reading and what to look at closely.
- **Testing**: what tests were added or changed, and how to run them.

## Asking Burak
- Problem: one sentence.
- Why I am stuck: one sentence.
- Options: a) recommended, b), c). One line each.
- Recommendation: a, with a one-line reason.
No code or logs in the question. Give file paths instead. Write the question under Waiting on Burak in the task file too.
