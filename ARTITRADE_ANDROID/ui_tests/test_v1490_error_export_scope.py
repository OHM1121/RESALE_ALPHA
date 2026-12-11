"""1.4.9: error export per button: stock = stock rows only, coin = coin rows only, all = everything."""
import json, sqlite3, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
sys.path.insert(0, str(ROOT))
import android_research_bundle as arb  # noqa: E402


def _runtime(tmp):
    root = tmp / "runtime"
    (root / "stock").mkdir(parents=True); (root / "coin").mkdir()
    for d in ("stock", "coin"):
        c = sqlite3.connect(root / d / "x.sqlite3"); c.execute("create table t(a)"); c.execute("insert into t values (1)"); c.commit(); c.close()
    c = sqlite3.connect(root / "execution_decisions_v074.sqlite3")
    c.execute("create table decisions(event_key text primary key, market text, symbol text)")
    c.executemany("insert into decisions values (?,?,?)", [("a", "stock", "005930"), ("b", "stock", "000660"), ("c", "coin", "KRW-BTC"), ("d", "other", "Z")])
    c.execute("create table cohort_segments(id integer primary key, market text)"); c.execute("create table cohort_positions(segment_id int, identity text)")
    c.executemany("insert into cohort_segments values (?,?)", [(1, "stock"), (2, "coin")]); c.executemany("insert into cohort_positions values (?,?)", [(1, "s"), (2, "c")])
    c.commit(); c.close()
    return root


def _export(root, tmp, scope):
    out = tmp / ("o_" + scope); out.mkdir()
    info = json.loads(arb.make_bundle(str(root), str(out), scope, 29_000_000, None, "errors", None, None, None))
    f = info["files"][0]; zf = zipfile.ZipFile(f["path"] if isinstance(f, dict) else f)
    idx = json.loads(zf.read("analysis/bundle_index.json"))
    ex = tmp / ("x_" + scope); ex.mkdir(); zf.extractall(ex)
    return idx, ex


def _rows(ex, sql):
    c = sqlite3.connect(ex / "execution_decisions_v074.sqlite3"); r = c.execute(sql).fetchall(); c.close(); return r


def test_stock_button_only_stock_rows(tmp_path):
    root = _runtime(tmp_path); idx, ex = _export(root, tmp_path, "stock")
    assert sorted(r[0] for r in _rows(ex, "select market from decisions")) == ["other", "stock", "stock"]
    assert _rows(ex, "select identity from cohort_positions") == [("s",)]
    assert not (ex / "coin").exists()


def test_coin_button_only_coin_rows(tmp_path):
    root = _runtime(tmp_path); idx, ex = _export(root, tmp_path, "coin")
    assert sorted(r[0] for r in _rows(ex, "select market from decisions")) == ["coin", "other"]
    assert _rows(ex, "select identity from cohort_positions") == [("c",)]
    assert not (ex / "stock").exists()


def test_all_button_keeps_everything_and_original_untouched(tmp_path):
    root = _runtime(tmp_path); idx, ex = _export(root, tmp_path, "all")
    assert len(_rows(ex, "select market from decisions")) == 4
    _export(root, tmp_path, "stock")
    c = sqlite3.connect(root / "execution_decisions_v074.sqlite3"); assert c.execute("select count(*) from decisions").fetchone()[0] == 4; c.close()


def test_marker_is_per_button(tmp_path):
    root = _runtime(tmp_path)
    assert arb._error_export_cutoff(root, "stock") is None
    arb._write_error_export_marker(root, 1_800_000_000_000, 1, "stock")
    assert arb._error_export_cutoff(root, "stock") is not None
    assert arb._error_export_cutoff(root, "all") is None      # a stock export must not hide rows from the all-button export
    assert arb._error_export_cutoff(root, "coin") is None
    arb._write_error_export_marker(root, 1_800_000_100_000, 2, "all")
    assert arb._error_export_cutoff(root, "stock") is not None and arb._error_export_cutoff(root, "all") is not None
