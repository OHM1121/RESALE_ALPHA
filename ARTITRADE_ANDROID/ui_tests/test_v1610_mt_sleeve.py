"""1.6.1: 마켓패닉 sleeve 3 - the coin MarketTrend entry admitted only by mt_sleeve_gate_v161; exits of a flagged position."""
import datetime as dt
import sys
import unittest
from pathlib import Path

PY = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
sys.path.insert(0, str(PY))
import mt_sleeve_gate_v161 as G  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 12, 10, 20, tzinfo=UTC)


def hours(n=75, drop=0.0, start_price=100.0):
    """n hourly candles newest first, completed hours before NOW: a high of start_price early, the close falling by `drop` to the latest hour."""
    out = []
    cut = NOW.replace(minute=0, second=0, microsecond=0)
    for i in range(n):
        start = cut - dt.timedelta(hours=i + 1)
        close = start_price * (1.0 - drop * (1.0 - i / (n - 1.0)))
        out.append({"candle_date_time_utc": start.strftime("%Y-%m-%dT%H:%M:%S"), "high_price": start_price if i == n - 4 else close * 1.001, "trade_price": close})
    return out


class Gate(unittest.TestCase):
    def test_every_condition_and_the_reason(self):
        ok = G.evaluate("30m", 100.0, 94.0, -0.03, -0.15)
        self.assertTrue(ok["ok"], ok)
        self.assertAlmostEqual(ok["lbdist"], 0.06)
        self.assertEqual(G.evaluate("30m", 100.0, 94.0, -0.01, -0.15)["reason"], "BTC_24H")
        self.assertEqual(G.evaluate("30m", 100.0, 97.0, -0.03, -0.15)["reason"], "STOP_DISTANCE")      # the stop only 3 % away: a shallow pull-back
        self.assertEqual(G.evaluate("60m", 100.0, 94.0, -0.03, -0.10)["reason"], "DROP_72H")
        self.assertEqual(G.evaluate("day", 100.0, 94.0, -0.03, -0.15)["reason"], "FRAME")
        self.assertEqual(G.evaluate("5m", 100.0, 94.0, -0.03, -0.15)["reason"], "FRAME")
        # fail closed on every missing number
        self.assertEqual(G.evaluate("30m", 100.0, 94.0, None, -0.15)["reason"], "DATA_BTC")
        self.assertEqual(G.evaluate("30m", 100.0, None, -0.03, -0.15)["reason"], "DATA_LOOKBACK")
        self.assertEqual(G.evaluate("30m", 100.0, 94.0, -0.03, None)["reason"], "DATA_HOURLY")
        # research: a stop above the entry counts as 15 % away
        self.assertTrue(G.evaluate("30m", 100.0, 101.0, -0.03, -0.15)["ok"])
        # boundaries
        self.assertTrue(G.evaluate("30m", 100.0, 95.6, -0.02759, -0.137)["ok"])
        self.assertFalse(G.evaluate("30m", 100.0, 95.8, -0.02759, -0.137)["ok"])

    def test_72_hour_drop_from_hourly_candles(self):
        h = G.parse_hours(hours(drop=0.20), NOW)
        self.assertEqual(len(h), 75)
        dd = G.drop_from_high(h)
        self.assertIsNotNone(dd)
        self.assertLess(dd, -0.10)
        self.assertIsNone(G.drop_from_high(G.parse_hours(hours(n=60), NOW)))                                # fewer than 72 hours: no number
        gap = hours()
        del gap[10]
        self.assertIsNone(G.drop_from_high(G.parse_hours(gap, NOW)))                                         # a missing hour: no number
        forming = hours() + [{"candle_date_time_utc": NOW.replace(minute=0).strftime("%Y-%m-%dT%H:%M:%S"), "high_price": 1e9, "trade_price": 1.0}]
        self.assertEqual(len(G.parse_hours(forming, NOW)), 75)                                              # the hour that is still forming is left out

    def test_flag_is_consumed_once(self):
        G.mark_next_buy("coin", "30m", "KRW-AAA")
        self.assertTrue(G.take_flag("coin", "30m", "KRW-AAA"))
        self.assertFalse(G.take_flag("coin", "30m", "KRW-AAA"))
        self.assertFalse(G.take_flag("coin", "60m", "KRW-AAA"))

    def test_a_live_evaluation_never_raises(self):
        r = G.evaluate_live("coin", "KRW-AAA", "30m", 100.0, "not rows", NOW)
        self.assertFalse(r["ok"])


class Wiring(unittest.TestCase):
    def test_entry_exit_and_buy_are_wired(self):
        s = (PY / "market_trend_1118_runtime.py").read_text("utf8")
        self.assertIn("G161.evaluate_live(market,code,frame,float(fresh[\"ask\"])", s)
        self.assertIn('"MT_V161_"+str(gate["reason"])', s)
        self.assertIn("G161.mark_next_buy(market,frame,code,cost)", s)
        self.assertIn("PA164.room_for_trend(self.rt.root,code)", s)
        self.assertIn('"MT_V164_"+str(cost)', s)
        self.assertIn('return "MT_TP1",(1. if getattr(self,"mt_v161",False) else fraction)', s)
        self.assertIn("p.mt_v161=True", s)
        self.assertIn("p.deadline=p.entry_at+dt.timedelta(hours=48)", s)
        self.assertIn("first,second=initial,Decimal('0')", s)
        # the flag of a refused / failed buy is cleared
        self.assertGreaterEqual(s.count('PENDING.pop((market,frame,code),None)'), 3)

    def test_the_gate_is_a_coin_only_decision(self):
        s = (PY / "market_trend_1118_runtime.py").read_text("utf8")
        i = s.index("gate=None")
        self.assertIn('if market=="coin":', s[i:i + 120])


if __name__ == "__main__":
    unittest.main()
