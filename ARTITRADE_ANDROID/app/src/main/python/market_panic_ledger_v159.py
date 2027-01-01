"""1.5.9 (owner 2026-12-12): the ledger and the screen record of 마켓패닉 (coin, PAPER). One SQLite file `coin/panic/panic_paper.sqlite3`, ONE writer (the thread of market_panic_v159); readers use their own read-only connection.

The tables and the one-transaction `apply` are those of the 스와핑 ledger (swap_ledger_v133: swap_state / swap_positions / swap_orders / swap_months), only in another file; `side` holds the sleeve (PANIC / REL), `size` the won of the position, `rsi` the research measure
of the signal (5-day return of a PANIC, z-score of a REL). One more table, `mp_bars`, keeps the daily candles read from Upbit (only the missing days are fetched afterwards). Nothing here touches the vendor store, its lock, or another strategy's ledger.
`ledger_record(root)` is the hub record shaped like the other coin ledger records (the same contract as swap_hub_v133); every failure returns an empty record, never an exception into the hub.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path

import market_panic_engine_v159 as E
import swap_ledger_v133 as LG

VERSION = "MARKET_PANIC_LEDGER_V159"
DB_NAME = "panic_paper.sqlite3"
STATUS_FILE = "panic_status.json"
KST = dt.timezone(dt.timedelta(hours=9))
TF = "day"
TITLE = {"PANIC": "마켓패닉(롱)", "REL": "마켓패닉(롱)", "TREND": "마켓패닉(롱)", "FILL": "마켓패닉(채움)"}   # 1.7.2 (owner): only 롱 / 채움; the sleeve stays in `rule` and in the reason
TREND_REASON = {"MARKET_TREND_RSI20_BUY": "마켓패닉 매수 (BTC 하락 + 깊은 눌림)", "MT_TP1": "1차 목표 전량 매도", "MT1118_HOLD_DEADLINE": "48시간 만료", "MT1118_STOP_15PCT": "-15% 손절",
                "NL1120_LOOKBACK_LOW_CLOSE_STOP": "저점 이탈 종가 손절"}
BARS_SCHEMA = """
CREATE TABLE IF NOT EXISTS mp_bars(market TEXT NOT NULL, day INTEGER NOT NULL, o REAL, h REAL, l REAL, c REAL, vol REAL, val REAL, PRIMARY KEY(market, day));
"""


def path_for(root):
    return Path(root) / "coin" / "panic" / DB_NAME


def read_only(root):
    p = path_for(root)
    if not p.exists():
        return None
    cx = sqlite3.connect("file:%s?mode=ro" % p, uri=True, timeout=2.0)
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA busy_timeout=2000")
    return cx


class Ledger(LG.Ledger):
    def __init__(self, root):
        self.path = path_for(root)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.errors = 0
        self.last_error = ""
        self._cx = None
        cx = self._connect()
        cx.executescript(LG.SCHEMA + BARS_SCHEMA)
        have = {r[1] for r in cx.execute("PRAGMA table_info(swap_positions)")}
        for col in ("entry_at", "exit_at"):                                        # 1.6.7: the FILL sleeve trades inside a day: the exact second of its entry / exit (epoch)
            if col not in have:
                try:
                    cx.execute("ALTER TABLE swap_positions ADD COLUMN %s INTEGER" % col)
                except sqlite3.OperationalError as exc:               # 1.6.9: two threads open the ledger at the start (scan + filler): the loser of the race meets "duplicate column name"
                    if "duplicate column" not in str(exc).lower():
                        raise

    def times_missing(self, limit=6):
        """1.7.6: non-FILL positions whose real buy / sell instant is not recorded yet (oldest first) - evidence only."""
        cx = self._connect()
        try:
            rows = cx.execute("SELECT * FROM swap_positions WHERE side<>'FILL' AND (COALESCE(entry_at,0)=0 OR (status='CLOSED' AND COALESCE(exit_at,0)=0)) ORDER BY id LIMIT ?", (int(limit),)).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.Error:
            return []

    def set_times(self, pid, entry_at=None, exit_at=None):
        """Display only: the epoch second of a FILL entry / exit (the day columns keep the UTC day)."""
        cx = self._connect()
        try:
            if entry_at is not None:
                cx.execute("UPDATE swap_positions SET entry_at=? WHERE id=?", (int(entry_at), pid))
            if exit_at is not None:
                cx.execute("UPDATE swap_positions SET exit_at=? WHERE id=?", (int(exit_at), pid))
        except sqlite3.Error as exc:
            self.errors += 1
            self.last_error = type(exc).__name__ + ": " + str(exc)[:100]

    # ---- the candle cache (writer side)
    def bars(self, market):
        rows = self._connect().execute("SELECT day,o,h,l,c,vol,val FROM mp_bars WHERE market=? ORDER BY day", (market,)).fetchall()
        return [tuple(r) for r in rows]

    def save_bars(self, market, rows):
        cx = self._connect()
        try:
            cx.execute("BEGIN IMMEDIATE")
            cx.executemany("INSERT OR REPLACE INTO mp_bars(market,day,o,h,l,c,vol,val) VALUES(?,?,?,?,?,?,?,?)", [(market,) + tuple(r) for r in rows])
            if rows:
                cx.execute("DELETE FROM mp_bars WHERE market=? AND day <= ?", (market, max(r[0] for r in rows) - E.HISTORY_DAYS))
            cx.execute("COMMIT")
            return True
        except sqlite3.Error as exc:
            self.errors += 1
            self.last_error = type(exc).__name__ + ": " + str(exc)[:100]
            try:
                cx.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return False


# ------------------------------------------------------------------ the screen record
def _f(x, d=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def _empty(why):
    return {"schema": "phone-v159", "origin": "phone", "accounts": [], "positions": [], "pending": [], "executions": [], "performance_by_frame": {},
            "realized_pnl": 0, "unrealized_pnl": 0, "total_pnl": 0, "win_rate": None, "positions_count": 0, "pending_count": 0,
            "panic": {"seed": E.SEED, "equity": E.SEED, "cash": E.SEED, "invested": 0, "max_positions": E.CAP},
            "load_diagnostic": {"stage": "PANIC_LEDGER_NOT_READY", "message": why}}


def unrealized(row):
    """What the exit at the last price would book, in won (fee 0.05 % on the sale, the sleeve's slippage), for display only."""
    entry, mark = _f(row["entry"]), _f(row["mark"]) or _f(row["entry"])
    if entry <= 0 or mark <= 0:
        return 0.0
    slip = E.PANIC_SLIP if row["side"] == "PANIC" else (E.FILL_SLIP if row["side"] == "FILL" else E.REL_SLIP)
    qty = _f(row["size"]) * (1.0 - E.FEE) / entry
    return qty * mark * (1.0 - slip) * (1.0 - E.FEE) - _f(row["size"])


def _runtime_status(root):
    try:
        return json.loads((Path(root) / "coin" / "panic" / STATUS_FILE).read_text("utf-8"))
    except Exception:
        return {}


def _iso_epoch(ts):
    return dt.datetime.fromtimestamp(int(ts), KST).isoformat(timespec="seconds")


def _exit_iso(p):
    """1.7.6: a 14-day / 30-day exit is booked at the CLOSE of the exit-day candle = the start of the next day (the label used to be the candle's open)."""
    day = int(p["exit_day"]) + (1 if str(p.get("exit_kind") or "") in ("TIME_14D", "TIME_30D") else 0)
    return LG.day_iso(day)


def _name(market, side):
    # 1.7.0 (owner 2026-12-13): a main-strategy buy carries the MAIN strategy name, a filler buy "채움(메인전략명)"
    return "%s · %s" % (market[4:], TITLE.get(side, "마켓패닉(롱)"))


def ledger_record(root):
    try:
        cx = read_only(root)
        if cx is None:
            rec = _empty("ledger file not created yet")
            rec["panic"]["status"] = _runtime_status(root)
            return rec
        try:
            rec = _build(cx, root)
        finally:
            cx.close()
        rec["panic"]["status"] = _runtime_status(root)
        return rec
    except Exception as exc:
        return _empty(type(exc).__name__ + ": " + str(exc)[:120])


def _build(cx, root=None):
    pos = [dict(r) for r in cx.execute("SELECT * FROM swap_positions ORDER BY id DESC LIMIT 5000")]
    orders = [dict(r) for r in cx.execute("SELECT * FROM swap_orders WHERE status='PENDING' ORDER BY id")]
    st = cx.execute("SELECT value FROM swap_state WHERE key='engine'").fetchone()
    state = json.loads(st["value"]) if st else E.new_state()
    open_rows, unreal, invested = [], 0.0, 0.0
    for p in pos:
        if p["status"] != "OPEN":
            continue
        u = unrealized(p)
        unreal += u
        invested += _f(p["size"])
        entry, mark = _f(p["entry"]), _f(p["mark"]) or _f(p["entry"])
        qty = _f(p["size"]) * (1.0 - E.FEE) / entry if entry > 0 else 0.0
        hold_day = int(p["entry_day"]) + (E.PANIC_DAYS if p["side"] == "PANIC" else E.REL_DAYS)
        what = ("패닉 지정가 · 5일 수익률 %.1f%%" % (100 * _f(p["rsi"]))) if p["side"] == "PANIC" else ("상대 저평가 · BTC 대비 z %.2f" % _f(p["rsi"]))
        fill = p["side"] == "FILL"
        if fill:
            what = "BTC 1시간 급락 때 BTC보다 더 내린 코인(1시간 %.1f%%)" % (100 * _f(p["rsi"]))
        open_rows.append({"id": p["id"], "position_id": p["id"], "position_uid": "PANIC:%d" % p["id"], "source_position_id": p["id"], "tf": TF, "strategy": TF,
                          "market": p["market"], "code": p["market"], "name": _name(p["market"], p["side"]), "ref_at": LG.day_iso(p["signal_day"]), "entry_at": _iso_epoch(p["entry_at"]) if p.get("entry_at") else LG.day_iso(p["entry_day"]),
                          "entry": "%.8g" % entry, "entry_price": entry, "qty0": "%.8g" % qty, "qty": "%.8g" % qty, "peak": "%.8g" % mark, "mark": "%.8g" % mark, "last_price": mark,
                          "mark_at": int(p.get("mark_at") or 0) * 1000, "status": "OPEN", "hold_until": _iso_epoch(int(p["entry_at"]) + E.FILL_HOURS * 3600) if fill and p.get("entry_at") else LG.day_iso(hold_day + 1), "buy_amount": _f(p["size"]), "buy_score": None,
                          "rule": p["side"], "rule_title": TITLE.get(p["side"], p["side"]), "leg_side": p["side"], "short": False, "unrealized_pnl": round(u), "net_pnl": round(u),
                          "entry_reason": ("마켓패닉 · 채움 · %s · 시장가 매수, +3%% 지정가 매도, 24시간 뒤 시장가 정리, 패닉·상대 저평가·트렌드가 자리를 필요로 하면 먼저 정리 (모의 체결, 실주문 아님)" % what) if fill else
                                          ("%s · %s · 기준가 %.8g (모의 체결, 실주문 아님)" % (TITLE.get(p["side"], p["side"]), what, _f(p["limit_price"])))})
    import panic_account_v164 as PA                                    # 1.6.5: sleeve 3 lives in the MarketTrend wallet, its book is read back here
    tb = PA.trend_book(root) if root is not None else {"open": [], "closed": [], "rows": [], "realized": 0}
    for p in tb["open"]:
        u = p["qty"] * p["mark"] * (1.0 - E.FEE) - p["cost_open"]
        unreal += u
        invested += p["cost_open"]
        open_rows.append({"id": 10_000_000 + p["id"], "position_id": 10_000_000 + p["id"], "position_uid": "TREND:%d" % p["id"], "source_position_id": p["id"], "tf": TF, "strategy": TF,
                          "market": p["market"], "code": p["market"], "name": _name(p["market"], "TREND"), "ref_at": p["entry_at"], "entry_at": p["entry_at"], "entry": "%.8g" % p["entry"],
                          "entry_price": p["entry"], "qty0": "%.8g" % p["qty0"], "qty": "%.8g" % p["qty"], "peak": "%.8g" % p["mark"], "mark": "%.8g" % p["mark"], "last_price": p["mark"],
                          "mark_at": 0, "status": "OPEN", "hold_until": p["entry_at"], "buy_amount": round(p["cost_open"]), "buy_score": None, "rule": "TREND", "rule_title": TITLE["TREND"],
                          "leg_side": "TREND", "short": False, "unrealized_pnl": round(u), "net_pnl": round(u),
                          "entry_reason": "마켓패닉 · BTC 하락 + 깊은 눌림 + 72시간 급락일 때만 매수 · 1차 목표 전량 매도 · 48시간 (마켓트렌드 지갑에서 체결, 계좌는 마켓패닉 공용, 모의)"})
    pend_rows = []
    for o in orders:
        pend_rows.append({"id": o["id"], "order_id": o["id"], "market": o["market"], "code": o["market"], "name": _name(o["market"], o["side"]), "tf": TF, "strategy": TF, "side": "BUY",
                          "side_real": "BUY", "leg_side": o["side"], "price": _f(o["limit_price"]), "limit_price": _f(o["limit_price"]), "status": "WAITING",
                          "valid_until": LG.day_iso(o["valid_day"] + 1), "signal_at": LG.day_iso(o["signal_day"]), "rsi": _f(o["rsi"]), "rule_title": TITLE.get(o["side"], o["side"]),
                          "reason": "신호 마감 %s · 5일 수익률 %.1f%% · 다음 날 시가 5%% 아래 지정가 매수 대기 (저가가 0.4%% 더 내려가야 체결)" % (LG.day_iso(o["signal_day"])[:10], 100 * _f(o["rsi"]))})
    ex_rows = []
    for p in pos:
        base = {"position_id": p["id"], "tf": TF, "rule": p["side"], "rule_title": TITLE.get(p["side"], p["side"]), "market": p["market"], "code": p["market"], "strategy": TF,
                "name": _name(p["market"], p["side"]), "position_uid": "PANIC:%d" % p["id"], "leg_side": p["side"], "buy_score": None}
        entry = _f(p["entry"], 1.0) or 1.0
        ex_rows.append(dict(base, id=2 * p["id"], event_key="OPEN:%d" % p["id"], at=_iso_epoch(p["entry_at"]) if p.get("entry_at") else LG.day_iso(p["entry_day"]), side="BUY", side_real="BUY", qty="%.8g" % (_f(p["size"]) / entry),
                            price="%.8g" % entry, fees=0, tax=0, net_pnl=0, net_profit=0,
                            reason="채움 시장가 매수" if p["side"] == "FILL" else ("패닉 지정가 체결" if p["side"] == "PANIC" else "다음 날 시가 매수"), buy_amount=_f(p["size"])))
        if p["status"] == "CLOSED":
            ex_rows.append(dict(base, id=2 * p["id"] + 1, event_key="SALE:%d" % p["id"], at=_iso_epoch(p["exit_at"]) if p.get("exit_at") else _exit_iso(p), side="SELL", side_real="SELL", qty="%.8g" % (_f(p["size"]) / entry),
                                price="%.8g" % _f(p["exit_price"]), fees=0, tax=0, net_pnl=int(p["net_krw"] or 0), net_profit=int(p["net_krw"] or 0),
                                reason={"MANUAL": "강제매도(사용자 확인, 가상계좌 시장가)", "TRAIL": "+20% 도달 뒤 고점 대비 2% 하락", "STOP_20": "-20% 손절", "TIME_14D": "14일째 종가", "TIME_30D": "30일째 종가", "TP": "+3% 지정가 매도 체결", "TIME_24H": "24시간 경과 시장가 정리",
                                    "YIELD": "패닉·상대 저평가·트렌드에 자리를 내주려고 시장가 정리"}.get(p["exit_kind"], p["exit_kind"])))
    for r in tb["rows"]:
        sell = str(r["side"]).upper() == "SELL"
        ex_rows.append({"id": 20_000_000 + int(r["id"]), "event_key": "TREND:%d" % int(r["id"]), "position_id": 10_000_000 + int(r["position_id"]), "tf": TF, "rule": "TREND", "rule_title": TITLE["TREND"],
                        "market": r["symbol"], "code": r["symbol"], "strategy": TF, "name": _name(r["symbol"], "TREND"), "position_uid": "TREND:%d" % int(r["position_id"]), "leg_side": "TREND",
                        "buy_score": None, "at": r["at"], "side": "SELL" if sell else "BUY", "side_real": "SELL" if sell else "BUY", "qty": "%.8g" % _f(r["qty"]), "price": "%.8g" % _f(r["price"]),
                        "fees": _f(r["fees"]), "tax": _f(r["tax"]), "net_pnl": int(_f(r["net_pnl"])), "net_profit": int(_f(r["net_pnl"])),
                        "reason": TREND_REASON.get(str(r["reason"]), str(r["reason"])), "buy_amount": round(_f(r["qty"]) * _f(r["price"])) if not sell else 0})
    ex_rows.sort(key=lambda e: e["id"], reverse=True)
    closed = [p for p in pos if p["status"] == "CLOSED"]
    wins = sum(1 for p in closed if (p["net_krw"] or 0) > 0) + sum(1 for p in tb["closed"] if p["pnl"] > 0)
    realized = sum(int(p["net_krw"] or 0) for p in closed) + int(tb["realized"])
    bought = len(pos) + len(tb["open"]) + len(tb["closed"])
    closed = list(closed) + list(tb["closed"])
    seed = int(state.get("seed", E.SEED))
    equity = seed + realized
    acct = {"tf": TF, "cash": round(equity - invested), "seed": seed, "realized_pnl": realized, "unrealized_pnl": round(unreal), "max_positions": E.CAP}
    perf = {TF: {"realized_won": realized, "holding_won": round(unreal), "total_trades": bought, "bought_count": bought, "open_count": len(open_rows), "closed_count": len(closed),
                 "pending_count": len(pend_rows), "win_rate": (100.0 * wins / len(closed)) if closed else None}}
    return {"schema": "phone-v159", "origin": "phone", "accounts": [acct], "positions": open_rows, "pending": pend_rows, "executions": ex_rows, "performance_by_frame": perf,
            "realized_pnl": realized, "unrealized_pnl": round(unreal), "total_pnl": realized + round(unreal), "win_rate": (100.0 * wins / len(closed)) if closed else None,
            "positions_count": len(open_rows), "pending_count": len(pend_rows),
            "panic": {"seed": seed, "equity": round(equity + unreal), "cash": round(equity - invested), "invested": round(invested), "max_positions": E.CAP,
                      "trend_open": len(tb["open"]), "trend_realized": int(tb["realized"]),
                      "sizes": dict(E.SIZE), "last_day": state.get("last_day")}}


def add_to_hub(out, root):
    """out['coin']['panic']['ledger'] - the key the screens look up."""
    coin = out.setdefault("coin", {})
    coin.setdefault("panic", {})["ledger"] = ledger_record(root)
    coin["panic"].setdefault("research", {"items": [], "signals": 0, "load_status": "OK", "source": "MARKET_PANIC_V159"})
    return out
