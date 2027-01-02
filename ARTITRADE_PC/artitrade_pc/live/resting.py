"""Sell orders that wait at the exchange from the moment of the purchase (owner 2026-11-27 R15, 2027-01-02): targets as limit orders, the rest of the shares under a stop-limit order (스톱지정가).

One share can stand in one order only. Where a target would take every share, the stop rests and gives way while the price is close to the target.
A stop-limit order is taken by KRX 08:30-15:30 and is good for that day, so all of them are placed again every morning (https://download.kiwoom.com/hero4_help_new/4991.htm)."""
import datetime as dt
from decimal import Decimal as D

from . import signals as S
from .brokers import Refused, Unclear, text

NEAR = 0.005            # this close to its price an order takes the shares over; it gives them back at twice the distance
UNDER = D("0.03")       # limit of a stop order below its trigger: it must sell in a falling market
STEP = 0.005            # a trailing stop moves when it would be this much higher
PER_PASS = 4            # requests in one pass: purchases and sales must not wait behind forty of these
OPEN = "('SENDING','SENT','UNCLEAR')"


def whole(x):
    return max(0, int(x + 1e-6))


def wanted(held, bought, plan, price, base, now_resting):
    """[(kind, price, quantity)] that should stand at the exchange. kind "T1","T2" = limit sale, "S" = stop. `now_resting`: the kinds standing now. `base`: yesterday's close."""
    low, high = (base * 0.7, base * 1.3) if base else (0, 1e18)
    left, lots = held, []
    for i, (target, keep) in enumerate(plan["targets"]):
        n = whole(left - bought * keep)
        if n:
            lots.append(["T%d" % (i + 1), target, n]); left -= n
    stop = plan.get("stop") or 0
    if stop and price and price <= stop:                     # the strategy sells now; an order placed now would only stand in its way
        return []
    if stop and not low <= stop:                             # cannot be reached today
        stop = 0
    if stop and lots:
        if price and price <= stop * (1 + NEAR * (2 if not any(k[0] == "T" for k in now_resting) and "S" in now_resting else 1)):
            lots, left = [], held
        elif not whole(left):
            kind, target, n = lots[-1]
            if not price or price < target * (1 - NEAR * (2 if kind in now_resting else 1)):
                lots.pop(); left += n
    out = [tuple(x) for x in lots if x[1] <= high]
    if stop and whole(left):
        out.append(("S", stop, whole(left)))
    return out


