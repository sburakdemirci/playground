#!/usr/bin/env python3
"""Guards without hooks. The orchestrator (through flow.py) runs these after every task.

usage:
  python3 kb-tools/guard.py begin KEY                      remember the starting point of a task
  python3 kb-tools/guard.py check KEY --role impl|tests --note agent-work/tasks/T1.1.md
  python3 kb-tools/guard.py kb                             KB lock only

checks: test lock, scope guard, KB lock, tests (green for impl, red for new tests), lint.
verdict: OK, REJECT (retry) or GATE (needs a decision). exit code 0, 1, 2.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

import kblib as K
import run_tests

GUARD = Path(K.WORK) / ".guard"


def _hash(root, rel):
    p = Path(root) / rel
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def _head(root):
    r = K.git_try("rev-parse", "HEAD", cwd=root)
    if r.returncode:
        K.die("this git repository has no commit yet. The kit needs at least one.")
    return r.stdout.strip()


def _touched(root, base):
    tracked = K.git("diff", "--name-only", base, cwd=root).splitlines()
    untracked = K.git("ls-files", "--others", "--exclude-standard", cwd=root).splitlines()
    return sorted({f for f in tracked + untracked if f.strip()})


def begin(root, key, baseline=None):
    """Remember HEAD and the files that are already dirty. Does nothing if KEY was begun before.

    With baseline (an earlier key of the same subtask) the dirty list of that key is reused, so
    the subtask's own uncommitted work keeps counting as its change.
    """
    path = Path(root) / GUARD / f"{key}.json"
    if path.exists():
        return json.loads(K.read(path))
    head = _head(root)
    base = Path(root) / GUARD / f"{baseline}.json"
    if baseline and base.exists():
        dirty = json.loads(K.read(base))["dirty"]
    else:
        dirty = {f: _hash(root, f) for f in _touched(root, head)}
    data = {"head": head, "dirty": dirty}
    K.write(path, json.dumps(data, indent=0))
    return data


def snapshot_tests(root, name, files):
    """Keep a copy of the test-writer's test files. The test lock compares against this copy."""
    snap = Path(root) / GUARD / name
    if snap.exists():
        shutil.rmtree(snap)  # kit state only
    for f in files:
        if (Path(root) / f).is_file():
            (snap / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(root) / f, snap / f)
    return snap


def restore_tests(root, name, locked, keep):
    """Undo an implementer's edits to test files. Their version is kept in `keep`, nothing is lost."""
    snap = Path(root) / GUARD / name
    for f in locked:
        cur = Path(root) / f
        if cur.is_file():
            (Path(keep) / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cur, Path(keep) / f)
        if (snap / f).is_file():
            cur.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(snap / f, cur)
        elif K.git_try("cat-file", "-e", f"HEAD:{f}", cwd=root).returncode == 0:
            K.git("checkout", "HEAD", "--", f, cwd=root)
        elif cur.is_file():
            cur.unlink()  # a new test file the implementer added; its copy is in `keep`


def changed(root, key):
    """Files that changed since begin(KEY): committed, staged, unstaged and new files."""
    path = Path(root) / GUARD / f"{key}.json"
    if not path.exists():
        K.die(f"guard key '{key}' was never begun")
    data = json.loads(K.read(path))
    return [f for f in _touched(root, data["head"])
            if f not in data["dirty"] or data["dirty"][f] != _hash(root, f)]


def scope_from_note(note):
    """The bullet list under '## Files in scope' in a task note."""
    lines = K.split_fm(K.read(note))[1].splitlines()
    out = []
    for s in K.parse_sections(lines)[1:]:
        if s.title.strip().lower() == "files in scope":
            for l in lines[s.body_start: s.end]:
                m = re.match(r"^\s*[-*]\s+`?([^`\s]+)`?", l)
                if m and not m.group(1).startswith("<"):
                    out.append(m.group(1))
    return out


