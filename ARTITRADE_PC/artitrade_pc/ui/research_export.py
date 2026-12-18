"""Engine calls of the research area (no Qt): AI analysis (ai_strategy_analysis_v040.analyze) and the AI evidence ZIP
(android_ai_evidence_export_v046.build_reports -> android_research_bundle.make_bundle kind 'ai'), exactly the Java sequence of runAiAnalysis / exportBundleToFolder."""
import hashlib, importlib, json, pathlib, re, traceback
from .. import paths
from . import research_model as R
PART_BYTES = 29_000_000        # GPT_SAFE_ZIP_PART_BYTES of the phone (owner rule 2026-11-20: every part < 30 MB = 29,000,000 bytes)
_PART_NAME = re.compile(r"ARTITRADE_[A-Z]+_(RESEARCH|LEDGER_BACKUP|AI_DEEP)_[A-Za-z0-9_]+_PART_[0-9]{3}_OF_[0-9]{3}\.zip")

def _err(code, e=None): return {"ok": False, "error": code, "detail": f"{type(e).__name__}: {e}" if e else "", "message": code}

def run_ai_analysis(rec, market, strategy):
    """runAiAnalysis: analyse the EXACT selected strategy from the research + ledger packets the screen holds. Read-only; no order, no setting."""
    scope = f"{market}/{strategy}"
    if (market, strategy) not in R.ai_valid_scopes(): return _err("선택 전략 확인 필요")
    try:
        mod = importlib.import_module("ai_strategy_analysis_v040")
        from .. import model as M
        raw = mod.analyze(str(paths.ledger_dir()), market, strategy, json.dumps(R.research_node(rec, market, strategy), ensure_ascii=False, default=str), json.dumps(M.ledger(rec, market, strategy), ensure_ascii=False, default=str))
        report = json.loads(raw) if isinstance(raw, str) else raw
        if not report.get("ok", False) or report.get("scope") != scope:
            return {"ok": False, "error": "ANALYSIS_SCOPE", "message": report.get("message", "선택한 전략의 분석값이 아님"), "report": None}
        return {"ok": True, "report": report}
    except ModuleNotFoundError as e: return _err("전략 엔진 연결 전", e)
    except Exception as e:
        traceback.print_exc(); out = _err("분석 오류: " + type(e).__name__ + (f" · {e}" if str(e) else ""), e); return out

def export_ai_evidence(out_dir, scope, report, snapshot=None):
    """exportBundleToFolder(..., 'ai', reportsJson, aiScope): small metadata files + the complete original databases, split into <= 29 MB verified parts."""
    root = paths.ledger_dir()
    try:
        perf = {"ui_model_preload_ms": 0, "ui_prepared_rows": 0, "ui_cached_model_reused": False}
        modes = (snapshot or {}).get("market_trend_status")
        if isinstance(modes, dict): perf["market_trend_runtime"] = modes
        metadata = importlib.import_module("android_ai_evidence_export_v046").build_reports(str(root), scope, json.dumps(report, ensure_ascii=False, default=str), json.dumps(perf, ensure_ascii=False))
        out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True); prog = paths.state_dir() / "export_progress_ai.json"; prog.parent.mkdir(parents=True, exist_ok=True)
        raw = importlib.import_module("android_research_bundle").make_bundle(str(root), str(out), "all", PART_BYTES, str(prog), "ai", None, None, metadata)
        return _verified(raw, out)
    except Exception as e:
        traceback.print_exc(); return _err("EXPORT_FAILED", e)

def _verified(raw, out):
    """The phone's checks before a part counts as saved: list == count, safe name, size == manifest and <= 29,000,000 bytes, SHA-256 equal to the manifest."""
    info = json.loads(raw) if isinstance(raw, str) else raw; out = pathlib.Path(out)
    if not info.get("ok") or int(info.get("parts", 0)) <= 0: return _err("EXPORT_VERIFY_FAILED") | {"info": info}
    files = info.get("files") or []
    if len(files) != int(info.get("parts", 0)): return _err("EXPORT_PART_LIST_MISMATCH")
    for it in files:
        f = out / it["name"]
        if not _PART_NAME.fullmatch(it["name"]): return _err("EXPORT_UNSAFE_FILE_NAME")
        if not f.is_file() or f.stat().st_size != int(it["bytes"]) or f.stat().st_size > PART_BYTES: return _err("EXPORT_PART_SIZE_CHECK_FAILED")
        h = hashlib.sha256()
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""): h.update(chunk)
        if it.get("sha256") and h.hexdigest().lower() != str(it["sha256"]).lower(): return _err("EXPORT_SHA256_MISMATCH")
    return info

def export_research(out_dir, scope):
    """requestCombinedResearch / exportCombinedResearchToFolder: scope 'stock' | 'coin' | 'all' -> verified split ZIP parts (kind 'research') in out_dir."""
    if scope not in ("stock", "coin", "all"): return _err("EXPORT_SCOPE_INVALID")
    try:
        out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True); prog = paths.state_dir() / "export_progress_research.json"; prog.parent.mkdir(parents=True, exist_ok=True)
        raw = importlib.import_module("android_research_bundle").make_bundle(str(paths.ledger_dir()), str(out), scope, PART_BYTES, str(prog), "research", None, None, None)
        return _verified(raw, out)
    except Exception as e:
        traceback.print_exc(); return _err("EXPORT_FAILED", e)
