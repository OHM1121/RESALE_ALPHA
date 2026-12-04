#!/usr/bin/env python3
"""1.2.5 (#250): pause and wallet seed of the virtual-short strategies from the phone's operation screens."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import short_control_v125 as C
import short_ledger_v120 as LG
import test_v1080_short_shadow as T


def write(root, obj):
    p = C.path_for(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    tmp.replace(p)


class Reader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_defaults_are_nothing_paused_and_no_seed_change(self):
        c = C.Control(self.tmp.name)
        c.refresh()
        self.assertFalse(c.paused("reference", "5m"))
        self.assertEqual(c.values["ma"]["seed"], {})

    def test_whole_strategy_or_one_frame(self):
        write(self.tmp.name, {"reference": {"paused": False, "paused_frames": ["5m"]}, "ma": {"paused": True}})
        c = C.Control(self.tmp.name)
        c.refresh()
        self.assertTrue(c.paused("reference", "5m"))
        self.assertFalse(c.paused("reference", "30m"))
        self.assertTrue(c.paused("ma", "day"))
        self.assertTrue(c.take_changed())
        self.assertFalse(c.take_changed())

    def test_bad_values_are_ignored_and_a_half_written_file_keeps_the_last_good_values(self):
        write(self.tmp.name, {"reference": {"seed": {"5m": 5, "30m": "x", "60m": 3000000000, "day": 1500000, "1h": 100000}}})
        c = C.Control(self.tmp.name)
        c.refresh()
        self.assertEqual(c.values["reference"]["seed"], {"day": 1500000})
        C.path_for(self.tmp.name).write_text("{not json", encoding="utf-8")
        import os
        os.utime(C.path_for(self.tmp.name), None)
        c.refresh()
        self.assertEqual(c.values["reference"]["seed"], {"day": 1500000})


class Seed(unittest.TestCase):
    def test_seed_and_cash_move_by_the_same_amount_and_results_stay(self):
        with tempfile.TemporaryDirectory() as d:
            led = LG.Ledger(d, "reference", lambda e: (None, None))
            self.addCleanup(led.close)
            t = {"id": "reference:X:5m:a", "kind": "reference", "symbol": "XUSDT", "frame": "5m", "ref_at": "x", "filled_ms": 1796385900000, "hold_hours": 24}
            led.open_position(t, "SHORT_SAME", 100.0)
            led.record_sale(t, "SHORT_SAME", t["filled_ms"] + 60000, 1.0, 97.0, 3.0, 0.02, "TP", final=True)
            before = LG.read_only(d, "reference").execute("SELECT * FROM wallets WHERE tf='5m' AND rule='SHORT_SAME'").fetchone()
            self.assertEqual(led.set_seed("5m", before["seed"] + 500000), 6)
            after = LG.read_only(d, "reference").execute("SELECT * FROM wallets WHERE tf='5m' AND rule='SHORT_SAME'").fetchone()
            self.assertEqual(after["seed"], before["seed"] + 500000)
            self.assertEqual(after["cash"], before["cash"] + 500000)
            self.assertEqual(after["realized"], before["realized"])
            self.assertEqual(led.set_seed("5m", before["seed"] + 500000), 0)                  # same value: nothing to do
            other = LG.read_only(d, "reference").execute("SELECT seed FROM wallets WHERE tf='30m'").fetchall()
            self.assertTrue(all(r["seed"] == LG.SEEDS["reference"]["30m"] for r in other))   # other frames untouched


class WithTheShadow(T.Engine):
    def test_stopping_a_strategy_cancels_its_pending_orders_and_blocks_new_ones_but_not_the_other(self):
        self.run_step()
        pend = [t for t in self.sh.state["trades"].values() if t["state"] == "PENDING"]
        self.assertTrue(pend)
        kind = pend[0]["kind"]
        write(self.tmp.name, {kind: {"paused": True}})
        self.run_step(self.now + dt.timedelta(seconds=10))
        for t in self.sh.state["trades"].values():
            if t["kind"] == kind:
                self.assertNotEqual(t["state"], "PENDING", t["id"])
        self.assertTrue(any(t["state"] == "CANCELLED" for t in self.sh.state["trades"].values() if t["kind"] == kind))

    def test_a_paused_frame_makes_no_new_order_and_open_positions_keep_their_exit(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)                                   # fill
        later = self.now + dt.timedelta(minutes=2)
        self.run_step(later)
        self.sh.poll(later)
        opened = [t for t in self.sh.state["trades"].values() if t["state"] == "OPEN"]
        self.assertTrue(opened)
        write(self.tmp.name, {opened[0]["kind"]: {"paused": True}})
        self.minute(1, 100.0, 103.5, 96.0, 100.0)                                   # a wide candle: the legs are closed by their rules
        later2 = later + dt.timedelta(minutes=10)
        self.run_step(later2)
        self.sh.poll(later2)
        t = self.sh.state["trades"][opened[0]["id"]]
        self.assertIn(t["state"], ("OPEN", "CLOSED"))                               # not cancelled: it was filled
        self.assertTrue(any(not L["open"] for L in t["legs"].values()))              # and the exits still ran

    def test_a_seed_change_reaches_the_wallets_once(self):
        self.run_step()
        write(self.tmp.name, {"reference": {"seed": {"5m": 3000000}}})
        self.run_step(self.now + dt.timedelta(seconds=10))
        cx = LG.read_only(self.tmp.name, "reference")
        self.addCleanup(cx.close)
        self.assertEqual({r["seed"] for r in cx.execute("SELECT seed FROM wallets WHERE tf='5m'")}, {3000000})
        cash = [r["cash"] for r in cx.execute("SELECT cash FROM wallets WHERE tf='5m' ORDER BY rule")]
        self.run_step(self.now + dt.timedelta(seconds=20))                          # unchanged file: not applied again
        cx2 = LG.read_only(self.tmp.name, "reference")
        self.addCleanup(cx2.close)
        self.assertEqual([r["cash"] for r in cx2.execute("SELECT cash FROM wallets WHERE tf='5m' ORDER BY rule")], cash)


JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile"


class Screens(unittest.TestCase):
    def setUp(self):
        self.act = (JAVA / "UnifiedVisualActivity.java").read_text("utf8")
        self.ctl = (JAVA / "ShortControl.java").read_text("utf8")

    def test_java_and_python_agree_on_file_names_kinds_frames_and_default_seeds(self):
        self.assertIn('"short_control_v125.json"', self.ctl)
        self.assertEqual(C.FILE, "short_control_v125.json")
        self.assertIn('{"reference", "ma"}', self.ctl)
        self.assertIn('{"5m", "30m", "60m", "day"}', self.ctl)
        self.assertIn("{{2000000L, 1000000L, 1000000L, 2000000L}, {1000000L, 2000000L, 2000000L, 2000000L}}", self.ctl)
        for kind in ("reference", "ma"):
            for i, f in enumerate(C.FRAMES):
                self.assertEqual(LG.SEEDS[kind][f], [2000000, 1000000, 1000000, 2000000][i] if kind == "reference" else [1000000, 2000000, 2000000, 2000000][i])
        self.assertEqual((C.SEED_MIN, C.SEED_MAX), (10000, 2000000000))
        self.assertIn("SEED_MIN = 10000L, SEED_MAX = 2000000000L", self.ctl)

    def test_the_pause_button_sits_directly_under_the_operation_setting_row(self):
        a = self.act.index('TextView opRow=text("운용 설정')
        b = self.act.index('TextView pauseRow=text("전략 운영 (중단/실행)')
        c = self.act.index('TextView scoreRow=text("엔진 점수 비교')
        self.assertLess(a, b)
        self.assertLess(b, c)                                                         # operation setting -> pause -> the rest
        self.assertNotIn('Button strategyPause=button("전략 운영 (중단/실행)"', self.act)   # no second button at the bottom of the drawer

    def test_the_pause_dialog_stays_open_and_is_updated_in_place(self):
        body = self.act[self.act.index("private void sendStrategyPause("):self.act.index("private void togglePcLiveSync()")]
        self.assertNotIn("previous.dismiss()", body)
        self.assertNotIn("showStrategyPauseDialog(current)", body)                     # the old recreate-after-every-tap
        self.assertIn("syncStrategyPauseDialog", body)
        self.assertIn("if(pauseSyncing)return;", body)                                 # a programmatic check mark never sends a request again
        self.assertIn("pauseDialog.isShowing()", body)

    def test_the_short_strategies_are_in_the_pause_dialog_and_in_the_operation_page(self):
        body = self.act[self.act.index("private void showStrategyPauseDialog("):self.act.index("private void togglePcLiveSync()")]
        self.assertIn("코인 숏 · Bybit 가상", body)
        self.assertIn("ShortControl.setPaused(this,kind,frame,!checked)", body)
        self.assertIn('addShortOperationSection("기준봉(S) · Bybit 가상 숏","sref");', self.act)
        self.assertIn('addShortOperationSection("MA(S) · Bybit 가상 숏","sma");', self.act)
        self.assertIn("ShortControl.setSeeds(this,ShortControl.kindOf(stg),seeds)", self.act)

    def test_the_board_button_pauses_only_its_own_strategy(self):
        body = self.act[self.act.index("private void renderShortBoard()"):self.act.index("private void renderShadowShort()")]
        self.assertIn("ShortControl.setPaused(UnifiedVisualActivity.this,boardKind,null,!now);", body)


if __name__ == "__main__":
    unittest.main()
