"""0.3.33: news trading directive loader - file name, schema, NO_TRADE, idempotency. Run: python test_v0333_news_directive_loader.py"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app" / "src" / "main" / "python"))
import news_directive_loader as L  # noqa: E402

NAME = "20261218_021_FROM-GEM_TO-AG_PENDING_데일리_뉴스매매_지시서.json"


def order(**kw):
    o = {"code": "005930", "name": "삼성전자", "side": "BUY", "limit_price": 70000, "qty": 5, "stop_loss_pct": 2.0, "prev_close": 69000}
    o.update(kw)
    return o


def directive(**kw):
    d = {"date": "2026-12-18", "tier": "데일리", "decision": "TRADE", "orders": [order()]}
    d.update(kw)
    return d


class FileName(unittest.TestCase):
    def test_parse(self):
        m = L.parse_filename(NAME)
        self.assertEqual((m["date"], m["seq"], m["src"], m["dst"], m["status"], m["ext"]), ("20261218", "021", "GEM", "AG", "PENDING", "json"))
        self.assertEqual(m["tier_from_name"], "DAILY")
        self.assertTrue(m["is_news_directive"])
        self.assertEqual(m["directive_id"], "20261218_021")

    def test_other_files_are_not_news_directives(self):
        self.assertFalse(L.parse_filename("20261218_021_FROM-CC_TO-GEM_PENDING_뉴스매매_코드구현_보고.txt")["is_news_directive"])
        self.assertIsNone(L.parse_filename("random.txt"))

    def test_weekly_monthly_names(self):
        self.assertEqual(L.parse_filename("20261218_002_FROM-GEM_TO-AG_PENDING_주간_뉴스매매_지시서.md")["tier_from_name"], "WEEKLY")
        self.assertEqual(L.parse_filename("20261218_003_FROM-GEM_TO-AG_PENDING_월간_뉴스매매_지시서.md")["tier_from_name"], "MONTHLY")


class Schema(unittest.TestCase):
    def test_valid_trade(self):
        r = L.validate(directive(), NAME)
        self.assertEqual(r.status, L.NEW)
        self.assertTrue(r.tradable)
        d = r.directive
        self.assertEqual((d.tier, d.tag, len(d.orders), d.orders[0].code), ("DAILY", "뉴스매매 > 데일리", 1, "005930"))
        self.assertEqual(d.directive_id, "20261218_021")

    def test_every_error_listed(self):
        r = L.validate(directive(orders=[order(code="12", limit_price=0, stop_loss_pct=0), order(code="000660", side="SELL")]), NAME)
        self.assertEqual(r.status, L.INVALID)
        text = " ".join(r.errors)
        for k in ("orders[0].code", "limit_price", "stop_loss", "orders[1].side"):
            self.assertIn(k, text)

    def test_trade_without_orders_is_invalid(self):
        self.assertEqual(L.validate(directive(orders=[]), NAME).status, L.INVALID)

    def test_tier_mismatch_with_file_name(self):
        self.assertEqual(L.validate(directive(tier="WEEKLY"), NAME).status, L.INVALID)

    def test_tier_taken_from_name_when_missing(self):
        d = directive()
        del d["tier"]
        r = L.validate(d, NAME)
        self.assertEqual(r.directive.tier, "DAILY")

    def test_unsupported_schema_version(self):
        self.assertEqual(L.validate(directive(schema_version=9), NAME).status, L.INVALID)

    def test_duplicate_code_inside_one_directive(self):
        self.assertEqual(L.validate(directive(orders=[order(), order()]), NAME).status, L.INVALID)

    def test_stop_must_be_below_limit(self):
        self.assertEqual(L.validate(directive(orders=[order(stop_loss_price=70000, stop_loss_pct=0)]), NAME).status, L.INVALID)

    def test_comma_won_and_alphanumeric_code(self):
        r = L.validate(directive(orders=[order(code="0001A0", limit_price="70,000원")]), NAME)
        self.assertEqual(r.status, L.NEW)
        self.assertEqual(r.directive.orders[0].limit_price, 70000)


class NoTrade(unittest.TestCase):
    def test_no_trade(self):
        r = L.validate({"date": "2026-12-18", "tier": "DAILY", "decision": "NO_TRADE", "no_trade_reason": "근거 약함"}, NAME)
        self.assertEqual(r.status, L.NO_TRADE)
        self.assertFalse(r.tradable)
        self.assertEqual(r.directive.orders, [])

    def test_no_trade_ignores_orders(self):
        r = L.validate(directive(decision="NO_TRADE"), NAME)
        self.assertEqual((r.status, r.directive.orders), (L.NO_TRADE, []))
        self.assertTrue(r.warnings)

    def test_korean_alias(self):
        self.assertEqual(L.validate({"date": "2026-12-18", "tier": "데일리", "decision": "무거래"}, NAME).status, L.NO_TRADE)

    def test_markdown_header_no_trade(self):
        obj, err = L.parse_text("# 지시서\n\n- decision: NO_TRADE\n- tier: 데일리\n- date: 2026-12-18\n", "md")
        self.assertEqual(err, "")
        self.assertEqual(L.validate(obj, NAME.replace(".json", ".md")).status, L.NO_TRADE)

    def test_the_word_no_trade_in_prose_is_not_a_decision(self):
        obj, err = L.parse_text("오늘은 NO_TRADE 가 아니라 매매한다고 적혀 있다.", "md")
        self.assertIsNone(obj)


class Reading(unittest.TestCase):
    def test_fenced_json_in_markdown(self):
        text = "# 지시서\n```json\n" + json.dumps(directive(), ensure_ascii=False) + "\n```\n"
        obj, err = L.parse_text(text, "md")
        self.assertEqual(L.validate(obj, NAME.replace(".json", ".md")).status, L.NEW)

    def test_broken_json(self):
        obj, err = L.parse_text("{bad", "json")
        self.assertIsNone(obj)
        self.assertIn("JSON_PARSE_ERROR", err)

    def test_gdoc_is_unreadable_not_silent(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "20261218_021_FROM-GEM_TO-AG_PENDING_데일리_뉴스매매_지시서.gdoc"
            p.write_text("{}", encoding="utf-8")
            r = L.load_file(p)
            self.assertEqual(r.status, L.UNREADABLE)
            self.assertIn("Google Docs", r.errors[0])


class Idempotency(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "stock" / "news" / "news_trading.sqlite3"
        self.led = L.DirectiveLedger(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_second_execution_is_blocked(self):
        a = L.accept(L.validate(directive(), NAME), self.led)
        b = L.accept(L.validate(directive(), NAME), self.led)
        self.assertEqual((a.status, b.status), (L.NEW, L.DUPLICATE))
        self.assertFalse(b.tradable)

    def test_survives_restart(self):
        L.accept(L.validate(directive(), NAME), self.led)
        again = L.DirectiveLedger(self.db)
        self.assertEqual(L.accept(L.validate(directive(), NAME), again).status, L.DUPLICATE)

    def test_same_content_under_a_new_file_name_is_a_duplicate(self):
        L.accept(L.validate(directive(), NAME), self.led)
        other = NAME.replace("_021_", "_022_")
        self.assertEqual(L.accept(L.validate(directive(), other), self.led).status, L.DUPLICATE)

    def test_same_id_changed_content_is_a_conflict(self):
        L.accept(L.validate(directive(), NAME), self.led)
        changed = directive(orders=[order(qty=50)])
        r = L.accept(L.validate(changed, NAME), self.led)
        self.assertEqual(r.status, L.CONFLICT)
        self.assertFalse(r.tradable)

    def test_no_trade_is_also_registered(self):
        nt = {"date": "2026-12-18", "tier": "DAILY", "decision": "NO_TRADE"}
        self.assertEqual(L.accept(L.validate(nt, NAME), self.led).status, L.NO_TRADE)
        self.assertEqual(L.accept(L.validate(nt, NAME), self.led).status, L.DUPLICATE)

    def test_tiers_do_not_collide(self):
        w = NAME.replace("데일리", "주간").replace("_021_", "_022_")
        a = L.accept(L.validate(directive(), NAME), self.led)
        b = L.accept(L.validate(directive(tier="WEEKLY"), w), self.led)
        self.assertEqual((a.status, b.status), (L.NEW, L.NEW))

    def test_scan_folder_handles_each_file_once(self):
        folder = Path(self.tmp.name) / "CH_GEM_AG"
        folder.mkdir()
        (folder / NAME).write_text(json.dumps(directive(), ensure_ascii=False), encoding="utf-8")
        (folder / "20261218_022_FROM-GEM_TO-AG_PENDING_주간_뉴스매매_지시서.json").write_text(json.dumps({"date": "2026-12-18", "tier": "WEEKLY", "decision": "NO_TRADE"}), encoding="utf-8")
        (folder / "20261218_023_FROM-GEM_TO-AG_PENDING_기타문서.txt").write_text("x", encoding="utf-8")
        first = L.scan_folder(folder, self.led)
        second = L.scan_folder(folder, self.led)
        self.assertEqual([r.status for r in first], [L.NEW, L.NO_TRADE])
        self.assertEqual([r.status for r in second], [L.DUPLICATE, L.DUPLICATE])


if __name__ == "__main__":
    unittest.main(verbosity=1)
