#!/usr/bin/env python3
"""Copy the project's read-only KB snapshot into ./kb and split the EDD into kb/edd/.

usage: python3 kb-tools/kb_snapshot.py [--edd PATH] [--src PATH]

Takes <src>/projects/<project_name>/ plus <src>/shared/ (or the whole of <src> when it has no
projects/ folder). src defaults to kb_source_path. A previous kb/ is moved to
agent-work/kb-prev/, never deleted. The snapshot is then indexed and sealed (KB lock).
"""
import sys

sys.dont_write_bytecode = True

import argparse
import datetime
import shutil
from pathlib import Path

import kblib as K
import kb_index


def split_edd(text):
    """Split by the highest heading level that occurs at least twice.

    Returns (parts, first_number): parts is [(title, text)]. Text before the first split heading
    (the document title and intro) becomes part 00, so the sections are numbered from 01.
    """
    lines = text.splitlines(keepends=True)
    secs = K.parse_sections([l.rstrip("\n") for l in lines])
    level = next((lv for lv in range(1, 7) if sum(1 for s in secs[1:] if s.level == lv) >= 2), None)
    if level is None:
        return [("edd", text)], 1
    cuts = [s for s in secs[1:] if s.level == level]
    parts, first_number = [], 1
    head = "".join(lines[: cuts[0].start])
    if head.strip():
        title = next((s.title for s in secs[1:] if s.start < cuts[0].start), "intro")
        parts.append((title, head))
        first_number = 0
    else:
        cuts[0].start = 0
    for i, s in enumerate(cuts):
        end = cuts[i + 1].start if i + 1 < len(cuts) else len(lines)
        parts.append((s.title, "".join(lines[s.start: end])))
    return parts, first_number


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--edd")
    ap.add_argument("--src")
    a = ap.parse_args()
    cfg = K.load_config(need=("project_name",))
    src = Path(a.src or cfg.get("kb_source_path") or "").expanduser()
    if not (a.src or cfg.get("kb_source_path")) or not src.is_dir():
        K.die(f"central KB not found: '{src}'. Set kb_source_path in {K.CONFIG_NAME} or pass --src.")
    kb = Path(K.KB)
    if src.resolve() == kb.resolve() or kb.resolve() in src.resolve().parents:
        K.die("the central KB cannot be inside ./kb")
    edd_text = None
    if a.edd:
        if not Path(a.edd).is_file():
            K.die(f"EDD not found: {a.edd}")
        edd_text = K.read(a.edd)

    prev = None
    if kb.exists():
        prev = Path(K.WORK) / "kb-prev" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        prev.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(kb), str(prev))
    kb.mkdir()

    proj = src / "projects" / cfg["project_name"]
    ignore = shutil.ignore_patterns(*K.GENERATED, ".git", ".obsidian", ".DS_Store")
    if proj.is_dir():
        shutil.copytree(proj, kb, dirs_exist_ok=True, ignore=ignore)
        if (src / "shared").is_dir():
            shutil.copytree(src / "shared", kb / "shared", dirs_exist_ok=True, ignore=ignore)
        origin = f"{proj} + {src / 'shared'}"
    elif (src / "projects").is_dir():
        K.die(f"{src}/projects/ has no folder named '{cfg['project_name']}' (project_name in {K.CONFIG_NAME})")
    else:
        shutil.copytree(src, kb, dirs_exist_ok=True, ignore=ignore)
        origin = str(src)

    edd_note = "none given"
    if edd_text is not None:
        parts, first_number = split_edd(edd_text)
        same = "".join(t for _, t in parts) == edd_text
        if (kb / "edd").exists():
            shutil.rmtree(kb / "edd")  # only the fresh copy inside ./kb; the EDD given now wins
        for n, (title, text) in enumerate(parts, first_number):
            fm = {"id": f"edd-{n:02d}", "type": "edd", "status": "stated", "updated": K.today()}
            K.write(kb / "edd" / f"{n:02d}-{K.slug(title, 30)}.md", K.set_fm(text, fm))
        edd_note = f"{len(parts)} files, verbatim: {'yes' if same else 'NO'}"
        if not same:
            print(f"{K.BAD} EDD split is not byte for byte the same as the source")
    elif prev and (prev / "edd").is_dir() and not (kb / "edd").exists():
        shutil.copytree(prev / "edd", kb / "edd", ignore=ignore)
        edd_note = "kept from the previous snapshot"

    nodes, edges, prob, bad = kb_index.run(kb, write_ids=True, quiet=True)
    K.seal(kb)
    print(f"{K.OK} snapshot: {origin} -> {kb}/")
    print(f"{K.OK if 'NO' not in edd_note else K.BAD} EDD: {edd_note}")
    print(f"{K.OK if not bad else K.BAD} index: {len(nodes)} nodes, {len(edges)} edges, "
          f"duplicate ids: {len(prob['duplicate ids'])}")
    for name in ("dangling links", "bad typed links", "oversized sections", "missing file summaries"):
        print(f"{K.OK if not prob[name] else K.WARN} {name}: {len(prob[name])}")
    print(f"{K.OK} sealed: {kb}/.manifest.json (KB lock)")
    if prev:
        print(f"{K.WARN} previous snapshot kept at {prev}")
    raise SystemExit(1 if bad or "NO" in edd_note else 0)


if __name__ == "__main__":
    main()
