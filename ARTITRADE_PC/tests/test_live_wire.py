"""Every request that leaves for 키움 · 업비트 · 바이비트 and every answer that is read, field by field (written after 500 planted defects, 2027-01-02)."""
import base64, datetime as dt, hashlib, hmac, json, unittest
from decimal import Decimal as D
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

from artitrade_pc.live import brokers as B

NOW = 1799100000.0


class Net:
    def __init__(self, *answers): self.a, self.calls = list(answers), []
    def _r(self, url, k):
        self.calls.append((url, k)); a = self.a.pop(0)
        if isinstance(a, Exception): raise a
        def read():
            if isinstance(a[1], Exception): raise a[1]
            return a[1]
        return type("R", (), {"status_code": a[0], "json": staticmethod(read), "headers": a[2] if len(a) > 2 else {}})()
    def post(self, url, **k): return self._r(url, k)
    def request(self, how, url, **k): return self._r(how + " " + url, k)


class Clocked(unittest.TestCase):
    def setUp(self):
        self.t, self.slept = NOW, []
        def sleep(s): self.slept.append(round(s, 3)); self.t += s
        p = mock.patch.object(B, "time", mock.Mock(time=lambda: self.t, sleep=sleep)); p.start(); self.addCleanup(p.stop)


class Numbers(unittest.TestCase):
    def test_ticks_on_and_around_every_step(self):
        for table in (B.STOCK, B.COIN):
            for i, (low, unit) in enumerate(table[:-1]):
                self.assertEqual((B.tick(low, table), B.tick(low + unit, table), B.tick(low + unit / 2, table), B.tick(low + unit / 2, table, True)), (low, low + unit, low, low + unit)); under = table[i + 1][1]; self.assertEqual(B.tick(low - under / 2, table), low - under)
        self.assertEqual([int(u) for _, u in B.STOCK], [1000, 500, 100, 50, 10, 5, 1]); self.assertEqual(B.tick(1, B.STOCK), 1)
    def test_text(self):
        for v, w in ((D("59400.0"), "59400"), (100, "100"), ("1E-7", "0.0000001"), (D("1E+3"), "1000"), (0.1, "0.1"), (D("12.50"), "12.5"), (1000.0, "1000")): self.assertEqual(B.text(v), w)
    def test_padded_numbers(self):
        for v, n, s in (("000123", 123, 123), ("-00000005000", 5000, -5000), ("--123", 123, -123), ("+1,234", 1234, 1234), ("", 0, 0), (None, 0, 0), ("-", 0, 0), ("x", 0, 0), (" 7 ", 7, 7), (" -7", 7, -7), (0, 0, 0), (2.5, 2.5, 2.5)): self.assertEqual((B._n(v), B._signed(v)), (n, s), v)
    def test_codes(self):
        for v, w in (("A005930", "005930"), ("005930_NX", "005930"), ("005930_AL", "005930"), ("J580011", "580011"), ("Q500001", "500001"), ("0001A0", "0001A0"), ("A0001A0", "0001A0"), ("A12345", "A12345"), (None, ""), ("", ""), (" 005930 ", "005930")): self.assertEqual(B._code(v), w)


