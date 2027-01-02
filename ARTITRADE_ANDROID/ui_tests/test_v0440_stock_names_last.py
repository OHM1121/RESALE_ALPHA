"""0.4.4: no stock row reaches the screen with its ticker code when the name is known - also the rows attached after the name step (stock MarketTrend)."""
import json, os, tempfile, time, unittest
import display_names_v170 as DN


class Api:
    def __init__(self, pages=None, fail=False): self.calls, self.fail, self.pages = [], fail, pages or {}
    def post(self, api, path, body, cont="N", key=""):
        self.calls.append((api, body["mrkt_tp"], key))
        if self.fail: raise RuntimeError("down")
        return self.pages[(body["mrkt_tp"], key)]


PAGES = {("0", ""): {"list": [{"code": "005930", "name": "삼성전자"}], "_page_cont_yn": "Y", "_page_next_key": "k"},
         ("0", "k"): {"list": [{"code": "008830", "name": "대동기어"}]}, ("10", ""): {"list": [{"code": "359410", "name": "가나다"}]},
         ("8", ""): {"list": [{"code": "069500", "name": "KODEX 200"}, {"code": "0126Z0", "name": "새코드"}]}}


class NamesLast(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.root = self.dir.name; self.reset()
        DN._NAMES.clear(); DN._STATE.update(loaded=True, last_try=10 ** 12)
    def tearDown(self): self.reset(); self.dir.cleanup()
    def reset(self):
        DN._SNAMES.clear(); DN._SSTATE.update(loaded=False, official={}, day="", last_try=0.0, thread=None, error="")

    def test_trend_fills_waits_and_sections_outside_stock_get_the_name(self):
        raw = json.dumps({"stock": {"trend": {"ledger": {"positions": [{"code": "032190", "name": "다우데이타"}], "executions": [{"code": "032190", "symbol": "032190", "market": "KRX"}],
                                                         "pending": [{"code": "032190", "name": "032190"}]}}},
                          "entry_failure_audit": {"stock": [{"code": "032190"}]}, "post": {"stock": {"cases": [{"symbol": "032190"}]}}})
        out = json.loads(DN.finish(raw, self.root)); led = out["stock"]["trend"]["ledger"]
        for row in (led["executions"][0], led["pending"][0], out["entry_failure_audit"]["stock"][0], out["post"]["stock"]["cases"][0]):
            self.assertEqual(row["name"], "다우데이타")
        self.assertEqual(led["executions"][0]["code"], "032190")

    def test_coin_rows_and_words_of_six_letters_are_not_stocks(self):
        DN._SNAMES["032190"] = "다우데이타"; DN._SSTATE["loaded"] = True
        raw = json.dumps({"coin": {"x": [{"symbol": "032190"}]}, "s": [{"symbol": "KOSDAQ"}]})
        out = json.loads(DN.finish(raw, self.root))
        self.assertNotIn("name", out["coin"]["x"][0]); self.assertNotIn("name", out["s"][0])

    def test_official_list_is_read_over_every_page_and_kept_on_disk(self):
        api = Api(PAGES); self.assertEqual(DN.fetch_official(api.post, self.root, "2027-01-02"), 5); self.assertEqual(len(api.calls), 4)
        self.reset(); out = json.loads(DN.finish(json.dumps({"stock": {"r": [{"code": "069500"}, {"code": "0126Z0", "name": "0126Z0"}, {"code": "999999"}]}}), self.root))
        self.assertEqual([r.get("name") for r in out["stock"]["r"]], ["KODEX 200", "새코드", None])

    def test_a_failed_list_changes_nothing_and_the_screen_still_gets_its_records(self):
        api = Api(fail=True); raw = json.dumps({"stock": {"r": [{"code": "069500"}]}})
        self.assertEqual(json.loads(DN.finish(raw, self.root, api)), json.loads(raw)); DN._SSTATE["thread"].join(5)
        self.assertIn("RuntimeError", DN._SSTATE["error"]); self.assertFalse(os.path.exists(DN._opath(self.root)))
        DN.finish(raw, self.root, api); self.assertEqual(len(api.calls), 1)          # not asked again within the retry time

    def test_daily_refresh_stays_out_of_the_trading_hours(self):
        t = lambda h, m: time.struct_time((2027, 1, 4, h, m, 0, 0, 4, 0))
        self.assertTrue(DN._official_due(t(10, 0)))                                     # no list at all
        DN._SSTATE.update(official={"005930": "삼성전자"}, day="2027-01-03")
        self.assertFalse(DN._official_due(t(8, 30))); self.assertFalse(DN._official_due(t(15, 39))); self.assertTrue(DN._official_due(t(15, 40))); self.assertTrue(DN._official_due(t(7, 0)))
        DN._SSTATE["day"] = "2027-01-04"; self.assertFalse(DN._official_due(t(16, 0)))

    def test_bad_input_is_returned_as_it_came(self):
        for raw in ("{}", "not json"): self.assertEqual(DN.finish(raw, self.root), raw)


class BridgeUsesIt(unittest.TestCase):
    def test_the_screen_entry_point_names_rows_attached_later(self):
        import android_runtime_v078 as rt
        with tempfile.TemporaryDirectory() as root:
            DN._SNAMES.clear(); DN._SSTATE.update(loaded=True, official={"032190": "다우데이타"}, day="", last_try=10 ** 12)
            old, core = rt._hub_records_ui_tree_v104, getattr(rt._core, "_RUNTIME", None)
            try:
                rt._hub_records_ui_tree_v104 = lambda: json.dumps({"stock": {"trend": {"ledger": {"executions": [{"code": "032190"}]}}}})
                rt._core._RUNTIME = type("R", (), {"root": root, "stock_runner": None})()
                self.assertEqual(json.loads(rt.hub_records_ui())["stock"]["trend"]["ledger"]["executions"][0]["name"], "다우데이타")
            finally:
                rt._hub_records_ui_tree_v104 = old; rt._core._RUNTIME = core; DN._SSTATE.update(loaded=False, official={})


if __name__ == "__main__": unittest.main()
