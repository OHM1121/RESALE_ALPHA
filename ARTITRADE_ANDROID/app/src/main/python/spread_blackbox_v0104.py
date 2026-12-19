"""0.10.4 (#227): spread "black box" - the spread trail BEFORE a surge, recorded without new subscriptions and without touching trading.

Owner idea (2026-12-04): record the order-book spread that builds up before a surge, on the phone, with no effect on other functions.
* No new subscription, no second session: it only READS messages the app already receives (stock: every message that passes
  `at_close_bridge.publish` = the single Kiwoom socket; coin: `CoinLedger.process_book` and the public ticker price).
* Normal time = memory only: per symbol a short ring of (time, bid, ask), written only when bid / ask CHANGES (capped), RING_SECONDS long.
* A SURGE is the owner's definition: the high-low range of ONE bar, (high - low) / low, reaches the threshold of that market and frame:
      stock 5m 2 %, 30m 3.5 %, 60m 5 %, day 10 %;   coin 5m 3 %, 30m 5 %, 60m 7 %, day 15 %.
  The bar is the forming bar, built from the prints the app already sees. At the first moment the range reaches the threshold (once per bar)
  the ring of that symbol is saved as an EVENT, with the bar's high / low, their times and the saved window.
* CONTROLS: with every event one other symbol that did NOT surge (random, with data) is saved the same way (kind CONTROL), so the trail before a
  surge can be compared with an ordinary trail.
* Storage: its OWN small SQLite file (spread_blackbox_v0104.sqlite3 at the ledger root, never a wallet database), written by one low-priority thread
  from a bounded queue (a full queue DROPS the record: the feed is never blocked), 30 days of history kept.
Never raises into the feed, never creates an order, quote or fill.

1.3.6 (owner 2026-12-06: "what order-book QUANTITY pattern comes before a surge"): every trail sample also carries the best-level SIZES (`bid_size`, `ask_size` of the book the app already
receives). A size-only change is sampled at most every SIZE_MIN_GAP seconds (a price change is always sampled), so the ring still spans the same minutes; `bb_samples` gets two nullable columns
(old rows keep NULL). Record only: nothing here reads a size to decide anything.
"""
from __future__ import annotations

import collections
import datetime as dt
import queue
import random
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
DB_NAME = "spread_blackbox_v0104.sqlite3"
RING_SECONDS = 1800.0          # 30 min of spread trail kept in memory per symbol
RING_MAX = 240                 # change-only samples per symbol (memory bound)
SIZE_MIN_GAP = 5.0             # seconds between two samples that differ only in the best-level sizes (1.3.6)
KEEP_DAYS = 30
MAX_EVENTS_PER_DAY = 400
QUEUE_MAX = 300
FRAMES = ("5m", "30m", "60m", "day")
WIDTH = {"5m": 300, "30m": 1800, "60m": 3600, "day": 86400}
# owner thresholds: (high - low) / low * 100 of ONE bar
THRESHOLD = {
    "stock": {"5m": 2.0, "30m": 3.5, "60m": 5.0, "day": 10.0},
    "coin": {"5m": 3.0, "30m": 5.0, "60m": 7.0, "day": 15.0},
}
_STATE = {"root": None, "installed": False, "queue": None, "thread": None, "dropped": 0, "events": 0, "controls": 0,
          "errors": 0, "day": "", "day_events": 0}
_RINGS = {}          # (market, code) -> deque[(t, bid, ask)]
_BARS = {}           # (market, code, frame) -> [bucket, high, low, t_high, t_low, fired]
_LOCK = threading.Lock()


