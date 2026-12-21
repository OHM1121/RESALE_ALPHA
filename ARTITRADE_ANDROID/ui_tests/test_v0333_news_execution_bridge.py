"""0.3.33: news trading execution bridge - buy-wait queue, LIMIT_ASK1, 50 % take profit, trailing, flash_drop, time stop, leader exit, restart persistence.
Run: python test_v0333_news_execution_bridge.py"""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app" / "src" / "main" / "python"))
import news_directive_loader as L  # noqa: E402
import news_execution_bridge as B  # noqa: E402
import news_risk_guard as G  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
CLEAN = {"halted": False, "administrative": False, "warning": "", "etf": False}


def at(h, m, s=0, day=18):
    return dt.datetime(2026, 12, day, h, m, s, tzinfo=KST)


def order(code="005930", **kw):
    o = {"code": code, "name": "삼성전자" if code == "005930" else code, "side": "BUY", "limit_price": 70000, "qty": 10, "stop_loss_pct": 2.0, "prev_close": 69000}
    o.update(kw)
    return o


def result(orders, tier="DAILY", seq=21, date="2026-12-18"):
    label = {"DAILY": "데일리", "WEEKLY": "주간", "MONTHLY": "월간"}[tier]
    name = f"{date.replace('-', '')}_{seq:03d}_FROM-GEM_TO-AG_PENDING_{label}_뉴스매매_지시서.json"
    return L.validate({"date": date, "tier": tier, "decision": "TRADE", "orders": orders}, name)


def quote(ask1=70000, prev=69000, ask_qty=1000, bid1=None, t=None):
    return {"ask1": ask1, "ask1_qty": ask_qty, "bid1": bid1 or ask1 - 100, "prev_close": prev, "stamp": t or at(10, 0), "trading_value": 10**12}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.br = B.NewsBridge(self.root, max_priority=99)

    def tearDown(self):
        try:
            self.br.close()
        except Exception:
            pass
        self.tmp.cleanup()

    def open_position(self, code="005930", tier="DAILY", seq=21, now=None, **okw):
        now = now or at(10, 0)
        res = self.br.enqueue(result([order(code, **okw)], tier, seq), now)
        self.assertEqual(res[0]["status"], "QUEUED", res)
        acts = [a for a in self.br.process_queue(now, {code: quote(ask1=okw.get("limit_price", 70000))}, {code: CLEAN}) if a[0] == code]
        self.assertEqual(acts[0][1], "FILLED", acts)
        return next(iter(self.br.positions.values())) if len(self.br.positions) == 1 else max(self.br.positions.values(), key=lambda p: p["id"])


class Queue(Base):
    def test_tag_and_waiting_row(self):
        self.br.enqueue(result([order()]), at(8, 30))
        ledger = B.ledger_record(self.root)
        row = ledger["pending"][0]
        self.assertEqual((row["news_tag"], row["news_tier"], row["strategy"], row["status"]), ("뉴스매매 > 데일리", "DAILY", "news", "WAITING"))
        self.assertEqual(row["qty"], 10)

    def test_enqueue_is_idempotent(self):
        r = result([order()])
        self.assertEqual(self.br.enqueue(r, at(8, 30))[0]["status"], "QUEUED")
        self.assertEqual(self.br.enqueue(r, at(8, 31))[0]["status"], "EXISTS")
        self.assertEqual(len(self.br.queue), 1)

    def test_an_unaccepted_directive_queues_nothing(self):
        r = result([order()])
        r.status = L.DUPLICATE
        self.assertEqual(self.br.enqueue(r, at(8, 30)), [])
        self.assertEqual(len(self.br.queue), 0)

    def test_sixth_stock_is_rejected_with_a_reason_row(self):
        orders = [order(f"00010{i}", limit_price=10000, qty=10, name=f"S{i}") for i in range(6)]
        out = self.br.enqueue(result(orders), at(8, 30))
        self.assertEqual([o["status"] for o in out], ["QUEUED"] * 5 + ["REJECTED"])
        self.assertIn(G.R_SLOTS, out[5]["reasons"])
        row = self.br._cx.execute("SELECT status, wait_reason FROM news_queue WHERE code='000105'").fetchone()
        self.assertEqual(row["status"], "REJECTED")
        self.assertIn(G.R_SLOTS, row["wait_reason"])

    def test_slots_are_shared_by_the_three_tiers(self):
        self.br.enqueue(result([order("000101", limit_price=10000, name="a"), order("000102", limit_price=10000, name="b")], "DAILY", 21), at(8, 30))
        self.br.enqueue(result([order("000103", limit_price=10000, name="c"), order("000104", limit_price=10000, name="d")], "WEEKLY", 22), at(8, 30))
        out = self.br.enqueue(result([order("000105", limit_price=10000, name="e"), order("000106", limit_price=10000, name="f")], "MONTHLY", 23), at(8, 30))
        self.assertEqual([o["status"] for o in out], ["QUEUED", "REJECTED"])
        self.assertEqual(self.br.state_summary()["slots_used"], 5)

    def test_seed_limit_at_queue_time(self):
        out = self.br.enqueue(result([order(limit_price=20000, qty=100, stop_loss_price=19800), order("000660", limit_price=10000, qty=1, stop_loss_pct=2)]), at(8, 30))
        self.assertEqual(out[0]["status"], "QUEUED")
        self.assertEqual(out[1]["status"], "REJECTED")
        self.assertIn(G.R_SEED, out[1]["reasons"])

    def test_no_per_stock_loss_cap(self):
        # 0.3.43 (owner 12-21): 28 x 70,000원 with a 10 % stop risks about 200,000원 and is queued; only the seed limits the size
        out = self.br.enqueue(result([order(qty=28, stop_loss_pct=10.0)]), at(8, 30))
        self.assertEqual(out[0]["status"], "QUEUED", out[0]["reasons"])