class Resting:
    """Part of Trader."""

    def day(self, at):
        return dt.datetime.fromtimestamp(at, S.KST).date()

    def resting(self, pos=None):
        return self.q("SELECT * FROM orders WHERE rest=1 AND side='SELL' AND state IN " + OPEN + (" AND pos=?" if pos else "") + " ORDER BY id", *([pos] if pos else []))

    def rest_sales(self):
        """Keeps what stands at the exchange equal to what the strategies want."""
        for m, read in (("stock", S.exits), ("coin", S.coin_exits)):
            self.rest_market(m, read)

    def rest_market(self, m, read):
        b = self.brokers[m]
        if not b.ready() or self.venue(m, "SELL") != ("KRX" if m == "stock" else "ALWAYS") or m not in self.accounts or self.q("SELECT 1 FROM orders WHERE market=? AND state='UNCLEAR'", m):
            return
        try:
            plans = read(self.ledger)
        except Exception as e:
            return self.say(m, "매도 예정가를 못 읽음: " + type(e).__name__)
        if m == "stock":
            self.plans = plans
        jobs = []
        for p in self.q("SELECT * FROM positions WHERE market=? AND qty>0 ORDER BY opened", m):
            if self.q("SELECT 1 FROM tasks WHERE pos=? AND state='OPEN'", p["id"]) or self.q("SELECT 1 FROM orders WHERE pos=? AND (rest=0 OR state!='SENT') AND state IN " + OPEN, p["id"]):
                continue
            have, plan = self.resting(p["id"]), plans.get(p["id"])
            if self.now() < self.hands_off.get(p["id"], 0) or p["symbol"] in self.missing.get(m, ()) or m == "stock" and self.halted(p["symbol"]):
                continue
            want = []
            if plan and m == "coin":
                price = float(b.price(p["symbol"], D(str(plan["targets"][0][0])), True)); n = float(b.amount(p["symbol"], p["qty"] + 1e-9))
                want = [("T1", price, n)] if n * price >= b.MIN else []
            elif plan:
                bought = self.bought(p["id"])
                price = plan.get("now") or self.accounts["stock"][1].get(p["symbol"], (0, 0, 0))[2]
                info = self.about(p["symbol"])
                if info is None:
                    continue
                want = [(k, float(b.price(p["symbol"], D(str(x)), k != "S")), n) for k, x, n in wanted(p["qty"], bought, plan, price, info.get("base"), {o["kind"] for o in have})]
            for o in have:
                now = (o["kind"], o["cond"] if o["kind"] == "S" else o["price"], round(o["qty"] - o["filled"], 8))
                close = next((w for w in want if plan.get("trail") and w[0] == o["kind"] == "S" and abs(w[2] - now[2]) < 1e-9 and now[1] < w[1] < now[1] * (1 + STEP)), None)
                if now in want or close:                     # a trailing stop is raised in steps, not with every tick
                    want.remove(close or now)
                elif o["note"] != "CANCELLED":
                    jobs.append((0, o, None)); want = None; break      # one change at a time: its shares are free only when it is gone
                else:
                    want = None; break
            jobs += [(1 if w[0] == "S" else 2, p, w) for w in want or []]
        for _, r, w in sorted(jobs, key=lambda j: j[0])[:PER_PASS]:
            if w is None:
                self.withdraw(r)
            elif self.now() >= self.try_at.get("rest:" + r["id"], 0):
                self.place_sale(r, *w)
                if self.q("SELECT 1 FROM orders WHERE market=? AND state='UNCLEAR'", m):
                    return                                   # its answer got lost: nothing else goes out before it is found

    def place_sale(self, p, kind, price, qty):
        m = p["market"]; b, stop = self.brokers[m], kind == "S"
        limit = float(self.allowed(p["symbol"], b.price(p["symbol"], D(str(price)) * (1 - UNDER)), price)) if stop else price
        venue = "ALWAYS" if m == "coin" else "KRX" if stop else self.route(p["symbol"], "T")
        if not self.send(p["id"], None, "", m, venue, p["symbol"], "SELL", qty, limit, price, "손절 스톱지정가" if stop else kind[1:] + "차 목표 지정가", rest=1, kind=kind, cond=price if stop else 0.0):
            self.try_at["rest:" + p["id"]] = self.now() + 60

    def withdraw(self, o):
        if o["note"] == "CANCELLED" and self.now() - self.pulled.get(o["id"], 0) < 5:
            return
        try:
            n = self.brokers[o["market"]].cancel(o["symbol"], o["no"], o["venue"])
        except Refused:                                      # nothing left to cancel, or too many requests: follow_rest sees which
            n = None
        except Unclear:
            return
        self.pulled[o["id"]] = self.now()
        self.q("UPDATE orders SET note='CANCELLED',cancelled=? WHERE id=?", n, o["id"])

    def follow_rest(self):
        """Which of them were filled or are gone. One question for all, and only when a notice, a cancellation or the clock asks for it."""
        mine = [o for o in self.resting() if o["state"] == "SENT" and o["market"] == "stock"]      # Upbit tells the end of each order itself: follow_orders
        if not mine:
            return
        b, hit = self.brokers["stock"], self.hit
        every = 60 if self.notices is not None and self.notices.alive() else 15
        if not any(o["no"] in hit or o["note"] == "CANCELLED" for o in mine) and self.now() - self.rest_at < every:
            return
        try:
            left = b.resting()
        except Exception as e:
            return self.say("stock", "걸어 둔 매도를 확인하지 못함: " + (str(e)[:100] or type(e).__name__))
        self.rest_at, self.hit = self.now(), set()
        for o in mine:
            try:
                there = left.get(o["no"])
                if there is not None and self.day(o["sent"]) == self.day(self.now()):
                    if there < o["qty"] - o["filled"] - 1e-9:
                        self.fill(o, *b.filled(o["symbol"], o["no"], o["ident"], o["sent"])[:2])
                    if o["note"] == "CANCELLED":
                        self.withdraw(o)
                    elif self.q("SELECT filled FROM orders WHERE id=?", o["id"])[0][0] >= o["qty"] - there - 1e-9:
                        self.stood[o["id"]] = self.now()     # it stands there, and all it has sold is booked
                elif self.now() - o["sent"] > 10 or o["note"] == "CANCELLED" or o["no"] in hit:
                    self.ended(o)
            except Exception as e:
                self.say("stock", "%s 걸어 둔 매도 확인 실패: %s" % (o["symbol"], str(e)[:100] or type(e).__name__))

    def unread(self, symbol, since):
        """Is there a waiting sale of this stock that has not been seen standing since then? It may be what took the missing shares: never the owner's sale before that is known, however long the exchange cannot be read."""
        return any(self.stood.get(o["id"], 0) < since for o in self.resting() if o["symbol"] == symbol and o["market"] == "stock")

    def ended(self, o):
        """It no longer stands there. Closed only when it is certain how many shares it sold."""
        first = self.over.setdefault(o["id"], self.now())
        qty, avg, _ = self.brokers["stock"].filled(o["symbol"], o["no"], o["ident"], o["sent"])
        self.fill(o, qty, avg)
        full = qty >= o["qty"] - 1e-9
        if not full:
            if not self.look("stock"):
                return
            held, book, age = self.accounts["stock"][1].get(o["symbol"], (0,))[0], self.ours("stock", o["symbol"]), self.now() - first
            sure = self.day(o["sent"]) != self.day(self.now()) or o["cancelled"] is not None and 0 < o["cancelled"] <= o["qty"] and qty + o["cancelled"] >= o["qty"] - 1e-9
            mixed = self.q("SELECT 1 FROM orders WHERE market='stock' AND symbol=? AND rest=0 AND state IN " + OPEN, o["symbol"])      # shares just bought would hide the ones this order sold
            if (held < book - 1e-9 or mixed and not sure) and age < 600 or not sure and age < 20 and (held > book + 1e-9 or o["note"] != "CANCELLED"):
                if age > 60:
                    self.say("stock", "%s: 걸어 둔 매도의 체결 내역을 기다리는 중" % o["symbol"])
                return
            if o["note"] != "CANCELLED" and self.day(o["sent"]) == self.day(self.now()) and self.venue("stock", "SELL") == "KRX":
                self.by_hand(o)
        self.over.pop(o["id"], None); self.pulled.pop(o["id"], None)
        self.close_order(o, "DONE")

    def by_hand(self, o):
        self.hands_off[o["pos"]] = self.now() + 600
        self.say(o["market"], "%s: 걸어 둔 매도를 밖에서 취소하신 것으로 보고 10분 동안 다시 걸지 않음" % o["symbol"])

    def clear_way(self, t):
        """Before a sale by signal: what stands at the exchange for these shares goes first. True = nothing is left there."""
        mine = self.resting(t["pos"])
        if not mine:
            return True
        b, px = self.brokers["stock"], t["engine_price"] or 0
        if any(o["kind"] != "S" and px >= o["price"] * 0.995 or o["kind"] == "S" and px <= o["cond"] for o in mine) and self.now() - t["at"] < 4:
            self.hit.update(o["no"] for o in mine)           # the price is there: the waiting order sells these shares itself
        else:
            for o in mine:
                if o["state"] == "SENT":
                    self.withdraw(o)
        self.follow_rest()
        return not self.resting(t["pos"])
