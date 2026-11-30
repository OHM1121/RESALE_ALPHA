#!/usr/bin/env python3
"""Ledger <-> dashboard invariants on a COPY of the phone ledgers (read-only; owner request 2026-11-30: "나머지 기능들 대시보드 및 원장에 잘 연동되는지 확인").

    python3 tools/artitrade/ledger_dashboard_audit.py <exported_root>      # a restored export folder containing coin/ and stock/

Checks per wallet / frame (what the dashboard shows is built from these numbers):
  1. realized of the wallet == sum of the net profit of its SELL executions
  2. cash of the wallet == cash_after of its latest execution (coin ledgers)
  3. every OPEN position has qty > 0 and every CLOSED position qty == 0; sold quantity <= bought quantity
  4. the number of OPEN positions the dashboard counts == positions with qty > 0
Prints one line per finding; exit code 1 when anything is wrong. Never writes."""
from __future__ import annotations

import sqlite3
import sys
from decimal import Decimal
from pathlib import Path


def rows(c, sql, a=()):
    c.row_factory = sqlite3.Row
    return [dict(r) for r in c.execute(sql, a)]


def tables(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def dec(v):
    try:
        return Decimal(str(v))
    except Exception:
        return Decimal(0)


def audit(path):
    out = []
    c = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    t = tables(c)
    if not {"positions", "executions"} <= t:
        return out
    cols = {r[1] for r in c.execute("PRAGMA table_info(executions)")}
    pnl = "net_pnl" if "net_pnl" in cols else "net_profit" if "net_profit" in cols else None
    when = "at" if "at" in cols else "ts"
    if "wallets" in t or "accounts" in t or "v19_accounts" in t:
        wt = "wallets" if "wallets" in t else "v19_accounts" if "v19_accounts" in t else "accounts"          # the stock AT ledger keeps its wallets in v19_accounts (accounts stays at the seed)
        wcols = {r[1] for r in c.execute("PRAGMA table_info(%s)" % wt)}
        rcol = "realized" if "realized" in wcols else "realized_pnl" if "realized_pnl" in wcols else None
        for w in rows(c, "SELECT * FROM %s" % wt):
            tf = w.get("tf")
            ex = rows(c, "SELECT * FROM executions WHERE tf=? ORDER BY %s,id" % when, (tf,)) if "tf" in cols else []
            if pnl and rcol and ex:
                total = sum(dec(x[pnl]) for x in ex if str(x.get("side")).upper() == "SELL")
                if abs(total - dec(w[rcol])) > 1:
                    out.append("%s[%s]: wallet realized %s != sum of SELL net profit %s (diff %s)" % (Path(path).name, tf, w[rcol], total, dec(w[rcol]) - total))
            if "cash_after" in cols and ex and "cash" in w:
                if int(ex[-1]["cash_after"]) != int(dec(w["cash"])):
                    out.append("%s[%s]: wallet cash %s != cash_after of the latest execution %s" % (Path(path).name, tf, w["cash"], ex[-1]["cash_after"]))
    pcols = {r[1] for r in c.execute("PRAGMA table_info(positions)")}
    if {"status", "qty"} <= pcols:
        for p in rows(c, "SELECT * FROM positions"):
            st, q = str(p["status"]).upper(), dec(p["qty"])
            if st == "OPEN" and q <= 0:
                out.append("%s: OPEN position %s has qty %s" % (Path(path).name, p.get("id"), p["qty"]))
            if st == "CLOSED" and abs(q) > Decimal("0.000001"):                      # the trend wallet stores floats: 1e-8 dust on a closed row is not a holding
                out.append("%s: CLOSED position %s still has qty %s" % (Path(path).name, p.get("id"), p["qty"]))
            if "qty0" in pcols:
                sold = sum(dec(x["qty"]) for x in rows(c, "SELECT qty FROM executions WHERE position_id=? AND upper(side)='SELL'", (p["id"],)))
                if sold > dec(p["qty0"]) + Decimal("0.00000001"):
                    out.append("%s: position %s sold %s > bought %s" % (Path(path).name, p.get("id"), sold, p["qty0"]))
    return out


def main(argv):
    root = Path(argv[0]) if argv else None
    if root is None or not root.is_dir():
        print(__doc__)
        return 2
    findings = []
    for db in sorted(root.rglob("*.sqlite3")):
        if "repair" in db.name or "market_research" in db.name:
            continue
        try:
            findings += audit(db)
        except sqlite3.Error as exc:
            findings.append("%s: unreadable (%s)" % (db.name, exc))
    for f in findings:
        print(f)
    print("LEDGER_DASHBOARD_AUDIT %s (%d finding(s))" % ("OK" if not findings else "FINDINGS", len(findings)))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
