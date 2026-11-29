"""0.7.7: MA waiting tab = symbols with MA120 sloping down and >= 3 of MA5/10/20/60 sloping up now; stopped strategies are hidden from every waiting list."""
from __future__ import annotations

import json
import random
import threading
import unittest
from pathlib import Path

import ma_v067_policy as policy
import ma_wait_v0770 as mw

APP = Path(__file__).resolve().parents[1] / "app/src/main"
ACT = (APP / "java/com/artitrade/mobile/UnifiedVisualActivity.java").read_text(encoding="utf-8")


def walk(seed, n=140):
    rnd = random.Random(seed)
    x, out = 100.0, []
    drift = rnd.choice((-0.25, -0.1, 0.0))
    for i in range(n):
        x = max(5.0, x * (1 + drift / 100 + rnd.uniform(-1.2, 1.2) / 100))
        out.append(round(x, 4))
    return out[:-1], out[-1]


class Rule(unittest.TestCase):
    def test_four_of_four_is_exactly_the_buy_rule_alignment(self):
        agree = hits = 0
        for seed in range(3000):
            closes, price = walk(seed)
            verdict = policy.prewatch_upward_alignment(closes, price)
            aligned = verdict.get("reason") in ("FIRST_FORMING_SHORT4_UP_OBSERVED", "UPWARD_ALIGNMENT_ALREADY_EXISTED")
            mine = mw.evaluate(closes, price, min_up=4) is not None
            self.assertEqual(aligned, mine, (seed, verdict.get("reason")))
            agree += 1
            hits += aligned
        self.assertEqual(agree, 3000)
        self.assertGreater(hits, 20)                          # the comparison really exercised the aligned case

    def test_three_of_four_is_listed_and_every_four_is_also_a_three(self):
        three_only = four = 0
        for seed in range(6000):
            closes, price = walk(seed)
            h3, h4 = mw.evaluate(closes, price), mw.evaluate(closes, price, min_up=4)
            if h4:
                self.assertIsNotNone(h3)
                four += 1
            elif h3:
                self.assertEqual(h3["ma_up"], 3)
                self.assertEqual(len(h3["up"]), 3)
                three_only += 1
        self.assertGreater(three_only, 10)
        self.assertGreater(four, 10)

    def test_needs_history_and_a_falling_ma120(self):
        self.assertIsNone(mw.evaluate([100.0] * 100, 101.0))
        closes, price = walk(1)
        self.assertIsNone(mw.evaluate(closes, -1))
        rising = [100 + i * 0.5 for i in range(140)]
        self.assertIsNone(mw.evaluate(rising[:-1], rising[-1]))   # MA120 rising: never listed


