"""SYNTHETIC short-ledger / shadow-summary records in the exact shape of short_hub_v115.ledger_record and short_shadow_v108 (never real trades)."""
import datetime as dt
KST = dt.timezone(dt.timedelta(hours=9)); NOW = dt.datetime(2026, 12, 13, 22, 0, tzinfo=KST)
RULES = ["LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR"]
TITLES = {"LONG": "전매(롱)", "SHORT_SAME": "전매 기존(숏)", "SHORT_MIRROR": "전매 거울(숏)", "LONG_FULL": "분할(롱)", "SHORT_FULL": "분할 기존(숏)", "SHORT_FULL_MIRROR": "분할 거울(숏)"}
def iso(h): return (NOW - dt.timedelta(hours=h)).isoformat()
def ledger(closed_per_rule=(0, 40, 12, 0, 31, 3), open_rows=2):
    summary, series, trades, table, cell_series, cell_trades = {}, {}, [], {tf: {r: {"open": 0, "closed": 0, "wins": 0, "net_krw": 0} for r in RULES} for tf in ("5m", "30m", "60m", "day")}, {}, {}
    tid = 0
    for r, n in zip(RULES, closed_per_rule):
        net = wins = win_krw = loss_krw = 0; run = []; pct = 0.0
        for k in range(n):
            tid += 1; v = (1500 if k % 3 else -900) * (1 if r != "SHORT_MIRROR" else -1); net += v; wins += v > 0; win_krw += max(v, 0); loss_krw += min(v, 0); pct += v / 4000.0; run.append(net); tf = ("5m", "30m", "60m", "day")[k % 4]
            t = {"id": tid, "position_uid": f"SREF:{tid}", "tf": tf, "rule": r, "rule_title": TITLES[r], "market": "BTCUSDT", "name": "BTCUSDT", "leg_side": "LONG" if r.startswith("LONG") else "SHORT", "status": "CLOSED", "buy_price": 98000.5 + k, "buy_at": iso(100 - k), "buy_score": 12.5 - k % 5,
                 "sell_price": 98100.25 + k, "sell_at": iso(99 - k), "sell_score": -3.0, "sell_reason": "TARGET", "net_pct": v / 4000.0, "net_krw": v, "mark": 0.0, "unrealized": None}
            trades.append(t); cell_trades.setdefault(f"{tf}|{r}", []).append(t); cell = table[tf][r]; cell["closed"] += 1; cell["net_krw"] += v; cell["wins"] += v > 0
            cell_series.setdefault(f"{tf}|{r}", []).append(cell["net_krw"])
        summary[r] = {"closed": n, "open": 1 if (open_rows and r == "SHORT_SAME") else 0, "wins": wins, "net_krw": net, "win_krw": win_krw, "loss_krw": loss_krw, "pct_sum": pct, "reference": r in ("LONG", "LONG_FULL"),
                      "avg_pct": round(pct / n, 3) if n else None, "win_rate": round(100.0 * wins / n, 1) if n else None, "profit_factor": round(win_krw / abs(loss_krw), 2) if loss_krw else (None if not win_krw else 99.0)}
        series[r] = run[-60:]
    trades.reverse(); positions = []
    for i in range(open_rows):
        positions.append({"id": 900 + i, "position_id": 900 + i, "position_uid": f"SREF:{900 + i}", "tf": ("5m", "60m")[i % 2], "market": "ETHUSDT", "code": "ETHUSDT", "name": "ETHUSDT · 전매 기존(숏)", "entry_at": iso(3 + i), "entry_price": 3500.5, "qty": 0.5, "mark": 3490.25, "last_price": 3490.25,
                          "mark_at": int((NOW.timestamp() - 7) * 1000), "status": "OPEN", "buy_amount": 2500000.0, "buy_score": -4.5, "rule": "SHORT_SAME", "rule_title": "전매 기존(숏)", "leg_side": "SHORT", "short": True, "unrealized_pnl": 12500, "net_pnl": 12500, "hold_until": iso(-48)})
    ex = [{"id": 1, "side": "BUY", "side_real": "SELL", "name": "BTCUSDT · 전매 기존(숏)", "code": "BTCUSDT", "price": 98000.5, "net_profit": 0, "at": iso(5), "tf": "30m", "rule": "SHORT_SAME"},
          {"id": 2, "side": "SELL", "side_real": "BUY", "name": "BTCUSDT · 전매 기존(숏)", "code": "BTCUSDT", "price": 97900.0, "net_profit": 4100, "at": iso(4), "tf": "30m", "rule": "SHORT_SAME"}]
    return {"schema": "phone-v115", "origin": "phone", "accounts": [], "positions": positions, "pending": [], "executions": ex, "performance_by_frame": {}, "realized_pnl": 9000, "unrealized_pnl": 25000, "total_pnl": 34000, "win_rate": 60.0, "positions_count": len(positions), "pending_count": 0,
            "rule_table": table, "rule_trades": trades[:400], "rule_summary": summary, "rule_series": series, "cell_series": cell_series, "cell_trades": {k: v[::-1][:20] for k, v in cell_trades.items()}, "rules": RULES, "reference_rules": ["LONG", "LONG_FULL"], "rule_titles": TITLES, "load_diagnostic": {"stage": "OK"}}
def summary_json(ok_ago_s=30, exits=45):
    leg = lambda n, avg, wr: {"n": n, "win_rate": wr, "avg": avg, "sum": avg * n, "profit_factor": 1.3, "hold_min": 190.0, "ambiguous": 2}
    allg = {l: leg(40 - i, [0.8, -0.2, 0.35, 1.1, 0.4, -0.5][i], 55.0) for i, l in enumerate(RULES)}
    return {"updated_at": iso(0), "link": {"last_ok_at": (NOW - dt.timedelta(seconds=ok_ago_s)).isoformat(), "last_error": "", "errors": 1, "universe": 50}, "counts": {"signals": 80, "fills": 60, "exits": exits, "expired": 9, "pending": 3, "open": 4},
            "all": allg, "by_kind": {"reference": dict(allg), "ma": {l: leg(10, 0.2, 50.0) for l in RULES}}, "by_frame": {"30m": dict(allg)},
            "recent": [{"symbol": "SOLUSDT", "kind": "ma", "frame": "30m", "at": iso(2), "net": {"LONG_FULL": 1.2, "SHORT_FULL": -0.4, "SHORT_FULL_MIRROR": None}}]}
