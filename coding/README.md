# agent-kit

A reusable Claude Code system that executes a large engineering project from a design document (EDD, engineering design document) with an Opus and Sonnet agent team. It is built for a hard token budget and for a company machine where hooks are locked.

Built from `agent-kit-design.md` (Burak, 2026-11-26/27). Everything here is invented sample material. No company content.

## The idea in one paragraph

The expensive part of an agent team is not the coding. It is the routing, the retries, the re-reading and the long orchestrator context. agent-kit moves all of that out of the model and into Python scripts that cost zero tokens. A state machine (`flow.py`) decides every next step, counts every attempt, runs the guard checks, makes the commits and writes the status file. The orchestrator model only starts the subagent it is told to start and passes one verdict word back. Agents read the knowledge base (KB) one node at a time through an index, and test runs print only what failed.

## What is in this folder

| Path | What it is |
|---|---|
| `install.py` | Copies the kit into a project, hides it from git, reads the managed settings, writes permission rules |
| `kit/.claude/agents/` | 10 subagents: task-planner, test-writer, implementer, implementer-deep, advisor, reviewer, reviewer-deep, librarian, pr-writer, Explore (override) |
| `kit/.claude/skills/` | 3 skills: `/kb-fix`, `/breakdown`, `/run-book` |
| `kit/kb-tools/` | 12 Python scripts, standard library only |
| `kit/agent-work/` | Templates: task note, questions, KB proposals |
| `sample/` | Invented test material: tiny repo, messy KB, two section EDD, plan and task notes |
| `tests/run_demo.py` | End to end test of everything, 81 checks, no AI called |

## Where the tokens are saved

| Mechanism | How |
|---|---|
| Routing by script | `flow.py next` prints the step. The orchestrator never plans, retries or re-prompts on its own |
| Hard caps in code | implementer 2 attempts, implementer-deep 1 (2 on a risky task), reviewer 2 rounds, advisor 2 calls per subtask and 10 lines, `maxTurns` on every agent |
| Opus only where it pays | breakdown, task-planner, advisor, reviewer-deep. Everything else is Sonnet. No Haiku. `Explore` is overridden so search never runs on Opus |
| Read one node | `kb_get.py <id>` returns one section. `kb/INDEX.md` has one line per node. Nobody opens whole KB files or the whole EDD |
| Trimmed test output | `run_tests.py` prints failing tests only. The full log stays in `agent-work/logs/` |
| Small orchestrator context | Subagents answer with one `RESULT:` line. Findings go to files, not to the chat. All state is on disk, so `/clear` at any pause loses nothing |
| No AI rewriting | KB text moves verbatim by script. The AI writes only the move plan and one line summaries for files. Heading summaries are the first sentence of the text, taken by script |
| Run book in a skill | Subagents never load it. Three agents also skip `CLAUDE.md` (`omitClaudeMd`) |
| Spend checkpoint | After the first subtask the run stops and reports tokens per agent and per model |

## Install

Run it yourself in a terminal, outside Claude Code. It writes the permission rules, and an agent should never write its own.

```bash
python3 /path/to/coding/install.py /path/to/project
```

It asks for any config value that is missing. Or pass them: `--project-name`, `--test-command`, `--lint-command`, `--test-paths`, `--source-paths`, `--kb`. Running it again is safe. `--force` updates kit files that changed.

What it does:

1. Copies the kit into the project.
2. Hides it from git through `.git/info/exclude`. The shared `.gitignore` is not touched.
3. Reads the managed settings file of the machine and writes permission rules to `.claude/settings.local.json`. A rule the managed settings deny is not added and is reported with ❌. If the managed file is not found, it says so and writes the rules unchecked.
4. Writes `agent-kit.config.json`.
5. Runs the environment checks (python3, git, test command, config, kit files).

