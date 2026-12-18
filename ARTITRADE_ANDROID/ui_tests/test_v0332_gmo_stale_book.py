"""0.3.32: a late 0B print of a stock waiting for its entry is checked with ONE book inquiry (GEM #008 CC-2). Run: python test_v0332_gmo_stale_book.py"""
import datetime as dt
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app" / "src" / "main" / "python"))
import gmo_stale_book_v0332 as gs  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 18, 10, 30, 0, tzinfo=KST)


def snap(bid=9900, ask=10000, at=NOW):
    return {"ask": ask, "bid": bid, "ask_qty": 120, "bid_qty": 80, "at": at}


def tick(code="005930", price=9950, exchange_age=10.0, receipt_age=10.0, venue="KRX"):
    return (code, "KOSPI", "name", "1030", price, 30, (NOW - dt.timedelta(seconds=receipt_age)).isoformat(), venue, (NOW - dt.timedelta(seconds=exchange_age)).isoformat())


class FakeService:
    def __init__(self, root, signals=("005930",), positions=()):
        self.root = Path(root)
        self._lock = threading.RLock()
        self.last_book = {}
        self.engine = types.SimpleNamespace(signals={c: object() for c in signals}, positions={c: object() for c in positions})
        self._api_provider = lambda: object()


class Confirm:
    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def __call__(self, runner, code, price, token, now):
        self.calls.append((code, price, token))
        return self.answer


class RescueTest(unittest.TestCase):
    def setUp(self):
        os.environ.pop("ARTITRADE_DISABLE_GMO_BOOK_RESCUE", None)
        for key in gs._STATE["stats"]:
            gs._STATE["stats"][key] = 0
        gs._STATE["last"].clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "files" / "ARTITRADE_PHONE_MAIN_V070" / "stock"
        self.root.mkdir(parents=True)
        self.addCleanup(self.tmp.cleanup)

    def run_rescue(self, service, t, answer):
        confirm = Confirm(answer)
        return gs.rescue(service, t, confirm=confirm, now_fn=lambda: NOW), confirm

    def test_fresh_print_untouched_without_inquiry(self):
        out, confirm = self.run_rescue(FakeService(self.root), tick(exchange_age=0.5, receipt_age=0.5), snap())
        self.assertEqual(out, tick(exchange_age=0.5, receipt_age=0.5))
        self.assertEqual(confirm.calls, [])

    def test_late_print_inside_book_is_renewed_and_book_stored(self):
        service = FakeService(self.root)
        out, confirm = self.run_rescue(service, tick(price=9950), snap())
        self.assertEqual(len(confirm.calls), 1)
        self.assertEqual(out[4], 9950)
        self.assertEqual(out[5], 30)
        self.assertEqual(out[6], NOW.isoformat())
        self.assertEqual(out[8], NOW.isoformat())
        self.assertTrue(gs.exchange_stamp_is_fresh(out[8], out[6], NOW))
        self.assertEqual(service.last_book["005930"], (10000, 9900, 120, 80, NOW))
        self.assertEqual(gs.stats()["rescued"], 1)

    def test_not_verified_leaves_the_original_print(self):
        original = tick()
        out, _ = self.run_rescue(FakeService(self.root), original, None)
        self.assertEqual(out, original)
        self.assertEqual(gs.stats()["no_answer"], 1)

    def test_price_outside_book_leaves_the_original_print(self):
        original = tick(price=9000)
        out, _ = self.run_rescue(FakeService(self.root), original, snap())
        self.assertEqual(out, original)
        self.assertEqual(gs.stats()["outside_book"], 1)

    def test_scope_only_waiting_entry_candidates_in_krx_session(self):
        original = tick()
        out, confirm = self.run_rescue(FakeService(self.root, signals=()), original, snap())
        self.assertEqual((out, confirm.calls), (original, []))
        out, confirm = self.run_rescue(FakeService(self.root, positions=("005930",)), original, snap())
        self.assertEqual((out, confirm.calls), (original, []))
        out, confirm = self.run_rescue(FakeService(self.root), tick(venue="NXT"), snap())
        self.assertEqual(confirm.calls, [])
        late = NOW.replace(hour=15, minute=25)
        service = FakeService(self.root)
        t = tick()
        out = gs.rescue(service, t, confirm=Confirm(snap()), now_fn=lambda: late)
        self.assertEqual(out, t)

    def test_very_old_print_is_not_a_late_delivery(self):
        original = tick(exchange_age=300.0, receipt_age=300.0)
        out, confirm = self.run_rescue(FakeService(self.root), original, snap())
        self.assertEqual((out, confirm.calls), (original, []))
        self.assertEqual(gs.stats()["skipped_old"], 1)

    def test_older_book_is_replaced_newer_book_is_kept(self):
        service = FakeService(self.root)
        service.last_book["005930"] = (1, 1, 1, 1, NOW + dt.timedelta(seconds=1))
        self.run_rescue(service, tick(), snap())
        self.assertEqual(service.last_book["005930"][0], 1)
        service.last_book["005930"] = (1, 1, 1, 1, NOW - dt.timedelta(seconds=9))
        self.run_rescue(service, tick(), snap())
        self.assertEqual(service.last_book["005930"][0], 10000)

    def test_history_rows_are_written_outside_the_guarded_tree(self):
        self.run_rescue(FakeService(self.root), tick(), snap())
        self.run_rescue(FakeService(self.root), tick(price=1), snap())
        folder = Path(self.tmp.name) / "files" / "ARTITRADE_MISSED_AUDIT"
        files = list(folder.glob("gmo_rescue_*.jsonl"))
        self.assertEqual(len(files), 1)
        text = files[0].read_text(encoding="utf-8")
        self.assertIn("VERIFIED_BY_BOOK", text)
        self.assertIn("PRICE_OUTSIDE_BOOK", text)

    def test_any_failure_returns_the_original_print(self):
        original = tick()

        def boom(*a):
            raise RuntimeError("x")

        out = gs.rescue(FakeService(self.root), original, confirm=boom, now_fn=lambda: NOW)
        self.assertEqual(out, original)
        self.assertIn("RuntimeError", gs.stats()["error"])
        self.assertEqual(gs.rescue(FakeService(self.root), (1, 2), confirm=boom, now_fn=lambda: NOW), (1, 2))

    def test_kill_switch(self):
        os.environ["ARTITRADE_DISABLE_GMO_BOOK_RESCUE"] = "1"
        original = tick()
        out, confirm = self.run_rescue(FakeService(self.root), original, snap())
        self.assertEqual((out, confirm.calls), (original, []))
        self.assertFalse(gs.install())


