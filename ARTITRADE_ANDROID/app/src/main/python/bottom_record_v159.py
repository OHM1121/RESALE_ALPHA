"""1.5.9 (owner 2026-12-12): RECORD-ONLY log of what market participants see around a low ("진짜 저점").

Why: the research could rebuild prices, volume and funding from the exchanges afterwards, but NOT the things that are gone a moment later - the order-book depth, who hit the market in the last
trades, the open interest and long/short ratio of that hour, the Fear & Greed value of that day, the breadth of the universe (coins that were delisted later vanish from every later study).
This module writes exactly those into one small SQLite file so a later study can label every row with the price that FOLLOWED it (research only: nothing here is read by any trading decision).

One low-priority daemon thread (`start(root)`), public read-only endpoints only (Upbit, Bybit, alternative.me), no key, no order, no lock of any other strategy:
* every 60 s the BTC price is kept in memory (1 request) to see a fast fall; every 3600 s a full snapshot is written; while BTC is falling fast (1 h <= -2 % or 24 h <= -5 %) a snapshot every 600 s;
* once per closed UTC day (09:00 KST + 4 min) a daily snapshot: BTC daily-candle features (returns, distance to the 50/200-day mean, drawdown from the 90-day high, volume ratio, RSI, share of the last 90
  days of volume traded above the close) and the breadth of the 60 most traded KRW coins (share down 20 % in 5 days, at a 90-day low, below the 200-day mean, mean 5-day return).
Failures are counted and swallowed: a failed request leaves its fields empty (None) and never reaches another strategy. Size: about 25 rows a day, ~0.6 KB each.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

VERSION = "BOTTOM_RECORD_V159"
UTC = dt.timezone.utc
UPBIT = "https://api.upbit.com"
BYBIT = "https://api.bybit.com"
FNG = "https://api.alternative.me/fng/?limit=1"
DB_DIR = ("coin", "bottom")
DB_FILE = "bottom_record.sqlite3"
STATUS_FILE = "bottom_status.json"
POLL_S = 60.0
SNAP_EVERY_S = 3600.0
EVENT_EVERY_S = 600.0
EVENT_1H = -0.02
EVENT_24H = -0.05
DAILY_DELAY_S = 240
UNIVERSE_N = 60
REQUEST_GAP = 0.165
NOT_TRADED_BASES = ("USDT", "USDC", "USDE", "DAI", "TUSD", "FDUSD")
_STATE = {"thread": None, "stop": False, "root": None}
_LIVE = {}


class FetchError(RuntimeError):
    pass


def _get(url, timeout=12.0):
    req = urllib.request.Request(url, headers={"User-Agent": "ARTITRADE-bottom-record/1.5.9", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise FetchError(type(exc).__name__ + ": " + str(exc)[:100]) from exc


def _f(x, default=None):
    try:
        v = float(x)
        return v if v == v and abs(v) != float("inf") else default
    except (TypeError, ValueError):
        return default


def _r(x, nd=6):
    return None if x is None else round(x, nd)


# ------------------------------------------------------------------ pure parsers / features (tested)
def book_depth(book, levels=5):
    """Order-book pressure of an Upbit book: total bid/ask size of all 15 levels, of the best `levels`, and their ratios (bid / ask: > 1 = more resting buyers)."""
    try:
        units = book["orderbook_units"]
        bid = [float(u["bid_size"]) for u in units]
        ask = [float(u["ask_size"]) for u in units]
        b1, a1 = float(units[0]["bid_price"]), float(units[0]["ask_price"])
    except (KeyError, IndexError, TypeError, ValueError):
        return {}
    bs, as_ = sum(bid), sum(ask)
    bn, an = sum(bid[:levels]), sum(ask[:levels])
    return {"bid_size_all": _r(bs), "ask_size_all": _r(as_), "depth_ratio_all": _r(bs / as_) if as_ > 0 else None,
            "depth_ratio_top": _r(bn / an) if an > 0 else None, "spread_pct": _r(100.0 * (a1 - b1) / ((a1 + b1) / 2.0)) if b1 > 0 and a1 >= b1 else None}


def trade_flow(ticks):
    """The last trades of Upbit (`trades/ticks`): share of the volume that bought at the ask (taker buy) and the number of trades. `ask_bid` BID = a taker BUY, ASK = a taker SELL."""
    buy = sell = 0.0
    n = 0
    for t in ticks or []:
        v = _f(t.get("trade_volume"))
        side = str(t.get("ask_bid", "")).upper()
        if v is None or side not in ("ASK", "BID"):
            continue
        n += 1
        if side == "BID":
            buy += v
        else:
            sell += v
    tot = buy + sell
    return {"taker_buy_share": _r(buy / tot) if tot > 0 else None, "trades_n": n}


def rsi(closes, n=14):
    if len(closes) < n + 1:
        return None
    gain = loss = 0.0
    for i in range(len(closes) - n, len(closes)):
        d = closes[i] - closes[i - 1]
        gain += max(d, 0.0)
        loss += max(-d, 0.0)
    if loss == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + gain / loss)


def parse_days(rows, today):
    """Upbit daily candles (newest first) -> [(day, o, h, l, c, volume, value)] ascending, CLOSED days only."""
    out = []
    for r in rows or []:
        try:
            d = dt.datetime.strptime(str(r["candle_date_time_utc"])[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            day = int(d.timestamp() // 86400)
            o, h, l, c = (_f(r[k]) for k in ("opening_price", "high_price", "low_price", "trade_price"))
            vol, val = _f(r.get("candle_acc_trade_volume"), 0.0), _f(r.get("candle_acc_trade_price"), 0.0)
        except (KeyError, ValueError, TypeError):
            continue
        if day >= today or None in (o, h, l, c) or min(o, h, l, c) <= 0 or h < l:
            continue
        out.append((day, o, h, l, c, vol, val))
    out.sort()
    return out


def daily_features(rows):
    """Features of ONE coin from its closed daily candles (>= 22 needed): returns, distance to the 50/200-day mean, drawdown from the 90-day high, volume ratio, RSI(14), overhead volume share."""
    if len(rows) < 22:
        return {}
    c = [x[4] for x in rows]
    last = c[-1]
    f = {"close": _r(last, 4), "ret_1d": _r(last / c[-2] - 1.0), "ret_5d": _r(last / c[-6] - 1.0) if len(c) >= 6 else None,
         "ret_7d": _r(last / c[-8] - 1.0) if len(c) >= 8 else None, "ret_30d": _r(last / c[-31] - 1.0) if len(c) >= 31 else None}
    if len(c) >= 50:
        f["vs_ma50"] = _r(last / (sum(c[-50:]) / 50.0) - 1.0)
    if len(c) >= 200:
        f["vs_ma200"] = _r(last / (sum(c[-200:]) / 200.0) - 1.0)
    hi90 = max(x[2] for x in rows[-90:])
    lo90 = min(x[3] for x in rows[-90:])
    f["dd_90d_high"] = _r(last / hi90 - 1.0)
    f["above_90d_low"] = _r(last / lo90 - 1.0)
    vals = [x[6] for x in rows]
    base = sum(vals[-21:-1]) / 20.0
    f["value_ratio_20d"] = _r(vals[-1] / base) if base > 0 else None
    f["rsi14"] = _r(rsi(c), 2)
    seg = rows[-90:]
    tot = sum(x[5] for x in seg)
    over = sum(x[5] for x in seg if (x[2] + x[3] + x[4]) / 3.0 > last)
    f["overhead_volume_share_90d"] = _r(over / tot) if tot > 0 else None
    return f


def breadth(rows_by_market):
    """Share of the universe that fell 20 % in 5 days / sits at a 90-day low / is under its 200-day mean, and the mean 5-day return. Only coins with >= 30 closed days count."""
    n = d20 = low90 = ma200 = m200 = 0
    ret5 = []
    for rows in rows_by_market.values():
        if len(rows) < 30:
            continue
        c = [x[4] for x in rows]
        n += 1
        r5 = c[-1] / c[-6] - 1.0
        ret5.append(r5)
        if r5 <= -0.20:
            d20 += 1
        if c[-1] <= min(x[3] for x in rows[-90:]) * 1.02:
            low90 += 1
        if len(c) >= 200:
            m200 += 1
            if c[-1] < sum(c[-200:]) / 200.0:
                ma200 += 1
    if n == 0:
        return {}
    return {"coins": n, "share_down20_5d": _r(d20 / n), "share_at_90d_low": _r(low90 / n), "share_below_ma200": _r(ma200 / m200) if m200 else None,
            "mean_ret_5d": _r(sum(ret5) / len(ret5))}


def kimchi(btc_krw, usdt_krw, btc_usdt):
    """Upbit BTC price against the Bybit BTCUSDT price converted by the Upbit USDT price: > 0 = Korean buyers pay more."""
    if not (btc_krw and usdt_krw and btc_usdt) or btc_usdt <= 0 or usdt_krw <= 0:
        return None
    return _r(btc_krw / (btc_usdt * usdt_krw) - 1.0)


def parse_fng(obj):
    try:
        row = (obj.get("data") or [])[0]
        return {"fng": int(row["value"]), "fng_class": str(row.get("value_classification", ""))}
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return {}


def parse_bybit_ticker(obj):
    try:
        t = ((obj.get("result") or {}).get("list") or [])[0]
        return {"perp_last": _f(t.get("lastPrice")), "perp_mark": _f(t.get("markPrice")), "perp_index": _f(t.get("indexPrice")),
                "funding": _f(t.get("fundingRate")), "oi_value": _f(t.get("openInterestValue")), "perp_turnover_24h": _f(t.get("turnover24h")),
                "perp_ret_24h": _f(t.get("price24hPcnt"))}
    except (AttributeError, IndexError, TypeError):
        return {}


def oi_change(obj):
    """Open-interest change over the last 24 hourly points of Bybit `open-interest` (newest first)."""
    try:
        rows = [float(r["openInterest"]) for r in (obj.get("result") or {}).get("list") or []]
        if len(rows) >= 25 and rows[24] > 0:
            return {"oi_chg_24h": _r(rows[0] / rows[24] - 1.0)}
        if len(rows) >= 2 and rows[-1] > 0:
            return {"oi_chg_window": _r(rows[0] / rows[-1] - 1.0), "oi_points": len(rows)}
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    return {}


def parse_ls_ratio(obj):
    try:
        t = ((obj.get("result") or {}).get("list") or [])[0]
        b, s = float(t["buyRatio"]), float(t["sellRatio"])
        return {"long_account_share": _r(b), "short_account_share": _r(s), "ls_ratio": _r(b / s) if s > 0 else None}
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return {}


def fast_fall(history, now_price, now_ts, change_24h):
    """True while BTC is falling fast: 1 h change <= -2 % (against the oldest point 55-70 min old) or the 24 h change <= -5 %."""
    if change_24h is not None and change_24h <= EVENT_24H:
        return True
    ref = None
    for ts, px in history:
        if 3300 <= now_ts - ts <= 4200:
            ref = px
            break
    return bool(ref and now_price and now_price / ref - 1.0 <= EVENT_1H)


# ------------------------------------------------------------------ the store (single writer)
class Store:
    def __init__(self, root):
        d = Path(root).joinpath(*DB_DIR)
        d.mkdir(parents=True, exist_ok=True)
        self.path = d / DB_FILE
        self.db = sqlite3.connect(str(self.path), timeout=10.0)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS snapshots (at INTEGER NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (at, kind))")
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
        self.db.commit()

    def add(self, at, kind, data):
        self.db.execute("INSERT OR REPLACE INTO snapshots (at, kind, data) VALUES (?,?,?)", (int(at), kind, json.dumps(data, ensure_ascii=False, separators=(",", ":"))))
        self.db.commit()

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]

    def last_day(self):
        row = self.db.execute("SELECT v FROM meta WHERE k='last_daily_day'").fetchone()
        return int(row[0]) if row else None

    def set_last_day(self, day):
        self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('last_daily_day', ?)", (str(int(day)),))
        self.db.commit()

    def close(self):
        try:
            self.db.close()
        except sqlite3.Error:
            pass


# ------------------------------------------------------------------ the network side (replaceable in tests)
class Source:
    def upbit_ticker(self, markets):
        time.sleep(REQUEST_GAP)
        return {t["market"]: t for t in _get(UPBIT + "/v1/ticker?markets=" + ",".join(markets))}

    def upbit_book(self, market):
        time.sleep(REQUEST_GAP)
        rows = _get(UPBIT + "/v1/orderbook?markets=" + market)
        return rows[0] if rows else {}

    def upbit_ticks(self, market, count=200):
        time.sleep(REQUEST_GAP)
        return _get(UPBIT + "/v1/trades/ticks?" + urllib.parse.urlencode({"market": market, "count": count}))

    def upbit_days(self, market, count=200):
        time.sleep(REQUEST_GAP)
        return _get(UPBIT + "/v1/candles/days?" + urllib.parse.urlencode({"market": market, "count": count}))

    def universe(self, n=UNIVERSE_N):
        markets = _get(UPBIT + "/v1/market/all?isDetails=false")
        names = [m["market"] for m in markets if str(m.get("market", "")).startswith("KRW-") and str(m["market"])[4:] not in NOT_TRADED_BASES]
        rows = []
        for i in range(0, len(names), 100):
            time.sleep(REQUEST_GAP)
            for t in _get(UPBIT + "/v1/ticker?markets=" + ",".join(names[i:i + 100])):
                rows.append((float(t.get("acc_trade_price_24h") or 0.0), t["market"]))
        rows.sort(reverse=True)
        return [m for _v, m in rows[:n]]

    def bybit(self, path, params):
        time.sleep(0.12)
        return _get(BYBIT + path + "?" + urllib.parse.urlencode(params))

    def fng(self):
        return _get(FNG)


# ------------------------------------------------------------------ one snapshot
def take_snapshot(src, kind="hourly"):
    """Every field is independent: a failed request leaves its fields out. Returns the dict that is stored."""
    out = {"v": VERSION}

    def part(name, fn):
        try:
            res = fn()
            if res:
                out.update(res)
        except Exception as exc:                                           # a field that cannot be read stays empty
            out.setdefault("errors", []).append(name + ":" + type(exc).__name__)

    def tick():
        t = src.upbit_ticker(["KRW-BTC", "KRW-USDT"])
        b, u = t.get("KRW-BTC") or {}, t.get("KRW-USDT") or {}
        return {"btc_krw": _f(b.get("trade_price")), "btc_ret_24h": _r(_f(b.get("signed_change_rate"))), "btc_value_24h": _f(b.get("acc_trade_price_24h")),
                "btc_52w_high": _f(b.get("highest_52_week_price")), "btc_52w_low": _f(b.get("lowest_52_week_price")), "usdt_krw": _f(u.get("trade_price"))}

    part("ticker", tick)
    part("book", lambda: book_depth(src.upbit_book("KRW-BTC")))
    part("trades", lambda: trade_flow(src.upbit_ticks("KRW-BTC")))
    part("bybit_ticker", lambda: parse_bybit_ticker(src.bybit("/v5/market/tickers", {"category": "linear", "symbol": "BTCUSDT"})))
    part("bybit_oi", lambda: oi_change(src.bybit("/v5/market/open-interest", {"category": "linear", "symbol": "BTCUSDT", "intervalTime": "1h", "limit": 25})))
    part("bybit_ratio", lambda: parse_ls_ratio(src.bybit("/v5/market/account-ratio", {"category": "linear", "symbol": "BTCUSDT", "period": "1h", "limit": 1})))
    part("fng", lambda: parse_fng(src.fng()))
    out["kimchi_pct"] = kimchi(out.get("btc_krw"), out.get("usdt_krw"), out.get("perp_last"))
    if out.get("btc_52w_high") and out.get("btc_krw"):
        out["btc_vs_52w_high"] = _r(out["btc_krw"] / out["btc_52w_high"] - 1.0)
    out["kind"] = kind
    return out


def take_daily(src, now):
    today = int(now.timestamp() // 86400)
    out = {"v": VERSION, "kind": "daily", "day": today - 1}
    btc = parse_days(src.upbit_days("KRW-BTC"), today)
    out.update({"btc_" + k: v for k, v in daily_features(btc).items()})
    rows_by = {}
    for m in src.universe():
        try:
            rows = parse_days(src.upbit_days(m), today)
        except FetchError:
            continue
        if rows:
            rows_by[m] = rows
    out.update({"breadth_" + k: v for k, v in breadth(rows_by).items()})
    return out


# ------------------------------------------------------------------ the thread
def _status(root, **kw):
    _LIVE.update(kw)
    kw = dict(_LIVE)
    kw.setdefault("version", VERSION)
    try:
        p = Path(root).joinpath(*DB_DIR) / STATUS_FILE
        p.parent.mkdir(parents=True, exist_ok=True)
        kw["at"] = int(time.time())
        tmp = str(p) + ".tmp"
        Path(tmp).write_text(json.dumps(kw, ensure_ascii=False), encoding="utf-8")
        Path(tmp).replace(p)
    except OSError:
        pass


def step(store, src, state, now_ts):
    """One pass of the loop (testable): keeps the BTC price, writes a due hourly / event snapshot and the daily snapshot. Returns the list of kinds written."""
    wrote = []
    hist = state.setdefault("hist", deque(maxlen=80))
    px = chg24 = None
    try:
        t = src.upbit_ticker(["KRW-BTC"]).get("KRW-BTC") or {}
        px, chg24 = _f(t.get("trade_price")), _f(t.get("signed_change_rate"))
    except Exception:
        pass
    if px:
        falling = fast_fall(hist, px, now_ts, chg24)
        hist.append((now_ts, px))
        due_hour = now_ts - state.get("last_snap", 0.0) >= SNAP_EVERY_S
        due_event = falling and now_ts - state.get("last_snap", 0.0) >= EVENT_EVERY_S
        if due_hour or due_event:
            kind = "event" if (due_event and not due_hour) else "hourly"
            snap = take_snapshot(src, kind)
            snap["falling"] = bool(falling)
            store.add(now_ts, kind, snap)
            state["last_snap"] = now_ts
            wrote.append(kind)
    now = dt.datetime.fromtimestamp(now_ts, UTC)
    today = int(now_ts // 86400)
    if (now_ts - today * 86400) >= DAILY_DELAY_S and (store.last_day() is None or store.last_day() < today - 1):
        store.add(now_ts, "daily", take_daily(src, now))
        store.set_last_day(today - 1)
        wrote.append("daily")
    return wrote


def _loop(root):
    store = None
    src = None
    fails = 0
    state = {}
    last_alive = 0.0
    while not _STATE["stop"]:
        try:
            if store is None:
                store = Store(root)
            if src is None:
                src = Source()
            wrote = step(store, src, state, time.time())
            fails = 0
            if wrote:
                _status(root, ok=True, error="", last_write_at=int(time.time()), last_kind=wrote[-1], rows=store.count())
            if time.time() - last_alive >= POLL_S:
                last_alive = time.time()
                _status(root, alive=True, thread="bottom_record_v159")
            time.sleep(POLL_S)
        except Exception as exc:                                           # nothing may leave this thread
            fails += 1
            _status(root, ok=False, error=type(exc).__name__ + ": " + str(exc)[:120], fails=fails, alive=True)
            time.sleep(min(60.0 * (2 ** min(fails, 4)), 900.0))


def start(root):
    """Idempotent: one daemon thread per process; a thread that has died is started again by the next call."""
    if root is None or (_STATE["thread"] is not None and _STATE["thread"].is_alive()):
        return False
    _STATE["stop"] = False
    _STATE["root"] = str(root)
    t = threading.Thread(target=_loop, args=(root,), name="bottom_record_v159", daemon=True)
    _STATE["thread"] = t
    t.start()
    return True
