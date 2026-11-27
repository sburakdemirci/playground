#!/usr/bin/env python3
"""The run book as a state machine. It decides the next step, so the orchestrator does not have to.

usage:
  python3 kb-tools/flow.py check-plan                 validate agent-work/plan.md
  python3 kb-tools/flow.py init                       load an APPROVED plan into agent-work/state.json
  python3 kb-tools/flow.py next                       print the next step
  python3 kb-tools/flow.py result ID VERDICT [--tokens N] [--note "one line"]
  python3 kb-tools/flow.py ack calibration | ack ticket T1
  python3 kb-tools/flow.py park ID --note "question"
  python3 kb-tools/flow.py unpark ID [--to todo|tests|impl|review] [--without-parked-work]
  python3 kb-tools/flow.py status

flow.py enforces the hard caps (attempts, review rounds, advisor calls), runs the guard checks,
makes the commits (tests apart from code), creates the ticket branch and keeps status.md current.
All of that costs zero tokens.

Tests are written and reviewed first but committed only when the code passes them (tests commit,
then code commit). So the branch tip is always green, and a parked subtask cannot break the
subtasks after it. Uncommitted work of a parked subtask is put in a git stash, never deleted.

At the end of a ticket flow.py writes agent-work/pr/<ticket>.md: a pull request description for
Burak to paste into Bitbucket. A script collects the facts, the pr-writer agent words them, and a
plain script-made description is used if the agent's text does not pass the checks.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import datetime
import json
import re
import shutil
from pathlib import Path

import kblib as K
import guard

W = Path(K.WORK)
STATE, PLAN, TASKS, LOGS, PRDIR = W / "state.json", W / "plan.md", W / "tasks", W / "logs", W / "pr"
NOTE_SECTIONS = ("Goal", "Cited IDs", "Files in scope", "Interfaces and signatures",
                 "Behaviours and edge cases to test", "Verification commands", "Gates", "Done when")
VERDICTS = {"plan": ("DONE", "GATE", "FAIL"), "tests": ("DONE", "GATE", "FAIL"), "impl": ("DONE", "GATE", "FAIL"),
            "tests_review": ("OK", "CHANGES"), "review": ("OK", "CHANGES"),
            "advisor": ("APPROVE", "REVISE", "ASK_BURAK"), "pr": ("DONE", "FAIL")}
PR_MAX_LINES = 40  # the pr-writer is told 30; blank lines get some room
# hard caps (design section 1)
MAX_IMPL, MAX_DEEP, MAX_DEEP_RISKY, MAX_REVIEW, MAX_ADVISOR, MAX_TESTS, MAX_PLAN = 2, 1, 2, 2, 2, 2, 2


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


# ---------- plan ----------


def parse_plan(text):
    m = re.search(r"^Status:\s*(\w+)", text, re.M)
    status = m.group(1).upper() if m else "DRAFT"
    tickets, cur_t, cur_s, accept = [], None, None, False
    for line in text.splitlines():
        m = re.match(r"^###\s+(T\d+\.\d+)(?![.\d])[\s:.\-]*(.*)$", line)
        if m:
            cur_s = {"id": m.group(1), "title": m.group(2).strip(), "risk": None, "depends": [], "cites": [],
                     "accept": []}
            if cur_t is not None:
                cur_t["subs"].append(cur_s)
            accept = False
            continue
        m = re.match(r"^##\s+(T\d+)(?![.\d])[\s:.\-]*(.*)$", line)
        if m:
            cur_t = {"id": m.group(1), "title": m.group(2).strip(), "subs": []}
            tickets.append(cur_t)
            cur_s, accept = None, False
            continue
        if re.match(r"^#{1,6}\s", line):
            cur_s, accept = None, False
            continue
        if cur_s is None:
            continue
        m = re.match(r"^\s*[-*]\s+(risk|depends|cites|accept)\s*:\s*(.*)$", line, re.I)
        if m:
            key, val = m.group(1).lower(), m.group(2).strip()
            accept = key == "accept"
            if key == "risk":
                cur_s["risk"] = {"yes": True, "no": False}.get(val.lower())
            elif key in ("depends", "cites"):
                cur_s[key] = [x.strip().strip("`") for x in re.split(r"[,\s]+", val) if x.strip("`- ")]
            elif val:
                cur_s["accept"].append(val)
            continue
        m = re.match(r"^\s+[-*]\s+(.*\S)", line)
        if m and accept:
            cur_s["accept"].append(m.group(1))
    return status, tickets


def kb_ids():
    p = Path(K.KB) / ".index.json"
    return {n["id"] for n in json.loads(K.read(p))["nodes"]} if p.exists() else None


def plan_errors(tickets):
    errors, seen, ids = [], [], kb_ids()
    if not tickets:
        errors.append("no tickets found. A ticket is a heading like '## T1 Title'")
    if ids is None:
        errors.append("kb/.index.json not found, cited ids cannot be checked. Run kb_snapshot.py first")
    for t in tickets:
        if not t["subs"]:
            errors.append(f"{t['id']}: no subtasks. A subtask is a heading like '### {t['id']}.1 Title'")
        for s in t["subs"]:
            if not s["id"].startswith(t["id"] + "."):
                errors.append(f"{s['id']}: is under ticket {t['id']}")
            if s["id"] in seen:
                errors.append(f"{s['id']}: used twice")
            if s["risk"] is None:
                errors.append(f"{s['id']}: needs '- risk: yes' or '- risk: no'")
            if not s["accept"]:
                errors.append(f"{s['id']}: needs acceptance criteria under '- accept:'")
            if not s["cites"]:
                errors.append(f"{s['id']}: needs '- cites:' with KB ids")
            for c in s["cites"]:
                if ids is not None and c not in ids:
                    errors.append(f"{s['id']}: cites unknown KB id '{c}'")
            for d in s["depends"]:
                if d not in seen:
                    errors.append(f"{s['id']}: depends on '{d}', which is not an earlier subtask")
            seen.append(s["id"])
    return errors


def read_plan():
    if not PLAN.exists():
        K.die(f"{PLAN} not found. Write the plan first (/breakdown).")
    status, tickets = parse_plan(K.read(PLAN))
    errors = plan_errors(tickets)
    if errors:
        print(f"{K.BAD} plan has {len(errors)} problem(s):")
        for e in errors:
            print(f"   - {e}")
        raise SystemExit(1)
    n = sum(len(t["subs"]) for t in tickets)
    risky = sum(1 for t in tickets for s in t["subs"] if s["risk"])
    print(f"{K.OK} plan is valid: {len(tickets)} ticket(s), {n} subtask(s), {risky} risk-flagged, status {status}")
    return status, tickets


# ---------- state ----------


def new_sub(s, ticket):
    return {**s, "ticket": ticket, "phase": "todo", "exec": "", "test": "", "impl": 0, "deep": 0, "extra": 0,
            "fix": 0, "tests_try": 0, "tests_rounds": 0, "review_rounds": 0, "advisor": 0, "plan_try": 0,
            "ctx": "", "note": "", "tokens": 0, "base": "", "commits": 0, "changed": [], "test_files": [],
            "tests_committed": False, "stash": False, "epoch": 0, "gkey": "", "gkey0": ""}


def load():
    if not STATE.exists():
        K.die(f"{STATE} not found. Run: python3 kb-tools/flow.py init")
    return json.loads(K.read(STATE))


def save(st):
    K.write(STATE, json.dumps(st, indent=1, ensure_ascii=False))
    K.write(W / "status.md", render_status(st))


def render_status(st):
    out = ["# Status (generated by kb-tools/flow.py, do not edit)", "",
           f"updated: {now()} | calibration: {'done' if st['calibrated'] else 'pending'} | "
           f"tokens logged: {sum(x['tokens'] for x in st['spawns'])}", ""]
    for t in st["tickets"]:
        out += [f"## {t['id']} {t['title']}", f"branch: {t['branch']} | reviewed by Burak: {'yes' if t['acked'] else 'no'}",
                "", "| subtask | title | labels | phase | impl | deep | review rounds | advisor | tokens |",
                "|---|---|---|---|---|---|---|---|---|"]
        for i in t["subs"]:
            s = st["subs"][i]
            labels = ", ".join(x for x in (s["exec"], s["test"], "risk" if s["risk"] else "") if x) or "-"
            out.append(f"| {i} | {s['title']} | {labels} | {s['phase']} | {s['impl']}/{MAX_IMPL} | {s['deep']} | "
                       f"{s['review_rounds']}/{MAX_REVIEW} | {s['advisor']}/{MAX_ADVISOR} | {s['tokens']} |")
        out.append("")
    parked = [s for s in st["subs"].values() if s["phase"] == "parked"]
    if parked:
        out += ["## Parked (answers needed in agent-work/questions.md)"] + [f"- {s['id']}: {s['note']}" for s in parked]
    if st["pending"]:
        out += ["", f"waiting for: {st['pending']['agent']} on {st['pending']['id']}"]
    return "\n".join(out) + "\n"


def cmd_init(a):
    status, tickets = read_plan()
    if status != "APPROVED":
        K.die(f"the plan is {status}. Burak approves it first (`Status: APPROVED` in {PLAN}).")
    cfg = K.load_config(need=("project_name", "test_command", "test_paths"))
    K.git("rev-parse", "--git-dir")
    st = json.loads(K.read(STATE)) if STATE.exists() else {
        "created": now(), "project": cfg["project_name"], "tickets": [], "subs": {}, "calibrated": False,
        "first_done": False, "pending": None, "spawns": []}
    known = {t["id"]: t for t in st["tickets"]}
    for t in tickets:
        tk = known.get(t["id"])
        if not tk:
            tk = {"id": t["id"], "branch": f"agent/{t['id']}-{K.slug(t['title'], 30)}", "acked": False, "base": ""}
            st["tickets"].append(tk)
        tk["title"], tk["subs"] = t["title"], [s["id"] for s in t["subs"]]
        for s in t["subs"]:
            if s["id"] in st["subs"]:
                st["subs"][s["id"]].update(s)
            else:
                st["subs"][s["id"]] = new_sub(s, t["id"])
    for d in (TASKS, LOGS):
        d.mkdir(parents=True, exist_ok=True)
    save(st)
    print(f"{K.OK} state ready: {STATE}. Next: python3 kb-tools/flow.py next")


# ---------- helpers ----------


def note_path(sub):
    return TASKS / f"{sub['id']}.md"


def log(sub, lines, name="last"):
    K.write(LOGS / f"{sub['id']}-{name}.txt", "\n".join(lines) + "\n")


def validate_note(sub):
    p = note_path(sub)
    if not p.exists():
        return [f"{p} was not written"]
    fm_t, body = K.split_fm(K.read(p))
    fm, lines, probs = K.parse_fm(fm_t), body.splitlines(), []
    if str(fm.get("id")) != sub["id"]:
        probs.append(f"frontmatter id must be {sub['id']}")
    if fm.get("exec") not in ("standard", "risky"):
        probs.append("frontmatter exec must be standard or risky")
    if fm.get("test") not in ("tdd", "light-check"):
        probs.append("frontmatter test must be tdd or light-check")
    secs = {s.title.strip().lower(): s for s in K.parse_sections(lines)[1:]}
    for name in NOTE_SECTIONS:
        s = secs.get(name.lower())
        if not s:
            probs.append(f"section '## {name}' is missing")
        elif not any(l.strip() and not l.strip().startswith("<!--") for l in lines[s.body_start: s.end]):
            probs.append(f"section '## {name}' is empty")
    if not guard.scope_from_note(p):
        probs.append("'## Files in scope' needs a bullet list of paths")
    ids, s = kb_ids(), secs.get("cited ids")
    if ids is not None and s:
        for l in lines[s.body_start: s.end]:
            m = re.match(r"^\s*[-*]\s+`?([A-Za-z][\w.-]*)", l)
            if m and m.group(1).rstrip(".") not in ids:
                probs.append(f"cites unknown KB id '{m.group(1).rstrip('.')}'")
    if not probs:
        sub["exec"], sub["test"] = fm["exec"], fm["test"]
    return probs


def begin(sub, kind):
    """Start a guard window for this subtask. Its own earlier uncommitted work keeps counting."""
    key = f"{sub['id']}-{kind}-{sub['commits']}-{sub['epoch']}"
    guard.begin(".", key, baseline=sub["gkey0"] or None)
    sub["gkey0"] = sub["gkey0"] or key
    sub["gkey"] = key
    return key


def snap_name(sub):
    return f"{sub['id']}-tests"


def commit(sub, msg, files):
    """Commit exactly these files. Returns the short sha, or None when git refuses."""
    if not files:
        return K.git("rev-parse", "--short", "HEAD")
    sub["base"] = sub["base"] or K.git("rev-parse", "HEAD")
    K.git("add", "-A", "--", *files)
    r = K.git_try("commit", "-m", msg, "--", *files)
    if r.returncode:
        log(sub, ["commit failed:", (r.stdout + r.stderr).strip()])
        return None
    sub["commits"] += 1
    return K.git("rev-parse", "--short", "HEAD")


def commit_work(sub, code_files, fix=False):
    """Tests first (once), then code. Returns a message, or None when a commit failed."""
    parts = []
    if sub["test_files"] and not sub["tests_committed"]:
        sha = commit(sub, f"{sub['id']} tests: {sub['title']}", sub["test_files"])
        if not sha:
            return None
        sub["tests_committed"] = True
        parts.append(f"tests committed apart from code ({sha})")
    sha = commit(sub, f"{sub['id']}{' fix' if fix else ''}: {sub['title']}", code_files)
    if not sha:
        return None
    parts.append(f"code committed ({sha})")
    return ", ".join(parts)


def stash_work(sub):
    """Put the subtask's uncommitted work away so that later subtasks start from a green tree."""
    if not sub["gkey"]:
        return ""
    files = [f for f in guard.changed(".", sub["gkey"])
             if K.git_try("status", "--porcelain", "--", f).stdout.strip()]
    if not files:
        return ""
    r = K.git_try("stash", "push", "--include-untracked", "-m", f"agent-kit:{sub['id']}", "--", *files)
    if r.returncode:
        return f" {K.WARN} could not stash its uncommitted work ({(r.stderr or r.stdout).strip()[:120]})"
    sub["stash"] = True
    return f" Its uncommitted work ({len(files)} file(s)) is kept in git stash 'agent-kit:{sub['id']}'"


