"""0.9.2 (#213): the best bid / ask the PAPER fill saw is stored with the BUY.

Why: the 2026-11-30 effectiveness study could not say whether the 23 stock AT entries that returned to the entry price within 10 minutes were bought into a wide spread, because no
quote was kept with the fill (`executions` holds only price / qty / fee). Every future entry-quality analysis (spread, depth, how far the fill was from the mid) needs it.

Contract (owner standing rules R15, R20; AGENTS.md "never create an order/fill from ..."):
* RECORD ONLY. Nothing here decides, sizes, blocks or changes a fill. It runs AFTER the vendor / strategy code has inserted the position and never raises (a failure leaves the BUY untouched).
* Values come from the book the fill itself used (stock: the engine's own venue 0D book `Book._items/_bid_depth`; coin: the `book` dict handed to `_buy`). Nothing is fetched, nothing is invented;
  a missing side is NULL and `note` says why.
* One extra table `fill_quote_v092` in the SAME wallet database as the position (like `nl1118_reference_positions`). It is not an execution table (the anti-rollback guard ignores it) and no new
  file is created. Created lazily with CREATE TABLE IF NOT EXISTS inside the connection / transaction of the BUY.

Read it with: SELECT * FROM fill_quote_v092 WHERE position_id=? (market / wallet = the database it lives in).
"""
from __future__ import annotations

import datetime as dt
import math
import threading
import time

VERSION = "FILL_QUOTE_V092"
TABLE = "fill_quote_v092"
DDL = """CREATE TABLE IF NOT EXISTS fill_quote_v092(
    position_id INTEGER NOT NULL, side TEXT NOT NULL, market TEXT NOT NULL, symbol TEXT NOT NULL,
    strategy TEXT NOT NULL, frame TEXT, at TEXT NOT NULL, venue TEXT,
    fill_price REAL, fill_qty REAL,
    bid REAL, ask REAL, bid_qty REAL, ask_qty REAL,
    spread REAL, spread_pct REAL, mid REAL, fill_vs_mid_pct REAL,
    book_age_ms REAL, observed_trade_price REAL, observed_trade_qty REAL,
    market_score REAL, score_basis TEXT, score_stale INTEGER, score_age_s REAL, score_session TEXT,
    source TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', recorded_at TEXT NOT NULL,
    PRIMARY KEY(position_id, side, at))"""


_CTX = threading.local()


def set_quote(quote):
    """1.3.0 (#256): the verified book quote ({ask, bid, ask_size, bid_size}) the strategy is about to BUY with; read once by the next `take_quote()` of this thread (record only)."""
    _CTX.quote = (quote, time.monotonic()) if isinstance(quote, dict) else None


def take_quote(max_age_s=30.0):
    """The quote set by this thread within `max_age_s` (an older one belongs to a buy that never reached the record), or None."""
    held = getattr(_CTX, "quote", None)
    _CTX.quote = None
    if not held or time.monotonic() - held[1] > max_age_s:
        return None
    return held[0]


def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _positive(value):
    number = _num(value)
    return number if number is not None and number > 0 else None


def score_info(market, now=None):
    """The market score as the BUY path sees it right now, with its age and the session it belongs to: {score, basis, stale, age_s, session}. Never raises, never gates.

    `session` is REGULAR (KRX 09:00-15:30), AFTER_HOURS (NXT pre 08:00-08:30 / post 16:00-20:00), CLOSED for stock, 24H for coin. `age_s` is seconds since the score was recorded (None when unknown).
    0.9.2: an entry whose score is older than 10 minutes (stale=True) can now be told apart from one bought on a current score; the 2026-11-30 study could not do that for the evening NXT entries
    because `entry_ctx` only held the last value recorded before the BUY."""
    out = {"score": None, "basis": None, "stale": None, "age_s": None, "session": None}
    try:
        import buy_record_v0430 as record
        snap = record.score_snapshot(market)
        out.update(score=_num(snap.get("score")), basis=snap.get("basis"), stale=snap.get("stale"))
        stamp = _num(snap.get("asof"))
        moment = time.time() if now is None else float(now)
        if stamp:
            out["age_s"] = max(0.0, moment - stamp)
        if market == "stock":
            import krx_session_v041 as session
            if session.is_regular_open():
                out["session"] = "REGULAR"
            elif session.after_hours_status()[0]:
                out["session"] = "AFTER_HOURS"
            else:
                out["session"] = "CLOSED"
        else:
            out["session"] = "24H"
    except Exception:
        pass
    return out


