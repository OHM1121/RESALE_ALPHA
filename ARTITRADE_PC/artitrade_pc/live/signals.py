"""What the strategies of THIS program did, read from their ledgers (read-only). One Event = one fill the real account has to make.

A sale is a FRACTION of what was held, because the real quantity can be smaller than the engine's. `row` is the id of the same fill in the records the screens draw (overlay.py)."""
import datetime as dt
import json
import sqlite3
import time
from dataclasses import dataclass

KST = dt.timezone(dt.timedelta(hours=9))


@dataclass
class Event:
    key: str
    strat: str
    pos: str
    side: str          # BUY / SELL
    symbol: str
    name: str
    won: float         # engine money of a buy
    price: float
    at: float
    reason: str
    frac: float = 0.0  # SELL: part of the holding at that moment
    row: str = ""
    market: str = "stock"      # stock / coin / perp = which account
    short: bool = False
    lev: float = 1.0
    at_limit: bool = False     # the engine filled its own resting order at this price
    keep: float = None         # SELL of a stock: part of everything bought that the strategy still holds afterwards


NAMES = {"trend": "마켓트렌드", "ma": "주식 MA", "close": "종가베팅", "gmo": "수급매매", "news": "뉴스매매", "unified": "유니파이드 전략"}
MARKET = {k: "coin" if k == "unified" else "stock" for k in NAMES}      # the half of the screen; the account is Event.market
GMO = "stock/PROJECTGMO_V1.0_account_state.json"
FILES = {"trend": "stock/trend/market_trend_wallet_v054.sqlite3", "ma": "stock/MA_EPOCH_V067/STOCK_MA_ENGINE_V1/ma_paper.sqlite3", "close": "stock/close/AT_CLOSE_PAPER.sqlite3", "news": "stock/news/news_trading.sqlite3",
         "gmo": GMO, "unified": "coin/unified/unified_paper.sqlite3"}
SQL = {"trend": "SELECT e.id,e.position_id,e.symbol,p.name,e.side,e.qty,e.price,e.at,e.reason FROM executions e LEFT JOIN positions p ON p.id=e.position_id ORDER BY e.id",
       "ma": "SELECT id,position_id,code,name,side,qty,price,ts,reason FROM executions ORDER BY id", "close": "SELECT id,position_id,code,name,side,qty,price,ts,reason FROM executions ORDER BY id",
       "news": "SELECT id,position_id,code,name,side,qty,price,filled_at,reason FROM news_executions ORDER BY id"}


def epoch(v):
    try:
        f = float(v)
        return f / 1000 if f > 1e11 else f
    except ValueError:
        t = dt.datetime.fromisoformat(str(v))
        return (t if t.tzinfo else t.replace(tzinfo=KST)).timestamp()


def _open(path):
    return sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True, timeout=3)


def _gmo_rows(path):
    """수급매매 keeps one position per code and two fill lists; a holding starts at the first buy after the code was empty."""
    d = json.loads(path.read_text(encoding="utf-8"))
    names = {c: v.get("name") for part in ("signals", "positions") for c, v in (d.get(part) or {}).items() if isinstance(v, dict)}
    fills = sorted([(f["time"], 0, f) for f in d.get("buy_fills") or []] + [(f["time"], 1, f) for f in d.get("fills") or []], key=lambda x: (epoch(x[0]), x[1]))
    held, start, n, out = {}, {}, {}, []
    for at, sell, f in fills:
        c, q = str(f["code"]), float(f["qty"])
        if not sell and held.get(c, 0) <= 1e-9:
            start[c] = at
        held[c] = held.get(c, 0) + (-q if sell else q)
        row = gmo_row(at, c, "SELL" if sell else "BUY", q, f["price"])
        n[row] = n.get(row, 0) + 1
        out.append((row + ":" + str(n[row]), c + "@" + start.get(c, at), c, names.get(c), "SELL" if sell else "BUY", q, f["price"], at, f.get("purpose")))
    return out


def gmo_row(at, code, side, qty, price):
    return "%s|%s|%s|%g|%g" % (at, code, side, float(qty), float(price))


SIGNALS = {"ma": ("30m",), "trend": ("30m", "60m", "day")}      # strategy_pause_v0730.SIGNALS: the buy signals of a strategy; 실전 shows strategies, no time frames
OPERATION = "ANDROID_OPERATION_V074.json"      # 계좌 설정 as the engine saved it
GROWS = ("close", "gmo", "unified")            # 복리 운용: the profit made is traded too; the others never use more than the seed


