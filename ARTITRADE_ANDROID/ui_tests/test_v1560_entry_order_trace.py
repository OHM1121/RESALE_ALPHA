"""1.5.6: every 15-second MA entry order leaves one trace (why it did not fill / the book it filled on) in the decision journal. Record only."""
import datetime as dt
from unittest.mock import patch

import ma_v067_coin_runtime as runtime
import test_v014_cfg_native_sell_quote_regression as base

KST = dt.timezone(dt.timedelta(hours=9))


def order(created, oid=7):
    return {"id": oid, "tf": "30m", "market": "KRW-X", "ref_at": "r", "created_at": created.isoformat(), "limit_price": "100", "keys": None}


class Row(dict):
    pass


def row(created, oid=7):
    r = Row(order(created, oid)); r.pop("keys"); return r


def test_trace_collects_samples_and_flushes_once_on_expiry():
    runtime._TRACE.clear()
    t0 = dt.datetime(2026, 12, 11, 9, 0, 0, tzinfo=KST)
    got = []
    with patch.object(runtime, "_record_v074_ma_observation", lambda *a: got.append(a)):
        for sec, ask, size, why in ((0, "101", "10", "ASK_ABOVE_LIMIT"), (5, "101", "10", "ASK_ABOVE_LIMIT"), (11, "100", "0.5", "ASK_DEPTH_UNDER_MIN_ORDER"), (16, "100", "0.5", "ASK_DEPTH_UNDER_MIN_ORDER")):
            now = t0 + dt.timedelta(seconds=sec)
            runtime._trace_event(None, row(t0), {"ask": ask, "ask_size": size, "bid": "99", "bid_size": "5", "timestamp": now.timestamp() * 1000}, now, 0, why)
        runtime._trace_emit(7, "KRW-X", "EXPIRED", t0 + dt.timedelta(seconds=16))
        runtime._trace_emit(7, "KRW-X", "EXPIRED", t0 + dt.timedelta(seconds=17))      # a second flush finds nothing
    assert len(got) == 1 and got[0][3] == "UP_ORDER_TRACE_EXPIRED"
    data = got[0][4]
    assert data["events"] == 4 and data["whys"] == {"ASK_ABOVE_LIMIT": 2, "ASK_DEPTH_UNDER_MIN_ORDER": 2}
    assert [s["mark"] for s in data["samples"]] == [0, 5, 10, 15]
    assert data["last"]["depth_krw"] == 25                       # 0.5 * 0.5 coin * 100 won


def test_trace_is_bounded_and_never_raises():
    runtime._TRACE.clear()
    t0 = dt.datetime(2026, 12, 11, 9, 0, 0, tzinfo=KST)
    for i in range(runtime._TRACE_MAX + 50):
        runtime._trace_event(None, row(t0, i), {"ask": "1", "ask_size": "1"}, t0, 0, "X")
    assert len(runtime._TRACE) <= runtime._TRACE_MAX
    runtime._trace_event(None, {}, None, None, 0, "X")           # garbage in: swallowed
    runtime._trace_emit("bad", "KRW-X", "EXPIRED", None)


class FillTrace(base.MAOriginalNativePaperSimulation):
    def setUp(self):
        runtime._TRACE.clear()
        self._events = []
        self._patch = patch.object(runtime, "_record_v074_ma_observation", lambda *a: self._events.append(a))
        self._patch.start()
        self.addCleanup(self._patch.stop)
        super().setUp()

    def test_the_native_fill_writes_a_filled_trace(self):
        self.assertIn("UP_ORDER_TRACE_FILLED", [e[3] for e in self._events])
        trace = next(e[4] for e in self._events if e[3] == "UP_ORDER_TRACE_FILLED")
        self.assertEqual(trace["result"], "FILLED")
        self.assertTrue(trace["samples"])