class Collect(unittest.TestCase):
    def test_rows_shape_pause_filter_and_sorting(self):
        hits = {}
        for seed in range(6000):
            closes, price = walk(seed)
            h = mw.evaluate(closes, price)
            if h and h["ma_up"] == 3 and "3" not in hits:
                hits["3"] = (closes, price)
            if h and h["ma_up"] == 4 and "4" not in hits:
                hits["4"] = (closes, price)
            if len(hits) == 2:
                break
        data = {"KRW-A": hits["3"], "KRW-B": hits["4"]}
        rows = mw.collect("coin", ["KRW-A", "KRW-B"], {"KRW-A": "에이"}, lambda code, f: data[code][0] if f == "60m" else [],
                          lambda code: data[code][1], lambda m, s, f: False, 60)
        self.assertEqual([r["code"] for r in rows], ["KRW-B", "KRW-A"])          # 4/4 first
        r = rows[1]
        for key in ("code", "name", "tf", "limit_price", "first_target", "ma_up", "status", "score"):
            self.assertIn(key, r)
        self.assertEqual((r["name"], r["tf"], r["status"]), ("에이", "60m", "MA 3/4 상승"))
        self.assertAlmostEqual(r["first_target"], r["limit_price"] * 1.035, places=6)
        stopped = mw.collect("coin", ["KRW-A"], {}, lambda code, f: data[code][0] if f == "60m" else [], lambda code: data[code][1],
                             lambda m, s, f: (m, s, f) == ("coin", "ma", "60m"), 60)
        self.assertEqual(stopped, [])                                                   # a stopped MA frame is not listed
        self.assertEqual(mw.collect("coin", ["KRW-A"], {}, lambda c, f: data[c][0], lambda c: None, lambda *a: False, 60), [])

    def test_stock_closes_are_loaded_once_per_bar_within_a_budget(self):
        from datetime import datetime, timedelta, timezone
        K = timezone(timedelta(hours=9))
        mw._CACHE.clear()
        loads = []
        t0 = datetime(2026, 11, 27, 10, 2, tzinfo=K)

        def loader(code):
            return lambda: loads.append(code) or [1.0] * 130
        budget = [2]
        for code in ("A", "B", "C"):
            mw.cached_closes("stock", code, "5m", t0, loader(code), budget)
        self.assertEqual(loads, ["A", "B"])                              # budget spent: C waits for the next cycle
        self.assertIsNone(mw.cached_closes("stock", "C", "5m", t0, loader("C"), [0]))
        again = [5]
        mw.cached_closes("stock", "A", "5m", t0 + timedelta(seconds=60), loader("A"), again)
        self.assertEqual((loads, again[0]), (["A", "B"], 5))             # same 5-minute bar: no second read
        mw.cached_closes("stock", "A", "5m", t0 + timedelta(minutes=5), loader("A"), again)
        self.assertEqual(loads, ["A", "B", "A"])                         # next bar: reloaded
        spent = [0]
        self.assertEqual(mw.cached_closes("stock", "A", "5m", t0 + timedelta(minutes=10), loader("A"), spent), [1.0] * 130)   # old copy while the budget is spent

    def test_loop_publishes_json_with_a_timestamp(self):
        out = []
        stop = threading.Event()
        n = [0]

        def sleep(_):
            n[0] += 1
            stop.set()
            return True
        mw._loop(stop, sleep=sleep, rows_fn=lambda: {"coin": [], "stock": []}, publish=out.append)
        data = json.loads(out[0])
        self.assertEqual((data["coin"], data["stock"]), ([], []))
        self.assertGreater(data["at"], 0)


class Screens(unittest.TestCase):
    def test_ma_tab_is_the_reference_style_and_the_old_observation_lists_are_gone(self):
        i = ACT.index("private void renderMaEntryObservations(){")
        body = ACT[i:ACT.index("private void renderTrendWatchPending(){")]
        for gone in ("사전 관측", "10~2초 전", "등록/미진입 사유", "ma_watch_v076", "MA_PREWATCH_"):
            self.assertNotIn(gone, body)
        for kept in ('renderList("MA 매수대기"', "tradeStage(\"대기\"", "tradeMetricTile(figures,\"상승 MA\"", "bindFastVisiblePrice(r,market,watched,observed",
                     "4개 선 중 3개 이상 상승"):
            self.assertIn(kept, body)

    def test_every_waiting_list_hides_stopped_strategies(self):
        self.assertIn('strategyStopped("ma",r.optString("tf",""))', ACT)
        i = ACT.index('if("pending".equals(kind)&&history!=null){')
        self.assertIn("strategyStopped(strategy,item.frame)", ACT[i:i + 300])
        self.assertIn('strategyStopped("trend",timeFrameOf(row))', ACT)
        self.assertIn('"general".equals(ui)?"reference":ui', ACT)
        bridge = (APP / "java/com/artitrade/mobile/MaWaitBridgeV0770.java").read_text(encoding="utf-8")
        self.assertIn('"artitrade_strategy_pause_v0730"', bridge)

    def test_runtime_starts_the_list_and_the_monitor_publishes_the_pause_state(self):
        rt = (APP / "python/android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("_ma_wait.start(self.stop_event)", rt)
        ls = (APP / "python/link_status_v0760.py").read_text(encoding="utf-8")
        self.assertIn("publishPause", ls)
        self.assertIn("publish_pause()", ls)


if __name__ == "__main__":
    unittest.main()
