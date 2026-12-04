---
name: ticket-plan
description: Plan one sub-ticket before any code is written. Run with /ticket-plan followed by the sub-ticket id or path.
argument-hint: [sub-ticket id or path]
disable-model-invocation: true
model: sonnet
---

Plan sub-ticket $ARGUMENTS. Do not write or change code.

1. Read the sub-ticket. Read only the EDD sections and code it touches. No full-repo scans.
2. Write the plan to `agents/<ticket-id>.md`:
   - **Goal**: one line.
   - **Out of scope**: what this ticket will not touch.
   - **Steps**: numbered. Each step names the files it changes and the tests it adds or adapts.
   - **Behavior changes**: any existing behavior that changes. Write "none" if none.
   - **Open questions**: only real ones.
3. If the sub-ticket is too big for one session, split it into parts in the same file and say so.
4. Show a 5-line summary and stop. Wait for Burak's approval or changes.

When you need Burak, ask like this:
- Problem: one sentence.
- Why I am stuck: one sentence.
- Options: a) recommended, b), c). One line each.
- Recommendation: a, with a one-line reason.
No code or logs in the question. Give file paths instead.
