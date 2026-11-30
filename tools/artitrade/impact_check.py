#!/usr/bin/env python3
"""Impact check (owner standing rule R20, 2026-11-30): run this BEFORE and AFTER changing anything, then review every consumer it prints.

    python3 tools/artitrade/impact_check.py --files ARTITRADE_ANDROID/app/src/main/python/coin_ledger_repair_v0840.py
    python3 tools/artitrade/impact_check.py --node COIN_MA
    python3 tools/artitrade/impact_check.py --entry STOCK-MA-SCREEN-0870-01     # what that version-issue entry still has to review
    python3 tools/artitrade/impact_check.py --since HEAD~3                      # every changed source file of the last commits

Why it exists: the curated graph (dependency_graph.json) records MODULE -> MODULE edges only. The incidents of 0.8.4 / 0.8.8 travelled through DATA instead: a ledger repair created a *.sqlite3 file inside the
folder that the anti-rollback guard walks (all trading stopped) and that the exporter walks (the research export aborted). Nobody asked "who else reads what I write?". This tool answers it by scanning the
source (no execution) for
  1. curated dependents (direct + transitive) of the nodes that own the changed files,
  2. every other module that touches the same SQL tables (writers / readers),
  3. every module that walks a whole data folder (rglob / os.walk / glob) - they see each file a change creates, renames or deletes,
  4. modules that import a changed module (generated import edges).
The validator (validate_dependency_contracts.py) requires every version-issue entry with fix_version >= 0.8.9 to carry `impact_reviewed` with a verdict for each consumer group listed here.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "artitrade"
SRC = ROOT / "ARTITRADE_ANDROID" / "app" / "src" / "main"
TABLE_SQL = re.compile(r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE|DELETE\s+FROM|FROM|JOIN|REPLACE\s+INTO)\s+[\"`]?([A-Za-z_][A-Za-z0-9_]*)", re.I)
WRITE_SQL = re.compile(r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE|DELETE\s+FROM|REPLACE\s+INTO)\s+[\"`]?([A-Za-z_][A-Za-z0-9_]*)", re.I)
CREATES_FILES = re.compile(r"\.unlink\(|\.rename\(|shutil\.|os\.(?:remove|rename|replace)\(|\.mkdir\(|\.write_text\(|\.write_bytes\(|\.backup\(|\.delete\(\)|renameTo\(|createNewFile|FileOutputStream|Files\.(?:move|copy|delete)")
TREE_WALK = re.compile(r"\.rglob\(|os\.walk\(|\.glob\(|Files\.walk|listFiles\(")
IGNORED_TABLES = {"select", "set", "values", "where", "the", "a", "an", "table", "if", "not", "exists", "sqlite_master", "pragma", "dual", "main", "sqlite_sequence", "temp"}
CODE_SUFFIX = (".py", ".java")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def graph():
    return load(DOCS / "dependency_graph.json")


def code_files():
    out = []
    for folder in (SRC / "python", SRC / "java"):
        out += [p for p in folder.rglob("*") if p.suffix in CODE_SUFFIX and "__pycache__" not in p.parts]
    return out


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def scan(path):
    """(tables read or written, tables written, walks_a_folder, creates_or_removes_files) of one source file."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set(), set(), False, False
    touched = {m.group(1).lower() for m in TABLE_SQL.finditer(text)} - IGNORED_TABLES
    written = {m.group(1).lower() for m in WRITE_SQL.finditer(text)} - IGNORED_TABLES
    touched = {t for t in touched if len(t) > 3}
    written = {t for t in written if len(t) > 3}
    return touched, written, bool(TREE_WALK.search(text)), bool(CREATES_FILES.search(text))


def owners(g):
    out = {}
    for n in g["nodes"]:
        for f in n.get("files", []):
            out.setdefault(f, []).append(n["id"])
    return out


def reverse(g):
    rev = {}
    for n in g["nodes"]:
        for d in n.get("depends_on", []):
            rev.setdefault(d, set()).add(n["id"])
    return rev


def transitive(rev, start):
    seen, todo = set(), list(start)
    while todo:
        cur = todo.pop()
        for nxt in rev.get(cur, ()):
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return seen


def group_of(file, own):
    nodes = own.get(file)
    return sorted(nodes)[0] if nodes else "UNOWNED:" + Path(file).name


def impact(files, g=None, nodes=None):
    """`nodes` (an entry's own node list) overrides the file ownership: several nodes list the same big files, which would make every review huge."""
    g = g or graph()
    own, rev = owners(g), reverse(g)
    changed = [rel(ROOT / f) if not str(f).startswith("ARTITRADE_ANDROID") else str(f) for f in files]
    nodes = sorted(set(nodes)) if nodes is not None else sorted({n for f in changed for n in own.get(f, [])})
    result = {"files": changed, "nodes": nodes, "unowned_changed": [f for f in changed if f not in own and f.endswith(CODE_SUFFIX)],
              "curated_direct": sorted(set().union(*[rev.get(n, set()) for n in nodes])) if nodes else [],
              "curated_transitive": sorted(transitive(rev, nodes) - set().union(*[rev.get(n, set()) for n in nodes]) if nodes else []),
              "tables_written": {}, "table_consumers": {}, "tree_walkers": [], "importers": []}
    scans = {rel(p): scan(p) for p in code_files()}
    creates = False
    for f in changed:
        touched, written, walks, makes = scans.get(f, (set(), set(), False, False))
        creates = creates or makes
        for t in written:
            result["tables_written"].setdefault(t, []).append(f)
    for table in result["tables_written"]:
        users = sorted(p for p, (touched, written, walks, makes) in scans.items() if table in touched and p not in changed)
        result["table_consumers"][table] = users
    result["creates_or_removes_files"] = creates
    if creates:
        result["tree_walkers"] = sorted(p for p, (t, w, walks, makes) in scans.items() if walks and p not in changed)
    names = {Path(f).stem for f in changed if f.endswith(".py")}
    if names:
        for p in code_files():
            if p.suffix != ".py" or rel(p) in changed:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            if any(re.search(r"^\s*(?:import|from)\s+" + re.escape(n) + r"\b|\bimport\s+" + re.escape(n) + r"\b", text, re.M) for n in names):
                result["importers"].append(rel(p))
        result["importers"].sort()
    result["groups"] = sorted(set(result["curated_direct"]) | {group_of(p, own) for t in result["table_consumers"].values() for p in t}
                              | {group_of(p, own) for p in result["tree_walkers"]} | {group_of(p, own) for p in result["importers"]})
    return result