def unstash_work(sub):
    sub["stash"] = False
    ref = next((l.split(":")[0] for l in K.git("stash", "list").splitlines()
                if l.rstrip().endswith(f"agent-kit:{sub['id']}")), None)
    if not ref:
        return
    r = K.git_try("stash", "pop", ref)
    if r.returncode:
        sub["stash"] = True
        K.die(f"could not restore the parked work of {sub['id']} from {ref}: {(r.stderr or r.stdout).strip()[:300]}\n"
              f"Burak: resolve it by hand, or run: python3 kb-tools/flow.py unpark {sub['id']} --without-parked-work")
    print(f"NOTE parked work of {sub['id']} restored from the stash")


def park(st, sub, question):
    sub["phase"], sub["note"] = "parked", question.strip().splitlines()[0][:200] if question.strip() else "see log"
    qpath = W / "questions.md"
    q = K.read(qpath) if qpath.exists() else "# Questions for Burak\n"
    n = len(re.findall(rf"^## Q-{re.escape(sub['id'])}-", q, re.M)) + 1
    q += (f"\n## Q-{sub['id']}-{n} (open)\n- date: {K.today()}\n- subtask: {sub['id']} {sub['title']}\n"
          f"- context: {sub['ctx'] or 'parked by hand'}\n- question:\n"
          + "\n".join("  " + l for l in question.strip().splitlines()) + "\n- answer:\n")
    K.write(qpath, q)
    return (f"PARKED, question Q-{sub['id']}-{n} written to {qpath}.{stash_work(sub)} "
            "Work continues on independent subtasks")


