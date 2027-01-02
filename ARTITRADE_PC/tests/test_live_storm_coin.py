"""실전: the same storms on a pretended Upbit and a pretended Bybit (real clients, real order handler, no network): spot buys, shorts, resting limit orders, lost answers, half fills, restarts, the owner's own coins."""
import datetime as dt, json, os, pathlib, random, sys, tempfile, unittest
from urllib.parse import parse_qsl
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # an English Windows cannot print the Korean summary
from artitrade_pc.live import brokers as B, signals as S, trader as T
from test_live_storm import Answer, Clock, START


class Exchange:
    """Both exchanges. Upbit orders are found by identifier / uuid, Bybit ones by orderLinkId; a resting order fills when the price comes to it."""
    def __init__(self, rnd, clock): self.r, self.c, self.calm, self.px, self.own, self.held, self.krw, self.usdt, self.orders, self.mode, self.bad = rnd, clock, False, {}, {}, {}, 2e7, 9000.0, [], "REGULAR_MARGIN", []
    def chance(self, p): return not self.calm and self.r.random() < p
    def request(self, how, url, timeout=0, headers=None, params=None, json=None, data=None):
        self.c.at += self.r.uniform(.02, .2); path = url.split(".com", 1)[1]; order = how != "GET"
        if self.chance(.02): raise OSError("cut before")
        if self.chance(.02): return Answer({"error": {"name": "too_many_requests"}}, 429) if "upbit" in url else Answer({"retCode": 10006, "retMsg": "too many"})
        a = self.upbit(how, path, params or json or {}) if "upbit" in url else self.bybit(how, *(path.split("?") + [""])[:2], params, data)
        if self.chance(.03 if order else .01): raise OSError("cut after")
        if self.chance(.01): return Answer(None, 502) if self.r.random() < .5 else Answer({"retCode": 10016, "retMsg": "server error"}) if "bybit" in url else Answer({}, 500)
        return a
    def new(self, sym, buy, q, limit, rest, ident, reduce=False):
        if any(o["ident"] == ident for o in self.orders): self.bad.append("같은 주문 번호를 두 번 보냄")
        o = dict(no="N%d" % len(self.orders), sym=sym, buy=buy, q=q, limit=limit, rest=rest, ident=ident, done=0.0, avg=0.0, state="live", at=self.c.at); self.orders.append(o); p = self.px[sym]
        if not limit or (limit >= p if buy else limit <= p): self.take(o, q if self.calm or self.r.random() < .75 or not limit else q * self.r.random(), p)
        if not rest or o["done"] >= q * (1 - 1e-9): o["state"] = "end"
        return o
    def take(self, o, n, p):
        n = float(B.D(str(n)).quantize(B.D("0.00000001") if "-" in o["sym"] else B.D("0.1"), B.ROUND_FLOOR)); n = min(n, o["q"] - o["done"])
        if n <= 0: return
        s = o["sym"]
        if o["buy"] and "-" in s and n * p * 1.0005 > self.krw + 1: self.bad.append("원화가 마이너스")
        o["avg"] = (o["avg"] * o["done"] + n * p) / (o["done"] + n); o["done"] += n; self.held[s] = round(self.held.get(s, 0) + (n if o["buy"] else -n), 8)
        if "-" in s: self.krw -= (1 if o["buy"] else -1) * n * p * (1.0005 if o["buy"] else .9995)
    def tied(self, kind):
        """Money locked in resting buy orders."""
        return sum((o["q"] - o["done"]) * o["limit"] * 1.0006 for o in self.orders if o["state"] == "live" and o["buy"] and kind in o["sym"])
    def asks(self, s): return round(sum(o["q"] - o["done"] for o in self.orders if o["state"] == "live" and not o["buy"] and o["sym"] == s), 8)
    def move(self):
        for o in self.orders:
            if o["state"] == "live" and (self.px[o["sym"]] <= o["limit"] if o["buy"] else self.px[o["sym"]] >= o["limit"]):
                self.take(o, o["q"] - o["done"] if self.r.random() < .7 else (o["q"] - o["done"]) * .5, o["limit"])
                if o["done"] >= o["q"] * (1 - 1e-9): o["state"] = "end"
    def upbit(self, how, path, p):
        if path == "/v1/ticker": return Answer([{"market": m, "trade_price": self.px[m]} for m in p["markets"].split(",")])
        if path == "/v1/accounts": return Answer([{"currency": "KRW", "balance": str(self.krw - self.tied("-")), "locked": str(self.tied("-"))}] + [{"currency": k[4:], "balance": repr(round(v - self.asks(k), 8)), "locked": repr(self.asks(k))} for k, v in self.held.items() if "-" in k and v > 0])
        if path == "/v1/orders":
            q, l = float(p["volume"]), float(p.get("price") or 0)
            if p["side"] == "bid" and q * l < 5000 or p["side"] == "ask" and q * self.px[p["market"]] < 5000: return Answer({"error": {"name": "under_min_total"}}, 400)
            if p["side"] == "ask" and q > self.held.get(p["market"], 0) - self.asks(p["market"]) + 1e-9 and q <= self.held.get(p["market"], 0) + 1e-9: return Answer({"error": {"name": "insufficient_funds_ask"}}, 400)
            if p["side"] == "ask" and q > self.held.get(p["market"], 0) + 1e-9: self.bad.append("코인을 가진 것보다 많이 팖"); return Answer({"error": {"name": "insufficient_funds_ask"}}, 400)
            if p["side"] == "bid" and p["market"] in self.own: self.bad.append("오너가 가진 코인을 삼")
            return Answer({"uuid": self.new(p["market"], p["side"] == "bid", q, l, p["ord_type"] == "limit" and "time_in_force" not in p, p["identifier"])["no"]}, 201)
        o = next((o for o in self.orders if o["no"] == p.get("uuid") or o["ident"] == p.get("identifier")), None)
        if not o: return Answer({"error": {"name": "order_not_found"}}, 404)
        if how == "DELETE":
            if o["state"] != "live": return Answer({"error": {"name": "order_not_found"}}, 404)
            o["state"] = "end"
        return Answer({"uuid": o["no"], "state": "wait" if o["state"] == "live" else "cancel", "executed_volume": str(o["done"]), "price": str(o["limit"]), "trades": [{"funds": repr(o["done"] * o["avg"])}] if o["done"] else []})
    def bybit(self, how, path, query, params, data):
        q = {**dict(parse_qsl(query)), **(params or {}), **(json.loads(data) if data else {})}; ok = lambda r=None, c=0: Answer({"retCode": c, "retMsg": "", "result": r or {}, "time": int(self.c.at * 1000)}); s = q.get("symbol")
        if path.endswith("/time"): return ok()
        if path.endswith("instruments-info"): return ok({"list": [{"lotSizeFilter": {"qtyStep": "0.1", "minOrderQty": "0.1"}, "priceFilter": {"tickSize": "0.0001"}}]})
        if path.endswith("tickers"): return ok({"list": [{"lastPrice": str(self.px[s])}]})
        if path.endswith("account/info"): return ok({"marginMode": self.mode})
        if path.endswith("set-margin-mode"):
            if any(v for k, v in self.held.items() if "-" not in k): self.bad.append("포지션이 있는데 증거금 방식을 바꿈")
            self.mode = q["setMarginMode"]; return ok()
        if path.endswith("set-leverage"): return ok(c=110043)
        if path.endswith("wallet-balance"): return ok({"list": [{"coin": [{"coin": "USDT", "walletBalance": str(self.usdt), "totalPositionIM": str(sum(abs(v) * self.px[k] for k, v in self.held.items() if "-" not in k)), "totalOrderIM": str(self.tied("USDT"))}]}]})
        if path.endswith("position/list"): return ok({"list": [{"symbol": k, "size": str(abs(v)), "markPrice": str(self.px[k])} for k, v in self.held.items() if "-" not in k and v]})
        if path.endswith("closed-pnl"): return ok({"list": []})
        if path.endswith("order/create"):
            n, have, buy = float(q["qty"]), self.held.get(s, 0), q["side"] == "Buy"
            if q["reduceOnly"]:
                if not have or (have > 0) == buy: return ok(c=110017)
                n = min(n, abs(have))
            elif have and (have > 0) != buy: self.bad.append("반대 방향 주문으로 포지션이 지워짐")
            return ok({"orderId": self.new(s, buy, n, float(q.get("price") or 0), q.get("timeInForce") == "GTC", q["orderLinkId"])["no"]})
        if path.endswith("order/cancel"):
            o = next(o for o in self.orders if o["no"] == q["orderId"]); c = 0 if o["state"] == "live" else 110001; o["state"] = "end"; return ok(c=c)
        o = next((o for o in self.orders if o["ident"] == q["orderLinkId"]), None)
        return ok({"list": [{"orderId": o["no"], "cumExecQty": str(o["done"]), "avgPrice": str(o["avg"]), "orderStatus": "New" if o["state"] == "live" else "Cancelled"}] if o and (o["state"] == "live") == path.endswith("realtime") else []})


