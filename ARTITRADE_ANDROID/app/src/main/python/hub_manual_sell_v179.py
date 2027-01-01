"""1.8.0 (owner 2026-12-13): the user-confirmed PAPER sale ('강제매도') of a 스와핑 / 마켓패닉 holding.

Same contract as the other strategies: the whole holding is sold at the REAL current book (Upbit best bid / Bybit last), a market sale (R35: market slippage applies), recorded in the strategy's own ledger as
kind MANUAL with the real instant; no real order exists (this APK never sends one). Only the whole position can be sold (these accounts hold whole positions); the position must still be OPEN and the same
size the screen showed. One writer at a time: the same lock as the daily scan and the filler.
"""
from __future__ import annotations
import json
import time
import urllib.request

KIND = "MANUAL"


def _get(url, timeout=3.0):
    req = urllib.request.Request(url, headers={"User-Agent": "ARTITRADE-paper-manual/1.8.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def upbit_bid(market, get=_get):
    """Fresh best bid of ONE public Upbit order book (no cached or candle price is ever substituted)."""
    obj = get("https://api.upbit.com/v1/orderbook?markets=%s&count=1" % market)
    if not isinstance(obj, list) or len(obj) != 1 or obj[0].get("market") != market:
        raise ValueError("ORDERBOOK_RESPONSE_MARKET")
    age = time.time() - int(obj[0].get("timestamp", 0)) / 1000.0
    if not -0.5 <= age <= 5.0:
        raise ValueError("ORDERBOOK_EXCHANGE_TIMESTAMP_STALE")
    bid = float(obj[0]["orderbook_units"][0]["bid_price"])
    if bid <= 0:
        raise ValueError("ORDERBOOK_TOP_LEVEL_MISSING")
    return bid


def sell_swap(root, position_id, expected_size, bid_of=upbit_bid, short_last=None, now=None):
    import swap_engine_v133 as E
    import swap_filler_v168 as SF
    import swap_ledger_v133 as LG
    now = int(now or time.time())
    ledger = LG.Ledger(root)
    with SF.LOCK:
        state = ledger.load_state()
        if not state:
            raise ValueError("SWAP_LEDGER_NOT_READY")
        book = E.Book(state=state["book"])
        pos = next((p for p in book.open if int(p["id"]) == int(position_id)), None)
        if pos is None:
            raise ValueError("SWAP_POSITION_NOT_OPEN")
        if expected_size and abs(float(pos.get("size") or 0) - float(expected_size)) > 1.0 and abs(float(pos.get("size") or 0) / max(float(pos.get("entry") or 1), 1e-12) - float(expected_size)) > 1e-6 * max(1.0, float(expected_size)):
            raise ValueError("SWAP_SIZE_CHANGED_RECONFIRM")
        fund = 0.0
        if pos["side"] == "SHORT":
            import swap_v133 as S
            src = S.Source()
            last = (short_last or (lambda m: src.marks([], [S.perp_symbol(m)]).get("BYBIT:" + S.perp_symbol(m))))(pos["market"])
            if not last:
                raise ValueError("FRESH_PERP_PRICE_MISSING")
            price = float(last)
            try:
                t_in = int(pos.get("entry_at") or E._ts(pos["entry_day"], 43200))
                fund = S.funding_pct(src.funding_history(S.perp_symbol(pos["market"]), t_in, now), t_in, now)
            except Exception:
                row_f = ledger._connect().execute("SELECT funding_pct FROM swap_positions WHERE id=?", (int(pos["id"]),)).fetchone()
                fund = float((row_f["funding_pct"] if row_f else 0.0) or 0.0)
            pct = E.net_percent("SHORT", pos["entry"], price, pos.get("spread", E.DEFAULT_SPREAD), fund)
        else:
            price = bid_of(pos["market"]) * (1.0 - E.FILL_SLIP)
            pct = E.fill_net_pct(pos["entry"], price) if pos["side"] == E.FILL else E.net_percent(pos["side"], pos["entry"], price, pos.get("spread", E.DEFAULT_SPREAD), 0.0)
        pnl = book.close(pos["id"], pct)
        state["book"] = book.to_dict()
        ev = [{"type": "EXIT", "id": pos["id"], "side": pos["side"], "market": pos["market"], "day": now // 86400, "price": price, "kind": KIND, "net_pct": round(pct, 4), "pnl": round(pnl),
               "funding_pct": round(fund, 4), "late": False, "cash": round(book.cash)}]
        if not ledger.apply(state, ev):
            raise ValueError("SWAP_LEDGER_WRITE_FAILED")
        ledger.set_times(pos["id"], exit_at=now)
    return {"status": "FILLED", "price": price, "qty": pos["size"], "net_pct": round(pct, 4), "funding_pct": round(fund, 4), "pnl": round(pnl), "kind": KIND}


def sell_panic(root, position_id, expected_size, bid_of=upbit_bid, now=None):
    import market_panic_engine_v159 as E
    import market_panic_ledger_v159 as LG
    import panic_filler_v167 as PF
    now = int(now or time.time())
    ledger = LG.Ledger(root)
    with PF.LOCK:
        state = ledger.load_state()
        if not state:
            raise ValueError("PANIC_LEDGER_NOT_READY")
        pos = next((p for p in state["open"] if int(p["id"]) == int(position_id)), None)
        if pos is None:
            raise ValueError("PANIC_POSITION_NOT_OPEN")
        price = bid_of(pos["market"]) * (1.0 - E.FILL_SLIP)
        ev = []
        E._close(state, pos, now // 86400, price, KIND, ev)
        if not ledger.apply(state, ev):
            raise ValueError("PANIC_LEDGER_WRITE_FAILED")
        ledger.set_times(pos["id"], exit_at=now)
    return {"status": "FILLED", "price": price, "qty": pos.get("qty"), "net_pct": round(ev[0]["net_pct"], 4), "pnl": ev[0]["pnl"], "kind": KIND}


def perform(root, strategy, position_id, expected_qty):
    if strategy == "swap":
        return sell_swap(root, position_id, None)
    if strategy == "panic":
        return sell_panic(root, position_id, None)
    if strategy == "unified":
        import unified_v042 as U
        return U.manual_sell(root, position_id, upbit_bid)
    raise ValueError("STRATEGY_MANUAL_SELL_NOT_YET_SUPPORTED")