class PatchTest(unittest.TestCase):
    def setUp(self):
        os.environ.pop("ARTITRADE_DISABLE_GMO_BOOK_RESCUE", None)
        for key in gs._STATE["stats"]:
            gs._STATE["stats"][key] = 0
        gs._STATE["last"].clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_patch_hands_the_renewed_print_to_the_vendor_method_once(self):
        seen = []

        class GMOService(FakeService):
            def on_live_tick(self, t):
                seen.append(t)
                return "vendor"

        module = types.SimpleNamespace(GMOService=GMOService)
        confirm = Confirm(snap())
        self.assertTrue(gs.patch_service(module, confirm=confirm, now_fn=lambda: NOW))
        self.assertFalse(gs.patch_service(module, confirm=confirm, now_fn=lambda: NOW))
        root = Path(self.tmp.name) / "files" / "ARTITRADE_PHONE_MAIN_V070" / "stock"
        root.mkdir(parents=True)
        service = module.GMOService(root)
        self.assertEqual(service.on_live_tick(tick()), "vendor")
        self.assertEqual(len(seen), 1)
        self.assertTrue(gs.exchange_stamp_is_fresh(seen[0][8], seen[0][6], NOW))
        self.assertEqual(len(confirm.calls), 1)

    def test_vendor_freshness_function_is_the_same(self):
        for exchange_age, receipt_age, want in ((0.5, 0.5, True), (3.5, 0.5, False), (0.5, 3.5, False), (-2.0, 0.0, False), (2.9, 0.1, True)):
            t = tick(exchange_age=exchange_age, receipt_age=receipt_age)
            self.assertEqual(gs.exchange_stamp_is_fresh(t[8], t[6], NOW), want)
        self.assertFalse(gs.exchange_stamp_is_fresh("2026-12-18T10:30:00", "2026-12-18T10:30:00", NOW))


if __name__ == "__main__":
    unittest.main(verbosity=1)