def to_advisor(sub, ctx):
    sub["phase"], sub["ctx"] = "advisor", ctx
    return f"-> advisor ({ctx})"


def done(st, sub):
    sub["phase"] = "done"
    st["first_done"] = True
    return "subtask DONE"


def agent_file(sub, name):
    p = LOGS / f"{sub['id']}-{name}.txt"
    return K.read(p).strip() if p.exists() else ""


# ---------- pull request description ----------


def pr_prepare(st, t):
    """Collect the facts, write a plain description, and ask the pr-writer to word it well."""
    subs = [st["subs"][i] for i in t["subs"]]
    rng = f"{t['base'][:10]}..{t['branch']}"
    commits = K.git("log", "--reverse", "--format=%h %s", rng).splitlines()
    stat = K.git("diff", "--stat", rng).splitlines()
    done = [s for s in subs if s["phase"] == "done"]
    rest = [s for s in subs if s["phase"] != "done"]
    tests = sorted({f for s in done for f in s["test_files"]})
    first = [s["title"] for s in done if s["test_files"]]      # tests written before the code
    no_new = [s["title"] for s in done if not s["test_files"]]  # light-check: no new tests
    testing = []
    if first:
        testing.append("Tests were written and reviewed before the code for: " + "; ".join(first) + ".")
    if no_new:
        testing.append("No new tests for: " + "; ".join(no_new) + " (checked against the existing tests).")
    testing.append("The full test command was green at every code commit.")

    facts = [f"# Pull request facts: {t['id']} {t['title']} (generated by kb-tools/flow.py)", "",
             f"branch: {t['branch']} | commits: {len(commits)} | {stat[-1].strip() if stat else 'no changes'}",
             f"See one file's change: git diff {rng} -- <path>", "", "## Parts of the work"]
    for s in subs:
        state = "done" if s["phase"] == "done" else "NOT in this pull request"
        facts.append(f"- {s['title']} ({state})" + (" (risk-flagged: deserves the closest review)" if s["risk"] else ""))
        facts += [f"  - accepts: {x}" for x in s["accept"]]
        if s["phase"] == "parked":
            facts.append(f"  - open question: {s['note']}")
    facts += ["", "## Commits"] + [f"- {c}" for c in commits]
    facts += ["", "## Files"] + [f"- {l.strip()}" for l in stat[:-1]]
    facts += ["", "## Tests"] + [f"- {x}" for x in testing] + ["- Test files: " + (", ".join(tests) or "none added")]

    desc = [f"TITLE: {t['id']} {t['title']}", "", "## What",
            f"{t['title']}: {len(done)} of {len(subs)} planned parts.", "", "## Changes"]
    desc += [f"- {s['title']}" for s in done]
    desc += ["", "## How to review", "- Read the commits in order" + (": tests first, then the code that makes them pass." if first else ".")]
    desc += [f"- Look closest at: {s['title']}" for s in done if s["risk"] or s["exec"] == "risky"]
    desc += ["", "## Testing"] + [f"- {x}" for x in testing]
    if tests:
        desc.append("- Test files: " + ", ".join(f"`{f}`" for f in tests))
    if rest:
        desc += ["", "## Not in this pull request"] + [f"- {s['title']} (open, not finished)" for s in rest]

    K.write(PRDIR / f"{t['id']}.facts.md", "\n".join(facts) + "\n")
    for name in (f"{t['id']}.md", f"{t['id']}.plain.md"):
        K.write(PRDIR / name, "\n".join(desc) + "\n")
    t["pr"] = "asked"
    t["pr_key"] = f"{t['id']}-pr-{len(st['spawns'])}"
    guard.begin(".", t["pr_key"])
    st["pending"] = {"id": t["id"], "agent": "pr-writer", "kind": "pr", "text": "\n".join([
        "STEP: SPAWN", "agent: pr-writer", f"task: {t['id']} (pull request description)", "prompt: |",
        f"  Facts: {PRDIR}/{t['id']}.facts.md. Rewrite the description in {PRDIR}/{t['id']}.md.",
        f"then: python3 kb-tools/flow.py result {t['id']} <DONE|FAIL> --tokens <subagent_tokens>"])}


