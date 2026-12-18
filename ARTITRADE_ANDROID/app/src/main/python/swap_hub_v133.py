"""1.3.3 (owner 2026-12-06): the ledger of the 스와핑 strategy as a hub record, shaped like the coin ledger record so the existing strategy screens read it (the same contract as short_hub_v115).

`ledger_record(root)` reads the ledger with its OWN read-only connection (never the writer's, no lock of any trading code) and returns the keys the coin screens use: `accounts`, `positions`, `pending`, `executions`,
`performance_by_frame` (one frame, `day`), `realized_pnl`, `unrealized_pnl`, `total_pnl`, `win_rate` ... plus `swap` (the account of the strategy: seed, equity, money withdrawn, the monthly settlement, the regime).
Mapping for the existing screens (BUY = entry, SELL = exit): the entry fill of a short is a BUY row and its buy-back a SELL row; the real side stays in `side_real`.
Every failure returns an empty record with `load_diagnostic`, never an exception into the hub.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import swap_engine_v133 as E
import swap_ledger_v133 as LG

VERSION = "SWAP_HUB_V133"
TF = "day"
TITLE = {"LONG": "스와핑(롱)", "SHORT": "스와핑(숏)", "FLUSH": "스와핑(롱)", "FILL": "스와핑(채움)"}   # 1.7.2 (owner): no candidate numbers, only 롱 / 숏 / 채움


def _f(x, d=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def _empty(why):
    return {"schema": "phone-v133", "origin": "phone", "accounts": [], "positions": [], "pending": [], "executions": [], "performance_by_frame": {},
            "realized_pnl": 0, "unrealized_pnl": 0, "total_pnl": 0, "win_rate": None, "positions_count": 0, "pending_count": 0,
            "swap": {"seed": E.SEED, "equity": E.SEED, "withdrawn": 0, "months": [], "regime": None},
            "load_diagnostic": {"stage": "SWAP_LEDGER_NOT_READY", "message": why}}


def unrealized_pct(row):
    """Net open return percent at last mark, including model costs and accrued funding_pct for SHORT."""
    entry, mark = _f(row["entry"]), _f(row["mark"]) or _f(row["entry"])
    if entry <= 0:
        return 0.0
    if row["side"] == E.FILL:
        return E.fill_net_pct(entry, mark * (1.0 - E.FILL_SLIP))
    fund = _f(row.get("funding_pct"), 0.0) if row["side"] == "SHORT" else 0.0
    return E.net_percent(row["side"], entry, mark, _f(row.get("spread"), E.DEFAULT_SPREAD), fund)


def unrealized(row):
    """Result of an open position at its last price, after the model costs and accrued funding (what the exit would book), in won."""
    return _f(row["size"]) * unrealized_pct(row) / 100.0


def _iso_epoch(ts):
    return dt.datetime.fromtimestamp(int(ts), LG.KST).isoformat(timespec="seconds")


def _exit_iso(p):
    """1.7.6 (owner 2026-12-13: 'all 7 closed trades show exactly 48 hours'): a TIME / NO_DATA exit is booked AT THE CLOSE of the exit-day candle, i.e. at the start of the next day;
    the label used to be the candle's OPEN, so every 3-day hold of candidate 6 read 48 h. The MA5 exits are executed at the next open and keep their own day."""
    day = int(p["exit_day"]) + (1 if str(p.get("exit_kind") or "") in ("TIME", "NO_DATA") else 0)
    entry_at = p.get("entry_at")
    if entry_at and int(day) * 86400 < int(entry_at):
        mark_at = p.get("mark_at")
        if mark_at and int(mark_at) >= int(entry_at):
            return _iso_epoch(mark_at)
        return _iso_epoch(entry_at)
    return LG.day_iso(day)


def _name(market, side):
    # 1.7.0 (owner 2026-12-13): a main-strategy buy carries the MAIN strategy name, a filler buy "채움(메인전략명)"
    return "%s · %s" % (market[4:], TITLE.get(side, "스와핑(롱)"))


def _runtime_status(root):
    """1.4.0: swap_status.json of the scan thread (alive, last scan, last error) - read only, {} when missing or damaged."""
    try:
        return json.loads((Path(root) / "coin" / "swap" / "swap_status.json").read_text("utf-8"))
    except Exception:
        return {}


def ledger_record(root):
    try:
        cx = LG.read_only(root)
        if cx is None:
            rec = _empty("ledger file not created yet")
            rec["swap"]["status"] = _runtime_status(root)
            return rec
        try:
            rec = _build(cx)
        finally:
            cx.close()
        rec["swap"]["status"] = _runtime_status(root)
        return rec
    except Exception as exc:                                              # a ledger problem must never reach the hub
        return _empty(type(exc).__name__ + ": " + str(exc)[:120])


