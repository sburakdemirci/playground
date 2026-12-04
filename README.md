# Playground: lean coding kit

Four files for running work tickets with Claude Code on Sonnet.

| File | What it does |
|---|---|
| `.claude/skills/ticket-plan/SKILL.md` | `/ticket-plan TICKET-NO`: reads one ticket, writes a plan to `agents/`, waits for approval |
| `.claude/skills/ticket-dev/SKILL.md` | `/ticket-dev TICKET-NO`: writes code and tests, gives you test commands to run, calls the reviewer, commits locally, writes the PR description |
| `.claude/skills/ticket-fix/SKILL.md` | `/ticket-fix TICKET-NO`: fixes pasted PR review comments, commits locally, drafts a reply per comment |
| `.claude/agents/reviewer.md` | Runs the built-in `/code-review` once, then checks the diff against the plan and flags test changes that alter behavior. Reports only, never fixes |

## Install

Copy `.claude/` into the project root. It uses three folders in the project:

- `tasks/`: one progress file per Jira ticket, named `TICKET-NO-ticket-title.md`. This is the durable state: a new session reads it and continues.
- `agents/`: the plan for each ticket.
- `pr/`: the PR description, written only when the code is done.

No logs or other folders. Add `agents/` and `pr/` to the project's `.gitignore`.

## Flow

1. `/ticket-plan TICKET-NO` and approve the plan.
2. `/ticket-dev TICKET-NO`. In a new session, the same command resumes from `tasks/`. Run the test commands it gives you and paste the results.
3. Copy the PR description from `pr/TICKET-NO.md`. Push yourself.
4. Review comments: `/ticket-fix TICKET-NO` and paste them.

The older, heavier agent-kit is in git history (commit 51fa1b2).
