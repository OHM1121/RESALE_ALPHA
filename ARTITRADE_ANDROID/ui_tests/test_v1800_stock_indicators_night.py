"""1.8.0: stock buy / sell bar numbers written in the quiet hours only."""
import datetime as dt, json, os, sqlite3, tempfile, unittest

import stock_indicators_night_v180 as SN

KST = dt.timezone(dt.timedelta(hours=9))


def _daily_packet(n=130, last_day=dt.date(2026, 12, 11)):
    rows = []
    d = last_day
    for i in range(n):
        c = 10000 - 20 * (n - 1 - i)                         # a rising series up to the last day
        rows.append({"dt": d.strftime("%Y%m%d"), "open_pric": str(c), "high_pric": str(c + 50), "low_pric": str(c - 50), "cur_prc": str(c), "trde_qty": "1000"})
        d -= dt.timedelta(days=1)
    return {"stk_dt_pole_chart_qry": rows}


class Api:
    def __init__(self):
        self.calls = []

    def post(self, tr, path, body):
        self.calls.append((tr, body))
        return _daily_packet()


def _root(root, with_position_tf="day"):
    os.makedirs(root + "/stock/MA_EPOCH_V067/STOCK_MA_ENGINE_V1", exist_ok=True)
    c = sqlite3.connect(root + "/stock/MA_EPOCH_V067/STOCK_MA_ENGINE_V1/ma_paper.sqlite3")
    c.execute("CREATE TABLE positions(id INTEGER PRIMARY KEY, tf TEXT, ref_at TEXT)")
    c.execute("CREATE TABLE executions(id INTEGER PRIMARY KEY, position_id INT, tf TEXT, code TEXT, at TEXT, side TEXT)")
    sig = dt.datetime(2026, 12, 10, tzinfo=KST).isoformat()
    c.execute("INSERT INTO positions VALUES(1,'day',?)", (sig,))
    c.execute("INSERT INTO executions VALUES(5,1,'day','005930','2026-12-11T10:00:00+09:00','BUY')")
    c.commit(); c.close()


class Night(unittest.TestCase):
    def test_nothing_runs_inside_the_trading_window(self):
        with tempfile.TemporaryDirectory() as root:
            _root(root); api = Api()
            n, rep = SN.step(root, api, now=dt.datetime(2026, 12, 11, 10, 0, tzinfo=KST), sleep=lambda s: None)       # a Friday, 10:00
            self.assertEqual((n, api.calls), (0, []))
            self.assertIn("IN_TRADING_WINDOW", rep)

    def test_after_the_close_and_on_a_weekend_the_numbers_are_written_and_read(self):
        for now in (dt.datetime(2026, 12, 11, 21, 0, tzinfo=KST), dt.datetime(2026, 12, 13, 11, 0, tzinfo=KST)):       # Friday night, Sunday
            with tempfile.TemporaryDirectory() as root:
                _root(root); api = Api()
                n, rep = SN.step(root, api, now=now, sleep=lambda s: None)
                self.assertEqual(n, 1, rep)
                self.assertEqual(api.calls[0][0], "ka10081")
                line = SN.basis_text(root, "ma", 5)
                self.assertIn("지표 수치", line); self.assertIn("RSI(14)", line); self.assertIn("MA120", line)
                self.assertEqual(SN.step(root, api, now=now, sleep=lambda s: None)[0], 0)                  # finished rows are not asked again

    def test_a_ledger_whose_columns_cannot_be_found_is_reported_not_guessed(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(root + "/stock/MA_EPOCH_V067/STOCK_MA_ENGINE_V1")
            c = sqlite3.connect(root + "/stock/MA_EPOCH_V067/STOCK_MA_ENGINE_V1/ma_paper.sqlite3")
            c.execute("CREATE TABLE executions(id INTEGER PRIMARY KEY, foo TEXT)"); c.commit(); c.close()
            n, rep = SN.step(root, Api(), now=dt.datetime(2026, 12, 13, 11, 0, tzinfo=KST), sleep=lambda s: None)
            self.assertEqual(n, 0)
            self.assertTrue(any("columns not found" in r for r in rep), rep)

    def test_the_evidence_lookup_appends_the_stock_numbers(self):
        import trade_history_evidence_v057 as TE
        with tempfile.TemporaryDirectory() as root:
            _root(root)
            SN.step(root, Api(), now=dt.datetime(2026, 12, 13, 11, 0, tzinfo=KST), sleep=lambda s: None)
            req = json.dumps([{"key": "k", "market": "stock", "strategy": "ma", "frame": "day", "symbol": "005930", "position_id": "1", "side": "BUY", "execution_id": "5", "at": "2026-12-11T10:00:00+09:00"}])
            self.assertIn("지표 수치", json.loads(TE.lookup_batch(root, req))["k"].get("verified_trade_basis", ""))


if __name__ == "__main__":
    unittest.main()
