"""0.7.6: three-symbol link status (internet / Upbit / Kiwoom) on the integrated dashboard and holdings; a change is written to the error history with its cause."""
from __future__ import annotations

import json
import unittest
from datetime import datetime
from pathlib import Path

import link_status_v0760 as ls

APP = Path(__file__).resolve().parents[1] / "app/src/main"


class Rules(unittest.TestCase):
    def test_classification(self):
        self.assertEqual([ls.classify_upbit(a) for a in (1, 29.9, 30, 89, 90, None)], ["ok", "ok", "slow", "slow", "down", "down"])
        self.assertEqual(ls.classify_kiwoom(True, False), "closed")
        self.assertEqual(ls.classify_kiwoom(False, False), "closed")
        self.assertEqual(ls.classify_kiwoom(True, True), "ok")
        self.assertEqual(ls.classify_kiwoom(False, True), "down")
        self.assertTrue(ls.stock_session_open(datetime(2026, 11, 27, 10, 0)))
        self.assertFalse(ls.stock_session_open(datetime(2026, 11, 29, 10, 0)))
        self.assertFalse(ls.stock_session_open(datetime(2026, 11, 27, 21, 0)))

    def test_cause_is_internet_when_the_neutral_handshake_fails(self):
        s = ls.build_state(200, False, True, lambda: False, 1)
        self.assertEqual((s["cause"], s["internet"], s["upbit"], s["kiwoom"]), ("internet", "bad", "unk", "unk"))

    def test_cause_is_the_api_when_the_internet_is_fine(self):
        up = ls.build_state(200, True, True, lambda: True, 1)
        self.assertEqual((up["cause"], up["internet"], up["upbit"], up["kiwoom"]), ("upbit", "ok", "down", "ok"))
        kw = ls.build_state(5, False, True, lambda: True, 1)
        self.assertEqual((kw["cause"], kw["upbit"], kw["kiwoom"]), ("kiwoom", "ok", "down"))
        both = ls.build_state(200, False, True, lambda: True, 1)
        self.assertEqual(both["cause"], "both")

    def test_healthy_never_probes_and_closed_market_is_not_a_fault(self):
        calls = []
        s = ls.build_state(3, False, False, lambda: calls.append(1) or True, 1)
        self.assertEqual((s["cause"], s["kiwoom"], calls), ("none", "closed", []))

    def test_neutral_probe_needs_one_good_handshake(self):
        self.assertTrue(ls.neutral_internet_ok(lambda h, s, v, t: "ok30ms" if h == "www.cloudflare.com" else "TimeoutError5000ms"))
        self.assertFalse(ls.neutral_internet_ok(lambda h, s, v, t: "TimeoutError5000ms"))


class History(unittest.TestCase):
    def setUp(self):
        ls.reset_for_test()

    def run_steps(self, samples, probe_ok):
        published, reports, clock = [], [], [1000.0]
        it = iter(samples)
        for _ in samples:
            ls.step(lambda: clock[0], lambda: next(it), lambda: probe_ok, lambda: True, lambda j, e: published.append((json.loads(j), e)), lambda c, m: reports.append((c, m)))
            clock[0] += 40.0
        return published, reports

    def test_down_and_recovery_are_written_once_each_with_the_cause(self):
        published, reports = self.run_steps([(2, True), (200, True), (210, True), (3, True)], probe_ok=True)
        events = [e for _, e in published if e]
        self.assertEqual(len(events), 2)
        self.assertTrue(events[0].startswith("LINK_DOWN cause=upbit internet=ok upbit=down kiwoom=ok"))
        self.assertTrue(events[1].startswith("LINK_RECOVERED was=upbit"))
        self.assertEqual([c for c, _ in reports], ["LINK_STATE_V0760"] * 2)

    def test_internet_cause_and_first_healthy_sample_is_silent(self):
        published, reports = self.run_steps([(2, True), (200, True)], probe_ok=False)
        self.assertEqual(published[0][1], "")
        self.assertTrue(published[1][1].startswith("LINK_DOWN cause=internet internet=bad upbit=unk"))

    def test_payload_is_small_json_with_the_symbols_inputs(self):
        published, _ = self.run_steps([(2, True)], probe_ok=True)
        state = published[0][0]
        for key in ("internet", "upbit", "kiwoom", "cause", "at"):
            self.assertIn(key, state)


class Wiring(unittest.TestCase):
    def test_runtime_starts_the_monitor_and_both_screens_show_the_row(self):
        rt = (APP / "python/android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("_ls.start(self.stop_event,", rt)
        act = (APP / "java/com/artitrade/mobile/UnifiedVisualActivity.java").read_text(encoding="utf-8")
        self.assertEqual(act.count("content.addView(linkStatusRow());"), 2)
        i = act.index("private void renderIntegratedHome(){")
        self.assertIn("content.addView(linkStatusRow());", act[i:i + 200])
        j = act.index("private void renderIntegratedPositions(){")
        self.assertIn("content.addView(linkStatusRow());", act[j:j + 200])
        self.assertIn("LinkStatusBridgeV0760.PREFS", act)
        bridge = (APP / "java/com/artitrade/mobile/LinkStatusBridgeV0760.java").read_text(encoding="utf-8")
        self.assertIn('"link_state_v0760"', bridge)


if __name__ == "__main__":
    unittest.main()
