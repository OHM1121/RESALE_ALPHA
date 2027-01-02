"""0.4.4 (owner 2027-01-02, "거래건수 = 포지션 아이디 별로 1건"): a position sold in parts is one trade, and position 5 of 스와핑 is not position 5 of 마켓패닉 or 유니파이드 전략."""
import json, pathlib, sqlite3, sys, tempfile, unittest
PY = pathlib.Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"; sys.path.insert(0, str(PY))
import position_uid_v015 as U, unified_book_v042 as B, unified_hub_v042 as H, unified_ledger_v042 as L


class Numbers(unittest.TestCase):
    def test_ledgers_with_their_own_numbers_keep_them(self):
        for s in ("swap", "panic", "unified", "sref", "sma"):
            self.assertIsNone(U._owner(("coin", s, "ledger")))
        self.assertEqual(U._owner(("coin", "ma", "ledger")), "coin/ma"); self.assertEqual(U._owner(("coin", "general", "ledger")), "coin/general"); self.assertEqual(U._owner(("stock", "at", "gmo")), "stock/gmo")
        packet = {"coin": {s: {"ledger": {"positions": [{"id": 5, "position_uid": s.upper() + ":5"}], "executions": []}} for s in ("swap", "panic", "unified")}}
        self.assertEqual(list(U._walk(packet)), [])

    def test_a_position_sold_in_parts_is_one_trade(self):
        with tempfile.TemporaryDirectory() as d:
            cx = sqlite3.connect(pathlib.Path(d) / "u.sqlite3"); cx.row_factory = sqlite3.Row
            for s in [x for x in (L.SCHEMA if isinstance(L.SCHEMA, str) else ";".join(L.SCHEMA)).split(";") if x.strip()]:
                cx.execute(s)
            add = "INSERT INTO u_positions(id,acct,sleeve,side,market,perp,lev,signal_day,entry_day,entry_at,entry,size,status,exit_day,exit_at,exit_price,exit_kind,net_pct,net_krw,part_of,mark) VALUES(?,?,?,?,?,0,1,1,1,1000,100,?,?,?,?,?,?,?,?,?,?)"
            cx.execute(add, (1, B.LONG, "BULL", "LONG", "KRW-BTC", 600, "OPEN", None, None, None, "", None, None, None, 110))
            cx.execute(add, (2, B.LONG, "BULL", "LONG", "KRW-BTC", 400, "CLOSED", 2, 2000, 120, "BULL_TRIM", 19, 76, 1, None))
            cx.execute(add, (3, B.LONG, "LONG", "LONG", "KRW-ETH", 500, "CLOSED", 2, 2000, 90, "TIME", -11, -55, None, None))
            state = B.fresh(0) if hasattr(B, "fresh") else B.new_state()
            out = H._build(cx, json.loads(json.dumps(state)), pathlib.Path(d)); cx.close()
        self.assertEqual([p["position_uid"] for p in out["positions"]], ["UNIFIED:1"])
        bull = [e for e in out["executions"] if e["position_uid"] == "UNIFIED:1"]; self.assertEqual(sorted(e["side"] for e in bull), ["BUY", "SELL"])
        buy = next(e for e in bull if e["side"] == "BUY"); self.assertEqual((buy["buy_amount"], float(buy["qty"])), (1000, 10.0))      # all of it, not what is left
        p = out["performance_by_frame"][H.TF]; self.assertEqual((p["total_trades"], p["closed_count"], p["win_rate"], p["realized_won"], p["open_count"]), (2, 1, 0.0, 21, 1))
        self.assertTrue(all("·" not in r["name"] and "실주문" not in json.dumps(r, ensure_ascii=False) for k in ("positions", "executions") for r in out[k]))

    def test_a_futures_position_counts_coins_not_won_by_dollars(self):
        row = {"perp": 1, "size": 200000.0, "lev": 1.0, "entry": 1500.0, "research": json.dumps({"usdkrw": 1400.0, "close": 2000000.0})}
        self.assertAlmostEqual(H.coins(row), 200000 / (1500 * 1400)); self.assertAlmostEqual(H.coins(dict(row, research='{"close": 2000000.0}')), 0.1)
        self.assertEqual(H.coins(dict(row, research="")), 0.0); self.assertAlmostEqual(H.coins({"perp": 0, "size": 200000.0, "lev": 1.0, "entry": 1000.0, "research": ""}), 200.0)
        st = B.new_state()
        B.run_day(st, 20000, {}, {}, {"KRW-A": 1400.0, "KRW-B": 2810.0, "KRW-C": 0.0, "KRW-D": 420.0}, {"KRW-A": 1.0, "KRW-B": 2.0, "KRW-C": 5.0, "KRW-D": 0.3})
        self.assertEqual(st["usdkrw"], 1400.0)
        p = B.open_position(st, [], B.SHORT, "REJ", "KRW-A", 1.0, 1000.0, 20001, 1, 20000, side=B.SHORT); self.assertEqual(p["research"]["usdkrw"], 1400.0)


if __name__ == "__main__":
    unittest.main()
