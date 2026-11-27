#!/usr/bin/env python3
"""Read KB nodes by id, verbatim. Use this instead of opening whole KB files.

usage:
  python3 kb-tools/kb_get.py ID [ID ...]        text of each node (a file node lists its children)
  python3 kb-tools/kb_get.py --tree ID          the node with everything under it
  python3 kb-tools/kb_get.py --links ID         the node's links, in and out
  python3 kb-tools/kb_get.py --find WORD ...    index lines that contain every word
  add --kb DIR to read a KB other than ./kb
"""
import sys

sys.dont_write_bytecode = True

import argparse
import json
from pathlib import Path

import kblib as K


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--kb", default=K.KB)
    ap.add_argument("--tree", action="store_true")
    ap.add_argument("--links", action="store_true")
    ap.add_argument("--find", nargs="+", metavar="WORD")
    a = ap.parse_args()
    kb = Path(a.kb)
    if not (kb / ".index.json").exists():
        K.die(f"{kb}/.index.json not found. Run: python3 kb-tools/kb_index.py {kb}")
    idx = json.loads(K.read(kb / ".index.json"))
    nodes, edges = idx["nodes"], idx["edges"]
    by_id = {n["id"]: n for n in nodes}

    if a.find:
        words = [w.lower() for w in a.find]
        hits = [n for n in nodes
                if all(w in f"{n['id']} {n['title']} {n['summary']} {' '.join(map(str, n['aliases']))}".lower()
                       for w in words)]
        for n in hits[:40]:
            print(f"{n['id']} | {n['title']} | {n['summary']} | {n['path']}")
        print(f"{len(hits)} match(es)" + (", first 40 shown" if len(hits) > 40 else ""))
        return
    if not a.ids:
        ap.error("give at least one node id, or --find WORD")

    rc = 0
    for nid in a.ids:
        n = by_id.get(nid)
        if not n:
            print(f"{K.BAD} unknown id: {nid}. Try: python3 kb-tools/kb_get.py --find <word>")
            rc = 1
            continue
        print(f"=== {n['id']} | {n['title']} | {n['path']} | status: {n['status'] or '-'}")
        if a.links:
            for e in edges:
                if e["src"] == nid:
                    print(f"  -> {e['type']} {e['dst']}")
                elif e["dst"] == nid:
                    print(f"  <- {e['type']} {e['src']}")
            continue
        text = K.read(kb / n["path"])
        fm_t, body = K.split_fm(text)
        all_lines = text.splitlines()
        kids = [c for c in nodes if c["parent"] == nid]
        if n["file"]:
            if a.tree:
                out = body.splitlines()
            else:
                lines = body.splitlines()
                secs = K.parse_sections(lines)
                t = K.title_section(secs) if K.blank(lines[: secs[0].end]) else None
                out = lines[: secs[0].end] + (lines[t.start: t.end] if t else [])
        else:
            end = n["end"]
            if a.tree:
                same = [c for c in nodes if c["path"] == n["path"] and not c["file"] and c["start"] > n["start"]
                        and c["level"] <= n["level"]]
                end = same[0]["start"] if same else len(all_lines)
            out = all_lines[n["start"]: end]
            if not out or n["title"] not in out[0]:
                print(f"{K.WARN} index is stale for {nid}. Run: python3 kb-tools/kb_index.py {kb}")
                rc = 1
                continue
        out = [l for l in out if not K.META_RE.match(l.strip())]
        while out and not out[-1].strip():
            out.pop()
        print("\n".join(out))
        if kids and not a.tree:
            print("--- children (read with kb_get.py <id>):")
            for c in kids:
                print(f"  {c['id']} | {c['title']} | {c['lines']} lines")
    raise SystemExit(rc)


if __name__ == "__main__":
    main()
