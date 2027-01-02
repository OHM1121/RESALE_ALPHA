"""Makes on the real accounts the fills the engine's strategies make in their own ledgers.

Rules that must hold (tests/test_live_edition.py):
* it runs whenever the program runs (owner 2027-01-02: no arming, no first step). The money in the real accounts is the limit: an account without keys or money buys nothing.
* an order is written down before it is sent; an order without an answer is looked up, never sent twice, and holds back every buy on that account until it is settled.
* it sells only what it bought itself, and never more than the account really holds.
* a strategy never has more money at work than its seed in 계좌 설정 (복리 strategies: seed plus what they really earned), however much is in the account.
* a strategy marked 계좌 내 모든 시드 활용 may use all the CASH of its accounts, and nothing but cash: what the owner holds is never sold, never counted as money, never borrowed against.
* one failure never stops the rest: every event, sale and order is handled on its own.
* what the engine waits for with a resting order of 유니파이드 전략 rests at the exchange too; the order is withdrawn when the engine gives it up.
* fills older than LATE seconds (the program was off) are not bought; sales are always caught up.
"""
import shutil, datetime as dt
import hashlib
import json
import re
import sqlite3
import threading
import time
import uuid
from decimal import Decimal as D

from . import signals as S
from .audit import Audit
from .brokers import Refused, Unclear, text
from .resting import Resting, whole

