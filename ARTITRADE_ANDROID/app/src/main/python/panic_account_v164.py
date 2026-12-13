"""1.6.5 (owner 2026-12-13: "3번째 조각 마켓패닉 계좌로 합치기"): the third sleeve of 마켓패닉 (the gated coin MarketTrend, mt_sleeve_gate_v161) uses the ONE 마켓패닉 account.

What is shared with the 패닉 / 상대 저평가 sleeves (account of 2,000,000원 + realized profit): the 12-position cap, the one-position-per-coin rule, the cash (open cost + new cost <= equity) and the size of a buy (10 % of the equity).
How: the MarketTrend runtime still fills, watches and sells the position in its own wallet table (its exits - first target, 48 hours, stops - need that machinery), but
* BEFORE the buy `room_for_trend` asks THIS account (the 마켓패닉 state + the trend sleeve's open positions) whether a position fits and how many won it may cost; the wallet buys exactly that amount;
* the sleeve's open positions and its realized profit are read back (read-only) from the MarketTrend wallet by `trend_book` - the 마켓패닉 engine counts them in its cap, cash and equity and the 마켓패닉 screen lists them.
A position of the sleeve is recognised by `"mt_v161": true` in its saved payload. Nothing here writes to any database; a read problem returns an empty book (the sleeve then sees only the 패닉 positions - fail open on the READ side is
safe because the buy itself is still gated by mt_sleeve_gate_v161).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

VERSION = "PANIC_ACCOUNT_V164"
FLAG = '"mt_v161": true'
FEE = 0.0005


def _wallet_path(root):
    return Path(root) / "coin" / "trend" / "market_trend_wallet_v054.sqlite3"


def _ro(path):
    if not Path(path).exists():
        return None
    cx = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=2.0)
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA busy_timeout=2000")
    return cx


def _f(x, d=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def trend_book(root):
    """The sleeve's positions and fills from the MarketTrend wallet. {'open': [...], 'closed': [...], 'rows': [...], 'realized': won}; empty on any problem."""
    empty = {"open": [], "closed": [], "rows": [], "realized": 0}
    try:
        cx = _ro(_wallet_path(root))
        if cx is None:
            return empty
        try:
            pos = []
            for r in cx.execute("SELECT id,tf,symbol,name,entry_at,entry,qty0,qty,entry_fee,mark,status,payload FROM positions WHERE payload LIKE ?", ("%" + FLAG + "%",)):
                try:
                    if not json.loads(r["payload"]).get("mt_v161"):
                        continue
                except (TypeError, ValueError):
                    continue
                qty0 = _f(r["qty0"])
                cost = qty0 * _f(r["entry"]) + _f(r["entry_fee"])
                pos.append({"id": int(r["id"]), "market": str(r["symbol"]), "frame": str(r["tf"]), "entry_at": str(r["entry_at"]), "entry": _f(r["entry"]), "qty0": qty0,
                            "qty": _f(r["qty"]), "mark": _f(r["mark"]) or _f(r["entry"]), "status": str(r["status"]), "cost": cost})
            ids = [p["id"] for p in pos]
            rows = []
            if ids:
                q = "SELECT id,position_id,tf,symbol,at,side,qty,price,fees,tax,net_pnl,reason FROM executions WHERE position_id IN (%s) ORDER BY id" % ",".join("?" * len(ids))
                rows = [dict(r) for r in cx.execute(q, ids)]
        finally:
            cx.close()
    except Exception:
        return empty
    realized = sum(int(_f(r["net_pnl"])) for r in rows if str(r["side"]).upper() == "SELL")
    book = {"open": [], "closed": [], "rows": rows, "realized": realized}
    for p in pos:
        mine = [r for r in rows if r["position_id"] == p["id"] and str(r["side"]).upper() == "SELL"]
        p["pnl"] = sum(int(_f(r["net_pnl"])) for r in mine)
        if p["status"] == "TREND_OPEN" and p["qty"] > 1e-8:
            p["cost_open"] = p["cost"] * (p["qty"] / p["qty0"]) if p["qty0"] > 0 else p["cost"]
            book["open"].append(p)
        else:
            book["closed"].append(p)
    return book


def trend_summary(root):
    """What the 마켓패닉 engine needs: the open positions (market, cost) and the realized profit of the sleeve."""
    b = trend_book(root)
    return {"open": [{"market": p["market"], "cost": round(p.get("cost_open", p["cost"]))} for p in b["open"]], "realized": int(b["realized"])}


def account_state(root):
    """The 마켓패닉 engine state as the panic ledger holds it, with the sleeve's book put in (read-only)."""
    import market_panic_engine_v159 as E
    import market_panic_ledger_v159 as LG
    state = E.new_state()
    try:
        cx = LG.read_only(root)
        if cx is not None:
            try:
                row = cx.execute("SELECT value FROM swap_state WHERE key='engine'").fetchone()
                if row:
                    state = json.loads(row["value"])
            finally:
                cx.close()
    except Exception:
        state = E.new_state()
    state["trend"] = trend_summary(root)
    return state


def room_for_trend(root, market):
    """(True, cost in won) when a position of the trend sleeve fits the account now, else (False, reason: CAP / HELD / CASH / TOO_SMALL)."""
    import market_panic_engine_v159 as E
    return E.room(account_state(root), "TREND", market)
