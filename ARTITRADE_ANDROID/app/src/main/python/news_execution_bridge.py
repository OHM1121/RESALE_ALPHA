"""0.3.33: news trading (뉴스매매 > 데일리 / 주간 / 월간) order and exit bridge, PAPER only, state kept in its own SQLite file.

Flow: an accepted directive (news_directive_loader) -> `NewsBridge.enqueue` (static limits of news_risk_guard, one buy-wait row per stock, tagged
`뉴스매매 > <tier>`) -> `process_queue` (live limits of the guard: 09:10, gap, status, book; the buy limit is the first ask `LIMIT_ASK1`, never above the
directive's limit, tick-valid) -> position with its exit plan -> `on_tick` / `check_time` (exits, in this priority order):
  1. flash_drop        price falls `flash_drop_pct` (default 3 %) from the highest price of the last `flash_window_sec` (default 60 s)  -> sell ALL now
  2. stop loss         price <= the hard stop                                                                                           -> sell ALL now
  3. leader break      the leader stock (대장주) falls `leader_exit_pct` (default 3 %) from its high since the entry                  -> sell ALL now
  4. take profit       price >= entry + `take_profit_pct` (default 5 %), once                                                         -> sell 50 % (a 1-share position only arms the trailing stop)
  5. trailing stop     after the 50 % sale: price <= highest price since entry x (1 - `trailing_pct`, default 3 %)                      -> sell the rest
  6. time stop         DAILY 15:15 of the entry day, WEEKLY +7 days, MONTHLY +30 days (calendar days, 15:15), or the directive's own          -> sell ALL
Sells are marketable limits at the first bid (`LIMIT_BID1`, paper fill without slippage, fee + tax only, R35); only sessions 09:00 ~ 15:30 are traded.

Restart: every queue row, position (with its highest price, leader high, 50 % flag), execution and the directive ledger are committed to SQLite at the moment of change
(the highest price at most once per second and always before an exit); `NewsBridge(db)` reloads them. Lost on restart by design: the 60-second price window of flash_drop.

Safety: PAPER only - `LIVE_ENABLED` is False and a sender that says `live=True` is refused. A real Kiwoom sender needs the owner's decision on every open item of
docs/artitrade/LIVE_TRADING_PRECONDITIONS.md (R28). Never touches the vendor store, another strategy's wallet or an existing ledger; SQLite ledger rows are never deleted by this module.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
import time
from collections import deque
from pathlib import Path

import news_risk_guard as G
from news_directive_loader import TIER_LABEL, tier_tag

VERSION = "NEWS_EXECUTION_BRIDGE_V0333"
KST = dt.timezone(dt.timedelta(hours=9))
LIVE_ENABLED = False
DB_NAME = "news_trading.sqlite3"
STRATEGY_KEY = "news"

DEFAULT_TP_PCT = 5.0
DEFAULT_TRAIL_PCT = 3.0
DEFAULT_FLASH_PCT = 3.0
DEFAULT_FLASH_WINDOW = 60
DEFAULT_LEADER_PCT = 3.0
TIME_STOP_CLOCK = dt.time(15, 15, 0)
TIME_STOP_DAYS = {"DAILY": 0, "WEEKLY": 7, "MONTHLY": 30}
SESSION_START = dt.time(9, 0, 0)
SESSION_END = dt.time(15, 30, 0)
PEAK_PERSIST_SECONDS = 1.0
MAX_PRIORITY = 2                                   # owner 12-21: only the 1st and 2nd choice of a directive are bought
MAX_DIRECTIVE_AGE_DAYS = 7                         # waiting orders have no time limit (owner 12-21): an old file found late is not queued
POST_SALE_FRAME = {"DAILY": "5m", "WEEKLY": "60m", "MONTHLY": "day"}      # post_exit_high_v053 windows: 5 / 10 / 15 KRX trading days
MIGRATIONS = (("news_executions", "basis", "TEXT NOT NULL DEFAULT ''"), ("news_positions", "post_peak", "INTEGER NOT NULL DEFAULT 0"),
              ("news_positions", "post_peak_at", "TEXT NOT NULL DEFAULT ''"), ("news_positions", "post_until", "TEXT NOT NULL DEFAULT ''"))

EXIT_FLASH, EXIT_STOP, EXIT_LEADER, EXIT_TP, EXIT_TRAIL, EXIT_TIME = "FLASH_DROP", "STOP_LOSS", "LEADER_BREAK", "TAKE_PROFIT_50", "TRAILING_STOP", "TIME_STOP"
EXIT_LABEL = {EXIT_FLASH: "급락 즉시매도", EXIT_STOP: "손절", EXIT_LEADER: "대장주 이탈", EXIT_TP: "50% 분할익절", EXIT_TRAIL: "트레일링 스톱", EXIT_TIME: "타임스톱"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS news_queue(
  id INTEGER PRIMARY KEY, client_id TEXT NOT NULL UNIQUE, directive_id TEXT NOT NULL, tier TEXT NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL DEFAULT '',
  qty INTEGER NOT NULL DEFAULT 0, budget_krw INTEGER NOT NULL DEFAULT 0, limit_price INTEGER NOT NULL, prev_close INTEGER NOT NULL DEFAULT 0, plan_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'WAITING', wait_reason TEXT NOT NULL DEFAULT '', reserved INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, expires_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS news_positions(
  id INTEGER PRIMARY KEY, queue_id INTEGER NOT NULL, directive_id TEXT NOT NULL, tier TEXT NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL DEFAULT '',
  qty INTEGER NOT NULL, qty_open INTEGER NOT NULL, entry_price INTEGER NOT NULL, cost INTEGER NOT NULL, buy_fee INTEGER NOT NULL DEFAULT 0, opened_at TEXT NOT NULL,
  stop_price INTEGER NOT NULL, tp_pct REAL NOT NULL, trail_pct REAL NOT NULL, flash_pct REAL NOT NULL, flash_window INTEGER NOT NULL, time_stop_at TEXT NOT NULL,
  leader_code TEXT NOT NULL DEFAULT '', leader_pct REAL NOT NULL DEFAULT 0, leader_peak INTEGER NOT NULL DEFAULT 0, peak INTEGER NOT NULL, partial_done INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'OPEN', closed_at TEXT, exit_reason TEXT NOT NULL DEFAULT '', realized INTEGER NOT NULL DEFAULT 0, mark INTEGER NOT NULL DEFAULT 0, mark_at TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS news_executions(
  id INTEGER PRIMARY KEY, client_id TEXT NOT NULL UNIQUE, position_id INTEGER NOT NULL, queue_id INTEGER NOT NULL, tier TEXT NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL DEFAULT '',
  side TEXT NOT NULL, qty INTEGER NOT NULL, price INTEGER NOT NULL, amount INTEGER NOT NULL, fee INTEGER NOT NULL DEFAULT 0, tax INTEGER NOT NULL DEFAULT 0, net_profit INTEGER,
  reason TEXT NOT NULL DEFAULT '', order_type TEXT NOT NULL DEFAULT 'LIMIT', price_ref TEXT NOT NULL DEFAULT '', filled_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS news_state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_news_pos_status ON news_positions(status);
CREATE INDEX IF NOT EXISTS idx_news_q_status ON news_queue(status);
"""