class Kiwoom(Clocked):
    T = (200, {"token": "t", "return_code": 0, "expires_dt": "20991231235959"})
    def make(self, *a, shared=None, token=True): self.net = Net(*([self.T] if token and not shared else []), *a); return B.Kiwoom("KEY", "SEC", self.net, shared)
    def body(self, i=-1): return self.net.calls[i][1]["json"]
    def test_orders(self):
        ok = (200, {"ord_no": "0000139", "return_code": 0})
        for call, tr, want in ((lambda k: k.buy("005930", 3, D("60300"), "x", "KRX"), "kt10000", ("KRX", "3", "60300", "10", "")), (lambda k: k.buy("005930", 3, D("60300"), "x", "SOR"), "kt10000", ("SOR", "3", "60300", "10", "")), (lambda k: k.buy("005930", 3, D("60300"), "x", "NXT"), "kt10000", ("NXT", "3", "60300", "0", "")),
                               (lambda k: k.sell("005930", 3, "x"), "kt10001", ("KRX", "3", "", "3", "")), (lambda k: k.sell("005930", 3, "x", D("0"), "SOR"), "kt10001", ("SOR", "3", "", "3", "")), (lambda k: k.sell("005930", 3, "x", D("59400"), "NXT"), "kt10001", ("NXT", "3", "59400", "0", "")),
                               (lambda k: k.sell("005930", 3, "x", D("72100"), "SOR", rest=True, cond=D("0.0")), "kt10001", ("SOR", "3", "72100", "0", "")), (lambda k: k.sell("005930", 3, "x", D("57700"), "KRX", rest=True, cond=D("59500.0")), "kt10001", ("KRX", "3", "57700", "28", "59500"))):
            k = self.make(ok); self.assertEqual(call(k), "139"); b = self.body(); self.assertEqual((b["dmst_stex_tp"], b["ord_qty"], b["ord_uv"], b["trde_tp"], b["cond_uv"]), want); self.assertEqual(b["stk_cd"], "005930")
            url, q = self.net.calls[-1]; self.assertEqual((url, q["headers"]["api-id"], q["headers"]["authorization"], q["timeout"]), ("https://api.kiwoom.com/api/dostk/ordr", tr, "Bearer t", 6)); self.assertNotIn("cont-yn", q["headers"])
        for a in ({"return_code": 0}, {"ord_no": "", "return_code": 0}, {"ord_no": "0000000"}):
            with self.assertRaises(B.Unclear): self.make((200, a)).sell("005930", 3, "x")
        self.assertEqual([str(self.make().amount("005930", q)) for q in (3, 2.9999999, 2.9, 0.5)], ["3", "3", "2", "0"])
    def test_cancel_tells_how_many(self):
        for told, n in (("000000000004", 4), ("0", None), (None, None)):
            k = self.make((200, {"ord_no": "9", **({"cncl_qty": told} if told else {})})); self.assertEqual(k.cancel("005930", "139", "NXT"), n); self.assertEqual(self.body(), {"dmst_stex_tp": "NXT", "orig_ord_no": "0000139", "stk_cd": "005930", "cncl_qty": "0"}); self.assertEqual(self.net.calls[-1][1]["headers"]["api-id"], "kt10003")
    def test_the_token_is_kept_until_ten_minutes_before_its_end(self):
        end = dt.datetime.fromtimestamp(NOW + 3600, B.KST).strftime("%Y%m%d%H%M%S"); k = self.make((200, {"token": "a", "expires_dt": end}), (200, {"token": "b", "expires_dt": "?"}), token=False)
        self.assertEqual(k._token(), "a"); self.assertEqual(self.net.calls[0][0], "https://api.kiwoom.com/oauth2/token"); self.assertEqual((self.body(), self.net.calls[0][1]["timeout"]), ({"grant_type": "client_credentials", "appkey": "KEY", "secretkey": "SEC"}, 6))
        self.t = NOW + 2999; self.assertEqual(k._token(), "a"); self.t = NOW + 3001; self.assertEqual(k._token(), "b"); self.assertEqual(k.until, NOW + 3001 + 6 * 3600 - 600)
    def test_a_shared_token_is_asked_for_again_and_given_back_when_dead(self):
        asked, dead = [], []; k = self.make((200, {"return_code": 3, "return_msg": "[8005:Token]"}), (200, {"ord_no": "1"}), shared=(lambda *a, **q: asked.append((a[:2], q)) or "s%d" % len(asked), lambda t, why: dead.append((t, why))))
        k.sell("005930", 1, "x"); self.assertEqual((asked[0], dead), ((("KEY", "SEC"), {"reason": "LIVE_ORDERS"}), [("s1", "LIVE_8005")])); self.assertEqual(self.net.calls[-1][1]["headers"]["authorization"], "Bearer s2"); self.t += 19; k._token(); self.assertEqual(len(asked), 2); self.t += 2; k._token(); self.assertEqual(len(asked), 3)
    def test_no_token_means_nothing_was_sent(self):
        for a, say in (((200, {"return_code": 3, "return_msg": "앱키 오류"}), "앱키 오류"), ((200, {"token": "", "return_code": 0}), "키움 접속 실패"), ((200, {"token": "t", "return_code": 1, "return_msg": "점검"}), "점검"), ((200, ValueError()), "키움 접속 안 됨"), (OSError(), "키움 접속 안 됨: OSError")):
            k = self.make(a, token=False)
            with self.assertRaisesRegex(B.Refused, say): k.sell("005930", 1, "x")
            self.assertEqual(len(self.net.calls), 1)
    def test_what_was_sent_without_a_clear_answer_is_unclear(self):
        for a in (OSError(), (200, ValueError()), (200, []), (502, {}), (500, {"return_code": 1, "return_msg": "내부"}), (503, {"return_code": 0, "return_msg": "[2000]"})):
            k = self.make(a)
            with self.assertRaises(B.Unclear): k.sell("005930", 1, "x")
            self.assertEqual(len(self.net.calls), 2)
    def test_a_clear_no_is_a_refusal_with_its_words(self):
        for a, say in (((200, {"return_code": 20, "return_msg": "장종료"}), "장종료"), ((200, {"return_code": 20}), "HTTP 20"), ((400, {"return_msg": "잘못"}), "잘못"), ((404, {}), "HTTP 404"), ((500, {"return_code": 20, "return_msg": "[2000](주문 거부)"}), "2000"), ((500, {"return_code": 20, "return_msg": "RC CODE=2000 거부"}), "2000")):
            k = self.make(a)
            with self.assertRaisesRegex(B.Refused, say): k.sell("005930", 1, "x")
    def test_too_many_and_a_dead_token_are_sent_again_twice_at_most(self):
        for a, n in (((200, {"return_code": 5, "return_msg": "[1700:허용된 요청 개수를 초과]"}), 3), ((429, None), 3), ((200, {"return_code": 5, "return_msg": "[1687]"}), 3)):
            k = self.make(a, a, (200, {"ord_no": "1"})); self.assertEqual(k.sell("005930", 1, "x"), "1"); self.assertGreaterEqual(sum(self.slept), 1.2); k = self.make(a, a, a)
            with self.assertRaises(B.Refused): k.sell("005930", 1, "x")
            self.assertEqual(len(self.net.calls), n + 1)
        for a in ((401, None), (200, {"return_code": 3, "return_msg": "[8103]"})):
            k = self.make(a, self.T, a, self.T, (200, {"ord_no": "1"})); self.assertEqual(k.sell("005930", 1, "x"), "1")
    def test_the_same_question_keeps_its_distance(self):
        k = self.make(*[(200, {"oso": []})] * 2, *[(200, {"ord_no": "1"})] * 2); k.resting(); k.resting(); self.assertEqual(self.slept[-1], 1.15); k.sell("005930", 1, "x"); k.sell("005930", 1, "y"); self.assertEqual(self.slept[-2:], [0.0, 0.25])
    def test_lists_are_whole_or_nothing(self):
        row = lambda i: {"ord_no": "%07d" % i, "oso_qty": "1"}; page = lambda i, more: (200, {"oso": [row(i)]}, {"cont-yn": "y" if more else "N", "next-key": "K%d" % i})
        k = self.make(*[page(i, i < 30) for i in range(1, 31)]); self.assertEqual(len(k.resting()), 30); h = self.net.calls[2][1]["headers"]; self.assertEqual((h["cont-yn"], h["next-key"]), ("Y", "K1")); self.assertEqual(self.body(), {"all_stk_tp": "0", "trde_tp": "0", "stk_cd": "", "stex_tp": "0"})
        k = self.make(*[page(i, True) for i in range(1, 32)])
        with self.assertRaisesRegex(B.Unclear, "ka10075"): k.resting()
        self.assertEqual(self.make((200, {})).resting(), {}); k = self.make((200, {"oso": [{"ord_no": "0000150", "orig_ord_no": "0000139", "oso_qty": "3"}, {"ord_no": "0000151", "orig_ord_no": "0000139", "oso_qty": "2"}, {"ord_no": "0000160", "orig_ord_no": "0000000", "oso_qty": "7"}]})); self.assertEqual(k.resting(), {"150": 3, "151": 2, "139": 5, "160": 7})
    def test_what_the_exchange_says_about_a_stock(self):
        base = {"state": "증거금20%|담보대출", "auditInfo": "정상", "orderWarning": "0", "nxtEnable": "Y", "lastPrice": "00070000"}
        for more, want in (({}, ""), ({"orderWarning": "1"}, ""), ({"orderWarning": "2"}, "정리매매"), ({"orderWarning": "3"}, "단기과열"), ({"orderWarning": "4"}, "투자위험"), ({"orderWarning": " 5"}, "투자경고"), ({"orderWarning": None}, ""), ({"state": "거래정지"}, "거래정지"), ({"state": None, "auditInfo": "관리종목"}, "관리종목"), ({"auditInfo": None}, "")):
            k = self.make((200, {**base, **more})); self.assertEqual(k.info("005930"), {"warn": want, "nxt": True, "base": 70000.0}); self.assertEqual((self.body(), self.net.calls[-1][0][-18:]), ({"stk_cd": "005930"}, "/api/dostk/stkinfo"))
        for v in ("N", "", None): self.assertFalse(self.make((200, {**base, "nxtEnable": v})).info("005930")["nxt"])
        k = self.make((200, {"acctNo": "1234567811"})); self.assertEqual((k.who(), self.net.calls[-1][1]["headers"]["api-id"]), ("1234567811", "ka00001"))
    def test_the_diary(self):
        k = self.make((200, {"tdy_trde_diary": [{"stk_cd": "A005930", "buy_qty": "10", "buy_amt": "700000", "sell_qty": "4", "sell_amt": "280000", "cmsn_alm_tax": "644", "pl_amt": "-644"}]})); self.assertEqual(k.diary("20270105"), {"005930": (10, 700000, 4, 280000, 644, -644)}); self.assertEqual(self.body(), {"base_dt": "20270105", "ottks_tp": "2", "ch_crd_tp": "0"})
    def rows(self, *r): base = {"ord_no": "0000139", "cntr_no": "1", "cntr_qty": "2", "cntr_uv": "60000", "ord_qty": "3", "io_tp_nm": "현금매수", "cntr_tm": "1", "dmst_stex_tp": "KRX", "ord_uv": "60300", "cond_uv": "0"}; return (200, {"acnt_ord_cntr_prst_array": [{**base, **x} for x in r]})
    def test_filled_counts_each_fill_once_and_only_its_own(self):
        k = self.make(self.rows({}, {}, {"cntr_no": "2", "cntr_qty": "1", "cntr_uv": "60300"}, {"ord_no": "0000140"}, {"ord_no": "0000200", "orig_ord_no": "0000139", "dmst_stex_tp": "NXT"})); q, p, end = k.filled("005930", "139", "x", NOW - 86400); self.assertEqual((q, p, end), (5.0, (4 * 60000 + 60300) / 5, False))
        self.assertEqual(self.body(), {"ord_dt": dt.datetime.fromtimestamp(NOW - 86400, B.KST).strftime("%Y%m%d"), "stk_bond_tp": "1", "mrkt_tp": "0", "sell_tp": "0", "qry_tp": "0", "stk_cd": "005930", "fr_ord_no": "", "dmst_stex_tp": "%"}); self.assertEqual(self.make(self.rows()).filled("005930", "139", "x"), (0.0, 0.0, False)); self.assertEqual(self.body()["ord_dt"], dt.datetime.fromtimestamp(NOW, B.KST).strftime("%Y%m%d"))
    def test_a_lost_order_is_told_by_side_size_and_price(self):
        sale = {"io_tp_nm": "현금매도", "ord_uv": "57700", "cond_uv": "59500"}; f = lambda rows, *a, **k: self.make(self.rows(*rows)).find("005930", *a, **k)
        for rows, a, k, want in (([{}], ("BUY", 3, "x", []), {}, "139"), ([{}], ("SELL", 3, "x", []), {}, ""), ([{}], ("BUY", 4, "x", []), {}, ""), ([{}], ("BUY", 3, "x", ["139"]), {}, ""), ([{}, {"ord_no": "140"}], ("BUY", 3, "x", []), {}, None), ([{}, {"ord_no": "140"}], ("BUY", 3, "x", ["140"]), {}, "139"), ([{"ord_no": ""}], ("BUY", 3, "x", []), {}, ""),
                                 ([{}], ("BUY", 3, "x", []), {"price": 60300}, "139"), ([{}], ("BUY", 3, "x", []), {"price": 60400}, None), ([{}], ("BUY", 4, "x", []), {"price": 60300}, ""), ([{}], ("BUY", 3, "x", ["139"]), {"price": 60300}, ""), ([{}], ("SELL", 3, "x", []), {"price": 60300}, ""), ([sale, {**sale, "ord_no": "140", "ord_uv": "72100", "cond_uv": "0"}], ("SELL", 3, "x", []), {"price": 72100}, "140"),
                                 ([sale, {**sale, "ord_no": "140", "cond_uv": "59000"}], ("SELL", 3, "x", []), {"price": 57700, "cond": 59500}, "139"), ([sale, {**sale, "ord_no": "140"}], ("SELL", 3, "x", []), {"price": 57700, "cond": 59500}, None), ([{**sale, "ord_uv": "0"}], ("SELL", 3, "x", []), {"cond": 59500}, "139")): self.assertEqual(f(rows, *a, **k), want, (rows, a, k))
    def test_the_account(self):
        k = self.make((200, {"100stk_ord_alow_amt": "000000000900", "d2_entra": "000000001000"}), (200, {"acnt_evlt_remn_indv_tot": [{"stk_cd": "A005930", "rmnd_qty": "3", "trde_able_qty": "2", "cur_prc": "-60000", "pur_amt": "180000"}, {"stk_cd": "A005930", "rmnd_qty": "1", "trde_able_qty": "1", "cur_prc": "60000", "pur_amt": "60000"}, {"stk_cd": "A000660", "rmnd_qty": "0", "trde_able_qty": "0"}]}))
        self.assertEqual((k.account(), k.paid), ((900.0, {"005930": (4.0, 3.0, 60000.0)}), {"005930": 240000.0})); self.assertEqual([c[1]["json"] for c in self.net.calls[1:]], [{"qry_tp": "3"}, {"qry_tp": "1", "dmst_stex_tp": "KRX"}])
        for a, b, w in (("1000", "900", 900), ("1000", "-5", 0), ("-5", "1000", 0), ("1000", None, 0)): self.assertEqual(self.make((200, {"100stk_ord_alow_amt": a, "d2_entra": b}), (200, {})).account(), (w, {}))
    def test_ready(self): self.assertEqual([bool(B.Kiwoom(*k, session=1).ready()) for k in (("a", "b"), ("a", ""), ("", "b"))], [True, False, False])


