#!/usr/bin/env python3
"""KB fix pass, step 2: inventory a messy KB without changing it.

usage:
  python3 kb-tools/kb_inventory.py [SRC] [--out agent-work/kb-fix] [--max-lines N]
  python3 kb-tools/kb_inventory.py --show REF [REF ...]     print the text of a section, verbatim

SRC defaults to kb_source_path in agent-kit.config.json. SRC is only ever read.
Each file gets a ref (S1, S2, ...) and each section a ref (S1.0 preamble, S1.1, S1.2, ...).
The move plan uses these refs.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
from pathlib import Path

import kblib as K


def norm(lines):
    return re.sub(r"\s+", " ", " ".join(lines)).strip().lower()


def scan(src, max_lines=80):
    src = Path(src)
    inv = {"src": str(src.resolve()), "max_lines": max_lines, "files": []}
    for n, p in enumerate(K.md_files(src), 1):
        text = K.read(p)
        fm_t, body = K.split_fm(text)
        lines = body.splitlines()
        secs = K.parse_sections(lines)
        f = {"ref": f"S{n}", "path": p.relative_to(src).as_posix(), "sha": K.sha(text), "lines": len(lines),
             "frontmatter": fm_t is not None, "fm": K.parse_fm(fm_t), "sections": []}
        for i, s in enumerate(secs):
            chunk = lines[s.start: s.end]
            if i == 0 and not any(l.strip() for l in chunk):
                continue
            body_lines = chunk[1:] if i else chunk
            f["sections"].append({"ref": f"S{n}.{i}", "level": s.level, "title": s.title, "start": s.start,
                                  "end": s.end, "lines": len(chunk), "hash": K.sha(norm(body_lines)),
                                  "empty": not norm(body_lines), "first": K.first_sentence(body_lines, 80)})
        inv["files"].append(f)
    return inv


def problems(inv, src):
    src = Path(src)
    out = {}
    secs = [(f, s) for f in inv["files"] for s in f["sections"]]
    by_hash, by_title = {}, {}
    for f, s in secs:
        if not s["empty"]:
            by_hash.setdefault(s["hash"], []).append(s["ref"])
        if s["title"]:
            by_title.setdefault(K.slug(s["title"], 200), []).append(s)
    out["identical text in more than one place"] = [" = ".join(v) for v in by_hash.values() if len(v) > 1]
    out["same heading, different text (duplicate or contradiction?)"] = [
        f"\"{v[0]['title']}\": " + ", ".join(s["ref"] for s in v)
        for v in by_title.values() if len(v) > 1 and len({s["hash"] for s in v}) > 1]
    out["oversized sections"] = [f"{s['ref']} ({s['lines']} lines)" for f, s in secs
                                 if s["lines"] > inv["max_lines"]]
    out["files with no frontmatter"] = [f["ref"] for f in inv["files"] if not f["frontmatter"]]
    out["files outside the layout"] = [f"{f['ref']} {f['path']}" for f in inv["files"]
                                       if K.detect_type(f["path"])[0] == "note"]
    out["empty files"] = [f"{f['ref']} {f['path']}" for f in inv["files"] if not f["sections"]]
    stems = {Path(f["path"]).stem.lower() for f in inv["files"]}
    paths = {f["path"][:-3].lower() for f in inv["files"]}
    dangling = []
    for f in inv["files"]:
        lines = K.split_fm(K.read(src / f["path"]))[1].splitlines()
        mask = K.code_mask(lines)
        for s in f["sections"]:
            for i in range(s["start"], s["end"]):
                if mask[i]:
                    continue
                for m in K.WIKI_RE.finditer(lines[i]):
                    t = (m.group(1) or "").strip().lower()
                    if t and t not in paths and t.split("/")[-1] not in stems:
                        dangling.append(f"{s['ref']}: {m.group(0)}")
                for m in K.MDLINK_RE.finditer(lines[i]):
                    url = m.group(1).partition("#")[0]
                    if url and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url) \
                            and not (src / Path(f["path"]).parent / url).exists():
                        dangling.append(f"{s['ref']}: {m.group(0)}")
    out["dangling links"] = dangling
    return out


def render(inv, prob):
    nsec = sum(len(f["sections"]) for f in inv["files"])
    out = [f"# KB inventory: {inv['src']}", "",
           f"files: {len(inv['files'])} | sections: {nsec} | lines: {sum(f['lines'] for f in inv['files'])}",
           "Read a section: `python3 kb-tools/kb_inventory.py --show S1.2`", "", "## Problems"]
    for name, items in prob.items():
        out.append(f"- {K.OK if not items else K.WARN} {name}: {len(items)}")
        out += [f"  - {it}" for it in items]
    out += ["", "## Files"]
    for f in inv["files"]:
        out.append(f"{f['ref']} {f['path']} ({f['lines']} lines{'' if f['frontmatter'] else ', no frontmatter'})")
        for s in f["sections"]:
            head = ("#" * s["level"] + " " + s["title"]) if s["level"] else "(preamble)"
            out.append(f"  {s['ref']} {head} ({s['lines']}) {s['first']}")
    return "\n".join(out) + "\n"


PLAN_HEAD = """# KB move plan

