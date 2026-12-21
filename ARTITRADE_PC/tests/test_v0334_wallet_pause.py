"""0.3.34: the strategy wallet leaves stopped time frames out (seed, cash and held positions), reading the pause file
in the format the engine writes (STRATEGY_PAUSE_V0730: markets -> [{id, paused, frames, paused_frames}]).
12-18: coin MA showed 7,000,000 seed although only 30m + day (4,000,000) run."""
import pathlib, sys, unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from artitrade_pc import model as M

PAUSE = {"version": "STRATEGY_PAUSE_V0730", "markets": {
    "coin": [{"id": "ma", "frames": ["5m", "30m", "60m", "day"], "paused": False, "paused_frames": ["5m", "60m"]}],
    "stock": [{"id": "ma", "frames": ["5m", "30m", "60m", "day"], "paused": False, "paused_frames": ["5m", "60m", "day"]},
              {"id": "gmo", "frames": [], "paused": True, "paused_frames": []}]}}


def _rec():
    acc = lambda tf, seed, cash: {"tf": tf, "seed": seed, "cash": cash, "realized_pnl": 0, "unrealized_pnl": 0}
    return {"coin": {"ma": {"ledger": {"accounts": [acc("5m", 1_000_000, 1_000_000), acc("30m", 2_000_000, 2_056_686),
                                                      acc("60m", 2_000_000, 2_000_000), acc("day", 2_000_000, 2_000_000)],
                                         "positions": [], "executions": []}}}}


class WalletPause(unittest.TestCase):
    def test_reads_engine_format(self):
        self.assertTrue(M._is_paused_frame(PAUSE, "coin", "ma", "5m"))
        self.assertTrue(M._is_paused_frame(PAUSE, "coin", "ma", "60m"))
        self.assertFalse(M._is_paused_frame(PAUSE, "coin", "ma", "30m"))
        self.assertFalse(M._is_paused_frame(PAUSE, "coin", "ma", ""))      # not every frame stopped
        self.assertTrue(M._is_paused_frame(PAUSE, "stock", "gmo", ""))     # whole strategy stopped

    def test_coin_ma_wallet_counts_only_running_frames(self):
        with mock.patch.object(M, "_pause_state_safe", return_value=PAUSE):
            w = M.wallet_summary(_rec(), "coin", "ma")
        self.assertEqual(w["seed"], 4_000_000)          # 30m 2,000,000 + day 2,000,000
        self.assertEqual(w["cash"], 4_056_686)

    def test_no_pause_file_keeps_all_frames(self):
        with mock.patch.object(M, "_pause_state_safe", return_value={}):
            w = M.wallet_summary(_rec(), "coin", "ma")
        self.assertEqual(w["seed"], 7_000_000)


if __name__ == "__main__":
    unittest.main()
