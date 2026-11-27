#!/usr/bin/env python3
"""End-to-end test of agent-kit on invented material (design section 10).

usage: python3 tests/run_demo.py [--keep DIR]

No AI is called. Stub functions play the agents (they edit files and return a verdict), so every
script, guard, cap, commit and pause of the kit runs for real, at zero tokens. What this cannot
show is how well the agent prompts work with a live model.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample"
OK, BAD = "✅", "❌"
TEST_CMD = "python3 -m unittest discover -s tests -t . -q"
results, item = [], ""
PROJ = WS = None


def section(name):
    global item
    item = name
    print(f"\n{name}")


def check(cond, text, detail=""):
    results.append((item, bool(cond), text))
    print(f"  {OK if cond else BAD} {text}")
    if not cond and detail:
        print("      " + "\n      ".join(str(detail).strip().splitlines()[-12:]))
    return bool(cond)


def run(args, cwd=None):
    r = subprocess.run([str(a) for a in args], cwd=cwd or PROJ, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def py(script, *args):
    return run([sys.executable, f"kb-tools/{script}", *args])


def git(*args):
    return run(["git", *args])[1].strip()


def install(*extra):
    return run([sys.executable, ROOT / "install.py", PROJ, "--no-input", "--managed", WS / "managed.json", *extra], WS)


def tree_hash(d):
    h = hashlib.sha256()
    for p in sorted(Path(d).rglob("*")):
        if p.is_file():
            h.update(p.relative_to(d).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def rd(rel):
    return (PROJ / rel).read_text(encoding="utf-8")


def wr(rel, text):
    p = PROJ / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- stub material

TESTS_T11 = '''
class DiscountTest(unittest.TestCase):
    def _cart(self):
        cart = Cart()
        cart.add("pen", 250, qty=2)
        cart.add("book", 1200)
        return cart

    def test_ten_percent(self):
        cart = self._cart()
        cart.apply_code("TEN", 10)
        self.assertEqual(cart.total_cents(), 1530)

    def test_discount_rounds_down(self):
        cart = Cart()
        cart.add("odd", 333)
        cart.apply_code("FIFTEEN", 15)
        self.assertEqual(cart.total_cents(), 284)

    def test_second_code_replaces_first(self):
        cart = self._cart()
        cart.apply_code("TEN", 10)
        cart.apply_code("FIFTY", 50)
        self.assertEqual(cart.total_cents(), 850)

    def test_percent_out_of_range(self):
        for bad in (0, 91):
            with self.assertRaises(ValueError):
                Cart().apply_code("X", bad)

'''
TESTS_T12 = '''
class ShippingTest(unittest.TestCase):
    def test_empty_cart_ships_free(self):
        self.assertEqual(Cart().shipping_cents(), 0)

    def test_below_threshold(self):
        cart = Cart()
        cart.add("x", 4999)
        self.assertEqual(cart.shipping_cents(), 500)

'''
TESTS_T12B = '''
class ShippingThresholdTest(unittest.TestCase):
    def test_at_threshold_ships_free(self):
        cart = Cart()
        cart.add("x", 5000)
        self.assertEqual(cart.shipping_cents(), 0)

'''
IMPL_T11 = '''"""A shopping cart. Money is always integer cents."""


class Cart:
    def __init__(self):
        self._lines = []
        self._percent = 0

    def add(self, name, price_cents, qty=1):
        if price_cents < 0 or qty < 1:
            raise ValueError("price must be >= 0 and qty >= 1")
        self._lines.append((name, price_cents, qty))

    def apply_code(self, code, percent):
        if not 1 <= percent <= 90:
            raise ValueError("percent must be between 1 and 90")
        self._code, self._percent = code, percent

    def subtotal_cents(self):
        return sum(price * qty for _, price, qty in self._lines)

    def total_cents(self):
        subtotal = self.subtotal_cents()
        return subtotal - subtotal * self._percent // 100
'''
MAIN_GUARD = '\nif __name__ == "__main__":'


def add_tests(block):
    t = rd("tests/test_cart.py")
    wr("tests/test_cart.py", t.replace(MAIN_GUARD, block + MAIN_GUARD.lstrip("\n"), 1))


PHASE2 = False          # False: T1.2 cannot be implemented. True: Burak answered, it can.
REVIEWER_MISBEHAVES = True


def stub(step):
    """Play one agent. Returns (verdict, tokens)."""
    global REVIEWER_MISBEHAVES
    task, agent, label = step["task"], step["agent"], step["label"]
    logs = f"agent-work/logs/{task}"
    if agent == "pr-writer":
        if task == "T2":  # a description that breaks the rules: a table
            wr("agent-work/pr/T2.md", "TITLE: T2 Receipt\n\n## What\nx\n\n## Changes\n| a | b |\n|---|---|\n| 1 | 2 |\n")
        else:
            wr("agent-work/pr/T1.md", "TITLE: T1 Discount codes on the cart\n\n## What\nThe cart accepts one percent "
               "discount code and subtracts it from the total.\n\n## Changes\n- `shop/cart.py`: `apply_code`, and the "
               "discount in `total_cents`\n\n## How to review\n- Start with `tests/test_cart.py`\n\n## Testing\n"
               "- Rounding, replacing a code, and the 1 to 90 range\n")
        return "DONE", 3000
    if agent == "task-planner":
        shutil.copy(SAMPLE / f"task-{task}.md", PROJ / f"agent-work/tasks/{task}.md")
        return "DONE", 9000
    if agent == "test-writer":
        if task == "T1.1":
            add_tests(TESTS_T11)
        else:
            add_tests(TESTS_T12 if label == "attempt 1/2" else TESTS_T12B)
        return "DONE", 14000
    if agent in ("reviewer", "reviewer-deep"):
        mode = "tests" if "mode=tests" in step["prompt"] else "diff"
        changes = ((task == "T1.1" and mode == "diff" and label == "round 1/2")
                   or (task == "T1.2" and mode == "tests" and label == "round 1/2")
                   or (task == "T1.2" and mode == "diff"))
        if task == "T2.1" and REVIEWER_MISBEHAVES:
            REVIEWER_MISBEHAVES = False
            wr("shop/cart.py", rd("shop/cart.py") + "\n# the reviewer edited this file\n")
        wr(f"{logs}-review.txt", "shop/cart.py:17: finding for the test\n" if changes else "OK\n")
        return ("CHANGES" if changes else "OK"), 5000
    if agent in ("implementer", "implementer-deep"):
        if task == "T2.1":
            wr("shop/cart.py", rd("shop/cart.py") + "\n    def discount_cents(self):\n"
                                                    "        return self.subtotal_cents() - self.total_cents()\n")
            return "DONE", 7000
        if task == "T1.2" and not PHASE2:
            wr(f"{logs}-agent.txt", "Could not make the shipping tests pass.\n")
            return "FAIL", 20000
        if task == "T1.2" and label == "attempt 1/2":
            wr("shop/shipping.py", "SHIPPING_CENTS = 500\nFREE_FROM_CENTS = 5000\n")  # outside the task's scope
            wr("shop/cart.py", rd("shop/cart.py").replace(
                '"""\n\n\nclass Cart', '"""\n\nfrom shop.shipping import FREE_FROM_CENTS, SHIPPING_CENTS\n\n\nclass Cart', 1)
                + "\n    def shipping_cents(self):\n        if not self._lines:\n            return 0\n"
                  "        return 0 if self.total_cents() >= FREE_FROM_CENTS else SHIPPING_CENTS\n")
            return "DONE", 21000
        if task == "T1.2":
            wr("shop/cart.py", rd("shop/cart.py") + "\n    # review finding addressed\n")
            return "DONE", 6000
        if label == "attempt 1/2":
            wr("shop/cart.py", IMPL_T11)
            wr("tests/test_cart.py", rd("tests/test_cart.py").replace("1530", "1530 + 0  # WEAKENED"))
            return "DONE", 22000
        if label.startswith("fix"):
            wr("shop/cart.py", IMPL_T11.replace("        self._percent = 0\n", "        self._code = None\n        self._percent = 0\n"))
            return "DONE", 8000
        wr("shop/cart.py", IMPL_T11)
        return "DONE", 15000
    if agent == "advisor":
        if PHASE2:
            wr(f"{logs}-advisor.txt", "APPROVE\nAcceptable as it is.\n")
            return "APPROVE", 4000
        wr(f"{logs}-advisor.txt", "ASK_BURAK\nThe shipping tests cannot pass without a rule for discounted carts.\n"
                                  "Options: a) threshold after discount, b) threshold before discount.\n")
        return "ASK_BURAK", 4000
    raise SystemExit(f"no stub for agent {agent}")


def parse_step(out):
    m = re.search(r"^STEP: (\w+)(.*)$", out, re.M)
    step = {"kind": m.group(1) if m else "?", "rest": m.group(2).strip() if m else "", "raw": out}
    if step["kind"] == "SPAWN":
        step["agent"] = re.search(r"^agent: (.+)$", out, re.M).group(1)
        t = re.search(r"^task: (\S+) \((.*)\)$", out, re.M)
        step["task"], step["label"] = t.group(1), t.group(2)
        step["prompt"] = out.split("prompt: |", 1)[1].split("\nthen:", 1)[0]
    return step


def drive(out, trace):
    """Follow flow.py until it stops asking for a subagent."""
    for _ in range(60):
        step = parse_step(out)
        if step["kind"] != "SPAWN":
            return step
        verdict, tokens = stub(step)
        rc, out = py("flow.py", "result", step["task"], verdict, "--tokens", tokens)
        m = re.search(r"^RECORDED .*$", out, re.M)
        trace.append((step["task"], step["agent"], step["label"], verdict, m.group(0) if m else out.strip()[:200]))
    raise SystemExit("flow did not stop")


# ---------------------------------------------------------------- the test


def main():
    global PROJ, WS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", help="use this folder as the workspace and keep it afterwards")
    a = ap.parse_args()
    if a.keep:
        WS = Path(a.keep).resolve()
        if WS.exists() and any(WS.iterdir()):
            sys.exit(f"{BAD} --keep folder must be empty or absent: {WS}")
        WS.mkdir(parents=True, exist_ok=True)
    else:
        WS = Path(tempfile.mkdtemp(prefix="agent-kit-demo-")).resolve()
    PROJ = WS / "proj"
    shutil.copytree(SAMPLE / "repo", PROJ)
    shutil.copytree(SAMPLE / "messy-kb", WS / "central-messy")
    (WS / "managed.json").write_text(json.dumps({
        "allowManagedHooksOnly": True, "allowManagedPermissionRulesOnly": False,
        "permissions": {"disableBypassPermissionsMode": "disable",
                        "deny": ["Bash(git push *)", "Bash(git log *)", "Read(./.env*)"]},
        "sandbox": {"enabled": True, "autoAllowBashIfSandboxed": False, "allowUnsandboxedCommands": False}}))
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "demo"],
                 ["config", "user.email", "demo@example.invalid"], ["add", "-A"], ["commit", "-q", "-m", "initial"]):
        git(*args)
    print(f"workspace: {WS}")

    # ------------------------------------------------------------ 1
    section("1. Install")
    gitignore = rd(".gitignore")
    rc, out = install()
    check(rc != 0 and "still missing: project_name" in out, "missing config values are reported, not guessed", out)
    rc, out = install("--project-name", "tiny-shop", "--test-command", TEST_CMD, "--test-paths", "tests/**",
                      "--source-paths", "shop/**", "--kb", WS / "central-messy")
    files = ["kb-tools/flow.py", ".claude/agents/implementer.md", ".claude/agents/Explore.md",
             ".claude/skills/run-book/SKILL.md", "agent-work/tasks/TEMPLATE.md", "agent-kit.config.json"]
    check(all((PROJ / f).exists() for f in files), "kit files copied (agents, skills, kb-tools, templates, config)", out)
    check(git("status", "--porcelain") == "", "git sees none of the kit files (.git/info/exclude)", git("status", "--porcelain"))
    check(rd(".gitignore") == gitignore, "the shared .gitignore is untouched")
    perms = json.loads(rd(".claude/settings.local.json"))["permissions"]
    check("Bash(python3 kb-tools/*)" in perms["allow"] and f"Bash({TEST_CMD})" in perms["allow"],
          "allow rules written for kb-tools and the exact test command", perms["allow"])
    check("Bash(git log *)" not in perms["allow"] and "denied by managed rule Bash(git log *)" in out,
          "a rule the managed settings deny is not added, and is reported", out)
    check("Bash(git push *)" in perms["deny"] and "Edit(/kb/**)" in perms["deny"], "deny rules written (push, merge, installs, kb edits)")
    check("allowManagedHooksOnly is on: fine, the kit uses no hooks" in out, "managed flags are read and reported")
    check("RESULT: ready" in out, "environment checks pass (python3, git, test command)", out)
    rc, out2 = install()
    check("0 new or updated" in out2 and json.loads(rd("agent-kit.config.json"))["project_name"] == "tiny-shop",
          "a second install changes nothing and keeps the config", out2)
    fm_ok, want = True, {"task-planner": ("opus", "high"), "test-writer": ("sonnet", "high"),
                         "implementer": ("sonnet", "medium"), "implementer-deep": ("sonnet", "high"),
                         "advisor": ("opus", "high"), "reviewer": ("sonnet", "high"),
                         "reviewer-deep": ("opus", "high"), "librarian": ("sonnet", "high"),
                         "pr-writer": ("sonnet", "low"), "Explore": ("sonnet", "low")}
    known = {"name", "description", "tools", "model", "effort", "maxTurns", "omitClaudeMd"}
    for name, (model, effort) in want.items():
        fm = dict(l.split(": ", 1) for l in rd(f".claude/agents/{name}.md").split("---")[1].strip().splitlines())
        fm_ok &= (fm["name"] == name and fm["model"] == model and fm["effort"] == effort and fm["maxTurns"].isdigit()
                  and "Agent" not in fm["tools"] and set(fm) <= known)
    check(fm_ok, "10 agents: model and effort as designed, maxTurns set, no Haiku, none can spawn agents")

    # ------------------------------------------------------------ 2
    section("2. KB fix pass (inventory, plan, approve, verbatim apply, index)")
    before = tree_hash(WS / "central-messy")
    rc, out = py("kb_inventory.py")
    inv = rd("agent-work/kb-fix/inventory.md")
    check(rc == 0 and "files: 7 | sections: 18" in out, "inventory: 7 files, 18 sections", out)
    check("S1.2 = S3.1" in inv and '"Rounding": S1.4, S3.2' in inv, "inventory finds the duplicate and the possible contradiction")
    check("[[Missing Page]]" in inv and "S2.2 (97 lines)" in inv, "inventory finds dangling links and the oversized section")
    wr("agent-work/kb-fix/move-plan.md", (SAMPLE / "move-plan.md").read_text(encoding="utf-8").replace("| S6 | move", "| S6 | bogus"))
    rc, out = py("kb_apply.py", "--check")
    check(rc != 0 and "action must be one of" in out and "not covered by the plan: S6.1" in out,
          "a broken plan is rejected with the exact rows", out)
    shutil.copy(SAMPLE / "move-plan.md", PROJ / "agent-work/kb-fix/move-plan.md")
    rc, out = py("kb_apply.py")
    check(rc != 0 and "the plan is DRAFT" in out and not (PROJ / "agent-work/kb-fix/out").exists(),
          "pause: nothing is applied while the plan is DRAFT", out)
    wr("agent-work/kb-fix/move-plan.md", rd("agent-work/kb-fix/move-plan.md").replace("Status: DRAFT", "Status: APPROVED"))
    rc, out = py("kb_apply.py")
    check(rc == 0 and "verbatim: 16/16" in out, "apply: 16 of 16 moved sections arrive unchanged", out)
    check(tree_hash(WS / "central-messy") == before, "the source KB is byte for byte unchanged (it is the backup)")
    fixed = PROJ / "agent-work/kb-fix/out"
    check((fixed / "projects/tiny-shop/features/cart.md").exists() and (fixed / "shared/conventions.md").exists()
          and (fixed / "projects/tiny-shop/decisions/money-is-integer-cents.md").exists(), "files land in the layout (type first)")
    check("Q-kb-S3.2" in rd("agent-work/questions.md"), "the contradiction went to questions.md, not to the AI")
    idx = json.loads((fixed / ".index.json").read_text(encoding="utf-8"))
    ids = [n["id"] for n in idx["nodes"]]
    check(len(ids) == len(set(ids)) and "feat-cart" in ids and (fixed / "INDEX.md").exists(), "ids assigned, unique, INDEX.md generated")
    wr("agent-work/kb-fix/summaries.tsv", "feat-discount-codes\tDiscount rounding rules, with one open contradiction.\n"
                                           "arch-error-codes\tList of error codes.\n")
    rc, out = py("kb_write.py", "summaries", "agent-work/kb-fix/summaries.tsv")
    doc = (fixed / "projects/tiny-shop/features/discount-codes.md").read_text(encoding="utf-8")
    check(rc == 0 and 'summary: "Discount rounding rules, with one open contradiction."' in doc
          and "Discounts are rounded down to a whole cent." in doc, "librarian summaries are written as metadata, text untouched", out)
    rc, out = py("kb_index.py", "agent-work/kb-fix/out")
    check(rc == 0 and f"{OK} duplicate ids: 0" in out and "dangling links: 2" in out and "oversized sections: 1" in out,
          "report: duplicate ids 0; dangling links and the oversized section flagged, not split", out)
    (WS / "empty").mkdir(exist_ok=True)
    rc, out = py("kb_inventory.py", WS / "empty", "--out", WS / "empty-out")
    check(rc == 0 and "nothing to fix" in out, "an empty KB folder is handled", out)

    # ------------------------------------------------------------ 3
    section("3. Project snapshot")
    shutil.copytree(fixed, WS / "central-fixed")  # Burak promotes the fixed KB himself
    install("--kb", WS / "central-fixed")
    rc, out = py("kb_snapshot.py", "--edd", SAMPLE / "edd.md")
    check(rc == 0 and (PROJ / "kb/features/cart.md").exists() and (PROJ / "kb/shared/conventions.md").exists(),
          "kb/ holds the project's notes plus shared/", out)
    parts = sorted((PROJ / "kb/edd").glob("*.md"))
    joined = ""
    for p in parts:
        body = re.sub(r"\A---\n.*?\n---\n", "", p.read_text(encoding="utf-8"), flags=re.S)
        joined += "\n".join(l for l in body.split("\n") if not re.fullmatch(r"<!-- id: .* -->", l))
    check(len(parts) == 3 and joined == (SAMPLE / "edd.md").read_text(encoding="utf-8"),
          "the EDD is split by headings into kb/edd/, byte for byte verbatim")
    rc, out = py("kb_get.py", "edd-01.1")
    check(rc == 0 and "rounded down to a whole cent" in out and "Free shipping" not in out,
          "kb_get.py returns one node, not the whole document", out)
    rc, out = py("guard.py", "kb")
    check(rc == 0, "the snapshot is sealed (KB lock manifest)", out)
    rc, out = py("kb_write.py", "--kb", "kb", "summary", "overview", "x")
    check(rc != 0 and "read-only snapshot" in out, "the snapshot is read-only, even for the librarian's tool", out)

    # ------------------------------------------------------------ 4
    section("4. Guard checks, each catching a violation")
    shutil.copy(SAMPLE / "task-T1.1.md", PROJ / "agent-work/tasks/G0.md")
    note, cart, tests = "agent-work/tasks/G0.md", rd("shop/cart.py"), rd("tests/test_cart.py")

    def guard(key, role, mutate):
        py("guard.py", "begin", key)
        mutate()
        rc, out = py("guard.py", "check", key, "--role", role, "--note", note)
        wr("shop/cart.py", cart)
        wr("tests/test_cart.py", tests)
        return rc, out

    rc, out = guard("g1", "impl", lambda: (wr("shop/cart.py", cart + "\n# x\n"), wr("tests/test_cart.py", tests + "\n# x\n")))
    check(rc == 1 and "test lock: the implementer changed test files: tests/test_cart.py" in out, "test lock: an implementer touching a test is rejected", out)
    rc, out = guard("g2", "impl", lambda: (wr("shop/cart.py", cart + "\n# x\n"), wr("shop/extra.py", "X = 1\n")))
    (PROJ / "shop/extra.py").unlink()
    check(rc == 2 and "scope guard: outside the task's files in scope: shop/extra.py" in out and "VERDICT: GATE" in out,
          "scope guard: a file outside the task note is a GATE", out)
    overview = rd("kb/overview.md")
    rc, out = guard("g3", "impl", lambda: (wr("shop/cart.py", cart + "\n# x\n"), wr("kb/overview.md", overview + "edited\n")))
    wr("kb/overview.md", overview)
    check(rc == 1 and "KB lock: kb/ was changed: changed: overview.md" in out, "KB lock: a change under kb/ is rejected", out)
    rc, out = guard("g4", "impl", lambda: wr("shop/cart.py", cart.replace("return self.subtotal_cents()", "return self.subtotal_cents() + 1")))
    check(rc == 1 and "tests: red, DONE is rejected" in out, "tests green: a red test run rejects DONE", out)
    check("FAIL: test_total_sums_lines" in out and len(out.splitlines()) < 30 and "full log: agent-work/logs/last-test.log" in out,
          "trimmed output: only the failing tests are shown, the full log stays on disk", out)
    rc, out = guard("g5", "tests", lambda: wr("tests/test_cart.py", tests.replace(MAIN_GUARD, "\n# only a comment\n" + MAIN_GUARD)))
    check(rc == 1 and "new feature tests must fail before the code exists" in out, "test-first: new tests that do not fail are rejected", out)
    rc, out = guard("g6", "tests", lambda: wr("shop/cart.py", cart + "\n# x\n"))
    check(rc == 1 and "the test-writer changed non-test files: shop/cart.py" in out, "the test-writer cannot touch source files", out)
    rc, out = guard("g7", "impl", lambda: wr("shop/cart.py", cart + "\n# a harmless comment\n"))
    check(rc == 0 and "VERDICT: OK" in out, "a clean change passes every guard", out)
    rc, out = py("run_tests.py", "lint")
    check(rc == 0 and "LINT SKIPPED" in out, "no lint command configured: lint is skipped, not failed", out)
    (PROJ / "agent-work/tasks/G0.md").unlink()
    check(git("status", "--porcelain") == "", "the sample repo is clean again after the guard tests", git("status", "--porcelain"))

    # ------------------------------------------------------------ 5
    section("5. Dry run of the run book (stub agents)")
    rc, out = py("flow.py", "next")
    check(rc != 0 and "state.json not found" in out, "flow.py refuses to run before init", out)
    wr("agent-work/plan.md", (SAMPLE / "plan.md").read_text(encoding="utf-8").replace("cites: edd-02, edd-02.1", "cites: edd-99"))
    rc, out = py("flow.py", "check-plan")
    check(rc != 0 and "cites unknown KB id 'edd-99'" in out, "a plan that cites an unknown KB id is rejected", out)
    shutil.copy(SAMPLE / "plan.md", PROJ / "agent-work/plan.md")
    rc, out = py("flow.py", "init")
    check(rc != 0 and "the plan is DRAFT" in out, "pause: the plan must be approved before work starts", out)
    wr("agent-work/plan.md", rd("agent-work/plan.md").replace("Status: DRAFT", "Status: APPROVED"))
    rc, out = py("flow.py", "init")
    check(rc == 0, "approved plan loaded: 2 tickets, 3 subtasks", out)
    rc, out = py("flow.py", "next")
    first = parse_step(out)
    check(first["kind"] == "SPAWN" and first["agent"] == "task-planner" and git("rev-parse", "--abbrev-ref", "HEAD") == "agent/T1-discount-codes-and-shipping",
          "first step: task-planner for T1.1, on branch agent/T1-discount-codes-and-shipping", out)
    rc, bad = py("flow.py", "result", "T1.1", "APPROVE")
    check(rc != 0 and "must be one of: DONE, GATE, FAIL" in bad, "a verdict that does not fit the agent is refused", bad)
    trace = []
    stop = drive(out, trace)
    seq = [(t[1], t[2], t[3]) for t in trace if t[0] == "T1.1"]
    want = [("task-planner", "try 1/2", "DONE"), ("test-writer", "attempt 1/2", "DONE"), ("reviewer", "round 1/2", "OK"),
            ("implementer", "attempt 1/2", "DONE"), ("implementer", "attempt 2/2", "DONE"), ("reviewer", "round 1/2", "CHANGES"),
            ("implementer", "fix after review", "DONE"), ("reviewer", "round 2/2", "OK")]
    check(seq == want, "T1.1 ran: note, tests, test review, code (2 attempts), review, fix, review", "\n".join(map(str, trace)))
    rej = next((t[4] for t in trace if t[2] == "attempt 1/2" and t[1] == "implementer"), "")
    check("guard REJECT" in rej and "test lock" in rej, "attempt 1 changed a test: the guard rejected it inside the run", rej)
    check("WEAKENED" not in rd("tests/test_cart.py") and "WEAKENED" in rd("agent-work/logs/T1.1-rejected/tests/test_cart.py"),
          "the tests were restored; the rejected version is kept under agent-work/logs/")
    log = git("log", "--reverse", "--format=%s", "main..HEAD").splitlines()
    check(log[:3] == ["T1.1 tests: Percent discount code on the cart", "T1.1: Percent discount code on the cart",
                      "T1.1 fix: Percent discount code on the cart"], "commits: tests apart from code, then the review fix", log)
    shas = git("log", "--reverse", "--format=%h", "main..HEAD").splitlines()
    check(git("show", "--name-only", "--format=", shas[0]) == "tests/test_cart.py" and git("show", "--name-only", "--format=", shas[1]) == "shop/cart.py",
          "the tests commit holds only tests, the code commit only code")
    check(stop["kind"] == "PAUSE" and "calibration" in stop["rest"], "pause after the first subtask: calibration and spend checkpoint", stop["raw"])
    rc, spend1 = py("spend.py", "report", "--claude-dir", WS / "no-claude-dir")
    rc, out = py("flow.py", "ack", "calibration")
    stop = drive(out, trace)
    seq2 = [(t[1], t[3]) for t in trace if t[0] == "T1.2"]
    check(seq2[:5] == [("task-planner", "DONE"), ("test-writer", "DONE"), ("reviewer", "CHANGES"), ("test-writer", "DONE"), ("reviewer", "OK")],
          "T1.2 tests: the reviewer asked for changes, the test-writer fixed them, second review passed", "\n".join(map(str, trace)))
    check(seq2[5:] == [("implementer", "FAIL"), ("implementer", "FAIL"), ("implementer-deep", "FAIL"), ("advisor", "ASK_BURAK")],
          "hard caps on T1.2: implementer 2 attempts, implementer-deep 1, then the advisor", "\n".join(map(str, trace)))
    st = json.loads(rd("agent-work/state.json"))
    check(st["subs"]["T1.2"]["phase"] == "parked" and "Q-T1.2-1" in rd("agent-work/questions.md")
          and "threshold after discount" in rd("agent-work/questions.md"), "ASK_BURAK: the question is in questions.md and T1.2 is parked")
    rc, green = py("run_tests.py")
    check("agent-kit:T1.2" in git("stash", "list") and git("status", "--porcelain") == "" and "TEST GREEN" in green,
          "the parked subtask's unfinished tests are stashed, not deleted: the branch stays green for the next subtask", green)
    check(stop["kind"] == "PAUSE" and "ticket-end T1" in stop["rest"] and "T1.2 (parked)" in stop["raw"],
          "pause at ticket end for Burak's diff review, naming what is not done", stop["raw"])
    facts, desc = rd("agent-work/pr/T1.facts.md"), rd("agent-work/pr/T1.md")
    check(trace[-1][:2] == ("T1", "pr-writer") and "accepts: the discount is rounded down to a whole cent" in facts
          and "Free shipping threshold (NOT in this pull request)" in facts and "T1.1: Percent discount code" in facts,
          "ticket end: a script collects the pull request facts (criteria, commits, files, what is left out)", facts)
    check(desc.startswith("TITLE: T1 Discount codes on the cart") and "subtracts it from the total" in desc,
          "the pr-writer's description passed the checks and is kept", desc)
    check("pull request description: agent-work/pr/T1.md" in stop["raw"]
          and "git push -u origin agent/T1-discount-codes-and-shipping" in stop["raw"],
          "the pause names the description file and gives Burak the push command; the kit never pushes", stop["raw"])
    status = rd("agent-work/status.md")
    check("| T1.1 | Percent discount code on the cart | standard, tdd | done | 2/2 |" in status and "| parked |" in status,
          "status.md is current (T1.1 done, T1.2 parked)", status)

    # second ticket: work continues on what does not depend on the parked subtask
    rc, out = py("flow.py", "ack", "ticket", "T1")
    n = len(trace)
    stop = drive(out, trace)
    check(git("rev-parse", "--abbrev-ref", "HEAD") == "agent/T2-receipt" and [(t[1], t[3]) for t in trace[n:]] ==
          [("task-planner", "DONE"), ("implementer", "DONE"), ("reviewer", "OK")],
          "T2 starts on its own branch while T1.2 waits; a light-check task skips the test-writer", "\n".join(map(str, trace[n:])))
    st = json.loads(rd("agent-work/state.json"))
    check(st["subs"]["T2.1"]["phase"] == "parked" and "The reviewer changed files" in st["subs"]["T2.1"]["note"],
          "a reviewer that edits code is caught: the subtask is parked for Burak", st["subs"]["T2.1"]["note"])
    check(git("status", "--porcelain") == "" and "agent-kit:T2.1" in git("stash", "list"),
          "the reviewer's edit was taken out of the tree into a stash for Burak to look at")
    py("flow.py", "unpark", "T2.1", "--to", "review", "--without-parked-work")  # Burak does not want that edit
    rc, out = py("flow.py", "next")
    stop = drive(out, trace)
    check(stop["kind"] == "PAUSE" and "ticket-end T2" in stop["rest"] and json.loads(rd("agent-work/state.json"))["subs"]["T2.1"]["phase"] == "done",
          "the review is repeated without the reviewer's edit and T2.1 is done; pause at the end of T2", stop["raw"])
    check("agent-kit:T2.1" in git("stash", "list"), "the unwanted edit is still in the stash: the kit deleted nothing")
    desc2 = rd("agent-work/pr/T2.md")
    check("was not used (it uses a code block, a table or HTML)" in trace[-1][4] and "|---|" not in desc2
          and "## Changes\n- Discount amount on the cart" in desc2 and len(desc2.splitlines()) <= 30
          and "No new tests for: Discount amount on the cart" in desc2 and "written and reviewed before" not in desc2,
          "a description that breaks the rules is rejected; the plain one is used, and it claims no tests that were not written", trace[-1][4] + "\n" + desc2)
    rc, out = py("flow.py", "ack", "ticket", "T2")
    check(parse_step(out)["kind"] == "BLOCKED" and "T1.2 (parked)" in out, "only the parked subtask is left: the run waits for Burak's answer", out)

    # Burak answers the question; T1.2 comes back
    global PHASE2
    PHASE2 = True
    py("flow.py", "unpark", "T1.2", "--to", "impl")
    rc, out = py("flow.py", "next")
    nxt = parse_step(out)
    check(nxt["kind"] == "SPAWN" and nxt["agent"] == "implementer" and nxt["label"] == "attempt 1/2"
          and git("rev-parse", "--abbrev-ref", "HEAD") == "agent/T1-discount-codes-and-shipping",
          "unpark puts T1.2 back in play with fresh attempts, back on the T1 branch", out)
    n = len(trace)
    stop = drive(out, trace)
    seq3 = [(t[1], t[2], t[3]) for t in trace[n:]]
    check(seq3 == [("implementer", "attempt 1/2", "DONE"), ("advisor", "call 1/2", "APPROVE"),
                   ("reviewer-deep", "round 1/2", "CHANGES"), ("implementer", "fix after review", "DONE"),
                   ("reviewer-deep", "round 2/2", "CHANGES"), ("advisor", "call 2/2", "APPROVE"),
                   ("pr-writer", "pull request description", "DONE")],
          "scope GATE goes to the advisor; the risk-flagged subtask gets reviewer-deep; 2 review rounds, then the advisor", "\n".join(map(str, trace[n:])))
    check("scope-gate" in trace[n][4] and "advisor approved the wider scope" in trace[n + 1][4],
          "the out-of-scope file was committed only after the advisor approved it", trace[n][4] + " | " + trace[n + 1][4])
    check(stop["kind"] == "PAUSE" and "ticket-end T1" in stop["rest"], "T1 pauses again for Burak's review of the new work", stop["raw"])
    facts = rd("agent-work/pr/T1.facts.md")
    check("Free shipping threshold (done) (risk-flagged" in facts and "shop/shipping.py" in facts,
          "the pull request facts were rebuilt after T1.2 came back and finished", facts)
    rc, out = py("flow.py", "ack", "ticket", "T1")
    check(parse_step(out)["kind"] == "FINISHED", "every subtask done and every ticket reviewed: FINISHED", out)
    log = git("log", "--reverse", "--format=%s", "main..HEAD").splitlines()
    check(log[3:] == ["T1.2 tests: Free shipping threshold", "T1.2: Free shipping threshold",
                      "T1.2 fix: Free shipping threshold"], "T1 branch history: tests, code, fix for each subtask", log)
    check("agent-kit:T1.2" not in git("stash", "list") and "ShippingThresholdTest" in rd("tests/test_cart.py"),
          "the parked tests came back from the stash when T1.2 resumed")
    tracked = git("ls-files")
    check(not any(x in tracked for x in ("kb-tools", "agent-work", "agent-kit.config", ".claude")) and run(["git", "remote"])[1].strip() == ""
          and git("status", "--porcelain") == "", "no kit file was ever committed, nothing was pushed, the tree is clean")
    rc, out = py("run_tests.py")
    check(rc == 0 and "TEST GREEN" in out, "the project's tests are green at the end", out)

    # ------------------------------------------------------------ 6
    section("6. Spend report")
    check("no transcripts found" in spend1 and "| T1.1 | implementer | 3 | 45000 |" in spend1 and "| T1.1 | task-planner | 1 | 9000 |" in spend1,
          "without transcripts: the run log gives tokens per subtask and agent", spend1)
    enc = re.sub(r"[^A-Za-z0-9]", "-", str(PROJ.resolve()))
    tdir = WS / "claude" / "projects" / enc

    def msg(mid, model, i, cw, cr, o):
        return json.dumps({"type": "assistant", "message": {"id": mid, "model": model, "usage": {
            "input_tokens": i, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr, "output_tokens": o}}})

    (tdir / "s1" / "subagents").mkdir(parents=True)
    (tdir / "s1.jsonl").write_text("\n".join([
        json.dumps({"type": "user", "message": {"content": "hi"}}),
        msg("m1", "claude-sonnet-test", 10, 500, 0, 30), msg("m1", "claude-sonnet-test", 10, 500, 0, 30),
        msg("m2", "claude-sonnet-test", 5, 0, 500, 20), msg("m3", "claude-opus-test", 50, 0, 900, 400), "not json"]) + "\n")
    (tdir / "s1" / "subagents" / "agent-a1.jsonl").write_text(msg("x1", "claude-sonnet-test", 100, 20, 300, 40) + "\n")
    (tdir / "s1" / "subagents" / "agent-a1.meta.json").write_text(json.dumps({"agentType": "implementer"}))
    rc, out = py("spend.py", "report", "--claude-dir", WS / "claude")
    check("| implementer | claude-sonnet-test | 1 | 100 | 20 | 300 | 40 |" in out, "per agent, from the transcripts: the implementer subagent row", out)
    check("| main session (orchestrator, planner) | claude-sonnet-test | 2 | 15 | 500 | 500 | 50 |" in out
          and "| main session (orchestrator, planner) | claude-opus-test | 1 | 50 | 0 | 900 | 400 |" in out,
          "per model for the main session; a streamed message is counted once", out)
    check((PROJ / "agent-work/spend-report.md").exists() and "Per agent: " in out, "the report is saved to agent-work/spend-report.md")

    # ------------------------------------------------------------ summary
    print("\n" + "=" * 60)
    failed = [r for r in results if not r[1]]
    for name in dict.fromkeys(r[0] for r in results):
        rs = [r for r in results if r[0] == name]
        print(f"{OK if all(r[1] for r in rs) else BAD} {name}: {sum(r[1] for r in rs)}/{len(rs)} checks")
    print(f"total: {len(results) - len(failed)}/{len(results)} checks passed")
    if not a.keep:
        shutil.rmtree(WS, ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
