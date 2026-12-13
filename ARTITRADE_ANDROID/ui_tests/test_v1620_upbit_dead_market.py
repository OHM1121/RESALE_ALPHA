"""1.6.2: one market that Upbit no longer lists (KRW-CPOOL, 2026-12-09) must not stop the batched public requests of the coin feed (no tick size -> no coin MA entry since 2026-12-10 19:26)."""
import sys
import types
import unittest
from pathlib import Path

PY = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
sys.path.insert(0, str(PY))
import upbit_dead_market_v162 as G  # noqa: E402

DEAD = "KRW-CPOOL"


class _Resp:
    def __init__(self, code):
        self.status_code = code


class _HTTPError(Exception):
    def __init__(self, code):
        super().__init__("HTTP %s" % code)
        self.response = _Resp(code)


def fake_module(watched=("KRW-ADA", DEAD), listed=("KRW-ADA", "KRW-BTC", "KRW-ETH")):
    calls = []

    class Client:
        def get(self, path, params=None):
            calls.append((path, (params or {}).get("markets")))
            if path == "/v1/ticker/all":
                return [{"market": "KRW-ADA"}]
            codes = str((params or {}).get("markets", "")).split(",")
            if DEAD in codes:
                raise _HTTPError(404)
            if path == "/v1/orderbook/instruments":
                return [{"market": c, "tick_size": "1"} for c in codes]
            return [{"market": c} for c in codes]

        listed_now = list(listed)

        def market_list(self):
            return [{"market": m} for m in self.listed_now] + [{"market": "BTC-ETH"}]

        def instrument_ticks(self, codes):                       # the vendor body: chunks of 40, results of ALL chunks or an exception
            out = {}
            for i in range(0, len(codes), 40):
                for row in self.get("/v1/orderbook/instruments", {"markets": ",".join(codes[i:i + 40])}):
                    out[row["market"]] = row["tick_size"]
            return out

    class Runner:
        def _both_watched_codes(self):
            return sorted(watched)

    mod = types.SimpleNamespace(UpbitPublicClient=Client, UpbitPaperRunner=Runner)
    return mod, calls


class DeadMarket(unittest.TestCase):
    def setUp(self):
        G.reset_for_test()

    def test_the_vendor_failure_is_reproduced_without_the_guard(self):
        mod, _calls = fake_module()
        with self.assertRaises(_HTTPError):
            mod.UpbitPublicClient().instrument_ticks(["KRW-ADA", "KRW-BTC", DEAD, "KRW-ETH"])

    def test_a_404_splits_the_batch_and_the_other_markets_still_answer(self):
        mod, calls = fake_module()
        self.assertTrue(G.install(mod))
        self.assertFalse(G.install(mod))                                      # idempotent
        out = mod.UpbitPublicClient().instrument_ticks(["KRW-ADA", "KRW-BTC", DEAD, "KRW-ETH"])
        self.assertEqual(sorted(out), ["KRW-ADA", "KRW-BTC", "KRW-ETH"])
        self.assertIn(DEAD, G.dead_markets())
        n = len(calls)
        mod.UpbitPublicClient().instrument_ticks(["KRW-ADA", DEAD])
        self.assertEqual(len(calls) - n, 1, "a market found dead is not asked for again")
        self.assertEqual(calls[-1][1], "KRW-ADA")

    def test_other_errors_are_raised_as_before_and_other_paths_are_untouched(self):
        mod, _calls = fake_module()
        G.install(mod)

        class Boom(Exception):
            response = _Resp(500)

        def failing(_p):
            raise Boom()
        with self.assertRaises(Boom):
            G.split_get(failing, {"count": 15}, ["KRW-ADA", "KRW-BTC"])
        self.assertEqual(mod.UpbitPublicClient().get("/v1/ticker/all"), [{"market": "KRW-ADA"}])

    def test_a_single_dead_market_alone_returns_an_empty_list(self):
        mod, _calls = fake_module()
        G.install(mod)
        self.assertEqual(mod.UpbitPublicClient().get("/v1/orderbook", {"markets": DEAD, "count": 15}), [])

    def test_the_tracked_list_loses_a_market_that_upbit_does_not_list(self):
        mod, _calls = fake_module(watched=("KRW-ADA", "KRW-BTC", DEAD, "KRW-ZZZ"))
        G.install(mod)
        self.assertEqual(mod.UpbitPaperRunner()._both_watched_codes(), ["KRW-ADA", "KRW-BTC", DEAD, "KRW-ZZZ"])   # the list of listed markets is not known yet
        mod.UpbitPublicClient().market_list()
        self.assertEqual(mod.UpbitPaperRunner()._both_watched_codes(), ["KRW-ADA", "KRW-BTC"])
        self.assertFalse(G.usable(DEAD))
        self.assertTrue(G.usable("BTC-ETH"))                                  # only KRW markets are judged by the list

    def test_a_market_that_is_listed_again_is_alive_again(self):
        mod, _calls = fake_module()
        G.install(mod)
        mod.UpbitPublicClient().get("/v1/orderbook", {"markets": DEAD})
        self.assertIn(DEAD, G.dead_markets())
        mod.UpbitPublicClient.listed_now.append(DEAD)                          # a later answer of Upbit lists it again
        mod.UpbitPublicClient().market_list()
        self.assertNotIn(DEAD, G.dead_markets())
        self.assertTrue(G.usable(DEAD))


