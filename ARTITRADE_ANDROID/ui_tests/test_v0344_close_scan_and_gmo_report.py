"""0.3.44 (GEM 20261223_001): the real close-betting runner on a virtual clock, supply-demand reject counts, state save under a Windows reader.
Synthetic symbols and prices only; no broker, no network. Run: python test_v0344_close_scan_and_gmo_report.py"""
import datetime as dt
import gzip
import json
import os
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
_TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["ARTITRADE_PC_HOME"] = os.environ["LOCALAPPDATA"] = _TMP.name      # the vendor store copies an older ledger it finds under LOCALAPPDATA
sys.path[:0] = [str(HERE.parent / "app/src/main/python"), str(REPO / "ARTITRADE_PC")]
from artitrade_pc import core  # noqa: E402

sys.path.insert(0, str(core.prepare_core()))
import at_close_cache  # noqa: E402
import at_close_runner as acr  # noqa: E402
import at_close_store as acs  # noqa: E402
import close_scan_speed_v0344 as speed  # noqa: E402
import gmo_scan_report_v0344 as report  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NATIVE_SAVE = at_close_cache.AtCloseCache.save
NATIVE_PERSIST = acs.AtCloseStore.persist_research_bars
NATIVE_CACHED = acr.AtCloseRunner._cached
NATIVE_REFRESH = acr.AtCloseRunner._refresh_universe
OBSERVED_SAVE_SECONDS = 33.7      # median pause per save on 2026-12-23 (owner ledger)
INQUIRY_SECONDS = 0.6             # 0.4 s shared pace + answer


def tearDownModule():
    import gc
    gc.collect()                                                 # the vendor leaves its sqlite connections to the collector; Windows cannot delete open files
    _TMP.cleanup()


class Clock:
    def __init__(self, hhmmss):
        self.now = dt.datetime.strptime("20261223" + hhmmss, "%Y%m%d%H%M%S").replace(tzinfo=KST)
        self.mono = 1000.0

    def add(self, seconds):
        self.now += dt.timedelta(seconds=seconds)
        self.mono += seconds


def bars(clock, minutes):
    out = []
    count = 900 if minutes else 600
    for i in range(count):
        moment = clock.now - (dt.timedelta(minutes=3 * (count - 1 - i)) if minutes else dt.timedelta(days=count - 1 - i))
        out.append({"ts": moment.strftime("%Y%m%d%H%M00" if minutes else "%Y%m%d"), "open": 1000, "high": 1020, "low": 990, "close": 1010, "volume": 100})
    return out


class FakeApi:
    def __init__(self, clock):
        self.clock, self.calls = clock, []

    def _call(self, name, code):
        self.clock.add(INQUIRY_SECONDS)
        self.calls.append((name, code))

    def daily_bars(self, code):
        self._call("daily", code)
        return bars(self.clock, 0)

    def minute_bars(self, code, minutes=3):
        self._call("m3", code)
        return bars(self.clock, minutes)

    def fundamentals(self, code):
        self._call("cap", code)
        return {"market_cap_krw": 2_000_000_000_000}


class LiveDict(dict):
    """Every stock trades all the time: its record carries the current moment."""

    def __init__(self, clock, codes):
        super().__init__({c: 1 for c in codes})
        self.clock = clock

    def get(self, code, default=None):
        return {"price": 1010, "volume": 5, "ts": self.clock.now.isoformat(timespec="seconds")} if code in self else default


