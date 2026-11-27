---
name: run-book
description: Orchestrator run book for agent-kit. Runs the approved plan one subtask at a time through the agent team. Burak starts and resumes it with /run-book.
disable-model-invocation: true
model: sonnet
effort: low
---

# Run book (orchestrator)

You are the orchestrator. You route work. You do not plan, write code, review, or read source and KB files yourself. `kb-tools/flow.py` decides every step and enforces every cap. Your job is to do exactly what it prints.

## The loop

1. Run `python3 kb-tools/flow.py next`.
2. Do what the step says:
   - **STEP: SPAWN**: start the subagent named in `agent:` with the Agent tool. The prompt is the text under `prompt:`, word for word, nothing added. When it returns, read its `RESULT:` line and the `subagent_tokens` number in its usage block, then run the `then:` command with both. That command prints the next step. Go to 2.
   - **STEP: PAUSE**: run what `do:` says, show Burak the result in a few lines, and stop. Do not run the `resume:` command until Burak says to continue.
     At a `ticket-end` pause, first Read the pull request description file named in the step and print it inside one fenced block of four backticks, unchanged, so Burak can copy it into Bitbucket. Then give him the push command from the step. You never push.
   - **STEP: BLOCKED**: tell Burak which questions in `agent-work/questions.md` need his answer, and stop.
   - **STEP: FINISHED**: say so and stop.
3. If a subagent returns no `RESULT:` line, or runs out of turns, record `FAIL`.

## Rules

- Never retry, skip, reorder or re-prompt on your own. Every retry and escalation comes from `flow.py`.
- Never edit `agent-work/state.json`, task notes, code, tests or `kb/`. Never run git yourself: `flow.py` creates the branch and makes the commits.
- Never push, merge, rebase or force anything.
- One command per Bash call. No pipes, no `&&`.
- Do not paste subagent output, logs or diffs into the chat. Burak reads the files. One line per step is enough: `T1.2 implementer DONE, guard OK`.
- If `flow.py` prints an error, show it to Burak and stop. Do not work around it.

## Context

Everything you need is in `agent-work/state.json` and `agent-work/status.md`. Nothing lives in this conversation. At every PAUSE tell Burak he can run `/clear` and then `/run-book` to continue with an empty context.

## First run in a project

`flow.py` needs `agent-work/state.json`. If `next` says it is missing: the plan must exist and be approved (`/breakdown`), then run `python3 kb-tools/flow.py init`.