def seeds(root):
    """{strategy: won the owner allows it}. Without a saved file the engine runs with its defaults, so the same numbers count here."""
    out = {"trend": 6e6, "ma": 2e6, "close": 2e6, "gmo": 2e6, "news": 2e6, "unified": 8e6}
    path = root / OPERATION
    if path.exists():
        d = json.loads(path.read_text(encoding="utf-8"))
        for k in out:
            node = (d.get("coin" if k == "unified" else "stock") or {}).get(k)
            if isinstance(node, dict):
                out[k] = float(node["seed"])
    return out


def all_cash(root):
    """The strategies marked 계좌 내 모든 시드 활용: their limit is the cash in the account, not the seed."""
    path = root / OPERATION
    if not path.exists():
        return set()
    d = json.loads(path.read_text(encoding="utf-8"))
    return {k for k in NAMES if ((d.get(MARKET[k]) or {}).get(k) or {}).get("all_cash") is True}


class Marks:
    """Has a strategy written a new fill? One short question per ledger over a connection that stays open, so a signal does not wait for the next 2-second look."""
    ASK = {"trend": "SELECT max(rowid) FROM executions", "ma": "SELECT max(rowid) FROM executions", "close": "SELECT max(rowid) FROM executions", "news": "SELECT max(rowid) FROM news_executions",
           "unified": "SELECT count(*),max(rowid),sum(size),count(exit_at) FROM u_positions"}

    def __init__(self, root):
        self.root, self.cx, self.last = root, {}, None

    def read(self):
        out = []
        for k, sql in self.ASK.items():
            try:
                if k not in self.cx:
                    self.cx[k] = _open(self.root / FILES[k]) if (self.root / FILES[k]).exists() else None
                out.append(self.cx[k].execute(sql).fetchone() if self.cx[k] else None)
                if self.cx[k] is None:
                    del self.cx[k]
            except sqlite3.Error:
                self.close(k); out.append(None)
        try:
            at = (self.root / GMO).stat(); out.append((at.st_mtime_ns, at.st_size))
        except OSError:
            out.append(None)
        return out

    def changed(self):
        now, was = self.read(), self.last
        self.last = now
        return was is not None and now != was

    def close(self, only=None):
        for k in [only] if only else list(self.cx):
            cx = self.cx.pop(k, None)
            if cx:
                cx.close()


def still_open(root):
    """{position: (strategy, its id, code for the engine, quantity, account)} of everything the strategies believe they hold."""
    out = {}
    for k, table, code, qty, state in (("trend", "positions", "symbol", "qty", "status!='CLOSED'"), ("ma", "positions", "code", "qty", "status='OPEN'"), ("close", "positions", "code", "qty", "status='OPEN'"),
                                       ("news", "news_positions", "code", "qty_open", "status='OPEN'")):
        for p in _rows(root / FILES[k], "SELECT id,%s AS code,%s AS qty FROM %s WHERE %s AND %s>0" % (code, qty, table, state, qty), table):
            out["%s:%s" % (k, p["id"])] = (k, str(p["id"]), str(p["code"]), str(p["qty"]), "stock")
    for p in _rows(root / FILES["unified"], "SELECT id,market,size,perp FROM u_positions WHERE exit_at IS NULL AND part_of IS NULL", "u_positions"):
        out["unified:%s" % p["id"]] = ("unified", str(p["id"]), p["market"], str(p["size"]), "perp" if p["perp"] else "coin")
    if (root / GMO).exists():
        last = {r[2]: r[1] for r in _gmo_rows(root / GMO)}
        for c, p in (json.loads((root / GMO).read_text(encoding="utf-8")).get("positions") or {}).items():
            if isinstance(p, dict) and p.get("qty") and c in last:
                out["gmo:" + last[c]] = ("gmo", last[c], c, str(p["qty"]), "stock")
    return out


def stock_events(root, strat):
    path = root / FILES[strat]
    if not path.exists():
        return []                                           # a strategy that has not traded yet has no ledger
    if strat == "gmo":
        rows = _gmo_rows(path)
    else:
        cx = _open(path)
        try:
            rows = cx.execute(SQL[strat]).fetchall()
        finally:
            cx.close()
    held, bought, out = {}, {}, []
    for i, pos, code, name, side, qty, price, at, reason in rows:
        side, qty, had = str(side).upper(), float(qty or 0), held.get(pos, 0.0)
        if side not in ("BUY", "SELL") or qty <= 0:
            continue
        frac = 1.0 if side == "SELL" and had <= qty + 1e-9 else (qty / had if side == "SELL" else 0.0)
        held[pos] = had + qty if side == "BUY" else max(0.0, had - qty)
        bought[pos] = bought.get(pos, 0.0) + (qty if side == "BUY" else 0.0)
        keep = None if side == "BUY" else 0.0 if frac == 1.0 or not bought[pos] else held[pos] / bought[pos]
        out.append(Event("%s:%s:%s:%s" % (strat, pos, i, at), strat, str(pos), side, str(code).lstrip("A"), str(name or code), qty * float(price) if side == "BUY" else 0.0, float(price), epoch(at), str(reason or ""), frac, str(i), keep=keep))
    return out


