"""0.8.1: coin scan universe = top 50 by 24h value; the MA ledger gets all 50, the reference ledger keeps its first 35."""
from __future__ import annotations

import unittest
from pathlib import Path

import d_upbit
import coin_universe_v0800 as cu
from coin_ma_engine import MACoinLedger

SRC = Path(__file__).resolve().parents[1] / "app/src/main/python"


class Universe(unittest.TestCase):
    def setUp(self):
        self.saved = (d_upbit.CoinLedger.set_top35_for_new_trades, d_upbit.MARKET_LIMIT)
        self.calls = []
        d_upbit.CoinLedger.set_top35_for_new_trades = lambda s, codes, at=None: self.calls.append((type(s).__name__, list(codes)))
        cu._STATE["installed"] = False
        cu.install(d_upbit)

    def tearDown(self):
        d_upbit.CoinLedger.set_top35_for_new_trades, d_upbit.MARKET_LIMIT = self.saved
        cu._STATE["installed"] = False

    def test_limit_is_50_and_the_vendor_reads_it_at_call_time(self):
        self.assertEqual(d_upbit.MARKET_LIMIT, 50)
        text = (Path(d_upbit.__file__)).read_text(encoding="utf-8")
        self.assertIn("rows[:MARKET_LIMIT]", text)                       # a module global, read when the universe is refreshed

    def test_ma_ledger_gets_all_50_reference_ledger_the_first_35(self):
        codes = ["KRW-C%02d" % i for i in range(50)]
        ma = object.__new__(MACoinLedger)
        ref = object.__new__(d_upbit.CoinLedger)
        d_upbit.CoinLedger.set_top35_for_new_trades(ma, codes)
        d_upbit.CoinLedger.set_top35_for_new_trades(ref, codes)
        self.assertEqual(self.calls[0], ("MACoinLedger", codes))
        self.assertEqual(self.calls[1], ("CoinLedger", codes[:35]))

    def test_a_set_is_passed_through_unchanged(self):
        ref = object.__new__(d_upbit.CoinLedger)
        codes = {"KRW-A", "KRW-B"}
        d_upbit.CoinLedger.set_top35_for_new_trades(ref, codes)
        self.assertEqual(sorted(self.calls[0][1]), ["KRW-A", "KRW-B"])

    def test_install_is_idempotent_and_wired_in_the_runtime(self):
        before = d_upbit.CoinLedger.set_top35_for_new_trades
        self.assertTrue(cu.install(d_upbit))
        self.assertIs(d_upbit.CoinLedger.set_top35_for_new_trades, before)
        text = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8")
        self.assertIn("coin_universe_v0800", text)


if __name__ == "__main__":
    unittest.main()
