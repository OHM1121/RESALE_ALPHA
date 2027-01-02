"""실전: thousands of random failures on a pretended Kiwoom server (the real client and the real order handler run; no network).
Whatever happens - lost answers, half fills, late reports, a dead token, too many requests, restarts, the owner trading by hand - these must hold:
1 the owner's own shares are never touched (every second run: with 계좌 내 모든 시드 활용, where the cash may never fall below what is owed at settlement)  2 a strategy never has more at work than its seed  3 no position is bought twice  4 once the line is good again, what the strategies sold is sold and what they hold is in the book."""
import datetime as dt, json, pathlib, random, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # an English Windows cannot print the Korean summary
from artitrade_pc.live import brokers as B, notices as N, signals as S, trader as T

START = dt.datetime(2027, 1, 5, 9, 30, tzinfo=S.KST).timestamp()


class Clock:
    def __init__(self, at): self.at = at
    def time(self): return self.at
    def sleep(self, s): self.at += max(0.0, s)


class Answer:
    def __init__(self, d, code=200, head=None): self.d, self.status_code, self.headers = d, code, head or {}
    def json(self):
        if self.d is None: raise ValueError("html")
        return self.d


class Server:
    """One Kiwoom account. `own` = what the owner bought by hand."""
    def __init__(self, rnd, clock, cash=3e7):
        self.r, self.c, self.owed, self.cash, self.held, self.own, self.orders, self.calm, self.token, self.px, self.bad, self.base, self.rested, self.waited = rnd, clock, 0, cash, {}, {}, [], False, 0, {}, [], {}, 0, 0; self.paid = {}; self.news = None; self.nosor, self.tells = rnd.random() < .3, rnd.random() < .6
    def chance(self, p): return not self.calm and self.r.random() < p
    def post(self, url, json=None, headers=None, timeout=0):
        self.c.at += self.r.uniform(.02, .3)
        if url.endswith("/oauth2/token"):
            if self.chance(.05): return Answer(None)
            self.token += 1; return Answer({"return_code": 0, "token": "T%d" % self.token, "expires_dt": dt.datetime.fromtimestamp(self.c.at + 86400, S.KST).strftime("%Y%m%d%H%M%S")})
        tr = headers["api-id"]
        if self.chance(.02): raise OSError("line cut before the order arrived")
        if self.chance(.01): self.token += 1                                                # another program took a new token
        if headers["authorization"] != "Bearer T%d" % self.token: return Answer({"return_code": 3, "return_msg": "인증에 실패했습니다[8005:Token이 유효하지 않습니다]"})
        if self.chance(.03): return Answer({"return_code": 5, "return_msg": "허용된 요청 개수를 초과하였습니다[1700:허용된 API 요청 개수를 초과하였습니다]"})
        self.match()
        a = {"kt10000": self.order, "kt10001": self.order, "kt10003": self.cancel, "kt00001": self.money, "kt00018": self.stock, "kt00009": self.fills, "ka10075": self.waiting, "ka10100": self.info, "ka00001": lambda *a: Answer({"return_code": 0, "acctNo": "1234567811"})}[tr](tr, json, headers)
        if self.chance(.03): raise OSError("line cut after the order arrived")
        if self.chance(.01): return Answer(None, 502)
        return a
    def order(self, tr, b, h):
        code, q, buy = b["stk_cd"], int(b["ord_qty"]), tr == "kt10000"
        if self.chance(.04): return Answer({"return_code": 20, "return_msg": "[2000](주문 거부)"})
        if b["dmst_stex_tp"] == "NXT" and b["trde_tp"] != "0": return Answer({"return_code": 20, "return_msg": "[407022] 시장가 불가"})
        if buy and code in self.own: self.bad.append("오너가 가진 종목을 삼")
        p = self.px[code]; limit = float(b["ord_uv"] or 0)
        if buy and q * limit * 1.00015 > self.cash - self.owed + 1: self.bad.append("결제할 돈이 모자란 매수(미수)")
        if buy and q * limit * 1.00015 > self.cash + 1e-6: return Answer({"return_code": 20, "return_msg": "증거금 부족"})
        if b["dmst_stex_tp"] == "SOR" and self.nosor: return Answer({"return_code": 20, "return_msg": "SOR 주문 불가"})
        if not buy and q > self.held.get(code, 0) - self.locked(code):
            if q > self.held.get(code, 0): self.bad.append("판 수량이 계좌보다 많음")
            return Answer({"return_code": 20, "return_msg": "매도가능수량 부족"})
        if not buy and b["trde_tp"] in ("0", "28") and b["dmst_stex_tp"] != "NXT":      # waits at the exchange
            self.orders.append({"no": len(self.orders) + 1, "code": code, "buy": False, "q": q, "parts": [], "p": p, "limit": limit, "stop": float(b["cond_uv"] or 0), "cond": float(b["cond_uv"] or 0), "left": q, "seen": self.c.at, "day": self.today()}); self.rested += 1; self.match()
            return Answer({"return_code": 0, "ord_no": "%07d" % len(self.orders)})
        ok = b["trde_tp"] in ("3", "13") or (limit >= p if buy else limit <= p)
        n = q if ok and (self.calm or not buy or self.r.random() < .8) else self.r.randint(0, q - 1) if ok and buy else 0
        if buy: self.cash -= n * p * 1.00015; self.paid[code] = self.paid.get(code, 0) + n * p; self.held[code] = self.held.get(code, 0) + n
        else: self.cash += n * p * .998; self.less(code, n); self.held[code] = self.held.get(code, 0) - n
        cut = self.r.randint(0, n); parts = [x for x in (cut, n - cut) if x] or [0]
        self.orders.append({"no": len(self.orders) + 1, "code": code, "buy": buy, "q": q, "parts": parts, "p": p, "seen": self.c.at + (0 if self.calm else self.r.choice((0, 0, 1, 4, 20))), "day": self.today(), "limit": limit, "sor": "Y" if b["dmst_stex_tp"] == "SOR" else "N"})
        if n: self.tell(self.orders[-1], n)
        return Answer({"return_code": 0, "ord_no": "%07d" % len(self.orders)})
    def less(self, code, n): self.paid[code] = self.paid.get(code, 0) * (1 - n / self.held[code]) if self.held.get(code) else 0
    def tell(self, o, n):
        """The notice of a fill, as Kiwoom sends it; sometimes lost."""
        if self.news is None or self.chance(.15): return
        o["sum"] = o.get("sum", 0) + n
        self.news.alive_at = self.c.at; self.news.take("00", {"9203": "%07d" % o["no"], "904": "0000000", "9001": "A" + o["code"], "913": "체결", "907": "2" if o["buy"] else "1", "900": str(o["q"]), "902": str(o["q"] - sum(o["parts"])), "903": str(round(sum(o["parts"]) * o["p"])), "2136": o.get("sor", "N")})
        self.news.take("04", {"9001": "A" + o["code"], "930": str(self.held[o["code"]]), "933": str(self.held[o["code"]] - self.locked(o["code"])), "10": "-%d" % self.px[o["code"]]})
    def today(self): return dt.datetime.fromtimestamp(self.c.at, S.KST).strftime("%Y%m%d")
    def locked(self, code): return sum(o.get("left", 0) for o in self.orders if o["code"] == code)
    def match(self):
        """Waiting sales meet the price; what is left at the end of the day is gone."""
        for o in self.orders:
            if not o.get("left"): continue
            if o["day"] != self.today(): o["left"] = 0; continue
            p = self.px[o["code"]]
            if o["stop"] and p <= o["stop"]: o["stop"] = 0; o["fell"] = True
            if o["stop"] or p < o["limit"]: continue
            n = o["left"] if self.calm or self.r.random() < .7 else self.r.randint(0, o["left"])
            if n and "cond" in o and o["cond"] and p > o["cond"] + 1e-6 and not o.get("fell"): self.bad.append("손절가 %s 위에서 %s에 팔림" % (o["cond"], p))
            if n: o["left"] -= n; o["parts"].append(n); o["p"] = p; o["seen"] = self.c.at + (0 if self.calm else self.r.choice((0, 0, 1, 4, 20))); self.cash += n * p * .998; self.less(o["code"], n); self.held[o["code"]] -= n; self.waited += 1; self.tell(o, n)
    def cancel(self, tr, b, h):
        o = next(o for o in self.orders if o["no"] == int(b["orig_ord_no"]))
        if "left" not in o: return Answer({"return_code": 0, "ord_no": "0009999"})
        if not o["left"]: return Answer({"return_code": 20, "return_msg": "취소할 수량이 없음"})
        n, o["left"] = o["left"], 0
        return Answer({"return_code": 0, "ord_no": "0009999", "cncl_qty": "%012d" % (n if self.tells else 0)})
    def waiting(self, tr, b, h): return self.page([{"ord_no": "%07d" % o["no"], "orig_ord_no": "0000000", "stk_cd": o["code"], "oso_qty": str(o["left"])} for o in self.orders if o.get("left")], "oso", h, 4)
    def info(self, tr, b, h): return Answer({"return_code": 0, "state": "증거금20%|담보대출", "auditInfo": "정상", "orderWarning": "0", "nxtEnable": "Y" if int(b["stk_cd"]) % 20 else "N", "lastPrice": "%08d" % self.base[b["stk_cd"]]})
    def money(self, tr, b, h): return Answer({"return_code": 0, "100stk_ord_alow_amt": "%015d" % self.cash, "d2_entra": "%015d" % (self.cash - self.owed)})
    def page(self, rows, name, h, size):
        i = int(h.get("next-key") or 0); more = i + size < len(rows)
        return Answer({"return_code": 0, name: rows[i:i + size]}, head={"cont-yn": "Y", "next-key": str(i + size)} if more else {"cont-yn": "N"})
    def stock(self, tr, b, h):
        rows = [{"stk_cd": "A" + c, "rmnd_qty": "%015d" % n, "trde_able_qty": "%015d" % (n - self.locked(c)), "cur_prc": "%012d" % self.px[c], "pur_amt": "%015d" % self.paid.get(c, 0)} for c, n in sorted(self.held.items()) if n]
        return self.page(rows, "acnt_evlt_remn_indv_tot", h, 3)
    def fills(self, tr, b, h):
        rows = []
        for o in self.orders:
            if o["code"] != b["stk_cd"] or o["day"] != b["ord_dt"]: continue
            base = {"ord_no": "%07d" % o["no"], "ord_qty": "%010d" % o["q"], "io_tp_nm": "현금매수" if o["buy"] else "현금매도", "ord_uv": "%010d" % o.get("limit", 0), "cond_uv": "%010d" % o.get("cond", 0)}
            if o["seen"] > self.c.at or o["parts"] in ([0], []): rows.append({**base, "cntr_no": "", "cntr_qty": "0", "cntr_uv": "0"})
            else: rows += [{**base, "cntr_no": "%07d" % (100 * o["no"] + i), "cntr_qty": "%010d" % n, "cntr_uv": "%010d" % o["p"], "cntr_tm": "10:00:0%d" % i} for i, n in enumerate(o["parts"])]
        if rows and self.chance(.2): rows.insert(0, dict(rows[-1]))                         # the same fill listed twice
        return self.page(rows, "acnt_ord_cntr_prst_array", h, 2)


