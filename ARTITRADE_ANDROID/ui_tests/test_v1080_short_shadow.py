#!/usr/bin/env python3
"""1.0.8 (#232): Bybit public parsers (formats copied by the owner from the live endpoints on 2026-12-04) and the virtual-short shadow engine on synthetic candles."""
import datetime as dt
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import bybit_public_v108 as B
import short_shadow_v108 as S

UTC = dt.timezone.utc

TICKERS = {"retCode": 0, "retMsg": "OK", "result": {"category": "linear", "list": [
    {"symbol": "0GUSDT", "lastPrice": "0.0930", "bid1Price": "0.0929", "ask1Price": "0.0930", "turnover24h": "1165960.6852", "fundingRate": "0.00005", "fundingIntervalHour": "4", "nextFundingTime": "1796371200000", "price24hPcnt": "-0.034267"},
    {"symbol": "10000NEXUSDT", "lastPrice": "0.004971", "bid1Price": "0.004967", "ask1Price": "0.004968", "turnover24h": "140618.7940", "fundingRate": "-0.00233338", "fundingIntervalHour": "4", "nextFundingTime": "1796371200000", "price24hPcnt": "-0.024337"},
    {"symbol": "BTCUSDT", "lastPrice": "51337.6", "bid1Price": "51337.5", "ask1Price": "51337.6", "turnover24h": "9000000000", "fundingRate": "0.0001", "fundingIntervalHour": "8", "nextFundingTime": "1796371200000", "price24hPcnt": "-0.0123"},
    {"symbol": "USDCUSDT", "lastPrice": "1.0", "bid1Price": "1.0", "ask1Price": "1.0001", "turnover24h": "99999999999", "fundingRate": "0", "fundingIntervalHour": "8", "nextFundingTime": "1796371200000", "price24hPcnt": "0"},
    {"symbol": "BROKENUSDT", "lastPrice": "0", "bid1Price": "0", "ask1Price": "0", "turnover24h": "5", "fundingRate": "", "fundingIntervalHour": "", "nextFundingTime": "", "price24hPcnt": ""}]}}

KLINE = {"retCode": 0, "retMsg": "OK", "result": {"symbol": "BTCUSDT", "category": "linear", "list": [
    ["1796369700000", "51425", "51496.7", "51303.2", "51337.6", "336.831", "17310878.1421"],
    ["1796369400000", "51369.6", "51599.9", "51353.9", "51425", "698.865", "35992359.1072"],
    ["1796369100000", "51153.8", "51462.6", "51146.1", "51369.6", "467.957", "24030847.0671"],
    ["1796368800000", "51244.2", "51273.6", "51034.6", "51153.8", "408.044", "20858105.4732"]]}}


class Parsers(unittest.TestCase):
    def test_tickers_top_by_turnover_without_stablecoins_or_broken_books(self):
        rows = B.parse_tickers(TICKERS)
        self.assertEqual(sorted(r["symbol"] for r in rows), ["0GUSDT", "10000NEXUSDT", "BTCUSDT", "USDCUSDT"])
        top = B.top_by_turnover(rows, 2)
        self.assertEqual([r["symbol"] for r in top], ["BTCUSDT", "0GUSDT"])
        self.assertEqual(top[1]["funding_hours"], 4)
        self.assertEqual(top[0]["next_funding_ms"], 1796371200000)

    def test_klines_are_oldest_first_and_the_forming_candle_is_dropped(self):
        newest = int(KLINE["result"]["list"][0][0]) / 1000.0
        now = dt.datetime.fromtimestamp(newest + 120, UTC)                      # the newest candle (start +0) closes at +300: still forming
        bars = B.parse_klines(KLINE, "5m", now)
        self.assertEqual(len(bars), 3)
        self.assertLess(bars[0]["start"], bars[-1]["start"])
        self.assertEqual(bars[0]["open"], Decimal("51244.2"))
        later = dt.datetime.fromtimestamp(newest + 301, UTC)
        self.assertEqual(len(B.parse_klines(KLINE, "5m", later)), 4)
        self.assertEqual(B.infer_tick(B.parse_klines(KLINE, "5m", later)), Decimal("0.1"))


