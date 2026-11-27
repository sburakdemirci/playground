#!/usr/bin/env python3
"""Spend report: where the tokens went, per agent and per model.

usage: python3 kb-tools/spend.py report [--claude-dir DIR] [--all]

Two sources, both read only:
  1. Claude Code's session transcripts for this project (exact token counts per request).
     Covers the sessions touched since the run started; --all covers every session of the project.
  2. agent-work/state.json: the subagent_tokens number the orchestrator logged per spawn.
If the transcripts cannot be read, source 2 alone is shown.
The report is also written to agent-work/spend-report.md.
"""
import sys

sys.dont_write_bytecode = True

import argparse
import datetime
import json
import os
import re
from pathlib import Path

import kblib as K

FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def read_transcript(path):
    """Sum usage per model. A streamed reply is logged in several lines with one message id: count it once."""
    seen, per_model = {}, {}
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"usage"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                m = d.get("message") if isinstance(d.get("message"), dict) else None
                if d.get("type") != "assistant" or not m or not isinstance(m.get("usage"), dict):
                    continue
                seen[m.get("id") or d.get("uuid")] = (m.get("model") or "?", m["usage"])
    except OSError:
        return {}
    for model, usage in seen.values():
        row = per_model.setdefault(model, dict.fromkeys(FIELDS, 0) | {"requests": 0})
        row["requests"] += 1
        for f in FIELDS:
            row[f] += int(usage.get(f) or 0)
    return per_model


def collect(claude_dir, cwd, since):
    proj = Path(claude_dir) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
    if not proj.is_dir():
        return None, proj
    rows = {}

    def add(agent, per_model):
        for model, r in per_model.items():
            row = rows.setdefault((agent, model), dict.fromkeys(FIELDS, 0) | {"requests": 0})
            for k, v in r.items():
                row[k] += v

    for session in sorted(proj.glob("*.jsonl")):
        if since and session.stat().st_mtime < since:
            continue
        add("main session (orchestrator, planner)", read_transcript(session))
        for sub in sorted((proj / session.stem / "subagents").glob("agent-*.jsonl")):
            meta = sub.with_name(sub.name.replace(".jsonl", ".meta.json"))
            agent = "subagent (unknown type)"
            if meta.exists():
                try:
                    agent = json.loads(K.read(meta)).get("agentType") or agent
                except Exception:
                    pass
            add(agent, read_transcript(sub))
    return rows, proj


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("report",))
    ap.add_argument("--claude-dir", default=os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude"))
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    state_path = Path(K.WORK) / "state.json"
    st = json.loads(K.read(state_path)) if state_path.exists() else None
    since = None
    if st and not a.all:
        since = datetime.datetime.fromisoformat(st["created"]).timestamp()
    out = [f"# Spend report ({datetime.datetime.now().isoformat(timespec='minutes')})", ""]

    rows, proj = collect(a.claude_dir, Path.cwd().resolve(), since)
    if rows:
        total = sum(sum(r[f] for f in FIELDS) for r in rows.values()) or 1
        out += ["## From the session transcripts (exact)", "",
                "| agent | model | requests | input | cache write | cache read | output | share of all tokens |",
                "|---|---|---|---|---|---|---|---|"]
        for (agent, model), r in sorted(rows.items(), key=lambda kv: -sum(kv[1][f] for f in FIELDS)):
            n = sum(r[f] for f in FIELDS)
            out.append(f"| {agent} | {model} | {r['requests']} | {r['input_tokens']} | "
                       f"{r['cache_creation_input_tokens']} | {r['cache_read_input_tokens']} | "
                       f"{r['output_tokens']} | {100 * n / total:.0f}% |")
        out += [f"| **total** | | {sum(r['requests'] for r in rows.values())} | "
                + " | ".join(str(sum(r[f] for r in rows.values())) for f in FIELDS) + " | 100% |", "",
                "Cache reads are billed far below fresh input, and output above it. "
                "The share column counts raw tokens, not money.", ""]
    else:
        why = f"no transcripts found in {proj}" if rows is None else "no usage found in the transcripts since the run started"
        out += [f"{K.WARN} {why}. Only the orchestrator's own log is shown.", ""]

    if st and st["spawns"]:
        per = {}
        for s in st["spawns"]:
            row = per.setdefault((s["task"], s["agent"]), [0, 0])
            row[0] += 1
            row[1] += s["tokens"]
        total = sum(v[1] for v in per.values()) or 1
        out += ["## From the run log (subagent_tokens per spawn)", "",
                "| subtask | agent | spawns | tokens | share |", "|---|---|---|---|---|"]
        for (task, agent), (n, tok) in per.items():
            out.append(f"| {task} | {agent} | {n} | {tok} | {100 * tok / total:.0f}% |")
        by_agent = {}
        for (task, agent), (n, tok) in per.items():
            by_agent[agent] = by_agent.get(agent, 0) + tok
        out += [f"| **total** | | {sum(v[0] for v in per.values())} | {sum(v[1] for v in per.values())} | 100% |", "",
                "Per agent: " + ", ".join(f"{k} {v}" for k, v in sorted(by_agent.items(), key=lambda kv: -kv[1])), ""]
    elif not rows:
        out.append(f"{K.WARN} nothing to report yet: no transcripts and no spawns logged.")
    text = "\n".join(out) + "\n"
    if Path(K.WORK).is_dir():
        K.write(Path(K.WORK) / "spend-report.md", text)
    print(text)


if __name__ == "__main__":
    main()