class Entry(Base):
    def test_before_0910_waits_and_says_why(self):
        self.br.enqueue(result([order()]), at(8, 30))
        acts = self.br.process_queue(at(9, 5), {"005930": quote(t=at(9, 5))}, {"005930": CLEAN})
        self.assertEqual(acts[0][:2], ("005930", "WAIT"))
        self.assertIn(G.R_EARLY, acts[0][2])
        self.assertIn(G.R_EARLY, B.ledger_record(self.root)["pending"][0]["wait_reason"])
        self.assertEqual(len(self.br.positions), 0)

    def test_fill_at_first_ask_with_limit_ask1(self):
        sent = []
        orig = self.br.sender.send
        self.br.sender.send = lambda i: (sent.append(i), orig(i))[1]
        self.br.enqueue(result([order()]), at(9, 30))
        self.br.process_queue(at(9, 30), {"005930": quote(ask1=69900, t=at(9, 30))}, {"005930": CLEAN})
        self.assertEqual(len(sent), 1)
        self.assertEqual((sent[0]["side"], sent[0]["order_type"], sent[0]["price_ref"], sent[0]["price"], sent[0]["paper"], sent[0]["tag"]), ("BUY", "LIMIT", "ASK1", 69900, True, "뉴스매매 > 데일리"))
        p = next(iter(self.br.positions.values()))
        self.assertEqual((p["entry_price"], p["qty_open"], p["cost"], p["stop_price"]), (69900, 10, 699000, 68600))

    def test_gap_over_the_line_waits_and_fills_after_pullback(self):
        self.br.enqueue(result([order(limit_price=78000)]), at(9, 30))
        acts = self.br.process_queue(at(9, 30), {"005930": quote(ask1=78000, prev=69000, t=at(9, 30))}, {"005930": CLEAN})
        self.assertEqual(acts[0][1], "WAIT")
        self.assertIn(G.R_GAP, acts[0][2])
        self.assertEqual(len(self.br.queue), 1)
        acts = self.br.process_queue(at(9, 40), {"005930": quote(ask1=77200, prev=69000, t=at(9, 40))}, {"005930": CLEAN})
        self.assertEqual(acts[0][1], "FILLED")

    def test_halted_cancels(self):
        self.br.enqueue(result([order()]), at(9, 30))
        acts = self.br.process_queue(at(9, 30), {"005930": quote(t=at(9, 30))}, {"005930": {**CLEAN, "halted": True}})
        self.assertEqual(acts[0][1], "CANCELED")

    def test_ask_above_limit_keeps_waiting(self):
        self.br.enqueue(result([order()]), at(9, 30))
        acts = self.br.process_queue(at(9, 30), {"005930": quote(ask1=70500, t=at(9, 30))}, {"005930": CLEAN})
        self.assertEqual(acts[0][1], "WAIT")
        self.assertEqual(len(self.br.queue), 1)

    def test_a_buy_order_has_no_time_limit(self):
        self.br.enqueue(result([order(valid_until="2026-12-18T15:10:00+09:00")], tier="WEEKLY"), at(8, 30))
        acts = self.br.process_queue(at(15, 25), {"005930": quote(t=at(15, 25))}, {"005930": CLEAN})
        self.assertEqual(acts[0][1], "WAIT")            # closing auction: waits, is not closed
        acts = self.br.process_queue(at(10, 0, day=22), {"005930": quote(t=at(10, 0, day=22))}, {"005930": CLEAN})
        self.assertEqual(acts[0][1], "FILLED")

    def test_filled_twice_never(self):
        self.br.enqueue(result([order()]), at(9, 30))
        self.br.process_queue(at(9, 30), {"005930": quote(t=at(9, 30))}, {"005930": CLEAN})
        self.assertEqual(self.br.process_queue(at(9, 31), {"005930": quote(t=at(9, 31))}, {"005930": CLEAN}), [])
        n = self.br._cx.execute("SELECT COUNT(*) FROM news_executions WHERE side='BUY'").fetchone()[0]
        self.assertEqual(n, 1)

    def test_a_held_stock_blocks_the_same_code_from_another_tier(self):
        self.open_position()
        out = self.br.enqueue(result([order()], "WEEKLY", 22), at(10, 1))
        self.assertEqual(out[0]["status"], "REJECTED")
        self.assertIn(G.R_DUP, out[0]["reasons"])