SYM = "TESTUSDT"
T0 = dt.datetime(2026, 12, 4, 12, 0, 0, tzinfo=UTC)


def make_bars(n, step_s, end_start, special=None):
    """n flat candles ending with the candle that starts at end_start; `special` replaces the last one."""
    out = []
    for i in range(n):
        start = end_start - dt.timedelta(seconds=step_s * (n - 1 - i))
        base = Decimal("100") + (Decimal("0.1") if i % 2 else Decimal("0"))
        out.append({"start": start, "open": base, "high": base + Decimal("0.2"), "low": base - Decimal("0.1"), "close": base + Decimal("0.1"), "volume": Decimal("1")})
    if special:
        out[-1].update(special)
    return out


class Api:
    """Fake exchange: parsers are the real ones, the data is synthetic."""
    parse_tickers = staticmethod(B.parse_tickers)
    top_by_turnover = staticmethod(B.top_by_turnover)
    infer_tick = staticmethod(B.infer_tick)

    def __init__(self, ref_start):
        self.ref_start = ref_start
        self.minutes = {}                      # start ms -> (o,h,l,c)
        self.fail = False
        self.last = Decimal("102.5")
        self.funding = Decimal("0.0001")

    def fetch_tickers(self):
        if self.fail:
            raise B.BybitError("HTTP 403")
        return B.parse_tickers({"result": {"list": [{"symbol": SYM, "lastPrice": "102.5", "bid1Price": "102.4", "ask1Price": "102.6", "turnover24h": "1000000", "fundingRate": "0.0001",
                                                      "fundingIntervalHour": "8", "nextFundingTime": str(int((self.ref_start + dt.timedelta(hours=6)).timestamp() * 1000)), "price24hPcnt": "-0.01"}]}})

    def fetch_ticker(self, symbol):
        if self.fail:
            raise B.BybitError("HTTP 403")
        return self.fetch_tickers()[0]

    def fetch_klines(self, symbol, frame, limit):
        if self.fail:
            raise B.BybitError("HTTP 403")
        if frame == "5m":
            special = {"open": Decimal("100"), "high": Decimal("103.3"), "low": Decimal("100"), "close": Decimal("103"), "volume": Decimal("50")}
            return make_bars(max(limit, 5), 300, self.ref_start, special)[-limit:]
        if frame in ("30m", "60m"):
            step = 1800 if frame == "30m" else 3600
            end = dt.datetime.fromtimestamp((int(self.now.timestamp()) // step) * step - step, UTC)
            return make_bars(max(limit, 5), step, end)[-limit:]
        out = []
        for ms in sorted(self.minutes):
            o, h, l, c = self.minutes[ms]
            out.append({"start": dt.datetime.fromtimestamp(ms / 1000.0, UTC), "open": Decimal(str(o)), "high": Decimal(str(h)), "low": Decimal(str(l)), "close": Decimal(str(c)), "volume": Decimal("1")})
        return out[-limit:]


def _ma_signal_like_the_old_fixture(history, symbol, frame):
    """1.2.9 (#255): the shadow now judges the REAL coin MA rule (REVERSAL_UP, tested in test_v1290_short_ma_rule). These older tests need an MA signal on the same candle as the reference bar
    (two signals per candle); the flat synthetic candles do not form the real MA alignment, so the signal is supplied here as a resting-limit candidate at the bar low, as the old fixture produced it."""
    cur = history[-1]
    if frame != "5m" or cur["volume"] < 10:                                     # only the special 5m candle of the fixture, as the old rule qualified it
        return None
    return {"frame": frame, "market": symbol, "ref_at": cur["start"].isoformat(), "limit": cur["low"], "score": 80.0,
            "features": {"open": str(cur["open"]), "high": str(cur["high"]), "low": str(cur["low"]), "close": str(cur["close"])}}


class Engine(unittest.TestCase):
    def setUp(self):
        old_ma = S.Shadow.__dict__["_ma_reversal_up"]
        S.Shadow._ma_reversal_up = staticmethod(_ma_signal_like_the_old_fixture)
        self.addCleanup(setattr, S.Shadow, "_ma_reversal_up", old_ma)
        S.time.sleep = lambda *_: None
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ref_start = T0                                                     # the reference candle 12:00-12:05
        self.now = T0 + dt.timedelta(seconds=305)
        self.api = Api(self.ref_start)
        self.api.now = self.now
        self.sh = S.Shadow(self.tmp.name, self.api)

    def run_step(self, now=None):
        now = now or self.now
        self.api.now = now
        return self.sh.step(now, 1000.0 + (now - T0).total_seconds())

    def minute(self, offset_min, o, h, l, c):
        self.api.minutes[int((T0 + dt.timedelta(minutes=5 + offset_min)).timestamp() * 1000)] = (o, h, l, c)

    def rows(self):
        path = Path(self.tmp.name) / "coin" / S.FILE
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_a_qualified_reference_candle_creates_a_pending_virtual_order_at_the_strategy_limit(self):
        self.assertTrue(self.run_step())
        trades = list(self.sh.state["trades"].values())
        ref = [t for t in trades if t["kind"] == "reference" and t["frame"] == "5m"]
        self.assertEqual(len(ref), 1, [(t["kind"], t["frame"]) for t in trades])
        self.assertEqual(ref[0]["state"], "PENDING")
        self.assertAlmostEqual(ref[0]["limit"], 100.0)                           # the reference-bar low, as for the real long
        self.assertAlmostEqual(ref[0]["gain"], 0.02)                             # first target of the 5m frame
        self.assertAlmostEqual(ref[0]["stop"], 0.033, places=3)                  # reference stop = the bar's range / entry
        self.run_step()                                                          # a second pass on the same closed candle creates nothing new
        self.assertEqual(len([t for t in self.sh.state["trades"].values() if t["kind"] == "reference" and t["frame"] == "5m"]), 1)

    def test_fill_then_the_three_legs_end_as_the_barriers_say(self):
        self.run_step()
        self.minute(0, 101.0, 101.2, 100.5, 100.8)                               # above the limit: no fill
        self.minute(1, 100.5, 100.6, 99.9, 100.0)                                # trades down to 100: FILL here
        self.minute(2, 100.0, 100.0, 97.9, 98.0)                                 # -2.1 %: SHORT_SAME target (-2 %); long not stopped (-3.3 %)
        self.minute(3, 98.0, 98.2, 96.0, 96.5)                                   # -3.5 %: long stop; SHORT_MIRROR target (-3.3 %)
        later = self.now + dt.timedelta(minutes=10)
        self.run_step(later)
        self.sh.poll(later)
        t = [x for x in self.sh.state["trades"].values() if x["kind"] == "reference" and x["frame"] == "5m"][0]
        legs = t["legs"]
        self.assertEqual({k: v["reason"] for k, v in legs.items() if k in S.SIMPLE_LEGS}, {"LONG": "STOP", "SHORT_SAME": "TARGET", "SHORT_MIRROR": "TARGET"})
        self.assertGreater(legs["SHORT_SAME"]["net_pct"], 1.5)
        self.assertLess(legs["LONG"]["net_pct"], -3.0)
        self.assertGreater(legs["SHORT_MIRROR"]["net_pct"], 3.0)
        # short entered below the base, long above it (half the spread each way)
        self.assertLess(legs["SHORT_SAME"]["entry"], 100.0)
        self.assertGreater(legs["LONG"]["entry"], 100.0)
        kinds = [r["ev"] for r in self.rows() if r.get("kind") == "reference" or r["ev"] == "exit" and r["kind"] == "reference"]
        self.assertEqual(kinds.count("fill"), 1)
        self.assertGreaterEqual(kinds.count("exit"), 3)

    def test_a_candle_touching_both_sides_counts_the_stop_first(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)                                # fill candle
        self.minute(1, 100.0, 103.5, 96.0, 100.0)                                # touches both targets and stops of every leg
        later = self.now + dt.timedelta(minutes=10)
        self.run_step(later)
        self.sh.poll(later)
        t = [x for x in self.sh.state["trades"].values() if x["kind"] == "reference" and x["frame"] == "5m"][0]
        self.assertEqual({k: v["reason"] for k, v in t["legs"].items() if k in S.SIMPLE_LEGS}, {"LONG": "STOP", "SHORT_SAME": "STOP", "SHORT_MIRROR": "STOP"})

    def test_funding_is_paid_by_the_long_and_received_by_the_short(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)
        later = self.now + dt.timedelta(hours=7)                                 # the next settlement (ticker: +6 h) has passed, no barrier touched
        self.minute(1, 100.0, 100.5, 99.5, 100.0)
        self.api.minutes[int((T0 + dt.timedelta(hours=6, minutes=1)).timestamp() * 1000)] = (100.0, 100.4, 99.6, 100.0)
        self.run_step(later)
        self.sh.poll(later)
        t = [x for x in self.sh.state["trades"].values() if x["kind"] == "reference" and x["frame"] == "5m"][0]
        self.assertAlmostEqual(t["legs"]["LONG"]["funding_pct"], -0.01, places=4)
        self.assertAlmostEqual(t["legs"]["SHORT_SAME"]["funding_pct"], 0.01, places=4)

    def test_an_unfilled_order_expires_with_the_order_life(self):
        self.run_step()
        self.minute(0, 101.0, 101.2, 100.5, 100.8)
        later = self.now + dt.timedelta(hours=5)
        self.api.minutes[int((T0 + dt.timedelta(hours=4)).timestamp() * 1000)] = (102.0, 102.2, 101.5, 101.8)
        self.run_step(later)
        self.sh.poll(later)
        t = [x for x in self.sh.state["trades"].values() if x["kind"] == "reference" and x["frame"] == "5m"][0]
        self.assertEqual(t["state"], "EXPIRED")

    def test_state_survives_a_restart_and_a_dead_exchange_is_counted_not_raised(self):
        self.run_step()
        self.sh._save_state()
        again = S.Shadow(self.tmp.name, self.api)
        self.assertEqual(set(again.state["trades"]), set(self.sh.state["trades"]))
        self.api.fail = True
        self.sh.universe_at = -1e9
        self.assertFalse(self.run_step(self.now + dt.timedelta(seconds=30)))
        self.assertGreaterEqual(self.sh.status["errors"], 1)
        self.assertIn("HTTP 403", self.sh.status["last_error"])

    def test_the_summary_file_for_the_screen_counts_legs_and_flags_same_candle_touches(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)
        self.minute(1, 100.0, 103.5, 96.0, 100.0)                                # both sides touched in ONE candle -> stop first, flagged
        later = self.now + dt.timedelta(minutes=10)
        self.run_step(later)
        self.sh.poll(later)
        self.sh._write_status(5000.0, force=True)
        data = json.loads((Path(self.tmp.name) / "coin" / S.SUMMARY_FILE).read_text(encoding="utf-8"))
        self.assertEqual(data["all"]["LONG"]["n"], 2)                            # reference + MA signal of the same candle
        self.assertEqual(data["all"]["LONG"]["ambiguous"], 1)                    # only the reference trade: the MA trade has a 15 % stop that was not touched
        self.assertEqual(data["by_kind"]["reference"]["SHORT_SAME"]["n"], 1)
        self.assertEqual(data["by_frame"]["5m"]["SHORT_MIRROR"]["n"], 2)
        self.assertEqual(data["counts"]["fills"], 2)
        self.assertEqual(len(data["recent"]), 2)
        self.assertEqual(set(data["recent"][0]["net"]), set(S.LEGS))
        self.assertIn("last_ok_at", data["link"])
        exits = [r for r in self.rows() if r["ev"] == "exit" and r["kind"] == "reference"]
        self.assertEqual(len(exits), 6)                                           # three two-line legs + three full-process legs
        self.assertTrue(all(r["ambiguous"] for r in exits if r["leg"] in S.SIMPLE_LEGS))
        self.assertTrue(all(not r["ambiguous"] for r in exits if r["leg"] in S.FULL_LEGS))

    def test_a_clean_target_is_not_flagged(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)
        self.minute(1, 100.0, 100.0, 97.9, 98.0)
        self.minute(2, 98.0, 98.2, 96.0, 96.5)
        later = self.now + dt.timedelta(minutes=10)
        self.run_step(later)
        self.sh.poll(later)
        data = self.sh.summary()
        self.assertEqual(data["by_kind"]["reference"]["SHORT_SAME"]["ambiguous"], 0)
        self.assertEqual(data["by_kind"]["reference"]["LONG"]["ambiguous"], 0)

    def test_an_empty_summary_is_valid_before_any_signal(self):
        fresh = S.Shadow(tempfile.mkdtemp(), self.api)
        data = fresh.summary()
        self.assertEqual(data["all"]["LONG"], {"n": 0})
        self.assertEqual(data["recent"], [])

    def test_the_full_process_legs_follow_the_real_long_exit_and_its_mirror(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)                                # fill
        self.minute(1, 100.0, 100.0, 97.9, 98.0)                                 # down 2.1 %: SHORT_FULL first target (30 %); LONG_FULL not stopped (-3.3 %)
        self.minute(2, 98.0, 98.2, 96.0, 96.5)                                   # down 3.5 %: LONG_FULL hard stop; SHORT_FULL goes on
        self.minute(3, 96.5, 99.5, 96.4, 99.4)                                   # rebound above entry -1 %: SHORT_FULL protection sells the rest
        later = self.now + dt.timedelta(minutes=12)
        self.run_step(later)
        self.sh.poll(later)
        t = [x for x in self.sh.state["trades"].values() if x["kind"] == "reference" and x["frame"] == "5m"][0]
        self.assertEqual(t["state"], "CLOSED")
        lf, sf = t["legs"]["LONG_FULL"], t["legs"]["SHORT_FULL"]
        self.assertEqual(lf["reason"], "REFERENCE_HARD_STOP")
        self.assertEqual(sf["reason"], "TP1>AFTER_FIRST_PLUS_1_STOP")
        self.assertLess(lf["net_pct"], -3.0)
        self.assertGreater(sf["net_pct"], 0.5)
        partial = [r for r in self.rows() if r["ev"] == "partial" and r["leg"] == "SHORT_FULL" and r["id"].startswith("reference")]
        self.assertEqual([r["reason"] for r in partial], ["NL1118_TP1", "NL1118_AFTER_FIRST_PLUS_1_STOP"])
        self.assertAlmostEqual(partial[0]["frac"], 0.3, places=3)

    def test_a_trade_saved_by_1_0_8_without_the_full_legs_still_finishes(self):
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)
        self.minute(1, 100.0, 103.5, 96.0, 100.0)
        later = self.now + dt.timedelta(minutes=10)
        self.run_step(later)
        for t in self.sh.state["trades"].values():                                # make the state look like the one of 1.0.8
            for k in S.FULL_LEGS:
                t["legs"].pop(k, None)
        self.sh.poll(later)
        self.assertTrue(all(t["state"] in ("CLOSED", "OPEN", "PENDING", "EXPIRED") for t in self.sh.state["trades"].values()))

    def test_the_role_swap_full_leg_runs_beside_the_others_and_the_day_frame_is_watched(self):
        self.assertIn("day", S.FRAMES)
        self.assertEqual(S.LEGS, ("LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR"))
        self.run_step()
        self.minute(0, 100.5, 100.6, 99.9, 100.0)                                # fill
        self.minute(1, 100.0, 100.0, 96.0, 96.2)                                 # falls to the long's stop level
        later = self.now + dt.timedelta(minutes=10)
        self.run_step(later)
        self.sh.poll(later)
        t = [x for x in self.sh.state["trades"].values() if x["kind"] == "reference" and x["frame"] == "5m"][0]
        fm = t["legs"]["SHORT_FULL_MIRROR"]
        self.assertEqual(fm["reason"], "REFERENCE_HARD_STOP")                      # the long's stop is the swapped short's take profit
        self.assertGreater(fm["net_pct"], 3.0)
        self.assertLess(t["legs"]["LONG_FULL"]["net_pct"], -3.0)

    def test_nothing_in_the_module_can_place_an_order(self):
        text = (Path(S.__file__).read_text(encoding="utf-8") + Path(B.__file__).read_text(encoding="utf-8")).lower()
        for word in ("/v5/order", "api_key", "apikey", "signature", "x-bapi", "secret"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
