---
name: kb-fix
description: Knowledge base fix pass for agent-kit. Inventories the central KB, has the librarian propose a move plan, waits for Burak's approval, moves the text verbatim by script, and builds the index. Burak starts it with /kb-fix.
disable-model-invocation: true
model: sonnet
effort: low
---

# KB fix pass

You run the steps. The scripts do the moving and the librarian subagent does the thinking. You never read or rewrite KB text yourself. The source KB is only ever read: the fixed KB is a new folder, so the original is the backup.

One command per Bash call. No pipes, no `&&`.

## Steps

1. **Inventory.** `python3 kb-tools/kb_inventory.py` (it reads `kb_source_path` from `agent-kit.config.json`). Show Burak the counts it prints.
2. **Move plan.** Start the `librarian` subagent with the prompt `job=move-plan`. When it returns, run `python3 kb-tools/kb_apply.py --check`.
3. **Pause.** Tell Burak: review `agent-work/kb-fix/move-plan.md`, edit rows if needed, set `Status: APPROVED`. Stop here.
4. **Apply** (after Burak says it is approved). `python3 kb-tools/kb_apply.py`. Text moves verbatim. Contradictions go to `agent-work/questions.md`. Never answer them yourself.
5. **Summaries.** Start the `librarian` subagent with the prompt `job=summaries`.
6. **Report.** `python3 kb-tools/kb_index.py agent-work/kb-fix/out`, then show Burak `agent-work/kb-fix/fix-report.md` as a checklist, plus the open questions.
7. **Stop.** Burak promotes the fixed KB to be the new central KB himself (the README has the two commands). After that: `python3 kb-tools/kb_snapshot.py --edd <path to the EDD>`.

If a script prints an error, show it and stop.