Then start Claude Code **from the repository root**. The sandbox only lets commands write inside the folder Claude Code was started in, and `flow.py` needs to write to `.git` to commit [\[6\]](https://code.claude.com/docs/en/sandboxing).

## KB fix pass

Run once per knowledge base. In Claude Code: `/kb-fix`.

1. **Inventory.** `kb_inventory.py` lists every file and section with a ref (`S3`, `S3.2`) and finds duplicates, possible contradictions, dangling links and oversized sections. Zero tokens.
2. **Move plan.** The librarian (Sonnet) proposes where each section goes, as table rows in `agent-work/kb-fix/move-plan.md`.
3. **Pause.** You review the rows and set `Status: APPROVED`. Nothing is applied before that.
4. **Apply.** `kb_apply.py` moves the text verbatim and proves it: every moved section must be found unchanged in its new file. Contradictions go to `agent-work/questions.md`, not to the AI.
5. **Summaries and index.** Ids are assigned and written back, the librarian writes one line per file, `INDEX.md` is generated.
6. **Report.** `agent-work/kb-fix/fix-report.md`, one ✅ ⚠️ ❌ line per check.

The original KB is only ever read. The fixed KB is a new folder, so the original is the backup. You promote it yourself:

```bash
cp -R agent-work/kb-fix/out ~/kb-central
```

```bash
python3 /path/to/coding/install.py . --kb ~/kb-central
```

Then make the project's read only snapshot, with the EDD split by headings into `kb/edd/`:

```bash
python3 kb-tools/kb_snapshot.py --edd path/to/edd.md
```

## Daily use

1. Plan mode on (Shift+Tab), then `/breakdown`. Opus writes `agent-work/plan.md`: tickets, subtasks, acceptance criteria, risk flags, all citing KB ids. `flow.py check-plan` rejects a plan that cites an id that does not exist. You approve by setting `Status: APPROVED`.
2. `/run-book`. It runs one subtask at a time:
   task-planner writes the task note → test-writer writes failing tests → reviewer checks the tests → implementer codes until green → guard checks → commit (tests, then code) → reviewer checks the diff.
3. The run stops by itself at every pause: after the first subtask (calibration and spend report), at each ticket end (your diff review, with the pull request description ready to copy), and when only parked subtasks are left.
4. At a pause: read, then `/clear`, then `/run-book`. The run continues from `agent-work/state.json`.
5. A question for you is in `agent-work/questions.md`. Write the answer there, then:

```bash
python3 kb-tools/flow.py unpark T1.2 --to impl
```

Useful any time, zero tokens: `python3 kb-tools/flow.py status`, `python3 kb-tools/spend.py report`, `python3 kb-tools/env_check.py`.

### Pull requests that are easy to read

One ticket is one branch and one pull request. The kit never pushes and never opens a pull request: you do both.

- **The code.** Implementers must keep the diff to what the task needs: no reformatting or renaming of code they did not have to touch, clear names, small functions, comments that say why. The reviewer checks exactly this, next to correctness. The breakdown keeps a ticket small enough to review in one sitting.
- **The history.** Commits are in reading order: `T1.1 tests: ...`, then `T1.1: ...`, then `T1.1 fix: ...` if the review asked for one.
- **The description.** At ticket end a script collects the facts (acceptance criteria, commits, changed files, what was left out). The `pr-writer` agent (Sonnet, low effort) turns them into a description of 30 lines at most: What, Changes, How to review, Testing, Not in this pull request. A script checks it (title line, headings, length, no table, no code block, no HTML). If it fails, a plain script-made description is used instead, so there is always one.
- **Where you get it.** The orchestrator prints it in one code block at the ticket end pause, with the push command. The file is `agent-work/pr/<ticket>.md`. The first line is the title, the rest is the body.

It is written for Bitbucket, which renders Markdown in pull request descriptions and does not accept arbitrary HTML [\[7\]](https://support.atlassian.com/bitbucket-cloud/docs/markup-comments/) [\[8\]](https://confluence.atlassian.com/bitbucketserver/markdown-syntax-guide-776639995.html). Only headings, bullets and inline code are used.

```bash
git push -u origin agent/T1-your-ticket
```

### What happens when things go wrong

| Event | What the kit does |
|---|---|
| Implementer fails twice | implementer-deep gets one attempt |
| Still failing, or any GATE | advisor: APPROVE, REVISE (one more attempt) or ASK_BURAK |
| ASK_BURAK, or the ladder is used up | Question to `questions.md`, subtask parked, its uncommitted work goes to a git stash, work continues on independent subtasks |
| Reviewer asks for changes | Back to the implementer. After 2 rounds the advisor decides |
| Implementer edits a test | Rejected. The tests are restored from the test-writer's copy. The rejected version is kept in `agent-work/logs/` |
| A file outside the task's scope | GATE. Committed only if the advisor approves |
| Reviewer edits code | Subtask parked, the edit goes to a stash for you to look at |

## Guards without hooks

`flow.py` runs these after every task. A model cannot skip them, because the model does not run them.

| Guard | Check | Result |
|---|---|---|
| Test lock | Test files must equal the test-writer's approved copy | REJECT, tests restored |
| Scope guard | Changed files must be inside the task note's "Files in scope" | GATE |
| KB lock | `kb/` must match its sealed manifest of file hashes | REJECT |
| Tests | Green after code. Red after new tests (they must fail first) | REJECT |
| Lint | `lint_command` must pass, if set | REJECT |

Permission rules in `.claude/settings.local.json` back this up: allow only `python3 kb-tools/*`, `git status`, `git diff`, `git log` and the exact test and lint commands. Deny push, merge, rebase, reset, force, amend, package installs, and any edit to `kb/`, `kb-tools/`, `.claude/`, the config and the run state.

## Effort tuning

Starting values. Change them after the calibration pause, with the spend report in front of you.

| Role | Model | Effort | maxTurns | Where to change |
|---|---|---|---|---|
| Orchestrator (`/run-book`) | sonnet | low | | `.claude/skills/run-book/SKILL.md` |
| Breakdown (`/breakdown`) | opus | high | | `.claude/skills/breakdown/SKILL.md` |
| task-planner | opus | high | 15 | `.claude/agents/task-planner.md` |
| test-writer | sonnet | high | 30 | `.claude/agents/test-writer.md` |
| implementer | sonnet | medium | 40 | `.claude/agents/implementer.md` |
| implementer-deep | sonnet | high | 50 | `.claude/agents/implementer-deep.md` |
| advisor | opus | high | 8 | `.claude/agents/advisor.md` |
| reviewer | sonnet | high | 15 | `.claude/agents/reviewer.md` |
| reviewer-deep | opus | high | 15 | `.claude/agents/reviewer-deep.md` |
| librarian | sonnet | high | 25 | `.claude/agents/librarian.md` |
| pr-writer | sonnet | low | 8 | `.claude/agents/pr-writer.md` |
| Explore | sonnet | low | 12 | `.claude/agents/Explore.md` |

Edit these files by hand. Claude is denied edits under `.claude/` on purpose, so an agent cannot raise its own limits. The attempt caps are constants at the top of `kb-tools/flow.py`.

How to read the spend report:

- The main session is the largest row: the orchestrator is reading too much. Use `/clear` at every pause.
- task-planner is large: the subtasks are too big. Split them in the plan.
- implementer attempts are often 2 of 2: raise implementer effort to high, or make task notes more precise. Do not raise the caps first.
- reviewer-deep is large: fewer subtasks should carry `risk: yes`.

If the company sets the `CLAUDE_CODE_EFFORT_LEVEL` environment variable, it overrides every `effort` value above [\[1\]](https://code.claude.com/docs/en/sub-agents). Check with `/effort`.

## Adding a new project

1. Run `install.py` on the new repository, with the same `--kb` and a new `--project-name`.
2. Put the project's notes under `projects/<project-name>/` in the central KB. `shared/` is copied into every project.
3. `python3 kb-tools/kb_snapshot.py --edd <its EDD>`, then `/breakdown` and `/run-book`.

When the central KB changes, run `kb_snapshot.py` again. The old snapshot is moved to `agent-work/kb-prev/`, not deleted.

## Config: `agent-kit.config.json`

`project_name`, `test_command`, `lint_command` (optional), `test_paths` (globs), `source_paths` (globs), `kb_source_path` (the central KB). Optional: `test_timeout_s` (default 900).

Build outputs (`target/`, `build/`, `__pycache__/`) must be ignored by git in the project. Otherwise the scope guard sees them as changes outside the task.

## Checked against the official docs (2026-11-27)

| Design assumption | Docs say | What the kit does |
|---|---|---|
| Per agent `model`, `effort`, `maxTurns` exist | Yes, all three are frontmatter fields [\[1\]](https://code.claude.com/docs/en/sub-agents) | Used as designed |
| Subagents cannot spawn subagents | **Not true any more.** A subagent can spawn its own, up to three layers, unless `Agent` is left out of its `tools` [\[1\]](https://code.claude.com/docs/en/sub-agents) | Every agent lists its tools without `Agent` |
| A project agent named `Explore` replaces the built in one | Yes, and it keeps its own `model` [\[1\]](https://code.claude.com/docs/en/sub-agents) | `Explore.md` on Sonnet, low effort |
| `opusplan` uses each model's own effort | `opusplan` is Opus in plan mode, Sonnet for execution [\[4\]](https://code.claude.com/docs/en/model-config). Per model effort for it is **not stated** | Not relied on: each skill sets its own `model` and `effort` [\[5\]](https://code.claude.com/docs/en/skills) |
| Project permission rules work with managed settings | Yes unless `allowManagedPermissionRulesOnly` is on. Order is deny, then ask, then allow [\[2\]](https://code.claude.com/docs/en/permissions) | install reads the managed file and reports conflicts |
| Managed settings path | macOS `/Library/Application Support/ClaudeCode/managed-settings.json`, Linux `/etc/claude-code/managed-settings.json` [\[3\]](https://code.claude.com/docs/en/managed-settings) | install reads that path, and the `managed-settings.d/` folder next to it |
| Commands chained with `&&` or pipes | Every part must be allowed on its own [\[2\]](https://code.claude.com/docs/en/permissions) | Agents are told: one command per call |
| Sandbox lets the kit commit | Writes are allowed in the working directory. Only `hooks` and `config` inside `.git` are protected [\[6\]](https://code.claude.com/docs/en/sandboxing) | `flow.py` commits, branches and stashes. Nothing touches hooks or config |

## Where the build differs from the design, and why

1. **Rules go to `.claude/settings.local.json`, not `.claude/settings.json`.** A company repository may already track `settings.json`. The local file is personal and stays out of git.
2. **Git write commands are not in the allow list.** The design allowed `git add`, `commit`, `checkout -b`, `switch`. `flow.py` does all of that itself, so the model needs read only git. Less authority for an agent that goes off script.
3. **Tests are reviewed first but committed when the code passes.** The first dry run showed the flaw in committing them early: a parked subtask left failing tests on the branch and every later subtask was rejected. Now the branch tip is always green. Tests and code are still two commits.
4. **One task note per subtask.** If a subtask needs two notes, it is two subtasks.
5. **A risky task starts on implementer-deep and gets 2 attempts.** The design gave the count only for the escalation case.
6. **The reindex guard is the KB lock.** An unchanged sealed `kb/` has a valid index by construction. `status.md` is regenerated on every state change.
7. **Summaries.** Only files get a written summary. Headings use their first sentence, marked with `~`.
8. **The fixed KB is a new folder you promote.** The script never writes to the original.
9. **Reviewer and advisor write findings to a file** and answer with one line. This keeps the orchestrator's context small.
10. **A new ticket branch starts from the current branch tip**, because nothing is ever merged and later tickets usually need earlier code.
11. **The design said plan first and wait.** Burak said build it and decide what is left (2026-11-27), so this was built directly.

## Test results (design section 10)

Run it: `python3 tests/run_demo.py`. Last run 2026-11-27, Python 3.15.2, git 2.50.1, macOS: **81 of 81 checks passed**.

| # | Item | Result | Evidence |
|---|---|---|---|
| 1 | Install | ✅ 11/11 | Kit copied, git sees nothing, `.gitignore` untouched, a managed deny is respected and reported, second install changes nothing |
| 2 | KB fix pass end to end | ✅ 13/13 | 7 files, 18 sections inventoried. Nothing applied while DRAFT. 16 of 16 moved sections verbatim. Source KB byte for byte unchanged. Contradiction in `questions.md` |
| 3 | Project snapshot | ✅ 5/5 | Project notes plus `shared/`. EDD split into 3 files, joined parts equal the source byte for byte. Sealed |
| 4 | Each guard catching a violation | ✅ 10/10 | Test lock, scope, KB lock, red tests, tests that do not fail first, test-writer touching source |
| 5 | Dry run of the run book | ⚠️ 38/38, with stub agents | 3 subtasks, 2 tickets. Every cap, escalation, pause, park, stash, branch, commit and pull request description ran for real. The agents were stub functions |
| 6 | Spend report | ✅ 4/4 | Per agent and per model from transcripts, a streamed message counted once, fallback to the run log |

## Not verified

- ⚠️ **No live model run.** The agent prompts and skills have never been run by Claude. The first real subtask is the real test, and the calibration pause is there for it.
- ⚠️ **The real managed settings file was never seen.** install was tested against an invented one.
- ⚠️ **The work machine's sandbox.** By the docs `flow.py` can commit inside it. Not tried there.
- ⚠️ **Transcript format.** `spend.py` reads Claude Code's session files, which are not a documented format (seen on version 2.1.330). If it changes, the report falls back to the run log.
- ⚠️ **Windows.** Not tested.
- ⚠️ **Test techniques.** Acceptance, integration and mutation testing are instructions to the agents. No script enforces them.

## Out of scope in this version

Databases (the `kb/.index.json` file already has nodes and edges, ready for Postgres later), hooks, MCP servers, user interface, agent teams, remote control, push or merge, embeddings.

## Sources

1. [Create custom subagents](https://code.claude.com/docs/en/sub-agents), Claude Code Docs, accessed 2026-11-27
2. [Configure permissions](https://code.claude.com/docs/en/permissions), Claude Code Docs, accessed 2026-11-27
3. [Deploy managed settings](https://code.claude.com/docs/en/managed-settings), Claude Code Docs, accessed 2026-11-27
4. [Model configuration](https://code.claude.com/docs/en/model-config), Claude Code Docs, accessed 2026-11-27
5. [Extend Claude with skills](https://code.claude.com/docs/en/skills), Claude Code Docs, accessed 2026-11-27
6. [Configure the sandboxed Bash tool](https://code.claude.com/docs/en/sandboxing), Claude Code Docs, accessed 2026-11-27
7. [Markup comments](https://support.atlassian.com/bitbucket-cloud/docs/markup-comments/), Atlassian Support (Bitbucket Cloud), accessed 2026-11-27
8. [Markdown syntax guide](https://confluence.atlassian.com/bitbucketserver/markdown-syntax-guide-776639995.html), Atlassian Documentation (Bitbucket Data Center 10.5), accessed 2026-11-27
