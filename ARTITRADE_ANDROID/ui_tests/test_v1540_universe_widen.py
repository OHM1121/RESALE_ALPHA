"""1.5.4: wider supply-demand scan universe (stored close ranking of D, no D+1 data) and a 50-per-market close-betting universe."""
import datetime as dt
import sys
import types
import pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "app/src/main/python"))
import universe_widen_v153 as uw  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))


def _service(tmp):
    return types.SimpleNamespace(root=tmp)


def _sessions(monkeypatch, days):
    try:
        import d_gmo_runtime
    except ImportError:
        pytest.skip("vendor core not in this environment")
    monkeypatch.setattr(d_gmo_runtime, "_in_session", lambda day, root: day in days)
    uw._STATE["fetched"].clear()


def test_after_1530_the_close_ranking_is_read_once_stored_and_merged(tmp_path, monkeypatch):
    _sessions(monkeypatch, {dt.date(2026, 12, 11)})
    calls = []
    fetch = lambda api: calls.append(1) or {"000001": ("KOSPI", "A"), "000002": ("KOSDAQ", "B")}
    prov = uw.make_provider(_service(tmp_path), lambda: object(), lambda: {"000001": ("KOSPI", "A")},
                            now=lambda: dt.datetime(2026, 12, 11, 15, 40, tzinfo=KST), fetch=fetch)
    assert set(prov()) == {"000001", "000002"}
    assert set(prov()) == {"000001", "000002"} and calls == [1]
    assert uw.load_wide(tmp_path, "2026-12-11")["000002"] == ("KOSDAQ", "B")


def test_a_failed_read_keeps_the_old_universe_and_does_not_retry_all_day(tmp_path, monkeypatch):
    _sessions(monkeypatch, {dt.date(2026, 12, 11)})
    boom = lambda api: (_ for _ in ()).throw(RuntimeError("down"))
    prov = uw.make_provider(_service(tmp_path), lambda: object(), lambda: {"1": ("KOSPI", "A")},
                            now=lambda: dt.datetime(2026, 12, 11, 16, 0, tzinfo=KST), fetch=boom)
    assert set(prov()) == {"1"} and set(prov()) == {"1"}


def test_before_1530_only_the_previous_days_file_is_used_never_a_new_ranking(tmp_path, monkeypatch):
    _sessions(monkeypatch, {dt.date(2026, 12, 10), dt.date(2026, 12, 11)})
    uw.save_wide(tmp_path, "2026-12-10", {"000009": ("KOSPI", "Z")})
    called = []
    prov = uw.make_provider(_service(tmp_path), lambda: object(), lambda: {"1": ("KOSPI", "A")},
                            now=lambda: dt.datetime(2026, 12, 11, 7, 0, tzinfo=KST), fetch=lambda a: called.append(1) or {})
    assert set(prov()) == {"1", "000009"} and called == []


def test_close_wrapper_maps_only_the_default_40():
    seen = []
    w = uw.close_wrapper(lambda universe, per_market=40: seen.append(per_market) or [])
    w([], 40); w([], 10)
    assert seen == [uw.CLOSE_PER_MARKET, 10] and uw.CLOSE_PER_MARKET * 2 <= 100


def test_depth_report_counts_rows_per_market_and_flags_a_short_answer(tmp_path):
    got = {("%06d" % i): ("KOSPI", "x") for i in range(150)}
    got.update({("9%05d" % i): ("KOSDAQ", "y") for i in range(200)})
    logged = []
    svc = types.SimpleNamespace(root=tmp_path, _log=lambda *a: logged.append(a))
    out = uw.report_depth(svc, tmp_path, "2026-12-11", got)
    assert (out["KOSPI"], out["KOSDAQ"], out["requested_per_market"], out["reached_requested"]) == (150, 200, 200, False)
    assert (tmp_path / "gmo_wide_rank_20261211.meta.json").exists() and logged and logged[0][0] == "WIDE_RANK_V154"
