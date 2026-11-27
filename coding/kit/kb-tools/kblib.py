"""agent-kit shared helpers. Python standard library only. Costs zero tokens."""
import sys

sys.dont_write_bytecode = True

import datetime
import hashlib
import json
import re
import subprocess
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

CONFIG_NAME = "agent-kit.config.json"
WORK = "agent-work"
KB = "kb"
OK, WARN, BAD = "✅", "⚠️", "❌"

# folder -> (node type, id prefix). Layout: design section 4.
TYPE_BY_DIR = {
    "features": ("feature", "feat"),
    "architecture": ("component", "arch"),
    "decisions": ("decision", "dec"),
    "howto": ("howto", "how"),
    "log": ("log", "log"),
    "edd": ("edd", "edd"),
}
TYPE_BY_FILE = {"overview.md": ("overview", "ovw"), "glossary.md": ("glossary", "glo")}
STATUSES = ("stated", "decided", "superseded", "draft")
DEFAULT_STATUS = {"log": "draft", "decision": "decided"}
GENERATED = ("INDEX.md", ".index.json", ".manifest.json")

HEAD_RE = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$")
META_RE = re.compile(r"^<!--\s*(id|summary)\s*:\s*(.*?)\s*-->$")
WIKI_RE = re.compile(r"(?<!!)\[\[([^\]|#]*)(?:#([^\]|]*))?(?:\|[^\]]*)?\]\]")
MDLINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")


def die(msg, code=2):
    print(f"{BAD} {msg}")
    raise SystemExit(code)


def today():
    return datetime.date.today().isoformat()


def slug(text, limit=40):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:limit].strip("-") or "x"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(path):
    return Path(path).read_text(encoding="utf-8")


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# ---------- config ----------

CONFIG_KEYS = ("project_name", "test_command", "lint_command", "test_paths", "source_paths", "kb_source_path")


def load_config(root=".", need=()):
    path = Path(root) / CONFIG_NAME
    if not path.exists():
        die(f"{CONFIG_NAME} not found in {Path(root).resolve()}. Run the tools from the project root, after install.")
    try:
        cfg = json.loads(read(path))
    except json.JSONDecodeError as e:
        die(f"{CONFIG_NAME} is not valid JSON: {e}")
    missing = [k for k in need if not cfg.get(k)]
    if missing:
        die(f"{CONFIG_NAME} is missing: {', '.join(missing)}")
    return cfg


# ---------- frontmatter (small YAML subset: scalars, [inline lists], block lists) ----------


def split_fm(text):
    """Return (frontmatter text or None, body)."""
    if text.startswith("---"):
        m = re.match(r"---[ \t]*\n(.*?\n)?---[ \t]*(\n|\Z)", text, re.S)
        if m:
            return (m.group(1) or ""), text[m.end():]
    return None, text


def _unq(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        if v[0] == '"':
            try:
                return json.loads(v)
            except Exception:
                pass
        return v[1:-1]
    return v


def parse_fm(fm):
    out, key = {}, None
    for line in (fm or "").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):[ \t]*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val == "":
                out[key] = []
            elif val.startswith("[") and val.endswith("]"):
                out[key] = [_unq(x) for x in val[1:-1].split(",") if x.strip()]
            else:
                out[key] = _unq(val)
        elif key and isinstance(out.get(key), list) and re.match(r"^\s*-\s+\S", line):
            out[key].append(_unq(re.sub(r"^\s*-\s+", "", line)))
    return out


def as_list(v):
    if v is None or v == "" or v == []:
        return []
    return v if isinstance(v, list) else [v]


def _fmt(v):
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(str(x) for x in v) + "]"
    v = str(v)
    return v if re.fullmatch(r"[\w./-]+( [\w./-]+)*", v) else json.dumps(v, ensure_ascii=False)


def set_fm(text, updates):
    """Set frontmatter keys by line edits. Every other line stays as it is."""
    fm, body = split_fm(text)
    lines = (fm or "").splitlines()
    for k, v in updates.items():
        new = f"{k}: {_fmt(v)}"
        idx = next((i for i, l in enumerate(lines) if re.match(rf"^{re.escape(k)}:", l)), None)
        if idx is None:
            lines.append(new)
            continue
        j = idx + 1
        if lines[idx].split(":", 1)[1].strip() == "":
            while j < len(lines) and re.match(r"^\s*-\s+\S", lines[j]):
                j += 1
        lines[idx:j] = [new]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


# ---------- sections ----------


class Sec:
    __slots__ = ("level", "title", "start", "end", "meta", "body_start")

    def __init__(self, level, title, start):
        self.level, self.title, self.start = level, title, start
        self.end, self.meta, self.body_start = start, {}, start


def blank(lines):
    return not any(l.strip() for l in lines)


