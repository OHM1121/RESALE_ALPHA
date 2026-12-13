"""Engine calls of the research area (no Qt): AI analysis (ai_strategy_analysis_v040.analyze) and the AI evidence ZIP
(android_ai_evidence_export_v046.build_reports -> android_research_bundle.make_bundle kind 'ai'), exactly the Java sequence of runAiAnalysis / exportBundleToFolder."""
import importlib, json, pathlib, traceback
from .. import paths
from . import research_model as R
PART_BYTES = 29 * 1024 * 1024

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
        info = json.loads(raw) if isinstance(raw, str) else raw
        if not info.get("ok") or int(info.get("parts", 0)) <= 0: return _err("EXPORT_VERIFY_FAILED") | {"info": info}
        return info
    except Exception as e:
        traceback.print_exc(); return _err("EXPORT_FAILED", e)
