"""1.6.8 (owner 2026-12-13: "change candidate 4 to RSI(2) <= 10, put 채움 in with it and give me the APK"): the idle-seed FILLER (채움) of the 스와핑 account, PAPER only (R28).

Same rule as the 채움 sleeve of 마켓패닉 (panic_filler_v167 / market_panic_engine_v159.fill_signals + fill_exit): when BTC fell 2 % or more within one hour, the 3 coins (of the 20 liquid KRW coins) that fell
at least as much as BTC and fell deepest are bought at the market (+0.1 % slippage) at the close of a 5-minute bar; the +3 % sale is a resting LIMIT sale (fills AT the target, R35); 24 hours later a market sale
(-0.1 %); no stop. What is different here is the ACCOUNT: the positions live in the engine state of the 스와핑 account (`state['book']`), one fixed size of 20 % of the SEED (400,000원), they take one of its
5 slots and its cash, and `swap_engine_v133._yield_fill` sells the worst-marked one at the market whenever a LONG / FLUSH / SHORT entry needs the slot, the coin or the cash.
Research (SHORT_TERM_SEARCH_20261212.md, 2024-01 .. 2026-12-11, 2,000,000원, 스와핑 legs compounding, 채움 fixed, long + short legs, yielding, 5 slots): 스와핑 +8,831,677원 -> +14,204,820원 with the filler
(후보4 RSI < 20); with RSI <= 10 +15,686,586원 -> +23,865,729원 (without the monthly 20 % withdrawal). Upper bounds: compounding grows one buy to millions of won.

One low-priority daemon thread (`start(root)`), public Upbit candles / tickers only, no key, no order; the engine state is read-modify-written inside `LOCK`, shared with swap_v133.run_days (which re-reads it
inside the lock). Failures are counted and swallowed (swap_filler_status.json).
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import market_panic_engine_v159 as PE
import panic_filler_v167 as PF
import swap_engine_v133 as E
import swap_ledger_v133 as LG

VERSION = "SWAP_FILLER_V168"
STATUS_FILE = "swap_filler_status.json"
POLL_S = 10.0
LOCK = threading.RLock()                    # shared with swap_v133: ONE writer at a time for the account state
_STATE = {"thread": None, "stop": False}
_LIVE = {}
_CACHE = {"exit_bar": 0, "warned": set(), "warned_at": 0.0}


def fixed_size(book):
    """20 % of the account SEED, not of the growing equity (owner: 채움 fixed, 스와핑 compounding)."""
    return E.FRACTION * book.seed


def _status(root, **kw):
    _LIVE.update(kw)
    kw = dict(_LIVE)
    kw.setdefault("version", VERSION)
    try:
        p = Path(root) / "coin" / "swap" / STATUS_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        kw["at"] = int(time.time())
        tmp = str(p) + ".tmp"
        Path(tmp).write_text(json.dumps(kw, ensure_ascii=False), encoding="utf-8")
        Path(tmp).replace(p)
    except OSError:
        pass


def step(root, ledger, src, now_ts, paused=False, warned=()):
    """One cycle: the exits of the open FILL positions, then (once per closed 5-minute bar) the entries. Returns {'signal', 'entries', 'exits', 'bar'}."""
    now_ts = int(now_ts)
    last_bar = (now_ts - PF.ACT_DELAY_S) // PF.BAR_S * PF.BAR_S - PF.BAR_S
    out = {"signal": None, "entries": 0, "exits": 0, "bar": last_bar}
    state0 = ledger.load_state() or E.new_state()
    fills = [p for p in state0["book"].get("open", []) if p.get("side") == E.FILL]
    new_bar = last_bar > int(state0.get("fill_bar") or 0)
    check_exits = bool(fills) and last_bar > int(_CACHE.get("exit_bar") or 0)
    if not new_bar and not check_exits:
        return out
    markets = set()
    if new_bar:
        markets |= {PF.BTC, *PF.COINS}
    for p in fills:
        markets.add(p["market"])
    candles = {}
    for m in sorted(markets):
        need = 14 if new_bar and m in (PF.BTC, *PF.COINS) else 3
        for p in fills:
            if p["market"] == m:
                need = max(need, int((now_ts - int(p.get("entry_at") or now_ts)) // PF.BAR_S) + 3)
        try:
            c = src.candles(m, need, now_ts)
        except Exception:
            c = {}
        if c:
            candles[m] = c
    has_60m_src = hasattr(src, "btc_60m_candles")
    btc_h60 = {}
    if new_bar and has_60m_src and PE.FILL_BTC_RSI_MAX is not None and PF.btc_drop_triggered(candles):
        try:
            btc_h60 = src.btc_60m_candles(60, now_ts) or {}
        except Exception:
            btc_h60 = {}
    try:
        marks = {m: v for m, v in src.prices(set(markets)).items() if v}
    except Exception:
        marks = {}
    with LOCK:
        _CACHE["exit_bar"] = last_bar
        state = ledger.load_state() or E.new_state()
        book = E.Book(state=state["book"])
        ev, times = [], {}
        day = now_ts // 86400
        for pos in [p for p in book.open if p["side"] == E.FILL]:
            bars = candles.get(pos["market"], {})
            hit = PE.fill_exit(pos, [(ts, b[1]) for ts, b in bars.items()], now_ts, marks.get(pos["market"]))
            if hit:
                pct = E.fill_net_pct(pos["entry"], hit[0])
                pnl = book.close(pos["id"], pct)
                ev.append({"type": "EXIT", "id": pos["id"], "side": E.FILL, "market": pos["market"], "day": day, "price": hit[0], "kind": hit[1], "net_pct": round(pct, 4), "pnl": round(pnl),
                           "funding_pct": 0.0, "late": False, "cash": round(book.cash)})
                times[pos["id"]] = ("exit", now_ts)
                out["exits"] += 1
        if new_bar and last_bar > int(state.get("fill_bar") or 0):
            state["fill_bar"] = last_bar
            closes = {m: {ts: b[3] for ts, b in rows.items()} for m, rows in candles.items() if m in (PF.BTC, *PF.COINS)}
            btc_rsi = PF.pre_crash_btc_rsi(btc_h60, last_bar) if has_60m_src else None
            rsi_missing = has_60m_src and PE.FILL_BTC_RSI_MAX is not None and PF.btc_drop_triggered(candles) and btc_rsi is None
            bret, picks, t = PE.fill_signals(closes, btc_60m_rsi=btc_rsi)
            if rsi_missing:
                picks = []
            sig_info = {"btc_ret_1h": bret, "bar": t, "picks": [m for _r, m in picks]}
            if btc_rsi is not None:
                sig_info["btc_60m_rsi"] = round(btc_rsi, 2)
                if PE.FILL_BTC_RSI_MAX is not None and btc_rsi > PE.FILL_BTC_RSI_MAX:
                    sig_info["blocked_by_btc_rsi"] = True
            elif rsi_missing:
                sig_info["blocked_by_btc_rsi"] = "MISSING"
            out["signal"] = sig_info
            fresh = t is not None and t == last_bar and (now_ts - (t + PF.BAR_S)) <= PF.MAX_SIGNAL_AGE_S
            if picks and fresh and not paused:
                size = fixed_size(book)
                for r, m in picks:
                    if m in warned or not marks.get(m):
                        continue
                    if len(book.open) >= E.SLOTS or any(p["market"] == m for p in book.open) or book.cash < size - 1e-6 or size < E.MIN_ORDER_KRW:
                        continue
                    oid = state["next_id"]
                    state["next_id"] += 1
                    entry = marks[m] * (1.0 + E.FILL_SLIP)
                    target = entry * (1.0 + PE.FILL_TARGET)
                    pos = {"id": oid, "market": m, "side": E.FILL, "entry": entry, "entry_day": day, "signal_day": day, "limit": target, "rsi": r, "spread": 0.0, "last_seen_day": day,
                           "last_close": entry, "entry_at": now_ts, "size": size}
                    book.cash -= size
                    book.invested += size
                    book.open.append(pos)
                    ev.append({"type": "ORDER", "id": oid, "side": E.FILL, "market": m, "signal_day": day, "valid_day": day, "limit": target, "rsi": r})
                    ev.append({"type": "ENTRY", "id": oid, "side": E.FILL, "market": m, "day": day, "price": entry, "size": round(size), "limit": target, "rsi": r})
                    times[oid] = ("entry", now_ts)
                    out["entries"] += 1
        state["book"] = book.to_dict()
        if ev or new_bar:
            if not ledger.apply(state, ev):
                raise RuntimeError("ledger write failed: " + ledger.last_error)
            for pid, (kind, ts) in times.items():
                ledger.set_times(pid, entry_at=ts if kind == "entry" else None, exit_at=ts if kind == "exit" else None)
    return out


def _warn_due():
    now = time.time()
    if now - float(_CACHE["warned_at"]) >= 3600.0:
        _CACHE["warned_at"] = now
        return True
    return False


def _loop(root):
    ledger = None
    src = None
    fails = 0
    last_alive = 0.0
    while not _STATE["stop"]:
        try:
            if ledger is None:
                ledger = LG.Ledger(root)
            if src is None:
                src = PF.Source()
            try:
                import strategy_pause_v0730 as SP
                paused = SP.is_paused("coin", "swap")
            except Exception:
                paused = False
            try:
                import coin_warning_v141 as W
                import market_panic_v159 as MP
                if _warn_due():
                    _CACHE["warned"] = set(W.parse_warned(MP._get(PF.UPBIT + "/v1/market/all?isDetails=true")))
                warned = _CACHE["warned"]
            except Exception:
                warned = _CACHE["warned"]
            r = step(root, ledger, src, time.time(), paused=paused, warned=warned)
            if r["signal"] is not None or r["entries"] or r["exits"]:
                _status(root, ok=True, error="", fails=0, last_step_at=int(time.time()), last_signal=r["signal"], entries=_LIVE.get("entries", 0) + r["entries"], exits=_LIVE.get("exits", 0) + r["exits"])
            fails = 0
            if time.time() - last_alive >= 60.0:
                last_alive = time.time()
                _status(root, alive=True, thread="swap_filler_v168", version=VERSION)
            time.sleep(POLL_S)
        except Exception as exc:                                                # nothing may leave this thread
            fails += 1
            _status(root, ok=False, error=type(exc).__name__ + ": " + str(exc)[:120], fails=fails, alive=True)
            time.sleep(min(30.0 * (2 ** min(fails, 4)), 600.0))


def start(root):
    """Idempotent: one daemon thread per process; a thread that has died is started again by the next call."""
    if root is None or (_STATE["thread"] is not None and _STATE["thread"].is_alive()):
        return False
    _STATE["stop"] = False
    t = threading.Thread(target=_loop, args=(root,), name="swap_filler_v168", daemon=True)
    _STATE["thread"] = t
    t.start()
    return True