Status: DRAFT

Burak: review the rows, edit what is wrong, then change the line above to `Status: APPROVED`.

Rules for rows:
- `ref`: `S3` is a whole file, `S3.2` one section, `S3.2*` a section with everything under it.
- `action`: `move`, `dup` (text is the same as another ref, put that ref in `dest`), `conflict`
  (move it and raise a question in agent-work/questions.md), or `skip` (a heading with no text
  under it; say why in `note`).
- `dest`: a path in the layout, for example `projects/<name>/features/<x>.md` or `shared/glossary.md`.
- `status`: stated, decided, superseded or draft.
- Every section must be covered exactly once. Text moves verbatim; nothing is rewritten.

| ref | action | dest | status | note |
|---|---|---|---|---|
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="?")
    ap.add_argument("--out", default=f"{K.WORK}/kb-fix")
    ap.add_argument("--max-lines", type=int, default=80)
    ap.add_argument("--show", nargs="+", metavar="REF")
    a = ap.parse_args()
    out = Path(a.out)

    if a.show:
        if not (out / "inventory.json").exists():
            K.die(f"{out}/inventory.json not found. Run kb_inventory.py first.")
        inv = json.loads(K.read(out / "inventory.json"))
        refs = {s["ref"]: (f, s) for f in inv["files"] for s in f["sections"]}
        for ref in a.show:
            if ref not in refs:
                print(f"{K.BAD} unknown ref: {ref}")
                continue
            f, s = refs[ref]
            lines = K.split_fm(K.read(Path(inv["src"]) / f["path"]))[1].splitlines()
            print(f"=== {ref} | {f['path']}")
            print("\n".join(lines[s["start"]: s["end"]]))
        return

    src = a.src or K.load_config(need=("kb_source_path",))["kb_source_path"]
    src = Path(src).expanduser()
    if not src.is_dir():
        K.die(f"KB folder not found: {src}")
    inv = scan(src, a.max_lines)
    prob = problems(inv, src)
    K.write(out / "inventory.json", json.dumps(inv, ensure_ascii=False, indent=0))
    K.write(out / "inventory.md", render(inv, prob))
    if not (out / "move-plan.md").exists():
        K.write(out / "move-plan.md", PLAN_HEAD)
    nsec = sum(len(f["sections"]) for f in inv["files"])
    print(f"KB inventory: {src} | files: {len(inv['files'])} | sections: {nsec}")
    if not inv["files"]:
        print(f"{K.WARN} no Markdown files found, nothing to fix")
    for name, items in prob.items():
        print(f"{K.OK if not items else K.WARN} {name}: {len(items)}")
    print(f"written: {out}/inventory.md, {out}/inventory.json, {out}/move-plan.md (empty plan, if new)")


if __name__ == "__main__":
    main()