class Exits(Base):
    def test_take_profit_half_then_trailing_from_the_peak(self):
        p = self.open_position()
        a = self.br.on_tick("005930", 73500, at(10, 5), bid1=73400)
        self.assertEqual([(x["reason"], x["qty"], x["price"], x["closed"]) for x in a], [(B.EXIT_TP, 5, 73400, False)])
        self.assertEqual((p["qty_open"], p["partial_done"]), (5, 1))
        self.assertEqual(self.br.on_tick("005930", 75000, at(10, 8)), [])
        self.assertEqual(p["peak"], 75000)
        self.assertEqual(self.br.on_tick("005930", 73000, at(10, 12)), [])             # -2.67 % from the peak: still held
        a = self.br.on_tick("005930", 72700, at(10, 15), bid1=72700)                    # -3.07 %
        self.assertEqual([(x["reason"], x["qty"], x["closed"]) for x in a], [(B.EXIT_TRAIL, 5, True)])
        self.assertEqual(len(self.br.positions), 0)

    def test_take_profit_happens_once(self):
        self.open_position()
        self.br.on_tick("005930", 73500, at(10, 5))
        self.assertEqual(self.br.on_tick("005930", 74000, at(10, 7)), [])
        n = self.br._cx.execute("SELECT COUNT(*) FROM news_executions WHERE side='SELL'").fetchone()[0]
        self.assertEqual(n, 1)

    def test_one_share_only_arms_the_trailing_stop(self):
        self.br.enqueue(result([order(qty=1)]), at(10, 0))
        self.br.process_queue(at(10, 0), {"005930": quote()}, {"005930": CLEAN})
        p = next(iter(self.br.positions.values()))
        self.assertEqual(self.br.on_tick("005930", 73500, at(10, 5)), [])
        self.assertEqual((p["qty_open"], p["partial_done"]), (1, 1))
        a = self.br.on_tick("005930", 71000, at(10, 9))
        self.assertEqual(a[0]["reason"], B.EXIT_TRAIL)

    def test_flash_drop_sells_everything_at_once(self):
        p = self.open_position()
        self.assertEqual(self.br.on_tick("005930", 72000, at(10, 1, 0)), [])
        a = self.br.on_tick("005930", 69800, at(10, 1, 30))                             # -3.06 % in 30 s, above the stop
        self.assertEqual([(x["reason"], x["qty"], x["closed"]) for x in a], [(B.EXIT_FLASH, 10, True)])
        self.assertNotIn(p["id"], self.br.positions)

    def test_slow_decline_is_not_a_flash_drop(self):
        self.open_position()
        self.br.on_tick("005930", 72000, at(10, 1, 0))
        self.assertEqual(self.br.on_tick("005930", 69800, at(10, 3, 0)), [])             # 120 s later: outside the 60 s window

    def test_a_drop_before_the_entry_does_not_count(self):
        self.br.on_tick("005930", 74000, at(9, 59, 50))
        self.open_position(now=at(10, 0, 0))
        self.assertEqual(self.br.on_tick("005930", 70010, at(10, 0, 20)), [])

    def test_stop_loss(self):
        self.open_position()
        a = self.br.on_tick("005930", 68600, at(10, 30), bid1=68500)
        self.assertEqual([(x["reason"], x["qty"], x["price"]) for x in a], [(B.EXIT_STOP, 10, 68500)])

    def test_stop_loss_realized_matches_the_hand_calculation(self):
        self.open_position()
        a = self.br.on_tick("005930", 68600, at(10, 30), bid1=68500)[0]
        amount = 68500 * 10
        expect = (68500 - 70000) * 10 - round(amount * G.FEE_RATE) - round(amount * G.SELL_TAX_RATE) - round(700000 * G.FEE_RATE)
        self.assertEqual(a["net_profit"], expect)
        self.assertEqual(B.ledger_record(self.root)["realized_pnl"], expect)

    def test_time_stop_daily_at_1515(self):
        self.open_position()
        self.assertEqual(self.br.check_time(at(15, 14, 59)), [])
        a = self.br.check_time(at(15, 15, 0))
        self.assertEqual([x["reason"] for x in a], [B.EXIT_TIME])

    def test_time_stop_weekly_is_seven_days(self):
        self.open_position(tier="WEEKLY", seq=22)
        self.assertEqual(self.br.check_time(at(15, 15, 0)), [])
        self.assertEqual(self.br.check_time(at(15, 14, 0, day=24)), [])
        self.assertEqual([x["reason"] for x in self.br.check_time(at(15, 15, 0, day=25))], [B.EXIT_TIME])

    def test_time_stop_monthly_and_directive_override(self):
        p = self.open_position(tier="MONTHLY", seq=23)
        self.assertTrue(p["time_stop_at"].startswith("2027-01-17T15:15"))
        self.br.close()
        self.br = B.NewsBridge(self.root, max_priority=99)
        # a directive's own time_stop_days wins over the tier default
        p2 = self.open_position("000660", tier="WEEKLY", seq=24, limit_price=20000, qty=10, time_stop_days=2, name="x")
        self.assertTrue(p2["time_stop_at"].startswith("2026-12-20T15:15"))

    def test_no_sale_outside_the_session(self):
        self.open_position()
        self.assertEqual(self.br.check_time(at(15, 40)), [])
        self.assertEqual(self.br.on_tick("005930", 60000, at(8, 55)), [])

    def test_leader_break_alerts_and_sells_nothing(self):
        self.open_position(leader_code="000660", name="x")
        self.assertEqual(self.br.on_tick("000660", 200000, at(10, 1)), [])
        self.assertEqual(self.br.on_tick("000660", 197000, at(10, 2)), [])               # -1.5 %
        self.assertEqual(self.br.on_tick("000660", 193500, at(10, 3)), [])               # -3.25 % from the high
        self.br.on_tick("000660", 180000, at(10, 4))                                     # deeper, same day
        self.assertEqual(len(self.br.positions), 1)
        alerts = B.ledger_record(self.root)["alerts"]
        self.assertEqual([(x["kind"], x["code"]) for x in alerts], [("LEADER_BREAK_ALERT", "005930")])
        self.assertIn("자동 매도 안 함", alerts[0]["detail"])
        self.assertEqual([e["side"] for e in B.ledger_record(self.root)["executions"]], ["BUY"])

    def test_leader_high_is_followed_up(self):
        self.open_position(leader_code="000660", name="x")
        self.br.on_tick("000660", 200000, at(10, 1))
        self.br.on_tick("000660", 210000, at(10, 3))
        self.assertEqual(self.br.on_tick("000660", 204000, at(10, 4)), [])               # -2.86 % from 210,000
        self.assertEqual(B.ledger_record(self.root)["alerts"], [])
        self.assertEqual(self.br.on_tick("000660", 203500, at(10, 5)), [])               # -3.1 % from 210,000
        self.assertIn("고점 210,000원", B.ledger_record(self.root)["alerts"][0]["detail"])

    def test_fill_far_under_the_limit_is_marked_for_review(self):
        self.br.enqueue(result([order()], "DAILY", 21), at(10, 0))
        self.br.process_queue(at(10, 0), {"005930": quote(ask1=69000)}, {"005930": CLEAN})   # limit 70,000, stop 68,600: 400 of 1,400 won left
        alerts = B.ledger_record(self.root)["alerts"]
        self.assertEqual([x["kind"] for x in alerts], ["STOP_GAP_ALERT"])
        self.assertIn("position_updates", alerts[0]["detail"])

    def test_priority_flash_before_stop(self):
        self.open_position()
        self.br.on_tick("005930", 70500, at(10, 1, 0))
        a = self.br.on_tick("005930", 68000, at(10, 1, 20))                              # both flash (-3.5 %) and stop
        self.assertEqual(a[0]["reason"], B.EXIT_FLASH)

    def test_each_tier_keeps_its_own_tag_on_the_fills(self):
        self.open_position(tier="WEEKLY", seq=22)
        self.br.on_tick("005930", 68600, at(10, 30))
        rows = B.ledger_record(self.root)["executions"]
        self.assertEqual({r["news_tag"] for r in rows}, {"뉴스매매 > 주간"})
        self.assertEqual([r["side"] for r in rows], ["BUY", "SELL"])