def parse_sections(lines):
    """Split lines into leaf sections. secs[0] is the preamble (level 0).

    A section runs from its heading line to the line before the next heading.
    Headings inside code fences are ignored.
    """
    secs, fence = [Sec(0, "", 0)], None
    for i, line in enumerate(lines):
        s = line.lstrip()
        if fence:
            if s.startswith(fence):
                fence = None
            continue
        m = re.match(r"^(```|~~~)", s)
        if m:
            fence = m.group(1)
            continue
        h = HEAD_RE.match(line)
        if h:
            secs[-1].end = i
            secs.append(Sec(len(h.group(1)), h.group(2), i))
    secs[-1].end = len(lines)
    for s in secs[1:]:
        j = s.start + 1
        while j < s.end:
            m = META_RE.match(lines[j].strip())
            if not m:
                break
            s.meta[m.group(1)] = m.group(2)
            j += 1
        s.body_start = j
    return secs


def subtree_end(secs, i):
    for j in range(i + 1, len(secs)):
        if secs[j].level <= secs[i].level:
            return secs[j].start
    return secs[-1].end


def title_section(secs):
    """A file that opens with one top heading: that heading is the file's title, not a node of its own.

    It must be the first content of the file, and no other heading may be at its level or above.
    """
    if len(secs) < 2:
        return None
    first = secs[1]
    if any(s.level <= first.level for s in secs[2:]):
        return None
    return first


def code_mask(lines):
    """True for lines inside a code fence (including the fence lines)."""
    mask, fence = [], None
    for line in lines:
        s = line.lstrip()
        if fence:
            mask.append(True)
            if s.startswith(fence):
                fence = None
            continue
        m = re.match(r"^(```|~~~)", s)
        if m:
            fence = m.group(1)
            mask.append(True)
        else:
            mask.append(False)
    return mask


def first_sentence(lines, limit=100):
    """A verbatim excerpt: the first prose sentence of a section. No AI involved."""
    mask = code_mask(lines)
    words = []
    for line, in_code in zip(lines, mask):
        s = line.strip()
        if in_code or not s or s.startswith(("#", "<!--", "|", "---", "===")):
            if words:
                break
            continue
        s = re.sub(r"^([-*+]|\d+[.)])\s+(\[[ xX]\]\s+)?", "", s)
        s = re.sub(r"^>\s*", "", s)
        words.append(s)
        if re.search(r"[.!?]($|\s)", s):
            break
    text = re.sub(r"\[\[([^\]|]*\|)?([^\]]*)\]\]", r"\2", " ".join(words))
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*`]", "", text).replace("|", "/")
    m = re.search(r"[.!?](\s|$)", text)
    if m:
        text = text[: m.end()].strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# ---------- types and ids ----------


def detect_type(rel):
    parts = Path(rel).parts
    shared = "shared" in parts[:-1]
    for part in parts[:-1]:
        if part in TYPE_BY_DIR:
            return (*TYPE_BY_DIR[part], shared)
    if parts[-1] in TYPE_BY_FILE:
        return (*TYPE_BY_FILE[parts[-1]], shared)
    return ("shared", "shr", True) if shared else ("note", "note", False)


def file_id(rel):
    typ, prefix, shared = detect_type(rel)
    stem = slug(Path(rel).stem)
    base = stem if typ in ("overview", "glossary") else f"{prefix}-{stem}"
    return "shr-" + base if shared and prefix != "shr" else base


def md_files(kb):
    kb = Path(kb)
    return sorted(
        p for p in kb.rglob("*.md")
        if p.name != "INDEX.md" and not any(x.startswith(".") for x in p.relative_to(kb).parts)
    )


# ---------- globs ----------


def glob_re(pat):
    pat = pat.strip()
    while pat.startswith("./"):
        pat = pat[2:]
    if pat.endswith("/"):
        pat += "**"
    out, i = "", 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pat.startswith("**", i):
            out += ".*"
            i += 2
        elif pat[i] == "*":
            out += "[^/]*"
            i += 1
        elif pat[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(pat[i])
            i += 1
    return re.compile("^" + out + "(?:/.*)?$")


def matches(path, patterns):
    return any(glob_re(p).match(path) for p in patterns if p and p.strip())


# ---------- git ----------


def git_try(*args, cwd="."):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def git(*args, cwd="."):
    r = git_try(*args, cwd=cwd)
    if r.returncode:
        die(f"git {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


# ---------- KB lock (manifest of file hashes) ----------


def _kb_hashes(kb):
    kb = Path(kb)
    out = {}
    for p in sorted(kb.rglob("*")):
        rel = p.relative_to(kb).as_posix()
        if p.is_file() and p.name not in GENERATED:
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def seal(kb):
    write(Path(kb) / ".manifest.json", json.dumps({"sealed": today(), "files": _kb_hashes(kb)}, indent=1))


def verify_seal(kb):
    """Return a list of differences between kb/ and its manifest. Empty means untouched."""
    mf = Path(kb) / ".manifest.json"
    if not Path(kb).is_dir():
        return [f"{kb}/ does not exist"]
    if not mf.exists():
        return [f"{kb}/.manifest.json is missing (run kb_snapshot.py)"]
    want, have = json.loads(read(mf))["files"], _kb_hashes(kb)
    diffs = [f"changed: {f}" for f in want if f in have and have[f] != want[f]]
    diffs += [f"removed: {f}" for f in want if f not in have]
    diffs += [f"added: {f}" for f in have if f not in want]
    return diffs