def pr_accept(t, verdict):
    """Keep the pr-writer's text only if it passes the checks. Otherwise the plain one is used."""
    path, plain = PRDIR / f"{t['id']}.md", PRDIR / f"{t['id']}.plain.md"
    text = K.read(path) if path.exists() else ""
    why = ""
    if verdict != "DONE":
        why = "the pr-writer reported FAIL"
    elif not text.startswith("TITLE:"):
        why = "the first line is not TITLE:"
    elif "## What" not in text or "## Changes" not in text:
        why = "a required heading is missing"
    elif len(text.splitlines()) > PR_MAX_LINES:
        why = f"it has {len(text.splitlines())} lines, more than {PR_MAX_LINES}"
    elif "```" in text or re.search(r"^\s*\|.*\|\s*$", text, re.M) or re.search(r"</?(table|tr|td|div|span|br|p|img|details|summary)\b", text, re.I):
        why = "it uses a code block, a table or HTML"
    touched = guard.changed(".", t["pr_key"])
    t["pr"] = "done"
    msg = f"description ready in {path}"
    if why:
        K.write(path, K.read(plain))
        msg = f"the pr-writer's text was not used ({why}); the plain description is in {path}"
    if touched:
        msg += f" {K.WARN} the pr-writer changed files it must not touch: {', '.join(touched)}"
    return msg