class Persistence(Base):
    def reopen(self):
        self.br.close()
        self.br = B.NewsBridge(self.root, max_priority=99)
        return self.br.restored

    def test_waiting_rows_and_positions_survive_a_restart(self):
        self.br.enqueue(result([order("000660", limit_price=20000, qty=10, name="x")], "WEEKLY", 22), at(8, 30))
        self.open_position()
        info = self.reopen()
        self.assertEqual(info, {"positions": 1, "waiting": 1})
        p = next(iter(self.br.positions.values()))
        self.assertEqual((p["code"], p["qty_open"], p["entry_price"], p["tier"]), ("005930", 10, 70000, "DAILY"))
        q = next(iter(self.br.queue.values()))
        self.assertEqual((q["code"], q["tier"], bool(q["wait_reason"])), ("000660", "WEEKLY", True))

    def test_partial_flag_and_peak_survive_then_trailing_still_works(self):
        self.open_position()
        self.br.on_tick("005930", 73500, at(10, 5), bid1=73400)
        self.br.on_tick("005930", 75000, at(10, 8))
        self.reopen()
        p = next(iter(self.br.positions.values()))
        self.assertEqual((p["qty_open"], p["partial_done"], p["peak"]), (5, 1, 75000))
        a = self.br.on_tick("005930", 72700, at(10, 20), bid1=72700)
        self.assertEqual([(x["reason"], x["qty"]) for x in a], [(B.EXIT_TRAIL, 5)])

    def test_take_profit_is_not_repeated_after_a_restart(self):
        self.open_position()
        self.br.on_tick("005930", 73500, at(10, 5))
        self.reopen()
        self.assertEqual(self.br.on_tick("005930", 73800, at(10, 9)), [])
        n = self.br._cx.execute("SELECT COUNT(*) FROM news_executions WHERE side='SELL'").fetchone()[0]
        self.assertEqual(n, 1)

    def test_a_new_high_is_written_within_one_second_even_without_flush(self):
        self.open_position()
        clock = {"t": B.time.monotonic() + 10.0}
        with mock.patch.object(B.time, "monotonic", lambda: clock["t"]):
            self.br.on_tick("005930", 72000, at(10, 2))
            clock["t"] += 2.0
            self.br.on_tick("005930", 72500, at(10, 3))                                  # persisted: 2 s since the last write
        cx = B.sqlite3.connect(str(B.db_path(self.root)))
        self.assertEqual(cx.execute("SELECT peak FROM news_positions").fetchone()[0], 72500)
        cx.close()

    def test_closed_position_is_not_reopened(self):
        self.open_position()
        self.br.on_tick("005930", 68600, at(10, 30))
        info = self.reopen()
        self.assertEqual(info["positions"], 0)
        self.assertEqual(self.br.on_tick("005930", 60000, at(10, 40)), [])

    def test_ledger_rows_are_never_deleted(self):
        self.open_position()
        self.br.on_tick("005930", 68600, at(10, 30))
        self.reopen()
        self.assertEqual(self.br._cx.execute("SELECT COUNT(*) FROM news_executions").fetchone()[0], 2)
        self.assertEqual(self.br._cx.execute("SELECT COUNT(*) FROM news_positions").fetchone()[0], 1)

    def test_directive_ledger_and_bridge_share_one_file_and_block_a_replay(self):
        led = L.DirectiveLedger(B.db_path(self.root))
        r = L.accept(result([order()]), led)
        self.assertEqual(r.status, L.NEW)
        self.br.enqueue(r, at(8, 30))
        self.reopen()
        again = L.accept(result([order()]), L.DirectiveLedger(B.db_path(self.root)))
        self.assertEqual(again.status, L.DUPLICATE)
        self.assertEqual(self.br.enqueue(again, at(8, 31)), [])


