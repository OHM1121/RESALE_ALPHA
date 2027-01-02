"""0.4.2 (owner 2027-01-01): the ledger of 유니파이드 전략 - one SQLite file `coin/unified/unified_paper.sqlite3`, ONE writer (the thread of unified_v042, and the forced sale under the same lock), readers use a read-only connection.

`u_state` holds the account state of unified_book_v042 as one JSON row; `u_positions` / `u_orders` / `u_transfers` / `u_months` / `u_days` are the history. The events of one step and the new state are written in ONE transaction, so a crash
never leaves a sale without its cash. `u_bars` caches the closed daily candles (spot `KRW-X`, perpetual `PERP:KRW-X`). `research` is AG's snapshot at the buy, kept with the row for ever. No other strategy's file is touched.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

VERSION = "UNIFIED_LEDGER_V042"
REL_PATH = "coin/unified/unified_paper.sqlite3"
BARS_KEEP = 420
SCHEMA = """
CREATE TABLE IF NOT EXISTS u_state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS u_positions(
  id INTEGER PRIMARY KEY, acct TEXT NOT NULL, sleeve TEXT NOT NULL, side TEXT NOT NULL, market TEXT NOT NULL, perp INTEGER NOT NULL, lev REAL NOT NULL, signal_day INTEGER NOT NULL, entry_day INTEGER NOT NULL, entry_at INTEGER NOT NULL,
  entry REAL NOT NULL, size REAL NOT NULL, limit_price REAL NOT NULL DEFAULT 0, tranche INTEGER NOT NULL DEFAULT 1, research TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'OPEN',
  exit_day INTEGER, exit_at INTEGER, exit_price REAL, exit_kind TEXT NOT NULL DEFAULT '', net_pct REAL, net_krw REAL, funding_pct REAL NOT NULL DEFAULT 0, part_of INTEGER, mark REAL, mark_at INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS u_orders(
  id INTEGER PRIMARY KEY, acct TEXT NOT NULL, sleeve TEXT NOT NULL, market TEXT NOT NULL, perp INTEGER NOT NULL, signal_day INTEGER NOT NULL, valid_day INTEGER NOT NULL, limit_price REAL NOT NULL, placed_at INTEGER NOT NULL,
  research TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'PENDING', reason TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS u_transfers(day INTEGER PRIMARY KEY, at INTEGER NOT NULL, src TEXT NOT NULL, dst TEXT NOT NULL, gross REAL NOT NULL, fee REAL NOT NULL, net REAL NOT NULL, arrive_day INTEGER NOT NULL, arrived_at INTEGER,
  current_weight REAL, target_weight REAL);
CREATE TABLE IF NOT EXISTS u_months(key TEXT PRIMARY KEY, pnl REAL NOT NULL, moved REAL NOT NULL, vault REAL NOT NULL, base REAL NOT NULL);
CREATE TABLE IF NOT EXISTS u_days(day INTEGER PRIMARY KEY, log TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS u_bars(market TEXT NOT NULL, day INTEGER NOT NULL, o REAL, h REAL, l REAL, c REAL, vol REAL, val REAL, PRIMARY KEY(market, day)) WITHOUT ROWID;
"""


def path_for(root):
    return Path(root) / REL_PATH


def read_only(root):
    p = path_for(root)
    if not p.exists():
        return None
    cx = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=2.0)
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA busy_timeout=2000")
    return cx


def _js(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), default=str)


class Ledger:
    def __init__(self, root):
        self.path = path_for(root)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.errors, self.last_error = 0, ""
        self.cx = sqlite3.connect(str(self.path), timeout=5.0, isolation_level=None, check_same_thread=False)
        self.cx.row_factory = sqlite3.Row
        for q in ("PRAGMA busy_timeout=5000", "PRAGMA journal_mode=WAL", "PRAGMA synchronous=NORMAL"):
            self.cx.execute(q)
        self.cx.executescript(SCHEMA)

    def close(self):
        self.cx.close()

    def load_state(self):
        """None = a new ledger. A damaged state raises: starting over with a fresh seed on top of old positions would be a silent reset."""
        row = self.cx.execute("SELECT value FROM u_state WHERE key='account'").fetchone()
        return None if row is None else json.loads(row["value"])

    def seed(self, default, new=None):
        """The seed wished for a book that has not been opened yet (afterwards the state carries it)."""
        if new is not None:
            self.cx.execute("INSERT OR REPLACE INTO u_state(key, value) VALUES('seed', ?)", (_js(int(new)),))
        row = self.cx.execute("SELECT value FROM u_state WHERE key='seed'").fetchone()
        return int(default if row is None else json.loads(row["value"]))

    def apply(self, state, events, log=None):
        cx = self.cx
        try:
            cx.execute("BEGIN IMMEDIATE")
            for e in events:
                self._event(cx, e)
            for p in state["positions"]:
                cx.execute("UPDATE u_positions SET funding_pct=? WHERE id=? AND status='OPEN'", (p.get("funding", 0.0), p["id"]))      # `mark` belongs to update_marks: the state only knows the last close
            if log is not None:
                cx.execute("INSERT OR REPLACE INTO u_days(day, log) VALUES(?,?)", (log["day"], _js(log)))
            cx.execute("INSERT OR REPLACE INTO u_state(key, value) VALUES('account', ?)", (_js(state),))
            cx.execute("COMMIT")
        except Exception as exc:
            self.errors += 1
            self.last_error = type(exc).__name__ + ": " + str(exc)[:120]
            if cx.in_transaction:
                cx.execute("ROLLBACK")
            raise

    @staticmethod
    def _insert(cx, e):
        cx.execute("INSERT INTO u_positions(id, acct, sleeve, side, market, perp, lev, signal_day, entry_day, entry_at, entry, size, limit_price, tranche, research, part_of) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (e["id"], e["acct"], e["sleeve"], e["side"], e["market"], int(e["perp"]), e["lev"], e["signal_day"], e["entry_day"], e["entry_at"], e["entry"], e["size"], e["limit"], e["tranche"], _js(e["research"]),
                    e.get("part_of")))

    def _event(self, cx, e):
        t = e["type"]
        if t == "ORDER":
            cx.execute("INSERT INTO u_orders(id, acct, sleeve, market, perp, signal_day, valid_day, limit_price, placed_at, research) VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (e["id"], e["acct"], e["sleeve"], e["market"], int(e["perp"]), e["signal_day"], e["valid_day"], e["limit"], e["placed_at"], _js(e["research"])))
        elif t in ("EXPIRED", "SKIPPED"):
            cx.execute("UPDATE u_orders SET status=?, reason=? WHERE id=?", (t, str(e.get("reason", ""))[:80], e["id"]))
        elif t == "ENTRY":
            cx.execute("UPDATE u_orders SET status='FILLED' WHERE id=?", (e["id"],))
            self._insert(cx, e)
        elif t == "ADD":
            cx.execute("UPDATE u_positions SET entry=?, size=?, tranche=? WHERE id=?", (e["entry"], e["size"], e["tranche"], e["id"]))
        elif t == "EXIT":
            if e.get("part_of"):
                self._insert(cx, e)
                cx.execute("UPDATE u_positions SET size=? WHERE id=?", (e["left"], e["part_of"]))
            cx.execute("UPDATE u_positions SET status='CLOSED', exit_day=?, exit_at=?, exit_price=?, exit_kind=?, net_pct=?, net_krw=?, funding_pct=? WHERE id=?",
                       (e["day"], e["at"], e["price"], e["kind"], e["net_pct"], e["pnl"], e["funding"], e["id"]))
        elif t == "TRANSFER":
            cx.execute("INSERT INTO u_transfers(day, at, src, dst, gross, fee, net, arrive_day, current_weight, target_weight) VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (e["day"], e["at"], e["from"], e["to"], e["gross"], e["fee"], e["net"], e["arrive_day"], e["current"], e["target"]))
        elif t == "ARRIVE":
            cx.execute("UPDATE u_transfers SET arrived_at=? WHERE day=?", (e["at"], e["day"]))
        elif t == "MONTH":
            cx.execute("INSERT OR REPLACE INTO u_months(key, pnl, moved, vault, base) VALUES(?,?,?,?,?)", (e["key"], e["pnl"], e["moved"], e["vault"], e["base"]))
        else:
            raise ValueError("unknown event " + str(t))

    def update_marks(self, marks, at):
        """The latest price of the open positions (screen only; no rule reads it)."""
        for pid, px in marks.items():
            self.cx.execute("UPDATE u_positions SET mark=?, mark_at=? WHERE id=? AND status='OPEN'", (px, int(at), pid))

    # ---- candles
    def bars(self, market):
        return [tuple(r) for r in self.cx.execute("SELECT day, o, h, l, c, vol, val FROM u_bars WHERE market=? ORDER BY day", (market,))]

    def save_bars(self, market, rows):
        self.cx.execute("BEGIN")
        self.cx.executemany("INSERT OR REPLACE INTO u_bars VALUES(?,?,?,?,?,?,?,?)", [(market,) + tuple(r) for r in rows])
        if rows:
            self.cx.execute("DELETE FROM u_bars WHERE market=? AND day<?", (market, rows[-1][0] - BARS_KEEP))
        self.cx.execute("COMMIT")