class Upbit(Clocked):
    def make(self, *a): self.net = Net(*a); return B.Upbit("KEY", "SEC", self.net)
    def test_orders_and_their_signature(self):
        for call, want in ((lambda u: u.buy("KRW-XRP", D("12.5"), D("920"), "I"), {"side": "bid", "volume": "12.5", "price": "920", "ord_type": "limit", "time_in_force": "ioc"}), (lambda u: u.buy("KRW-XRP", D("12.5"), D("920"), "I", rest=True), {"side": "bid", "volume": "12.5", "price": "920", "ord_type": "limit"}),
                           (lambda u: u.sell("KRW-XRP", D("12.5"), "I", D("0")), {"side": "ask", "volume": "12.5", "ord_type": "market"}), (lambda u: u.sell("KRW-XRP", D("12.5"), "I", D("950"), rest=True), {"side": "ask", "volume": "12.5", "price": "950", "ord_type": "limit"})):
            u = self.make((201, {"uuid": "U"})); self.assertEqual(call(u), "U"); url, k = self.net.calls[0]; self.assertEqual((url, k["json"], k["timeout"]), ("POST https://api.upbit.com/v1/orders", {"market": "KRW-XRP", "identifier": "I", **want}, 5)); self.assertNotIn("params", k)
            how, tok = k["headers"]["Authorization"].split(" "); h, p, s = tok.split("."); un = lambda x: base64.urlsafe_b64decode(x + "=" * (-len(x) % 4)); d = json.loads(un(p)); self.assertEqual((how, json.loads(un(h)), un(s)), ("Bearer", {"alg": "HS256", "typ": "JWT"}, hmac.new(b"SEC", (h + "." + p).encode(), hashlib.sha256).digest()))
            self.assertEqual((d["access_key"], d["query_hash"], d["query_hash_alg"]), ("KEY", hashlib.sha512(urlencode(k["json"]).encode()).hexdigest(), "SHA512")); self.assertTrue(d["nonce"])
    def test_answers(self):
        u = self.make((200, {})); u.cancel("KRW-XRP", "U"); self.assertEqual((self.net.calls[0][0], self.net.calls[0][1]["params"]), ("DELETE https://api.upbit.com/v1/order", {"uuid": "U"}))
        for state, end in (("done", True), ("cancel", True), ("wait", False), ("watch", False)): self.assertEqual(self.make((200, {"state": state, "executed_volume": "2", "price": "9", "trades": [{"funds": "10"}, {"funds": "2"}]})).filled("M", "U", "I"), (2.0, 6.0, end))
        self.assertEqual(self.make((200, {"state": "done", "executed_volume": "2", "price": "9"})).filled("M", "U", "I"), (2.0, 9.0, True)); self.assertEqual(self.make((200, {"state": "wait", "executed_volume": "0", "price": "9", "trades": []})).filled("M", "U", "I"), (0.0, 9.0, False))
        u = self.make((200, {"uuid": "U"})); self.assertEqual((u.find("M", "BUY", 1, "I", []), self.net.calls[0][1]["params"]), ("U", {"identifier": "I"})); self.assertEqual(self.make((404, {"error": {"name": "order_not_found"}})).find("M", "BUY", 1, "I", []), ""); self.assertIsNone(self.make((401, {"error": {"name": "jwt"}})).find("M", "BUY", 1, "I", []))
        u = self.make((200, [{"currency": "KRW", "balance": "1000.5", "locked": "7"}, {"currency": "XRP", "balance": "3", "locked": "2"}])); self.assertEqual(u.account(), (1000.5, {"KRW-XRP": (5.0, 3.0, 0.0)})); self.assertEqual(self.make((200, [])).account(), (0.0, {})); self.assertEqual((str(u.amount("M", "0.123456789")), u.price("M", "920.9"), u.price("M", "920.1", True)), ("0.12345678", 920, 921))
        u = self.make((200, [{"market": "KRW-XRP", "trade_price": 920}, {"market": "KRW-ONDO", "trade_price": 180}])); self.assertEqual((u.prices(["KRW-XRP", "KRW-ONDO"]), self.net.calls[0][1]["params"]), ({"KRW-XRP": 920, "KRW-ONDO": 180}, {"markets": "KRW-XRP,KRW-ONDO"}))
    def test_refused_and_unclear(self):
        for a in (OSError(), (200, ValueError()), (500, {"error": {"name": "x"}}), (502, ValueError())):
            with self.assertRaises(B.Unclear): self.make(a).sell("M", D(1), "I")
        for a, say in (((400, {"error": {"name": "insufficient_funds_ask", "message": "잔고 부족"}}), "insufficient_funds_ask 잔고 부족"), ((429, {}), "429"), ((400, {"error": {"message": "안 됨"}}), "400 안 됨")):
            with self.assertRaisesRegex(B.Refused, say): self.make(a).sell("M", D(1), "I")


