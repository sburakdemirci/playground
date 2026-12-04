---
name: ticket-dev
description: Implement an approved sub-ticket plan, then review and write the PR description. Run with /ticket-dev followed by the ticket id.
argument-hint: [ticket-id]
disable-model-invocation: true
model: sonnet
---

Implement the approved plan in `agents/$ARGUMENTS.md`.

## Rules
- Follow the plan. Do not touch code outside it. If the plan is wrong, stop and ask Burak.
- Match the style of the code around you. Small, clear functions. Clear names. No dead code. No new dependencies without asking.
- Write tests for every new behavior.
- Existing tests: you may adapt them mechanically (compile errors, a new parameter, a renamed type). Never change what a test checks to make new code pass. If a test fails because behavior changed, stop and ask Burak, unless the plan lists that change.
- List every existing test you changed, with one line on why.

## Steps
1. Work on branch `ticket/$ARGUMENTS`. Create it if it does not exist.
2. Write the code and tests.
3. You cannot run tests here. Give Burak the exact commands in one bash code block, then stop and wait for the results.
4. Fix failures. Repeat step 3 until green.
5. Call the `reviewer` agent. Fix real issues. Ask Burak about anything unclear.
6. Commit locally with a short message. Never push.
7. Only when the code is done (tests green, review clean), write the PR description to `pr/$ARGUMENTS.md` (format below) and show it.

## PR description
Plain English for readers whose first language is not English. Short sentences. No idioms or slang. Explain any term a newcomer might not know.
- **What changed**: 2-4 bullets.
- **Why**: one or two sentences.
- **Tests changed**: each existing test you changed and why, or "none".
- **How to check it**: numbered steps a reviewer can follow.

## Asking Burak
- Problem: one sentence.
- Why I am stuck: one sentence.
- Options: a) recommended, b), c). One line each.
- Recommendation: a, with a one-line reason.
No code or logs in the question. Give file paths instead.