class CoinStorm(unittest.TestCase):
    SEED, rested, met = 6_000_000, 0, 0
    def run_one(self, n, steps=130):
        rnd, clock = random.Random(n), Clock(START); ex = Exchange(rnd, clock); names = ["AAA", "BBB", "CCC", "DDD", "EEE"]; both = [(c, p) for c in names for p in (False, True)]; sym = lambda c, p: c + "USDT" if p else "KRW-" + c
        for c in names: v = rnd.choice((.7, 12.0, 350.0)); ex.px[sym(c, True)], ex.px[sym(c, False)] = v, v * 1400
        ex.px["KRW-USDT"] = 1400.0; every = n % 2
        if every: ex.krw, ex.usdt = 2.5e6, 1500.0                                              # 계좌 내 모든 시드 활용: little money, no seed limit
        if n % 3: ex.own["KRW-AAA"] = ex.held["KRW-AAA"] = 1e5 / ex.px["KRW-AAA"]
        if n % 4 == 0: ex.mode, ex.own["BBBUSDT"] = "ISOLATED_MARGIN", 5.0; ex.held["BBBUSDT"] = 5.0
        events, engine, waiting, k, plan = [], {}, {}, 0, {}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            home, led = pathlib.Path(d) / "home", pathlib.Path(d) / "led"; led.mkdir(); (led / S.OPERATION).write_text(json.dumps({"coin": {"unified": {"seed": self.SEED, **({"all_cash": True} if every else {})}}}), encoding="utf-8")
            old = S.stock_events, S.unified_events, S.unified_waiting, B.time, S.coin_exits; S.coin_exits = lambda *a: {"unified:%d" % q: {"targets": [(t, 0.0)], "stop": 0, "now": 0} for q, t in plan.items()}; S.stock_events = lambda *a: []; S.unified_events = lambda *a: list(events); S.unified_waiting = lambda *a: dict(waiting); B.time = clock
            new = lambda: T.Trader(home, led, {"stock": B.Kiwoom("", ""), "coin": B.Upbit("K", "S", ex), "perp": B.Bybit("K", "S", ex)}, clock.time, lambda w: {s: {"won": max(10000, v)} for s, v in w.items()})
            try:
                x = new(); x.step()
                for i in range(steps):
                    ex.calm = i >= steps - 40
                    for c, p in both:
                        if rnd.random() < .4: ex.px[sym(c, p)] = float("%.4g" % (ex.px[sym(c, p)] * rnd.uniform(.98, 1.02)))
                    ex.move()
                    if not ex.calm and rnd.random() < .2:
                        k += 1; c, p = rnd.choice(both); short = p and rnd.random() < .6; won = rnd.choice((300000, 700000))
                        events.append(S.Event("unified:%d:B:1" % k, "unified", str(k), "BUY", sym(c, p), c, won, ex.px[sym(c, p)], clock.at, "t", row=str(2 * k), market="perp" if p else "coin", short=short, lev=1.0)); engine[k] = (c, p, short)
                        if not p and k % 3: plan[k] = ex.px[sym(c, p)] * 1.015
                    if not ex.calm and rnd.random() < .08:
                        k += 1; c, p = rnd.choice(both); waiting[str(k)] = ("perp" if p else "coin", sym(c, p), c, ex.px[sym(c, p)] * .97, 400000, "FLUSH")
                    for w, (m, s, c, l, won, _) in list(waiting.items()):
                        if ex.px[s] <= l: waiting.pop(w); events.append(S.Event("unified:%s:B:1" % w, "unified", w, "BUY", s, c, won, l, clock.at, "t", row=str(2 * int(w)), market=m, at_limit=True, lev=1.0)); engine[int(w)] = (c, m == "perp", False)
                        elif ex.calm or rnd.random() < .03: waiting.pop(w)
                    for q, t in list(plan.items()):
                        if q in engine and ex.px[sym(engine[q][0], False)] >= t and rnd.random() < .7: c = engine.pop(q)[0]; plan.pop(q); events.append(S.Event("unified:%d:S:%d" % (q, 5000 + i), "unified", str(q), "SELL", sym(c, False), c, 0.0, t, clock.at, "TP", 1.0, str(5000 + i), market="coin", short=False, lev=1.0))
                    for q, (c, p, short) in list(engine.items()):
                        if not ex.calm and rnd.random() < .05 or i == steps - 38 and q % 2:
                            part = 1.0 if ex.calm or rnd.random() < .6 else .5
                            events.append(S.Event("unified:%d:S:%d" % (q, i), "unified", str(q), "SELL", sym(c, p), c, 0.0, ex.px[sym(c, p)], clock.at, "t", part, str(1000 + i), market="perp" if p else "coin", short=short, lev=1.0))
                            if part == 1.0: del engine[q]; plan.pop(q, None)
                    if not ex.calm and rnd.random() < .01: x.cx.close(); clock.at += rnd.choice((3, 30, 200)); x = new()
                    x.step(); clock.at += rnd.choice((2, 2, 2, 10, 40)) if not ex.calm else 40
                    for s, q in ex.own.items(): self.assertGreaterEqual(ex.held.get(s, 0), q * (1 - 1e-9), "시드 %d: 오너의 %s을 건드림" % (n, s))
                    cost, got = x.q("SELECT COALESCE(SUM(cost),0),COALESCE(SUM(realized),0) FROM positions")[0]; self.assertLessEqual(cost, (2.5e6 + 1500 * 1400 + 5e4 if every else self.SEED) + max(0, got) + 2, "시드 %d: 시드 초과" % n)
                for _ in range(4): clock.at += 40; x.step()                                  # a target met in the last steps still has to be sold and confirmed
                self.assertEqual(ex.bad, [], n); self.assertEqual([dict(r) for r in x.q("SELECT id,market,state,note,rest FROM orders WHERE state IN ('SENDING','SENT','UNCLEAR') AND NOT(rest=1 AND side='SELL' AND state='SENT')")], [], n)
                real, book = {o["no"]: round(o["q"] - o["done"], 8) for o in ex.orders if o["state"] == "live"}, {r["no"]: round(r["qty"] - r["filled"], 8) for r in x.q("SELECT no,qty,filled FROM orders WHERE state='SENT'")}; self.assertEqual(real, book, "시드 %d: 거래소에 걸린 것과 기록이 다름" % n); CoinStorm.rested += sum(not o["buy"] and o["rest"] for o in ex.orders); CoinStorm.met += sum(not o["buy"] and o["rest"] and o["done"] > 0 for o in ex.orders)
                for c, p in both:
                    s = sym(c, p); book = sum(r["qty"] * (-1 if r["short"] else 1) for r in x.q("SELECT qty,short FROM positions WHERE symbol=?", s)); real = ex.held.get(s, 0) - ex.own.get(s, 0)
                    self.assertAlmostEqual(real, book, delta=max(1e-6, 5100 / ex.px[s] if not p else 1e-6), msg="시드 %d: %s 계좌와 기록이 다름" % (n, s))
                # under 5,000 won Upbit sells nothing; what is left may gain a little afterwards
                left = {int(r["id"].split(":")[1]) for r in x.q("SELECT id,qty,symbol,market FROM positions WHERE qty>0") if r["market"] == "perp" or r["qty"] * ex.px[r["symbol"]] >= 5800}; self.assertLessEqual(left, set(engine), "시드 %d: 전략이 판 것이 남음" % n)
                return len(ex.orders), x.q("SELECT count(*) FROM orders WHERE filled>0")[0][0]
            finally: x.cx.close(); S.stock_events, S.unified_events, S.unified_waiting, B.time, S.coin_exits = old
    def test_storms(self):
        a, n = int(os.environ.get("STORM_FROM", 0)), int(os.environ.get("STORM_N", 25)); tot = [self.run_one(i) for i in range(a, a + n)]; self.assertGreater(sum(t[1] for t in tot), 5 * n); print("걸어 둔 매도 %d건, 그 체결 %d건" % (self.rested, self.met)); print("코인 폭풍 %d회, 주문 %d건, 체결 %d건" % (n, sum(t[0] for t in tot), sum(t[1] for t in tot)))


if __name__ == "__main__": unittest.main()