def diff_touch(since):
    """Scans only the ADDED lines of the source files changed since `since`: (files, tables written, creates_or_removes_files). Use it to fill `data_touch` / `creates_files` of an entry."""
    names = subprocess.run(["git", "diff", "--name-only", since], cwd=ROOT, stdout=subprocess.PIPE, text=True).stdout.split()
    files = [f for f in names if f.endswith(CODE_SUFFIX) and "/main/" in f]
    tables, creates = set(), False
    for f in files:
        added = "\n".join(l[1:] for l in subprocess.run(["git", "diff", "-U0", since, "--", f], cwd=ROOT, stdout=subprocess.PIPE, text=True).stdout.splitlines()
                          if l.startswith("+") and not l.startswith("+++"))
        tables |= {m.group(1).lower() for m in WRITE_SQL.finditer(added)} - IGNORED_TABLES
        creates = creates or bool(CREATES_FILES.search(added))
    return files, sorted(t for t in tables if len(t) > 3), creates


def entry_files(entry, g=None):
    """The changed source files of an entry: its own `files` list (required from 0.8.9 on)."""
    return [f for f in entry.get("files", []) if f.endswith(CODE_SUFFIX)]


def required_review(entry, g=None):
    """Consumer groups an entry has to give a verdict for: the curated direct dependents of its nodes + the node groups of the table consumers, tree walkers and importers of its node files."""
    g = g or graph()
    own = owners(g)
    rev = reverse(g)
    scans = {rel(p): scan(p) for p in code_files()}
    need = set()
    for n in entry.get("nodes", []):
        need |= rev.get(n, set())
    for table in entry.get("data_touch", []):                      # tables the change writes (declared by the author, `--since` prints a suggestion)
        for path, (touched, written, walks, makes) in scans.items():
            if table.lower() in touched and path not in entry_files(entry):
                need.add(group_of(path, own))
    if entry.get("creates_files"):                                  # creates / renames / deletes files: every whole-folder walker sees it
        for path, (touched, written, walks, makes) in scans.items():
            if walks and path not in entry_files(entry):
                need.add(group_of(path, own))
    return need - set(entry.get("nodes", []))


def print_report(res):
    print("CHANGED: %d file(s); owning nodes: %s; creates / renames / deletes files: %s" % (len(res["files"]), ", ".join(res["nodes"]) or "NONE", res.get("creates_or_removes_files")))
    if res["unowned_changed"]:
        print("!! NOT IN THE GRAPH (add them to a node): " + ", ".join(Path(f).name for f in res["unowned_changed"]))
    print("CURATED DEPENDENTS (direct): " + (", ".join(res["curated_direct"]) or "-"))
    if res["curated_transitive"]:
        print("CURATED DEPENDENTS (indirect): " + ", ".join(res["curated_transitive"]))
    for table, writers in sorted(res["tables_written"].items()):
        users = res["table_consumers"].get(table, [])
        print("TABLE %s written by %s; also used by %d module(s): %s" % (table, ", ".join(Path(w).name for w in writers), len(users), ", ".join(Path(u).name for u in users[:12]) + (" ..." if len(users) > 12 else "")))
    if res["tree_walkers"]:
        print("MODULES THAT WALK A WHOLE FOLDER (see every file a change creates / renames / deletes): " + ", ".join(Path(p).name for p in res["tree_walkers"]))
    if res["importers"]:
        print("IMPORTED BY: " + ", ".join(Path(p).name for p in res["importers"]))
    print("REVIEW GROUPS (give each one a verdict in impact_reviewed): " + ", ".join(res["groups"]))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="*")
    ap.add_argument("--node")
    ap.add_argument("--entry")
    ap.add_argument("--since")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    g = graph()
    if a.entry:
        entries = load(DOCS / "version_issues.json")["entries"]
        entry = next((e for e in entries if e["id"] == a.entry), None)
        if entry is None:
            print("NO SUCH ENTRY", a.entry)
            return 1
        need = sorted(required_review(entry, g))
        have = entry.get("impact_reviewed", {})
        print("ENTRY %s nodes=%s" % (entry["id"], ",".join(entry["nodes"])))
        print("REQUIRED (%d): %s" % (len(need), ", ".join(need)))
        print("MISSING: " + (", ".join(x for x in need if x not in have) or "-"))
        return 0
    if a.node:
        node = next((n for n in g["nodes"] if n["id"] == a.node), None)
        if node is None:
            print("NO SUCH NODE", a.node)
            return 1
        files = node.get("files", [])
    elif a.since:
        files, tables, creates = diff_touch(a.since)
        print("SUGGESTED for the entry: files=%s data_touch=%s creates_files=%s" % (json.dumps(files), json.dumps(tables), json.dumps(creates)))
    else:
        files = a.files or []
    res = impact(files, g)
    print(json.dumps(res, ensure_ascii=False, indent=1)) if a.json else print_report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
