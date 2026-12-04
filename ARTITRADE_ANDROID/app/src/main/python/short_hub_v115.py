"""1.1.5 (#239, owner 2026-12-04): the ledgers of 기준봉(S) / MA(S) as hub records, shaped like the coin ledger record so the existing strategy screens read them.

`ledger_record(root, kind)` returns a dict with the keys the coin screens use (`accounts`, `positions`, `pending`, `executions`, `performance_by_frame`, `realized_pnl`, ...) built from the
READ-ONLY connection of `short_ledger_v120` (a separate connection: it never waits for the writer and takes no lock of any trading code). Additions for the new screen:
  `rule_table`   per time frame x rule: open / closed / wins / net_krw / avg_pct (the six-column table),
  `rule_trades`  the latest positions with buy / sell price, time and market score (the details under the table),
  `rule_titles`  rule -> title, `rules` the column order.
Mapping for the existing screens (they know BUY = entry, SELL = exit): the entry fill of a short is stored as a SELL (it opens by selling) and its buy-back as a BUY; the hub row says `side` BUY for
every ENTRY and SELL for every EXIT and keeps the real side in `side_real`, so counts, win rates and profit sums of the existing code stay right.
The two LONG rules (전매 롱 / 분할 롱) are the reference line, not shorts: they are left out of `positions`, `executions`, the accounts, the per-frame performance, the totals and the win rate (so holdings, fills, integrated dashboard, daily profit and analysis never count them); they stay in `rule_table` / `rule_summary` (flag `reference`) / `rule_trades` for the comparison board.
Every failure returns an empty ledger with `load_diagnostic`, never an exception into the hub.
"""
from __future__ import annotations

import short_ledger_v120 as LG

VERSION = "SHORT_HUB_V115"
LIMIT_EXEC = 4000
LIMIT_TRADES = 400
STRATEGY_KEY = {"reference": "sref", "ma": "sma"}
# The two LONG rules (전매 롱 / 분할 롱) are the reference line the shorts are compared with - they are not shorts and never count as profit, holdings or fills of the strategy.
REFERENCE_RULES = ("LONG", "LONG_FULL")