def _rows(path, sql, table):
    """Rows as dicts; a ledger or table that does not exist yet has none."""
    if not path.exists():
        return []
    cx = _open(path)
    try:
        cx.row_factory = sqlite3.Row
        if not cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            return []
        return [dict(r) for r in cx.execute(sql)]
    finally:
        cx.close()


def exits(root):
    """{"strategy:position": {"targets": [(price, part of everything bought that is left after it)], "stop": price or 0, "now": price the strategy saw last}}: the sale prices that are fixed from the purchase on.
    A trailing sale ("trail") stands at the exchange too and is raised with the highest price. The closing price of a candle and time stay a sale by signal."""
    out = {}
    for k, price in (("trend", "mark"), ("ma", "last_price")):      # new_legacy_1118_policy / ma_v067_policy.up_exit: -15 %, after the first target +1 %, after the second the first target
        plans = {}
        for r in _rows(root / FILES[k], "SELECT * FROM nl1118_resting_sells WHERE market='stock' ORDER BY position_id,stage", "nl1118_resting_sells"):
            plans.setdefault(str(r["position_id"]), []).append(r)
        for p in _rows(root / FILES[k], "SELECT id,entry,%s AS now,status FROM positions WHERE status!='CLOSED'" % price, "positions") if plans else []:
            steps, sold, targets, done = plans.get(str(p["id"]), []), 0.0, [], 0
            if not steps:
                continue
            for r in steps:
                sold += float(r["order_qty"]); n = float(r["original_qty"])
                if str(r["status"]) in ("PAPER_RESTING", "PAPER_PARTIAL"):
                    targets.append((float(r["limit_price"]), max(0.0, (n - sold) / n)))
                elif str(r["status"]) == "PAPER_FILLED":
                    done = max(done, int(r["stage"]))
            e = float(p["entry"])
            out["%s:%s" % (k, p["id"])] = {"targets": targets, "stop": (e * 0.85, e * 1.01, float(steps[0]["limit_price"]))[done], "now": float(p["now"] or 0)}
    for p in _rows(root / FILES["close"], "SELECT id,entry_price,last_price,first_sold,break_even_armed FROM positions WHERE status='OPEN'", "positions"):      # at_close_engine.POLICY["CLOSE"]
        e = float(p["entry_price"])
        out["close:%s" % p["id"]] = {"targets": [] if p["first_sold"] else [(e * 1.012, 0.0)], "stop": e if p["break_even_armed"] else e * 0.98, "now": float(p["last_price"] or 0)}
    for p in _rows(root / FILES["news"], "SELECT * FROM news_positions WHERE status='OPEN'", "news_positions"):      # news_execution_bridge._decide
        e, ratio = float(p["entry_price"]), float(json.loads(p["scen_json"] or "{}").get("tp1_exit_ratio", 0.5))
        part = p["qty_open"] if ratio >= 1 else int(p["qty_open"] * ratio)
        target = float(p["tp1_price"] or 0) or -(-int(e) * (10000 + int(round(p["tp_pct"] * 100))) // 10000)
        out["news:%s" % p["id"]] = {"targets": [(target, (p["qty_open"] - part) / p["qty"])] if part and not p["partial_done"] and not p["tp1_reached"] else [], "trail": bool(p["tp1_reached"] or p["partial_done"]),
                                         "stop": max(float(p["stop_price"] or 0), e if p["tp1_reached"] else 0, float(p["peak"] or 0) * (1 - float(p["trail_pct"]) / 100) if p["tp1_reached"] or p["partial_done"] else 0), "now": float(p["mark"] or 0)}
    path = root / GMO
    if path.exists():                                        # projectgmo.engine.Config: 20 % at the first target, 40 % three per cent above it; +2 % floor after the first, the first target after the second
        d, last = json.loads(path.read_text(encoding="utf-8")), {}
        for row in _gmo_rows(path):
            last[row[2]] = row[1]
        for c, p in (d.get("positions") or {}).items():
            n = float(p.get("total_qty") or 0)
            if not isinstance(p, dict) or not p.get("qty") or p.get("blocked") or c not in last or not n:
                continue
            peak = float(p.get("protected_peak") or 0)       # Config.peak_trail 3 %, third_trail 5 %
            e, t, stage = float(p["entry_price"]), 1 + float(p.get("first_profit_target") or 0.04), str(p.get("stage"))
            one, two = min(n, max(1, n * 0.2 // 1)), max(1, n * 0.4 // 1)
            first, second = (e * t, (n - one) / n), (e * t * 1.03, max(0.0, n - one - two) / n)
            early, final = stage in ("NORMAL", "TP_PENDING", "FIRST_PARTIAL"), stage == "TRAILING_FINAL"
            if early or final or stage in ("PROTECTED", "TP2_PENDING"):
                out["gmo:" + last[c]] = {"targets": [first, second] if early else [] if final else [second], "trail": not early,
                                         "stop": 0 if early else max(e * t, peak * 0.95) if final else max(e * 1.02, peak * 0.97), "now": 0}
    return out


def coin_exits(root):
    """The same for coins bought at Upbit: FILL is the one rule of the strategy whose sale price is fixed by the purchase (+3 %, all of it). Upbit knows no stop orders."""
    return {"unified:%s" % p["id"]: {"targets": [(float(p["limit_price"] or 0) or float(p["entry"]) * 1.03, 0.0)], "stop": 0, "now": 0}
            for p in _rows(root / FILES["unified"], "SELECT id,entry,limit_price FROM u_positions WHERE sleeve='FILL' AND perp=0 AND exit_at IS NULL AND part_of IS NULL", "u_positions")}


def unified_events(root, sizes, fresh, now=None):
    """`sizes`: {root position: won already seen}, updated here. `fresh`: the last look was a moment ago, so growth seen now happened now."""
    now = now or time.time()
    path = root / FILES["unified"]
    if not path.exists():
        return []
    cx = _open(path)
    try:
        rows = cx.execute("SELECT id,part_of,sleeve,market,entry_at,entry,size,exit_at,exit_price,exit_kind,mark,perp,side,lev,limit_price FROM u_positions ORDER BY id").fetchall()
    finally:
        cx.close()
    groups, out = {}, []
    for r in rows:
        groups.setdefault(r[1] or r[0], []).append(r)
    for root_id, parts in groups.items():
        first = min(parts, key=lambda r: (r[4], r[0] != root_id))
        total, seen = sum(r[6] for r in parts), sizes.get(str(root_id))
        pos, name, perp = str(root_id), first[3].replace("KRW-", ""), bool(first[11])
        market = perp_symbol(first[3]) if perp else first[3]
        more = dict(market="perp" if perp else "coin", short=first[12] == "SHORT", lev=float(first[13] or 1))
        if seen is None:
            out.append(Event("unified:%s:B:%d" % (pos, first[4]), "unified", pos, "BUY", market, name, total, first[5], first[4], first[2], row=str(2 * root_id), at_limit=first[2] != "FILL" and bool(first[14]) and abs(first[14] - first[5]) < 1e-9 * first[5], **more))
        elif total > seen + 1:
            out.append(Event("unified:%s:A:%d" % (pos, round(total)), "unified", pos, "BUY", market, name, total - seen, first[10] or first[5], now if fresh else 0, first[2] + " 추가", row=str(2 * root_id), **more))
        sizes[pos] = total
        left = total
        for r in sorted((r for r in parts if r[7] is not None), key=lambda r: (r[7], r[0])):
            frac = 1.0 if left <= r[6] + 1e-6 else r[6] / left
            left -= r[6]
            out.append(Event("unified:%s:S:%d" % (pos, r[0]), "unified", pos, "SELL", market, name, 0.0, float(r[8] or 0), float(r[7]), str(r[9] or ""), frac, str(2 * r[0] + 1), **more))
    return out


def perp_symbol(market):
    return market[4:] + "USDT"


def unified_waiting(root):
    """{position id: (account, symbol, name, limit, won, lev)} of the resting orders of 유니파이드 전략, sized by the strategy's own functions as if each were filled now."""
    path = root / FILES["unified"]
    if not path.exists():
        return {}
    cx = _open(path)
    try:
        row = cx.execute("SELECT value FROM u_state WHERE key='account'").fetchone()
    finally:
        cx.close()
    st = json.loads(row[0]) if row else {}
    if not st.get("orders"):
        return {}
    import unified_book_v042 as B, unified_long_engine_v040 as UL, unified_short_engine_v040 as US
    out = {}
    for o in st["orders"]:
        m, acct = o["market"], o["acct"]
        cash = st["accounts"][acct]["cash"]
        won = US.compute_perp_flush_order_size(m, B.equity(st, acct), cash, o.get("value_krw")) if o["perp"] else UL.compute_long_order_size(m, o["slot_frac"], B.equity(st, acct), cash, o.get("value_krw"))
        out[str(o["id"])] = ("perp" if o["perp"] else "coin", perp_symbol(m) if o["perp"] else m, m.replace("KRW-", ""), float(o["limit"]), float(won or 0), o["sleeve"])
    return out
