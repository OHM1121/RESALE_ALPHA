"""0.8.1 / 0.8.2: coin scan universe = top 50 by 24h value for the scan, the MA entries and the reference entries."""
from __future__ import annotations

import unittest
from pathlib import Path

import d_upbit
import coin_universe_v0800 as cu

SRC = Path(__file__).resolve().parents[1] / "app/src/main/python"


class Universe(unittest.TestCase):
    def setUp(self):
        self.saved = (d_upbit.CoinLedger.set_top35_for_new_trades, d_upbit.MARKET_LIMIT)
        cu._STATE["installed"] = False
        cu.install(d_upbit)

    def tearDown(self):
        d_upbit.CoinLedger.set_top35_for_new_trades, d_upbit.MARKET_LIMIT = self.saved
        cu._STATE["installed"] = False

    def test_limit_is_50_and_the_vendor_reads_it_at_call_time(self):
        self.assertEqual(d_upbit.MARKET_LIMIT, 50)
        text = (Path(d_upbit.__file__)).read_text(encoding="utf-8")
        self.assertIn("rows[:MARKET_LIMIT]", text)                       # a module global, read when the universe is refreshed

    def test_both_ledgers_receive_the_whole_rank_ordered_list_unchanged(self):
        # 0.8.2: no wrapper any more - the vendor method itself is what both the MA and the reference ledger call
        self.assertIs(d_upbit.CoinLedger.set_top35_for_new_trades, self.saved[0])
        self.assertFalse(hasattr(cu, "REFERENCE_LIMIT"))
        text = (Path(d_upbit.__file__)).read_text(encoding="utf-8")
        self.assertIn("self.ledger.set_top35_for_new_trades(top)", text)
        self.assertIn("self.ma_ledger.set_top35_for_new_trades(top)", text)

    def test_install_is_idempotent_and_wired_in_the_runtime(self):
        before = d_upbit.CoinLedger.set_top35_for_new_trades
        self.assertTrue(cu.install(d_upbit))
        self.assertIs(d_upbit.CoinLedger.set_top35_for_new_trades, before)
        text = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("coin_universe_v0800", text)


if __name__ == "__main__":
    unittest.main()
