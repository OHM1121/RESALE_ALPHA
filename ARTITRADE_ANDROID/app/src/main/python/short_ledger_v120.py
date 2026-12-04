"""1.2.0 (#237, owner 2026-12-04): the ledger of the virtual-short strategies 기준봉(S) and MA(S) - positions, fills (executions), wallets and the market score at the BUY and at every SELL.

One SQLite file per strategy, like the coin strategies: `coin/short_ref/short_paper.sqlite3` (기준봉(S)) and `coin/short_ma/short_paper.sqlite3` (MA(S)). The table and column names follow the coin ledgers
(`wallets`, `positions`, `executions`: entry, qty0, qty, entry_fee, target, peak, mark, status, hold_until / at, side, qty, price, fees, tax, net_pnl, reason, cash_after) so the existing screens can read them;
the additions are `rule` (which of the six rules), `leg`, `trade_id`, `buy_score`, `sell_score`, `net_pct`.

Safety (the earlier freezes came from ONE shared ledger lock held for tens of seconds):
* own file, own connection, own thread: the ONLY writer is the virtual-short thread (`short_shadow_v108`); nothing here imports or touches the vendor store / its lock;
* one short transaction per event (a fill, a sale), `busy_timeout` 5 s, WAL;
* readers (the screen) use their own read-only connection (`read_only`), never the writer's;
* every failure is counted and swallowed: a ledger problem can never stop the shadow or any trading code.

Money: virtual wallets in KRW (seed per time frame like the coin wallets); one position = 10 % of the wallet's seed (never more than the cash), 1x, no leverage; prices stay in USDT, the KRW size is `notional / entry`
units, so `qty x price` = the KRW notional and every profit is the exact percentage result of the leg. Fees: taker 0.055 % / maker 0.02 % of the notional, entry fee charged at the open and shared out over the sales.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
import threading
import time
from pathlib import Path

VERSION = "SHORT_LEDGER_V120"
KST = dt.timezone(dt.timedelta(hours=9))
STRATEGIES = {"reference": ("short_ref", "기준봉(S)"), "ma": ("short_ma", "MA(S)")}
FRAMES = ("5m", "30m", "60m", "day")
RULES = ("LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR")
RULE_TITLE = {"LONG": "전매(롱)", "SHORT_SAME": "전매 기존(숏)", "SHORT_MIRROR": "전매 거울(숏)",
              "LONG_FULL": "분할(롱)", "SHORT_FULL": "분할 기존(숏)", "SHORT_FULL_MIRROR": "분할 거울(숏)"}
SEEDS = {"reference": {"5m": 2000000, "30m": 1000000, "60m": 1000000, "day": 2000000},
         "ma": {"5m": 1000000, "30m": 2000000, "60m": 2000000, "day": 2000000}}
SIZE_FRACTION = 0.10
TAKER = 0.00055
MAKER = 0.0002
DB_NAME = "short_paper.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS wallets(tf TEXT NOT NULL, rule TEXT NOT NULL, cash INTEGER NOT NULL, realized INTEGER NOT NULL DEFAULT 0, seed INTEGER NOT NULL, PRIMARY KEY(tf, rule));
CREATE TABLE IF NOT EXISTS positions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, tf TEXT NOT NULL, rule TEXT NOT NULL, leg TEXT NOT NULL, side TEXT NOT NULL, market TEXT NOT NULL, name TEXT NOT NULL,
  ref_at TEXT NOT NULL, entry_at TEXT NOT NULL, entry TEXT NOT NULL, qty0 TEXT NOT NULL, qty TEXT NOT NULL, entry_fee INTEGER NOT NULL DEFAULT 0, notional INTEGER NOT NULL DEFAULT 0,
  target TEXT NOT NULL DEFAULT '', stop TEXT NOT NULL DEFAULT '', peak TEXT NOT NULL DEFAULT '', mark TEXT NOT NULL DEFAULT '', mark_at INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'OPEN',
  hold_until TEXT NOT NULL DEFAULT '', trade_id TEXT NOT NULL, buy_score REAL, buy_score_age_s REAL, net_pct REAL, net_krw INTEGER, closed_at TEXT NOT NULL DEFAULT '',
  UNIQUE(trade_id, rule));
CREATE INDEX IF NOT EXISTS positions_by_status ON positions(status, tf);
CREATE TABLE IF NOT EXISTS executions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT NOT NULL UNIQUE, position_id INTEGER NOT NULL, tf TEXT NOT NULL, rule TEXT NOT NULL, market TEXT NOT NULL, at TEXT NOT NULL,
  side TEXT NOT NULL, qty TEXT NOT NULL, price TEXT NOT NULL, fees INTEGER NOT NULL DEFAULT 0, tax INTEGER NOT NULL DEFAULT 0, net_pnl INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL DEFAULT '',
  cash_after INTEGER NOT NULL DEFAULT 0, frac REAL, sell_score REAL, sell_score_age_s REAL);
CREATE INDEX IF NOT EXISTS executions_by_position ON executions(position_id);
"""


def _iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000.0, KST).isoformat(timespec="seconds")