# ---------- next ----------


def spawn(st, sub, agent, kind, label, prompt):
    text = "\n".join(
        ["STEP: SPAWN", f"agent: {agent}", f"task: {sub['id']} ({label})", "prompt: |"]
        + ["  " + l for l in prompt]
        + [f"then: python3 kb-tools/flow.py result {sub['id']} <{'|'.join(VERDICTS[kind])}> --tokens <subagent_tokens>"])
    st["pending"] = {"id": sub["id"], "agent": agent, "kind": kind, "text": text}


def choose_impl(sub):
    risky = sub["exec"] == "risky"
    if sub["fix"] > 0:
        sub["fix"] -= 1
        return ("implementer-deep" if risky else "implementer"), "fix after review"
    if sub["extra"] > 0:
        sub["extra"] -= 1
        return "implementer-deep", "extra attempt granted by the advisor"
    if not risky and sub["impl"] < MAX_IMPL:
        sub["impl"] += 1
        return "implementer", f"attempt {sub['impl']}/{MAX_IMPL}"
    cap = MAX_DEEP_RISKY if risky else MAX_DEEP
    if sub["deep"] < cap:
        sub["deep"] += 1
        return "implementer-deep", (f"attempt {sub['deep']}/{cap}" if risky else "escalation, 1 attempt")
    return None


def step_for(st, sub):
    i, note, p = sub["id"], note_path(sub), sub["phase"]
    hint = [f"The last check failed. Read {LOGS}/{i}-last.txt first."] if (LOGS / f"{i}-last.txt").exists() else []
    if p == "todo":
        sub["plan_try"] += 1
        spawn(st, sub, "task-planner", "plan", f"try {sub['plan_try']}/{MAX_PLAN}",
              [f"Subtask {i} in {PLAN}. Write {note}."] + (hint if sub["plan_try"] > 1 else []))
    elif p == "tests":
        sub["tests_try"] += 1
        begin(sub, "tests")
        spawn(st, sub, "test-writer", "tests", f"attempt {sub['tests_try']}/{MAX_TESTS}",
              [f"Task note: {note}."] + (hint if sub["tests_try"] > 1 or sub["tests_rounds"] else [])
              + ([f"Review findings: {LOGS}/{i}-review.txt."] if sub["tests_rounds"] else []))
    elif p == "tests_review":
        begin(sub, f"trev{sub['tests_rounds']}")
        spawn(st, sub, "reviewer", "tests_review", f"round {sub['tests_rounds'] + 1}/{MAX_REVIEW}",
              ["mode=tests", f"Task note: {note}. Acceptance criteria: subtask {i} in {PLAN}.",
               "The tests are not committed yet. Files: " + ", ".join(sub["test_files"]) + ".",
               f"See the changes with: git diff HEAD (a new file: read it). Failing output now: {LOGS}/{i}-last.txt.",
               f"Write your findings to {LOGS}/{i}-review.txt."])
    elif p == "impl":
        pick = choose_impl(sub)
        if not pick:
            to_advisor(sub, "impl-fail")
            return
        begin(sub, "impl")
        extra = hint[:]
        if pick[1].startswith("fix"):
            extra = [f"Fix the review findings in {LOGS}/{i}-review.txt."]
        elif pick[1].startswith("extra"):
            extra.append(f"Follow the advisor's notes in {LOGS}/{i}-advisor.txt.")
        spawn(st, sub, pick[0], "impl", pick[1], [f"Task note: {note}."] + extra)
    elif p == "review":
        begin(sub, f"rev{sub['review_rounds']}")
        agent = "reviewer-deep" if sub["risk"] or sub["exec"] == "risky" else "reviewer"
        label = f"round {sub['review_rounds'] + 1}/{MAX_REVIEW}" if sub["review_rounds"] < MAX_REVIEW else "final check"
        spawn(st, sub, agent, "review", label,
              ["mode=diff", f"Task note: {note}. Acceptance criteria: subtask {i} in {PLAN}.",
               f"Diff: git diff {sub['base'][:10]}..HEAD.", f"Write your findings to {LOGS}/{i}-review.txt."])
    elif p == "advisor":
        if sub["advisor"] >= MAX_ADVISOR:
            print("NOTE " + park(st, sub, f"The escalation ladder is exhausted for {i} ({sub['ctx']}). "
                                          f"Evidence: {LOGS}/{i}-last.txt"))
            return
        sub["advisor"] += 1
        spawn(st, sub, "advisor", "advisor", f"call {sub['advisor']}/{MAX_ADVISOR}",
              [f"Context: {sub['ctx']}. Subtask {i} in {PLAN}. Task note: {note}.",
               f"Evidence, if present: {LOGS}/{i}-last.txt, {LOGS}/{i}-review.txt, {LOGS}/{i}-agent.txt.",
               f"Write your verdict and reasons (10 lines at most) to {LOGS}/{i}-advisor.txt."])


