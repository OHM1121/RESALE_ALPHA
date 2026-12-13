"""1.6.6 (#296): the stock MA scan keeps the MA lock only for ONE short write transaction (vendor `scan_completed` held it for the whole scan,
which froze the realtime ticks and the engine heartbeat: 12-11 15:03 / 15:05 / 18:15 / 18:17 error export)."""
import pathlib, random, sqlite3, sys, tempfile, threading, time, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "app/src/main/python"))
import d_storage
import stock_ma_engine as eng
import stock_ma_scan_fast_v166 as fast

TF, WHEN = "30m", "20261211143000"


def build(seed, n=40):
    rnd = random.Random(seed)
    root = pathlib.Path(tempfile.mkdtemp())
    store = d_storage.DStore(root / "stock")
    names, rows = {}, []
    for i in range(n):
        code = "%06d" % (100000 + i)
        names[code] = ("KOSDAQ", "N%d" % i)
        p = 20000 + i * 50
        series = []
        for k in range(160):
            o = p
            drift = -.012 if k > 130 else rnd.uniform(-.01, .012)
            p = max(1000, int(p * (1 + drift)))
            series.append([o, int(max(o, p) * 1.004), int(min(o, p) * .996), p, rnd.randint(1000, 9000)])
        if i % 2 == 0:   # a qualifying reference bar: deep wick, close near the high, volume surge
            o = series[-2][3]; cl = int(o * .985)
            series[-1] = [o, int(cl * 1.003), int(o * .90), cl, 60000]
        for k, (o, h, l, c, v) in enumerate(series):
            ts = WHEN if k == 159 else "%014d" % (20261100000000 + k * 100)
            rows.append((code, "KOSDAQ", TF, ts, o, h, l, c, v, "t"))
    with store.connect() as c:
        c.executemany("INSERT OR REPLACE INTO bars(code,market,frame,ts,open,high,low,close,volume,source) VALUES(?,?,?,?,?,?,?,?,?,?)", rows)
    return root, store, names


def dump(svc):
    c = sqlite3.connect(svc.db)
    return (c.execute("SELECT tf,code,ref_ts,verdict FROM research ORDER BY code").fetchall(),
            c.execute("SELECT tf,code,name,market,ref_ts,limit_price,target,score,special,low,close_price,high,bodytop,recovery1,first_fraction FROM candidates ORDER BY code").fetchall())


class FastScan(unittest.TestCase):
    def test_same_rows_as_the_vendor_scan(self):
        out = []
        for impl in (eng.StockMAService.scan_completed, fast.fast_scan_completed):
            root, store, names = build(5)
            svc = eng.StockMAService(root / "ma", store)
            impl(svc, {TF: WHEN}, names)
            out.append(dump(svc))
        self.assertEqual(len(out[0][0]), 40)
        self.assertGreater(len(out[0][1]), 5)          # candidates exist: the insert path is compared too
        self.assertEqual(out[0], out[1])

    def test_candidate_cap_still_applies(self):
        root, store, names = build(5)
        svc = eng.StockMAService(root / "ma", store)
        with sqlite3.connect(svc.db) as c:
            c.execute("UPDATE accounts SET max_positions=0 WHERE tf=?", (TF,))
        fast.fast_scan_completed(svc, {TF: WHEN}, names)
        research, cands = dump(svc)
        self.assertEqual(len(research), 40)
        self.assertEqual(cands, [])

    def test_lock_is_free_while_the_scan_computes(self):
        root, store, names = build(5)
        svc = eng.StockMAService(root / "ma", store)
        original = eng.ma_reference_decision
        free = []

        # probe without leaking the lock: acquire/release inside the helper thread
        def slow2(records, tf, when):
            ok = []
            def probe():
                if svc.lock.acquire(timeout=0.2):
                    ok.append(True); svc.lock.release()
            t = threading.Thread(target=probe); t.start(); t.join()
            free.append(bool(ok))
            return original(records, tf, when)

        eng.ma_reference_decision = slow2
        try:
            fast.fast_scan_completed(svc, {TF: WHEN}, names)
        finally:
            eng.ma_reference_decision = original
        self.assertEqual(len(free), 40)
        self.assertTrue(all(free), "MA lock must be free while the bars are read and evaluated")

    def test_install_is_idempotent_and_keeps_the_original(self):
        original = eng.StockMAService.scan_completed
        try:
            first = fast.install(eng)
            second = fast.install(eng)
            self.assertTrue(first or getattr(original, "_v166", False))
            self.assertFalse(second)
            self.assertTrue(getattr(eng.StockMAService.scan_completed, "_v166", False))
            self.assertTrue(hasattr(eng.StockMAService, "_v166_original"))
        finally:
            eng.StockMAService.scan_completed = getattr(eng.StockMAService, "_v166_original", original)
            if hasattr(eng.StockMAService, "_v166_original"):
                del eng.StockMAService._v166_original
            fast.fast_scan_completed._v166 = False

    def test_wired_before_the_marketrend_gate_wraps_the_method(self):
        text = (pathlib.Path(__file__).resolve().parents[1] / "app/src/main/python/market_trend_runtime_v043.py").read_text()
        self.assertLess(text.index("_fast166.install(stock_ma_engine)"), text.index("ma_scan=stock_ma_engine.StockMAService.scan_completed"))


if __name__ == "__main__":
    unittest.main()