def path_for(root, kind):
    return Path(root) / "coin" / STRATEGIES[kind][0] / DB_NAME


def read_only(root, kind):
    """A separate read-only connection for the screen / the hub: never shares the writer's connection or any lock."""
    p = path_for(root, kind)
    if not p.exists():
        return None
    cx = sqlite3.connect("file:%s?mode=ro" % p, uri=True, timeout=2.0)
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA busy_timeout=2000")
    return cx


class Ledger:
    """Single-writer ledger of one strategy. Methods are called from the virtual-short thread only."""

    def __init__(self, root, kind, scorer=None):
        if kind not in STRATEGIES:
            raise ValueError(kind)
        self.root, self.kind = Path(root), kind
        self.path = path_for(root, kind)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.scorer = scorer                      # callable(epoch_seconds) -> (score, age_s) or (None, None)
        self.errors = 0
        self.last_error = ""
        self._cx = None
        self._init()

    # ------------------------------------------------------------------ base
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

    def _init(self):
        cx = self._connect()
        cx.executescript(SCHEMA)
        try:                                                                     # ledgers created before 1.2.1 have no mark_at
            cols = {r["name"] for r in cx.execute("PRAGMA table_info(positions)")}
            if "mark_at" not in cols:
                cx.execute("ALTER TABLE positions ADD COLUMN mark_at INTEGER NOT NULL DEFAULT 0")
        except sqlite3.Error:
            pass
        for tf in FRAMES:
            for rule in RULES:
                seed = SEEDS[self.kind][tf]
                cx.execute("INSERT OR IGNORE INTO wallets(tf, rule, cash, realized, seed) VALUES(?,?,?,?,?)", (tf, rule, seed, 0, seed))

    def _fail(self, exc):
        self.errors += 1
        self.last_error = (type(exc).__name__ + ": " + str(exc))[:160]
        return None

    def _score(self, ms):
        try:
            if self.scorer is None:
                return None, None
            score, age = self.scorer(ms / 1000.0)
            return (None if score is None else float(score)), (None if age is None else float(age))
        except Exception:
            return None, None

    def set_seed(self, tf, seed):
        """1.2.5: the wallet money of one time frame (all rules): `seed` and `cash` move by the same amount, realised results and open positions stay. Returns the number of wallets changed."""
        try:
            cx = self._connect()
            seed = int(seed)
            changed = 0
            cx.execute("BEGIN IMMEDIATE")
            try:
                for w in cx.execute("SELECT rule, seed FROM wallets WHERE tf=?", (tf,)).fetchall():
                    if int(w["seed"]) == seed:
                        continue
                    cx.execute("UPDATE wallets SET seed=?, cash=cash+? WHERE tf=? AND rule=?", (seed, seed - int(w["seed"]), tf, w["rule"]))
                    changed += 1
                cx.execute("COMMIT")
            except Exception:
                cx.execute("ROLLBACK")
                raise
            return changed
        except Exception as exc:
            return self._fail(exc)

    # ---------------------------------------------------------------- events
    def open_position(self, trade, rule, entry, qty_note=None):
        """A leg was filled. Returns the position id (the same id for a repeated call), None on failure or a wallet without cash."""
        try:
            cx = self._connect()
            tf = trade["frame"]
            row = cx.execute("SELECT id FROM positions WHERE trade_id=? AND rule=?", (trade["id"], rule)).fetchone()
            if row:
                return int(row["id"])
            w = cx.execute("SELECT cash, seed FROM wallets WHERE tf=? AND rule=?", (tf, rule)).fetchone()
            if w is None:
                return None
            notional = int(min(w["cash"], round(w["seed"] * SIZE_FRACTION)))
            if notional <= 0:
                return None
            fee = int(round(notional * TAKER))
            qty = notional / float(entry)
            score, age = self._score(trade["filled_ms"])
            leg_side = "LONG" if rule.startswith("LONG") else "SHORT"
            symbol = trade["symbol"]
            cx.execute("BEGIN IMMEDIATE")
            try:
                cur = cx.execute(
                    "INSERT INTO positions(tf, rule, leg, side, market, name, ref_at, entry_at, entry, qty0, qty, entry_fee, notional, target, stop, peak, mark, status, hold_until, trade_id, buy_score, buy_score_age_s)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (tf, rule, rule, leg_side, symbol, symbol[:-4] if symbol.endswith("USDT") else symbol, trade.get("ref_at", ""), _iso(trade["filled_ms"]),
                     repr(float(entry)), repr(qty), repr(qty), fee, notional, "", "", repr(float(entry)), repr(float(entry)), "OPEN",
                     _iso(trade["filled_ms"] + int(trade.get("hold_hours", 0) * 3600000)), trade["id"], score, age))
                pid = int(cur.lastrowid)
                cx.execute("UPDATE wallets SET cash = cash - ? WHERE tf=? AND rule=?", (notional + fee, tf, rule))
                cash_after = cx.execute("SELECT cash FROM wallets WHERE tf=? AND rule=?", (tf, rule)).fetchone()["cash"]
                cx.execute("INSERT INTO executions(event_key, position_id, tf, rule, market, at, side, qty, price, fees, net_pnl, reason, cash_after, frac)"
                           " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           ("OPEN:%s:%s" % (trade["id"], rule), pid, tf, rule, symbol, _iso(trade["filled_ms"]), "SELL" if leg_side == "SHORT" else "BUY", repr(qty), repr(float(entry)),
                            fee, 0, "가상 체결 (공개 호가 기준, 실주문 아님)", int(cash_after), 1.0))
                cx.execute("COMMIT")
            except Exception:
                cx.execute("ROLLBACK")
                raise
            return pid
        except Exception as exc:
            return self._fail(exc)

    def record_sale(self, trade, rule, ms, frac_of_original, price, gross_pct, fee_pct, reason, final=False, funding_pct=0.0):
        """A (partial) sale / buy-back of a leg. `gross_pct` and `fee_pct` are percent of the NOTIONAL for this sale (already weighted by its fraction)."""
        try:
            cx = self._connect()
            tf = trade["frame"]
            pos = cx.execute("SELECT * FROM positions WHERE trade_id=? AND rule=?", (trade["id"], rule)).fetchone()
            if pos is None or pos["status"] == "CLOSED":
                return None
            n = cx.execute("SELECT COUNT(*) AS n FROM executions WHERE position_id=? AND event_key LIKE 'SALE:%'", (pos["id"],)).fetchone()["n"]
            key = "SALE:%s:%s:%d" % (trade["id"], rule, n)
            notional = float(pos["notional"])
            frac = max(0.0, min(1.0, float(frac_of_original)))
            gross = notional * gross_pct / 100.0
            exit_fee = notional * fee_pct / 100.0
            entry_share = pos["entry_fee"] * frac
            funding = notional * funding_pct / 100.0 if final else 0.0
            net = gross - exit_fee - entry_share + funding
            returned = notional * frac + gross - exit_fee + funding
            score, age = self._score(ms)
            qty0 = float(pos["qty0"])
            qty_now = max(0.0, float(pos["qty"]) - qty0 * frac)
            side = "BUY" if pos["side"] == "SHORT" else "SELL"
            cx.execute("BEGIN IMMEDIATE")
            try:
                cx.execute("UPDATE wallets SET cash = cash + ?, realized = realized + ? WHERE tf=? AND rule=?", (int(round(returned)), int(round(net)), tf, rule))
                cash_after = cx.execute("SELECT cash FROM wallets WHERE tf=? AND rule=?", (tf, rule)).fetchone()["cash"]
                cx.execute("INSERT INTO executions(event_key, position_id, tf, rule, market, at, side, qty, price, fees, net_pnl, reason, cash_after, frac, sell_score, sell_score_age_s)"
                           " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (key, pos["id"], tf, rule, pos["market"], _iso(ms), side, repr(qty0 * frac), repr(float(price)), int(round(exit_fee)), int(round(net)), reason,
                            int(cash_after), frac, score, age))
                if final or qty_now <= qty0 * 1e-9:
                    total = cx.execute("SELECT COALESCE(SUM(net_pnl),0) AS s FROM executions WHERE position_id=? AND event_key LIKE 'SALE:%'", (pos["id"],)).fetchone()["s"]
                    cx.execute("UPDATE positions SET qty='0', status='CLOSED', closed_at=?, net_krw=?, net_pct=? WHERE id=?",
                               (_iso(ms), int(total), (100.0 * total / notional) if notional else None, pos["id"]))
                else:
                    cx.execute("UPDATE positions SET qty=? WHERE id=?", (repr(qty_now), pos["id"]))
                cx.execute("COMMIT")
            except Exception:
                cx.execute("ROLLBACK")
                raise
            return key
        except Exception as exc:
            return self._fail(exc)

    def update_mark(self, trade, rule, price):
        """The latest price of an OPEN position (the screen's 'current price'); peak follows the favourable side."""
        try:
            cx = self._connect()
            pos = cx.execute("SELECT id, peak, side FROM positions WHERE trade_id=? AND rule=? AND status='OPEN'", (trade["id"], rule)).fetchone()
            if pos is None:
                return None
            peak = float(pos["peak"] or price)
            peak = max(peak, price) if pos["side"] == "LONG" else min(peak, price)
            cx.execute("UPDATE positions SET mark=?, peak=?, mark_at=? WHERE id=?", (repr(float(price)), repr(peak), int(time.time() * 1000), pos["id"]))
        except Exception as exc:
            return self._fail(exc)

    # ---------------------------------------------------------------- reading
    def summary(self):
        cx = self._connect()
        out = {"wallets": [dict(r) for r in cx.execute("SELECT * FROM wallets ORDER BY tf, rule")],
               "open": cx.execute("SELECT COUNT(*) AS n FROM positions WHERE status='OPEN'").fetchone()["n"],
               "closed": cx.execute("SELECT COUNT(*) AS n FROM positions WHERE status='CLOSED'").fetchone()["n"],
               "errors": self.errors, "last_error": self.last_error}
        return out
