"""Start-up preload progress = showBoot / startupReadinessTick / renderMeasuredStartupProgress / updateOriginalStockLoadingCounter / preloadWatchdog / finishPreload
and readableFeedReadiness / readableBackgroundHealth of the phone. REAL measured work only: the percent is done/total of the engine's own audited work units
(+ the per-stock loading counter), never a guessed 16/38/60/94 %; the ETA appears only after a measured rate. A bounded watchdog (40 s) leaves the cover with a
partial note: broker outages / holidays never trap the user, and nothing is marked fresh by leaving."""
import math, time

PRELOAD_WATCHDOG_MS = 40_000
BACKGROUND_HEARTBEAT_FRESH_MS = 14_000
AUDIT_SCHEMA = "ARTITRADE_VERIFIED_PRELOAD_AUDIT_V016"

def _i(d, k, default=0):
    try: return int((d or {}).get(k, default))
    except (TypeError, ValueError): return default
def _b(d, k): return bool((d or {}).get(k, False))

def ui_ready(records):
    """uiSnapshot.totals.size() >= 6: at least six strategy ledgers are present in the display records."""
    n = 0
    for m in ("stock", "coin"):
        for node in ((records or {}).get(m) or {}).values():
            if isinstance(node, dict) and isinstance(node.get("ledger"), dict) and node["ledger"]: n += 1
    return n >= 6

