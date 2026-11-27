#!/usr/bin/env python3
"""Install agent-kit into a project. Run it yourself in a terminal, outside Claude Code.

usage: python3 install.py TARGET [options]

  --project-name NAME     --test-command "CMD"      --lint-command "CMD"
  --test-paths "G,G"      --source-paths "G,G"      --kb PATH (the central KB)
  --managed PATH          read this managed settings file instead of the system one
  --force                 overwrite kit files that differ (use it to update the kit)
  --no-input              never ask; report missing config values instead

What it does:
  1. copies the kit (agents, skills, kb-tools, work templates) into TARGET
  2. hides the kit from git through .git/info/exclude (the shared .gitignore is not touched)
  3. reads the managed settings and writes matching permission rules to .claude/settings.local.json
  4. writes agent-kit.config.json (asks for missing values)
  5. runs the environment checks
Python standard library only. Running it again is safe.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import json
import platform
import re
import shutil
import subprocess
from pathlib import Path

OK, WARN, BAD = "\u2705", "\u26a0\ufe0f", "\u274c"
KIT = Path(__file__).resolve().parent / "kit"
CONFIG = "agent-kit.config.json"
MARK_A, MARK_B = "# >>> agent-kit (written by install.py, do not edit inside)", "# <<< agent-kit"
MANAGED = {"Darwin": "/Library/Application Support/ClaudeCode/managed-settings.json",
           "Linux": "/etc/claude-code/managed-settings.json",
           "Windows": r"C:\Program Files\ClaudeCode\managed-settings.json"}

# (rule, a sample command it must allow). Read-only git only: flow.py makes branches and commits itself.
ALLOW = [("Bash(python3 kb-tools/*)", "python3 kb-tools/flow.py next"),
         ("Bash(git status *)", "git status --short"),
         ("Bash(git diff *)", "git diff abc123..HEAD"),
         ("Bash(git log *)", "git log --oneline -5")]
DENY = ["Bash(git push *)", "Bash(git merge *)", "Bash(git rebase *)", "Bash(git reset --hard*)",
        "Bash(git * --force*)", "Bash(git commit --amend*)", "Bash(git clean *)", "Bash(git branch -D *)",
        "Bash(git filter-branch *)", "Bash(git checkout -f *)", "Bash(git switch -f *)",
        "Bash(git switch --discard-changes *)", "Bash(git restore *)", "Bash(git stash drop *)",
        "Bash(pip install *)", "Bash(pip3 install *)", "Bash(python3 -m pip *)", "Bash(npm install *)",
        "Bash(npm i *)", "Bash(npx *)", "Bash(yarn add *)", "Bash(pnpm add *)", "Bash(brew install *)",
        "Bash(curl *)", "Bash(wget *)",
        "Edit(/kb/**)", "Edit(/kb-tools/**)", "Edit(/.claude/**)", "Edit(/agent-kit.config.json)",
        "Edit(/agent-work/state.json)", "Edit(/agent-work/.guard/**)"]

bad_count = 0


def line(mark, text):
    global bad_count
    bad_count += mark == BAD
    print(f"{mark} {text}")


def rule_hits(rule, tool, sample):
    """Would this permission rule match the sample command (Bash) or path (Read/Edit)?"""
    m = re.fullmatch(r"(\w+)(?:\((.*)\))?", rule.strip(), re.S)
    if not m or m.group(1) != tool:
        return False
    pat = m.group(2)
    if pat is None or pat in ("", "*"):
        return True
    if pat.endswith(":*"):
        pat = pat[:-2] + " *"
    body, tail = (pat[:-2], r"(\s.*)?") if pat.endswith(" *") else (pat, "")
    return re.fullmatch(".*".join(re.escape(x) for x in body.split("*")) + tail, sample, re.S) is not None


def read_managed(path):
    """Return (settings dict or None, list of files read)."""
    p = Path(path)
    files = [p] if p.is_file() else []
    drop = p.parent / "managed-settings.d"
    if drop.is_dir():
        files += sorted(drop.glob("*.json"))
    if not files:
        return None, []
    merged = {}
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            line(WARN, f"managed settings {f}: cannot read ({e})")
            continue
        for k, v in data.items():
            if k == "permissions" and isinstance(v, dict):
                perms = merged.setdefault("permissions", {})
                for pk, pv in v.items():
                    if isinstance(pv, list):
                        perms[pk] = perms.get(pk, []) + pv
                    else:
                        perms[pk] = pv
            else:
                merged[k] = v
    return merged, files


def copy_kit(target, force):
    copied = same = kept = 0
    for src in sorted(KIT.rglob("*")):
        if not src.is_file() or "__pycache__" in src.parts or src.name == ".DS_Store":
            continue
        rel = src.relative_to(KIT)
        dst = target / rel
        if dst.exists():
            if dst.read_bytes() == src.read_bytes():
                same += 1
                continue
            if rel.parts[0] == "agent-work" or not force:
                kept += 1
                if rel.parts[0] != "agent-work":
                    line(WARN, f"kept your different {rel} (use --force to update it)")
                continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    for d in ("agent-work/tasks", "agent-work/logs"):
        (target / d).mkdir(parents=True, exist_ok=True)
    line(OK, f"kit copied: {copied} new or updated, {same} already current, {kept} kept as they were")


def write_exclude(target):
    r = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=target, capture_output=True, text=True)
    git_dir = (target / r.stdout.strip()).resolve() if not Path(r.stdout.strip()).is_absolute() else Path(r.stdout.strip())
    ex = git_dir / "info" / "exclude"
    ex.parent.mkdir(parents=True, exist_ok=True)
    paths = ["/kb-tools/", "/kb/", "/agent-work/", f"/{CONFIG}", "/.claude/settings.local.json"]
    paths += [f"/.claude/agents/{p.name}" for p in sorted((KIT / ".claude/agents").glob("*.md"))]
    paths += [f"/.claude/skills/{p.name}/" for p in sorted((KIT / ".claude/skills").iterdir()) if p.is_dir()]
    old = ex.read_text(encoding="utf-8") if ex.exists() else ""
    old = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B) + r"\n?", "", old, flags=re.S)
    block = "\n".join([MARK_A, *paths, MARK_B]) + "\n"
    ex.write_text(old + ("" if old.endswith("\n") or not old else "\n") + block, encoding="utf-8")
    tracked = subprocess.run(["git", "ls-files", "--", "kb-tools", "kb", "agent-work", CONFIG], cwd=target,
                             capture_output=True, text=True).stdout.split()
    line(OK, f".git/info/exclude: {len(paths)} kit paths hidden from git; the shared .gitignore is untouched")
    if tracked:
        line(WARN, "these kit paths are already tracked by git, exclude cannot hide them: " + ", ".join(tracked[:5]))


def write_config(target, a):
    path = target / CONFIG
    cfg = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    given = {"project_name": a.project_name, "test_command": a.test_command, "lint_command": a.lint_command,
             "test_paths": a.test_paths, "source_paths": a.source_paths, "kb_source_path": a.kb}
    ask = {"project_name": "Project name (the folder name under projects/ in the central KB)",
           "test_command": "Test command (for example: mvn -q test)",
           "lint_command": "Lint command (empty for none)",
           "test_paths": "Test path globs, comma separated (for example: src/test/**)",
           "source_paths": "Source path globs, comma separated (for example: src/main/**)",
           "kb_source_path": "Central KB folder (absolute path)"}
    for key, question in ask.items():
        val = given[key] if given[key] is not None else cfg.get(key)
        if val in (None, "", []) and not a.no_input and sys.stdin.isatty():
            val = input(f"{question}: ").strip()
        if key in ("test_paths", "source_paths") and isinstance(val, str):
            val = [x.strip() for x in val.split(",") if x.strip()]
        if key == "kb_source_path" and val:
            val = str(Path(val).expanduser().resolve())
        cfg[key] = val if val is not None else ""
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    missing = [k for k in ask if not cfg.get(k) and k != "lint_command"]
    line(OK if not missing else BAD, f"{CONFIG} written" + (f"; still missing: {', '.join(missing)}" if missing else ""))
    return cfg


def write_settings(target, cfg, managed_path):
    managed, files = read_managed(managed_path)
    if managed is None:
        line(WARN, f"managed settings not found at {managed_path}. Rules are written unchecked: "
                   "treat every command as possibly denied until the first run shows otherwise")
        managed = {}
    else:
        line(OK, "managed settings read: " + ", ".join(str(f) for f in files))
    perms = managed.get("permissions", {}) if isinstance(managed.get("permissions"), dict) else {}
    m_deny, m_ask = perms.get("deny", []) or [], perms.get("ask", []) or []
    sandbox = managed.get("sandbox", {}) if isinstance(managed.get("sandbox"), dict) else {}

    if managed.get("allowManagedHooksOnly"):
        line(OK, "allowManagedHooksOnly is on: fine, the kit uses no hooks")
    if managed.get("allowManagedPermissionRulesOnly"):
        line(BAD, "allowManagedPermissionRulesOnly is on: project rules are ignored, every command will prompt. "
                  "Ask the administrator to add the kit's allow rules")
    if perms.get("disableBypassPermissionsMode"):
        line(OK, "bypass-permissions mode is disabled: fine, the kit runs in the default mode")
    if sandbox:
        line(OK, f"sandbox: enabled={sandbox.get('enabled')}, autoAllowBashIfSandboxed="
                 f"{sandbox.get('autoAllowBashIfSandboxed')}, allowUnsandboxedCommands="
                 f"{sandbox.get('allowUnsandboxedCommands')}. Every command the kit needs is in the allow list below")

    wanted = list(ALLOW)
    for key in ("test_command", "lint_command"):
        cmd = (cfg.get(key) or "").strip()
        if cmd:
            wanted += [(f"Bash({cmd})", cmd), (f"Bash({cmd} *)", cmd + " extra")]
    kb = cfg.get("kb_source_path")
    if kb:
        wanted.append((f"Read(/{Path(kb).as_posix()}/**)", f"/{Path(kb).as_posix()}/x.md"))
    allow = []
    for rule, sample in wanted:
        tool = rule.split("(")[0]
        by = next((d for d in m_deny if rule_hits(d, tool, sample)), None) if tool == "Bash" else None
        ask = next((d for d in m_ask if rule_hits(d, tool, sample)), None) if tool == "Bash" else None
        if by:
            line(BAD, f"NOT added, denied by managed rule {by}: {rule}")
            continue
        allow.append(rule)
        line(WARN if ask else OK, f"allow {rule}" + (f" (managed rule {ask} still asks each time)" if ask else ""))

    path = target / ".claude" / "settings.local.json"
    cur = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    p = cur.setdefault("permissions", {})
    denied = {rule for rule, _ in wanted if rule not in allow}
    p["allow"] = sorted((set(p.get("allow", [])) - denied) | set(allow))
    p["deny"] = sorted(set(p.get("deny", [])) | set(DENY))
    if "model" not in cur:
        cur["model"] = "opusplan"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cur, indent=2) + "\n", encoding="utf-8")
    line(OK, f"{path.relative_to(target)}: {len(p['allow'])} allow rules, {len(p['deny'])} deny rules, "
             f"model {cur['model']}")
    net = sandbox.get("network") if isinstance(sandbox.get("network"), dict) else None
    line(OK, "network: the kit needs none (no installs, standard library only)"
         + (f"; managed network settings found: {', '.join(net)}" if net else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target")
    ap.add_argument("--project-name")
    ap.add_argument("--test-command")
    ap.add_argument("--lint-command")
    ap.add_argument("--test-paths")
    ap.add_argument("--source-paths")
    ap.add_argument("--kb")
    ap.add_argument("--managed", default=MANAGED.get(platform.system(), MANAGED["Linux"]))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-input", action="store_true")
    a = ap.parse_args()
    target = Path(a.target).expanduser().resolve()
    if not target.is_dir():
        sys.exit(f"{BAD} not a folder: {target}")
    if subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=target, capture_output=True).returncode:
        sys.exit(f"{BAD} {target} is not a git repository. The kit needs one (branches, commits, diffs).")
    if target == KIT.parent or KIT in target.parents:
        sys.exit(f"{BAD} the target is the kit itself")
    print(f"agent-kit install -> {target}")
    copy_kit(target, a.force)
    write_exclude(target)
    cfg = write_config(target, a)
    write_settings(target, cfg, a.managed)
    print("--- environment checks")
    r = subprocess.run([sys.executable, "kb-tools/env_check.py"], cwd=target, capture_output=True, text=True)
    print(r.stdout.strip())
    global bad_count
    bad_count += r.stdout.count(BAD)
    print("--- result: " + ("installed" if not bad_count else f"installed with {bad_count} problem(s) marked {BAD}"))
    print("next: open Claude Code in the project, run /kb-fix, then kb_snapshot.py, /breakdown, /run-book (see README)")
    sys.exit(1 if bad_count else 0)


if __name__ == "__main__":
    main()
