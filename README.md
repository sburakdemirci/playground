# Playground: lean coding kit

Three files for running work tickets with Claude Code on Sonnet.

| File | What it does |
|---|---|
| `.claude/skills/ticket-plan/SKILL.md` | `/ticket-plan ID`: reads one sub-ticket, writes a plan to `agents/`, waits for approval |
| `.claude/skills/ticket-dev/SKILL.md` | `/ticket-dev ID`: writes code and tests, gives you test commands to run, calls the reviewer, commits locally, writes the PR description |
| `.claude/agents/reviewer.md` | Reviews the branch diff with a fresh context and flags test changes that alter behavior |

## Install

Copy `.claude/` into the project root. It uses three folders in the project:

- `tasks/`: one progress file per Jira ticket, named `TICKET-NO-ticket-title.md`. This is the durable state: a new session reads it and continues.
- `agents/`: the plan for each ticket.
- `pr/`: the PR description, written only when the code is done.

No logs or other folders. Add `agents/` and `pr/` to the project's `.gitignore`.

## Flow

1. `/ticket-plan ID` and approve the plan.
2. `/ticket-dev ID`. In a new session, the same command resumes from `tasks/`. Run the test commands it gives you and paste the results.
3. Read the PR description in `pr/ID.md`. Push yourself.

The older, heavier agent-kit is in git history (commit 51fa1b2).