class PreloadTracker:
    def __init__(self, now_wall_ms=None, now_mono_ms=None):
        self.started_wall = int(now_wall_ms if now_wall_ms is not None else time.time() * 1000); self.started_mono = int(now_mono_ms if now_mono_ms is not None else time.monotonic() * 1000)
        self.finished = False; self.engine_ready = False; self.exit_note = ""
        self.units_done = self.units_total = 0; self.display_percent = 0; self.rate_done = -1; self.rate_at = 0
        self.stock_total = 0; self.stock_loaded = 0; self.native_audit_seen = False; self.native_audit_ready = False; self.missing_cause = ""
        self.stage = "기존 주문원장·주식/코인 엔진 시작 중"; self.detail = ""; self.eta = ""; self.percent_text = "0% · 작업량 확인 중"
    # --- updateOriginalStockLoadingCounter
    def _stock_counter(self, feed):
        if self.finished or not isinstance(feed, dict): return
        total, done = _i(feed, "preload_stock_total", 0), _i(feed, "preload_stock_done", -1)
        if total <= 0 or done < 0 or done > total: return
        if self.stock_total != total:
            if self.stock_total > 0: return                       # the denominator is frozen per load run
            self.stock_total = total
        self.stock_loaded = max(self.stock_loaded, done)
    # --- renderMeasuredStartupProgress
    def _render(self, done, total, detail, now_mono):
        if self.finished: return
        self.units_done, self.units_total = max(0, done), max(0, total)
        pct = int(min(99, (100 * min(done, total)) // total)) if total > 0 else 0
        self.display_percent = max(self.display_percent, pct)
        self.percent_text = f"{self.display_percent}% · {done} / {total} 작업" if total > 0 else "0% · 작업량 확인 중"
        self.detail = detail or ""
        if self.rate_done < 0 or done < self.rate_done: self.rate_done, self.rate_at = done, now_mono
        gain, elapsed = done - self.rate_done, now_mono - self.rate_at; self.eta = ""
        if gain >= 2 and elapsed >= 1500 and total > done:
            sec = math.ceil((total - done) * elapsed / (1000.0 * gain))
            if 0 < sec < 86400: self.eta = f"남은 시간 약 {sec // 60:02d}:{sec % 60:02d}"
    # --- startupReadinessTick
    def tick(self, snapshot, records, now_wall_ms=None, now_mono_ms=None):
        """One 0.9 s tick. Returns the view dict; `finished` flips once (engine_ready tells whether everything was verified)."""
        now_wall = int(now_wall_ms if now_wall_ms is not None else time.time() * 1000); now_mono = int(now_mono_ms if now_mono_ms is not None else time.monotonic() * 1000)
        if self.finished: return self.view()
        try:
            ready = (snapshot or {}).get("startup_preload_v081") if isinstance(snapshot, dict) else None
            recorded = _i(ready, "updated_at_ms", 0)
            new_obs = recorded >= self.started_wall - 1200 and recorded <= now_wall + 1500 and now_wall - recorded < 8500
            stock, coin = (ready or {}).get("stock"), (ready or {}).get("coin")
            engine = bool(ready) and new_obs and _b(ready, "engine_initialized")
            stock_required = isinstance(stock, dict) and _b(stock, "keys_present") and _b(stock, "session_required")
            stock_ready = (not stock_required) or (engine and _b(stock, "ws_ready") and _i(stock, "subscriptions") > 0)
            coin_ready = engine and isinstance(coin, dict) and _b(coin, "ws_ready") and _b(coin, "ws_supervisor_running") and _i(coin, "subscriptions_requested") > 0
            coin_gate, stock_gate = (coin or {}).get("preload") if isinstance(coin, dict) else None, (stock or {}).get("preload") if isinstance(stock, dict) else None
            coin_warm = isinstance(coin_gate, dict) and _b(coin_gate, "ready"); stock_warm = (not stock_required) or (isinstance(stock_gate, dict) and _b(stock_gate, "ready"))
            hist = (ready or {}).get("rsi_history") or {}; ch, sh = hist.get("coin") or {}, hist.get("stock") or {}
            coin_loaded, coin_total, stock_loaded, stock_total = _i(ch, "rsi20_ready"), _i(ch, "candidate_frames"), _i(sh, "rsi20_ready"), _i(sh, "candidate_frames")
            urdy = ui_ready(records)
            stage = "기존 주문원장·주식/코인 엔진 시작 중"
            if engine:
                stage = "원장/화면 준비 완료 · 실시간 시세 연결 확인 중" if urdy else "거래원장 무결성 및 전략별 화면 데이터 준비 중"
                if not stock_ready: stage = "키움 KRX/NXT 실시간 구독 승인 대기"
                elif not coin_ready: stage = "업비트 단일 WebSocket 체결가 수신 대기 · 과거봉 병행"
                else: stage = f"주식·코인 실시간 시세 연결 확인 · RSI20 확정봉 {stock_loaded}/{stock_total}(주식), {coin_loaded}/{coin_total}(코인)"
            self.stage = stage
            audit = (ready or {}).get("work_audit"); audited = isinstance(audit, dict) and audit.get("schema") == AUDIT_SCHEMA and _i(audit, "work_units_total") > 0
            done_m = total_m = 0; detail = []
            feed = (snapshot or {}).get("stock_feed") if isinstance(snapshot, dict) else None
            if audited:
                units, total = _i(audit, "work_units_done"), _i(audit, "work_units_total"); hs = audit.get("official_history") or {}; sb, cb = hs.get("stock") or {}, hs.get("coin") or {}
                verified = f"공식 확정봉 주식 {_i(sb, 'ready')}/{_i(sb, 'required')} · 코인 {_i(cb, 'ready')}/{_i(cb, 'required')}"
                self.missing_cause = str(audit.get("first_missing") or ""); self.native_audit_ready = _b(audit, "ready"); self.native_audit_seen = True
                self._stock_counter(feed); done_m += units; total_m += total; detail.append(verified)
            else:
                self.missing_cause = "원본 사전점검 결과 수신 대기"; self._stock_counter(feed)
            if self.stock_total > 0:
                done_m += self.stock_loaded; total_m += self.stock_total; detail.append(f"주식 로딩 {self.stock_loaded} / {self.stock_total}종목")
            if total_m > 0:
                total_m += 1; done_m += 1 if urdy else 0; self._render(done_m, total_m, "\n".join(detail), now_mono)
            elif engine: self._render(0, 0, stage, now_mono)
            elif self.units_total == 0: self.detail = stage                          # before native counts arrive only the stage text is shown, no guessed percent
            if engine and urdy and stock_ready and coin_ready and coin_warm and stock_warm and audited and self.native_audit_ready and self.stock_total > 0 and self.stock_loaded == self.stock_total:
                self.exit_note = ""; self._finish(True)
        except Exception:
            if now_mono - self.started_mono > PRELOAD_WATCHDOG_MS - 1500: self.exit_note = "연결상태 확인 불가 · 백그라운드 재연결 유지"
        if not self.finished and now_mono - self.started_mono >= PRELOAD_WATCHDOG_MS: self.watchdog()
        return self.view()
    def watchdog(self):
        """preloadWatchdog: a bounded escape hatch; no quote is marked fresh."""
        if self.finished: return
        self.exit_note = "사전점검 부분완료 · " + ((self.missing_cause or "확정봉·시세·호가") + (" · 백그라운드 복구 중" if self.missing_cause else " 백그라운드 복구 중"))
        self._finish(False)
    def _finish(self, engine_ready):
        """finishPreload: never advertise 100 % unless the last per-stock proof exists."""
        self.finished = True; self.engine_ready = engine_ready
        if self.stock_total > 0 and self.stock_loaded == self.stock_total: self.display_percent = 100; self.percent_text = f"100% · {self.units_done} / {self.units_total} 작업"
    def view(self):
        return {"finished": self.finished, "engine_ready": self.engine_ready, "percent": self.display_percent, "percent_text": self.percent_text, "stage": self.stage, "detail": self.detail,
                "eta": self.eta, "exit_note": self.exit_note, "done": self.units_done, "total": self.units_total}

def readable_feed_readiness(snapshot, now_ms=None):
    """readableFeedReadiness: per-market readiness from the engine snapshot; an old value can never claim WS LIVE."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    try:
        pre = (snapshot or {}).get("startup_preload_v081")
        if not isinstance(pre, dict): return "시세: 원본 서비스 연결상태 확인 중"
        at = _i(pre, "updated_at_ms")
        if at <= 0 or abs(now_ms - at) > 10_000: return "시세: 최근 실시간 연결 확인 없음 · 재연결 점검 중"
        stock, coin = pre.get("stock"), pre.get("coin"); hist = pre.get("rsi_history") or {}; sh, ch = hist.get("stock") or {}, hist.get("coin") or {}
        if not isinstance(stock, dict): s_line = "주식 WS 상태 미확인"
        elif not _b(stock, "keys_present"): s_line = "주식 API 키 미등록"
        elif not _b(stock, "session_required"): s_line = "주식 장외/휴장 · WS 체결 필수 아님"
        elif _b(stock, "ws_ready"): s_line = f"주식 WS 구독 정상 · {_i(stock, 'subscriptions')}종목"
        else: s_line = "주식 WS 연결/구독 확인 중"
        if isinstance(coin, dict) and _b(coin, "ws_ready"): c_line = f"코인 WS 실제 체결가 정상 · {_i(coin, 'subscriptions_requested')}종목 구독"
        elif isinstance(coin, dict) and _b(coin, "ws_session"): c_line = "코인 WS 연결됨 · 실제 체결가 수신 대기"
        else: c_line = "코인 WS 연결/복구 중"
        gate = (coin or {}).get("preload") if isinstance(coin, dict) else None
        warm = "업비트 공식 과거봉 사전점검 완료" if isinstance(gate, dict) and _b(gate, "ready") else "업비트 공식 과거봉·원장 점검 중"
        return f"{s_line}\n{c_line}\n{warm}\nRSI20 확정봉 주식 {_i(sh, 'rsi20_ready')}/{_i(sh, 'candidate_frames')} · 코인 {_i(ch, 'rsi20_ready')}/{_i(ch, 'candidate_frames')}"
    except Exception as e: return f"시세 연결상태 갱신 중 · {type(e).__name__}"

def readable_background_health(health, entry_kind="", now_ms=None):
    """readableBackgroundHealth: `health` = {last_heartbeat_ms, service_running, cpu_lock (sleep guard), wifi_lock (n/a)}."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000); last = _i(health, "last_heartbeat_ms"); age = -1 if last <= 0 else max(0, now_ms - last) // 1000
    fresh = last > 0 and 0 <= now_ms - last <= BACKGROUND_HEARTBEAT_FRESH_MS and _b(health, "service_running")
    lock = " · 절전 방지 " + ("유지" if _b(health, "cpu_lock") else "해제")
    restart = {"PROCESS_RESTARTED": " · 프로그램 재시작 감지", "ACTIVITY_RECREATED": " · 화면 재생성 감지"}.get(entry_kind, "")
    return ("엔진 동작" if fresh else "엔진 확인 필요") + " · 마지막 동작 " + ("신호 없음" if age < 0 else f"{age}초 전") + lock + restart
