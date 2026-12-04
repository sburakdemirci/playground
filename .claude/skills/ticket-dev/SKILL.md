---
name: ticket-dev
description: Implement an approved sub-ticket plan, then review and commit. Run with /ticket-dev followed by the ticket id.
argument-hint: [ticket-id]
disable-model-invocation: true
model: sonnet
---

Implement the approved plan in `agents/$ARGUMENTS.md`.

## Resume first
Read `tasks/$ARGUMENTS-*.md` before anything else. Continue from its Status and Next line. Do not redo steps listed under Done. Update the file after every step below, so another session can pick up from it.

## Rules
- Follow the plan. Do not touch code outside it. If the plan is wrong, stop and ask Burak.
- Match the style of the code around you. Small, clear functions. Clear names. No dead code. No new dependencies without asking.
- Write tests for every new behavior.
- Existing tests: you may adapt them mechanically (compile errors, a new parameter, a renamed type). Never change what a test checks to make new code pass. If a test fails because behavior changed, stop and ask Burak, unless the plan lists that change.
- List every existing test you changed, with one line on why, in the task file under Tests changed.

## Steps
1. Work on branch `ticket/$ARGUMENTS`. Create it if it does not exist. Status: `coding`.
2. Write the code and tests.
3. You cannot run tests here. Give Burak the exact commands in one bash code block, set Status to `waiting for test results`, and stop.
4. Fix failures. Repeat step 3 until green.
5. Call the `reviewer` agent. Status: `in review`. Fix real issues. Ask Burak about anything unclear.
6. Commit locally with a short message. Never push. Status: `done`.

## Asking Burak
- Problem: one sentence.
- Why I am stuck: one sentence.
- Options: a) recommended, b), c). One line each.
- Recommendation: a, with a one-line reason.
No code or logs in the question. Give file paths instead. Write the question under Waiting on Burak in the task file too.
