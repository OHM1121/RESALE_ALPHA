"""1.5.0: the post-exit case notes carry the final SELL's reason and price."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "app/src/main/python"))
import post_exit_sources_v053 as src  # noqa: E402


def test_note_has_reason_and_price():
    n = src.exit_note({"reason": "LOOKBACK_LOW_CLOSE_STOP", "price": 81400.0})
    assert n == "|reason=LOOKBACK_LOW_CLOSE_STOP|exit_price=81400"
    assert len("Source-confirmed final SELL" + n) <= 120


def test_note_handles_missing_and_long_values():
    assert src.exit_note(None) == "" and src.exit_note({}) == ""
    n = src.exit_note({"reason": "A|B" + "x" * 200, "fill_price": "0.00012345"})
    assert "|" not in n.split("reason=")[1].split("|exit_price")[0]
    assert len("Source-confirmed final SELL" + n) <= 120


def test_note_flows_into_a_registered_case(tmp_path):
    import post_exit_high_v053 as high, datetime as dt, sqlite3
    t = high.Tracker(tmp_path)
    note = "Source-confirmed final SELL" + src.exit_note({"reason": "HOLD_EXPIRED", "price": 99.5})
    exit_at = (dt.datetime.now(high.KST) - dt.timedelta(hours=2)).isoformat()
    t.register("coin", "ma", "30m", "KRW-X", "ACTUAL_FILLED", 100, exit_at, "coin/x:position:1:r", exit_evidence="CONFIRMED", notes=note)
    got = sqlite3.connect(str(t.path)).execute("select notes from cases").fetchone()[0]
    assert "reason=HOLD_EXPIRED" in got and "exit_price=99.5" in got
