"""1.3.3 (owner 2026-12-06): the ledger of the 스와핑 strategy - one SQLite file `coin/swap/swap_paper.sqlite3`, ONE writer (the daily scan thread of swap_v133), readers use their own read-only connection.

Tables: `swap_state` (the engine state as one JSON row: the account, the resting orders, the exits decided at the last close), `swap_positions` (every filled order; OPEN until its exit), `swap_orders` (every resting order
with its fate), `swap_months` (the monthly settlement: profit of the month, 20 % withdrawn or the loss made good from the savings, the base of the next month, the savings). The events of one scan are written in ONE transaction together with the
new state, so a crash can never leave an exit booked without its cash (or the reverse). Nothing here touches the vendor store, its lock, or any other strategy's ledger.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path

VERSION = "SWAP_LEDGER_V133"
KST = dt.timezone(dt.timedelta(hours=9))
DB_NAME = "swap_paper.sqlite3"
SCHEMA = """
CREATE TABLE IF NOT EXISTS swap_state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS swap_positions(
  id INTEGER PRIMARY KEY, side TEXT NOT NULL, market TEXT NOT NULL, signal_day INTEGER NOT NULL, entry_day INTEGER NOT NULL, entry REAL NOT NULL, size INTEGER NOT NULL,
  limit_price REAL NOT NULL, rsi REAL, spread REAL, status TEXT NOT NULL DEFAULT 'OPEN', exit_day INTEGER, exit_price REAL, exit_kind TEXT NOT NULL DEFAULT '',
  net_pct REAL, net_krw INTEGER, funding_pct REAL, late INTEGER NOT NULL DEFAULT 0, mark REAL, mark_at INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS swap_orders(
  id INTEGER PRIMARY KEY, side TEXT NOT NULL, market TEXT NOT NULL, signal_day INTEGER NOT NULL, valid_day INTEGER NOT NULL, limit_price REAL NOT NULL, rsi REAL, spread REAL,
  status TEXT NOT NULL DEFAULT 'PENDING', reason TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS swap_months(key TEXT PRIMARY KEY, pnl INTEGER NOT NULL, withdrawn INTEGER NOT NULL, base INTEGER NOT NULL, pool INTEGER NOT NULL, refilled INTEGER NOT NULL DEFAULT 0);
"""


def path_for(root):
    return Path(root) / "coin" / "swap" / DB_NAME


def day_iso(day):
    """UTC day number -> the 09:00 KST start of that day (the daily candle of Upbit)."""
    return dt.datetime.fromtimestamp(int(day) * 86400, KST).isoformat(timespec="seconds")


def read_only(root):
    p = path_for(root)
    if not p.exists():
        return None
    cx = sqlite3.connect("file:%s?mode=ro" % p, uri=True, timeout=2.0)
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA busy_timeout=2000")
    return cx


class Ledger:
    def __init__(self, root):
        self.path = path_for(root)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.errors = 0
        self.last_error = ""
        self._cx = None
        cx = self._connect()
        cx.executescript(SCHEMA)
        have = {r[1] for r in cx.execute("PRAGMA table_info(swap_positions)")}
        for col in ("entry_at", "exit_at"):                                                  # 1.6.8: the FILL positions trade inside a day: the epoch second of their entry / exit (old rows NULL)
            if col not in have:
                try:
                    cx.execute("ALTER TABLE swap_positions ADD COLUMN %s INTEGER" % col)
                except sqlite3.OperationalError as exc:               # 1.6.9: the scan thread and the filler thread open the ledger at the same time (see market_panic_ledger_v159)
                    if "duplicate column" not in str(exc).lower():
                        raise
        if "refilled" not in {r[1] for r in cx.execute("PRAGMA table_info(swap_months)")}:      # a ledger made by 1.3.3 .. 1.3.7: the month rows get the new column (old rows 0)
            cx.execute("ALTER TABLE swap_months ADD COLUMN refilled INTEGER NOT NULL DEFAULT 0")

    def _connect(self):
        if self._cx is None:
            cx = sqlite3.connect(str(self.path), timeout=5.0, isolation_level=None)
            cx.row_factory = sqlite3.Row
            cx.execute("PRAGMA busy_timeout=5000")
            cx.execute("PRAGMA journal_mode=WAL")
            cx.execute("PRAGMA synchronous=NORMAL")
            self._cx = cx
        return self._cx

    def close(self):
        if self._cx is not None:
            try:
                self._cx.close()
            finally:
                self._cx = None

    def load_state(self):
        row = self._connect().execute("SELECT value FROM swap_state WHERE key='engine'").fetchone()
        if row is None:
            return None
        try:
            return json.loads(row["value"])
        except ValueError:
            return None

    def apply(self, state, events, marks=None):
        """One transaction: the events of a scan and the new engine state. Returns True when written."""
        cx = self._connect()
        try:
            cx.execute("BEGIN IMMEDIATE")
            for e in events:
                t = e.get("type")
                if t == "ORDER":
                    cx.execute("INSERT OR IGNORE INTO swap_orders(id, side, market, signal_day, valid_day, limit_price, rsi, spread, reason) VALUES(?,?,?,?,?,?,?,?,?)",
                               (e["id"], e["side"], e["market"], e["signal_day"], e["valid_day"], e["limit"], e["rsi"], e.get("spread"), "LATE" if e.get("late_at") else ""))
                elif t in ("EXPIRED", "SKIPPED"):
                    cx.execute("UPDATE swap_orders SET status=?, reason=? WHERE id=?", (t, str(e.get("reason", ""))[:80], e["id"]))
                elif t == "ENTRY":
                    cx.execute("UPDATE swap_orders SET status='FILLED' WHERE id=?", (e["id"],))
                    o = cx.execute("SELECT * FROM swap_orders WHERE id=?", (e["id"],)).fetchone()
                    cx.execute("INSERT OR IGNORE INTO swap_positions(id, side, market, signal_day, entry_day, entry, size, limit_price, rsi, spread) VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (e["id"], e["side"], e["market"], o["signal_day"] if o else e["day"] - 1, e["day"], e["price"], e["size"], e["limit"], e["rsi"], o["spread"] if o else None))
                elif t == "EXIT":
                    cx.execute("UPDATE swap_positions SET status='CLOSED', exit_day=?, exit_price=?, exit_kind=?, net_pct=?, net_krw=?, funding_pct=?, late=? WHERE id=?",
                               (e["day"], e["price"], e["kind"], e["net_pct"], e["pnl"], e.get("funding_pct", 0.0), 1 if e.get("late") else 0, e["id"]))
                elif t == "MONTH":
                    cx.execute("INSERT OR REPLACE INTO swap_months(key, pnl, withdrawn, base, pool, refilled) VALUES(?,?,?,?,?,?)",
                               ("%04d-%02d" % tuple(e["key"]), e["pnl"], e["withdrawn"], e["base"], e["pool"], e.get("refilled", 0)))
            for pid, (mark, at) in (marks or {}).items():
                cx.execute("UPDATE swap_positions SET mark=?, mark_at=? WHERE id=? AND status='OPEN'", (mark, int(at), pid))
            cx.execute("INSERT OR REPLACE INTO swap_state(key, value) VALUES('engine', ?)", (json.dumps(state, separators=(",", ":")),))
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

    def times_missing(self, limit=6):
        """1.7.6: non-FILL positions whose real buy / sell instant is not recorded yet (oldest first) - evidence only."""
        cx = self._connect()
        try:
            rows = cx.execute("SELECT * FROM swap_positions WHERE side<>'FILL' AND (COALESCE(entry_at,0)=0 OR (status='CLOSED' AND COALESCE(exit_at,0)=0)) ORDER BY id LIMIT ?", (int(limit),)).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.Error:
            return []

    def set_times(self, pid, entry_at=None, exit_at=None):
        """Display only: the epoch second of a FILL entry / exit."""
        cx = self._connect()
        try:
            if entry_at is not None:
                cx.execute("UPDATE swap_positions SET entry_at=? WHERE id=?", (int(entry_at), pid))
            if exit_at is not None:
                cx.execute("UPDATE swap_positions SET exit_at=? WHERE id=?", (int(exit_at), pid))
        except sqlite3.Error as exc:
            self.errors += 1
            self.last_error = type(exc).__name__ + ": " + str(exc)[:100]

    def update_marks(self, marks):
        """The latest price of every open position (display only, never part of any decision)."""
        cx = self._connect()
        try:
            for pid, (mark, at) in marks.items():
                cx.execute("UPDATE swap_positions SET mark=?, mark_at=? WHERE id=? AND status='OPEN'", (mark, int(at), pid))
        except sqlite3.Error as exc:
            self.errors += 1
            self.last_error = type(exc).__name__ + ": " + str(exc)[:100]

    def update_funding(self, funding_map):
        """Accrued funding_pct of open SHORT positions (display & unrealized PnL only; exit re-reads exact history)."""
        cx = self._connect()
        try:
            for pid, pct in (funding_map or {}).items():
                cx.execute("UPDATE swap_positions SET funding_pct=? WHERE id=? AND status='OPEN'", (round(float(pct), 4), int(pid)))
        except sqlite3.Error as exc:
            self.errors += 1
            self.last_error = type(exc).__name__ + ": " + str(exc)[:100]