class Safeguards(unittest.TestCase):
    def setUp(self):
        G.reset_for_test()

    def test_urllib_and_wrapped_404_are_recognised(self):
        import urllib.error
        e1 = urllib.error.HTTPError("u", 404, "nf", {}, None)
        self.assertTrue(G.is_404(e1))
        self.assertFalse(G.is_404(urllib.error.HTTPError("u", 500, "x", {}, None)))
        try:
            try:
                raise e1
            except Exception as inner:
                raise RuntimeError("FetchError: wrapper") from inner
        except RuntimeError as wrapped:
            self.assertTrue(G.is_404(wrapped))

    def test_a_listed_market_that_answers_404_is_never_declared_dead(self):
        mod, _calls = fake_module()
        G.install(mod)
        mod.UpbitPublicClient().market_list()                                  # KRW-ADA / BTC / ETH are listed
        with self.assertRaises(_HTTPError):
            G.split_get(lambda p: (_ for _ in ()).throw(_HTTPError(404)), {}, ["KRW-ADA"])
        self.assertNotIn("KRW-ADA", G.dead_markets())

    def test_a_batch_that_keeps_failing_stops_after_the_budget(self):
        n = []

        def always(_p):
            n.append(1)
            raise _HTTPError(404)
        codes = ["KRW-%d" % i for i in range(60)]                              # unknown list: the split may go down to single markets
        with self.assertRaises(_HTTPError):
            G.split_get(always, {}, codes)
        self.assertLessEqual(len(n), G.MAX_CALLS + 1)

    def test_fetch_batched_for_the_repo_readers(self):
        urls = []

        def get_json(url):
            urls.append(url)
            m = url.split("markets=")[1].split("&")[0].replace("%2C", ",").split(",")
            if DEAD in m:
                raise _HTTPError(404)
            return [{"market": x, "trade_price": 1} for x in m]
        out = G.fetch_batched(get_json, "https://x/v1/ticker", ["KRW-ADA", DEAD, "KRW-BTC"], 100)
        self.assertEqual(sorted(r["market"] for r in out), ["KRW-ADA", "KRW-BTC"])
        self.assertIn(DEAD, G.dead_markets())

    def test_the_repo_readers_use_it(self):
        for name, needle in (("swap_v133.py", "_dead.fetch_batched(_get, UPBIT + \"/v1/ticker\", longs, 100)"),
                             ("market_panic_v159.py", "_dead.fetch_batched(_get, UPBIT + \"/v1/ticker\", list(markets), 100)")):
            self.assertIn(needle, (PY / name).read_text("utf8"), name)


class Wiring(unittest.TestCase):
    def test_the_runtime_installs_it_and_writes_the_status_file(self):
        rt = (PY / "android_runtime_v078.py").read_text("utf8")
        self.assertIn("import upbit_dead_market_v162 as _upbit_dead_v162", rt)
        self.assertIn("_upbit_dead_v162.install()", rt)
        self.assertIn("_ud_cfg.configure(root)", rt)


if __name__ == "__main__":
    unittest.main()