def ensure_branch(t):
    cur = K.git("rev-parse", "--abbrev-ref", "HEAD")
    if cur == t["branch"]:
        return
    if K.git_try("rev-parse", "--verify", "--quiet", f"refs/heads/{t['branch']}").returncode == 0:
        K.git("switch", t["branch"])
        t["base"] = t["base"] or K.git("rev-parse", "HEAD")
    else:
        # a new ticket branch starts where the work stands now (the previous ticket's branch tip)
        t["base"] = K.git("rev-parse", "HEAD")
        K.git("switch", "-c", t["branch"])
    print(f"NOTE on branch {t['branch']}")


def cmd_next(st):
    while True:
        if st["pending"]:
            print(st["pending"]["text"])
            return
        if st["first_done"] and not st["calibrated"]:
            print("STEP: PAUSE calibration\n"
                  "do: python3 kb-tools/spend.py report   then show the table to Burak and stop\n"
                  "resume, when Burak says continue: python3 kb-tools/flow.py ack calibration")
            return
        moved = False
        for t in st["tickets"]:
            subs = [st["subs"][i] for i in t["subs"]]
            ready = [s for s in subs if s["phase"] not in ("done", "parked")
                     and all(st["subs"][d]["phase"] == "done" for d in s["depends"])]
            if ready:
                ensure_branch(t)
                if ready[0]["stash"]:
                    unstash_work(ready[0])
                step_for(st, ready[0])
                save(st)
                moved = True
                break
            started = any(s["phase"] != "todo" for s in subs)
            if started and not t["acked"]:
                has_work = any(s["phase"] == "done" for s in subs)
                if has_work and t.get("pr") != "done":
                    pr_prepare(st, t)
                    save(st)
                    moved = True
                    break
                left = [f"{s['id']} ({s['phase']})" for s in subs if s["phase"] != "done"]
                print(f"STEP: PAUSE ticket-end {t['id']}\nbranch: {t['branch']}\n"
                      + (f"pull request description: {PRDIR}/{t['id']}.md\n"
                         "do: print that file to Burak inside one code block, unchanged. Then show him "
                         if has_work else "do: show Burak ")
                      + f"`git diff --stat {t['base'][:10]}..{t['branch']}`, {W}/kb-proposals.md"
                      + (f", and what is not done: {', '.join(left)}" if left else "") + ". Then stop\n"
                      + (f"Burak pushes and opens the pull request himself: git push -u origin {t['branch']}\n"
                         if has_work else "")
                      + f"resume, when Burak has reviewed the diff: python3 kb-tools/flow.py ack ticket {t['id']}")
                return
        if moved:
            continue
        left = [s for s in st["subs"].values() if s["phase"] != "done"]
        if left:
            print("STEP: BLOCKED\nwaiting for Burak's answers in agent-work/questions.md: "
                  + ", ".join(f"{s['id']} ({s['phase']})" for s in left)
                  + "\nresume: python3 kb-tools/flow.py unpark <ID>")
        else:
            print("STEP: FINISHED\nevery subtask is done and every ticket is reviewed")
        return


# ---------- result ----------


