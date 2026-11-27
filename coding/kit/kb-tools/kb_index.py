#!/usr/bin/env python3
"""Index a Markdown KB. Nodes from headings, edges from links, INDEX.md, problem report.

usage: python3 kb-tools/kb_index.py [KB_DIR] [--write-ids] [--max-lines N] [--quiet]

Without --write-ids nothing in the KB files is changed (only INDEX.md and .index.json).
With --write-ids, missing ids and frontmatter keys are written back once, so ids stay stable.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import json
import re
import urllib.parse
from pathlib import Path

import kblib as K


def assign_ids(kb):
    """Pass 1: write missing ids (frontmatter and heading comments) back into the files."""
    files, used, changed = K.md_files(kb), set(), 0
    parsed = {}
    for p in files:
        fm_t, body = K.split_fm(K.read(p))
        fm = K.parse_fm(fm_t)
        secs = K.parse_sections(body.splitlines())
        parsed[p] = (fm_t, body, fm)
        if fm.get("id"):
            used.add(str(fm["id"]))
        used.update(s.meta["id"] for s in secs[1:] if s.meta.get("id"))
    for p in files:
        fm_t, body, fm = parsed[p]
        rel = p.relative_to(kb).as_posix()
        typ = K.detect_type(rel)[0]
        upd = {}
        fid = str(fm.get("id") or "")
        if not fid:
            base = K.file_id(rel)
            fid, n = base, 2
            while fid in used:
                fid, n = f"{base}-{n}", n + 1
            used.add(fid)
            upd["id"] = fid
        if not fm.get("type"):
            upd["type"] = typ
        if not fm.get("status"):
            upd["status"] = K.DEFAULT_STATUS.get(typ, "stated")
        if not fm.get("updated"):
            upd["updated"] = K.today()
        lines = body.splitlines()
        secs = K.parse_sections(lines)
        title = K.title_section(secs) if K.blank(lines[: secs[0].end]) else None
        nums = [int(m.group(1)) for s in secs[1:]
                if (m := re.fullmatch(re.escape(fid) + r"\.(\d+)", s.meta.get("id", "")))]
        n, inserts = max(nums, default=0), []
        for s in secs[1:]:
            if s is title or s.meta.get("id"):
                continue
            n += 1
            while f"{fid}.{n}" in used:
                n += 1
            used.add(f"{fid}.{n}")
            inserts.append((s.start + 1, f"<!-- id: {fid}.{n} -->"))
        if not upd and not inserts:
            continue
        for at, line in reversed(inserts):
            lines.insert(at, line)
        new_body = "\n".join(lines) + ("\n" if body.endswith("\n") or not body else "")
        text = (("---\n" + fm_t + "---\n") if fm_t is not None else "") + new_body
        K.write(p, K.set_fm(text, upd) if upd else text)
        changed += 1
    return changed


def build(kb, max_lines=80):
    """Pass 2: read-only. Return (nodes, edges, problems)."""
    kb = Path(kb)
    nodes, edges, docs = [], [], []
    prob = {"duplicate ids": [], "missing ids": [], "dangling links": [], "bad typed links": [],
            "missing file summaries": [], "oversized sections": [], "bad status": []}
    for p in K.md_files(kb):
        rel = p.relative_to(kb).as_posix()
        fm_t, body = K.split_fm(K.read(p))
        fm = K.parse_fm(fm_t)
        off = len((fm_t or "").splitlines()) + 2 if fm_t is not None else 0
        lines = body.splitlines()
        secs = K.parse_sections(lines)
        title = K.title_section(secs) if K.blank(lines[: secs[0].end]) else None
        fid = str(fm.get("id") or "")
        if not fid:
            prob["missing ids"].append(rel)
            fid = "?" + K.file_id(rel)
        typ = str(fm.get("type") or K.detect_type(rel)[0])
        status = str(fm.get("status") or "")
        if status and status not in K.STATUSES:
            prob["bad status"].append(f"{rel}: {status}")
        summary = fm.get("summary") if isinstance(fm.get("summary"), str) else ""
        own = lines[: secs[0].end] + (lines[title.body_start: title.end] if title else [])
        if not summary:
            if typ != "edd":  # the EDD is verbatim and sealed, its first sentence is its summary
                prob["missing file summaries"].append(f"{fid} ({rel})")
            summary = "~" + K.first_sentence(own) if K.first_sentence(own) else ""
        fnode = {"id": fid, "type": typ, "status": status, "title": title.title if title else p.stem,
                 "summary": summary, "path": rel, "level": 0, "parent": "", "start": 0, "end": 0,
                 "lines": len(lines), "aliases": K.as_list(fm.get("aliases")), "file": True}
        nodes.append(fnode)
        for kind in ("depends_on", "supersedes"):
            for target in K.as_list(fm.get(kind)):
                edges.append({"src": fid, "type": kind, "dst": str(target), "raw": True})
        doc = {"rel": rel, "fid": fid, "secs": [], "lines": lines}
        stack = []
        for i, s in enumerate(secs):
            if i == 0 or s is title:
                nid = fid
            else:
                nid = s.meta.get("id") or ""
                if not nid:
                    prob["missing ids"].append(f"{rel}: {s.title}")
                    nid = f"{fid}.?{i}"
                while stack and stack[-1][0] >= s.level:
                    stack.pop()
                parent = stack[-1][1] if stack else fid
                stack.append((s.level, nid))
                body_lines = lines[s.body_start: s.end]
                n = s.end - s.start
                if n > max_lines:
                    prob["oversized sections"].append(f"{nid} ({rel}: {s.title}, {n} lines)")
                summ = s.meta.get("summary") or ""
                if not summ:
                    fs = K.first_sentence(body_lines)
                    summ = "~" + fs if fs else ""
                nodes.append({"id": nid, "type": typ, "status": status, "title": s.title, "summary": summ,
                              "path": rel, "level": s.level, "parent": parent, "start": off + s.start,
                              "end": off + s.end, "lines": n, "aliases": [], "file": False})
            doc["secs"].append((nid, s))
        docs.append(doc)

    # duplicates
    seen = {}
    for n in nodes:
        if n["id"] in seen and not n["id"].startswith("?"):
            prob["duplicate ids"].append(f"{n['id']}: {seen[n['id']]} and {n['path']}")
        seen.setdefault(n["id"], n["path"])

    # link resolution
    by_id = {n["id"]: n for n in nodes}
    by_path = {d["rel"][:-3].lower(): d for d in docs}
    by_stem, by_alias = {}, {}
    for d in docs:
        by_stem.setdefault(Path(d["rel"]).stem.lower(), d)
    for n in nodes:
        for a in n["aliases"]:
            by_alias.setdefault(str(a).lower(), n["id"])

    def heading_id(doc, heading):
        want = K.slug(urllib.parse.unquote(heading), 200)
        for nid, s in doc["secs"][1:]:
            if K.slug(s.title, 200) == want:
                return nid
        return None

    def find_doc(target, src_doc):
        t = target.strip().lower()
        if t.endswith(".md"):
            t = t[:-3]
        if t in by_path:
            return by_path[t]
        for path, d in by_path.items():
            if path.endswith("/" + t):
                return d
        return by_stem.get(t.split("/")[-1])

    for doc in docs:
        mask = K.code_mask(doc["lines"])
        base = Path(doc["rel"]).parent
        for nid, s in doc["secs"]:
            for i in range(s.start, s.end):
                if mask[i]:
                    continue
                line = doc["lines"][i]
                for m in K.WIKI_RE.finditer(line):
                    target, heading = (m.group(1) or "").strip(), (m.group(2) or "").strip()
                    dst = None
                    if not target:
                        dst = heading_id(doc, heading) if heading else doc["fid"]
                    elif target in by_id and not heading:
                        dst = target
                    else:
                        d = find_doc(target, doc)
                        if d:
                            dst = heading_id(d, heading) if heading else d["fid"]
                        elif target.lower() in by_alias and not heading:
                            dst = by_alias[target.lower()]
                    if dst:
                        edges.append({"src": nid, "type": "links_to", "dst": dst})
                    else:
                        prob["dangling links"].append(f"{nid} ({doc['rel']}): {m.group(0)}")
                for m in K.MDLINK_RE.finditer(line):
                    url = m.group(1)
                    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
                        continue
                    path, _, anchor = url.partition("#")
                    dst = None
                    if not path:
                        dst = heading_id(doc, anchor)
                    else:
                        parts = []
                        for part in (base / urllib.parse.unquote(path)).as_posix().split("/"):
                            if part == "..":
                                if parts:
                                    parts.pop()
                            elif part not in (".", ""):
                                parts.append(part)
                        target = "/".join(parts)
                        if target.lower().endswith(".md") and target[:-3].lower() in by_path:
                            d = by_path[target[:-3].lower()]
                            dst = heading_id(d, anchor) if anchor else d["fid"]
                        elif (kb / target).is_file():
                            continue
                    if dst:
                        edges.append({"src": nid, "type": "links_to", "dst": dst})
                    else:
                        prob["dangling links"].append(f"{nid} ({doc['rel']}): {m.group(0)}")
    for e in edges:
        if e.pop("raw", False) and e["dst"] not in by_id:
            prob["bad typed links"].append(f"{e['src']}: {e['type']} -> {e['dst']}")
    return nodes, edges, prob


def render_index(nodes, edges):
    out = ["# INDEX (generated by kb-tools/kb_index.py, do not edit)", "",
           "Read one node: `python3 kb-tools/kb_get.py <id>`. Search: `python3 kb-tools/kb_get.py --find <word>`.",
           "A summary that starts with `~` is the first sentence of the text, not a written summary.",
           f"nodes: {len(nodes)} | edges: {len(edges)}", ""]
    types = []
    for n in nodes:
        if n["type"] not in types:
            types.append(n["type"])
    for typ in types:
        out.append(f"## {typ}")
        for n in nodes:
            if n["type"] != typ:
                continue
            if n["file"]:
                out.append(f"- {n['id']} | {n['title']} | {n['summary']} | {n['path']}")
            else:
                out.append(f"{'  ' * max(1, n['level'] - 1)}- {n['id']} | {n['title']} | {n['summary']}")
        out.append("")
    return "\n".join(out)


def run(kb, write_ids=False, max_lines=80, quiet=False):
    kb = Path(kb)
    if not kb.is_dir():
        K.die(f"KB folder not found: {kb}")
    changed = assign_ids(kb) if write_ids else 0
    nodes, edges, prob = build(kb, max_lines)
    K.write(kb / "INDEX.md", render_index(nodes, edges) + "\n")
    K.write(kb / ".index.json", json.dumps({"nodes": nodes, "edges": edges}, ensure_ascii=False, indent=0))
    bad = len(prob["duplicate ids"]) + len(prob["missing ids"])
    if not quiet:
        print(f"KB index: {kb} | files: {sum(1 for n in nodes if n['file'])} | nodes: {len(nodes)} | "
              f"edges: {len(edges)}" + (f" | files given ids: {changed}" if write_ids else ""))
        for name, items in prob.items():
            hard = name in ("duplicate ids", "missing ids")
            mark = K.OK if not items else (K.BAD if hard else K.WARN)
            print(f"{mark} {name}: {len(items)}")
            for it in items[:15]:
                print(f"   - {it}")
            if len(items) > 15:
                print(f"   - ... {len(items) - 15} more")
        if prob["missing ids"] and not write_ids:
            print("   run again with --write-ids to assign them")
    return nodes, edges, prob, bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kb", nargs="?", default=K.KB)
    ap.add_argument("--write-ids", action="store_true")
    ap.add_argument("--max-lines", type=int, default=80)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    *_, bad = run(a.kb, a.write_ids, a.max_lines, a.quiet)
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
