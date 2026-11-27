#!/usr/bin/env python3
"""Environment checks for an installed agent-kit. Run from the project root.

usage: python3 kb-tools/env_check.py
"""
import sys

sys.dont_write_bytecode = True

import json
import shlex
import shutil
from pathlib import Path

import kblib as K

AGENTS = ("task-planner", "test-writer", "implementer", "implementer-deep", "advisor", "reviewer",
          "reviewer-deep", "librarian", "pr-writer", "Explore")
SKILLS = ("breakdown", "run-book", "kb-fix")


def main():
    bad = 0

    def line(mark, text):
        nonlocal bad
        bad += mark == K.BAD
        print(f"{mark} {text}")

    v = sys.version_info
    line(K.OK if v >= (3, 9) else K.BAD, f"python3: {v.major}.{v.minor}.{v.micro} (3.9 or newer needed)")
    git = shutil.which("git")
    line(K.OK if git else K.BAD, f"git: {git or 'not found'}")
    inside = git and K.git_try("rev-parse", "--is-inside-work-tree").stdout.strip() == "true"
    line(K.OK if inside else K.BAD, "git repository: " + ("yes" if inside else "this folder is not a git repository"))
    if inside:
        has_commit = K.git_try("rev-parse", "HEAD").returncode == 0
        line(K.OK if has_commit else K.BAD, "git history: " + ("has commits" if has_commit else "no commit yet"))

    cfg = {}
    if Path(K.CONFIG_NAME).exists():
        try:
            cfg = json.loads(K.read(K.CONFIG_NAME))
            line(K.OK, f"{K.CONFIG_NAME}: valid JSON")
        except json.JSONDecodeError as e:
            line(K.BAD, f"{K.CONFIG_NAME}: not valid JSON ({e})")
    else:
        line(K.BAD, f"{K.CONFIG_NAME}: not found")
    for key in K.CONFIG_KEYS:
        val = cfg.get(key)
        if val:
            line(K.OK, f"config {key}: {val}")
        else:
            optional = key == "lint_command"
            line(K.WARN if optional else K.BAD, f"config {key}: missing" + (" (optional, lint is skipped)" if optional else ""))
    for key in ("test_command", "lint_command"):
        if cfg.get(key):
            exe = shlex.split(cfg[key])[0]
            found = shutil.which(exe) or (Path(exe).exists() and exe)
            line(K.OK if found else K.BAD, f"{key} executable '{exe}': {found or 'not found on PATH'}")
    src = cfg.get("kb_source_path")
    if src:
        ok = Path(src).expanduser().is_dir()
        line(K.OK if ok else K.BAD, f"central KB folder: {'found' if ok else 'not found: ' + src}")

    for a in AGENTS:
        if not Path(f".claude/agents/{a}.md").exists():
            line(K.BAD, f"agent file missing: .claude/agents/{a}.md")
    for s in SKILLS:
        if not Path(f".claude/skills/{s}/SKILL.md").exists():
            line(K.BAD, f"skill missing: .claude/skills/{s}/SKILL.md")
    line(K.OK, f"kit files: {len(AGENTS)} agents and {len(SKILLS)} skills checked")

    if inside:
        git_dir = Path(K.git("rev-parse", "--git-common-dir"))
        ex = git_dir / "info" / "exclude"
        marked = ex.exists() and "agent-kit" in K.read(ex)
        line(K.OK if marked else K.WARN, ".git/info/exclude: " + ("kit paths are excluded" if marked else "kit paths are NOT excluded"))
        leaked = [f for f in K.git("ls-files", "--others", "--exclude-standard").splitlines()
                  if f.startswith(("kb-tools/", "agent-work/", "kb/", ".claude/agents/", ".claude/skills/"))
                  or f == K.CONFIG_NAME]
        line(K.OK if not leaked else K.WARN, "kit files visible to git: " + (", ".join(leaked[:5]) if leaked else "none"))

    sp = next((p for p in (Path(".claude/settings.local.json"), Path(".claude/settings.json")) if p.exists()), None)
    if sp:
        try:
            perms = json.loads(K.read(sp)).get("permissions", {})
            line(K.OK, f"{sp}: {len(perms.get('allow', []))} allow rules, {len(perms.get('deny', []))} deny rules")
        except json.JSONDecodeError as e:
            line(K.BAD, f"{sp}: not valid JSON ({e})")
    else:
        line(K.BAD, "no .claude/settings.local.json: the permission rules are missing")
    if Path(K.KB).is_dir():
        diffs = K.verify_seal(K.KB)
        line(K.OK if not diffs else K.WARN, "kb/ snapshot: " + ("sealed and untouched" if not diffs else "; ".join(diffs[:3])))
    else:
        line(K.WARN, "kb/ snapshot: not made yet (run /kb-fix, then kb_snapshot.py)")
    print("RESULT: " + ("ready" if not bad else f"{bad} problem(s) to fix"))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