def metrics(bid, ask, fill_price):
    """(spread, spread_pct of mid, mid, fill_vs_mid_pct); every item None when the quote is not a valid bid <= ask."""
    bid, ask, fill = _positive(bid), _positive(ask), _positive(fill_price)
    if bid is None or ask is None or ask < bid:
        return None, None, None, None
    mid = (bid + ask) / 2.0
    spread = ask - bid
    return spread, spread / mid * 100.0, mid, ((fill / mid - 1.0) * 100.0 if fill is not None else None)


def record_buy(c, market, position_id, symbol, strategy, frame, at, fill_price, fill_qty, bid=None, ask=None, bid_qty=None, ask_qty=None, venue=None,
               book_age_ms=None, observed_trade_price=None, observed_trade_qty=None, source="", note="", score=None):
    """Store one row for the BUY of `position_id`. Never raises; returns True when a row was written (or already existed)."""
    try:
        c.execute(DDL)
        info = score if isinstance(score, dict) else score_info(market)
        spread, spread_pct, mid, vs_mid = metrics(bid, ask, fill_price)
        if bid is None and ask is None and not note:
            note = "NO_BOOK_SIDE_AVAILABLE_AT_FILL"
        elif bid is None and not note:
            note = "BID_NOT_PASSED_TO_THE_BUY_PATH"
        c.execute("""INSERT OR IGNORE INTO fill_quote_v092(position_id,side,market,symbol,strategy,frame,at,venue,fill_price,fill_qty,bid,ask,bid_qty,ask_qty,
                     spread,spread_pct,mid,fill_vs_mid_pct,book_age_ms,observed_trade_price,observed_trade_qty,
                     market_score,score_basis,score_stale,score_age_s,score_session,source,note,recorded_at)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (int(position_id), "BUY", str(market), str(symbol), str(strategy), None if frame is None else str(frame), str(at), venue,
                   _num(fill_price), _num(fill_qty), _positive(bid), _positive(ask), _num(bid_qty), _num(ask_qty),
                   spread, spread_pct, mid, vs_mid, _num(book_age_ms), _num(observed_trade_price), _num(observed_trade_qty),
                   info.get("score"), None if info.get("basis") is None else str(info.get("basis"))[:60],
                   None if info.get("stale") is None else int(bool(info.get("stale"))), info.get("age_s"), info.get("session"),
                   str(source)[:60], str(note)[:120], dt.datetime.now(dt.timezone.utc).isoformat()))
        return True
    except Exception:
        return False


def from_stock_book(book, code, venue, now=None):
    """The venue 0D best bid / ask the engine holds for `code` (`d_v19_portfolio.Book`): {bid, ask, bid_qty, ask_qty, book_age_ms}. Empty dict when it holds none."""
    out = {}
    try:
        with book._lock:
            item = book._items.get((code, venue))
            depth = book._bid_depth.get((code, venue))
        if item:
            ask, bid, ask_qty, stamp = item
            out.update(ask=ask, bid=bid, ask_qty=ask_qty)
            moment = now or dt.datetime.now(getattr(stamp, "tzinfo", None))
            out["book_age_ms"] = max(0.0, (moment - stamp).total_seconds() * 1000.0)
        if depth:
            out["bid_qty"] = depth[1]
            if "bid" not in out:
                out["bid"] = depth[0]
    except Exception:
        return {}
    return out


def from_coin_book(book, now_ms=None):
    """The Upbit book dict the vendor `_buy` receives: {bid, ask, bid_qty, ask_qty, book_age_ms}."""
    out = {}
    try:
        out.update(ask=book.get("ask"), bid=book.get("bid"), ask_qty=book.get("ask_size"), bid_qty=book.get("bid_size"))
        stamp = _num(book.get("timestamp"))
        if stamp:
            now_ms = time.time() * 1000.0 if now_ms is None else now_ms
            out["book_age_ms"] = max(0.0, now_ms - stamp)
    except Exception:
        return {}
    return out
