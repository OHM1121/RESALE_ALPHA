#!/usr/bin/env python3
"""1.1.5 (#239): the short strategies in export / backup / reset and the pause switch."""
import tempfile
import unittest
from pathlib import Path

import android_ledger_backup as B

JAVA = Path(__file__).resolve().parents[1] / "app/src/main/java/com/artitrade/mobile/UnifiedVisualActivity.java"


class Export(unittest.TestCase):
    def test_short_ledgers_and_shadow_files_travel_with_the_ledger_export(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            names = ["coin/short_ref/short_paper.sqlite3", "coin/short_ma/short_paper.sqlite3", "coin/short_shadow_v108_summary.json",
                     "coin/short_shadow_v108_state.json", "coin/short_shadow_v108.jsonl"]
            for n in names:
                f = root / n
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(b"x")
            for n in names:
                self.assertTrue(B._candidate(root, root / n), n)

    def test_the_pause_flag_is_not_a_ledger_and_never_blocks_an_export(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            f = root / "coin" / "short_shadow_v108_off"
            f.parent.mkdir(parents=True)
            f.write_bytes(b"")
            self.assertFalse(B._candidate(root, f))                              # no suffix: not exported, not a problem


class PriceAge(unittest.TestCase):
    def test_the_card_shows_how_old_the_price_is_and_the_record_carries_it(self):
        s = JAVA.read_text("utf8")
        self.assertIn('quoteLabel="현재가 · "+priceAge(p.optLong("mark_at",0L));', s)
        import short_hub_v115 as H
        self.assertIn('"mark_at"', Path(H.__file__).read_text("utf8"))


class Pause(unittest.TestCase):
    def test_pause_switch_writes_the_flag_the_shadow_loop_checks(self):
        s = JAVA.read_text("utf8")
        self.assertIn('"short_shadow_v108_off"', s)
        self.assertIn('paused ? "재개" : "일시정지"', (JAVA.parent / "ShortBoardUi.java").read_text("utf8"))
        import short_shadow_v108 as sh
        self.assertEqual(sh.OFF_FLAG, "short_shadow_v108_off")

    def test_pause_does_not_touch_the_upbit_strategies(self):
        s = JAVA.read_text("utf8")
        i = s.index("private void renderShortBoard()")
        block = s[i:i + 2600]
        for word in ("setDesired", "saveOperationAll", "strategyStopped"):
            self.assertNotIn(word, block)


if __name__ == "__main__":
    unittest.main()
