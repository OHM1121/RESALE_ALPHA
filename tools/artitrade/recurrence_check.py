#!/usr/bin/env python3
"""Recurrence check (owner standing rule R19, 2026-11-29): run this BEFORE answering about or changing anything important.

    python3 tools/artitrade/recurrence_check.py <words...>          # symptom / module / reason code words (Korean or English)
    python3 tools/artitrade/recurrence_check.py --node COIN_MA      # everything recorded for a dependency node
    python3 tools/artitrade/recurrence_check.py --family BLIND_TIME_TARGET

It prints at most ~40 short lines: the matching FAMILY CARD (what went wrong before, how it was fixed, why it came back, which strategies are covered
and which are not, the root fix), then the best matching versioned issues and history rows. Reading this output replaces opening the large history
files (token saving: ~1.5 k tokens instead of ~60 k). After every delivery update the family card (docs/artitrade/recurrence_families.json) in the same commit.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "artitrade"
FIELDS = ("title", "found", "category", "root", "evidence", "notes", "id")


def clip(text, n):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def words(args):
    out = []
    for a in args:
        out += [w.lower() for w in re.split(r"[\s,;/]+", a) if len(w) >= 2]
    return out


def score(text, keys):
    low = text.lower()
    return sum(low.count(k) for k in keys)


def load():
    entries = json.loads((DOCS / "version_issues.json").read_text(encoding="utf-8")).get("entries", [])
    fam_path = DOCS / "recurrence_families.json"
    families = json.loads(fam_path.read_text(encoding="utf-8")).get("families", []) if fam_path.exists() else []
    hist = (DOCS / "VERSION_BEHAVIOR_HISTORY.md").read_text(encoding="utf-8").splitlines() if (DOCS / "VERSION_BEHAVIOR_HISTORY.md").exists() else []
    return entries, families, hist


def show_family(f):
    print("FAMILY %s — %s" % (f["id"], f["title"]))
    for h in f.get("history", []):
        print("  - %s" % clip(h, 170))
    print("  WHY IT CAME BACK: %s" % clip(f.get("why_recurred"), 260))
    print("  ROOT FIX: %s" % clip(f.get("root_fix"), 260))
    for line in f.get("coverage", []):
        print("  COVERAGE: %s" % clip(line, 150))
    if f.get("check_first"):
        print("  CHECK FIRST: %s" % clip(f["check_first"], 200))


def main(argv):
    entries, families, hist = load()
    node = family = None
    args = list(argv)
    if "--node" in args:
        i = args.index("--node"); node = args[i + 1]; del args[i:i + 2]
    if "--family" in args:
        i = args.index("--family"); family = args[i + 1]; del args[i:i + 2]
    keys = words(args)
    shown = 0
    cards = [f for f in families if (family and f["id"] == family) or (keys and score(" ".join([f["id"], f["title"]] + f.get("keywords", [])), keys) > 0)]
    cards.sort(key=lambda f: -score(" ".join(f.get("keywords", [])), keys))
    for f in cards[:2]:
        show_family(f)
        shown += 1
    pool = []
    for e in entries:
        text = " ".join(str(e.get(k, "")) for k in FIELDS)
        s = score(text, keys) if keys else 0
        if node and node in (e.get("nodes") or []):
            s += 1
        if family and e.get("family") == family:
            s += 5
        if s > 0:
            pool.append((s, e))
    pool.sort(key=lambda x: (-x[0], str(x[1].get("fix_version") or "")))
    for _, e in pool[:6]:
        print("[%s] %s #%s %s | %s | root: %s | %s" % (e.get("fix_version") or "?", e.get("id"), e.get("issue", "-"), e.get("status", ""),
              clip(e.get("title"), 105), clip(e.get("root"), 70), clip(e.get("notes"), 90)))
        shown += 1
    if keys:
        rows = [(score(l, keys), l) for l in hist if l.startswith(("|", "-", "*")) and score(l, keys) > 0]
        rows.sort(key=lambda x: -x[0])
        for _, l in rows[:4]:
            print("HISTORY: %s" % clip(l, 200))
            shown += 1
    if not shown:
        print("NO RECORD FOUND for %s: treat it as new, but say so explicitly and add a family card after the fix." % " ".join(argv))
    print("(%d lines; update docs/artitrade/recurrence_families.json with the delivery)" % shown)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
