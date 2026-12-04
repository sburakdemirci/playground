---
name: ticket-fix
description: Fix PR review comments on a finished ticket. Run with /ticket-fix followed by the ticket number, then paste the comments.
argument-hint: [ticket-number]
arguments: [ticket]
disable-model-invocation: true
model: sonnet
---

Fix the PR review comments for ticket $ticket.

All work files live in `${CLAUDE_PROJECT_DIR}/.claude-work/`. Create its `tasks/`, `agents/` and `pr/` folders if they are missing.

1. Read `${CLAUDE_PROJECT_DIR}/.claude-work/tasks/$ticket-*.md` first. Read the PR comments Burak pasted in this chat. If there are none, ask for them once.
2. Work on branch `ticket/$ticket`. Fix each comment. Touch only the code the comment is about.
3. Test rules from `/ticket-dev` apply: adapt existing tests only mechanically, never change what a test checks. If a comment asks for a behavior change, ask Burak first.
4. You cannot run tests here. Give Burak the exact commands in one bash code block and stop. Fix failures until green.
5. If the fixes add up to more than about 20 changed lines, call the `reviewer` agent once and fix what it finds.
6. Commit locally with a short message. Never push.
7. Add a `## PR comments` section to the task file: one line per comment, what you did.
8. Draft a reply for each comment: one or two short sentences in plain English, for readers whose first language is not English. No idioms.

## Asking Burak
- Problem: one sentence.
- Why I am stuck: one sentence.
- Options: a) recommended, b), c). One line each.
- Recommendation: a, with a one-line reason.
No code or logs in the question. Give file paths instead.
