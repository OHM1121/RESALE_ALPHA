"""0.4.4 (owner 2027-01-02): 유니파이드 전략 and 뉴스매매 have a seed in 계좌 설정; the virtual shorts are not collected any more."""
import json, pathlib, sys, tempfile, types, unittest
SRC = pathlib.Path(__file__).resolve().parents[1] / "app/src/main/python"; sys.path.insert(0, str(SRC))
import news_risk_guard as G, unified_book_v042 as B, unified_hub_v042 as H, unified_ledger_v042 as LG, unified_v042 as U


class Seed(unittest.TestCase):
    def setUp(self): self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.root = pathlib.Path(self.d.name)
    def tearDown(self): self.d.cleanup()
    def book(self, st=None):
        l = LG.Ledger(self.root)
        try:
            if st: l.apply(st, [])
            return l.load_state()
        finally: l.close()
    def test_default_seed_touches_nothing(self):
        self.assertEqual(U.set_seed(self.root, 8_000_000)["moved"], 0); self.assertFalse(LG.path_for(self.root).exists())
    def test_seed_before_the_first_day_opens_the_book_with_it(self):
        U.set_seed(self.root, 3_000_000); l = LG.Ledger(self.root); st = B.new_state(.4, l.seed(B.SEED)); l.close(); self.assertEqual((st["seed"], st["accounts"]["LONG"]["cash"], st["accounts"]["SHORT"]["cash"]), (3_000_000, 1_200_000, 1_800_000))
    def test_change_moves_idle_cash_only_and_can_be_undone(self):
        st = B.new_state(.4); ev = []; B.open_position(st, ev, B.LONG, "BULL", "KRW-BTC", 1e8, 1_000_000, 1, 86400, 1); st["regime"] = {"target_long_weight": .4}; l = LG.Ledger(self.root); l.apply(st, ev); l.close(); before = B.total_equity(st)
        U.set_seed(self.root, 10_000_000); a = self.book(); self.assertAlmostEqual(B.total_equity(a), before + 2_000_000, places=2); self.assertEqual((a["seed"], a["positions"][0]["size"]), (10_000_000, 1_000_000)); self.assertEqual(H.ledger_record(self.root)["accounts"][0]["seed"], 10_000_000)
        U.set_seed(self.root, 8_000_000); self.assertAlmostEqual(B.total_equity(self.book()), before, places=2)
        U.set_seed(self.root, 1_500_000); c = self.book()["accounts"]; self.assertAlmostEqual(c["LONG"]["cash"] + c["SHORT"]["cash"], 500_000, places=2); self.assertGreaterEqual(min(c["LONG"]["cash"], c["SHORT"]["cash"]), 0)
        with self.assertRaises(ValueError): U.set_seed(self.root, 900_000)
        self.assertEqual(self.book()["seed"], 1_500_000)


class Settings(unittest.TestCase):
    def setUp(self):
        sys.modules.setdefault("android_live_bridge", types.ModuleType("android_live_bridge")); import android_operation_bridge as O; self.O = O
    def test_old_files_get_the_new_rows_and_the_slots_stay_fixed(self):
        v = self.O._validate({"stock": {}, "coin": {}}); self.assertEqual((v["coin"]["unified"], v["stock"]["news"]), ({"seed": 8_000_000, "max_positions": 14}, {"seed": 2_000_000, "max_positions": 5}))
        self.assertEqual(self.O._validate({"coin": {"unified": {"seed": 5_000_000, "max_positions": 1}}})["coin"]["unified"], {"seed": 5_000_000, "max_positions": 14})
    def test_news_money_follows_its_seed(self):
        old = G.SEED_KRW, G.MAX_SLOTS
        try: self.O._apply_news(None, {"seed": 1_000_000, "max_positions": 3}); self.assertEqual((G.SEED_KRW, G.MAX_SLOTS), (1_000_000, 3))
        finally: G.SEED_KRW, G.MAX_SLOTS = old
    def test_the_virtual_shorts_are_neither_started_nor_shown(self):
        t = (SRC / "android_runtime_v078.py").read_text(encoding="utf-8"); self.assertNotIn("import short_shadow_v108", t); self.assertNotIn("import short_hub_v115", t)


if __name__ == "__main__": unittest.main()
