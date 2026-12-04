# Playground: lean coding kit

Four files for running work tickets with Claude Code on Sonnet. They are installed once for all projects. Each project keeps its own work files.

| File | What it does |
|---|---|
| `.claude/skills/ticket-plan/SKILL.md` | `/ticket-plan TICKET-NO`: reads one ticket, writes a plan, waits for approval |
| `.claude/skills/ticket-dev/SKILL.md` | `/ticket-dev TICKET-NO`: writes code and tests, gives you test commands to run, calls the reviewer, commits locally, writes the PR description |
| `.claude/skills/ticket-fix/SKILL.md` | `/ticket-fix TICKET-NO`: fixes pasted PR review comments, commits locally, drafts a reply per comment |
| `.claude/agents/reviewer.md` | Runs the built-in `/code-review` once, then checks the diff against the plan and flags test changes that alter behavior. Reports only, never fixes |

## Install (once, for all projects)

```
mkdir -p ~/.claude/skills ~/.claude/agents
cp -R .claude/skills/ticket-* ~/.claude/skills/
cp .claude/agents/reviewer.md ~/.claude/agents/
```

Run it again after you change the kit here.

## Work files (per project)

The skills write into `.claude-work/` at the project root and create it when needed:

```
<project>/.claude-work/
  tasks/TICKET-NO-ticket-title.md   progress; a new session resumes from it
  agents/TICKET-NO.md               the plan
  pr/TICKET-NO.md                   PR description, written when the code is done
```

No logs or other folders. Keep `.claude-work/` out of git.

## Flow

1. `/ticket-plan TICKET-NO` and approve the plan.
2. `/ticket-dev TICKET-NO`. In a new session, the same command resumes from the task file. Run the test commands it gives you and paste the results.
3. Copy the PR description from `.claude-work/pr/TICKET-NO.md`. Push yourself.
4. Review comments: `/ticket-fix TICKET-NO` and paste them.

The older, heavier agent-kit is in git history (commit 51fa1b2).