class PaperOnly(Base):
    def test_live_sender_is_refused(self):
        class Live:
            live = True

            def send(self, i):
                return {}
        with self.assertRaises(RuntimeError):
            B.NewsBridge(self.root / "other", sender=Live())

    def test_switch_is_off(self):
        self.assertIs(B.LIVE_ENABLED, False)

    def test_paper_sender_is_idempotent(self):
        s = B.PaperSender()
        i = {"client_id": "x", "qty": 3, "price": 100}
        self.assertIs(s.send(i), s.send(dict(i, price=999)))


class HubRecord(Base):
    def test_no_file_no_record(self):
        out = B.add_to_hub({}, self.root / "empty")
        self.assertEqual(out, {})

    def test_tier_summary_and_rows(self):
        self.open_position()                                                              # DAILY, 005930
        self.open_position("000660", tier="WEEKLY", seq=22, limit_price=20000, qty=10, name="하이닉스")
        self.br.enqueue(result([order("035420", limit_price=10000, name="n")], "MONTHLY", 23), at(10, 1))
        self.br.on_tick("005930", 70700, at(10, 2))
        self.br.flush()
        out = B.add_to_hub({}, self.root)
        led = out["stock"]["news"]["ledger"]
        self.assertEqual(led["load_diagnostic"]["stage"], "OK")
        t = led["news"]["tiers"]
        self.assertEqual((t["DAILY"]["held"], t["WEEKLY"]["held"], t["MONTHLY"]["pending"]), (1, 1, 1))
        self.assertEqual(led["news"]["slots_used"], 3)
        self.assertEqual({p["news_tag"] for p in led["positions"]}, {"뉴스매매 > 데일리", "뉴스매매 > 주간"})
        pos = next(p for p in led["positions"] if p["code"] == "005930")
        self.assertEqual((pos["mark"], pos["qty"], pos["buy_amount"]), (70700, 10, 700000))
        self.assertTrue(pos["unrealized_pnl"] > 0)
        self.assertEqual(led["accounts"][0]["seed"], 2_000_000)
        json.dumps(led)                                                                    # the hub record is plain JSON

    def test_unreadable_file_is_a_diagnostic_not_a_crash(self):
        p = B.db_path(self.root)
        self.br.close()
        p.write_bytes(b"not a database")
        rec = B.ledger_record(self.root)
        self.assertEqual(rec["load_diagnostic"]["stage"], "NEWS_LEDGER_ERROR")
        self.br = None