KST = S.KST
LATE_S = 60            # an engine buy older than this is not copied: the price has moved on
LATE = {"unified": 900}  # its entries carry the time of the daily check or of the five-minute candle
SLIP_PCT = D("0.5")    # a buy pays at most this much more than the price (stocks: the engine's, two seconds old; coins: the one read now)
ORDER_S = 600          # an order still resting this long after the engine counted it as filled is withdrawn
SETTLE_S = 15          # an immediate (IOC) buy is final after this; a resting NXT order is cancelled then
LOOKUP_S = 30          # an unanswered order that the exchange does not know after this was never placed
ACCOUNT_S = 60
GONE_S = 180            # less in the account than in the book for this long, seen at every look: the owner sold it himself (or the exchange closed it)
STOP_S = 30             # this long under its stop without a sale on its way: sold without waiting for the strategy
SQL = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seen(key TEXT PRIMARY KEY, at REAL NOT NULL, strat TEXT, side TEXT, symbol TEXT, name TEXT, engine_price REAL, verdict TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS positions(id TEXT PRIMARY KEY, strat TEXT NOT NULL, symbol TEXT NOT NULL, name TEXT NOT NULL, market TEXT NOT NULL, short INTEGER NOT NULL DEFAULT 0, lev REAL NOT NULL DEFAULT 1, entry REAL NOT NULL DEFAULT 0, adj REAL NOT NULL DEFAULT 1, opened REAL NOT NULL, qty REAL NOT NULL DEFAULT 0, cost REAL NOT NULL DEFAULT 0, realized REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, ident TEXT UNIQUE NOT NULL, pos TEXT NOT NULL, task INTEGER, row TEXT NOT NULL DEFAULT '', market TEXT NOT NULL, venue TEXT NOT NULL DEFAULT '', symbol TEXT NOT NULL, side TEXT NOT NULL, qty REAL NOT NULL,
 price REAL NOT NULL, rate REAL NOT NULL DEFAULT 1, rest INTEGER NOT NULL DEFAULT 0, engine_price REAL, reason TEXT NOT NULL DEFAULT '', sent REAL NOT NULL, state TEXT NOT NULL, no TEXT NOT NULL DEFAULT '', filled REAL NOT NULL DEFAULT 0, avg REAL NOT NULL DEFAULT 0, cost REAL NOT NULL DEFAULT 0, gain REAL NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT '', cond REAL NOT NULL DEFAULT 0, cancelled REAL);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, pos TEXT NOT NULL, row TEXT NOT NULL DEFAULT '', frac REAL NOT NULL, keep REAL, want REAL, done REAL NOT NULL DEFAULT 0, engine_price REAL, at REAL NOT NULL, next_try REAL NOT NULL DEFAULT 0, fails INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'OPEN', why TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS log(at REAL NOT NULL, market TEXT NOT NULL, text TEXT NOT NULL);
"""
OPEN = "('SENDING','SENT','UNCLEAR')"
BUSY = ("429", "too_many", "HTTP 403", "10006", "10002", "접속 안 됨", "못 읽음", "설정 실패")      # refusals that pass by themselves: too many requests, a clock to be set again, a question before the order that got no answer
# why a purchase is not made although nothing is wrong (owner 2027-01-02: an account without money is no error): shown at the waiting line, never in 오류 기록
NORMAL = ("모자람", "모자라거나", "시드를 이미 다 씀", "최소 주문보다 작음", "시드가 얼마 안 남아", "반대 방향", "사지 않은 같은 종목", "이미 판 종목", "API 키가 없음")
REST = 7000             # won of a coin that must stay after a sale of a part (owner 2027-01-02: never leave what cannot be sold): a stop at -15 % and as much again overnight still leave Upbit's 5,000
CODE = re.compile(r"[0-9][0-9A-Z]{5}(?=[ :])")


class Trader(Resting, Audit):
    def __init__(self, home, ledger, brokers, clock=time.time, tell=None, notices=None, drop=None, prices=None):
        """`ledger`: the engine's ledger folder. `brokers`: {"stock": Kiwoom, "coin": Upbit, "perp": Bybit} or anything that behaves like them. `tell`: the engine's follow_cash. `drop(strategy, id, code, quantity)`: ends a holding of the engine; it must not block."""
        home.mkdir(parents=True, exist_ok=True)
        self.ledger, self.brokers, self.now, self.lock = ledger, brokers, clock, threading.RLock()
        self.file, self.copy_file, self.copied, self.copied_at = home / "live_orders.sqlite3", home / "live_orders_backup.sqlite3", None, 0.0
        rescued = self.rescue()
        self.cx = sqlite3.connect(str(self.file), timeout=10, check_same_thread=False, isolation_level=None)
        self.cx.row_factory = sqlite3.Row
        self.cx.execute("PRAGMA journal_mode=WAL"); self.cx.execute("PRAGMA synchronous=FULL")
        self.cx.executescript(SQL)
        self.missing, self.norights, self.asked_rights, self.prices = {}, {}, {}, prices; self.accounts, self.account_at, self.bad, self.last_step, self.view, self.halt, self.thread = {}, {}, {}, 0.0, {}, threading.Event(), None
        self.usdt, self.usdt_at, self.try_at, self.gone, self.less, self.place, self.links = 0.0, 0.0, {}, {}, {}, {}, {}
        self.tell, self.told_at, self.engine = tell, 0.0, {}      # engine: {strategy: {"won": the money its order sizes are made from}}
        self.notices, self.hit, self.rest_at, self.over, self.pulled, self.hands_off, self.facts, self.by_owner, self.stood = notices, set(), 0.0, {}, {}, {}, {}, set(), {}
        self.met, self.plans, self.under, self.compared = {}, {}, {}, {}
        self.drop, self.idle, self.idle_at, self.marks = drop, {}, 0.0, S.Marks(ledger)
        self.opened, self.quiet = {}, {}
        self.q("UPDATE orders SET state='UNCLEAR',note='보내는 중에 프로그램이 꺼짐' WHERE state='SENDING'")
        if rescued:
            self.say("stock", "실주문 기록 파일이 깨졌거나 없어져 마지막 사본으로 되살림")

    # ---- the book of real orders must survive: without it the program would take its own purchases for the owner's and never sell them
    @staticmethod
    def sound(path):
        try:
            cx = sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True)
            try:
                return cx.execute("PRAGMA quick_check").fetchone()[0] == "ok" and cx.execute("SELECT count(*) FROM meta").fetchone()[0] > 0
            finally:
                cx.close()
        except sqlite3.Error:
            return False

    def rescue(self):
        if not self.copy_file.exists() or self.file.exists() and self.sound(self.file):
            return False
        if not self.sound(self.copy_file):
            return False
        for f in (self.file, *(self.file.with_name(self.file.name + x) for x in ("-wal", "-shm"))):
            if f.exists():
                f.replace(f.with_name("broken_%d_%s" % (time.time(), f.name)))      # kept for a look, never deleted
        shutil.copyfile(self.copy_file, self.file)
        return True

    def keep_copy(self):
        """After every change of an order or a position, and every ten minutes."""
        mark = tuple(self.q("SELECT (SELECT COUNT(*) FROM orders),(SELECT COALESCE(SUM(filled),0) FROM orders),(SELECT COUNT(*) FROM orders WHERE state IN " + OPEN + "),(SELECT COUNT(*) FROM tasks WHERE state='OPEN'),(SELECT COALESCE(SUM(qty),0) FROM positions)")[0])
        if mark == self.copied and self.now() - self.copied_at < 600:
            return
        tmp = self.copy_file.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        to = sqlite3.connect(str(tmp))
        try:
            self.cx.backup(to)
            to.execute("PRAGMA journal_mode=DELETE")
        finally:
            to.close()
        tmp.replace(self.copy_file)
        self.copied, self.copied_at = mark, self.now()

    def rekey(self, brokers):
        """Only a market whose key changed gets its new connection, and its account is read before anything else runs. Returns {market: "" or why it cannot be read}."""
        out = {}
        with self.lock:
            for m, b in brokers.items():
                old = self.brokers[m]
                if (getattr(old, "key", ""), getattr(old, "secret", "")) == (b.key, b.secret): continue
                self.brokers[m] = b
                for x in (self.accounts, self.account_at, self.bad, self.links, self.compared, self.norights, self.asked_rights): x.pop(m, None)
                self.try_at.pop("rights:" + m, None)
                if b.ready():
                    self.look(m); out[m] = self.links.get(m, (0, True, ""))[2]
            self.view = self.snapshot()
        return out

    # ---- small helpers
    def q(self, sql, *a):
        return self.cx.execute(sql, a).fetchall()

    def get(self, key, default=None):
        r = self.q("SELECT value FROM meta WHERE key=?", key)
        return json.loads(r[0][0]) if r else default

    def put(self, key, value):
        self.q("INSERT OR REPLACE INTO meta VALUES(?,?)", key, json.dumps(value, ensure_ascii=False))

    def say(self, market, text_):
        """One line for 오류 기록; the same line at most once in ten minutes."""
        if market == "stock" and CODE.match(text_):          # names, not numbers
            r = self.q("SELECT name FROM positions WHERE symbol=? UNION ALL SELECT name FROM seen WHERE symbol=? LIMIT 1", text_[:6], text_[:6])
            text_ = (r[0][0] if r and r[0][0] else text_[:6]) + text_[6:]
        last = self.q("SELECT at FROM log WHERE market=? AND text=? ORDER BY rowid DESC LIMIT 1", market, text_)
        if not last or self.now() - last[0][0] > 600:
            self.q("INSERT INTO log VALUES(?,?,?)", self.now(), market, text_)

    def venue(self, market, side):
        """Where an order can go now; "" = nowhere."""
        if market != "stock":
            return "ALWAYS"
        t = dt.datetime.fromtimestamp(self.now(), KST)
        s = t.hour * 3600 + t.minute * 60 + t.second
        day, opens, closes, early = t.date().isoformat(), 32400, 55800, True
        try:                                                 # the engine's calendar: closed days and days with other hours (2027-01-04 opens at 10:00)
            import krx_session_v041 as K
            if day in K.CLOSED.get(t.year, ()):
                return ""
            (opens, closes), early = (60 * m for m in K.SPECIAL_SESSIONS.get(day, (540, 930))), day not in K.NO_NXT_PRE
        except ImportError:
            pass
        if t.weekday() > 4:
            return ""
        told = self.notices.session() if self.notices is not None else ""      # the exchange itself: a day with other hours that no calendar knew
        if told in ("4", "8", "9") and s < closes + 603:
            return ""
        if opens + 3 <= s < closes - (610 if side == "BUY" else 10) or told == "3" and self.notices.alive():       # 09:00:03 - 15:19:50 / 15:29:50
            return "" if told == "0" or told == "2" and side == "BUY" else "KRX"
        return "NXT" if early and 28803 <= s < 31790 or closes + 603 <= s < 71990 else ""      # 08:00:03 - 08:49:50, 15:40:03 - 19:59:50

    def route(self, symbol, what):
        """SOR (키움 최선주문집행: the better of KRX and NXT) while both are open, for the stocks NXT takes; otherwise KRX."""
        venue = self.venue("stock", "BUY")
        if venue != "KRX" or self.get("sor_off:" + what) == self.day(self.now()).isoformat() or self.get("sor_off"):
            return "KRX"
        t, opens = dt.datetime.fromtimestamp(self.now(), KST), 32400
        try:
            import krx_session_v041 as K
            opens = 60 * K.SPECIAL_SESSIONS.get(t.date().isoformat(), (540, 930))[0]
        except ImportError:
            pass
        return "SOR" if t.hour * 3600 + t.minute * 60 + t.second >= opens + 40 and (self.about(symbol) or {}).get("nxt") else "KRX"      # NXT's main market opens half a minute after KRX

    def about(self, symbol):
        """What the exchange says about this stock today; {} when this broker tells nothing; None = could not be read."""
        b, key = self.brokers["stock"], (self.day(self.now()), symbol)
        if not hasattr(b, "info"):
            return {}
        if key not in self.facts:
            if self.now() < self.try_at.get("info:" + symbol, 0):
                return None
            try:
                self.facts[key] = b.info(symbol)
            except Exception as e:
                self.try_at["info:" + symbol] = self.now() + 20
                self.say("stock", "%s 종목 상태를 읽지 못함: %s" % (symbol, str(e)[:80] or type(e).__name__))
                return None
        return self.facts[key]

    def allowed(self, symbol, limit, price):
        """A limit outside the day's range (30 % around yesterday's close) is refused by the exchange: the nearest price that is taken."""
        base = (self.about(symbol) or {}).get("base") or 0
        if not base or not 0.7 * base * 0.99 <= (price or base) <= 1.3 * base * 1.01:      # a split or a first day: that close says nothing about today
            return limit
        b = self.brokers["stock"]
        return min(max(limit, b.price(symbol, D(str(base)) * D("0.7"), True)), b.price(symbol, D(str(base)) * D("1.3")))

    def halted(self, symbol):
        return self.notices is not None and self.notices.halted(symbol)

    def hear(self):
        """What Kiwoom told since the last pass."""
        if self.notices is None:
            return
        orders, held = self.notices.drain()
        mine, sure = {r["no"]: r for r in self.q("SELECT * FROM orders WHERE market='stock' AND state='SENT' AND no!=''")}, not self.q("SELECT 1 FROM orders WHERE market='stock' AND state IN ('SENDING','UNCLEAR')")
        for n in orders:
            o = mine.get(n["no"]) or mine.get(n["of"])
            if o:
                self.hit.add(o["no"])
                if n["state"] == "체결" and n["no"] == o["no"] and not n["sor"] and o["venue"] != "SOR" and n["qty"] == o["qty"] and n["qty"] > n["left"] and n["won"]:
                    self.fill(o, n["qty"] - n["left"], n["won"] / (n["qty"] - n["left"]))
            elif n["state"] == "체결" and n["sell"] and sure and n["code"] in self.ours("stock") and not self.q("SELECT 1 FROM orders WHERE market='stock' AND no IN (?,?)", n["no"], n["of"]):
                self.by_owner.add(n["code"])                 # the owner sold it himself
        if "stock" in self.accounts:
            for c, v in held.items():
                self.accounts["stock"][1][c] = v

    def rate(self, market):
        """Won per unit of the account's money (USDT for the futures account: the Upbit price)."""
        if market != "perp":
            return 1.0
        if self.now() - self.usdt_at > 60:
            self.usdt, self.usdt_at = self.brokers["coin"].prices(["KRW-USDT"]).get("KRW-USDT") or self.usdt, self.now()
        return self.usdt

    def held_back(self, market):
        """Why nothing can be bought now, or ""."""
        if not self.brokers[market].ready():
            return {"stock": "키움", "coin": "업비트", "perp": "바이비트"}[market] + " API 키가 없음"
        if self.q("SELECT 1 FROM orders WHERE market=? AND state='UNCLEAR'", market):
            return "답을 못 받은 주문을 확인하는 중"
        return self.norights.get(market) or self.bad.get(market, "")

    def rights(self, market):
        """Once a day and for each new key: may it trade at all? Reading the balance works with a key that cannot order, and the first missed signal would have been the first sign of it."""
        b = self.brokers[market]
        mark = (getattr(b, "key", ""), int((self.now() + 32400) // 86400))
        if not hasattr(b, "rights") or self.asked_rights.get(market) == mark or self.now() < self.try_at.get("rights:" + market, 0):
            return
        self.try_at["rights:" + market] = self.now() + 300
        try:
            self.norights[market], tell = b.rights()
        except Exception:                                    # not known: nothing is held back, asked again
            return
        self.asked_rights[market] = mark
        for x in (self.norights[market], tell):
            if x:
                self.say(market, x)

    def free_cash(self, strat):
        """Won lying idle in the accounts this strategy trades on, as last read. None = one of them has a key but was never read."""
        out = 0.0
        for m in self.places(strat):
            if m not in self.accounts:
                return None
            try:
                out += self.accounts[m][0] * self.rate(m)
            except Exception:
                out += self.accounts[m][0] * self.usdt
        return out

    def places(self, strat):
        return [m for m in (("coin", "perp") if strat == "unified" else ("stock",)) if self.brokers[m].ready()]

    def follow_cash(self):
        """계좌 내 모든 시드 활용: the engine learns how much money that is now, so that it sizes and counts its orders with it."""
        if self.tell is None:
            return
        marked = S.all_cash(self.ledger)
        if self.now() - self.told_at < 60 and marked == set(self.engine) or self.q("SELECT 1 FROM orders WHERE rest=0 AND state IN " + OPEN):      # an order on its way would be counted twice or not at all
            return
        self.told_at, wons = self.now(), {}
        if not all([self.look(m) for m in {m for k in marked for m in self.places(k)}]):      # cash read before the last fill would count that money twice
            return
        for k in marked:
            free = self.free_cash(k)
            if free is not None:
                cost, wait = self.at_work(k)
                wons[k] = round(free + cost + wait)
        self.engine = {k: v for k, v in (self.tell(wons) or {}).items() if k in marked}
        for k, v in self.engine.items():
            if v.get("error"):
                self.say(S.MARKET[k], "%s 계좌 현금에 맞추지 못함: %s" % (S.NAMES[k], v["error"]))

    def sized(self, strat, won):
        """The engine's order in the money that is really there. Only for a marked strategy; 뉴스매매 gets its amounts from the directive."""
        e = self.engine.get(strat)
        if strat == "news" or not e or strat not in S.all_cash(self.ledger):
            return won
        free = self.free_cash(strat)
        return won if free is None else won * (free + sum(self.at_work(strat))) / e["won"]

    def at_work(self, strat):
        """(won paid for what it holds, won in buy orders not filled yet)"""
        return (self.q("SELECT COALESCE(SUM(cost),0) FROM positions WHERE strat=?", strat)[0][0],
                self.q("SELECT COALESCE(SUM((o.qty-o.filled)*o.price*o.rate/p.lev),0) FROM orders o JOIN positions p ON p.id=o.pos WHERE o.side='BUY' AND p.strat=? AND o.state IN " + OPEN, strat)[0][0])

    def budget(self, strat):
        """Won this strategy may still put to work."""
        if strat in S.all_cash(self.ledger):
            return self.free_cash(strat) or 0.0
        seed = S.seeds(self.ledger)[strat]
        earned, (cost, wait) = self.q("SELECT COALESCE(SUM(realized),0) FROM positions WHERE strat=?", strat)[0][0], self.at_work(strat)
        return seed + (earned if strat in S.GROWS else min(0.0, earned)) - cost - wait

    # ---- accounts
    def look(self, market):
        b = self.brokers[market]
        if not b.ready():
            return False
        try:
            if not self.same_account(market):
                return False
            cash, held = b.account()
            if market == "coin":
                ours = [s for s in self.ours(market) if s in held]
                now = b.prices(ours) if ours else {}
                held = {s: (q, f, now.get(s, p)) for s, (q, f, p) in held.items()}
        except Exception as e:
            self.links[market] = (self.now(), False, str(e)[:160] or type(e).__name__)
            self.say(market, "실계좌를 읽지 못함: " + self.links[market][2])
            return False
        self.accounts[market], self.account_at[market] = (cash, held), self.now()
        self.rights(market)
        self.links[market] = (self.now(), not self.norights.get(market), self.norights.get(market, ""))
        return True

    def same_account(self, market):
        """A key of another account would show none of our shares: the book would be given up as "sold by the owner" and the real shares never sold."""
        b = self.brokers[market]
        if not hasattr(b, "who") or self.met.get(market) == b.key:
            return True
        try:
            who = b.who()
        except (Refused, Unclear):                           # trading goes on; only nothing is given up as "sold by the owner" meanwhile
            return True
        mark, old = hashlib.sha256(who.encode()).hexdigest()[:16] if who else "", self.get("who:" + market)      # not the number itself
        if mark and old and mark != old and self.ours(market):
            self.bad[market] = "다른 계좌의 API 키"
            self.links[market] = (self.now(), False, "이 프로그램이 산 것이 있는 계좌와 다른 계좌의 API 키")
            self.say(market, "API 키가 다른 계좌의 것이라 사고팔지 않음. 산 것이 남아 있는 계좌의 키로 되돌려야 팔 수 있음")
            return False
        if mark:
            self.put("who:" + market, mark)
        self.met[market] = b.key
        if self.bad.get(market) == "다른 계좌의 API 키":
            self.bad[market] = ""
        return True

    def split(self, held):
        """액면분할·병합·무상증자: the shares change, the won paid for them do not. What the owner buys or sells changes both."""
        paid = getattr(self.brokers["stock"], "paid", None)
        if paid is None:
            return
        seen, now = self.get("paid", {}), {}
        for s, n in self.ours("stock").items():
            h, p, old = held.get(s, (0,))[0], paid.get(s, 0.0), seen.get(s)
            if self.q("SELECT 1 FROM orders WHERE market='stock' AND symbol=? AND NOT(rest=1 AND side='SELL') AND state IN " + OPEN, s):
                continue                                     # taken again when the order is final
            if abs(h - n) < 1e-9 or not (old and h and p and abs(old[0] - n) < 1e-9):
                if abs(h - n) < 1e-9 and p:
                    now[s] = (h, p)
                elif old:
                    now[s] = old
                continue
            r, cost = h / n, p / old[1]
            if r > 1 and abs(cost - 1) <= 0.2 * (r - 1) and abs(cost - 1) < 0.1 or r < 0.7 and abs(cost - 1) < 0.15:
                rows, left = self.q("SELECT * FROM positions WHERE market='stock' AND symbol=? AND qty>0 ORDER BY opened", s), h
                for i, x in enumerate(rows):
                    q = left if i == len(rows) - 1 else min(left, float(round(x["qty"] * r)))
                    left -= q
                    self.q("UPDATE positions SET qty=?,entry=entry/?,adj=adj*? WHERE id=?", q, r, r, x["id"])
                    self.q("UPDATE tasks SET want=CASE WHEN done>0 THEN want*? END,done=done*? WHERE pos=? AND state='OPEN'", r, r, x["id"])
                now[s] = (h, p)
                self.say("stock", "%s: 액면분할·병합이나 무상증자로 %s주가 %s주가 되어 기록을 맞춤" % (rows[0]["name"], text(D(str(n))), text(D(str(h)))))
            else:
                now[s] = old
        if now != {k: tuple(v) for k, v in seen.items()}:
            self.put("paid", now)

    def ours(self, market, symbol=None):
        out = {}
        for r in self.q("SELECT symbol,qty FROM positions WHERE qty>0 AND market=?", market):
            out[r["symbol"]] = out.get(r["symbol"], 0.0) + r["qty"]
        return out if symbol is None else out.get(symbol, 0.0)

    def compare(self, market):
        self.compared[market] = self.now()
        if market == "stock":
            self.split(self.accounts[market][1])
        held, waits = self.accounts[market][1], {o["symbol"] for o in self.resting()} if market == "stock" else set()
        low = lambda: [s for s, n in self.ours(market).items() if held.get(s, (0,))[0] < n * (1 - 1e-6) and not self.q("SELECT 1 FROM orders WHERE market=? AND symbol=? AND NOT(rest=1 AND side='SELL') AND state IN " + OPEN, market, s)]
        short = low()
        if waits & set(short):                               # most likely one of the waiting sales was filled a moment ago
            self.rest_at = 0.0; self.follow_rest(); held = self.accounts[market][1]; short = low()
        if market == "stock":
            self.by_owner &= set(short)
        self.less = {k: v for k, v in self.less.items() if k[0] != market or k[1] in short}
        for s in list(short):
            first, looks = self.less.get((market, s), (self.now(), 0))
            self.less[(market, s)] = (first, looks + 1)
            if looks >= 2 and self.venue(market, "SELL") and (not hasattr(self.brokers[market], "who") or market in self.met) and self.now() - first >= (8 if s in self.by_owner else GONE_S * (1 if held else 10)) and not (market == "stock" and self.unread(s, first)):      # a closed market or an empty list may be the broker's night work, not a sale
                self.settle(market, s, held.get(s, (0, 0, 0))[0])
                short.remove(s); self.by_owner.discard(s)
            elif s in waits and self.now() - first < 30:
                short.remove(s)
        self.missing[market] = set(short)
        names = {s: (self.q("SELECT name FROM positions WHERE market=? AND symbol=? ORDER BY opened DESC LIMIT 1", market, s) or [[s]])[0][0] or s for s in short}
        self.bad[market] = "실계좌 수량이 기록보다 적음: " + ", ".join(names.values()) if short else ""
        if short:
            self.say(market, self.bad[market] + " · 확인하는 동안 신규 매수를 멈춤")

    def settle(self, market, symbol, real):
        """The account is right: the book gives up what is no longer there. Its profit is not known here, so none is booked."""
        rows = self.q("SELECT * FROM positions WHERE market=? AND symbol=? AND qty>0 ORDER BY opened", market, symbol)
        gone, pnl = sum(r["qty"] for r in rows) - real, None
        if market == "perp":                                 # the futures exchange tells what its own closing earned
            try:
                known = {r["no"] for r in self.q("SELECT no FROM orders WHERE market='perp' AND symbol=?", symbol)}
                pnl = self.brokers[market].closed(symbol, max(rows[0]["opened"], self.now() - 6.9 * 86400), known) * self.rate(market)
                self.q("UPDATE positions SET realized=realized+? WHERE id=?", pnl, rows[0]["id"])
            except (Refused, Unclear):
                pass
        for r in rows:
            n = min(r["qty"], gone)
            if n <= 0:
                break
            left = r["qty"] - n
            self.q("UPDATE positions SET qty=?,cost=? WHERE id=?", 0.0 if left < 1e-9 else left, r["cost"] * left / r["qty"], r["id"])
            if left < 1e-9:
                self.q("UPDATE tasks SET state='DONE' WHERE pos=?", r["id"])
            gone -= n
        self.less.pop((market, symbol), None)
        self.say(market, "%s: 계좌에서 직접 파셨거나 거래소가 정리한 것으로 보고 기록을 계좌 수량(%s)에 맞춤. %s" % (rows[0]["name"], text(D(str(real))), "그 손익은 합계에 없음" if pnl is None else "확정 손익 %s원" % format(round(pnl), ",")))

    # ---- what the engine did
    def events(self):
        """New engine fills, oldest first. A ledger that cannot be read is shown as an error, never skipped silently."""
        out, fresh = [], self.now() - self.last_step < 30
        for k in S.NAMES:
            try:
                if k == "unified":
                    told = {r[0].split(":")[1] for r in self.q("SELECT key FROM seen WHERE strat='unified' AND key LIKE 'unified:%:B:%'")}
                    sizes = {p: v for p, v in self.get("sizes", {}).items() if p in told or not self.get("base:unified")}      # a purchase without a verdict (the program was closed or failed in that moment) is shown again
                    ev = S.unified_events(self.ledger, sizes, fresh, self.now())
                else:
                    sizes, ev = None, S.stock_events(self.ledger, k)
            except Exception as e:
                self.say(S.MARKET[k], S.NAMES[k] + " 원장을 못 읽음: " + type(e).__name__)
                continue
            known = {r[0] for r in self.q("SELECT key FROM seen WHERE strat=?", k)}
            new = [e for e in ev if e.key not in known]
            if not self.get("base:" + k):                    # first look ever: an imported ledger is history, not orders
                for e in new:
                    self.note(e, "OLD", "")
                self.put("base:" + k, True)
                new = []
            if sizes is not None:
                self.put("sizes", sizes)
            out += new
        return sorted(out, key=lambda e: e.at)

    def note(self, e, verdict, why):
        self.q("INSERT OR IGNORE INTO seen VALUES(?,?,?,?,?,?,?,?,?)", e.key, self.now(), e.strat, e.side, e.symbol, e.name, e.price, verdict, why)
        if verdict == "SKIP" and not any(x in why for x in NORMAL):
            self.say(e.market, "%s %s 실매수 안 함: %s" % (S.NAMES[e.strat], e.name, why))

    def buy(self, e):
        m, pid = e.market, e.strat + ":" + e.pos
        if self.now() < self.try_at.get("buy:" + e.key, 0) and self.later(e, 0):
            return
        if e.strat == "unified" and self.q("SELECT 1 FROM seen WHERE key LIKE ? LIMIT 1", pid + ":S:%"):
            return self.note(e, "SKIP", "그사이 전략이 이미 판 종목")
        b, venue = self.brokers[m], self.venue(m, "BUY")
        if self.q("SELECT 1 FROM orders WHERE pos=? AND rest=1 AND side='BUY' AND (filled>0 OR state IN " + OPEN + ")", pid) and e.at_limit:
            return self.note(e, "ORDER", "")                 # the same order already rests (or was filled) at the exchange
        why = self.held_back(m) or ("엔진 매수 뒤 %d초가 지남" % (self.now() - e.at) if self.now() - e.at > LATE.get(e.strat, LATE_S) else "") or ("" if venue else "주문할 수 있는 시간이 아님") or (self.unfit(e.symbol) if m == "stock" else "")
        if why:
            return None if self.later(e) and self.q("SELECT 1 FROM orders WHERE market=? AND state='UNCLEAR'", m) else self.note(e, "SKIP", why)
        if not self.look(m):
            return None if self.later(e) else self.note(e, "SKIP", "실계좌를 읽지 못함")
        cash, held, room = *self.accounts[m], self.budget(e.strat)
        if room <= 0:
            return self.note(e, "SKIP", "계좌 설정의 시드를 이미 다 씀")
        if m != "stock" and cash * self.rate(m) < 5000:
            return self.note(e, "SKIP", self.too_little(m, cash, room))
        if held.get(e.symbol, (0,))[0] > self.ours(m, e.symbol) * (1 + 1e-6) + 1e-9:
            return self.note(e, "SKIP", "이 프로그램이 사지 않은 같은 종목이 계좌에 있어 섞이지 않게 건너뜀")
        if m == "perp" and self.against(e.symbol, e.short):
            return self.note(e, "SKIP", "같은 코인을 반대 방향으로 이미 갖고 있어 서로 지워지므로 건너뜀")
        try:
            now = e.price if m == "stock" or e.at_limit else b.prices([e.symbol])[e.symbol]
            limit = b.price(e.symbol, D(str(now)) * (1 + (-SLIP_PCT if e.short else SLIP_PCT) / 100), e.short)
            limit = self.allowed(e.symbol, limit, e.price) if m == "stock" else limit
            qty = self.size(m, e.symbol, self.sized(e.strat, e.won), e.price if m == "stock" else limit, limit, cash, e.lev, room)
        except Exception as x:
            return None if self.later(e) else self.note(e, "SKIP", "시세나 주문 단위를 읽지 못함 " + (str(x)[:80] or type(x).__name__))
        if not qty:
            return self.note(e, "SKIP", self.too_little(m, cash, room) if room >= e.won else "계좌 설정의 시드가 얼마 안 남아 한 번 살 돈이 안 됨")
        self.position(pid, e.strat, e.symbol, e.name, m, e.short, e.lev)
        self.note(e, "ORDER", "")
        if not self.send(pid, None, e.row, m, self.route(e.symbol, "B") if venue == "KRX" else venue, e.symbol, "BUY", float(qty), float(limit), e.price, e.reason) and m != "stock":
            no = self.q("SELECT state,note FROM orders WHERE pos=? ORDER BY id DESC LIMIT 1", pid)[0]
            if no["state"] == "REFUSED" and any(x in no["note"] for x in BUSY) and self.later(e, 15):      # surely not in the market, and the reason passes: asked again while the signal is young
                self.q("DELETE FROM seen WHERE key=?", e.key)

    def later(self, e, wait=5):
        """A coin is bought once a day at the open: one unanswered question must not cost the whole day. The same signal is tried again on the next passes, as long as it is young enough.
        (Only the opening of a position: a later addition is seen once and could not come back.)"""
        if e.strat != "unified" or not e.key.startswith("unified:%s:B:" % e.pos) or self.now() - e.at > LATE[e.strat]:
            return False
        sizes = self.get("sizes", {})
        sizes.pop(e.pos, None)                               # the reader of the ledger shows a purchase once: this one shall be shown again
        self.put("sizes", sizes)
        if wait:
            self.try_at["buy:" + e.key] = self.now() + wait
        return True

    def unfit(self, symbol):
        """Why this stock must not be bought now, or ""."""
        if self.halted(symbol):
            return "급등락으로 거래가 잠시 멈춘 종목(VI)"
        info = self.about(symbol)
        return "종목 상태를 읽지 못함" if info is None else info["warn"] + " 종목" if info.get("warn") else ""

    def against(self, symbol, short):
        """The futures account holds one direction per coin: an order the other way would eat the position instead of opening one."""
        return self.q("SELECT 1 FROM positions p WHERE market='perp' AND symbol=? AND short!=? AND (qty>0 OR EXISTS(SELECT 1 FROM orders o WHERE o.pos=p.id AND o.state IN " + OPEN + "))", symbol, int(short))

    def position(self, pid, strat, symbol, name, market, short, lev):
        self.q("INSERT OR IGNORE INTO positions(id,strat,symbol,name,market,short,lev,opened) VALUES(?,?,?,?,?,?,?,?)", pid, strat, symbol, name, market, int(short), lev, self.now())

    def size(self, m, symbol, won, price, limit, cash, lev, allowed):
        """The engine's money in units of this account, cut to the cash that is really there and to what the seed still allows; 0 = too little for an order."""
        b, fee = self.brokers[m], D(str(1 + self.brokers[m].FEE))
        per = D(str(price)) * D(str(self.rate(m))) / D(str(lev)) * (fee if m == "coin" else 1)
        room = D(str(cash)) * (D("0.999") if m != "perp" else D("0.99")) * D(str(lev)) / (limit * fee)
        most = D(str(max(0.0, allowed))) * D(str(lev)) / (limit * D(str(self.rate(m))) * fee)
        qty = min(b.amount(symbol, D(str(won)) / per), b.amount(symbol, room), b.amount(symbol, most))
        return qty if qty > 0 and float(qty * limit) >= b.MIN else 0

    # ---- resting orders of 유니파이드 전략
    def rest_orders(self):
        try:
            waiting = S.unified_waiting(self.ledger)
        except Exception as e:
            return self.say("coin", "유니파이드 전략 대기 주문을 못 읽음: " + type(e).__name__)
        mine = {r["pos"]: r for r in self.q("SELECT * FROM orders WHERE rest=1 AND side='BUY' ORDER BY id")}
        for oid, (m, symbol, name, limit, won, sleeve) in waiting.items():
            pid = "unified:" + oid
            if pid in mine and (mine[pid]["state"] not in ("REFUSED", "NOT_PLACED") and (mine[pid]["state"], mine[pid]["note"]) != ("NO_FILL", "CANCELLED") or self.q("SELECT COUNT(*) FROM orders WHERE pos=? AND rest=1", pid)[0][0] >= 20) or self.now() < self.try_at.get(pid, 0):
                continue                                     # one that never reached the exchange is offered again each minute
            self.try_at[pid] = self.now() + 60
            b, why = self.brokers[m], self.held_back(m)
            if why or not self.look(m):
                if why:
                    self.not_waiting(pid, m, name, why)
                continue
            if m == "perp" and self.against(symbol, False):
                self.not_waiting(pid, m, name, "같은 코인을 반대 방향으로 갖고 있음")
                continue
            cash, held = self.accounts[m]
            if cash * self.rate(m) < 5000:                   # no money there: nothing else has to be asked. The next look that finds some places the order
                self.not_waiting(pid, m, name, self.too_little(m, cash, 1.0))
                continue
            try:
                px = b.price(symbol, limit)
                qty = self.size(m, symbol, self.sized("unified", won), px, px, cash, 1.0, self.budget("unified")) if held.get(symbol, (0,))[0] <= self.ours(m, symbol) * (1 + 1e-6) + 1e-9 else 0
            except Exception as x:
                self.not_waiting(pid, m, name, str(x)[:80] or type(x).__name__)
                continue
            if not qty:
                self.not_waiting(pid, m, name, "이 프로그램이 사지 않은 같은 종목이 계좌에 있음" if held.get(symbol, (0,))[0] > self.ours(m, symbol) * (1 + 1e-6) + 1e-9 else self.too_little(m, cash, self.budget("unified")))
                continue
            self.position(pid, "unified", symbol, name, m, False, 1.0)
            self.quiet.pop(pid, None)
            if not self.send(pid, None, str(2 * int(oid)), m, "ALWAYS", symbol, "BUY", float(qty), float(px), limit, sleeve, rest=1):
                self.quiet[pid] = "주문 거절: " + self.q("SELECT note FROM orders WHERE pos=? ORDER BY id DESC LIMIT 1", pid)[0][0]
        for pid, o in mine.items():
            oid = pid.split(":")[1]
            if oid in waiting:
                self.gone.pop(pid, None)
                continue
            since = self.now() - self.gone.setdefault(pid, self.now())
            entered = self.q("SELECT 1 FROM seen WHERE key LIKE ?", "unified:%s:B:%%" % oid)
            leaving = self.q("SELECT 1 FROM tasks WHERE pos=? AND state='OPEN'", pid)
            if o["state"] == "SENT" and o["note"] != "CANCELLED" and (leaving or since > (ORDER_S if entered else 5)):
                try:
                    self.brokers[o["market"]].cancel(o["symbol"], o["no"])
                except (Refused, Unclear):                   # too many requests, or nothing left to cancel (then follow_orders sees its end): asked again until one of them is certain
                    continue
                self.q("UPDATE orders SET note='CANCELLED' WHERE id=?", o["id"])
            elif o["state"] not in ("SENDING", "SENT", "UNCLEAR") and not entered and not leaving and since > 60 and self.q("SELECT 1 FROM positions WHERE id=? AND qty>0", pid):
                self.q("INSERT INTO tasks(pos,row,frac,engine_price,at,why) VALUES(?,?,1,?,?,?)", pid, str(2 * int(oid) + 1), o["engine_price"], self.now(), "전략이 취소한 주문의 체결분 정리")

    def not_waiting(self, pid, m, name, why):
        """Said once for each waiting order and reason: it is offered again every minute, and the same line every ten minutes hid the others."""
        if self.quiet.get(pid) != why:
            self.quiet[pid] = why
            if not any(x in why for x in NORMAL):
                self.say(m, "유니파이드 전략 %s 지정가를 걸지 못함: %s" % (name, why))

    def too_little(self, m, cash, room):
        if room <= 0:
            return "계좌 설정의 시드를 이미 다 씀"
        won = cash * self.rate(m)
        where = {"stock": "키움", "coin": "업비트", "perp": "바이비트"}[m]
        return "%s 계좌에 쓸 수 있는 돈이 모자람(%s원)" % (where, format(int(won), ",")) if won < 20000 else "한 번 살 금액이 거래소 최소 주문보다 작음"

    def sell_signal(self, e):
        pid = e.strat + ":" + e.pos
        have = self.q("SELECT 1 FROM positions p WHERE id=? AND (qty>0 OR EXISTS(SELECT 1 FROM orders o WHERE o.pos=p.id AND o.state IN " + OPEN + "))", pid)
        self.note(e, "SELL" if have else "NOTHING", "")
        if have:
            self.q("INSERT INTO tasks(pos,row,frac,keep,engine_price,at,why) VALUES(?,?,?,?,?,?,?)", pid, e.row, e.frac, e.keep, e.price, self.now(), e.reason)
        else:
            self.link(pid, e.row, e.keep)

    def link(self, pid, row, keep):
        """A waiting order that sold before the strategy said so belongs to the strategy's sale (the screens show both as one)."""
        loose = self.q("SELECT id,kind FROM orders WHERE pos=? AND rest=1 AND side='SELL' AND filled>0 AND row='' ORDER BY id", pid)
        for o in loose:
            if not keep or o["kind"] == loose[0]["kind"]:
                self.q("UPDATE orders SET row=? WHERE id=?", row, o["id"])

    # ---- orders
    def send(self, pid, task, row, market, venue, symbol, side, qty, price, engine_price, reason, rest=0, kind="", cond=0.0):
        ident, ko = "AL" + uuid.uuid4().hex[:26], "매수" if side == "BUY" else "매도"
        b, p = self.brokers[market], self.q("SELECT short,lev FROM positions WHERE id=?", pid)[0]
        try:
            rate = self.rate(market)
        except Exception:
            rate = self.usdt                                 # an exit never waits for the exchange rate
        self.q("INSERT INTO orders(ident,pos,task,row,market,venue,symbol,side,qty,price,rate,rest,engine_price,reason,sent,kind,cond,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'SENDING')", ident, pid, task, row, market, venue, symbol, side, qty, price, rate, rest, engine_price, reason, self.now(), kind, cond)
        try:
            more = dict(short=bool(p["short"]), **({"rest": True, "cond": D(str(cond))} if rest and side == "SELL" else {}))
            no = b.buy(symbol, D(str(qty)), D(str(price)), ident, venue, rest=bool(rest), lev=p["lev"], **more) if side == "BUY" else b.sell(symbol, D(str(qty)), ident, D(str(price)), venue, **more)
        except Refused as e:
            self.q("UPDATE orders SET state='REFUSED',note=? WHERE ident=?", str(e), ident)
            if venue == "SOR":                               # nothing is in the market: the same order goes to KRX at once
                ok = self.send(pid, task, row, market, "KRX", symbol, side, qty, price, engine_price, reason, rest, kind, cond)
                if ok:
                    self.put("sor_off:" + ("T" if rest else side[0]), self.day(self.now()).isoformat())
                    self.say(market, "SOR 주문이 거절되어 오늘 이 종류의 주문은 한국거래소로 냄: %s" % e)
                return ok
            self.say(market, "%s 실%s 주문 거절: %s" % (symbol, ko, e))
            return False
        except Exception as e:                               # whatever it was, the order may be in the market
            self.q("UPDATE orders SET state='UNCLEAR',note=? WHERE ident=?", (str(e) or type(e).__name__)[:160], ident)
            self.say(market, "%s 실%s 주문의 답을 받지 못해 확인하는 중" % (symbol, ko))
            return True
        self.q("UPDATE orders SET state='SENT',no=? WHERE ident=?", no, ident)
        return True

    def follow_orders(self):
        for o in self.q("SELECT * FROM orders WHERE state IN ('SENT','UNCLEAR') AND NOT(rest=1 AND side='SELL' AND state='SENT' AND market='stock') ORDER BY id"):
            b, age = self.brokers[o["market"]], self.now() - o["sent"]
            if o["filled"] >= o["qty"] * (1 - 1e-9) and o["state"] == "SENT":      # a notice told it all
                self.close_order(o, "DONE")
                continue
            try:
                if o["state"] == "UNCLEAR":
                    known = [r[0] for r in self.q("SELECT no FROM orders WHERE no!=''")]
                    no = b.find(o["symbol"], o["side"], o["qty"], o["ident"], known, o["sent"], *((o["price"], o["cond"]) if o["market"] == "stock" else ()))
                    if no:
                        self.q("UPDATE orders SET state='SENT',no=? WHERE id=?", no, o["id"])
                    elif no == "" and age > LOOKUP_S and (o["market"] != "stock" or self.agrees(o, age)):
                        self.close_order(o, "NOT_PLACED")
                    elif no is None and age > ORDER_S:       # it must not stop the program for ever: the account comparison finds what is missing
                        self.close_order(o, "NOT_PLACED")
                        self.say(o["market"], "%s 주문을 끝내 가려내지 못해 체결되지 않은 것으로 봄. 증권사 화면에서 확인 필요" % o["symbol"])
                    elif no is None:
                        self.say(o["market"], "%s 주문을 가려낼 수 없음. 증권사 화면에서 확인 필요" % o["symbol"])
                    continue
                if o["venue"] == "NXT" and age > SETTLE_S and o["note"] != "CANCELLED":
                    try:
                        b.cancel(o["symbol"], o["no"], "NXT")      # sold or bought what it could: the rest must not stay in the book
                    except Refused:
                        if age < SETTLE_S + 30:              # perhaps too many requests: again; after that there was nothing left to cancel
                            continue
                    self.q("UPDATE orders SET note='CANCELLED' WHERE id=?", o["id"])
                    o = {**dict(o), "note": "CANCELLED"}
                qty, avg, done = b.filled(o["symbol"], o["no"], o["ident"], o["sent"])
            except Exception as e:
                self.say(o["market"], "주문 확인 실패: " + (str(e)[:120] or type(e).__name__))
                continue
            self.fill(o, qty, avg)
            if o["rest"] and not done and qty < o["qty"] * (1 - 1e-9):
                if o["side"] == "SELL" and o["note"] == "CANCELLED":
                    self.withdraw(o)                         # the cancellation did not get through
                continue                                     # waits at its price; rest_orders withdraws it
            if o["rest"] and o["side"] == "SELL" and done and qty < o["qty"] * (1 - 1e-9) and o["note"] != "CANCELLED":
                self.by_hand(o)
            if done or qty >= o["qty"] * (1 - 1e-9):
                self.close_order(o, "DONE")
            elif o["side"] == "SELL":
                if age > SETTLE_S + 10 and (o["note"] == "CANCELLED" or not self.venue(o["market"], "SELL")):
                    self.close_order(o, "DONE")
            elif age > SETTLE_S + (5 if o["note"] == "CANCELLED" else 0) and self.nothing_hidden(o, age):
                self.close_order(o, "DONE")

    def agrees(self, o, age):
        """A list read page by page can miss a line: an order is called never placed only when the account says so too."""
        if not self.look("stock"):
            return False
        (held, free, _), book = self.accounts["stock"][1].get(o["symbol"], (0, 0, 0)), self.ours("stock", o["symbol"])
        if o["rest"]:                                        # a waiting sale changes no holding, but it ties the shares
            known = self.q("SELECT COALESCE(SUM(qty-filled),0) FROM orders WHERE market='stock' AND symbol=? AND side='SELL' AND state='SENT'", o["symbol"])[0][0]
            return age > ORDER_S or abs(held - free - known) <= 1e-9
        other = self.q("SELECT 1 FROM orders WHERE market='stock' AND symbol=? AND side!=? AND rest=0 AND state IN " + OPEN, o["symbol"], o["side"])      # the opposite order could have moved as many shares the other way
        return age > ORDER_S or not other and (abs(held - book) <= 1e-9 and self.booked("stock", o["symbol"]) if o["side"] == "BUY" else held >= book - 1e-9)

    def booked(self, market, symbol):
        """No waiting sale of it has sold shares that are not in the book yet: as many are tied up in the account as those orders still have to sell."""
        n = self.q("SELECT SUM(qty-filled) FROM orders WHERE market=? AND symbol=? AND side='SELL' AND rest=1 AND state IN " + OPEN, market, symbol)[0][0] or 0
        held, free, _ = self.accounts[market][1].get(symbol, (0, 0, 0))
        return n <= 1e-9 or held - free >= n * (1 - 1e-6) - 1e-9

    def nothing_hidden(self, o, age):
        """Before a buy is called final: the account must not hold more of it than the fills say (a fill reported late would never be sold)."""
        if age <= ORDER_S and self.q("SELECT 1 FROM orders WHERE market=? AND symbol=? AND side='SELL' AND rest=0 AND state IN " + OPEN, o["market"], o["symbol"]):
            return False                                     # a sale not booked yet would hide it
        if not self.look(o["market"]):
            return False
        held, book = self.accounts[o["market"]][1].get(o["symbol"], (0,))[0], self.ours(o["market"], o["symbol"])
        if held <= book * (1 + 1e-6) + 1e-9:                 # fewer than the book says, or a waiting sale that sold without being booked: shares just bought could hide behind it
            return age > ORDER_S or held >= book * (1 - 1e-6) - 1e-9 and self.booked(o["market"], o["symbol"])
        if age > 60:
            self.say(o["market"], "%s: 체결 내역보다 계좌 수량이 많아 확인하는 중" % o["symbol"])
            if o["venue"] == "SOR":
                self.put("sor_off", True)                    # the parts of such an order are not told apart: no more of them
        return age > ORDER_S                                 # so long after it the rest is the owner's own purchase: left alone, and our part can be sold again

    def fill(self, o, qty, avg):
        """The exchange reports totals; only the difference is booked, in one transaction."""
        old = self.q("SELECT filled,avg FROM orders WHERE id=?", o["id"])[0]
        more = min(qty, o["qty"]) - old["filled"]
        if more <= 1e-12:
            return
        b, won = self.brokers[o["market"]], qty * avg - old["filled"] * old["avg"]
        self.cx.execute("BEGIN IMMEDIATE")
        try:
            p, perp = self.q("SELECT * FROM positions WHERE id=?", o["pos"])[0], o["market"] == "perp"
            if o["side"] == "BUY":
                self.q("UPDATE positions SET entry=? WHERE id=?", (p["qty"] * p["entry"] + won) / (p["qty"] + more), o["pos"])
            if perp and o["side"] == "BUY":                  # cost = the margin in won
                paid, gain = won * o["rate"] / p["lev"], 0.0
                self.q("UPDATE positions SET qty=qty+?,cost=cost+? WHERE id=?", more, paid, o["pos"])
            elif o["side"] == "BUY":
                paid, gain = won * (1 + b.FEE), 0.0
                self.q("UPDATE positions SET qty=qty+?,cost=cost+? WHERE id=?", more, paid, o["pos"])
            else:
                part = min(1.0, more / p["qty"]) if p["qty"] else 0.0
                paid = p["cost"] * part
                gain, left = won * (1 - b.FEE - b.TAX) - paid, max(0.0, p["qty"] - more)
                if perp:
                    gain = ((won - more * p["entry"]) * (-1 if p["short"] else 1) - (won + more * p["entry"]) * b.FEE) * o["rate"]
                self.q("UPDATE positions SET qty=?,cost=?,realized=realized+? WHERE id=?", 0.0 if left < 1e-9 else left, p["cost"] - paid, gain, o["pos"])
                self.q("UPDATE tasks SET done=done+? WHERE id=?", more, o["task"])
            self.q("UPDATE orders SET filled=?,avg=?,cost=cost+?,gain=gain+? WHERE id=?", min(qty, o["qty"]), avg, paid, gain, o["id"])
            if self.prices and o["rest"] and str(o["kind"]).startswith("T") and o["market"] == "stock" and min(qty, o["qty"]) >= o["qty"] - 1e-9:
                self.prices.met(p["symbol"], max(avg, o["price"]))      # the strategy may not have seen its target: its stop would stay low
            self.cx.execute("COMMIT")
        except Exception:
            self.cx.execute("ROLLBACK")
            raise

    def close_order(self, o, state):
        n = self.q("SELECT filled FROM orders WHERE id=?", o["id"])[0][0]
        self.q("UPDATE orders SET state=? WHERE id=?", state if n else ("NO_FILL" if state == "DONE" else state), o["id"])
        if not n and o["side"] == "BUY" and not o["rest"]:
            self.say(o["market"], "%s 실매수 체결 없음 (엔진 %s원, 지정가 %s원)" % (o["symbol"], text(D(str(o["engine_price"]))), text(D(str(o["price"])))))

    def work_sales(self):
        for m in self.brokers:                               # a new session opened: refused sales do not wait for their turn
            old, now = self.place.get(m), self.venue(m, "SELL")
            self.place[m] = now
            if now and now != old:
                self.opened[m] = self.now()
                self.q("UPDATE tasks SET next_try=0 WHERE state='OPEN' AND pos IN (SELECT id FROM positions WHERE market=?)", m)
        for t in self.q("SELECT t.*,p.symbol,p.market,p.name,p.qty AS held FROM tasks t JOIN positions p ON p.id=t.pos WHERE t.state='OPEN' ORDER BY t.id"):
            try:
                self.sale(t)
            except Exception as e:
                self.say(t["market"], "%s 매도 처리 오류: %s %s" % (t["symbol"], type(e).__name__, str(e)[:120]))

    def stays(self, t):
        """Shares of a position that the strategy keeps after this sale."""
        return t["keep"] * self.bought(t["pos"])

    def bought(self, pos):
        return self.q("SELECT COALESCE(SUM(filled),0)*COALESCE((SELECT adj FROM positions WHERE id=?),1) FROM orders WHERE pos=? AND side='BUY'", pos, pos)[0][0]

    def watch(self):
        """Nothing that should have been sold may stay unsold in silence."""
        for t in self.q("SELECT t.*,p.symbol,p.market,p.name FROM tasks t JOIN positions p ON p.id=t.pos WHERE t.state='OPEN' AND p.qty>0 AND t.at<?", self.now() - 300):
            b = self.brokers[t["market"]]
            if not b.ready():
                self.say(t["market"], "%s: 매도 신호가 났지만 API 키가 없어 팔지 못함" % t["name"])
            elif self.quiet.get(t["pos"]) != "MIN" and self.venue(t["market"], "SELL") and self.now() - self.opened.get(t["market"], 0) > 300:
                self.say(t["market"], "%s: 매도 신호 뒤 5분이 넘도록 다 팔지 못함. 계좌에서 확인 필요" % t["name"])
        low = {}
        if self.venue("stock", "SELL") == "KRX" and "stock" in self.accounts:
            for p in self.q("SELECT * FROM positions WHERE market='stock' AND qty>0 AND id NOT IN (SELECT pos FROM tasks WHERE state='OPEN')"):
                stop = ((self.plans.get(p["id"]) or {}).get("stop") or 0) / (p["adj"] or 1)
                price, read = self.prices.price(p["symbol"]) if self.prices else (0, 0)
                if not price:
                    price, read = self.accounts["stock"][1].get(p["symbol"], (0, 0, 0))[2], self.account_at.get("stock", 0)
                if stop and 0 < price <= stop and not self.halted(p["symbol"]):
                    low[p["id"]] = self.under.get(p["id"], self.now())
                    base = (self.about(p["symbol"]) or {}).get("base") or 0
                    if self.now() - low[p["id"]] < STOP_S or read <= low[p["id"]] or not base:      # read again since: a stop just raised must not meet an older price
                        continue
                    if stop > base * 1.3:                    # not a price of today's range: a split or a holding long below it, a person should look
                        self.say("stock", "%s: 손절가가 오늘 가격 범위 밖이라 자동으로 팔지 않음. 계좌에서 확인 필요" % p["name"])
                    elif self.force(p["strat"], p["id"].split(":", 1)[1], p["symbol"], 100, "STOP_NO_SIGNAL"):
                        self.say("stock", "%s: 손절가 아래인데 전략의 매도 신호가 없어 직접 시장가로 팖" % p["name"])
        self.under = low
        if self.prices and self.prices.trouble() and self.q("SELECT 1 FROM positions WHERE market='stock' AND qty>0 LIMIT 1"):
            self.say("stock", "실시간 시세가 끊겼고 현재가 조회도 안 됨: " + self.prices.trouble() + " · 거래소에 걸어 둔 매도만 작동")

    def force(self, strat, pos, symbol, pct, why="MANUAL_SELL"):
        """The owner's sell button, when the strategy's own sale could not be written down (no quote, its quantity just changed): the real holding is sold all the same."""
        with self.lock:
            p = self.q("SELECT * FROM positions WHERE strat=? AND qty>0 AND (id=? OR (?='gmo' AND symbol=?)) ORDER BY opened DESC LIMIT 1", strat, strat + ":" + str(pos), strat, symbol)
            if not p:
                return False
            p = p[0]
            if not self.q("SELECT 1 FROM tasks WHERE pos=? AND state='OPEN'", p["id"]):
                price = (self.accounts.get(p["market"]) or (0, {}))[1].get(p["symbol"], (0, 0, 0))[2] or p["entry"]
                self.q("INSERT INTO tasks(pos,row,frac,keep,engine_price,at,why) VALUES(?,?,?,?,?,?,?)", p["id"], "", min(100.0, float(pct)) / 100, None, price, self.now(), why)
            return True

    def tidy(self):
        """What the real account does not hold must not keep a place and money of a strategy: the buy was skipped or not filled, or the owner sold it."""
        if self.drop is None or self.now() - self.idle_at < 10:
            return
        self.idle_at, idle = self.now(), {}
        try:
            believed = S.still_open(self.ledger)
        except Exception as e:
            return self.say("stock", "전략 보유 종목을 읽지 못함: " + type(e).__name__)
        for pid, (strat, pos, code, qty, m) in believed.items():
            if self.held_back(m) or not self.accounts.get(m) or not self.venue(m, "SELL") or (m == "stock" and self.venue(m, "SELL") != "KRX"):
                continue                                     # the real account cannot be judged now
            if self.q("SELECT 1 FROM positions WHERE id=? AND qty>0", pid) or self.q("SELECT 1 FROM orders WHERE pos=? AND state IN " + OPEN, pid) or not self.q("SELECT 1 FROM seen WHERE strat=? LIMIT 1", strat):
                continue
            if strat == "unified" and not self.q("SELECT 1 FROM seen WHERE key LIKE ? LIMIT 1", pid + ":B:%"):
                continue                                     # its purchase is still being tried
            since, asked = self.idle.get(pid, (self.now(), 0.0))
            if self.now() - since >= 60 and self.now() - asked >= 60:
                asked = self.now(); self.drop(strat, pos, code, qty)
            idle[pid] = (since, asked)
        self.idle = idle

    def clock_back(self):
        """The PC clock was set back: times noted for "not before" would hold sales up."""
        if self.now() < self.last_step - 5:
            self.q("UPDATE tasks SET next_try=0,at=MIN(at,?) WHERE state='OPEN'", self.now())
            for x in (self.try_at, self.account_at, self.compared, self.hands_off, self.pulled, self.over, self.under, self.stood):
                x.clear()
            self.less, self.rest_at, self.told_at, self.usdt_at, self.idle, self.idle_at = {}, 0.0, 0.0, 0.0, {}, 0.0

    def sale(self, t):
        m, b = t["market"], self.brokers[t["market"]]
        want = t["want"]
        if self.q("SELECT 1 FROM orders WHERE pos=? AND NOT(rest=1 AND side='SELL') AND state IN " + OPEN, t["pos"]):
            return                                     # a buy not final yet, or a sale on its way
        if m == "stock" and want is None and t["keep"] and whole(t["held"] - self.stays(t)) < 1:      # the waiting order has sold it already: the others stay where they are
            self.q("UPDATE tasks SET want=0,state='DONE' WHERE id=?", t["id"])
            return self.link(t["pos"], t["row"], t["keep"])
        if not self.clear_way(t):
            return
        t = {**dict(t), "held": self.q("SELECT qty FROM positions WHERE id=?", t["pos"])[0][0]}
        if want is None:
            want = t["held"] if t["frac"] >= 0.999 else t["held"] * t["frac"]
            if t["keep"]:                              # what a waiting order has already sold is not sold again
                want = max(0.0, t["held"] - self.stays(t))
            try:
                want = float(b.amount(t["symbol"], want + 1e-9)) if t["frac"] < 0.999 or m == "stock" else want
            except Refused:
                return                                 # the order unit cannot be read now: next pass
            if m == "coin" and t["frac"] < 0.999:
                if not self.look(m):
                    return                             # decided with the price of now, not with an old one
                want = self.whole_or_enough(t, want, b.MIN)
            self.q("UPDATE tasks SET want=? WHERE id=?", want, t["id"])
        left, venue = min(want - t["done"], t["held"]), self.venue(m, "SELL")
        if left <= 1e-9:
            self.q("UPDATE tasks SET state='DONE' WHERE id=?", t["id"])
            return self.link(t["pos"], t["row"], t["keep"])
        if self.now() < t["next_try"] or not venue or not self.look(m):
            return
        self.compare(m)
        _, free, price = self.accounts[m][1].get(t["symbol"], (0, 0, 0))
        try:
            left = float(b.amount(t["symbol"], min(left, free) + 1e-9))
        except Refused:
            return
        if left <= 0:
            self.q("UPDATE tasks SET next_try=? WHERE id=?", self.now() + 60, t["id"])
            return
        if m == "coin" and 0 < left * (price or t["engine_price"]) < b.MIN:      # the price fell: it is sold as soon as it is worth enough again
            self.q("UPDATE tasks SET next_try=? WHERE id=?", self.now() + 20, t["id"])
            if self.quiet.get(t["pos"]) != "MIN":
                self.quiet[t["pos"]] = "MIN"
                self.say(m, "%s: 값이 내려 업비트 최소 주문금액 %s원보다 작음. 다시 넘으면 바로 팖" % (t["name"], format(b.MIN, ",")))
            return
        tries = self.q("SELECT COUNT(*) FROM orders WHERE task=? AND venue='NXT'", t["id"])[0][0]      # outside the regular session only limit orders are taken: each one goes lower, at most 5 % below
        low = min(x for x in (price, t["engine_price"]) if x) if price or t["engine_price"] else 0
        limit = float(self.allowed(t["symbol"], b.price(t["symbol"], D(str(low)) * (1 - D(min(tries + 1, 5)) / 100)), price)) if venue == "NXT" else 0.0
        ok = self.send(t["pos"], t["id"], t["row"], m, self.route(t["symbol"], "S") if venue == "KRX" else venue, t["symbol"], "SELL", left, limit, t["engine_price"], t["why"])
        fails = t["fails"] + (0 if ok else 1)
        self.q("UPDATE tasks SET next_try=?,fails=? WHERE id=?", self.now() + (20 if ok else 30 if fails < 10 else 60), fails, t["id"])

    def whole_or_enough(self, t, want, least):
        """A sale of a part at Upbit: the part itself must be sellable, and what stays must be sellable later; otherwise everything goes at once."""
        price = (self.accounts.get(t["market"]) or (0, {}))[1].get(t["symbol"], (0, 0, 0))[2] or t["engine_price"] or 0
        if not price:
            return want
        want = max(want, float(self.brokers[t["market"]].amount(t["symbol"], least * 1.01 / price)))      # the price may move a little before the order arrives
        return t["held"] if (t["held"] - want) * price < REST else want

    def copy(self):
        for e in self.events():
            try:
                self.buy(e) if e.side == "BUY" else self.sell_signal(e)
            except Exception as x:                           # e.g. the exchange rate could not be read: the ledger shows a purchase once, so without this it was lost without a word
                if e.side == "BUY" and not self.q("SELECT 1 FROM orders WHERE pos=? AND side='BUY'", e.strat + ":" + e.pos):
                    if self.later(e, 15):
                        continue
                    self.note(e, "SKIP", "처리 오류 " + type(x).__name__)
                self.say(e.market, "%s %s 처리 오류: %s %s" % (S.NAMES[e.strat], e.name, type(x).__name__, str(x)[:120]))

    def check_accounts(self):
        for m in self.brokers:                               # its own clock: others read the account too, and a comparison must not wait for them to stop
            if self.brokers[m].ready() and self.now() - self.compared.get(m, 0) > (4 if m == "stock" and self.by_owner else ACCOUNT_S) and self.look(m):
                self.compare(m)

    # ---- one pass
    def step(self):
        with self.lock:
            for part in (self.clock_back, self.hear, self.follow_orders, self.copy, self.rest_orders, self.work_sales, self.follow_rest, self.rest_sales, self.check_accounts, self.watch, self.tidy, self.follow_cash, self.audit, self.keep_copy):
                try:
                    part()
                except Exception as e:                       # the other parts, above all the sales, still run
                    self.say("stock", "실주문 처리 오류(%s): %s %s" % (part.__name__, type(e).__name__, str(e)[:160]))
            self.last_step = self.now()
            self.view = self.snapshot()

    def snapshot(self):
        rows = lambda sql: [dict(r) for r in self.q(sql)]
        prices = {s: v[2] for m in self.accounts for s, v in self.accounts[m][1].items() if v[2]}
        return {"at": self.now(), "keys": {m: b.ready() for m, b in self.brokers.items()}, "links": dict(self.links), "rate": self.usdt, "cash": {m: v[0] for m, v in self.accounts.items()}, "all_cash": {k: {"free": self.free_cash(k)} for k in S.all_cash(self.ledger)}, "positions": [{**p, "now": prices.get(p["symbol"], 0)} for p in rows("SELECT * FROM positions WHERE qty>0")], "orders": rows("SELECT o.*,p.strat,p.name,p.short,p.lev FROM orders o JOIN positions p ON p.id=o.pos WHERE o.filled>0 ORDER BY o.id"),
                "waiting": {**{k.split(":")[1]: v for k, v in self.quiet.items()}, **{r["pos"].split(":")[1]: "" for r in rows("SELECT pos FROM orders WHERE rest=1 AND side='BUY' AND state='SENT'")}},
                "log": rows("SELECT * FROM log ORDER BY rowid DESC LIMIT 200")}

    def start(self):
        self.step()                                          # the first look marks history before the engine can add anything
        if self.prices:
            self.prices.start(self.halt)
        self.thread = threading.Thread(target=self.run, name="live-orders", daemon=True)
        self.thread.start()

    def withdraw_waiting(self):
        """The program closes: a waiting purchase must not be filled while nobody can sell it again. It is offered again at the next start if the strategy still wants it."""
        if not self.lock.acquire(timeout=2):
            return
        try:
            for o in self.q("SELECT * FROM orders WHERE rest=1 AND side='BUY' AND state='SENT' AND market!='stock'"):
                b = self.brokers[o["market"]]
                try:
                    b.cancel(o["symbol"], o["no"])
                    self.q("UPDATE orders SET note='CANCELLED' WHERE id=?", o["id"])
                    qty, avg, done = b.filled(o["symbol"], o["no"], o["ident"], o["sent"])
                    self.fill(o, qty, avg)
                    if done:
                        self.close_order(o, "DONE" if qty else "NOT_PLACED")
                except Exception:                            # the next start reads how it ended
                    continue
        finally:
            self.lock.release()

    def run(self):
        wake = self.notices.wake if self.notices is not None else self.halt
        while not self.halt.is_set():
            end = time.monotonic() + 2                       # a notice from Kiwoom or a new fill of a strategy ends the pause
            while not wake.wait(0.2) and time.monotonic() < end and not self.marks.changed():
                pass
            if self.halt.wait(0.1):
                break
            if wake is not self.halt:
                wake.clear()
            try:
                self.step()
            except Exception as e:
                try:
                    self.say("stock", "실주문 처리 오류: " + type(e).__name__ + " " + str(e)[:160])
                except Exception:
                    pass
        self.marks.close()
