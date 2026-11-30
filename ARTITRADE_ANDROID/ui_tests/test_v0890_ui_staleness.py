"""0.8.9 (#209): the stock feed card said "LIVE 실시간 연결됨" while the link monitor showed the Kiwoom feed as down, and the market screen showed a blank "자료 미수신" for both markets.

Cause (CONFIRMED in source, trigger on the phone INFERRED): both screens read snapshots that only the service monitor loop refreshes; that loop stands still while `strategy.snapshot()` waits for a busy / frozen
Python engine (the engine supervisor of 0.3.1 exists for the same reason), while the link monitor is its own Python thread. Source-contract checks of the Java code (the build compiles it)."""
from __future__ import annotations

import unittest
from pathlib import Path

JAVA = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "java" / "com" / "artitrade" / "mobile"


def src(name):
    return (JAVA / name).read_text(encoding="utf-8")


class FeedCard(unittest.TestCase):
    def setUp(self):
        self.ui = src("UnifiedVisualActivity.java")
        a = self.ui.index("private View feedCard(String m,String title){")
        self.card = self.ui[a:self.ui.index("c.addView(copy,new LinearLayout.LayoutParams", a)]

    def test_the_card_follows_the_fresher_of_the_cache_and_the_link_monitor(self):
        self.assertIn("linkStateFresh()", self.card)
        self.assertIn('linkAt>rtUpdated+5000L&&("down".equals(linkState)||"bad".equals(linkState))', self.card)
        self.assertIn("on=false", self.card)

    def test_an_old_cache_is_never_shown_as_live(self):
        self.assertIn("nowMs-rtUpdated>20000L", self.card)
        self.assertIn("상태 갱신 지연", self.card)

    def test_the_stale_note_is_not_overwritten_by_the_old_stage_text(self):
        self.assertIn('&&staleNote.isEmpty()', self.card)

    def test_the_link_state_helper_uses_the_link_prefs_and_ninety_seconds(self):
        a = self.ui.index("private JSONObject linkStateFresh(){")
        body = self.ui[a:a + 700]
        self.assertIn("LinkStatusBridgeV0760.PREFS", body)
        self.assertIn(">=90000L", body)
        self.assertIn('o.put("_at",at)', body)


class MarketScore(unittest.TestCase):
    def test_a_late_score_is_shown_with_its_age_for_ten_minutes(self):
        ui = src("UnifiedVisualActivity.java")
        self.assertIn("age>25000L&&age<=600000L", ui)
        self.assertIn('lateScore(scorePlane.optJSONObject("stock"),age,"주식")', ui)
        self.assertIn("초 전 값", ui)
        self.assertIn("주식 시장점수 전달 지연 · 상태 확인 중", ui)            # older than ten minutes: the blank state stays

    def test_the_score_lane_has_its_own_ticker_independent_of_the_monitor_loop(self):
        svc = src("UnifiedTradingService.java")
        self.assertIn('"artitrade-v089-score-lane-ticker"', svc)
        a = svc.index("Thread scoreLaneTicker")
        self.assertIn("scheduleMarketScoreV005()", svc[a:a + 400])
        self.assertIn("setDaemon(true)", svc[a:a + 700])
        # the monitor loop still schedules it too (unchanged de-duplication: one collector, 5 s)
        self.assertIn("marketScoreCollectingV005.compareAndSet(false,true)", svc)


if __name__ == "__main__":
    unittest.main()
