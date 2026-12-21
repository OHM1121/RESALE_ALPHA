"""0.3.33 news_runner_v0333: directive folder from 07:50, quotes only in session, fail-closed status, round-robin inquiries, queue -> fill -> exit through the bridge."""
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app" / "src" / "main" / "python"))
import news_execution_bridge as B  # noqa: E402
import news_runner_v0333 as R  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))


def at(h, m, s=0, day=18):
    return dt.datetime(2026, 12, day, h, m, s, tzinfo=KST)


class FakeKiwoom:
    def __init__(self, ask=70000, price=70000, open_=69500, base=69000, status=None):
        self.ask, self.price, self.open, self.base = ask, price, open_, base
        self.status = status if status is not None else {"code": "005930", "state": "증거금20%", "auditInfo": "정상", "orderWarning": "0", "marketName": "거래소"}
        self.calls = []
        self.clock = "100000"

    def post(self, api, path, body):
        self.calls.append(api)
        code = body["stk_cd"]
        if api == "ka10100":
            return dict(self.status, code=code)
        if api == "ka10004":
            return {"stk_cd": code, "return_code": 0, "bid_req_base_tm": self.clock, "sel_fpr_bid": str(self.ask), "buy_fpr_bid": str(self.ask - 100), "sel_fpr_req": "500", "buy_fpr_req": "500"}
        return {"stk_cd": code, "cur_prc": "+%d" % self.price, "open_pric": "+%d" % self.open, "pred_close_pric": str(self.base), "trde_prica": "123456"}


class Runner:
    def __init__(self):
        self._v066_quote_lock = threading.Lock()
        self._v066_quote_by_venue = {}


def directive_file(folder, date="20261218", seq=21, limit=70000):
    body = {"date": date[:4] + "-" + date[4:6] + "-" + date[6:], "tier": "DAILY", "decision": "TRADE",
            "orders": [{"code": "005930", "name": "삼성전자", "side": "BUY", "limit_price": limit, "qty": 10, "stop_loss_pct": 2.0, "prev_close": 69000}]}
    p = Path(folder) / f"{date}_{seq:03d}_FROM-GEM_TO-AG_PENDING_데일리_뉴스매매_지시서.json"
    p.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    return p


class NewsRunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "root"
        self.folder = Path(self.tmp.name) / "CH_GEM_AG"
        self.folder.mkdir(parents=True)
        os.environ["ARTITRADE_NEWS_DIRECTIVE_DIR"] = str(self.folder)
        os.environ["ARTITRADE_SECRETS_DIR"] = str(Path(self.tmp.name) / "secrets")      # 0.3.38: no Drive login in tests
        R._STATE.update(last_folder=-1e9, last_scan=0.0, scan_day="", scans=0, accepted=0, queued=0, inquiries=0, errors=0, last_error="", folder_status="", codes=0, bridge_error="",
                        drive_status="", got_day="")
        self.br = B.NewsBridge(self.root)
        self.kw = FakeKiwoom()

    def tearDown(self):
        os.environ.pop("ARTITRADE_NEWS_DIRECTIVE_DIR", None)
        os.environ.pop("ARTITRADE_SECRETS_DIR", None)
        self.br.close()
        self.tmp.cleanup()

    def feeder(self, now):
        return R.Feeder(self.kw.post, None, clock=lambda: now)

    def test_scan_window_starts_0750_on_weekdays(self):
        self.assertFalse(R.scan_due(at(7, 29, 59), 0.0, "", 100.0))                  # 0.3.38: window 07:30 .. 08:10
        self.assertTrue(R.scan_due(at(7, 30), 0.0, "", 100.0))
        self.assertFalse(R.scan_due(at(7, 35), 100.0, "2026-12-18", 200.0))          # read already today, not yet 10 minutes later
        self.assertTrue(R.scan_due(at(8, 1), 100.0, "2026-12-18", 100.0 + R.RESCAN_SECONDS))
        self.assertTrue(R.scan_due(at(8, 10, 30), 100.0, "2026-12-18", 100.0 + R.RESCAN_SECONDS))
        self.assertFalse(R.scan_due(at(8, 11), 0.0, "", 100.0))
        self.assertFalse(R.scan_due(at(15, 20), 0.0, "", 100.0))
        self.assertFalse(R.scan_due(dt.datetime(2026, 12, 19, 8, 0, tzinfo=KST), 0.0, "", 100.0))   # Saturday

    def test_one_directive_a_day_stops_the_checks(self):
        f = self.feeder(at(7, 50))
        R.run_once(self.br, Runner(), f, at(7, 30), 1000.0)                           # nothing yet: keeps checking
        self.assertEqual((R.stats()["scans"], R.stats()["got_day"]), (1, ""))
        directive_file(self.folder)                                                   # GEM is late
        R.run_once(self.br, Runner(), f, at(8, 0), 1000.0 + R.RESCAN_SECONDS)
        self.assertEqual((R.stats()["scans"], R.stats()["queued"], R.stats()["got_day"]), (2, 1, "2026-12-18"))
        R.run_once(self.br, Runner(), f, at(8, 10), 1000.0 + 2 * R.RESCAN_SECONDS)     # read today: no more checks today
        R.run_once(self.br, Runner(), f, at(14, 0), 1000.0 + 40 * R.RESCAN_SECONDS)
        self.assertEqual(R.stats()["scans"], 2)

    def test_directive_is_queued_once_and_no_quote_before_0900(self):
        directive_file(self.folder)
        f = self.feeder(at(7, 50))
        R.run_once(self.br, Runner(), f, at(7, 50), 1000.0)
        self.assertEqual(R.stats()["queued"], 1)
        self.assertEqual(len(self.br.queue), 1)
        self.assertEqual(self.kw.calls, [])                                           # 07:50 is outside the quote session
        R._STATE["last_scan"] = 0.0
        R.run_once(self.br, Runner(), f, at(8, 30), 1000.0 + R.RESCAN_SECONDS)       # read again: the ledger makes it a duplicate
        self.assertEqual(len(self.br.queue), 1)
        self.assertEqual(R.stats()["queued"], 1)

    def test_missing_folder_is_a_status_not_an_error(self):
        os.environ["ARTITRADE_NEWS_DIRECTIVE_DIR"] = str(self.folder / "nope")
        R.run_once(self.br, Runner(), self.feeder(at(7, 50)), at(7, 50), 1.0)
        self.assertEqual(R.stats()["folder_status"], "FOLDER_NOT_FOUND")
        self.assertEqual(R.stats()["errors"], 0)

    def test_session_fills_at_ask_after_status_book_and_info(self):
        directive_file(self.folder)
        R.run_once(self.br, Runner(), self.feeder(at(7, 50)), at(7, 50), 1.0)
        now = at(10, 0)
        f = self.feeder(now)
        for i in range(4):                                                            # status, book, info, book
            R.run_once(self.br, Runner(), f, now, 2.0 + i)
        self.assertEqual(self.kw.calls[:3], ["ka10100", "ka10004", "ka10007"])
        self.assertEqual(len(self.br.positions), 1, self.br.queue)
        pos = next(iter(self.br.positions.values()))
        self.assertEqual(pos["entry_price"], 70000)

    def test_unknown_status_blocks_the_entry(self):
        self.kw.status = {"code": "005930"}                                           # no state / audit / warning fields
        directive_file(self.folder)
        R.run_once(self.br, Runner(), self.feeder(at(7, 50)), at(7, 50), 1.0)
        now = at(10, 0)
        f = self.feeder(now)
        for i in range(4):
            R.run_once(self.br, Runner(), f, now, 2.0 + i)
        self.assertEqual(len(self.br.positions), 0)
        self.assertEqual(len(self.br.queue), 1)

    def test_parse_status_flags(self):
        st = R.parse_status({"code": "005930", "state": "거래정지|관리종목", "orderWarning": "5", "marketName": "거래소"}, "005930")
        self.assertTrue(st["halted"]); self.assertTrue(st["administrative"]); self.assertEqual(st["warning"], "투자경고")
        self.assertIsNone(R.parse_status({"code": "000660", "state": "x"}, "005930"))

    def test_parse_info_uses_absolute_prices(self):
        self.assertEqual(R.parse_info({"stk_cd": "005930", "cur_prc": "-69500", "open_pric": "+70000", "pred_close_pric": "70100", "trde_prica": "50,000"}, "005930"),
                         {"price": 69500, "open": 70000, "prev_close": 70100, "trading_value": 50_000_000_000})       # trde_prica is in 백만원
        self.assertIsNone(R.parse_info({"stk_cd": "005930", "cur_prc": "69500"}, "005930")["trading_value"])                # missing = unknown, never 0
        self.assertIsNone(R.parse_info({"stk_cd": "005930", "cur_prc": "0"}, "005930"))

    def test_rescan_request_reads_once_outside_the_window(self):
        directive_file(self.folder)
        flag = Path(self.br.path).parent / R.RESCAN_REQUEST
        flag.parent.mkdir(parents=True, exist_ok=True)
        R.run_once(self.br, Runner(), self.feeder(at(16, 0)), at(16, 0), 1.0)
        self.assertEqual(R.stats()["queued"], 0)
        flag.write_text("", encoding="utf-8")
        R.run_once(self.br, Runner(), self.feeder(at(16, 0)), at(16, 0), 2.0)
        self.assertEqual(R.stats()["queued"], 1)
        self.assertFalse(flag.exists())
        R.run_once(self.br, Runner(), self.feeder(at(16, 1)), at(16, 1), 4000.0)
        self.assertEqual(R.stats()["scans"], 1)

    def test_a_directive_uploaded_during_the_day_is_read_on_the_next_hour(self):
        R.run_once(self.br, Runner(), self.feeder(at(13, 0)), at(13, 0), 100.0)
        directive_file(self.folder)
        R.run_once(self.br, Runner(), self.feeder(at(13, 59)), at(13, 59), 3600.0)
        self.assertEqual(R.stats()["queued"], 0)
        R.run_once(self.br, Runner(), self.feeder(at(14, 0)), at(14, 0), 3701.0)
        self.assertEqual(R.stats()["queued"], 1)
        self.assertEqual(B.ledger_record(self.root)["news"]["last_read"]["new"], 1)

    def test_a_new_day_drops_yesterdays_traded_value(self):
        f = self.feeder(at(10, 0))
        f.roll(at(10, 0))
        f.quotes["005930"] = {"trading_value": 10**12}
        f.roll(at(15, 0))
        self.assertIn("005930", f.quotes)
        f.roll(at(9, 0, day=21))
        self.assertEqual(f.quotes, {})

    def test_fresh_live_trade_is_used_without_an_inquiry(self):
        import time
        runner = Runner()
        now_ms = time.time() * 1000
        runner._v066_quote_by_venue[("005930", "KRX")] = {"price": 71000, "exchange_ms": now_ms, "received_ms": now_ms}
        self.assertEqual(R.live_trade(runner, "005930")["price"], 71000)
        runner._v066_quote_by_venue[("005930", "KRX")] = {"price": 71000, "exchange_ms": now_ms - 60000, "received_ms": now_ms - 60000}
        self.assertIsNone(R.live_trade(runner, "005930"))


if __name__ == "__main__":
    unittest.main()