# ---------------------------------------------------------------- pure rules
def bucket(market, frame, t):
    """Bar number of epoch second t. Stock intraday bars start at 09:00 KST, coin bars at the Upbit boundaries (epoch aligned, day 09:00 KST)."""
    if frame == "day":
        # stock day = KST calendar day; Upbit day starts at 09:00 KST = 00:00 UTC
        return int(t // 86400) if market == "coin" else int((t + 9 * 3600) // 86400)
    return int(t // WIDTH[frame])                            # 09:00 KST is a multiple of every intraday width (epoch aligned)


def range_pct(high, low):
    return (high - low) / low * 100.0 if low and low > 0 else 0.0


def surge_frames(market, code, price, t):
    """Update the forming bars with a print; return [(frame, range_pct, high, low, t_high, t_low)] of the bars that reached the threshold NOW (once per bar)."""
    out = []
    for frame in FRAMES:
        key = (market, code, frame)
        b = bucket(market, frame, t)
        bar = _BARS.get(key)
        if bar is None or bar[0] != b:
            bar = [b, price, price, t, t, False]
            _BARS[key] = bar
            continue
        if price > bar[1]:
            bar[1], bar[3] = price, t
        if price < bar[2]:
            bar[2], bar[4] = price, t
        if not bar[5]:
            r = range_pct(bar[1], bar[2])
            if r >= THRESHOLD[market][frame]:
                bar[5] = True
                out.append((frame, r, bar[1], bar[2], bar[3], bar[4]))
    return out


def _size(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and 0.0 <= v < float("inf") else None


def push_quote(market, code, bid, ask, t, bid_size=None, ask_size=None):
    """Keep a change-only trail of the spread (1.3.6: with the best-level sizes; a size-only change at most every SIZE_MIN_GAP seconds)."""
    if not (bid and ask) or bid <= 0 or ask <= 0 or ask < bid:
        return
    ring = _RINGS.get((market, code))
    if ring is None:
        ring = _RINGS[(market, code)] = collections.deque(maxlen=RING_MAX)
    bq, aq = _size(bid_size), _size(ask_size)
    if ring and ring[-1][1] == bid and ring[-1][2] == ask:
        last = ring[-1]
        if (bq is None and aq is None) or (len(last) >= 5 and last[3] == bq and last[4] == aq) or t - last[0] < SIZE_MIN_GAP:
            return
    ring.append((t, bid, ask, bq, aq))
    while ring and t - ring[0][0] > RING_SECONDS:
        ring.popleft()


def trail(market, code, now, seconds=RING_SECONDS):
    ring = _RINGS.get((market, code)) or ()
    return [x for x in ring if now - x[0] <= seconds]


# ---------------------------------------------------------------- feed entry points (never raise)
def on_trade(market, code, price, t=None):
    try:
        t = time.time() if t is None else t
        price = abs(float(price))
        if price <= 0:
            return
        with _LOCK:
            hits = surge_frames(market, code, price, t)
            for frame, r, hi, lo, th, tl in hits:
                _queue_event(market, code, frame, r, hi, lo, th, tl, t, "SURGE")
                _queue_control(market, code, frame, t)
    except Exception:
        _STATE["errors"] += 1


def on_quote(market, code, bid, ask, t=None, bid_size=None, ask_size=None):
    try:
        ts = time.time() if t is None else t
        qq = _STATE.get("quote_queue")
        if qq is not None:
            try:
                qq.put_nowait((market, code, float(bid), float(ask), ts, bid_size, ask_size))
            except queue.Full:
                _STATE["dropped"] += 1
            return
        with _LOCK:
            push_quote(market, code, float(bid), float(ask), ts, bid_size, ask_size)
    except Exception:
        _STATE["errors"] += 1


def _queue_event(market, code, frame, r, hi, lo, th, tl, now, kind, window=None):
    day = dt.datetime.fromtimestamp(now, KST).strftime("%Y-%m-%d")
    if _STATE["day"] != day:
        _STATE["day"], _STATE["day_events"] = day, 0
    if kind == "SURGE" and _STATE["day_events"] >= MAX_EVENTS_PER_DAY:
        return
    q = _STATE["queue"]
    if q is None:
        return
    row = {"market": market, "code": code, "frame": frame, "range_pct": round(r, 3), "threshold": THRESHOLD[market][frame],
           "bar_high": hi, "bar_low": lo, "t_high": th, "t_low": tl, "detected_at": now, "kind": kind,
           "samples": list(window if window is not None else trail(market, code, now))}
    try:
        q.put_nowait(row)
        if kind == "SURGE":
            _STATE["events"] += 1
            _STATE["day_events"] += 1
        else:
            _STATE["controls"] += 1
    except queue.Full:
        _STATE["dropped"] += 1


def _queue_control(market, surged_code, frame, now):
    """One ordinary symbol of the same market with data, saved over the same time span."""
    pool = [c for (m, c), ring in _RINGS.items() if m == market and c != surged_code and len(ring) >= 3
            and not any(b[5] for (mm, cc, ff), b in _BARS.items() if mm == m and cc == c and ff == frame)]
    if not pool:
        return
    code = random.choice(pool)
    bar = _BARS.get((market, code, frame))
    hi, lo = (bar[1], bar[2]) if bar else (0.0, 0.0)
    _queue_event(market, code, frame, range_pct(hi, lo), hi, lo, bar[3] if bar else 0, bar[4] if bar else 0, now, "CONTROL")


# ---------------------------------------------------------------- store (own file, one low priority thread)
def _db(root):
    c = sqlite3.connect(str(Path(root) / DB_NAME), timeout=4)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    c.executescript("""
        CREATE TABLE IF NOT EXISTS bb_events(
            id INTEGER PRIMARY KEY AUTOINCREMENT, market TEXT NOT NULL, code TEXT NOT NULL, frame TEXT NOT NULL, kind TEXT NOT NULL,
            detected_at REAL NOT NULL, range_pct REAL, threshold REAL, bar_high REAL, bar_low REAL, t_high REAL, t_low REAL, n_samples INTEGER);
        CREATE TABLE IF NOT EXISTS bb_samples(
            event_id INTEGER NOT NULL, t REAL NOT NULL, bid REAL NOT NULL, ask REAL NOT NULL, spread_pct REAL NOT NULL, bid_size REAL, ask_size REAL);
        CREATE INDEX IF NOT EXISTS ix_bb_samples ON bb_samples(event_id,t);
        CREATE INDEX IF NOT EXISTS ix_bb_events ON bb_events(detected_at);
    """)
    have = {r[1] for r in c.execute("PRAGMA table_info(bb_samples)")}
    for col in ("bid_size", "ask_size"):                       # 1.3.6: files made by 0.10.4 .. 1.3.5 get the two columns, old rows stay NULL
        if col not in have:
            c.execute("ALTER TABLE bb_samples ADD COLUMN %s REAL" % col)
    return c


def write_event(root, row):
    with closing(_db(root)) as c:
        cur = c.execute("INSERT INTO bb_events(market,code,frame,kind,detected_at,range_pct,threshold,bar_high,bar_low,t_high,t_low,n_samples)"
                        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (row["market"], row["code"], row["frame"], row["kind"], row["detected_at"], row["range_pct"], row["threshold"],
                         row["bar_high"], row["bar_low"], row["t_high"], row["t_low"], len(row["samples"])))
        eid = cur.lastrowid
        c.executemany("INSERT INTO bb_samples(event_id,t,bid,ask,spread_pct,bid_size,ask_size) VALUES(?,?,?,?,?,?,?)",
                      [(eid, x[0], x[1], x[2], (x[2] - x[1]) / ((x[2] + x[1]) / 2.0) * 100.0, x[3] if len(x) > 3 else None, x[4] if len(x) > 4 else None) for x in row["samples"]])
        cutoff = time.time() - KEEP_DAYS * 86400
        c.execute("DELETE FROM bb_samples WHERE event_id IN (SELECT id FROM bb_events WHERE detected_at<?)", (cutoff,))
        c.execute("DELETE FROM bb_events WHERE detected_at<?", (cutoff,))
        c.commit()
    return eid


def _writer():
    q = _STATE["queue"]
    while True:
        row = q.get()
        try:
            time.sleep(0.2)                       # low priority: never in a hurry
            write_event(_STATE["root"], row)
        except Exception:
            _STATE["errors"] += 1


class _QuoteRing:
    """0.3.35 (GEM R-1): the Upbit book thread hands quotes over without taking a lock. queue.Queue.put_nowait takes the queue mutex; the
    consumer below runs at low priority, so while it held that mutex the book thread waited (25 books: 1,463-2,974 ms, 2026-12-19). deque
    append / popleft are atomic in CPython; the size limit and the dropped count stay as before (Full -> counted, never blocks)."""
    def __init__(self, maxsize):
        self._d = collections.deque()
        self.maxsize = int(maxsize)

    def put_nowait(self, item):
        if len(self._d) >= self.maxsize:
            raise queue.Full
        self._d.append(item)

    def get_nowait(self):
        try:
            return self._d.popleft()
        except IndexError:
            raise queue.Empty

    def get(self, poll=0.05):
        while True:
            try:
                return self._d.popleft()
            except IndexError:
                time.sleep(poll)

    def qsize(self):
        return len(self._d)


def _quote_worker():
    qq = _STATE["quote_queue"]
    while True:
        item = qq.get()
        batch = [item]
        for _ in range(63):
            try:
                batch.append(qq.get_nowait())
            except queue.Empty:
                break
        for one in batch:                        # 0.3.35: the lock is held per quote, not for 64 (on_trade on the feed thread waits for it)
            try:
                with _LOCK:
                    push_quote(*one)
            except Exception:
                _STATE["errors"] += 1


def start(root):
    """Start the writer and async quote consumer once. Safe to call repeatedly."""
    if _STATE["thread"] is not None or root is None:
        return False
    try:
        Path(root).mkdir(parents=True, exist_ok=True)
    except Exception:
        return False
    _STATE["root"] = Path(root)
    _STATE["queue"] = queue.Queue(maxsize=QUEUE_MAX)
    _STATE["quote_queue"] = _QuoteRing(4096)
    t = threading.Thread(target=_writer, name="spread-blackbox-v0104", daemon=True)
    t.start()
    qt = threading.Thread(target=_quote_worker, name="spread-blackbox-quotes", daemon=True)
    qt.start()
    _STATE["thread"] = t
    _STATE["quote_thread"] = qt
    return True


def status():
    out = {k: _STATE[k] for k in ("events", "controls", "dropped", "errors")}
    out["symbols"] = len(_RINGS)
    return out


# ---------------------------------------------------------------- stock feed tap
def stock_message(msg, now=None):
    """Read one Kiwoom REAL message (the same object `at_close_bridge.publish` gets). 0D -> spread trail, 0B -> price / surge check."""
    if not isinstance(msg, dict) or msg.get("trnm") != "REAL":
        return
    t = time.time() if now is None else now
    hm = dt.datetime.fromtimestamp(t, KST).strftime("%H%M%S")
    if not ("090000" <= hm < "153100"):
        return                                    # regular KRX session only (NXT and after-hours are not recorded)
    for row in msg.get("data") or []:
        try:
            vals = row.get("values") or {}
            item = str(row.get("item") or "")
            if "NX" in item.upper() or "NXT" in str(vals.get("9081") or "").upper():
                continue
            code = "".join(ch for ch in item if ch.isdigit())[-6:]
            if len(code) != 6:
                continue
            typ = str(row.get("type") or "")
            if typ == "0D":
                ask, bid = abs(float(vals.get("41") or 0)), abs(float(vals.get("51") or 0))
                if ask > 0 and bid > 0:
                    on_quote("stock", code, bid, ask, t)
            elif typ == "0B":
                price = abs(float(str(vals.get("10") or "0").replace(",", "").replace("+", "").replace("-", "") or 0))
                if price > 0:
                    on_trade("stock", code, price, t)
        except Exception:
            _STATE["errors"] += 1


def install():
    """Wrap the three entry points; the original is ALWAYS called first and its result returned unchanged."""
    if _STATE["installed"]:
        return
    import at_close_bridge
    native_publish = at_close_bridge.publish

    def publish(msg):
        result = native_publish(msg)
        try:
            stock_message(msg)
        except Exception:
            _STATE["errors"] += 1
        return result

    publish._v0104 = True
    at_close_bridge.publish = publish
    try:
        import d_upbit
        native_book = d_upbit.CoinLedger.process_book
        native_mark = d_upbit.UpbitPaperRunner._dispatch_public_mark

        def process_book(self, book, at=None):
            result = native_book(self, book, at)
            try:
                if book and str(book.get("market", "")).startswith("KRW-"):
                    on_quote("coin", str(book["market"]), float(book["bid"]), float(book["ask"]), None, book.get("bid_size"), book.get("ask_size"))
            except Exception:
                _STATE["errors"] += 1
            return result

        def dispatch_public_mark(self, code, price, seen=None):
            result = native_mark(self, code, price, seen)
            try:
                on_trade("coin", str(code), float(price))
            except Exception:
                _STATE["errors"] += 1
            return result

        process_book._v0104 = dispatch_public_mark._v0104 = True
        d_upbit.CoinLedger.process_book = process_book
        d_upbit.UpbitPaperRunner._dispatch_public_mark = dispatch_public_mark
    except Exception:
        _STATE["errors"] += 1
    _STATE["installed"] = True
