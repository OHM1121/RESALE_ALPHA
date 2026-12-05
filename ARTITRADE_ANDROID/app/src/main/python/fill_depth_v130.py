"""1.3.0 (#256, owner 2026-12-05 "호가 수량(깊이) 기록 해야해"): the order-book DEPTH around every coin BUY, so that "which book patterns precede a rise / plunge" can be answered from the app's own data.

Why: the app kept only the best bid / ask price (`best_book_observations_v058`) and the top-level size (`fill_quote_v092`). The 2026-12-05 spread study (ENTRY_EDGE_20261205 section 6) showed a spread spike precedes
big moves in both directions and could not test the depth side: no sizes were stored, and a 26-minute hand-made recording (5-second snapshots) was too short.

What it stores (RECORD ONLY - nothing here decides, sizes, blocks or changes a fill or a sell; never raises; no key, no account, public data):
* one public REST read of the 15-level Upbit order book of the coin (`/v1/orderbook`) taken by a background thread right AFTER the BUY was written, i.e. about a second after the fill - it is a SNAPSHOT NEAR the fill,
  not the book the fill itself used (the vendor book dict keeps only the ask top level and the 15 bid levels); `snap_age_ms` says how old the exchange's own timestamp was when it was read;
* both sides, all 15 levels, as JSON ([[price, size], ...] best first), plus the value (KRW) of the 5 and 15 best levels of each side and the spread;
* into its OWN file `coin/fill_depth_v130.sqlite3` (single writer, one lock, WAL), keyed (strategy, position_id, side, at) - the wallet databases and their locks are not touched.
A failed read leaves a row with a note (`REST_FAILED:<type>`), so a missing book is visible and not guessed.
Read with: SELECT * FROM fill_depth_v130 WHERE strategy='trend' AND position_id=?
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
import time
from pathlib import Path

VERSION = "FILL_DEPTH_V130"
FILE = "fill_depth_v130.sqlite3"
LEVELS = 15
DDL = """CREATE TABLE IF NOT EXISTS fill_depth_v130(
    strategy TEXT NOT NULL, position_id INTEGER NOT NULL, side TEXT NOT NULL, at TEXT NOT NULL, market TEXT NOT NULL, frame TEXT,
    snap_at TEXT, snap_age_ms REAL, best_bid REAL, best_ask REAL, spread_pct REAL,
    bid5_value REAL, ask5_value REAL, bid15_value REAL, ask15_value REAL,
    bid_levels TEXT, ask_levels TEXT, source TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', recorded_at TEXT NOT NULL,
    PRIMARY KEY(strategy, position_id, side, at))"""
_LOCK = threading.Lock()


def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def summarize(data):
    """(best_bid, best_ask, spread_pct, bid5, ask5, bid15, ask15, bid_levels, ask_levels, snapshot ms) from one `/v1/orderbook` item; None when it holds no usable level."""
    units = (data or {}).get("orderbook_units") or []
    bids, asks = [], []
    for u in units[:LEVELS]:
        bp, bs, ap, asz = (_num(u.get(k)) for k in ("bid_price", "bid_size", "ask_price", "ask_size"))
        if None in (bp, bs, ap, asz):
            continue
        bids.append((bp, bs))
        asks.append((ap, asz))
    if not bids:
        return None
    best_bid, best_ask = bids[0][0], asks[0][0]
    mid = (best_bid + best_ask) / 2.0
    spread = 100.0 * (best_ask - best_bid) / mid if mid > 0 and best_ask >= best_bid else None
    value = lambda side, n: sum(p * s for p, s in side[:n])
    return (best_bid, best_ask, spread, value(bids, 5), value(asks, 5), value(bids, LEVELS), value(asks, LEVELS),
            json.dumps(bids, separators=(",", ":")), json.dumps(asks, separators=(",", ":")), _num(data.get("timestamp")))


def _write(root, row):
    try:
        folder = Path(root) / "coin"
        folder.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            cx = sqlite3.connect(str(folder / FILE), timeout=5.0)
            try:
                cx.execute("PRAGMA journal_mode=WAL")
                cx.execute(DDL)
                cx.execute("""INSERT OR IGNORE INTO fill_depth_v130(strategy,position_id,side,at,market,frame,snap_at,snap_age_ms,best_bid,best_ask,spread_pct,
                              bid5_value,ask5_value,bid15_value,ask15_value,bid_levels,ask_levels,source,note,recorded_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", row)
                cx.commit()
            finally:
                cx.close()
        return True
    except Exception:
        return False


def _job(root, strategy, position_id, symbol, frame, at, side, fetch):
    now = dt.datetime.now(dt.timezone.utc)
    base = (str(strategy), int(position_id), str(side), str(at), str(symbol), None if frame is None else str(frame))
    try:
        data = fetch("https://api.upbit.com/v1/orderbook?markets=%s" % symbol)
        item = data[0] if isinstance(data, list) and data else data
        got = summarize(item)
        if got is None:
            raise ValueError("no usable level")
        stamp = got[9]
        age = max(0.0, now.timestamp() * 1000.0 - stamp) if stamp else None
        snap_at = dt.datetime.fromtimestamp(stamp / 1000.0, dt.timezone.utc).isoformat() if stamp else None
        row = base + (snap_at, age) + got[:9] + ("UPBIT_REST_ORDERBOOK_AFTER_FILL", "", now.isoformat())
    except Exception as exc:
        row = base + (None, None) + (None,) * 9 + ("UPBIT_REST_ORDERBOOK_AFTER_FILL", ("REST_FAILED:" + type(exc).__name__)[:100], now.isoformat())
    _write(root, row)


def record_async(root, strategy, position_id, symbol, frame, at, side="BUY", fetch=None):
    """Start the background read; returns at once and never raises. `root` = the app data folder that holds `coin/`."""
    try:
        if fetch is None:
            import buy_record_v0430 as record
            fetch = record._fetch
        th = threading.Thread(target=_job, args=(root, strategy, position_id, symbol, frame, at, side, fetch), name="ARTITRADE_FILL_DEPTH_V130", daemon=True)
        th.start()
        return th
    except Exception:
        return None


def root_of_ledger(path):
    """The app data folder of a coin ledger file (<root>/coin/<wallet>/upbit_paper.sqlite3)."""
    try:
        return Path(path).resolve().parent.parent.parent
    except Exception:
        return None