class Reissue(Base):
    def test_newer_directive_of_the_day_replaces_older_waiting_rows(self):
        self.br.enqueue(result([order(), order(code="000660")], tier="WEEKLY", seq=2), at(9, 30))
        out = self.br.enqueue(result([order(limit_price=69000)], tier="WEEKLY", seq=4), at(11, 0))
        self.assertEqual([x["status"] for x in out], ["QUEUED"])
        self.assertEqual([(q["code"], q["limit_price"]) for q in self.br.queue.values()], [("005930", 69000)])
        out = self.br.enqueue(result([order(code="035420")], tier="WEEKLY", seq=3), at(11, 5))           # an older one arriving late
        self.assertEqual(out[0]["reasons"], ["SUPERSEDED_BY_NEWER_DIRECTIVE"])
        self.assertEqual(len(self.br.queue), 1)

    def test_daily_directive_of_another_day_is_never_queued(self):
        out = self.br.enqueue(result([order()], tier="DAILY"), at(9, 30, day=21))
        self.assertEqual(out[0]["reasons"], ["DAILY_DIRECTIVE_NOT_TODAY"])
        self.assertEqual(len(self.br.queue), 0)
        out = self.br.enqueue(result([order()], tier="WEEKLY", seq=22), at(9, 30, day=21))
        self.assertEqual(out[0]["status"], "QUEUED")


