"""PC replacement of StrategyRuntimeBridge / UnifiedTradingService action handlers (plan M2). Same names, same JSON in / out; every call is serialised
by a lock like Java's `synchronized`. Never raises into the GUI: failures come back as {"ok": false, "error": ...}. PAPER only: setLive(True) is refused (R28)."""
import json, threading, time, traceback
from . import edition

def _err(code, e=None):
    return {"ok": False, "error": code, "detail": (f"{type(e).__name__}: {e}" if e else "")}

class Bridge:
    def __init__(self, host):
        self.host = host; self.lock = threading.RLock(); self.ui_lock = threading.Lock(); self.snap_lock = threading.Lock(); self.results = {}; self.sell_outstanding = 0    # request_id -> result (what SharedPreferences "artitrade_manual_sale_v085" kept)
    def _mod(self): return self.host.mod if self.host and self.host.started else None
    def _call(self, name, *args, lock=None, module=None):
        m = module or self._mod()
        if m is None: return _err("ENGINE_NOT_READY")
        try:
            with (lock or self.lock): r = getattr(m, name)(*args)
            return json.loads(r) if isinstance(r, str) else (r if isinstance(r, dict) else {"ok": True, "value": r})
        except Exception as e:
            traceback.print_exc(); return _err("ENGINE_CALL_FAILED:" + name, e)
    # --- reads (hub_records_ui has its own lock in Java: it must not wait behind an order) ---
    def snapshot(self):
        r = self._call("snapshot", lock=self.snap_lock)
        if isinstance(r, dict) and "started" not in r:
            r["started"] = bool(self.host and self.host.started)
        return r
    def _engine_records(self): return self._call("hub_records_ui", lock=self.ui_lock)
    def hub_records_ui(self):
        r = self._engine_records()
        if edition.LIVE:
            from . import live; r = live.show(r)
        return r
    def price_snapshot(self): return self._call("price_snapshot_v089", lock=self.ui_lock)
    def score_snapshot(self): return self._call("score_snapshot_v005", lock=self.ui_lock)
    # --- actions ---
    def _fresh_qty(self, market, strategy, code, pid):
        try:
            rec = self._engine_records()
            from . import model as M
            for p in M.calc_stats(rec, market, strategy).positions:
                p_code = str(p.get("code") or p.get("symbol") or p.get("market") or "").strip()
                if market == "stock":
                    if p_code.endswith("_NX"): p_code = p_code[:-3]
                    if p_code.startswith("A") and len(p_code) == 7 and p_code[1:].isdigit(): p_code = p_code[1:]
                if p_code != code: continue
                if strategy != "gmo":
                    p_id = next((int(str(p[k]).strip()) for k in ("id", "position_id", "source_position_id") if p.get(k) not in (None, "") and str(p[k]).strip().isdigit()), -1)
                    if p_id != pid: continue
                for qk in ("qty", "quantity", "holding_qty"):
                    if p.get(qk) not in (None, ""): return str(p[qk]).strip()
        except Exception:
            pass
        return ""

    def manual_paper_sell(self, request: dict):
        """Paper wallet only; requires user_confirmed (the dialog sets it). The result is kept under its request id like the phone did."""
        import uuid as _uuid
        rid = str(request.get("request_id") or "")
        if not request.get("user_confirmed"): res = _err("MANUAL_SELL_CONFIRMATION_REQUIRED")
        elif self._mod() is None: res = _err("PAPER_STRATEGY_NOT_RUNNING")
        else:
            began = time.time(); self.sell_outstanding += 1
            if edition.LIVE:                                   # the screen shows the real quantity; the engine checks its own
                own = self._fresh_qty(request.get("market"), request.get("strategy"), str(request.get("code") or ""), int(request.get("position_id", -1)))
                if own: request = dict(request, expected_qty=own)
            try:
                res = self._call("manual_paper_sell", json.dumps(request, ensure_ascii=False))
                if not res.get("ok") and str(res.get("error") or "").endswith("QTY_CHANGED_RECONFIRM"):
                    fresh = self._fresh_qty(request.get("market"), request.get("strategy"), str(request.get("code") or ""), int(request.get("position_id", -1)))
                    if fresh and fresh != str(request.get("expected_qty") or ""):
                        retry_req = dict(request, expected_qty=fresh, request_id=str(_uuid.uuid4()))
                        res = self._call("manual_paper_sell", json.dumps(retry_req, ensure_ascii=False))
                if not res.get("ok") and "NOT_OPEN" in str(res.get("error") or ""):
                    res["detail"] = "이미 청산된 포지션입니다. 화면을 새로고침해 확인하세요. (" + str(res.get("error") or "") + ")"
                if edition.LIVE and not res.get("ok"):         # the real holding does not wait for the strategy's book
                    from . import live
                    if live.force(request): res = {"ok": True, "status": "FILLED"}
            finally: self.sell_outstanding -= 1
            if "ok" not in res: res = _err("MANUAL_SELL_RESULT_INVALID")
            res["elapsed_ms"] = int((time.time() - began) * 1000)
        res["request_id"] = rid; res["completed_at"] = int(time.time() * 1000); self.results[rid] = res; return res
    def strategy_pause(self, request: dict):
        lk = self.lock if isinstance(request, dict) and request.get("op") == "set" else self.snap_lock
        return self._call("strategy_pause_v0730", json.dumps(request), lock=lk)
    def gmo_immediate_buy(self, code: str): return self._call("gmo_immediate_buy_v145", json.dumps({"code": code}))
    def set_trend_manual(self, market, enabled):
        if market not in ("stock", "coin"): return _err("INVALID_TREND_MARKET")
        return self._call("set_trend_manual", market, bool(enabled))
    def set_live(self, market, enabled):
        if enabled: return _err("SIMULATED_ACCOUNT_ONLY_NO_BROKER_ORDERS")      # same refusal as StrategyRuntimeBridge.setLive
        return self._call("set_live", market, False)
    def operation_snapshot(self): return self._call("snapshot", module=getattr(self.host, "ops", None))

    # --- account (operation) settings: latest explicitly saved values outrank the engine snapshot, like unified_operation_v076 on the phone ---
    def _op_file(self):
        from . import paths; return paths.state_dir() / "operation_settings_v076.json"
    def operation_settings(self):
        f = self._op_file()
        try:
            if f.is_file():
                d = json.loads(f.read_text(encoding="utf-8"))         # 0.4.4: a file saved before 유니파이드 전략 / 뉴스매매 had a seed gets their rows
                d.setdefault("coin", {}).setdefault("unified", {"seed": 8_000_000, "max_positions": 14}); d.setdefault("stock", {}).setdefault("news", {"seed": 2_000_000, "max_positions": 5})
                return d
        except Exception: pass
        snap = self.operation_snapshot(); s = snap.get("settings") or {}
        return s
    def apply_operation(self, settings: dict):
        """Validate (positive whole seed, max_positions >= 1), keep the saved copy, then hand the same JSON string to android_operation_bridge.apply."""
        def walk(d, path=""):
            for k, v in d.items():
                if isinstance(v, dict):
                    if "seed" in v or "max_positions" in v:
                        for key, lo in (("seed", 1), ("max_positions", 1)):
                            if key in v and (not isinstance(v[key], int) or isinstance(v[key], bool) or v[key] < lo): raise ValueError(f"{path}{k}.{key} 값 확인: {v[key]!r}")
                    walk(v, f"{path}{k}.")
        try: walk(settings)
        except ValueError as e: return _err("OPERATION_VALUE_INVALID", e)
        f = self._op_file(); f.parent.mkdir(parents=True, exist_ok=True); tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(settings, ensure_ascii=False), encoding="utf-8"); import os; os.replace(tmp, f)
        return self._call("apply", json.dumps(settings, ensure_ascii=False), module=getattr(self.host, "ops", None))

    # --- exports: the engine's own bundler writes the split ZIP parts (<= 29 MB each, SHA-256 listed); the PC needs no SAF copy step ---
    PART_BYTES = 29 * 1024 * 1024
    def export_bundle(self, out_dir, scope="all", kind="research"):
        """kind: 'research' | 'errors' (scope 'stock' | 'coin', carries only what is new, R31) | 'ledger' (전체 원장 백업). Returns the make_bundle info dict."""
        import importlib, pathlib
        from . import paths
        if kind not in ("research", "errors", "ledger"): return _err("EXPORT_KIND_INVALID")
        if kind == "errors" and scope not in ("stock", "coin"): return _err("EXPORT_SCOPE_INVALID")
        out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True); prog = paths.state_dir() / f"export_progress_{kind}.json"; prog.parent.mkdir(parents=True, exist_ok=True)
        try:
            mod = importlib.import_module("android_research_bundle")
            raw = mod.make_bundle(str(paths.ledger_dir()), str(out), scope, self.PART_BYTES, str(prog), kind, None, None, None)
            info = json.loads(raw) if isinstance(raw, str) else raw
            if not info.get("ok") or int(info.get("parts", 0)) <= 0: return _err("EXPORT_VERIFY_FAILED") | {"info": info}
            return info
        except Exception as e: traceback.print_exc(); return _err("EXPORT_FAILED", e)
