"""1.6.7 (owner 2026-12-13: "write the plan and give the APK"): the idle-seed FILLER (채움) of 마켓패닉, a fourth sleeve of the ONE account (coin, PAPER only, no real order).

Why (research `SHORT_TERM_SEARCH_20261212.md`, R35 section): 패닉 / 상대 저평가 trade only some times a year, the seed idles in between. 5-minute research over 3 years (20 liquid KRW coins): when BTC fell 2 % or more
within one hour, buying the 3 coins that fell at least as much as BTC and selling at +3 % (24 h time exit, no stop) added +939,609원 to the account of 패닉 + 상대 저평가 (2,000,000원, 200,000원 per buy, 12 open),
2024 +588,143 / 2025 +159,108 / 2026 +192,358원, once a FILL position yields its room to a 패닉 / 상대 저평가 entry (engine `preempt`).

One low-priority daemon thread per process (`start(root)`), public Upbit candles / tickers only, one account state shared with market_panic_v159 through `LOCK` (the state is re-read inside the lock before every write):
* every 5-minute bar (about 8 s after its close): the 5-minute candles of BTC and the 20 coins; the signal of the newest closed bar (engine `fill_signals`); a market BUY at the live price (+0.1 % slippage) of at most
  the 3 deepest coins, when the account has room (`room`: 12 open over all sleeves, one position per coin, cash <= equity, 10 % of the equity per buy) and the signal is at most 2 minutes old;
* every cycle: the exits of the open FILL positions (engine `fill_exit`): a resting +3 % limit sale (fills AT the target), or the market sale (-0.1 %) after 24 hours;
* strategy 'coin/panic' paused -> no new buy (held positions keep their exits).
Failures are counted and swallowed (panic_filler_status.json): nothing may reach another strategy.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
import urllib.parse
from pathlib import Path

import market_panic_engine_v159 as E
import market_panic_ledger_v159 as LG

VERSION = "PANIC_FILLER_V167"
UTC = dt.timezone.utc
UPBIT = "https://api.upbit.com"
BTC = "KRW-BTC"
COINS = ("KRW-0G", "KRW-2Z", "KRW-AHT", "KRW-ALGO", "KRW-API3", "KRW-CKB", "KRW-CYBER", "KRW-ENA", "KRW-ETH", "KRW-FF", "KRW-MMT", "KRW-NEAR", "KRW-ONDO", "KRW-PRL",
         "KRW-SOL", "KRW-WLFI", "KRW-XLM", "KRW-XPL", "KRW-XRP", "KRW-ZETA")
BAR_S = 300
ACT_DELAY_S = 8
MAX_SIGNAL_AGE_S = 120
POLL_S = 10.0
REQUEST_GAP = 0.12
LOCK = threading.RLock()                    # shared with market_panic_v159: ONE writer at a time for the account state
STATUS_FILE = "panic_filler_status.json"
_STATE = {"thread": None, "stop": False}
_LIVE = {}
_CACHE = {"exit_bar": 0, "warned": set(), "warned_at": 0.0}     # not written to the status file


def _f(x, d=None):
    try:
        v = float(x)
        return v if v == v and abs(v) != float("inf") else d
    except (TypeError, ValueError):
        return d


def parse_candles(rows, now_ts, bar_s=BAR_S):
    """Upbit minute candles (newest first) -> {bar_start_epoch: (o, h, l, c)} of the CLOSED bars (start + bar_s <= now)."""
    out = {}
    for r in rows or []:
        try:
            d = dt.datetime.strptime(str(r["candle_date_time_utc"])[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            ts = int(d.timestamp())
            o, h, l, c = (_f(r[k]) for k in ("opening_price", "high_price", "low_price", "trade_price"))
        except (KeyError, ValueError, TypeError):
            continue
        if ts + bar_s > now_ts or None in (o, h, l, c) or min(o, h, l, c) <= 0:
            continue
        out[ts] = (o, h, l, c)
    return out


def pre_crash_btc_rsi(h60_bars, bar_start_ts):
    """0.3.46: Wilder RSI(14) of completed BTC 60m bars that closed strictly at or before the start of the 1-hour crash window ending at bar_start_ts + BAR_S."""
    if not h60_bars or bar_start_ts is None:
        return None
    cutoff_end = int(bar_start_ts) + BAR_S - 3600
    closes = [b[3] for ts, b in sorted(h60_bars.items()) if int(ts) + 3600 <= cutoff_end]
    return E.rsi_wilder(closes, E.FILL_BTC_RSI_PERIOD)


def btc_drop_triggered(candles):
    """True when the newest closed 5m BTC bar fell at least FILL_BTC over 1 hour (avoids fetching 60m candles on quiet bars)."""
    btc = candles.get(BTC) or {}
    if not btc:
        return False
    t = max(btc)
    t0 = t - E.FILL_BARS * BAR_S
    if t0 not in btc or btc[t0][3] <= 0:
        return False
    return (btc[t][3] / btc[t0][3] - 1.0) <= E.FILL_BTC


class Source:
    """The network side, replaceable in tests."""

    def candles(self, market, count, now_ts):
        import upbit_dead_market_v162 as _dead
        time.sleep(REQUEST_GAP)
        q = urllib.parse.urlencode({"market": market, "count": max(1, min(200, int(count)))})
        import market_panic_v159 as MP
        return parse_candles(MP._get(UPBIT + "/v1/candles/minutes/5?" + q), now_ts)

    def btc_60m_candles(self, count, now_ts):
        time.sleep(REQUEST_GAP)
        q = urllib.parse.urlencode({"market": BTC, "count": max(20, min(200, int(count)))})
        import market_panic_v159 as MP
        return parse_candles(MP._get(UPBIT + "/v1/candles/minutes/60?" + q), now_ts, bar_s=3600)

    def prices(self, markets):
        import market_panic_v159 as MP
        return MP.Source().marks(list(markets))


def _status(root, **kw):
    _LIVE.update(kw)
    kw = dict(_LIVE)
    kw.setdefault("version", VERSION)
    try:
        p = Path(root) / "coin" / "panic" / STATUS_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        kw["at"] = int(time.time())
        tmp = str(p) + ".tmp"
        Path(tmp).write_text(json.dumps(kw, ensure_ascii=False), encoding="utf-8")
        Path(tmp).replace(p)
    except OSError:
        pass


def step(root, ledger, src, now_ts, paused=False, warned=()):
    """One cycle. Returns {'signal': ..., 'entries': n, 'exits': n}. Network reads first, the state read-modify-write inside LOCK."""
    now_ts = int(now_ts)
    last_bar = (now_ts - ACT_DELAY_S) // BAR_S * BAR_S - BAR_S      # start of the newest bar that closed at least ACT_DELAY_S ago
    out = {"signal": None, "entries": 0, "exits": 0, "bar": last_bar}
    state0 = ledger.load_state() or E.new_state()
    fills = [p for p in state0.get("open", []) if p.get("sleeve") == "FILL"]
    new_bar = last_bar > int(state0.get("fill_bar") or 0)
    check_exits = bool(fills) and last_bar > int(_CACHE.get("exit_bar") or 0)
    if not new_bar and not check_exits:
        return out
    markets = set()
    if new_bar:
        markets |= {BTC, *COINS}
    for p in fills:
        markets.add(p["market"])
    candles = {}
    for m in sorted(markets):
        need = 14 if m in (BTC, *COINS) and new_bar else 3
        for p in fills:
            if p["market"] == m:
                need = max(need, int((now_ts - int(p.get("entry_at") or now_ts)) // BAR_S) + 3)
        try:
            c = src.candles(m, need, now_ts)
        except Exception:
            c = {}
        if c:
            candles[m] = c
    has_60m_src = hasattr(src, "btc_60m_candles")
    btc_h60 = {}
    if new_bar and has_60m_src and E.FILL_BTC_RSI_MAX is not None and btc_drop_triggered(candles):
        try:
            btc_h60 = src.btc_60m_candles(60, now_ts) or {}
        except Exception:
            btc_h60 = {}
    marks = {}
    try:
        marks = {m: v for m, v in src.prices(set(m for m in markets)).items() if v}
    except Exception:
        marks = {}
    with LOCK:
        _CACHE["exit_bar"] = last_bar
        state = ledger.load_state() or E.new_state()
        ev, times = [], {}
        day = now_ts // 86400
        for pos in [p for p in state["open"] if p.get("sleeve") == "FILL"]:
            bars = candles.get(pos["market"], {})
            hit = E.fill_exit(pos, [(ts, b[1]) for ts, b in bars.items()], now_ts, marks.get(pos["market"]))
            if hit:
                E._close(state, pos, day, hit[0], hit[1], ev)
                times[pos["id"]] = ("exit", now_ts)
                out["exits"] += 1
        if new_bar and last_bar > int(state.get("fill_bar") or 0):
            state["fill_bar"] = last_bar
            closes = {m: {ts: b[3] for ts, b in rows.items()} for m, rows in candles.items() if m in (BTC, *COINS)}
            btc_rsi = pre_crash_btc_rsi(btc_h60, last_bar) if has_60m_src else None
            rsi_missing = has_60m_src and E.FILL_BTC_RSI_MAX is not None and btc_drop_triggered(candles) and btc_rsi is None
            bret, picks, t = E.fill_signals(closes, btc_60m_rsi=btc_rsi)
            if rsi_missing:
                picks = []
            sig_info = {"btc_ret_1h": bret, "bar": t, "picks": [m for _r, m in picks]}
            if btc_rsi is not None:
                sig_info["btc_60m_rsi"] = round(btc_rsi, 2)
                if E.FILL_BTC_RSI_MAX is not None and btc_rsi > E.FILL_BTC_RSI_MAX:
                    sig_info["blocked_by_btc_rsi"] = True
            elif rsi_missing:
                sig_info["blocked_by_btc_rsi"] = "MISSING"
            out["signal"] = sig_info
            fresh = t is not None and t == last_bar and (now_ts - (t + BAR_S)) <= MAX_SIGNAL_AGE_S
            if picks and fresh and not paused:
                for r, m in picks:
                    if m in warned or not marks.get(m):
                        continue
                    ok, cost = E.room(state, "FILL", m)
                    if not ok:
                        continue
                    oid = state["next_id"]
                    state["next_id"] += 1
                    entry = marks[m] * (1.0 + E.FILL_SLIP)
                    target = entry * (1.0 + E.FILL_TARGET)
                    ev.append({"type": "ORDER", "id": oid, "side": "FILL", "market": m, "signal_day": day, "valid_day": day, "limit": target, "rsi": r})
                    pos = E._open_position(state, "FILL", m, day, entry, cost, oid, target, ev, r)
                    pos["entry_at"] = now_ts
                    times[oid] = ("entry", now_ts)
                    out["entries"] += 1
        if ev or new_bar:
            if not ledger.apply(state, ev):
                raise RuntimeError("ledger write failed: " + ledger.last_error)
            for pid, (kind, ts) in times.items():
                ledger.set_times(pid, entry_at=ts if kind == "entry" else None, exit_at=ts if kind == "exit" else None)
    return out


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
                src = Source()
            try:
                import strategy_pause_v0730 as SP
                paused = SP.is_paused("coin", "panic")
            except Exception:
                paused = False
            try:
                import coin_warning_v141 as W
                import market_panic_v159 as MP
                if _warn_due():
                    _CACHE["warned"] = set(W.parse_warned(MP._get(UPBIT + "/v1/market/all?isDetails=true")))
                warned = _CACHE["warned"]
            except Exception:
                warned = _CACHE["warned"]
            r = step(root, ledger, src, time.time(), paused=paused, warned=warned)
            if r["signal"] is not None or r["entries"] or r["exits"]:
                _status(root, ok=True, error="", fails=0, last_step_at=int(time.time()), last_signal=r["signal"], entries=_LIVE.get("entries", 0) + r["entries"], exits=_LIVE.get("exits", 0) + r["exits"])
            fails = 0
            if time.time() - last_alive >= 60.0:
                last_alive = time.time()
                _status(root, alive=True, thread="panic_filler_v167", version=VERSION)
            time.sleep(POLL_S)
        except Exception as exc:                                                # nothing may leave this thread
            fails += 1
            _status(root, ok=False, error=type(exc).__name__ + ": " + str(exc)[:120], fails=fails, alive=True)
            time.sleep(min(30.0 * (2 ** min(fails, 4)), 600.0))


def _warn_due():
    now = time.time()
    if now - float(_CACHE["warned_at"]) >= 3600.0:
        _CACHE["warned_at"] = now
        return True
    return False


def start(root):
    """Idempotent: one daemon thread per process; a thread that has died is started again by the next call."""
    if root is None or (_STATE["thread"] is not None and _STATE["thread"].is_alive()):
        return False
    _STATE["stop"] = False
    t = threading.Thread(target=_loop, args=(root,), name="panic_filler_v167", daemon=True)
    _STATE["thread"] = t
    t.start()
    return True
