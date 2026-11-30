#!/usr/bin/env python3
"""Regenerates docs/artitrade/DEPENDENCY_MAP_GENERATED.md from the curated graph and a source scan (owner standing rule R20).

    python3 tools/artitrade/render_dependency_map.py            # rewrite the file
    python3 tools/artitrade/render_dependency_map.py --check    # exit 1 when the committed file is stale (CI / validator)

Three parts: (1) module graph of the curated nodes, (2) DATA coupling: every SQL table with its writers and readers and every module that walks a whole data folder (the layer the module graph never had:
the 0.8.4 / 0.8.8 incidents travelled through files and tables), (3) code files not owned by any node (must stay empty)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import impact_check as ic

OUT = ic.DOCS / "DEPENDENCY_MAP_GENERATED.md"


def build():
    g = ic.graph()
    own = ic.owners(g)
    rev = ic.reverse(g)
    scans = {ic.rel(p): ic.scan(p) for p in ic.code_files()}
    lines = ["# ARTITRADE dependency map (GENERATED - do not edit; run tools/artitrade/render_dependency_map.py)", "",
             "Source: `dependency_graph.json` (curated, %d nodes) + a static source scan of %d code files. Rule R20: before changing code run `tools/artitrade/impact_check.py`, review every consumer, record the verdicts in the"
             " version-issue entry (`impact_reviewed`)." % (len(g["nodes"]), len(scans)), "", "## 1. Module graph (curated)", "", "```mermaid", "flowchart LR"]
    for n in sorted(g["nodes"], key=lambda x: x["id"]):
        for d in sorted(n.get("depends_on", [])):
            lines.append("  %s --> %s" % (n["id"], d))
    lines += ["```", "", "| node | files | depends on | depended on by | issues |", "|---|---|---|---|---|"]
    for n in sorted(g["nodes"], key=lambda x: x["id"]):
        lines.append("| %s | %d | %s | %s | %s |" % (n["id"], len(n.get("files", [])), ", ".join(sorted(n.get("depends_on", []))) or "-", ", ".join(sorted(rev.get(n["id"], []))) or "-",
                                                     ", ".join("#%s" % i for i in n.get("issues", [])[-4:]) or "-"))
    tables = {}
    for path, (touched, written, walks, makes) in scans.items():
        for t in touched:
            tables.setdefault(t, {"w": set(), "r": set()})
            (tables[t]["w"] if t in written else tables[t]["r"]).add(path)
    lines += ["", "## 2. Data coupling (SQL tables used by at least two modules, at least one writer)", "", "| table | writers | readers |", "|---|---|---|"]
    for t in sorted(tables):
        w, r = tables[t]["w"], tables[t]["r"]
        if w and len(w | r) >= 2:
            lines.append("| %s | %s | %s |" % (t, ", ".join(sorted(Path(x).name for x in w)), ", ".join(sorted(Path(x).name for x in r)) or "-"))
    walkers = sorted(Path(p).name for p, (t, w, walks, m) in scans.items() if walks)
    lines += ["", "Modules that walk a whole data folder (they see every file another module creates, renames or deletes): " + ", ".join(walkers), "",
              "## 3. Code files without an owning node", ""]
    unowned = sorted(f for f in scans if f not in own)
    lines.append(", ".join(Path(f).name for f in unowned) if unowned else "none")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    text = build()
    if "--check" in sys.argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print("DEPENDENCY_MAP_GENERATED.md is stale: run python3 tools/artitrade/render_dependency_map.py and commit it")
            sys.exit(1)
        print("DEPENDENCY_MAP_GENERATED_OK")
    else:
        OUT.write_text(text, encoding="utf-8")
        print("written", OUT)
