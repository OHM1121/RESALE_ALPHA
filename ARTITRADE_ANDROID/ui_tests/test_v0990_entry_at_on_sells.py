#!/usr/bin/env python3
"""0.9.9: the SELL rows carry the BUY time of their position (the analysis tab groups trades by buy hour)."""
import unittest

import android_runtime_v078 as ar


class EntryAt(unittest.TestCase):
    def test_entry_at_is_copied_from_the_position_without_overwriting(self):
        sell = {"side": "SELL", "position_id": 7}
        ar._attach_policy_symbol(sell, {"code": "KRW-AAA", "name": "A", "tf": "30m", "entry_at": "2026-12-01T09:30:12+09:00"})
        self.assertEqual(sell["entry_at"], "2026-12-01T09:30:12+09:00")
        self.assertEqual((sell["code"], sell["tf"]), ("KRW-AAA", "30m"))
        owned = {"side": "SELL", "entry_at": "2026-11-30T01:00:00+09:00"}
        ar._attach_policy_symbol(owned, {"entry_at": "2026-12-01T09:30:12+09:00"})
        self.assertEqual(owned["entry_at"], "2026-11-30T01:00:00+09:00")

    def test_a_position_without_entry_time_leaves_the_row_alone(self):
        sell = {"side": "SELL"}
        ar._attach_policy_symbol(sell, {"code": "005930"})
        self.assertNotIn("entry_at", sell)
        self.assertIs(ar._attach_policy_symbol(sell, None), sell)


if __name__ == "__main__":
    unittest.main()
