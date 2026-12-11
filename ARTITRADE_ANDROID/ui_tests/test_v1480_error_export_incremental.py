"""1.4.9: the ERROR export leaves out bulk research databases and rows already exported."""
import json, sqlite3, sys, time, zipfile
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
sys.path.insert(0, str(ROOT))
import android_research_bundle as arb  # noqa: E402


def _db(path, rows=3):
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path)
    c.execute("create table t(a)")
    c.executemany("insert into t values (?)", [(i,) for i in range(rows)])
    c.commit(); c.close()


def _runtime(tmp_path, errors):
    root = tmp_path / "runtime"
    _db(root / "stock" / "PROJECTGMO_V1.0_research.sqlite3")
    _db(root / "stock" / "ANDROID_RESEARCH_OBSERVATIONS.sqlite3", 50)
    _db(root / "market_trend_v043.sqlite3", 20)
    (root / "stock" / "runtime_errors.jsonl").write_text(
        "\n".join(json.dumps(e) for e in errors) + "\n", encoding="utf8")
    return root


def _make(root, tmp_path, name, **kw):
    out = tmp_path / name
    out.mkdir()
    info = json.loads(arb.make_bundle(str(root), str(out), "stock", 29_000_000,
                                      None, "errors", None, None, None, **kw))
    zf = zipfile.ZipFile(info["files"][0]["path"] if isinstance(info["files"][0], dict)
                         else info["files"][0])
    idx = json.loads(zf.read("analysis/bundle_index.json"))
    return idx, zf


def _stamp(offset_h):
    return time.strftime("%Y-%m-%dT%H:%M:%S+09:00", time.localtime(time.time() - offset_h * 3600))


def test_first_error_export_skips_bulk_but_lists_it(tmp_path):
    root = _runtime(tmp_path, [{"seen_at": _stamp(100), "x": 1}])
    idx, _ = _make(root, tmp_path, "o1")
    assert "stock/PROJECTGMO_V1.0_research.sqlite3" in idx["sources"]
    assert "stock/ANDROID_RESEARCH_OBSERVATIONS.sqlite3" not in idx["sources"]
    assert "market_trend_v043.sqlite3" not in idx["sources"]
    skipped = {r["path"]: r for r in idx["skipped_bulk_sources"]}
    assert skipped["stock/ANDROID_RESEARCH_OBSERVATIONS.sqlite3"]["bytes"] > 0
    assert idx["all_original_rows_preserved"] is False
    # first export: no marker yet, every error row is sent
    assert idx["incremental_since"] == {}


def test_second_export_only_carries_new_error_rows(tmp_path):
    old = {"seen_at": _stamp(100), "x": "old"}
    root = _runtime(tmp_path, [old])
    _make(root, tmp_path, "o1")
    assert (root.parent / arb.ERROR_EXPORT_MARKER).is_file()
    rows = [old, {"seen_at": _stamp(1), "x": "new"}, {"x": "no stamp"}]
    (root / "stock" / "runtime_errors.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf8")
    idx, zf = _make(root, tmp_path, "o2")
    info = idx["incremental_since"]["stock/runtime_errors.jsonl"]
    assert info["rows_kept"] == 2 and info["rows_already_exported"] == 1
    text = zf.read("stock/runtime_errors.jsonl").decode("utf8")
    assert '"new"' in text and "no stamp" in text and '"old"' not in text
    # the phone's own log is never touched
    assert '"old"' in (root / "stock" / "runtime_errors.jsonl").read_text("utf8")


def test_full_history_sends_everything_and_keeps_marker(tmp_path):
    root = _runtime(tmp_path, [{"seen_at": _stamp(100), "x": "old"}])
    idx, zf = _make(root, tmp_path, "o1", full_history=True)
    assert "stock/ANDROID_RESEARCH_OBSERVATIONS.sqlite3" in idx["sources"]
    assert idx["skipped_bulk_sources"] == [] and idx["full_history"] is True
    assert not (root.parent / arb.ERROR_EXPORT_MARKER).exists()


def test_research_export_is_unchanged(tmp_path):
    root = _runtime(tmp_path, [{"seen_at": _stamp(100)}])
    out = tmp_path / "r"; out.mkdir()
    info = json.loads(arb.make_bundle(str(root), str(out), "stock", 29_000_000, None, "research"))
    first = info["files"][0]
    zf = zipfile.ZipFile(first["path"] if isinstance(first, dict) else first)
    idx = json.loads(zf.read("analysis/bundle_index.json"))
    assert "stock/ANDROID_RESEARCH_OBSERVATIONS.sqlite3" in idx["sources"]
    assert not (root.parent / arb.ERROR_EXPORT_MARKER).exists()