class OwnerRules(Base):
    def test_only_first_and_second_choice_are_bought(self):
        br = B.NewsBridge(self.root / "p")
        out = br.enqueue(result([order("000660", reason="[WEEKLY 조건부] c"), order("005930", reason="[WEEKLY 1순위] a"), order("035420", reason="[WEEKLY 2순위] b")], tier="WEEKLY"), at(9, 30))
        self.assertEqual([(x["code"], x["status"]) for x in out], [("000660", "REJECTED"), ("005930", "QUEUED"), ("035420", "QUEUED")])
        self.assertEqual(out[0]["reasons"], ["PRIORITY_BELOW_2"])
        out = br.enqueue(result([order("051910", qty=1), order("006400", qty=1), order("068270", qty=1)], tier="MONTHLY", seq=30), at(9, 31))        # no rank written: the place in the list
        self.assertEqual([x["status"] for x in out], ["QUEUED", "QUEUED", "REJECTED"])
        br.close()

    def test_newer_no_trade_cancels_the_waiting_rows(self):
        self.br.enqueue(result([order()], tier="DAILY", seq=2), at(9, 30))
        name = "20261219_001_FROM-GEM_TO-AG_PENDING_데일리_뉴스매매_지시서.json"
        nt = L.validate({"date": "2026-12-19", "tier": "DAILY", "decision": "NO_TRADE", "no_trade_reason": "x", "orders": []}, name)
        self.br.enqueue(nt, at(8, 0, day=19))
        self.assertEqual(len(self.br.queue), 0)

    def test_basis_is_recorded_and_the_high_is_followed_after_the_full_sale(self):
        p = self.open_position(reason="[WEEKLY 1순위] 눌림목", tier="WEEKLY")
        buy = self.br._cx.execute("SELECT basis FROM news_executions WHERE side='BUY'").fetchone()[0]
        for text in ("눌림목", "1순위", "70,000원", "10주"):
            self.assertIn(text, buy)
        self.br.on_tick("005930", p["stop_price"], at(10, 5))
        sell = self.br._cx.execute("SELECT basis FROM news_executions WHERE side='SELL'").fetchone()[0]
        for text in ("손절", "매수가 70,000원", "눌림목"):
            self.assertIn(text, sell)
        self.assertEqual(self.br.tracking_codes(at(10, 6)), ["005930"])
        self.br.track_after_exit("005930", 75000, at(10, 4), at(10, 6))             # a price from before the sale does not count
        self.br.track_after_exit("005930", 72000, at(11, 0), at(11, 0))
        self.br.track_after_exit("005930", 71000, at(11, 5), at(11, 5))
        self.br.close()
        self.br = B.NewsBridge(self.root, max_priority=99)                          # restart keeps following
        self.assertEqual(self.br.tracking_codes(at(9, 0, day=21)), ["005930"])
        row = [e for e in B.ledger_record(self.root)["executions"] if e["side"] == "SELL"][0]
        self.assertEqual((row["post_sale_peak"], row["entry_price"], row["post_sale_anchor_kind"]), (72000, 70000, "FULL_SALE"))
        self.assertIn("매도 근거", row["verified_trade_basis"])
        self.assertEqual(self.br.tracking_codes(at(9, 0, day=18) + dt.timedelta(days=60)), [])

    def test_old_database_gets_the_new_columns_and_keeps_rows(self):
        import sqlite3
        d = self.root / "old"
        br = B.NewsBridge(d); br.enqueue(result([order()]), at(9, 30)); br.close()
        cx = sqlite3.connect(str(B.db_path(d))); cx.execute("ALTER TABLE news_executions DROP COLUMN basis"); cx.commit(); cx.close()
        br = B.NewsBridge(d)
        self.assertEqual(len(br.queue), 1)
        self.assertIn("basis", [r[1] for r in br._cx.execute("PRAGMA table_info(news_executions)")])
        br.close()


if __name__ == "__main__":
    unittest.main(verbosity=1)
