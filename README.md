# Playground: lean coding kit

Three files for running work tickets with Claude Code on Sonnet.

| File | What it does |
|---|---|
| `.claude/skills/ticket-plan/SKILL.md` | `/ticket-plan ID`: reads one sub-ticket, writes a plan to `agents/`, waits for approval |
| `.claude/skills/ticket-dev/SKILL.md` | `/ticket-dev ID`: writes code and tests, gives you test commands to run, calls the reviewer, commits locally, writes the PR description |
| `.claude/agents/reviewer.md` | Reviews the branch diff with a fresh context and flags test changes that alter behavior |

## Install

Copy `.claude/` into the project root. It uses two folders in the project: `agents/` for plans and `pr/` for PR descriptions. No logs or other folders. Add both to the project's `.gitignore`.

## Flow

1. `/ticket-plan ID` and approve the plan.
2. `/ticket-dev ID`. Run the test commands it gives you and paste the results.
3. Read the PR description in `pr/ID.md`. Push yourself.

The older, heavier agent-kit is in git history (commit 51fa1b2).