class CloseWindow(unittest.TestCase):
    def setUp(self):
        self.saved = (acr.now_kst, acs.now_kst, acr.time, acr.close_top_by_market)

    def tearDown(self):
        acr.now_kst, acs.now_kst, acr.time, acr.close_top_by_market = self.saved
        at_close_cache.AtCloseCache.save, acs.AtCloseStore.persist_research_bars = NATIVE_SAVE, NATIVE_PERSIST
        acr.AtCloseRunner._cached, acr.AtCloseRunner._refresh_universe = NATIVE_CACHED, NATIVE_REFRESH
        speed._INSTALLED = False
        speed._clock = lambda: dt.datetime.now(KST).strftime("%H%M")

    def make(self, start, fixed):
        clock = Clock(start)
        acr.now_kst = acs.now_kst = lambda: clock.now
        acr.time = types.SimpleNamespace(monotonic=lambda: clock.mono, time=lambda: clock.now.timestamp(), sleep=clock.add)
        root = Path(tempfile.mkdtemp(dir=_TMP.name))
        runner = acr.AtCloseRunner(acs.AtCloseStore(root))
        runner.universe = {("%06d" % (i + 1)): {"code": "%06d" % (i + 1), "name": "S%d" % i, "market": "KOSPI" if i < 50 else "KOSDAQ", "rank": i % 50 + 1,
                                                "price": 1010, "change_pct": 1.0, "trading_value_krw": 10 ** 10 - i, "volume": 1000} for i in range(100)}
        native_top = self.saved[3]
        acr.close_top_by_market = lambda universe, per_market=40: native_top(universe, 50)      # universe_widen_v153
        runner.api = FakeApi(clock)
        runner.latest = LiveDict(clock, runner.universe)
        runner.market_data_safe = True
        fresh = {"ask": 1011, "bid": 1010, "ask_qty": 100, "bid_qty": 100, "age": 0.5, "suspicious_bid": False, "heavy_ask": False, "median_ask_qty": 100,
                 "median_bid_qty": 100, "ask_vs_median_ratio": 1, "bid_vs_median_ratio": 1}
        close = clock.now.replace(hour=15, minute=20, second=0)                                  # the runner accepts no book from 15:20:00
        runner.books.snapshot = lambda code: dict(fresh, age=max(0.5, (clock.now - close).total_seconds()))
        speed._clock = lambda: clock.now.strftime("%H%M")
        if fixed:
            speed.install()
            self.assertIs(at_close_cache.AtCloseCache.save, speed.deferred_save)
        else:
            at_close_cache.AtCloseCache.save = lambda cache: clock.add(OBSERVED_SAVE_SECONDS)     # the measured cost of the vendor save
        return clock, runner

    @staticmethod
    def run_scan_loop(clock, runner):
        """The condition of the vendor `_maintenance_loop`."""
        while clock.now.strftime("%H%M") < "1520":
            runner._scan_once()
            clock.add(10)

    @staticmethod
    def judged(runner, start, stop):
        with runner.store.connect() as db:
            rows = db.execute("SELECT ts,code,reason_json FROM research_candidates").fetchall()
        return [(r["code"], json.loads(r["reason_json"])) for r in rows if start <= r["ts"][11:16] < stop]

    def test_before_only_a_few_stocks_are_judged_and_the_rest_after_1520_without_a_book(self):
        clock, runner = self.make("151500", fixed=False)
        self.run_scan_loop(clock, runner)
        self.assertLessEqual(len({c for c, _ in self.judged(runner, "15:15", "15:20")}), 5)
        late = self.judged(runner, "15:20", "15:59")
        self.assertTrue(late)
        self.assertTrue(all("NO_FRESH_ORDERBOOK" in reasons for _, reasons in late))

    def test_after_every_candidate_is_judged_between_1515_and_1520_with_a_fresh_book(self):
        clock, runner = self.make("145500", fixed=True)
        self.assertEqual(speed.warm_up(runner, lambda: clock.now.strftime("%H%M")), 100)
        clock.now = clock.now.replace(hour=15, minute=15, second=0)
        clock.mono += 900
        runner.api.calls.clear()
        self.run_scan_loop(clock, runner)
        rows = self.judged(runner, "15:15", "15:20")
        self.assertEqual(len({c for c, _ in rows}), 100)
        self.assertFalse([c for c, reasons in rows if "NO_FRESH_ORDERBOOK" in reasons])
        self.assertEqual({name for name, _ in runner.api.calls}, {"m3"})                          # daily bars and market cap were read ahead

    def test_no_scan_and_no_new_signal_from_1520(self):
        clock, runner = self.make("152000", fixed=True)
        runner._scan_once()
        self.assertEqual(self.judged(runner, "15:00", "15:59"), [])
        self.assertEqual(runner.api.calls, [])
        with runner.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0)

    def test_unsafe_market_data_still_blocks_the_scan(self):
        _clock, runner = self.make("151600", fixed=True)
        runner.market_data_safe = False
        runner._scan_once()
        self.assertEqual(runner.api.calls, [])