class Noting(T.Trader):
    """The real order handler; notes for each position the amount it was sized to."""
    right = None
    def buy(self, e, *a, **k): self.pid = "%s:%s" % (e.strat, e.pos); return super().buy(e, *a, **k)
    def sized(self, strat, won): out = super().sized(strat, won); self.right[self.pid] = max(out, self.right.get(self.pid, 0)); return out


def p_trail(k): return k % 4 == 0


class Storm(unittest.TestCase):
    SEED, rested, waited, dropped, pressed, alone = 2_000_000, 0, 0, 0, 0, 0
    def run_one(self, n, steps=130):
        rnd, clock, every = random.Random(n), Clock(START), n % 2; sv = Server(rnd, clock, 4e6 if every else 3e7); sv.owed = every * 700000; codes = ["%06d" % (i * 10) for i in range(1, 9)]
        for c in codes: sv.px[c] = sv.base[c] = rnd.choice((900, 4200, 15300, 61200, 210500))
        for c in codes[:3]: sv.own[c] = sv.held[c] = rnd.randint(1, 50); sv.paid[c] = sv.held[c] * 10000.0      # the owner held these before
        events, engine, k, bought, plan = {"trend": [], "close": []}, {}, 0, {}, {}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            home, led = pathlib.Path(d) / "home", pathlib.Path(d) / "led"; led.mkdir()
            (led / S.OPERATION).write_text(json.dumps({"stock": {"trend": {**({"all_cash": True} if every else {}), "seed": self.SEED}, "close": {"seed": self.SEED, **({"all_cash": True} if every else {})}}}), encoding="utf-8")
            old = S.stock_events, S.unified_events, S.unified_waiting, B.time, S.exits, S.still_open; S.still_open = lambda root: {"%s:%d" % (s, p): (s, str(p), c, "1", "stock") for p, (s, c, _) in engine.items()}; S.exits = lambda root: {p: {**v, "now": sv.px[v["code"]]} for p, v in plan.items()}; S.stock_events = lambda root, s: list(events.get(s, ())); S.unified_events = lambda *a: []; S.unified_waiting = lambda *a: {}; B.time = clock
            if n % 4 > 1: sv.news = N.Notices(clock.time); sv.news.heard = True
            right = {}; new = lambda: Noting(home, led, {"stock": B.Kiwoom("K", "S", sv), "coin": B.Upbit("", ""), "perp": B.Bybit("", "")}, clock.time, lambda w: {s: {"won": max(10000, v)} for s, v in w.items()}, notices=sv.news)
            Noting.right = right; seen_by = new
            def drop(s, pos, c, qty):
                """The strategy ends a holding the account does not have: that had better be true at the server, whatever the program was told."""
                mine = {r["no"].lstrip("0") for r in x.q("SELECT no FROM orders WHERE pos=? AND no!=''", s + ":" + pos)}; net = sum((1 if o["buy"] else -1) * sum(o["parts"]) for o in sv.orders if str(o["no"]) in mine)
                self.assertEqual(net, 0, "시드 %d: 들고 있는 %s:%s을 전략에서 지움" % (n, s, pos)); Storm.dropped += 1
                if int(pos) in engine: del engine[int(pos)], plan[s + ":" + pos]; events[s].append(S.Event("%s:%s:D" % (s, pos), s, pos, "SELL", c, c, 0.0, sv.px[c], clock.at, "MANUAL", 1.0, "d" + pos, keep=0.0))
            def new(): t = seen_by(); t.drop = drop; return t
            try:
                x = new(); x.step()
                for i in range(steps):
                    sv.calm = i >= steps - 30
                    for c in codes:
                        if rnd.random() < .3: sv.px[c] = max(500, round(sv.px[c] * rnd.uniform(.985, 1.015), -2))
                    if not sv.calm and rnd.random() < .25:
                        k += 1; s, c = rnd.choice(("trend", "close")), rnd.choice(codes); won = rnd.choice((300000, 500000, 900000))
                        events[s].append(S.Event("%s:%d:B" % (s, k), s, str(k), "BUY", c, c, won, sv.px[c], clock.at, "t", row=str(k))); engine[k] = (s, c, 1.0); bought[k] = won; e = sv.px[c]
                        plan["%s:%d" % (s, k)] = {"code": c, "targets": [(e * 1.012, 0.0)] if s == "close" else [(e * 1.02, .7), (e * 1.04, .35)], "stop": e * (.98 if s == "close" else .96), "trail": p_trail(k)}
                    for g in plan.values():                                                  # a trailing stop follows the highest price
                        if g["trail"]: g["stop"] = max(g["stop"], sv.px[g["code"]] * .96)
                    if engine and not sv.calm and rnd.random() < .03: g = plan[rnd.choice(list(plan))]; sv.px[g["code"]] = max(500, round(g["stop"] * rnd.uniform(.85, .99), -2))      # a fall past the stop while the feed, and so the strategy, is silent
                    for p, (s, c, left) in list(engine.items()):
                        if rnd.random() < .05 and not sv.calm or i == steps - 28 and p % 2:
                            part = 1.0 if sv.calm or rnd.random() < .6 else .5; keep = 0.0 if part == 1.0 else left * .5; g = plan["%s:%d" % (s, p)]; g["targets"] = [(t, min(q, keep)) for t, q in g["targets"] if min(q, keep) < keep]
                            events[s].append(S.Event("%s:%d:S%d" % (s, p, i), s, str(p), "SELL", c, c, 0.0, sv.px[c], clock.at, "t", part, str(1000 + i), keep=keep))
                            if part == 1.0: del engine[p], plan["%s:%d" % (s, p)]
                            else: engine[p] = (s, c, left * .5)
                    if engine and i < steps - 28 and rnd.random() < .02: p = rnd.choice(list(engine)); Storm.pressed += x.force(engine[p][0], p, engine[p][1], rnd.choice((50, 100)))      # the owner's sell button
                    if not sv.calm and rnd.random() < .01: x.cx.close(); clock.at += rnd.choice((3, 30, 200)); x = new()      # killed and started again
                    x.step(); clock.at += rnd.choice((2, 2, 2, 10, 40)) if not sv.calm else 40
                    ours = x.ours("stock")
                    for c, q in sv.own.items(): self.assertGreaterEqual(sv.held.get(c, 0), q, "시드 %d: 오너 주식 %s을 건드림" % (n, c))
                    for s in () if every else ("trend", "close"):
                        cost, got = x.q("SELECT COALESCE(SUM(cost),0),COALESCE(SUM(realized),0) FROM positions WHERE strat=?", s)[0]; self.assertLessEqual(cost, self.SEED + max(0, got) + 1, "시드 %d: %s 시드 초과" % (n, s))
                sv.match()
                for _ in range(4): clock.at += 61; x.step()                                  # the prices stand still: everything must settle
                ours = x.ours("stock")
                if every: self.assertGreaterEqual(sv.cash, sv.owed - 1, n)
                self.assertEqual(x.q("SELECT count(*) FROM positions WHERE adj!=1")[0][0], 0, "시드 %d: 없던 액면분할" % n)
                self.assertEqual(sv.bad, [], n); self.assertEqual(x.q("SELECT count(*) FROM orders WHERE state IN ('SENDING','SENT','UNCLEAR') AND NOT(rest=1 AND side='SELL' AND state='SENT')")[0][0], 0, n)
                real, book = {"%d" % o["no"]: o["left"] for o in sv.orders if o.get("left")}, {r["no"]: r["qty"] - r["filled"] for r in x.q("SELECT no,qty,filled FROM orders WHERE state='SENT'")}; self.assertEqual(real, book, "시드 %d: 거래소에 걸린 것과 기록이 다름" % n)
                Storm.rested += sv.rested; Storm.waited += sv.waited
                Storm.alone += x.q("SELECT count(*) FROM tasks WHERE why='STOP_NO_SIGNAL'")[0][0]
                for p, v in plan.items():                                                    # under its stop nothing may still be held
                    if x.venue("stock", "SELL") == "KRX" and sv.px[v["code"]] <= v["stop"] <= sv.base[v["code"]] * 1.3: self.assertEqual((x.q("SELECT qty FROM positions WHERE id=?", p) or [[0]])[0][0], 0, "시드 %d: %s 손절가 아래인데 안 팔림" % (n, p))
                for p, v in plan.items():                                                    # everything still held stands under an order that protects it or sells it at its target
                    q = (x.q("SELECT qty FROM positions WHERE id=?", p) or [[0]])[0][0]; out = x.q("SELECT COALESCE(SUM(qty-filled),0) FROM orders WHERE pos=? AND state='SENT' AND rest=1", p)[0][0]
                    if q and sv.px[v["code"]] > v["stop"] and x.venue("stock", "SELL") == "KRX" and sv.base[v["code"]] * .7 <= v["stop"] and all(t <= sv.base[v["code"]] * 1.3 for t, _ in v["targets"]): self.assertEqual(out, q, "시드 %d: %s 걸어 둔 매도가 모자람" % (n, p))
                for c in codes: self.assertAlmostEqual(sv.held.get(c, 0) - sv.own.get(c, 0), ours.get(c, 0), msg="시드 %d: %s 계좌와 기록이 다름" % (n, c))
                left = {int(r["id"].split(":")[1]) for r in x.q("SELECT id FROM positions WHERE qty>0")}; self.assertLessEqual(left, set(engine), "시드 %d: 전략이 판 것이 남음" % n)
                for r in x.q("SELECT p.id,SUM(o.filled*o.avg) w FROM orders o JOIN positions p ON p.id=o.pos WHERE o.side='BUY' GROUP BY p.id"): self.assertLessEqual(r["w"], (right[r["id"]] if every else bought[int(r["id"].split(":")[1])]) * 1.006, "시드 %d: 두 번 삼" % n)
                return len(sv.orders), x.q("SELECT count(*) FROM orders WHERE filled>0")[0][0]
            finally: x.cx.close(); S.stock_events, S.unified_events, S.unified_waiting, B.time, S.exits, S.still_open = old
    def test_storms(self):
        import os; a, n = int(os.environ.get("STORM_FROM", 0)), int(os.environ.get("STORM_N", 25)); tot = [self.run_one(i) for i in range(a, a + n)]
        self.assertGreater(sum(t[1] for t in tot), 5 * n)
        print("폭풍 %d회, 주문 %d건, 체결 %d건, 걸어 둔 매도 %d건, 그 체결 %d건, 전략에서 정리 %d건, 강제매도 %d건, 신호 없이 손절 %d건" % (n, sum(t[0] for t in tot), sum(t[1] for t in tot), self.rested, self.waited, self.dropped, self.pressed, self.alone))


if __name__ == "__main__": unittest.main()
