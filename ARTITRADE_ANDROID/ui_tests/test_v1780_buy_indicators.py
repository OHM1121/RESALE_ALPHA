"""1.7.8: indicator numbers of the buy / sell bar of coin MA / MarketTrend trades."""
import json, os, pathlib, sqlite3, tempfile, unittest, datetime as dt

import buy_indicators_v178 as BI

UTC = dt.timezone.utc


def _bars(n, start=1_700_000_000 - 1_700_000_000 % 1800, step=1800, base=100.0):
    out = []
    for i in range(n):
        c = base - 0.1 * i if i < n - 1 else base - 0.1 * i - 3.0           # a steady fall, a sharp last bar
        out.append((start + i * step, c + 0.2, c + 0.3, c - 0.3, c, 10.0 + i))
    return out


class Compute(unittest.TestCase):
    def test_rsi_and_averages_of_the_closed_bars_up_to_the_signal_bar(self):
        d = BI.compute(_bars(130))
        self.assertEqual(d["bars"], 130)
        self.assertLess(d["rsi14"], 30)                                        # a long fall: oversold
        for n in (5, 10, 20, 60, 120):
            self.assertIn("ma%d" % n, d)
        self.assertLess(d["ma5"], d["ma120"])                                  # falling prices: the short average is below the long one
        self.assertLess(d["bb_lower_20_1.5"], d["ma20"])
        self.assertIn("RSI(14)", BI.text(d))
        self.assertIn("MA120", BI.text(d))

    def test_a_number_that_cannot_be_computed_is_not_written(self):
        d = BI.compute(_bars(30))
        self.assertIn("ma20", d)
        self.assertNotIn("ma60", d)
        self.assertNotIn("ma120", d)
        self.assertEqual(BI.compute([]), {})

    def test_rsi_extremes(self):
        self.assertEqual(BI.rsi([float(i) for i in range(20)]), 100.0)
        self.assertLess(BI.rsi([float(20 - i) for i in range(20)]), 1.0)


class Step(unittest.TestCase):
    def _root(self, root):
        os.makedirs(root + "/coin/ma_epoch_v067", exist_ok=True)
        c = sqlite3.connect(root + "/coin/ma_epoch_v067/upbit_paper.sqlite3")
        c.execute("CREATE TABLE positions(id INTEGER PRIMARY KEY, ref_at TEXT)")
        c.execute("CREATE TABLE executions(id INTEGER PRIMARY KEY, position_id INT, tf TEXT, market TEXT, at TEXT, side TEXT)")
        ref = dt.datetime.fromtimestamp(_bars(130)[-1][0], UTC).isoformat()
        c.execute("INSERT INTO positions VALUES(1,?)", (ref,))
        c.execute("INSERT INTO executions VALUES(7,1,'30m','KRW-CKB',?,'BUY')", (ref,))
        c.execute("INSERT INTO executions VALUES(8,1,'5m','USDT-BTC',?,'BUY')", (ref,))        # not an Upbit KRW market: skipped for good
        c.commit(); c.close()

    def _get(self, url):
        rows = []
        for b in reversed(_bars(130)):
            iso = dt.datetime.fromtimestamp(b[0], UTC).strftime("%Y-%m-%dT%H:%M:%S")
            rows.append({"candle_date_time_utc": iso, "opening_price": b[1], "high_price": b[2], "low_price": b[3], "trade_price": b[4], "candle_acc_trade_volume": b[5]})
        return rows

    def test_a_new_buy_gets_its_numbers_and_the_lookup_reads_them(self):
        with tempfile.TemporaryDirectory() as root:
            self._root(root)
            self.assertEqual(BI.step(root, get=self._get), 2)
            line = BI.basis_text(root, "ma", 7)
            self.assertIn("지표 수치", line); self.assertIn("RSI(14)", line)
            self.assertEqual(BI.basis_text(root, "ma", 8), "")                  # unsupported market: no numbers, never invented
            self.assertEqual(BI.step(root, get=self._get), 0)                   # both are finished: nothing to do again

    def test_a_failed_fetch_is_retried_but_only_three_times(self):
        with tempfile.TemporaryDirectory() as root:
            self._root(root)
            def bad(url):
                raise OSError("down")
            for _ in range(4):
                BI.step(root, get=bad)
            with sqlite3.connect(root + "/coin/indicators/buy_indicators.sqlite3") as c:
                tries = c.execute("SELECT tries FROM ind WHERE exec_id=7").fetchone()[0]
            self.assertEqual(tries, BI.MAX_TRIES)

    def test_the_evidence_lookup_appends_the_numbers_to_the_basis(self):
        import trade_history_evidence_v057 as TE
        with tempfile.TemporaryDirectory() as root:
            self._root(root)
            BI.step(root, get=self._get)
            req = json.dumps([{"key": "k", "market": "coin", "strategy": "ma", "frame": "30m", "symbol": "KRW-CKB", "position_id": "1", "side": "BUY", "execution_id": "7", "at": "2026-12-10T00:00:00+00:00"}])
            out = json.loads(TE.lookup_batch(root, req))
            self.assertIn("지표 수치", out["k"].get("verified_trade_basis", ""))

    def test_it_is_started_with_the_runtime_and_never_writes_a_ledger(self):
        src = (pathlib.Path(__file__).resolve().parent.parent / "app/src/main/python/android_runtime_v078.py").read_text("utf8")
        self.assertIn("_bi.start(root)", src)
        code = (pathlib.Path(__file__).resolve().parent.parent / "app/src/main/python/buy_indicators_v178.py").read_text("utf8")
        self.assertNotIn("UPDATE executions", code); self.assertNotIn("INSERT INTO executions", code)


if __name__ == "__main__":
    unittest.main()
