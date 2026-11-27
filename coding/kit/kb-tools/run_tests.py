#!/usr/bin/env python3
"""Run the project's test or lint command and print only what failed. Never the full log.

usage: python3 kb-tools/run_tests.py [test|lint] [--max-lines N] [-- extra args for the command]

The command comes from agent-kit.config.json (test_command, lint_command).
The full output is saved to agent-work/logs/last-<kind>.log for a targeted read.
exit code: 0 green or skipped, 1 red, 3 the command could not be started.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import re
import shlex
import subprocess
import time
from pathlib import Path

import kblib as K

FAIL_RE = re.compile(
    r"FAIL|ERROR|Error\b|Exception|Traceback|assert|[Ee]xpected|^E\s|✗|✕|BUILD FAILURE|"
    r"Tests run:.*(Failures: [1-9]|Errors: [1-9])|^\s*File \"|\bnot ok\b|panic:|\bwarning\b.*\berror\b")
SUMMARY_RE = re.compile(r"^(Ran \d+|OK\b|FAILED|Tests run:|\d+ (passed|failed)|=+ .* in [\d.]+s|BUILD (SUCCESS|FAILURE))")
FORBIDDEN = re.compile(r"\bgit\s+(push|merge|rebase|reset)\b|\b(pip3?|npm|yarn|pnpm|brew|apt(-get)?)\s+(install|add|i)\b")


def run(kind, cfg, extra=(), max_lines=60, root="."):
    """Return (state, text). state is green, red, skipped or norun."""
    cmd = (cfg.get(f"{kind}_command") or "").strip()
    if not cmd:
        return "skipped", f"{kind.upper()} SKIPPED (no {kind}_command in {K.CONFIG_NAME})"
    if FORBIDDEN.search(cmd):
        return "norun", f"{kind.upper()} NOT RUN: '{cmd}' contains a command the kit never runs"
    argv = shlex.split(cmd) + list(extra)
    t0 = time.time()
    try:
        r = subprocess.run(argv, cwd=root, capture_output=True, text=True, errors="replace",
                           timeout=int(cfg.get("test_timeout_s", 900)))
        out, rc = (r.stdout or "") + (r.stderr or ""), r.returncode
    except FileNotFoundError:
        return "norun", f"{kind.upper()} NOT RUN: command not found: {argv[0]}"
    except subprocess.TimeoutExpired as e:
        out, rc = (e.stdout or "") + (e.stderr or "") if isinstance(e.stdout, str) else "", 124
        out += f"\nTIMEOUT after {cfg.get('test_timeout_s', 900)} s"
    secs = time.time() - t0
    log = Path(root) / K.WORK / "logs" / f"last-{kind}.log"
    K.write(log, out)
    lines = out.splitlines()
    summary = next((l.strip() for l in reversed(lines) if SUMMARY_RE.match(l.strip())), "")
    if rc == 0:
        return "green", f"{kind.upper()} GREEN exit=0 {secs:.1f}s" + (f" | {summary}" if summary else "")
    keep, last = [], None
    for l in lines:
        if FAIL_RE.search(l) and l.strip() != last:
            keep.append(l.rstrip())
            last = l.strip()
    if not keep:
        keep = [l.rstrip() for l in lines[-15:]]
    more = len(keep) - max_lines
    text = [f"{kind.upper()} RED exit={rc} {secs:.1f}s" + (f" | {summary}" if summary else "")]
    text += keep[:max_lines]
    if more > 0:
        text.append(f"... {more} more failing lines")
    text.append(f"full log: {log.relative_to(root) if root != '.' else log} ({len(lines)} lines)")
    return "red", "\n".join(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", nargs="?", default="test", choices=("test", "lint"))
    ap.add_argument("--max-lines", type=int, default=60)
    ap.add_argument("extra", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    extra = a.extra[1:] if a.extra[:1] == ["--"] else a.extra
    state, text = run(a.kind, K.load_config(), extra, a.max_lines)
    print(text)
    raise SystemExit({"green": 0, "skipped": 0, "red": 1, "norun": 3}[state])


if __name__ == "__main__":
    main()
