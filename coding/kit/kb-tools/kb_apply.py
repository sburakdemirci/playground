#!/usr/bin/env python3
"""KB fix pass, step 5: apply an approved move plan. Text moves verbatim, by script.

usage:
  python3 kb-tools/kb_apply.py --check     validate the plan only (works on a DRAFT plan)
  python3 kb-tools/kb_apply.py             apply (needs `Status: APPROVED` in the plan)
options: --dir agent-work/kb-fix   folder with inventory.json and move-plan.md
         --out DIR                 where the fixed KB is written (default <dir>/out)

The source KB is only read. The fixed KB is a new folder, so the originals stay as the backup.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
from pathlib import Path

import kblib as K
import kb_index

ACTIONS = ("move", "dup", "conflict", "skip")


def parse_plan(text):
    m = re.search(r"^Status:\s*(\w+)", text, re.M)
    status = m.group(1).upper() if m else "DRAFT"
    rows = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if not cells or cells[0].lower() == "ref" or re.fullmatch(r":?-+:?", cells[0] or "-"):
            continue
        cells += [""] * (5 - len(cells))
        rows.append({"line": n, "ref": cells[0], "action": cells[1].lower() or "move", "dest": cells[2],
                     "status": cells[3].lower(), "note": cells[4]})
    return status, rows


def dest_ok(dest):
    parts = Path(dest).parts
    if not dest.endswith(".md") or Path(dest).is_absolute() or ".." in parts:
        return False
    if len(parts) >= 3 and parts[0] == "projects":
        parts = parts[2:]
    if parts and parts[0] == "shared":
        return len(parts) >= 2
    if len(parts) == 1:
        return parts[0] in K.TYPE_BY_FILE
    return parts[0] in K.TYPE_BY_DIR and parts[0] != "edd"


def expand(ref, inv):
    """Return the section refs that a plan ref covers, or None if unknown."""
    files = {f["ref"]: f for f in inv["files"]}
    sub = ref.endswith("*")
    base = ref.rstrip("*")
    if base in files:  # S3 and S3* both mean the whole file
        return [s["ref"] for s in files[base]["sections"]]
    f = files.get(base.split(".")[0])
    if not f:
        return None
    secs = f["sections"]
    i = next((k for k, s in enumerate(secs) if s["ref"] == base), None)
    if i is None:
        return None
    if not sub or secs[i]["level"] == 0:
        return [base]
    out = [base]
    for s in secs[i + 1:]:
        if s["level"] <= secs[i]["level"]:
            break
        out.append(s["ref"])
    return out


def validate(rows, inv):
    errors, assigned = [], {}
    all_refs = {s["ref"] for f in inv["files"] for s in f["sections"]}
    for r in rows:
        where = f"plan line {r['line']} ({r['ref']})"
        refs = expand(r["ref"], inv)
        if refs is None:
            errors.append(f"{where}: unknown ref")
            continue
        if r["action"] not in ACTIONS:
            errors.append(f"{where}: action must be one of {', '.join(ACTIONS)}")
            continue
        if r["action"] == "dup":
            if not expand(r["dest"], inv):
                errors.append(f"{where}: dup needs the ref of the kept copy in dest")
        elif r["action"] == "skip":
            empty = {s["ref"] for f in inv["files"] for s in f["sections"] if s["empty"]}
            if any(x not in empty for x in refs):
                errors.append(f"{where}: skip is only for a heading with no text under it")
            if not r["note"]:
                errors.append(f"{where}: skip needs a note that says why")
        else:
            if not dest_ok(r["dest"]):
                errors.append(f"{where}: dest '{r['dest']}' is not a path in the layout")
            if r["status"] not in K.STATUSES:
                errors.append(f"{where}: status must be one of {', '.join(K.STATUSES)}")
        for ref in refs:
            if ref in assigned:
                errors.append(f"{where}: {ref} is already covered by plan line {assigned[ref]['line']}")
            assigned[ref] = r
    for r in rows:
        if r["action"] == "dup":
            for t in expand(r["dest"], inv) or []:
                if t not in assigned or assigned[t]["action"] in ("dup", "skip"):
                    errors.append(f"plan line {r['line']} ({r['ref']}): kept copy {t} is not moved anywhere")
    missing = sorted(all_refs - set(assigned), key=lambda x: [int(n) for n in re.findall(r"\d+", x)])
    if missing:
        errors.append("not covered by the plan: " + ", ".join(missing))
    return errors, assigned


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=f"{K.WORK}/kb-fix")
    ap.add_argument("--out")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    d = Path(a.dir)
    out = Path(a.out) if a.out else d / "out"
    for name in ("inventory.json", "move-plan.md"):
        if not (d / name).exists():
            K.die(f"{d}/{name} not found. Run kb_inventory.py first.")
    inv = json.loads(K.read(d / "inventory.json"))
    src = Path(inv["src"])
    status, rows = parse_plan(K.read(d / "move-plan.md"))
    if not rows:
        K.die("the move plan has no rows")
    stale = [f["path"] for f in inv["files"]
             if not (src / f["path"]).exists() or K.sha(K.read(src / f["path"])) != f["sha"]]
    if stale:
        K.die("the source KB changed since the inventory, run kb_inventory.py again: " + ", ".join(stale[:5]))
    errors, assigned = validate(rows, inv)
    if errors:
        print(f"{K.BAD} move plan has {len(errors)} problem(s):")
        for e in errors:
            print(f"   - {e}")
        raise SystemExit(1)
    n_move = sum(1 for r in assigned.values() if r["action"] in ("move", "conflict"))
    n_dup = sum(1 for r in assigned.values() if r["action"] == "dup")
    n_skip = len(assigned) - n_move - n_dup
    print(f"{K.OK} move plan is valid: {len(assigned)} sections, {n_move} to move, {n_dup} duplicates, "
          f"{n_skip} empty headings skipped, {sum(1 for r in rows if r['action'] == 'conflict')} conflicts")
    if a.check:
        if status != "APPROVED":
            print(f"{K.WARN} Status is {status}. Burak sets `Status: APPROVED` before it can be applied.")
        return
    if status != "APPROVED":
        K.die(f"the plan is {status}. Burak reviews it and sets `Status: APPROVED` first.")
    if out.exists() and any(out.iterdir()):
        K.die(f"{out} already has files. Nothing is overwritten: pass another --out.")

    # build destination files, in plan order
    dests, checks, conflicts, dup_lines = {}, [], [], 0
    for f in inv["files"]:
        lines = K.split_fm(K.read(src / f["path"]))[1].splitlines()
        whole = {r["ref"] for r in rows}
        for s in f["sections"]:
            r = assigned[s["ref"]]
            chunk = lines[s["start"]: s["end"]]
            if r["action"] in ("dup", "skip"):
                dup_lines += len(chunk) if r["action"] == "dup" else 0
                continue
            d_ = dests.setdefault(r["dest"], {"order": r["line"], "chunks": [], "statuses": [], "fm": {}})
            d_["chunks"].append((s["ref"], chunk))
            d_["statuses"].append(r["status"])
            if f["ref"] in whole:
                d_["fm"].update({k: v for k, v in f["fm"].items() if k in ("aliases", "tags") and v})
            if r["action"] == "conflict" and all(c[0] is not r for c in conflicts):
                conflicts.append((r, f, s))  # one question per plan row
    mixed = []
    for dest, d_ in sorted(dests.items(), key=lambda kv: kv[1]["order"]):
        body = []
        for ref, chunk in d_["chunks"]:
            if body and body[-1].strip():
                body.append("")
            body += chunk
        text = "\n".join(body).rstrip("\n") + "\n"
        typ = K.detect_type(dest)[0]
        fm = {"type": typ, "status": d_["statuses"][0], "updated": K.today(), **d_["fm"]}
        if len(set(d_["statuses"])) > 1:
            mixed.append(dest)
        K.write(out / dest, K.set_fm(text, fm))
        written = K.split_fm(K.read(out / dest))[1]
        for ref, chunk in d_["chunks"]:
            checks.append((ref, "\n".join(chunk).rstrip("\n") in written))

    # contradictions go to Burak, not to the AI
    if conflicts:
        qpath = Path(K.WORK) / "questions.md"
        q = K.read(qpath) if qpath.exists() else "# Questions for Burak\n"
        for r, f, s in conflicts:
            q += (f"\n## Q-kb-{s['ref']} (open)\n- date: {K.today()}\n- type: KB contradiction\n"
                  f"- where: {r['dest']} (from {f['path']}, \"{s['title'] or 'preamble'}\")\n"
                  f"- note: {r['note']}\n- answer:\n")
        K.write(qpath, q)

    nodes, edges, prob, bad = kb_index.run(out, write_ids=True, quiet=True)
    ok = sum(1 for _, good in checks if good)
    report = [f"# KB fix report ({K.today()})", "", f"source (untouched): {src}", f"fixed KB: {out}", ""]

    def line(mark, text):
        report.append(f"- {mark} {text}")
        print(f"{mark} {text}")

    line(K.OK if ok == len(checks) else K.BAD, f"verbatim: {ok}/{len(checks)} moved sections found unchanged in their new file")
    for ref, good in checks:
        if not good:
            line(K.BAD, f"   {ref} did not arrive unchanged")
    line(K.OK, f"coverage: {len(assigned)} of {len(assigned)} source sections are in the plan "
               f"({n_dup} duplicates not copied, {dup_lines} lines; {n_skip} empty headings skipped)")
    line(K.OK, f"originals: source KB was only read, {len(inv['files'])} files unchanged")
    line(K.OK if not bad else K.BAD, f"ids: {len(nodes)} nodes, duplicate ids: {len(prob['duplicate ids'])}")
    line(K.OK, f"index: {out}/INDEX.md ({len(nodes)} nodes, {len(edges)} edges)")
    for name in ("dangling links", "bad typed links", "oversized sections", "missing file summaries"):
        line(K.OK if not prob[name] else K.WARN, f"{name}: {len(prob[name])}")
        report += [f"  - {it}" for it in prob[name]]
    if mixed:
        line(K.WARN, "files that got rows with different statuses (first one used): " + ", ".join(mixed))
    line(K.WARN if conflicts else K.OK, f"open questions written to {K.WORK}/questions.md: {len(conflicts)}")
    K.write(d / "fix-report.md", "\n".join(report) + "\n")
    print(f"report: {d}/fix-report.md")
    raise SystemExit(0 if ok == len(checks) and not bad else 1)


if __name__ == "__main__":
    main()