def _build(cx):
    pos = [dict(r) for r in cx.execute("SELECT * FROM swap_positions ORDER BY id DESC LIMIT 5000")]
    orders = [dict(r) for r in cx.execute("SELECT * FROM swap_orders WHERE status='PENDING' ORDER BY id")]
    months = [dict(r) for r in cx.execute("SELECT * FROM swap_months ORDER BY key")]
    st = cx.execute("SELECT value FROM swap_state WHERE key='engine'").fetchone()
    state = json.loads(st["value"]) if st else None
    book = E.Book(state=state["book"]) if state else E.Book()
    open_rows, unreal = [], 0.0
    for p in pos:
        if p["status"] != "OPEN":
            continue
        u_pct = unrealized_pct(p)
        u = _f(p["size"]) * u_pct / 100.0
        unreal += u
        entry, mark = _f(p["entry"]), _f(p["mark"]) or _f(p["entry"])
        qty = _f(p["size"]) / entry if entry > 0 else 0.0
        hold_day = int(p["entry_day"]) + E.hold_of(p["side"]) - 1
        fill = p["side"] == E.FILL
        fund = _f(p.get("funding_pct"), 0.0) if p["side"] == "SHORT" else 0.0
        fund_note = (" · 누적 펀딩비 %+.2f%% 반영" % fund) if p["side"] == "SHORT" else ""
        open_rows.append({"id": p["id"], "position_id": p["id"], "position_uid": "SWAP:%d" % p["id"], "source_position_id": p["id"], "tf": TF, "strategy": TF,
                          "market": p["market"], "code": p["market"], "name": _name(p["market"], p["side"]), "ref_at": LG.day_iso(p["signal_day"]), "entry_at": _iso_epoch(p["entry_at"]) if p.get("entry_at") else LG.day_iso(p["entry_day"]),
                          "entry": "%.8g" % entry, "entry_price": entry, "qty0": "%.8g" % qty, "qty": "%.8g" % qty, "peak": "%.8g" % mark, "mark": "%.8g" % mark, "last_price": mark,
                          "mark_at": int(p.get("mark_at") or 0) * 1000, "status": "OPEN", "hold_until": _iso_epoch(int(p["entry_at"]) + 24 * 3600) if fill and p.get("entry_at") else LG.day_iso(hold_day + 1), "buy_amount": _f(p["size"]), "buy_score": None,
                          "rule": p["side"], "rule_title": TITLE.get(p["side"], p["side"]), "leg_side": p["side"], "short": p["side"] == "SHORT", "unrealized_pnl": round(u), "net_pnl": round(u),
                          "unrealized_pct": round(u_pct, 4), "funding_pct": round(fund, 4),
                          "entry_reason": ("스와핑 · 채움 · BTC 1시간 급락 때 BTC보다 더 내린 코인(1시간 %.1f%%) 시장가 매수, +3%% 지정가 매도, 24시간 뒤 시장가 정리, 스와핑 진입이 자리를 필요로 하면 먼저 정리 (모의 체결, 실주문 아님)" % (100 * _f(p["rsi"]))) if fill else
                                          ("%s · 신호일 RSI(2) %.1f · 지정가 %.8g%s (모의 체결, 실주문 아님)" % (TITLE.get(p["side"], p["side"]), _f(p["rsi"]), _f(p["limit_price"]), fund_note))})
    pend_rows = []
    for o in orders:
        pend_rows.append({"id": o["id"], "order_id": o["id"], "market": o["market"], "code": o["market"], "name": _name(o["market"], o["side"]), "tf": TF, "strategy": TF, "side": "BUY",
                          "side_real": "BUY" if E.is_long(o["side"]) else "SELL", "leg_side": o["side"], "price": _f(o["limit_price"]), "limit_price": _f(o["limit_price"]), "status": "WAITING",
                          "valid_until": LG.day_iso(o["valid_day"] + 1), "signal_at": LG.day_iso(o["signal_day"]), "rsi": _f(o["rsi"]), "rule_title": TITLE.get(o["side"], o["side"]),
                          "reason": "신호 마감 %s · RSI(2) %.1f · 다음 날 %s%s" % (LG.day_iso(o["signal_day"])[:10], _f(o["rsi"]), {"LONG": "지정가 4% 아래 매수 대기", "FLUSH": "지정가 8% 아래 매수 대기(급락장)"}.get(o["side"], "지정가 1% 위 매도(숏) 대기"),
                                                                                                           " · 늦게 접수: 접수 이후 시간봉으로 판정" if o.get("reason") == "LATE" else "")})
    ex_rows = []
    for p in pos:
        base = {"position_id": p["id"], "tf": TF, "rule": p["side"], "rule_title": TITLE.get(p["side"], p["side"]), "market": p["market"], "code": p["market"], "strategy": TF,
                "name": _name(p["market"], p["side"]), "position_uid": "SWAP:%d" % p["id"], "leg_side": p["side"], "buy_score": None}
        ex_rows.append(dict(base, id=2 * p["id"], event_key="OPEN:%d" % p["id"], at=_iso_epoch(p["entry_at"]) if p.get("entry_at") else LG.day_iso(p["entry_day"]), side="BUY", side_real="BUY" if E.is_upbit(p["side"]) and p["side"] != "SHORT" else "SELL", qty="%.8g" % (_f(p["size"]) / _f(p["entry"], 1.0)),
                            price="%.8g" % _f(p["entry"]), fees=0, tax=0, net_pnl=0, net_profit=0, reason="채움 시장가 매수" if p["side"] == E.FILL else ("지정가 체결 (5분봉 기준 실제 체결 시각)" if p.get("entry_at") else "지정가 체결 (실제 시각 확인 중: 임시로 그날 09:00 표기)"), buy_amount=_f(p["size"])))
        if p["status"] == "CLOSED":
            ex_rows.append(dict(base, id=2 * p["id"] + 1, event_key="SALE:%d" % p["id"], at=_iso_epoch(p["exit_at"]) if p.get("exit_at") else _exit_iso(p), side="SELL", side_real="SELL" if E.is_upbit(p["side"]) else "BUY",
                                qty="%.8g" % (_f(p["size"]) / _f(p["entry"], 1.0)), price="%.8g" % _f(p["exit_price"]), fees=0, tax=0, net_pnl=int(p["net_krw"] or 0), net_profit=int(p["net_krw"] or 0),
                                reason={"MANUAL": "강제매도(사용자 확인, 가상계좌 시장가)", "MA5": "종가가 5일선 반대편 (다음 시가)", "TIME": "%d일째 종가" % E.hold_of(p["side"]), "NO_DATA": "시세 중단(상장폐지·거래정지): 마지막 종가로 정리", "TP": "+3% 지정가 매도 체결", "TIME_24H": "24시간 경과 시장가 정리",
                                         "YIELD": "스와핑 진입에 자리를 내주려고 시장가 정리"}.get(p["exit_kind"], p["exit_kind"]), buy_amount=_f(p["size"]), realized_pct=p["net_pct"],
                                funding_pct=p["funding_pct"], late=bool(p["late"])))
    ex_rows.sort(key=lambda e: e["id"], reverse=True)
    closed = [p for p in pos if p["status"] == "CLOSED"]
    wins = sum(1 for p in closed if (p["net_krw"] or 0) > 0)
    realized = sum(int(p["net_krw"] or 0) for p in closed)
    bought = len(pos)
    withdrawn = sum(m["withdrawn"] for m in months)
    refilled = sum(m.get("refilled", 0) for m in months)
    equity = book.cash + book.invested
    acct = {"tf": TF, "cash": round(book.cash), "seed": E.SEED, "realized_pnl": realized, "unrealized_pnl": round(unreal), "max_positions": E.SLOTS}
    perf = {TF: {"realized_won": realized, "holding_won": round(unreal), "total_trades": bought, "bought_count": bought, "open_count": len(open_rows), "closed_count": len(closed),
                 "pending_count": len(pend_rows), "win_rate": (100.0 * wins / len(closed)) if closed else None}}
    return {"schema": "phone-v133", "origin": "phone", "accounts": [acct], "positions": open_rows, "pending": pend_rows, "executions": ex_rows, "performance_by_frame": perf,
            "realized_pnl": realized, "unrealized_pnl": round(unreal), "total_pnl": realized + round(unreal), "win_rate": (100.0 * wins / len(closed)) if closed else None,
            "positions_count": len(open_rows), "pending_count": len(pend_rows),
            "swap": {"seed": E.SEED, "equity": round(equity), "cash": round(book.cash), "invested": round(book.invested), "withdrawn": round(book.pool), "withdrawn_total": withdrawn, "refilled_total": refilled, "pool": round(book.pool),
                     "base": round(book.base), "months": months[-24:], "last_day": state.get("last_day") if state else None}}


def add_to_hub(out, root):
    """out['coin']['swap']['ledger'] - the key the screens look up."""
    coin = out.setdefault("coin", {})
    coin.setdefault("swap", {})["ledger"] = ledger_record(root)
    coin["swap"].setdefault("research", {"items": [], "signals": 0, "load_status": "OK", "source": "SWAP_V133"})
    return out