def check(root, cfg, key, role, note, run=True, snapshot=None):
    """Return {'verdict', 'lines', 'changed', 'tests', 'test_lock'}.

    snapshot: name of the test-writer's copy (see snapshot_tests). Test files that still equal
    that copy are the approved tests: they are reported under 'tests', not under 'changed'.
    """
    files = changed(root, key)
    tests = cfg.get("test_paths") or []
    scope = scope_from_note(note) if note and Path(note).exists() else []
    lines, reject, gate, locked, approved = [], False, False, [], []

    def add(mark, text):
        lines.append(f"{mark} {text}")

    if role == "impl":
        snap = Path(root) / GUARD / snapshot if snapshot else None
        snap_files = sorted(p.relative_to(snap).as_posix() for p in snap.rglob("*") if p.is_file()) \
            if snap and snap.is_dir() else []
        locked = [f for f in snap_files if _hash(root, f) != hashlib.sha256((snap / f).read_bytes()).hexdigest()]
        for f in files:
            if K.matches(f, tests) and f not in locked:
                (approved if f in snap_files else locked).append(f)
        files = [f for f in files if f not in approved and f not in locked]

    if not files:
        reject = True
        add(K.BAD, "changes: the task changed no files")
    else:
        add(K.OK, f"changes: {len(files)} file(s): " + ", ".join(files[:8]) + (" ..." if len(files) > 8 else ""))

    if role == "impl":
        if locked:
            reject = True
            add(K.BAD, "test lock: the implementer changed test files: " + ", ".join(locked))
        else:
            add(K.OK, "test lock: no test file touched")
    else:
        outside = [f for f in files if not K.matches(f, tests)]
        if outside:
            reject = True
            add(K.BAD, "test lock: the test-writer changed non-test files: " + ", ".join(outside))
        else:
            add(K.OK, "test lock: only test files touched")

    if not scope:
        gate = True
        add(K.WARN, f"scope guard: no 'Files in scope' list found in {note}")
    else:
        out = [f for f in files if not K.matches(f, scope)]
        if out:
            gate = True
            add(K.WARN, "scope guard: outside the task's files in scope: " + ", ".join(out))
        else:
            add(K.OK, "scope guard: all changes are inside the task's files in scope")

    diffs = K.verify_seal(Path(root) / K.KB)
    if diffs:
        reject = True
        add(K.BAD, "KB lock: kb/ was changed: " + "; ".join(diffs[:5]))
    else:
        add(K.OK, "KB lock: kb/ is untouched")

    if run:
        state, text = run_tests.run("test", cfg, root=root)
        want = "green" if role == "impl" else "red"
        if state == "norun":
            reject = True
            add(K.BAD, text)
        elif state == "skipped":
            gate = True
            add(K.WARN, text)
        elif state == want:
            add(K.OK, f"tests: {state}, as expected" + (" (new tests fail before the code exists)" if want == "red" else ""))
            if want == "red":
                lines += ["   " + l for l in text.splitlines()[:25]]
        else:
            reject = True
            if want == "green":
                add(K.BAD, "tests: red, DONE is rejected")
                lines += ["   " + l for l in text.splitlines()]
            else:
                add(K.BAD, "tests: green, but new feature tests must fail before the code exists")
        if role == "impl":
            state, text = run_tests.run("lint", cfg, root=root)
            if state in ("red", "norun"):
                reject = True
                add(K.BAD, "lint: failed")
                lines += ["   " + l for l in text.splitlines()]
            else:
                add(K.OK, f"lint: {state}")

    verdict = "REJECT" if reject else "GATE" if gate else "OK"
    lines.append(f"VERDICT: {verdict}")
    return {"verdict": verdict, "lines": lines, "changed": files, "tests": approved, "test_lock": locked}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("begin", "check", "kb"))
    ap.add_argument("key", nargs="?")
    ap.add_argument("--role", choices=("impl", "tests"), default="impl")
    ap.add_argument("--note")
    ap.add_argument("--no-tests", action="store_true")
    a = ap.parse_args()
    if a.cmd == "kb":
        diffs = K.verify_seal(K.KB)
        print(f"{K.OK} KB lock: kb/ is untouched" if not diffs else f"{K.BAD} KB lock: " + "; ".join(diffs))
        raise SystemExit(1 if diffs else 0)
    if not a.key:
        ap.error("KEY is required")
    if a.cmd == "begin":
        d = begin(".", a.key)
        print(f"{K.OK} guard begun: {a.key} at {d['head'][:8]}, {len(d['dirty'])} file(s) already dirty")
        return
    res = check(".", K.load_config(), a.key, a.role, a.note, run=not a.no_tests)
    print("\n".join(res["lines"]))
    raise SystemExit({"OK": 0, "REJECT": 1, "GATE": 2}[res["verdict"]])


if __name__ == "__main__":
    main()