def db_path(root):
    return Path(root) / "stock" / "news" / DB_NAME


def _iso(t):
    return t.astimezone(KST).isoformat(timespec="seconds")


def _parse(s):
    t = dt.datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=KST)


def in_session(now):
    t = now.astimezone(KST)
    return t.weekday() < 5 and SESSION_START <= t.time() < SESSION_END


class PaperSender:
    """PAPER order sender: a marketable limit order fills at its own limit price, whole size (the guard already required the first ask to cover the size).
    Idempotent by client id (a repeated send returns the first answer). The real Kiwoom sender is NOT part of this version."""
    live = False

    def __init__(self):
        self.sent = {}

    def send(self, intent):
        cid = intent["client_id"]
        if cid in self.sent:
            return self.sent[cid]
        ans = {"client_id": cid, "status": "FILLED", "filled_qty": int(intent["qty"]), "price": int(intent["price"])}
        self.sent[cid] = ans
        return ans


class NewsBridge:
    def __init__(self, root_or_db, sender=None, loss_pct=G.LOSS_PCT_MAX, max_priority=MAX_PRIORITY):
        self.max_priority = int(max_priority)
        p = Path(root_or_db)
        self.path = p if p.suffix == ".sqlite3" else db_path(p)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.sender = sender or PaperSender()
        if LIVE_ENABLED is not False or getattr(self.sender, "live", False):
            raise RuntimeError("news trading is PAPER only in this version (R28 / R15): a live sender is refused")
        self.loss_pct = loss_pct
        self._lock = threading.RLock()
        self._cx = sqlite3.connect(str(self.path), timeout=10, check_same_thread=False)
        self._cx.row_factory = sqlite3.Row
        self._cx.execute("PRAGMA journal_mode=WAL")
        self._cx.execute("PRAGMA synchronous=FULL")
        self._cx.executescript(SCHEMA)
        for table, column, kind in MIGRATIONS:           # additive only: existing rows are kept
            if column not in [r[1] for r in self._cx.execute(f"PRAGMA table_info({table})")]:
                self._cx.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        self._cx.commit()
        self.positions = {}          # id -> dict (OPEN only)
        self.queue = {}              # id -> dict (WAITING only)
        self.last = {}               # code -> last price
        self._hist = {}              # code -> deque[(epoch, price)]
        self._dirty = {}             # position id -> monotonic time of the last persisted peak
        self.restored = self.restore()

    # ------------------------------------------------------------ persistence
    def restore(self):
        """Reload the in-memory state from SQLite (called on construction = on every restart)."""
        with self._lock:
            self.positions = {r["id"]: dict(r) for r in self._cx.execute("SELECT * FROM news_positions WHERE status='OPEN'")}
            self.queue = {r["id"]: dict(r) for r in self._cx.execute("SELECT * FROM news_queue WHERE status='WAITING'")}
            self.tracking = {r["id"]: dict(r) for r in self._cx.execute("SELECT * FROM news_positions WHERE status='CLOSED' AND post_until<>''")}
            for p in self.positions.values():
                if p["mark"] > 0:
                    self.last[p["code"]] = p["mark"]
            return {"positions": len(self.positions), "waiting": len(self.queue)}

    def close(self):
        with self._lock:
            self.flush()
            self._cx.close()

    def flush(self):
        """Persist every highest price / mark now (before an exit and on shutdown)."""
        with self._lock:
            for p in self.positions.values():
                self._save_track(p)
            self._cx.commit()

    def _save_track(self, p):
        self._cx.execute("UPDATE news_positions SET peak=?, mark=?, mark_at=?, leader_peak=?, partial_done=?, qty_open=? WHERE id=?",
                         (p["peak"], p["mark"], p["mark_at"], p["leader_peak"], p["partial_done"], p["qty_open"], p["id"]))
        self._dirty[p["id"]] = time.monotonic()

    def _held_pending(self, exclude_queue_id=None):
        held = [{"code": p["code"], "cost": p["entry_price"] * p["qty_open"]} for p in self.positions.values()]
        pend = [{"code": q["code"], "reserved": q["reserved"]} for q in self.queue.values() if q["id"] != exclude_queue_id]
        return held, pend

    # ------------------------------------------------------------ queue
    def _plan(self, o, tier):
        return {"stop_loss_price": o.get("stop_loss_price", 0), "stop_loss_pct": o.get("stop_loss_pct", 0.0), "take_profit_pct": o.get("take_profit_pct") or DEFAULT_TP_PCT,
                "trailing_pct": o.get("trailing_pct") or DEFAULT_TRAIL_PCT, "flash_drop_pct": o.get("flash_drop_pct") or DEFAULT_FLASH_PCT,
                "flash_window_sec": o.get("flash_window_sec") or DEFAULT_FLASH_WINDOW, "time_stop_at": o.get("time_stop_at") or "", "time_stop_days": o.get("time_stop_days", -1.0),
                "leader_code": o.get("leader_code") or "", "leader_exit_pct": o.get("leader_exit_pct") or DEFAULT_LEADER_PCT, "etf": bool(o.get("etf")),
                "min_trading_value_krw": o.get("min_trading_value_krw", 0), "max_entry_gap_pct": o.get("max_entry_gap_pct", 0.0),
                "reason": str(o.get("reason") or ""), "rank": int(o.get("rank") or 0)}

    def enqueue(self, result, now=None):
        """Register the orders of one accepted TRADE directive as buy-wait rows. Idempotent (client id = directive id + code). Returns one dict per order:
        {code, status: QUEUED | EXISTS | REJECTED, reasons}. A rejected order is written with status REJECTED (R30: nothing disappears without a reason)."""
        now = (now or dt.datetime.now(KST)).astimezone(KST)
        d = result.directive
        out = []
        if d is None or result.status not in ("NEW", "NO_TRADE"):
            return out
        stale = ""
        if d.tier == "DAILY" and d.date != now.date().isoformat():       # GEM #004 accepted: a daily directive of another day is never queued
            stale = "DAILY_DIRECTIVE_NOT_TODAY"
        elif (now.date() - dt.date.fromisoformat(d.date)).days > MAX_DIRECTIVE_AGE_DAYS:
            stale = "DIRECTIVE_OLDER_THAN_7_DAYS"
        with self._lock:
            newer = self._cx.execute("SELECT 1 FROM news_queue WHERE tier=? AND directive_id>?", (d.tier, d.directive_id)).fetchone()
            if not newer and not stale:          # orders have no time limit: the newer directive of the tier (also NO_TRADE) replaces the waiting rows; positions are never touched
                for q in list(self.queue.values()):
                    if q["tier"] == d.tier and q["directive_id"] < d.directive_id:
                        self._set_queue(q, "CANCELED", "SUPERSEDED_BY_NEWER_DIRECTIVE", now)
            if not result.tradable:
                return out
            for place, o in enumerate(d.orders, 1):
                od = o.to_dict()
                od["tier"] = d.tier
                od["rank"] = o.priority or place
                cid = f"{d.directive_id}:{o.code}"
                if self._cx.execute("SELECT 1 FROM news_queue WHERE client_id=?", (cid,)).fetchone():
                    out.append({"code": o.code, "status": "EXISTS", "reasons": []})
                    continue
                held, pend = self._held_pending()
                g = G.static_check(od, held, pend, self.loss_pct)
                valid = ""                      # owner 12-21: a buy order has no time limit (valid_until is not applied)
                reserved = g.amount if g.amount else 0
                blocked = stale or ("SUPERSEDED_BY_NEWER_DIRECTIVE" if newer else "PRIORITY_BELOW_2" if od["rank"] > self.max_priority else "")
                if blocked:
                    g.allowed, g.reasons, reserved = False, [blocked], 0
                status = "WAITING" if g.allowed else "REJECTED"
                cur = self._cx.execute("INSERT INTO news_queue(client_id,directive_id,tier,code,name,qty,budget_krw,limit_price,prev_close,plan_json,status,wait_reason,reserved,created_at,expires_at,updated_at) "
                                       "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                       (cid, d.directive_id, d.tier, o.code, o.name, g.qty or o.qty, o.budget_krw, o.limit_price, o.prev_close, json.dumps(self._plan(od, d.tier), ensure_ascii=False),
                                        status, "" if g.allowed else g.text, reserved, _iso(now), valid, _iso(now)))
                self._cx.commit()
                if g.allowed:
                    self.queue[cur.lastrowid] = dict(self._cx.execute("SELECT * FROM news_queue WHERE id=?", (cur.lastrowid,)).fetchone())
                out.append({"code": o.code, "status": "QUEUED" if g.allowed else "REJECTED", "reasons": list(g.reasons)})
        return out

    def _set_queue(self, q, status=None, reason=None, now=None):
        status = status or q["status"]
        reason = q["wait_reason"] if reason is None else reason
        self._cx.execute("UPDATE news_queue SET status=?, wait_reason=?, updated_at=? WHERE id=?", (status, reason, _iso(now or dt.datetime.now(KST)), q["id"]))
        self._cx.commit()
        q["status"], q["wait_reason"] = status, reason
        if status != "WAITING":
            self.queue.pop(q["id"], None)

    def process_queue(self, now, quotes, status):
        """One pass over the waiting rows. quotes: code -> {ask1, ask1_qty, bid1, open, prev_close, price, trading_value, stamp}; status: code -> {halted, administrative, warning, etf}.
        Returns [(code, action, text)] with action FILLED | WAIT | CANCELED | EXPIRED."""
        now = now.astimezone(KST)
        acts = []
        with self._lock:
            for q in sorted(self.queue.values(), key=lambda x: x["id"]):
                if q["expires_at"] and now >= _parse(q["expires_at"]):      # only rows an older version wrote
                    self._set_queue(q, "EXPIRED", "VALID_UNTIL_PASSED", now)
                    acts.append((q["code"], "EXPIRED", "VALID_UNTIL_PASSED"))
                    continue
                plan = json.loads(q["plan_json"])
                same_day = q["directive_id"][:8] == now.strftime("%Y%m%d")        # the directive's previous close is true on its own day only
                order = {"code": q["code"], "tier": q["tier"], "side": "BUY", "limit_price": q["limit_price"], "qty": q["qty"], "budget_krw": q["budget_krw"], "prev_close": q["prev_close"] if same_day else 0,
                         "stop_loss_price": plan["stop_loss_price"], "stop_loss_pct": plan["stop_loss_pct"],
                         "min_trading_value_krw": plan.get("min_trading_value_krw", 0), "max_entry_gap_pct": plan.get("max_entry_gap_pct", 0.0)}
                held, pend = self._held_pending(exclude_queue_id=q["id"])
                quote = dict(quotes.get(q["code"]) or {})
                if same_day and not quote.get("prev_close") and q["prev_close"]:
                    quote["prev_close"] = q["prev_close"]
                st = (status or {}).get(q["code"])
                g = G.evaluate(order, {"now": now, "held": held, "pending": pend, "status": {q["code"]: st} if isinstance(st, dict) else {}, "quote": quote, "loss_pct": self.loss_pct})
                if not g.allowed:
                    if g.transient:
                        if q["wait_reason"] != g.text:
                            self._set_queue(q, reason=g.text, now=now)
                        acts.append((q["code"], "WAIT", g.text))
                    else:
                        self._set_queue(q, "CANCELED", g.text, now)
                        acts.append((q["code"], "CANCELED", g.text))
                    continue
                self._buy(q, plan, g, quote, now)
                acts.append((q["code"], "FILLED", f"{g.qty}주 {g.price}원"))
        return acts

    def _time_stop_at(self, plan, tier, opened):
        if plan.get("time_stop_at"):
            return plan["time_stop_at"]
        days = plan.get("time_stop_days", -1.0)
        days = TIME_STOP_DAYS.get(tier, 0) if days is None or days < 0 else days
        d = opened.date() + dt.timedelta(days=int(days))
        return _iso(dt.datetime.combine(d, TIME_STOP_CLOCK, tzinfo=KST))

    def _buy(self, q, plan, g, quote, now):
        cid = "B:" + q["client_id"]
        ans = self.sender.send({"client_id": cid, "side": "BUY", "code": q["code"], "qty": g.qty, "price": g.price, "order_type": "LIMIT", "price_ref": "ASK1", "tag": tier_tag(q["tier"]), "paper": True})
        if ans.get("status") != "FILLED" or int(ans.get("filled_qty") or 0) != g.qty:
            self._set_queue(q, reason="SENDER_NOT_FILLED:" + str(ans.get("status")), now=now)
            return
        price, qty = int(ans["price"]), g.qty
        cost = price * qty
        fee = int(round(cost * G.FEE_RATE))
        leader = plan.get("leader_code") or ""
        leader_px = int(self.last.get(leader, 0)) if leader else 0
        with self._cx:
            cur = self._cx.execute("INSERT INTO news_positions(queue_id,directive_id,tier,code,name,qty,qty_open,entry_price,cost,buy_fee,opened_at,stop_price,tp_pct,trail_pct,flash_pct,flash_window,time_stop_at,"
                                   "leader_code,leader_pct,leader_peak,peak,partial_done,mark,mark_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)",
                                   (q["id"], q["directive_id"], q["tier"], q["code"], q["name"], qty, qty, price, cost, fee, _iso(now), g.stop_price, float(plan["take_profit_pct"]), float(plan["trailing_pct"]),
                                    float(plan["flash_drop_pct"]), int(plan["flash_window_sec"]), self._time_stop_at(plan, q["tier"], now), leader, float(plan["leader_exit_pct"]) if leader else 0.0,
                                    leader_px, price, price, _iso(now)))
            pid = cur.lastrowid
            basis = (f"매수 근거: [지시서 {q['directive_id']} · {plan.get('rank') or '-'}순위] {plan.get('reason') or '지시서에 사유 없음'} "
                     f"| 지정가 {q['limit_price']:,}원 · 매수가 {price:,}원 · 수량 {qty}주 · 손절 {g.stop_price:,}원")
            self._cx.execute("INSERT INTO news_executions(client_id,position_id,queue_id,tier,code,name,side,qty,price,amount,fee,tax,net_profit,reason,order_type,price_ref,filled_at,basis) "
                             "VALUES(?,?,?,?,?,?,'BUY',?,?,?,?,0,NULL,'ENTRY','LIMIT','ASK1',?,?)", (cid, pid, q["id"], q["tier"], q["code"], q["name"], qty, price, cost, fee, _iso(now), basis))
            self._cx.execute("UPDATE news_queue SET status='FILLED', wait_reason='', updated_at=? WHERE id=?", (_iso(now), q["id"]))
        q["status"] = "FILLED"
        self.queue.pop(q["id"], None)
        self.positions[pid] = dict(self._cx.execute("SELECT * FROM news_positions WHERE id=?", (pid,)).fetchone())
        self.last[q["code"]] = price
        self._dirty[pid] = time.monotonic()

    # ------------------------------------------------------------ exits
    def on_tick(self, code, price, now, bid1=None):
        """Feed one trade price (any stock: held, leader). Returns the list of exit actions executed by this tick."""
        price = int(price)
        if price <= 0:
            return []
        now = now.astimezone(KST)
        acts = []
        with self._lock:
            self.last[code] = price
            h = self._hist.setdefault(code, deque())
            h.append((now.timestamp(), price))
            horizon = now.timestamp() - max([60] + [p["flash_window"] for p in self.positions.values()])
            while h and h[0][0] < horizon:
                h.popleft()
            for pid in list(self.positions):
                p = self.positions.get(pid)
                if p is None:
                    continue
                if p["code"] == code:
                    p["mark"], p["mark_at"] = price, _iso(now)
                    if price > p["peak"]:
                        p["peak"] = price
                    if time.monotonic() - self._dirty.get(pid, 0.0) >= PEAK_PERSIST_SECONDS:
                        self._save_track(p)
                        self._cx.commit()
                if p["leader_code"] and p["leader_code"] == code and price > p["leader_peak"]:
                    p["leader_peak"] = price
                a = self._decide(p, now, bid1 if p["code"] == code else None)
                if a:
                    acts.append(a)
        return acts

    def check_time(self, now):
        """Time stops need no tick: call this every few seconds (and on start, after a restart)."""
        now = now.astimezone(KST)
        acts = []
        with self._lock:
            for pid in list(self.positions):
                p = self.positions.get(pid)
                if p and now >= _parse(p["time_stop_at"]) and in_session(now):
                    a = self._sell(p, p["qty_open"], int(self.last.get(p["code"], p["mark"] or p["entry_price"])), EXIT_TIME, now)
                    if a:
                        acts.append(a)
        return acts

    def _decide(self, p, now, bid1):
        code, px = p["code"], int(self.last.get(p["code"], 0))
        if px <= 0 or not in_session(now):
            return None
        sell_px = int(bid1) if bid1 else px
        # 1 flash drop
        win = float(p["flash_window"])
        since = max(now.timestamp() - win, _parse(p["opened_at"]).timestamp())
        hi = max([v for t, v in self._hist.get(code, ()) if t >= since] or [px])
        if hi > px and (hi - px) * 10000 >= int(round(p["flash_pct"] * 100)) * hi:
            return self._sell(p, p["qty_open"], sell_px, EXIT_FLASH, now)
        # 2 stop loss
        if px <= p["stop_price"]:
            return self._sell(p, p["qty_open"], sell_px, EXIT_STOP, now)
        # 3 leader break
        if p["leader_code"] and p["leader_peak"] > 0:
            lp = int(self.last.get(p["leader_code"], 0))
            if lp > 0 and (p["leader_peak"] - lp) * 10000 >= int(round(p["leader_pct"] * 100)) * p["leader_peak"]:
                return self._sell(p, p["qty_open"], sell_px, EXIT_LEADER, now)
        # 4 take profit 50 %
        if not p["partial_done"] and px * 10000 >= p["entry_price"] * (10000 + int(round(p["tp_pct"] * 100))):
            half = p["qty_open"] // 2
            if half < 1:
                p["partial_done"] = 1                      # one share: nothing to split, the trailing stop is armed
                self._save_track(p)
                self._cx.commit()
            else:
                a = self._sell(p, half, sell_px, EXIT_TP, now)
                if p["id"] in self.positions:
                    p["partial_done"] = 1
                    self._save_track(p)
                    self._cx.commit()
                return a
        # 5 trailing stop (armed by the 50 % sale)
        if p["partial_done"] and px * 10000 <= p["peak"] * (10000 - int(round(p["trail_pct"] * 100))):
            return self._sell(p, p["qty_open"], sell_px, EXIT_TRAIL, now)
        # 6 time stop
        if now >= _parse(p["time_stop_at"]):
            return self._sell(p, p["qty_open"], sell_px, EXIT_TIME, now)
        return None

    def _sell(self, p, qty, price, reason, now):
        qty = min(int(qty), p["qty_open"])
        if qty < 1 or price <= 0:
            return None
        price = G.round_down_to_tick(price, bool(json.loads(self._queue_plan(p["queue_id"])).get("etf")))
        self._save_track(p)                                 # the highest price is on disk before the order leaves
        cid = f"S:{p['id']}:{reason}:{p['qty_open']}"
        ans = self.sender.send({"client_id": cid, "side": "SELL", "code": p["code"], "qty": qty, "price": price, "order_type": "LIMIT", "price_ref": "BID1", "tag": tier_tag(p["tier"]), "paper": True})
        if ans.get("status") != "FILLED" or int(ans.get("filled_qty") or 0) != qty:
            return None
        amount = price * qty
        fee = int(round(amount * G.FEE_RATE))
        tax = int(round(amount * G.SELL_TAX_RATE))
        closing = qty == p["qty_open"]
        buy_fee = p["buy_fee"] - int(round(p["buy_fee"] * (p["qty"] - p["qty_open"]) / p["qty"])) if closing else int(round(p["buy_fee"] * qty / p["qty"]))
        net = (price - p["entry_price"]) * qty - fee - tax - buy_fee
        basis = self._sell_basis(p, qty, price, reason)
        with self._cx:
            self._cx.execute("INSERT INTO news_executions(client_id,position_id,queue_id,tier,code,name,side,qty,price,amount,fee,tax,net_profit,reason,order_type,price_ref,filled_at,basis) "
                             "VALUES(?,?,?,?,?,?,'SELL',?,?,?,?,?,?,?,'LIMIT','BID1',?,?)", (cid, p["id"], p["queue_id"], p["tier"], p["code"], p["name"], qty, price, amount, fee, tax, net, reason, _iso(now), basis))
            p["qty_open"] -= qty
            p["realized"] += net
            if p["qty_open"] == 0:
                p["status"], p["closed_at"], p["exit_reason"] = "CLOSED", _iso(now), reason
            self._cx.execute("UPDATE news_positions SET qty_open=?, realized=?, status=?, closed_at=?, exit_reason=?, peak=?, mark=?, mark_at=?, partial_done=?, leader_peak=? WHERE id=?",
                             (p["qty_open"], p["realized"], p["status"], p["closed_at"], p["exit_reason"], p["peak"], p["mark"], p["mark_at"], 1 if reason == EXIT_TP else p["partial_done"], p["leader_peak"], p["id"]))
        if p["status"] == "CLOSED":
            self.positions.pop(p["id"], None)
            p["post_peak"], p["post_peak_at"], p["post_until"] = price, _iso(now), self._post_until(p["tier"], now)     # keep watching the high after the full sale
            self._cx.execute("UPDATE news_positions SET post_peak=?, post_peak_at=?, post_until=? WHERE id=?", (p["post_peak"], p["post_peak_at"], p["post_until"], p["id"]))
            self._cx.commit()
            self.tracking[p["id"]] = p
        return {"position_id": p["id"], "code": p["code"], "tier": p["tier"], "reason": reason, "qty": qty, "price": price, "net_profit": net, "closed": p["status"] == "CLOSED"}

    def _sell_basis(self, p, qty, price, reason):
        plan = json.loads(self._queue_plan(p["queue_id"]))
        rule = {EXIT_STOP: f"손절가 {p['stop_price']:,}원 이탈", EXIT_TP: f"익절 +{p['tp_pct']:g}% 도달, 50% 분할",
                EXIT_TRAIL: f"고점 {p['peak']:,}원 대비 -{p['trail_pct']:g}%", EXIT_FLASH: f"{p['flash_window']}초 안에 -{p['flash_pct']:g}%",
                EXIT_LEADER: f"대장주 {p['leader_code']} 고점 대비 -{p['leader_pct']:g}%", EXIT_TIME: f"보유 기한 {p['time_stop_at'][:16].replace('T', ' ')}"}.get(reason, reason)
        return (f"매도 근거: {EXIT_LABEL.get(reason, reason)} ({rule}) | 매수가 {p['entry_price']:,}원 → 매도가 {price:,}원 · {qty}주 "
                f"| 매수 근거: [지시서 {p['directive_id']}] {plan.get('reason') or '지시서에 사유 없음'}")

    # ------------------------------------------------------------ high after the full sale
    def _post_until(self, tier, sold):
        try:
            from post_exit_high_v053 import deadline
            return _iso(deadline(_iso(sold), "stock", POST_SALE_FRAME.get(tier, "60m")))
        except Exception:                                  # noqa: BLE001 - calendar fallback, never a failed sale
            days = {"DAILY": 7, "WEEKLY": 14, "MONTHLY": 21}.get(tier, 14)
            return _iso(dt.datetime.combine(sold.date() + dt.timedelta(days=days), SESSION_END, tzinfo=KST))

    def tracking_codes(self, now):
        with self._lock:
            return sorted({p["code"] for p in self.tracking.values() if _parse(p["post_until"]) >= now})

    def track_after_exit(self, code, price, at, now):
        """A price observed at `at`: raises the post-sale high of closed positions of this stock sold before that moment."""
        price = int(price)
        if price <= 0 or at is None or not in_session(at):
            return
        with self._lock:
            for p in self.tracking.values():
                if p["code"] == code and _parse(p["closed_at"]) < at <= _parse(p["post_until"]) and price > p["post_peak"]:
                    p["post_peak"], p["post_peak_at"] = price, _iso(at)
                    self._cx.execute("UPDATE news_positions SET post_peak=?, post_peak_at=? WHERE id=?", (price, p["post_peak_at"], p["id"]))
                    self._cx.commit()

    def _queue_plan(self, queue_id):
        r = self._cx.execute("SELECT plan_json FROM news_queue WHERE id=?", (queue_id,)).fetchone()
        return r[0] if r else "{}"

    def set_state(self, key, value):
        with self._lock:
            self._cx.execute("INSERT INTO news_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value, ensure_ascii=False)))
            self._cx.commit()

    # ------------------------------------------------------------ reading
    def state_summary(self):
        with self._lock:
            held, pend = self._held_pending()
            return {"open_positions": len(self.positions), "waiting": len(self.queue), "slots_used": len(G.slots_used(held, pend)), "slots_max": G.MAX_SLOTS,
                    "committed_krw": G.committed_krw(held, pend), "seed_krw": G.SEED_KRW}


# ---------------------------------------------------------------- hub record (read only, own connection)
def _ro(root):
    p = db_path(root)
    if not p.is_file():
        return None
    cx = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=5)
    cx.row_factory = sqlite3.Row
    return cx


