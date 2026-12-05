#!/usr/bin/env python3
"""1.2.9 (#255, owner 2026-12-05 "코인 MA 5분은 가장 많이 거래했는데 MA 숏은 한 건도 체결·대기가 없다"): the virtual MA short used coin_ma_engine.ma_reference_decision, which the app replaces by
the 'completed bear reversal' rule (ma_v067_coin_runtime._historical_bear) -> 0 MA signals in 17 hours of the 12-05 export. The real coin MA entry is REVERSAL_UP (ma_v067_policy.prewatch_upward_alignment, MA120 slope
not checked for coins) and buys at once. The shadow now judges that rule on the closed candles and fills the next minute's open."""
import datetime as dt
import random
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

import ma_v067_policy as P
import short_shadow_v108 as S
import test_v1080_short_shadow as T

UTC = dt.timezone.utc


def series(n_last=134, seed=0):
    random.seed(seed)
    closes = [100.0]
    for i in range(140):
        closes.append(closes[-1] * (1 + random.gauss(-0.002 if i < 110 else 0.004, 0.004)))
    return [Decimal(str(round(c, 4))) for c in closes][:n_last]


def bars_from(closes, step_s, last_start):
    out = []
    n = len(closes)
    for i, c in enumerate(closes):
        start = last_start - dt.timedelta(seconds=step_s * (n - 1 - i))
        o = closes[i - 1] if i else c
        out.append({"start": start, "open": o, "high": max(o, c) * Decimal("1.001"), "low": min(o, c) * Decimal("0.999"), "close": c, "volume": Decimal("10")})
    return out


class Rule(unittest.TestCase):
    def test_the_fixture_is_the_real_entry_rule_at_the_last_bar_and_not_before(self):
        d = series()
        self.assertEqual(P.prewatch_upward_alignment(d[:-1], d[-1], ma120_down=False)["kind"], "REVERSAL_UP")
        self.assertIsNone(P.prewatch_upward_alignment(d[:-2], d[-2], ma120_down=False).get("kind"))

    def test_candidate_from_the_real_rule(self):
        d = series()
        history = bars_from(d, 300, dt.datetime(2026, 12, 4, 12, 0, tzinfo=UTC))
        cand = S.Shadow._ma_reversal_up(history, "TESTUSDT", "5m")
        self.assertEqual(cand["features"]["ma_v067_kind"], "REVERSAL_UP")
        self.assertTrue(cand["features"]["immediate"])
        self.assertEqual(cand["limit"], d[-1])
        self.assertEqual(cand["ref_at"], history[-1]["start"].isoformat())

    def test_no_candidate_when_the_alignment_already_existed_or_history_is_short(self):
        d = series()
        history = bars_from(d, 300, dt.datetime(2026, 12, 4, 12, 0, tzinfo=UTC))
        self.assertIsNone(S.Shadow._ma_reversal_up(history[:-1], "TESTUSDT", "5m"))        # one bar earlier: not formed yet
        self.assertIsNone(S.Shadow._ma_reversal_up(history[-100:], "TESTUSDT", "5m"))      # < 122 bars


class Engine(unittest.TestCase):
    def setUp(self):
        S.time.sleep = lambda *_: None
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.last_start = dt.datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
        self.now = self.last_start + dt.timedelta(seconds=305)
        closes = series()
        outer = self

        class Api(T.Api):
            def fetch_klines(self, symbol, frame, limit):
                if frame == "5m":
                    return bars_from(closes, 300, outer.last_start)[-limit:]
                return super().fetch_klines(symbol, frame, limit)

        self.api = Api(self.last_start)
        self.api.now = self.now
        self.sh = S.Shadow(self.tmp.name, self.api)

    def test_the_shadow_opens_an_ma_trade_even_when_the_vendor_ma_function_returns_nothing(self):
        import coin_ma_engine
        with mock.patch.object(coin_ma_engine, "ma_reference_decision", side_effect=AssertionError("the old function must not be used")):
            self.sh.step(self.now, 1000.0)
        ma = [t for t in self.sh.state["trades"].values() if t["kind"] == "ma" and t["frame"] == "5m"]
        self.assertEqual(len(ma), 1, list(self.sh.state["trades"]))
        self.assertTrue(ma[0]["immediate"])
        self.assertAlmostEqual(ma[0]["gain"], 0.02)                                         # the first target of the 5m frame (as UP_FIRST_TARGET_PCT)
        self.assertAlmostEqual(ma[0]["stop"], 0.15, places=2)                              # the MA hard stop

    def test_it_fills_at_the_open_of_the_next_minute_not_at_a_resting_limit(self):
        self.sh.step(self.now, 1000.0)
        trade = [t for t in self.sh.state["trades"].values() if t["kind"] == "ma"][0]
        far_above = float(trade["limit"]) * 1.10                                            # a minute that never trades down to the close
        bar = (int((self.last_start + dt.timedelta(minutes=5)).timestamp() * 1000), far_above, far_above * 1.01, far_above * 0.995, far_above, 1.0)
        self.sh._fill(trade, bar, None)
        self.assertEqual(trade["state"], "OPEN")
        self.assertAlmostEqual(trade["base"], far_above)
        self.assertEqual(set(trade["legs"]) & set(S.SIMPLE_LEGS), set(S.SIMPLE_LEGS))

    def test_a_reference_trade_is_still_a_resting_limit(self):
        trade = {"limit": 100.0, "gain": 0.02, "stop": 0.03, "hold_hours": 24, "kind": "reference", "frame": "5m", "symbol": "X", "id": "reference:X:5m:1", "legs": {}, "ref_low": 99, "ref_high": 101, "lb_low": None}
        self.sh.state["trades"][trade["id"]] = trade
        self.sh._fill(trade, (1796385900000, 105.0, 106.0, 100.0, 104.0, 1.0), None)
        self.assertAlmostEqual(trade["base"], 100.0)                                         # min(limit, open) as before

    def test_a_stopped_ma_strategy_still_makes_no_signal(self):
        import short_control_v125 as C
        self.sh.control.refresh = lambda: self.sh.control.values if hasattr(self.sh.control, "values") else {}
        with mock.patch.object(self.sh.control, "paused", lambda kind, frame=None: kind == "ma"):
            self.sh.step(self.now, 1000.0)
        self.assertEqual([t for t in self.sh.state["trades"].values() if t["kind"] == "ma"], [])


if __name__ == "__main__":
    unittest.main()
