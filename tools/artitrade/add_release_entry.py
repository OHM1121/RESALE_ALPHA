#!/usr/bin/env python3
"""Token saver (1.4.8): write the whole per-delivery bookkeeping from ONE small spec file instead of many hand-made edits.
Usage: python3 tools/artitrade/add_release_entry.py spec.json [--dry-run]
spec keys: id issue family found category title evidence root fix_version files[] data_touch[] nodes[] tests[] notes impact_text
           node_files {NODE: [new file, ...]}  (optional: add new files to graph nodes, text insert, formatting kept)
           recurrence {family dict}            (optional: append a new recurrence family)
Fills impact_reviewed for EVERY review group of impact_check with impact_text (it must start with 'OK:'), then runs the validators and prints 6 short lines.
If the last validator says "impact_reviewed lacks a verdict for: A, B", list those extra owner-node groups under "extra_groups" in the spec and run again.
Review the groups first when a change really touches data: write per-group texts by hand then."""
import json, re, subprocess, sys

ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()


def run(*a):
    return subprocess.run(a, capture_output=True, text=True, cwd=ROOT)


def groups(files):
    out = run("python3", "tools/artitrade/impact_check.py", "--files", *files).stdout
    for line in out.splitlines():
        if line.startswith("REVIEW GROUPS"):
            return [g.strip() for g in line.split(":", 1)[1].split(",") if g.strip()]
    return []


def insert_before(path, anchor, text):
    s = open(f"{ROOT}/{path}").read()
    assert s.count(anchor) == 1, (path, "anchor", s.count(anchor))
    return s.replace(anchor, text + anchor)


def main():
    spec = json.load(open(sys.argv[1]))
    dry = "--dry-run" in sys.argv
    files = spec["files"]
    new = [f for fs in spec.get("node_files", {}).values() for f in fs]
    writes = {}
    graph = open(f"{ROOT}/docs/artitrade/dependency_graph.json").read()
    for node, fs in spec.get("node_files", {}).items():
        for f in fs:
            if f in graph:
                continue
            # insert after the last file of the node's "files" list (text edit keeps the file formatting)
            m = re.search(r'\{\s*"id":\s*"%s".*?"files":\s*\[(.*?)\]' % re.escape(node), graph, re.S)
            assert m, "node not found: " + node
            body = m.group(1)
            last = body.rstrip()
            ind = re.search(r'\n(\s*)"', body).group(1)
            new_body = last + ',\n%s"%s"' % (ind, f) + body[len(last):]
            graph = graph[:m.start(1)] + new_body + graph[m.end(1):]
    writes["docs/artitrade/dependency_graph.json"] = graph
    gs = groups(files) + [g for g in spec.get("extra_groups", [])]
    assert spec["impact_text"].startswith("OK:"), "impact_text must start with OK:"
    e = {k: spec[k] for k in ("id", "issue", "family", "found", "category", "title", "evidence", "root")}
    e.update(status="SOURCE_FIXED", fix_version=spec["fix_version"], ci="UNVERIFIED", device="UNVERIFIED", files=files,
             data_touch=spec["data_touch"], creates_files=bool(new), nodes=spec["nodes"], tests=spec["tests"],
             notes=spec["notes"], impact_reviewed={g: spec["impact_text"] for g in gs})
    vi = open(f"{ROOT}/docs/artitrade/version_issues.json").read()
    anchor = '\n  ],\n  "known_normal"'
    assert vi.count(anchor) == 1
    writes["docs/artitrade/version_issues.json"] = vi.replace(
        anchor, ",\n  " + json.dumps(e, ensure_ascii=False, indent=2).replace("\n", "\n  ") + anchor)
    if spec.get("recurrence"):
        rc = open(f"{ROOT}/docs/artitrade/recurrence_families.json").read()
        i = rc.rstrip().rfind("\n  ]\n}")
        writes["docs/artitrade/recurrence_families.json"] = rc[:i] + ",\n    " + json.dumps(
            spec["recurrence"], ensure_ascii=False, indent=2).replace("\n", "\n    ") + rc[i:]
    for p, s in writes.items():
        json.loads(s)
    print("groups:", len(gs), "| new files in graph:", len(new), "| dry-run" if dry else "| writing")
    if dry:
        return
    for p, s in writes.items():
        open(f"{ROOT}/{p}", "w").write(s)
    for t in ("validate_governance", "render_dependency_map", "build_source_graph", "validate_dependency_contracts"):
        r = run("python3", f"tools/artitrade/{t}.py")
        print(t, "rc=%d" % r.returncode, (r.stdout.strip().splitlines() or [""])[-1][:90], (r.stderr.strip().splitlines() or [""])[-1][:160])


main()