def _empty_tiers():
    return {t: {"label": TIER_LABEL[t], "held": 0, "pending": 0, "closed": 0, "invested": 0, "realized": 0, "unrealized": 0} for t in ("DAILY", "WEEKLY", "MONTHLY")}


def ledger_record(root):
    """The ledger the screens read: out['stock']['news']['ledger']. Every failure becomes a diagnostic row, never an exception."""
    try:
        cx = _ro(root)
        if cx is None:
            return None
        try:
            return _build(cx)
        finally:
            cx.close()
    except Exception as exc:
        return {"load_diagnostic": {"stage": "NEWS_LEDGER_ERROR", "error": type(exc).__name__ + ": " + str(exc)[:100]}}


def _fee_sell(amount):
    return int(round(amount * G.FEE_RATE)) + int(round(amount * G.SELL_TAX_RATE))


def _last_read(cx):
    try:
        r = cx.execute("SELECT value FROM news_state WHERE key='last_read'").fetchone()
        return json.loads(r[0]) if r else None
    except (ValueError, sqlite3.Error):
        return None


def _wait_basis(plan_json, directive_id):
    try:
        plan = json.loads(plan_json)
    except ValueError:
        return ""
    return f"[지시서 {directive_id} · {plan.get('rank') or '-'}순위] {plan.get('reason') or '지시서에 사유 없음'}"