class Bybit(Clocked):
    TIME = (200, {"retCode": 0, "time": int(NOW * 1000) + 777, "result": {}})
    RULE = (200, {"retCode": 0, "result": {"list": [{"lotSizeFilter": {"qtyStep": "0.1", "minOrderQty": "0.5"}, "priceFilter": {"tickSize": "0.0001"}}]}})
    def ok(self, r=None, c=0): return (200, {"retCode": c, "retMsg": "m", "result": r or {}, "time": 1})
    def make(self, *a, ready=True):
        self.net = Net(*([self.TIME] if ready else []), *a); b = B.Bybit("KEY", "SEC", self.net); b.isolated = ready; b.lev = {"XRPUSDT": 1.0} if ready else {}; return b
    def last(self): return json.loads(self.net.calls[-1][1]["data"])
    def test_units(self):
        b = self.make(self.RULE, ready=False); self.assertEqual([str(b.amount("XRPUSDT", q)) for q in (12.37, 0.5, 0.49)], ["12.3", "0.5", "0"]); self.assertEqual((str(b.price("XRPUSDT", 0.69657)), str(b.price("XRPUSDT", 0.69657, True)), len(self.net.calls)), ("0.6965", "0.6966", 1)); self.assertIn("category", self.net.calls[0][1]["params"])
    def test_orders(self):
        stop = {"stopLoss": "1.1284", "slTriggerBy": "MarkPrice", "tpslMode": "Full", "slOrderType": "Market"}
        for call, want in ((lambda b: b.buy("XRPUSDT", D("12.3"), D("0.6966"), "I", short=True), {"side": "Sell", "orderType": "Limit", "price": "0.6966", "timeInForce": "IOC", "reduceOnly": False, **stop}), (lambda b: b.buy("XRPUSDT", D("12.3"), D("0.6966"), "I"), {"side": "Buy", "orderType": "Limit", "price": "0.6966", "timeInForce": "IOC", "reduceOnly": False}),
                           (lambda b: b.buy("XRPUSDT", D("12.3"), D("0.6803"), "I", rest=True), {"side": "Buy", "orderType": "Limit", "price": "0.6803", "timeInForce": "GTC", "reduceOnly": False}), (lambda b: b.sell("XRPUSDT", D("12.3"), "I", short=True), {"side": "Buy", "orderType": "Market", "reduceOnly": True}), (lambda b: b.sell("XRPUSDT", D("12.3"), "I"), {"side": "Sell", "orderType": "Market", "reduceOnly": True})):
            b = self.make(self.ok({"orderId": "O"})); b.rules["XRPUSDT"] = (D("0.1"), D("0.5"), D("0.0001")); b.rules.clear(); self.net.a.insert(0, self.RULE) if "stopLoss" in want else None
            self.assertEqual(call(b), "O"); self.assertEqual(self.last(), {"category": "linear", "symbol": "XRPUSDT", "qty": "12.3", "positionIdx": 0, "orderLinkId": "I", **want})
            url, k = self.net.calls[-1]; h = k["headers"]; self.assertEqual((url, h["X-BAPI-TIMESTAMP"], h["X-BAPI-API-KEY"], h["X-BAPI-RECV-WINDOW"], h["Content-Type"]), ("POST https://api.bybit.com/v5/order/create", str(int(NOW * 1000) + 777), "KEY", "5000", "application/json")); self.assertEqual(h["X-BAPI-SIGN"], hmac.new(b"SEC", (h["X-BAPI-TIMESTAMP"] + "KEY5000" + k["data"]).encode(), hashlib.sha256).hexdigest())
    def test_margin_and_leverage_come_first_and_once(self):
        b = self.make(self.TIME, self.ok({"marginMode": "ISOLATED_MARGIN"}), self.ok(), self.ok({"orderId": "O"}), self.ok({"orderId": "P"}), self.ok(), self.ok({"orderId": "Q"}), ready=False)
        b.buy("XRPUSDT", D(1), D("0.7"), "I", lev=2.0); self.assertEqual(json.loads(self.net.calls[2][1]["data"]), {"category": "linear", "symbol": "XRPUSDT", "buyLeverage": "2", "sellLeverage": "2"}); b.buy("XRPUSDT", D(1), D("0.7"), "J", lev=2.0); self.assertEqual(len(self.net.calls), 5); b.buy("XRPUSDT", D(1), D("0.7"), "K", lev=1.0); self.assertEqual(len(self.net.calls), 7)
        b = self.make(self.TIME, OSError(), ready=False)
        with self.assertRaises(B.Refused): b.buy("XRPUSDT", D(1), D("0.7"), "I")
        b = self.make(self.TIME, self.ok({"marginMode": "ISOLATED_MARGIN"}), self.ok(c=110043), self.ok({"orderId": "O"}), ready=False); self.assertEqual(b.buy("XRPUSDT", D(1), D("0.7"), "I"), "O")
    def test_refused_and_unclear(self):
        for a in (OSError(), (200, ValueError()), (200, {}), (502, ValueError()), (500, {"retCode": 1}), self.ok(c=10000), self.ok(c=10016)):
            with self.assertRaises(B.Unclear): self.make(a).sell("XRPUSDT", D(1), "I")
        for a in ((401, ValueError()), (403, {}), (429, {}), self.ok(c=110007), self.ok(c=110043)):
            with self.assertRaises(B.Refused): self.make(a).sell("XRPUSDT", D(1), "I")
        b = self.make(self.ok(c=10002), self.TIME, self.ok({"orderId": "O"}))
        with self.assertRaisesRegex(B.Refused, "10002 m"): b.sell("XRPUSDT", D(1), "I")
        self.assertEqual(b.sell("XRPUSDT", D(1), "I"), "O"); b = self.make(OSError(), ready=False)
        with self.assertRaises(B.Refused): b.sell("XRPUSDT", D(1), "I")
        for c in (110001, 110008, 110010): self.make(self.ok(c=c)).cancel("XRPUSDT", "O")
        self.assertEqual(self.last(), {"category": "linear", "symbol": "XRPUSDT", "orderId": "O"})
        with self.assertRaises(B.Refused): self.make(self.ok(c=110007)).cancel("XRPUSDT", "O")
    def test_answers(self):
        row = {"orderId": "O", "cumExecQty": "3", "avgPrice": "0.7"}
        for s, end in (("Filled", True), ("Cancelled", True), ("Rejected", True), ("Deactivated", True), ("PartiallyFilledCanceled", True), ("New", False), ("PartiallyFilled", False)): self.assertEqual(self.make(self.ok({"list": [{**row, "orderStatus": s}]})).filled("XRPUSDT", "O", "I"), (3.0, 0.7, end))
        q = parse_qs(urlsplit(self.net.calls[-1][0].split(" ")[1]).query); self.assertEqual(q, {"category": ["linear"], "symbol": ["XRPUSDT"], "orderLinkId": ["I"]}); b = self.make(self.ok({"list": []}), self.ok({"list": [row]})); self.assertEqual(b.find("XRPUSDT", "BUY", 1, "I", []), "O"); self.assertIn("/v5/order/history", self.net.calls[-1][0]); self.assertEqual(self.make(self.ok(), self.ok()).find("XRPUSDT", "BUY", 1, "I", []), "")
        with self.assertRaises(B.Unclear): self.make(self.ok(), self.ok()).filled("XRPUSDT", "O", "I")
        b = self.make(self.ok({"list": [{"orderId": "A", "closedPnl": "-3.5"}, {"orderId": "B", "closedPnl": "9"}, {"orderId": "C", "closedPnl": "1"}]})); self.assertEqual(b.closed("XRPUSDT", 100.5, {"B"}), -2.5); self.assertIn("startTime=100500", self.net.calls[-1][0])
        coin = {"coin": "USDT", "walletBalance": "100", "totalPositionIM": "20", "totalOrderIM": "5", "locked": "3", "bonus": "2"}; b = self.make(self.ok({"list": [{"coin": [{"coin": "BTC", "walletBalance": "9"}, coin]}]}), self.ok({"list": [{"symbol": "XRPUSDT", "size": "4", "markPrice": "0.7"}, {"symbol": "ETHUSDT", "size": "0", "markPrice": "1"}]})); self.assertEqual(b.account(), (70.0, {"XRPUSDT": (4.0, 4.0, 0.7)}))
        self.assertEqual(self.make(self.ok({"list": [{"coin": [{**coin, "walletBalance": "10"}]}]}), self.ok()).account(), (0.0, {})); self.assertEqual(self.make(self.ok(), self.ok()).account(), (0.0, {})); b = self.make(self.ok({"userID": 24617703})); self.assertEqual(b.who(), "24617703")
        self.assertEqual(self.make((200, {"result": {"list": [{"lastPrice": "0.71"}]}}), ready=False).prices(["XRPUSDT"]), {"XRPUSDT": 0.71})


if __name__ == "__main__":
    unittest.main()