def h_plan(st, sub, v, cfg):
    if v != "DONE":
        return to_advisor(sub, "plan-gate")
    probs = validate_note(sub)
    if not probs:
        sub["phase"] = "tests" if sub["test"] == "tdd" else "impl"
        return f"task note valid ({sub['exec']}, {sub['test']})"
    log(sub, ["The task note is not valid:"] + [f"- {p}" for p in probs])
    if sub["plan_try"] >= MAX_PLAN:
        return park(st, sub, "The task note is still invalid after 2 tries: " + "; ".join(probs))
    return "task note invalid (" + "; ".join(probs[:3]) + "), task-planner retries"


def h_tests(st, sub, v, cfg):
    if v == "GATE":
        return to_advisor(sub, "tests-gate")
    msg = "test-writer reported FAIL"
    if v == "DONE":
        res = guard.check(".", cfg, sub["gkey"], "tests", note_path(sub))
        log(sub, res["lines"])
        sub["changed"] = res["changed"]
        if res["verdict"] == "OK":
            sub["test_files"] = res["changed"]
            guard.snapshot_tests(".", snap_name(sub), res["changed"])
            sub["phase"] = "tests_review"
            return f"guard OK, {len(res['changed'])} test file(s) locked for review (committed once the code passes)"
        if res["verdict"] == "GATE":
            return to_advisor(sub, "tests-scope-gate")
        msg = "guard REJECT (" + "; ".join(l for l in res["lines"] if l.startswith(K.BAD))[:160] + ")"
    if sub["tests_try"] >= MAX_TESTS:
        return msg + " " + to_advisor(sub, "tests-fail")
    return msg + ", test-writer retries"


def reviewer_touched(st, sub):
    files = guard.changed(".", sub["gkey"])
    extra = [f for f in files if f not in sub["test_files"]] if sub["phase"] == "tests_review" else files
    snap = guard.GUARD / snap_name(sub)
    extra += [f for f in sub["test_files"] if (snap / f).is_file() and Path(f).is_file()
              and (snap / f).read_bytes() != Path(f).read_bytes() and f not in extra]
    if not extra:
        return None
    sub["ctx"] = "reviewer-changed-files"
    return park(st, sub, "The reviewer changed files, which it must not do: " + ", ".join(extra))


def h_tests_review(st, sub, v, cfg):
    bad = reviewer_touched(st, sub)
    if bad:
        return bad
    if v == "OK":
        sub["phase"] = "impl"
        return "tests accepted"
    sub["tests_rounds"] += 1
    if sub["tests_rounds"] >= MAX_REVIEW:
        return to_advisor(sub, "tests-review")
    sub["phase"], sub["tests_try"] = "tests", MAX_TESTS - 1
    return f"changes requested on the tests (round {sub['tests_rounds']}/{MAX_REVIEW}), test-writer fixes"


def h_impl(st, sub, v, cfg):
    if v == "GATE":
        return to_advisor(sub, "impl-gate")
    msg = "implementer reported FAIL"
    if v == "DONE":
        res = guard.check(".", cfg, sub["gkey"], "impl", note_path(sub), snapshot=snap_name(sub))
        log(sub, res["lines"])
        if res["test_lock"]:
            keep = LOGS / f"{sub['id']}-rejected"
            guard.restore_tests(".", snap_name(sub), res["test_lock"], keep)
            log(sub, res["lines"] + [f"The test files were restored. The rejected versions are in {keep}/."])
        if res["verdict"] == "OK":
            done_msg = commit_work(sub, res["changed"], fix=sub["commits"] > (1 if sub["test_files"] else 0))
            if not done_msg:
                return park(st, sub, f"git commit failed, see {LOGS}/{sub['id']}-last.txt")
            sub["phase"] = "review"
            return "guard OK, " + done_msg
        if res["verdict"] == "GATE":
            sub["changed"] = res["changed"]
            return to_advisor(sub, "scope-gate")
        msg = "guard REJECT (" + "; ".join(l for l in res["lines"] if l.startswith(K.BAD))[:160] + ")"
    return msg + ", the ladder decides the next attempt"


def h_review(st, sub, v, cfg):
    bad = reviewer_touched(st, sub)
    if bad:
        return bad
    if v == "OK":
        return done(st, sub)
    sub["review_rounds"] += 1
    if sub["review_rounds"] >= MAX_REVIEW:
        return to_advisor(sub, "review")
    sub["phase"], sub["fix"] = "impl", 1
    return f"changes requested (round {sub['review_rounds']}/{MAX_REVIEW}), implementer fixes"