class CacheAndBars(unittest.TestCase):
    def test_written_file_is_read_back_by_the_vendor_loader(self):
        root = Path(tempfile.mkdtemp(dir=_TMP.name))
        cache = at_close_cache.AtCloseCache(root)
        cache.obj["daily"] = {"000001": {"saved_at": 1.0, "bars": [{"ts": "20261223", "close": 1}]}, "000002": {"saved_at": 2.0, "bars": []}}
        cache.set_universe({"000001": {"name": "가"}}, {"KOSPI": 1.0})
        self.assertTrue(speed.write_cache(cache))
        self.assertEqual(at_close_cache.AtCloseCache(root).obj["daily"], cache.obj["daily"])
        with gzip.open(cache.path, "rt", encoding="utf-8") as f:
            self.assertEqual(json.load(f)["universe"]["items"], {"000001": {"name": "가"}})
        self.assertEqual(list(root.glob("at_close_preload_*")), [])

    def test_only_new_or_changed_bars_reach_the_table(self):
        got = []
        persist = speed.make_persist(lambda self, code, frame, rows, source: got.append([r["ts"] for r in rows]))
        store = types.SimpleNamespace()
        first = [{"ts": "1", "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}, {"ts": "2", "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
        persist(store, "A", "3m", first)
        persist(store, "A", "3m", first)
        persist(store, "A", "3m", [first[0], dict(first[1], close=2)])
        self.assertEqual(got, [["1", "2"], ["2"]])

    def test_a_failed_write_is_tried_again(self):
        calls = []

        def native(self, code, frame, rows, source):
            calls.append(len(rows))
            if len(calls) == 1:
                raise sqlite3.OperationalError("locked")
        persist = speed.make_persist(native)
        store, row = types.SimpleNamespace(), [{"ts": "1", "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
        with self.assertRaises(sqlite3.OperationalError):
            persist(store, "A", "3m", row)
        persist(store, "A", "3m", row)
        self.assertEqual(calls, [1, 1])


class BookAtEvaluation(unittest.TestCase):
    def make(self, answer):
        clock = dt.datetime.now(KST)
        books = acr.BookTracker()
        books.update("000001", 1011, 1010, 10, 10, clock - dt.timedelta(seconds=8))

        class Latest(dict):
            tid, scan_id = threading.get_ident(), 7
        runner = types.SimpleNamespace(books=books, latest=Latest({"000001": {"price": 1010}}), api="CLOSE_API")
        asked = []

        def confirm(source, code, price, token, now):
            asked.append((source.api, code, price))
            return answer
        speed.ensure_book_check(runner, speed.QuoteSource(runner, types.SimpleNamespace(api="STOCK_API")), confirm)
        return runner, asked

    def test_old_book_is_read_once_with_the_close_client(self):
        runner, asked = self.make({"ask": 1012, "bid": 1010, "ask_qty": 5, "bid_qty": 5, "at": dt.datetime.now(KST)})
        self.assertLess(runner.books.snapshot("000001")["age"], 1)
        runner.books.snapshot("000001")
        self.assertEqual(asked, [("CLOSE_API", "000001", 1010)])

    def test_unproven_book_stays_old_and_other_threads_never_ask(self):
        runner, asked = self.make(None)
        self.assertGreater(runner.books.snapshot("000001")["age"], 3)
        self.assertEqual(len(asked), 1)
        runner.latest.tid = -1
        runner.books.snapshot("000001")
        self.assertEqual(len(asked), 1)

    def test_close_client_allows_the_book_inquiry_and_the_stock_client_refuses_it(self):
        core_dir = Path(acr.__file__).parent
        self.assertIn("('ka10004','/api/dostk/mrkcond')", (core_dir / "at_close_api.py").read_text("utf8"))
        allowed = (core_dir / "d_live.py").read_text("utf8").split("allowed = {", 1)[1].split("if (api_id,path)", 1)[0]
        self.assertNotIn("ka10004", allowed)


def scan_db(path=":memory:"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE gmo_scan(trade_date TEXT,code TEXT,status TEXT,detail TEXT,checked_at TEXT,selection_version TEXT,PRIMARY KEY(trade_date,code))")
    db.execute("CREATE TABLE gmo_flow(code TEXT,trade_date TEXT,personal INTEGER,foreign_net INTEGER,institution INTEGER,PRIMARY KEY(code,trade_date))")
    return db


class RejectCounts(unittest.TestCase):
    ROWS = [("NO_3PARTY_CANDIDATE", (0, 0, 0), "no_flow_published"), ("NO_3PARTY_CANDIDATE", (5, 1, 1), "individual_not_net_selling"),
            ("NO_3PARTY_CANDIDATE", (-5, 0, 5), "foreign_not_net_buying"), ("NO_3PARTY_CANDIDATE", (-5, 5, 0), "institution_not_net_buying"),
            ("D-day closing price must decline", (-5, 2, 3), "price_not_down"), ("individual sell multiplier below 2.5x", (-5, 2, 3), "sell_multiple_below_2_5"),
            ("previous price growth veto", (-5, 2, 3), "prior_rise_too_high"), ("need at least 5 PRE-D individual net selling days", (-5, 2, 3), "short_flow_history"),
            ("OUTSIDE_D_CLOSE_UNIVERSE_V0320", (-5, 2, 3), "outside_d_close_ranking"), ("SIGNAL_ACCEPTED", (-5, 2, 3), None)]

    def test_every_stock_is_counted_once(self):
        db = scan_db()
        for i, (detail, flow, _step) in enumerate(self.ROWS):
            db.execute("INSERT INTO gmo_scan VALUES('20261223',?,'COMPLETE',?,'','')", (str(i), detail))
            db.execute("INSERT INTO gmo_flow VALUES(?,'20261223',?,?,?)", (str(i), *flow))
        db.execute("INSERT INTO gmo_scan VALUES('20261223','x','INCOMPLETE','timeout','','')")
        out = report.reject_counts(db)
        self.assertEqual((out["scanned"], out["accepted"]), (11, 1))
        self.assertEqual(sum(out["reject_counts_by_reason"].values()) + out["accepted"], out["scanned"])
        for _detail, _flow, step in self.ROWS:
            if step:
                self.assertEqual(out["reject_counts_by_reason"][step], 1, step)
        self.assertEqual(out["reject_counts_by_reason"]["incomplete"], 1)

    def test_empty_history_gives_none(self):
        self.assertIsNone(report.reject_counts(scan_db()))

    def test_summary_is_logged_once_per_finished_scan(self):
        path = str(Path(tempfile.mkdtemp(dir=_TMP.name)) / "r.sqlite3")
        db = scan_db(path)
        db.execute("INSERT INTO gmo_scan VALUES('20261223','1','COMPLETE','SIGNAL_ACCEPTED','','')")
        db.commit()
        db.close()
        logs = []

        def connect():
            c = sqlite3.connect(path)
            c.row_factory = sqlite3.Row
            return c
        svc = types.SimpleNamespace(last_scan="", _db=connect, _log=lambda *a: logs.append(a))
        report.summary_for(svc)
        self.assertEqual(logs, [])
        svc.last_scan = "2026-12-23 1/1 verified, gaps=0"
        report.summary_for(svc)
        report.summary_for(svc)
        self.assertEqual([x[0] for x in logs], [report.LOG_KIND])


class StateSave(unittest.TestCase):
    def service(self):
        path = Path(tempfile.mkdtemp(dir=_TMP.name)) / "state.json"
        path.write_text("old", encoding="utf-8")
        return types.SimpleNamespace(state_path=path, _last_save=-100.0, engine=types.SimpleNamespace(export_state=lambda: "new"))

    def test_a_short_reader_does_not_lose_the_save(self):
        svc = self.service()
        reader = open(svc.state_path, encoding="utf-8")                 # on Windows this makes os.replace fail with WinError 5
        threading.Timer(0.05, reader.close).start()
        report.persist(svc)
        self.assertEqual(svc.state_path.read_text("utf-8"), "new")

    def test_blocked_periodic_save_is_repeated_and_forced_save_raises(self):
        svc, real = self.service(), report.replace_with_retry

        def blocked(*_a, **_k):
            raise PermissionError(13, "blocked")
        report.replace_with_retry = blocked
        try:
            report.persist(svc)                                         # the tick worker goes on
            self.assertEqual((svc._last_save, svc.state_path.read_text("utf-8")), (-100.0, "old"))
            with self.assertRaises(PermissionError):
                report.persist(svc, True)
        finally:
            report.replace_with_retry = real
        report.persist(svc)
        self.assertEqual(svc.state_path.read_text("utf-8"), "new")

    def test_retry_is_bounded(self):
        waits, tries = [], []

        def replace(*_a):
            tries.append(1)
            raise PermissionError(13, "x")
        with self.assertRaises(PermissionError):
            report.replace_with_retry("a", "b", replace, waits.append)
        self.assertEqual(len(tries), len(report.RETRY_DELAYS) + 1)
        self.assertLess(sum(waits), 0.4)

    def test_parallel_saves_do_not_share_the_temporary_file(self):
        svc, errors = self.service(), []

        def work():
            try:
                report.persist(svc, True)
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=work) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])


class UnpublishedFlow(unittest.TestCase):
    def test_zero_answer_is_asked_again_then_replaced_or_accepted(self):
        path = str(Path(tempfile.mkdtemp(dir=_TMP.name)) / "f.sqlite3")
        scan_db(path).close()
        answers = [(0, 0, 0), (-9, 4, 5)]

        def native(self, api, code, day):
            value = answers.pop(0) if len(answers) > 1 else answers[0]
            with self._db() as db:
                db.execute("INSERT OR IGNORE INTO gmo_flow VALUES(?,?,?,?,?)", (code, "20261224", *value))
            return {"20261224": value}
        svc, flow = types.SimpleNamespace(_db=lambda: sqlite3.connect(path)), report.make_flow(native)
        with self.assertRaises(ValueError):
            flow(svc, None, "009540", "2026-12-24")
        self.assertEqual(flow(svc, None, "009540", "2026-12-24")["20261224"], (-9, 4, 5))
        self.assertEqual(sqlite3.connect(path).execute("SELECT personal,foreign_net,institution FROM gmo_flow").fetchall(), [(-9, 4, 5)])
        answers[:] = [(0, 0, 0)]
        for _ in range(report.RETRY_ZERO):
            with self.assertRaises(ValueError):
                flow(svc, None, "069500", "2026-12-24")
        self.assertEqual(flow(svc, None, "069500", "2026-12-24")["20261224"], (0, 0, 0))


class Wiring(unittest.TestCase):
    def test_vendor_service_accepts_the_overlay(self):
        import d_gmo_runtime as g
        report.install()
        self.assertIs(g.GMOService._persist, report.persist)
        svc = g.GMOService(tempfile.mkdtemp(dir=_TMP.name))
        svc._persist(True)
        self.assertTrue(svc.state_path.is_file())
        self.assertIn("scan_summary", svc.snapshot())

    def test_ledger_summary_receives_the_counts(self):
        from artitrade_pc import live_mirror
        scan = {"trade_date": "20261223", "scanned": 426, "accepted": 0, "reject_counts_by_reason": {"price_not_down": 72}}
        records = {"stock": {"at": {"ledger": {"gmo": {"scan_summary": scan, "last_scan": "2026-12-23 426/426 verified, gaps=0"}}}}}
        self.assertEqual(live_mirror._gmo_scan_summary(records)["reject_counts_by_reason"], {"price_not_down": 72})
        self.assertIsNone(live_mirror._gmo_scan_summary({}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
