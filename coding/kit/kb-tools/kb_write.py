#!/usr/bin/env python3
"""The librarian's only way to write into a KB. It adds metadata, never touches the text.

usage (add --kb DIR; default is agent-work/kb-fix/out, the fixed KB of the fix pass):
  python3 kb-tools/kb_write.py summary ID "one line"
  python3 kb-tools/kb_write.py summaries FILE.tsv          lines of: ID<TAB>one line
  python3 kb-tools/kb_write.py alias ID "other name"
  python3 kb-tools/kb_write.py link ID depends_on|supersedes TARGET_ID

A sealed project snapshot (./kb) is read-only: new facts go to agent-work/kb-proposals.md.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
from pathlib import Path

import kblib as K
import kb_index

MAX_SUMMARY = 140


def clean(text):
    text = re.sub(r"\s+", " ", text).strip().replace("-->", "->")
    if not text:
        K.die("the summary is empty")
    if len(text) > MAX_SUMMARY:
        K.die(f"summary is {len(text)} characters, the limit is {MAX_SUMMARY}: {text[:50]}...")
    return text


def set_summary(kb, nodes, nid, text):
    n = nodes.get(nid)
    if not n:
        return f"unknown id: {nid}"
    p = kb / n["path"]
    raw = K.read(p)
    if n["file"]:
        K.write(p, K.set_fm(raw, {"summary": clean(text)}))
        return None
    fm_t, body = K.split_fm(raw)
    lines = body.splitlines()
    for s in K.parse_sections(lines)[1:]:
        if s.meta.get("id") == nid:
            new = f"<!-- summary: {clean(text)} -->"
            old = [j for j in range(s.start + 1, s.body_start) if lines[j].strip().startswith("<!-- summary")]
            if old:
                lines[old[0]] = new
            else:
                lines.insert(s.body_start, new)
            K.write(p, (("---\n" + fm_t + "---\n") if fm_t is not None else "") + "\n".join(lines) + "\n")
            return None
    return f"id comment for {nid} not found in {n['path']}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kb", default=f"{K.WORK}/kb-fix/out")
    ap.add_argument("cmd", choices=("summary", "summaries", "alias", "link"))
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    kb = Path(a.kb)
    if (kb / ".manifest.json").exists():
        K.die(f"{kb} is a sealed read-only snapshot. Write new facts to {K.WORK}/kb-proposals.md instead.")
    if not (kb / ".index.json").exists():
        K.die(f"{kb}/.index.json not found. Run: python3 kb-tools/kb_index.py {kb} --write-ids")
    nodes = {n["id"]: n for n in json.loads(K.read(kb / ".index.json"))["nodes"]}
    need = {"summary": 2, "summaries": 1, "alias": 2, "link": 3}[a.cmd]
    if len(a.args) != need:
        K.die(f"'{a.cmd}' takes {need} argument(s). See --help.")
    errors, done = [], 0

    if a.cmd in ("summary", "summaries"):
        pairs = [(a.args[0], a.args[1])] if a.cmd == "summary" else []
        if a.cmd == "summaries":
            if not Path(a.args[0]).is_file():
                K.die(f"file not found: {a.args[0]}")
            for line in K.read(a.args[0]).splitlines():
                if line.strip():
                    nid, _, text = line.partition("\t")
                    pairs.append((nid.strip(), text))
        for nid, text in pairs:
            err = set_summary(kb, nodes, nid, text)
            errors += [err] if err else []
            done += 0 if err else 1
    else:
        n = nodes.get(a.args[0])
        if not n:
            K.die(f"unknown id: {a.args[0]}")
        file_node = n if n["file"] else next(x for x in nodes.values() if x["file"] and x["path"] == n["path"])
        p = kb / file_node["path"]
        fm = K.parse_fm(K.split_fm(K.read(p))[0])
        if a.cmd == "alias":
            key, value = "aliases", a.args[1].strip()
        else:
            key, value = a.args[1], a.args[2]
            if key not in ("depends_on", "supersedes"):
                K.die("link type must be depends_on or supersedes")
            if value not in nodes:
                K.die(f"unknown target id: {value}")
        have = [str(x) for x in K.as_list(fm.get(key))]
        if value not in have:
            K.write(p, K.set_fm(K.read(p), {key: have + [value]}))
        done = 1

    *_, bad = kb_index.run(kb, quiet=True)
    print(f"{K.OK if not errors else K.WARN} {a.cmd}: {done} written, {len(errors)} failed; index rebuilt")
    for e in errors:
        print(f"   - {e}")
    raise SystemExit(1 if errors or bad else 0)


if __name__ == "__main__":
    main()