def h_advisor(st, sub, v, cfg):
    ctx = sub["ctx"]
    if v == "ASK_BURAK":
        return park(st, sub, agent_file(sub, "advisor") or sub["note"] or "The advisor asks Burak, see the log.")
    if v == "APPROVE":
        if ctx == "tests-scope-gate":
            sub["test_files"] = sub["changed"]
            guard.snapshot_tests(".", snap_name(sub), sub["changed"])
            sub["phase"] = "tests_review"
            return "advisor approved the wider scope for the tests"
        if ctx == "scope-gate":
            done_msg = commit_work(sub, sub["changed"])
            if not done_msg:
                return park(st, sub, f"git commit failed, see {LOGS}/{sub['id']}-last.txt")
            sub["phase"] = "review"
            return "advisor approved the wider scope, " + done_msg
        if ctx == "review":
            return "advisor accepted the code as it is. " + done(st, sub)
        if ctx == "tests-review":
            sub["phase"] = "impl"
            return "advisor accepted the tests as they are"
    if ctx == "plan-gate":
        sub["phase"], sub["plan_try"] = "todo", MAX_PLAN - 1
        return "advisor: revise, task-planner gets one more try"
    if ctx.startswith("tests"):
        sub["phase"], sub["tests_try"] = "tests", MAX_TESTS - 1
        return "advisor: revise, test-writer gets one more attempt"
    sub["phase"], sub["extra"] = "impl", 1
    return "advisor: revise, implementer-deep gets one more attempt"


HANDLERS = {"plan": h_plan, "tests": h_tests, "tests_review": h_tests_review, "impl": h_impl,
            "review": h_review, "advisor": h_advisor}


def cmd_result(st, a):
    p = st["pending"]
    if not p:
        K.die("no step is waiting for a result. Run: python3 kb-tools/flow.py next")
    if p["id"] != a.id:
        K.die(f"the waiting step is for {p['id']} ({p['agent']}), not {a.id}")
    v = (a.verdict or "").upper()
    if v not in VERDICTS[p["kind"]]:
        K.die(f"verdict for {p['agent']} must be one of: {', '.join(VERDICTS[p['kind']])}")
    st["spawns"].append({"task": a.id, "agent": p["agent"], "kind": p["kind"], "verdict": v,
                         "tokens": a.tokens, "at": now()})
    st["pending"] = None
    if p["kind"] == "pr":
        msg = pr_accept(next(t for t in st["tickets"] if t["id"] == a.id), v)
        save(st)
        print(f"RECORDED {a.id} {p['agent']} {v}: {msg}")
        return cmd_next(st)
    sub = st["subs"][a.id]
    sub["tokens"] += a.tokens
    if a.note:
        sub["note"] = a.note
    msg = HANDLERS[p["kind"]](st, sub, v, K.load_config())
    save(st)
    print(f"RECORDED {a.id} {p['agent']} {v}: {msg}")
    cmd_next(st)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("check-plan", "init", "next", "result", "ack", "park", "unpark", "status"))
    ap.add_argument("id", nargs="?")
    ap.add_argument("verdict", nargs="?")
    ap.add_argument("--tokens", type=int, default=0)
    ap.add_argument("--note", default="")
    ap.add_argument("--to", choices=("todo", "tests", "impl", "review"), default="todo")
    ap.add_argument("--without-parked-work", action="store_true")
    a = ap.parse_args()
    if a.cmd == "check-plan":
        status, _ = read_plan()
        if status != "APPROVED":
            print(f"{K.WARN} Burak approves the plan by setting `Status: APPROVED` in {PLAN}")
        return
    if a.cmd == "init":
        return cmd_init(a)
    st = load()
    if a.cmd == "next":
        cmd_next(st)
    elif a.cmd == "status":
        save(st)
        print(K.read(W / "status.md"))
    elif a.cmd == "result":
        if not a.id or not a.verdict:
            K.die("usage: flow.py result ID VERDICT [--tokens N]")
        cmd_result(st, a)
    elif a.cmd == "ack":
        if a.id == "calibration":
            st["calibrated"] = True
        elif a.id == "ticket" and a.verdict in {t["id"] for t in st["tickets"]}:
            next(t for t in st["tickets"] if t["id"] == a.verdict)["acked"] = True
        else:
            K.die("usage: flow.py ack calibration | flow.py ack ticket <TICKET-ID>")
        save(st)
        print(f"{K.OK} acknowledged: {a.id} {a.verdict or ''}".rstrip())
        cmd_next(st)
    elif a.cmd in ("park", "unpark"):
        sub = st["subs"].get(a.id or "")
        if not sub:
            K.die(f"unknown subtask: {a.id}")
        if a.cmd == "park":
            if st["pending"] and st["pending"]["id"] == a.id:
                st["pending"] = None
            print(park(st, sub, a.note or "Parked by hand."))
        else:
            if sub["phase"] != "parked":
                K.die(f"{a.id} is not parked (phase: {sub['phase']})")
            sub.update({"phase": a.to, "impl": 0, "deep": 0, "extra": 0, "fix": 0, "tests_try": 0, "advisor": 0,
                        "plan_try": 0, "ctx": "", "note": "", "epoch": sub["epoch"] + 1})
            if a.without_parked_work and sub["stash"]:
                sub["stash"] = False
                print(f"{K.WARN} the parked work stays in git stash 'agent-kit:{a.id}'. It is not restored and not deleted")
            ticket = next(t for t in st["tickets"] if t["id"] == sub["ticket"])
            ticket["acked"], ticket["pr"] = False, ""  # the description is written again when the ticket ends
            print(f"{K.OK} {a.id} is back in play at phase '{a.to}'")
        save(st)


if __name__ == "__main__":
    main()
