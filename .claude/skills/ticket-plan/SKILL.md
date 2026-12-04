---
name: ticket-plan
description: Plan one ticket before any code is written. Run with /ticket-plan followed by the ticket number.
argument-hint: [ticket-number]
arguments: [ticket]
disable-model-invocation: true
model: sonnet
---

Plan ticket $ticket. Do not write or change code.

All work files live in `${CLAUDE_PROJECT_DIR}/.claude-work/`. Create its `tasks/`, `agents/` and `pr/` folders if they are missing.

1. Look for `${CLAUDE_PROJECT_DIR}/.claude-work/tasks/$ticket-*.md`. If it exists, read it first and continue from its Next line. If not, create `${CLAUDE_PROJECT_DIR}/.claude-work/tasks/$ticket-<short-title-in-kebab-case>.md` in the format below.
2. Read the ticket text Burak gave in this chat. If there is none, ask for it once. Read only the EDD sections and code it touches. No full-repo scans.
3. Write the plan to `${CLAUDE_PROJECT_DIR}/.claude-work/agents/$ticket.md`:
   - **Goal**: one line.
   - **Out of scope**: what this ticket will not touch.
   - **Steps**: numbered. Each step names the files it changes and the tests it adds or adapts.
   - **Behavior changes**: any existing behavior that changes. Write "none" if none.
   - **Open questions**: only real ones.
4. If the ticket is too big for one session, split it into parts in the same file and say so.
5. Update the task file. Show a 5-line summary and stop. Wait for Burak's approval or changes. When he approves, set Status to `plan approved`.

## Task file format
```
# $ticket: <ticket title>
Status: planning | plan approved | coding | waiting for test results | in review | done
Plan: .claude-work/agents/$ticket.md
Branch: ticket/$ticket
## Done
- <date>: <one line>
## Next
- <the one next action>
## Waiting on Burak
- <question, or "nothing">
## Tests changed
- <test>: <why>, or "none"
```
Keep it short. It is the state another session resumes from.

## Asking Burak
- Problem: one sentence.
- Why I am stuck: one sentence.
- Options: a) recommended, b), c). One line each.
- Recommendation: a, with a one-line reason.
No code or logs in the question. Give file paths instead.
