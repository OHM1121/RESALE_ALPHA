"""종가베팅 quiet-stock verification and the missed-buy history (supply-demand + close-betting). Synthetic objects only: no network, no broker, no order, no ledger."""
import datetime as dt
import json
import pathlib
import sys
import tempfile
import threading
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app/src/main/python"))
import missed_buy_audit_v0330 as audit

KST = audit.KST
START = dt.datetime(2026, 12, 18, 15, 12, 0, tzinfo=KST)


def snap(bid=100, ask=101, at=None):
    return {"bid": bid, "ask": ask, "ask_qty": 50, "bid_qty": 40, "at": at or START + dt.timedelta(seconds=2)}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name) / "ARTITRADE_MISSED_AUDIT"
        audit._STATE["bytes"].clear()
        self.books = []
        self.runner = types.SimpleNamespace(books=types.SimpleNamespace(update=lambda *a: self.books.append(a)))
        self.calls = []

    def latest(self, answer, base=None):
        def confirm(stock, code, price, token, now):
            self.calls.append((code, price, token))
            return answer
        latest = audit.JitLatest(base or {}, None)
        latest._verify = audit.make_verifier(self.runner, object(), self.folder, confirm=confirm)
        latest.scan_start, latest.scan_id, latest.tid = START, 1, threading.get_ident()
        return latest

    def rows(self, kind):
        path = next(self.folder.glob(kind + "_*.jsonl"), None)
        return [json.loads(x) for x in path.read_text("utf-8").splitlines()] if path else []


class Verify(Fixture):
    def rec(self, seconds_ago, price=100.5):
        return {"price": price, "volume": 10, "ts": (START - dt.timedelta(seconds=seconds_ago)).isoformat(timespec="seconds")}

    def test_fresh_record_is_returned_untouched_and_no_inquiry_is_made(self):
        latest = self.latest(snap(), {"A": self.rec(1)})
        self.assertEqual(latest.get("A"), self.rec(1))
        self.assertEqual(self.calls, [])

    def test_quiet_stock_inside_the_book_is_verified_and_renewed(self):
        latest = self.latest(snap(), {"A": self.rec(40)})
        got = latest.get("A")
        self.assertEqual(len(self.calls), 1)
        self.assertLessEqual((START - dt.datetime.fromisoformat(got["ts"])).total_seconds(), 3.0)
        self.assertEqual(got["price"], 100.5)                      # the price is never replaced by the book
        self.assertEqual(self.books[0][:3], ("A", 101, 100))       # engine book gets the real snapshot
        row = self.rows("close_verify")[0]
        self.assertEqual((row["outcome"], row["code"], row["age_before_sec"]), ("VERIFIED_BY_BOOK", "A", 40.0))

    def test_price_outside_the_book_stays_stale(self):
        latest = self.latest(None, {"A": self.rec(40, price=150)})
        got = latest.get("A")
        self.assertEqual(got, self.rec(40, price=150))             # vendor will skip it exactly as before
        self.assertEqual(self.rows("close_verify")[0]["outcome"], "NOT_VERIFIED")

    def test_message_after_scan_start_is_clamped_not_stale(self):
        record = {"price": 100.5, "volume": 1, "ts": (START + dt.timedelta(seconds=30)).isoformat(timespec="seconds")}
        got = self.latest(snap(), {"A": record}).get("A")
        self.assertGreaterEqual((START - dt.datetime.fromisoformat(got["ts"])).total_seconds(), -0.5)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.rows("close_verify")[0]["outcome"], "NEWER_THAN_SCAN_START")

    def test_other_threads_and_missing_symbols_are_plain_dict_behaviour(self):
        latest = self.latest(snap(), {"A": self.rec(40)})
        self.assertIsNone(latest.get("ZZZ"))
        seen = []
        thread = threading.Thread(target=lambda: seen.append(latest.get("A")))
        thread.start(); thread.join()
        self.assertEqual(seen[0], self.rec(40))                    # the websocket / other threads are never blocked by an inquiry
        self.assertEqual(self.calls, [])
        latest.tid = None
        self.assertEqual(latest.get("A"), self.rec(40))

    def test_inquiry_error_never_breaks_the_scan(self):
        def boom(*a):
            raise RuntimeError("x")
        latest = audit.JitLatest({"A": self.rec(40)}, None)
        latest._verify = audit.make_verifier(self.runner, object(), self.folder, confirm=boom)
        latest.scan_start, latest.scan_id, latest.tid = START, 1, threading.get_ident()
        self.assertEqual(latest.get("A"), self.rec(40))


class History(Fixture):
    def test_write_is_capped_per_day_and_never_raises(self):
        self.assertTrue(audit.write(self.folder, "close_skip", {"code": "A"}))
        audit._STATE["bytes"]["close_skip_%s.jsonl" % dt.datetime.now(KST).strftime("%Y%m%d")] = audit.MAX_DAY_BYTES + 1
        self.assertFalse(audit.write(self.folder, "close_skip", {"code": "B"}))
        self.assertFalse(audit.write("\0bad", "x", {}))

    def test_skip_history_keeps_price_and_book(self):
        calls = []
        store = types.SimpleNamespace(record_scan_skip=lambda *a: calls.append(a))
        runner = types.SimpleNamespace(store=store, latest={"A": {"price": 100, "ts": "t"}}, focus={"A"},
                                       books=types.SimpleNamespace(snapshot=lambda code: {"ask": 101, "bid": 100, "age": 7.0}))
        audit._wrap_store(runner, self.folder)
        store.record_scan_skip("A", "에이", "LIVE", "STALE_TRADE_PRE_SCAN", {"trade_age_sec": 12.0})
        self.assertEqual(len(calls), 1)                            # the vendor still records its own row
        row = self.rows("close_skip")[0]
        self.assertEqual((row["code"], row["reason"], row["last_trade"]["price"], row["book"]["ask"], row["focus"]), ("A", "STALE_TRADE_PRE_SCAN", 100, 101, True))

    def test_gmo_rows_only_new_entry_related_events(self):
        state = {"audit": [{"time": "t1", "kind": "ENTRY_BLOCKED_STALE_0B", "code": "003380", "detail": "x"},
                           {"time": "t2", "kind": "WIDE_RANK", "code": "", "detail": "y"},
                           {"time": "t3", "kind": "SIGNAL_ACCEPTED", "code": "267270", "detail": "z"}], "signals": []}
        seen = set()
        first = audit.gmo_rows(state, seen)
        self.assertEqual([r["event"] for r in first], ["ENTRY_BLOCKED_STALE_0B", "SIGNAL_ACCEPTED"])
        self.assertEqual(audit.gmo_rows(state, seen), [])           # nothing is written twice

    def test_history_folder_is_outside_the_guarded_tree(self):
        db = pathlib.Path(self.tmp.name) / "files" / "ARTITRADE_PHONE_MAIN_V070" / "stock" / "close" / "AT_CLOSE_PAPER.sqlite3"
        db.parent.mkdir(parents=True)
        db.write_text("x")
        folder = audit.audit_dir(db)
        self.assertEqual(folder.name, audit.DIR_NAME)
        self.assertNotIn("ARTITRADE_PHONE_MAIN_V070", folder.parts)


if __name__ == "__main__":
    unittest.main()
