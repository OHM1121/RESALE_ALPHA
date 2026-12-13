"""1.8.1: the audit that counts MA signal bars the engine did not judge."""
import datetime as dt, json, sqlite3, tempfile, unittest

import ma_signal_audit_v180 as AU

UTC = dt.timezone.utc


class FakePolicy:
    @staticmethod
    def prewatch_upward_alignment(prior, price, ma120_down=True):
        return {"kind": "REVERSAL_UP"} if price == 999.0 else {"kind": None}


def _candles(n, unit_min, last_start):
    rows = []
    for k in range(n):
        s = last_start - dt.timedelta(minutes=unit_min * (n - 1 - k))
        c = 999.0 if k == n - 3 else 100.0 + k * 0.001           # the signal bar is the third from the end
        rows.append({"candle_date_time_utc": s.strftime("%Y-%m-%dT%H:%M:%S"), "trade_price": c})
    return rows[::-1]                                              # Upbit answers newest first


class Audit(unittest.TestCase):
    def _get(self, now):
        def get(url):
            if "candles/minutes/30" in url:
                return _candles(200, 30, dt.datetime.fromtimestamp(now - 30 * 60 * 1, UTC).replace(second=0, microsecond=0))
            return []
        return get

    def test_a_signal_bar_without_a_real_decision_is_counted_as_not_judged(self):
        now = 1797000000.0
        with tempfile.TemporaryDirectory() as root:
            c = sqlite3.connect(root + "/execution_decisions_v074.sqlite3")
            c.execute("CREATE TABLE decisions(event_key TEXT, at REAL, market TEXT, strategy TEXT, frame TEXT, symbol TEXT, mode TEXT, rsi20_live REAL, reason TEXT, payload TEXT)")
            c.commit(); c.close()
            a = AU.audit(root, now=now, get=self._get(now), policy=FakePolicy, universe=["KRW-AAA"])
            self.assertEqual((a["signals"], a["evaluated"], a["not_evaluated"]), (1, 0, 1))
            self.assertEqual(a["missed"][0]["symbol"], "KRW-AAA")
            end = a["missed"][0]["bar_end"]
            c = sqlite3.connect(root + "/execution_decisions_v074.sqlite3")
            c.execute("INSERT INTO decisions VALUES('x',?,?,?,?,?,?,?,?,?)", (end - 3.0, "coin", "ma", "30m", "KRW-AAA", "NOT_ORDERED", None, "MA_10_TO_2_SECOND_DECISION_OUTCOME_NOT_RECORDED", "{}"))
            c.commit(); c.close()
            self.assertEqual(AU.audit(root, now=now, get=self._get(now), policy=FakePolicy, universe=["KRW-AAA"])["not_evaluated"], 1)        # the watchdog placeholder is not a judgement
            c = sqlite3.connect(root + "/execution_decisions_v074.sqlite3")
            c.execute("INSERT INTO decisions VALUES('y',?,?,?,?,?,?,?,?,?)", (end - 4.0, "coin", "ma", "30m", "KRW-AAA", "NOT_ORDERED", None, "MA_V158_GATE_COIN_RANGE", "{}"))
            c.commit(); c.close()
            b = AU.audit(root, now=now, get=self._get(now), policy=FakePolicy, universe=["KRW-AAA"])
            self.assertEqual((b["evaluated"], b["not_evaluated"]), (1, 0))                          # a gate decision is a judgement
            self.assertIn("판정 못 한 건 0건", AU.text(b))

    def test_it_runs_with_the_runtime_and_the_screen_line_carries_the_numbers(self):
        import pathlib
        src = (pathlib.Path(__file__).resolve().parent.parent / "app/src/main/python/android_runtime_v078.py").read_text("utf8")
        self.assertIn("_mau.start(root)", src)
        import ma_wait_status_v180 as W
        with tempfile.TemporaryDirectory() as root:
            AU._write(root, {"at": 1, "lookback_h": 3, "signals": 4, "evaluated": 1, "not_evaluated": 3, "missed": []})
            class G:
                @staticmethod
                def btc_context(now):
                    return (-0.25, 0.01, "")
            self.assertIn("규칙상 MA 신호 봉 최근 3시간 4건 · 앱이 판정한 건 1건 · 판정 못 한 건 3건", W.summary(root, now=2000.0, gate=G)["text"])


if __name__ == "__main__":
    unittest.main()