def _post_sale(pos):
    """The post-sale cells of the history screen for one SELL row."""
    peak = int(pos.get("post_peak") or 0)
    if pos.get("status") != "CLOSED" or peak <= 0:
        return {"post_sale_state": "전량 매도 전"}
    until = str(pos.get("post_until") or "")
    done = bool(until) and _parse(until) < dt.datetime.now(KST)
    out = {"post_sale_peak": peak, "post_sale_anchor_kind": "FULL_SALE", "post_sale_peak_at": pos.get("post_peak_at") or "",
           "post_sale_state": ("추적 종료" if done else "추적 중") + f" (~{until[5:10]})"}
    if pos.get("entry_price"):
        out["post_sale_peak_pct_from_buy"] = (peak - pos["entry_price"]) * 100.0 / pos["entry_price"]
    return out


def _build(cx):
    tiers = _empty_tiers()
    positions, pending, execs = [], [], []
    realized_total = 0
    pos_rows = {}
    for r in cx.execute("SELECT * FROM news_positions ORDER BY id"):
        t = r["tier"]
        pos_rows[r["id"]] = dict(r)
        realized_total += r["realized"]
        tiers[t]["realized"] += r["realized"]
        if r["status"] != "OPEN":
            tiers[t]["closed"] += 1
            continue
        mark = r["mark"] or r["entry_price"]
        value = mark * r["qty_open"]
        cost_open = r["entry_price"] * r["qty_open"]
        buy_fee_open = int(round(r["buy_fee"] * r["qty_open"] / r["qty"]))
        unreal = value - _fee_sell(value) - cost_open - buy_fee_open
        tiers[t]["held"] += 1
        tiers[t]["invested"] += cost_open
        tiers[t]["unrealized"] += unreal
        positions.append({"position_id": r["id"], "code": r["code"], "name": r["name"] or r["code"], "qty": r["qty_open"], "entry_price": r["entry_price"], "buy_amount": cost_open, "mark": mark,
                          "last_price": mark, "unrealized_pnl": unreal, "unrealized_pct": (unreal / cost_open * 100.0) if cost_open else 0.0, "stop_price": r["stop_price"], "peak": r["peak"],
                          "partial_done": bool(r["partial_done"]), "time_stop_at": r["time_stop_at"], "leader_code": r["leader_code"], "opened_at": r["opened_at"], "buy_at": r["opened_at"],
                          "status": "OPEN", "strategy": STRATEGY_KEY, "tf": "news", "news_tier": t, "news_tier_label": TIER_LABEL[t], "news_tag": tier_tag(t), "directive_id": r["directive_id"]})
    for r in cx.execute("SELECT * FROM news_queue WHERE status='WAITING' ORDER BY id"):
        t = r["tier"]
        tiers[t]["pending"] += 1
        pending.append({"queue_id": r["id"], "code": r["code"], "name": r["name"] or r["code"], "qty": r["qty"], "limit_price": r["limit_price"], "target_price": r["limit_price"], "price": r["limit_price"],
                        "reserved": r["reserved"], "status_label": "대기 중", "wait_reason": r["wait_reason"] or "WAITING_FOR_ENTRY_CONDITIONS", "created_at": r["created_at"], "expires_at": r["expires_at"], "status": "WAITING",
                        "strategy": STRATEGY_KEY, "tf": "news", "news_tier": t, "news_tier_label": TIER_LABEL[t], "news_tag": tier_tag(t), "directive_id": r["directive_id"],
                        "basis": _wait_basis(r["plan_json"], r["directive_id"])})
    for r in cx.execute("SELECT * FROM news_executions ORDER BY id"):
        t = r["tier"]
        row = dict(r)
        pos = pos_rows.get(r["position_id"]) or {}
        execs.append({"execution_id": r["id"], "position_id": r["position_id"], "code": r["code"], "name": r["name"] or r["code"], "side": r["side"], "qty": r["qty"], "price": r["price"], "amount": r["amount"],
                      "fee": r["fee"], "tax": r["tax"], "net_profit": r["net_profit"], "reason": r["reason"], "filled_at": r["filled_at"], "order_type": r["order_type"], "price_ref": r["price_ref"],
                      "strategy": STRATEGY_KEY, "tf": "news", "news_tier": t, "news_tier_label": TIER_LABEL[t], "news_tag": tier_tag(t),
                      "basis": row.get("basis") or "", "verified_trade_basis": row.get("basis") or "", "entry_price": pos.get("entry_price"), "buy_price": pos.get("entry_price")})
        if r["side"] == "SELL":
            execs[-1].update(_post_sale(pos))
    unreal_total = sum(p["unrealized_pnl"] for p in positions)
    invested = sum(p["buy_amount"] for p in positions)
    reserved = sum(p["reserved"] for p in pending)
    slots = {p["code"] for p in positions} | {p["code"] for p in pending}
    return {"positions": positions, "pending": pending, "executions": execs, "realized_pnl": realized_total, "unrealized_pnl": unreal_total, "total_pnl": realized_total + unreal_total,
            "accounts": [{"tf": "news", "seed": G.SEED_KRW, "cash": G.SEED_KRW + realized_total - invested, "reserved": reserved}],
            "news": {"tiers": tiers, "slots_used": len(slots), "slots_max": G.MAX_SLOTS, "seed_krw": G.SEED_KRW, "paper_only": True, "last_read": _last_read(cx)},
            "load_diagnostic": {"stage": "OK", "source": VERSION}}


def add_to_hub(out, root):
    """out['stock']['news']['ledger'] - only once the news file exists (a program that never received a directive shows nothing new)."""
    rec = ledger_record(root)
    if rec is None:
        return out
    out.setdefault("stock", {}).setdefault(STRATEGY_KEY, {})["ledger"] = rec
    return out