def _f(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _empty(kind, why):
    return {"schema": "phone-v115", "origin": "phone", "accounts": [], "positions": [], "pending": [], "executions": [], "performance_by_frame": {},
            "realized_pnl": 0, "unrealized_pnl": 0, "total_pnl": 0, "win_rate": None, "positions_count": 0, "pending_count": 0,
            "rule_table": {}, "rule_trades": [], "rules": list(LG.RULES), "rule_titles": dict(LG.RULE_TITLE), "frames": list(LG.FRAMES),
            "load_diagnostic": {"stage": "SHORT_LEDGER_NOT_READY", "message": why}}


def _unrealized(pos):
    qty, qty0 = _f(pos["qty"]), _f(pos["qty0"])
    entry, mark = _f(pos["entry"]), _f(pos["mark"]) or _f(pos["entry"])
    if qty <= 0 or entry <= 0 or qty0 <= 0:
        return 0.0
    gross = (entry - mark) * qty if pos["side"] == "SHORT" else (mark - entry) * qty
    return gross - _f(pos["entry_fee"]) * (qty / qty0)


def _title(pos):
    return LG.RULE_TITLE.get(pos["rule"], pos["rule"])


def ledger_record(root, kind):
    try:
        cx = LG.read_only(root, kind)
        if cx is None:
            return _empty(kind, "ledger file not created yet")
        try:
            return _build(cx, kind)
        finally:
            cx.close()
    except Exception as exc:                                              # a ledger problem must never reach the hub
        return _empty(kind, type(exc).__name__ + ": " + str(exc)[:120])


def _trade_rows(all_pos, last_sale, uid_prefix):
    rows = []
    for p in all_pos:
        s = last_sale.get(p["id"]) or {}
        rows.append({"id": p["id"], "position_uid": "%s:%d" % (uid_prefix, p["id"]), "tf": p["tf"], "rule": p["rule"], "rule_title": _title(p), "market": p["market"],
                     "name": p["name"], "leg_side": p["side"], "status": p["status"], "buy_price": _f(p["entry"]), "buy_at": p["entry_at"], "buy_score": p["buy_score"],
                     "sell_price": _f(s.get("price")) if s else None, "sell_at": p["closed_at"] or s.get("at") or "", "sell_score": s.get("sell_score"),
                     "sell_reason": s.get("reason") or "", "net_pct": p["net_pct"], "net_krw": p["net_krw"], "mark": _f(p["mark"]),
                     "unrealized": round(_unrealized(p)) if p["status"] == "OPEN" else None})
    return rows


SERIES_POINTS = 60
CELL_TRADES = 20


def _board(all_pos, trades_all):
    """Numbers for the compact board: per rule (all frames) the sample, win rate, profit factor and total; the cumulative result curve per rule and per frame x rule; the latest trades per cell."""
    summary = {r: {"closed": 0, "open": 0, "wins": 0, "net_krw": 0, "win_krw": 0, "loss_krw": 0, "pct_sum": 0.0} for r in LG.RULES}
    closed = sorted((p for p in all_pos if p["status"] == "CLOSED"), key=lambda p: (p["closed_at"] or "", p["id"]))
    for p in all_pos:
        c = summary.get(p["rule"])
        if c is None:
            continue
        if p["status"] == "OPEN":
            c["open"] += 1
            continue
        net = int(p["net_krw"] or 0)
        c["closed"] += 1
        c["net_krw"] += net
        c["pct_sum"] += _f(p["net_pct"])
        if net > 0:
            c["wins"] += 1
            c["win_krw"] += net
        else:
            c["loss_krw"] += net
    for r, c in summary.items():
        c["reference"] = r in REFERENCE_RULES
        c["avg_pct"] = round(c["pct_sum"] / c["closed"], 3) if c["closed"] else None
        c["win_rate"] = round(100.0 * c["wins"] / c["closed"], 1) if c["closed"] else None
        c["profit_factor"] = round(c["win_krw"] / abs(c["loss_krw"]), 2) if c["loss_krw"] else (None if not c["win_krw"] else 99.0)
        c["pct_sum"] = round(c["pct_sum"], 3)
    run, series, cell_run, cell_series = {}, {r: [] for r in LG.RULES}, {}, {}
    for p in closed:
        net = int(p["net_krw"] or 0)
        run[p["rule"]] = run.get(p["rule"], 0) + net
        series.setdefault(p["rule"], []).append(run[p["rule"]])
        key = "%s|%s" % (p["tf"], p["rule"])
        cell_run[key] = cell_run.get(key, 0) + net
        cell_series.setdefault(key, []).append(cell_run[key])
    series = {k: v[-SERIES_POINTS:] for k, v in series.items()}
    cell_series = {k: v[-SERIES_POINTS:] for k, v in cell_series.items()}
    cell_trades = {}
    for t in trades_all:                                                   # newest first (all_pos is id DESC)
        key = "%s|%s" % (t["tf"], t["rule"])
        lst = cell_trades.setdefault(key, [])
        if len(lst) < CELL_TRADES:
            lst.append(t)
    return summary, series, cell_series, cell_trades


def _build(cx, kind):
    wallets = [dict(r) for r in cx.execute("SELECT * FROM wallets ORDER BY tf, rule")]
    all_pos = [dict(r) for r in cx.execute("SELECT * FROM positions ORDER BY id DESC LIMIT 10000")]
    by_id = {p["id"]: p for p in all_pos}
    score_of = {p["id"]: p.get("buy_score") for p in all_pos}
    uid_prefix = "SREF" if kind == "reference" else "SMA"
    open_rows, unreal = [], {}
    shorts = [p for p in all_pos if p["rule"] not in REFERENCE_RULES]          # what the strategy earns / holds: the four short rules only
    for p in shorts:
        if p["status"] != "OPEN" or _f(p["qty"]) <= 0:
            continue
        u = _unrealized(p)
        unreal[p["tf"]] = unreal.get(p["tf"], 0.0) + u
        entry, mark, qty, notional = _f(p["entry"]), _f(p["mark"]) or _f(p["entry"]), _f(p["qty"]), _f(p["notional"])
        short = p["side"] == "SHORT"
        row = {"id": p["id"], "position_id": p["id"], "position_uid": "%s:%d" % (uid_prefix, p["id"]), "source_position_id": p["id"], "tf": p["tf"],
               "market": p["market"], "code": p["market"], "name": "%s · %s" % (p["name"], _title(p)), "ref_at": p["ref_at"], "entry_at": p["entry_at"],
               "entry": p["entry"], "entry_price": entry, "qty0": p["qty0"], "qty": p["qty"], "entry_fee": p["entry_fee"], "peak": p["peak"], "mark": p["mark"],
               "last_price": mark, "mark_at": int(p.get("mark_at") or 0), "status": "OPEN", "hold_until": p["hold_until"], "buy_amount": notional * (qty / _f(p["qty0"], 1.0)), "buy_score": p["buy_score"],
               "rule": p["rule"], "rule_title": _title(p), "leg_side": p["side"], "short": short, "strategy": p["tf"],
               "unrealized_pnl": round(u), "net_pnl": round(u),
               "entry_reason": "%s · 가상 체결 (Bybit 공개 호가 기준, 실주문 아님)" % _title(p)}
        open_rows.append(row)
    ex_rows = []
    for e in cx.execute("SELECT * FROM executions ORDER BY id DESC LIMIT ?", (LIMIT_EXEC,)):
        e = dict(e)
        if e.get("rule") in REFERENCE_RULES:
            continue
        p = by_id.get(e["position_id"])
        entry_fill = str(e["event_key"]).startswith("OPEN:")
        frac = _f(e.get("frac"), 1.0)
        notional = _f(p["notional"]) if p else 0.0
        e.update({"side_real": e["side"], "side": "BUY" if entry_fill else "SELL", "net_profit": e["net_pnl"], "strategy": e["tf"], "code": e["market"],
                  "name": ("%s · %s" % (p["name"], _title(p))) if p else e["market"], "rule_title": LG.RULE_TITLE.get(e["rule"], e["rule"]),
                  "buy_score": score_of.get(e["position_id"]), "buy_amount": round(notional * frac), "position_uid": "%s:%d" % (uid_prefix, e["position_id"]),
                  "leg_side": p["side"] if p else ""})
        if not entry_fill and notional > 0:
            e["realized_pct"] = round(100.0 * _f(e["net_pnl"]) / (notional * frac), 4) if frac > 0 else None
        ex_rows.append(e)
    realized_by_tf, cash_by_tf, seed_by_tf = {}, {}, {}
    for w in wallets:
        if w["rule"] in REFERENCE_RULES:
            continue
        realized_by_tf[w["tf"]] = realized_by_tf.get(w["tf"], 0) + int(w["realized"])
        cash_by_tf[w["tf"]] = cash_by_tf.get(w["tf"], 0) + int(w["cash"])
        seed_by_tf[w["tf"]] = seed_by_tf.get(w["tf"], 0) + int(w["seed"])
    accounts, perf = [], {}
    for tf in LG.FRAMES:
        bought = sum(1 for p in shorts if p["tf"] == tf)
        opened = sum(1 for p in shorts if p["tf"] == tf and p["status"] == "OPEN")
        closed = [p for p in shorts if p["tf"] == tf and p["status"] == "CLOSED"]
        wins = sum(1 for p in closed if _f(p["net_krw"]) > 0)
        accounts.append({"tf": tf, "cash": cash_by_tf.get(tf, 0), "seed": seed_by_tf.get(tf, 0), "realized_pnl": realized_by_tf.get(tf, 0),
                         "unrealized_pnl": round(unreal.get(tf, 0.0)), "max_positions": 4})
        perf[tf] = {"realized_won": realized_by_tf.get(tf, 0), "holding_won": round(unreal.get(tf, 0.0)), "total_trades": bought, "bought_count": bought,
                    "open_count": opened, "closed_count": len(closed), "pending_count": 0, "win_rate": (100.0 * wins / len(closed)) if closed else None}
    table = {tf: {r: {"open": 0, "closed": 0, "wins": 0, "net_krw": 0, "win_krw": 0, "loss_krw": 0, "pct_sum": 0.0, "avg_pct": None} for r in LG.RULES} for tf in LG.FRAMES}
    for p in all_pos:
        cell = table.get(p["tf"], {}).get(p["rule"])
        if cell is None:
            continue
        if p["status"] == "OPEN":
            cell["open"] += 1
        else:
            cell["closed"] += 1
            cell["net_krw"] += int(p["net_krw"] or 0)
            if int(p["net_krw"] or 0) > 0:
                cell["win_krw"] += int(p["net_krw"])
            else:
                cell["loss_krw"] += int(p["net_krw"] or 0)
            cell["pct_sum"] += _f(p["net_pct"])
            cell["wins"] += 1 if _f(p["net_krw"]) > 0 else 0
    for tf in table:
        for r in table[tf]:
            c = table[tf][r]
            c["avg_pct"] = round(c["pct_sum"] / c["closed"], 3) if c["closed"] else None
            c["pct_sum"] = round(c["pct_sum"], 3)
    last_sale = {}
    for e in cx.execute("SELECT position_id, price, at, reason, sell_score FROM executions WHERE event_key LIKE 'SALE:%' ORDER BY id"):
        last_sale[e["position_id"]] = dict(e)                               # ascending: the last row stays
    trades_all = _trade_rows(all_pos, last_sale, uid_prefix)
    trades = trades_all[:LIMIT_TRADES]
    summary, series, cell_series, cell_trades = _board(all_pos, trades_all)
    n_closed = sum(1 for p in shorts if p["status"] == "CLOSED")
    n_win = sum(1 for p in shorts if p["status"] == "CLOSED" and _f(p["net_krw"]) > 0)
    realized = sum(realized_by_tf.values())
    holding = round(sum(unreal.values()))
    return {"schema": "phone-v115", "origin": "phone", "accounts": accounts, "positions": open_rows, "pending": [], "executions": ex_rows,
            "performance_by_frame": perf, "realized_pnl": realized, "unrealized_pnl": holding, "total_pnl": realized + holding,
            "win_rate": (100.0 * n_win / n_closed) if n_closed else None, "positions_count": len(open_rows), "pending_count": 0,
            "rule_table": table, "rule_trades": trades, "rule_summary": summary, "rule_series": series, "cell_series": cell_series, "cell_trades": cell_trades, "rules": list(LG.RULES), "reference_rules": list(REFERENCE_RULES), "rule_titles": dict(LG.RULE_TITLE), "frames": list(LG.FRAMES)}


def add_to_hub(out, root):
    """Both short ledgers into the hub tree: out['coin']['sref'|'sma']['ledger'] (the keys the screens look up)."""
    coin = out.setdefault("coin", {})
    for kind, key in STRATEGY_KEY.items():
        coin.setdefault(key, {})["ledger"] = ledger_record(root, kind)
        coin[key].setdefault("research", {"items": [], "signals": 0, "load_status": "OK", "source": "SHORT_SHADOW_V108"})
    return out
