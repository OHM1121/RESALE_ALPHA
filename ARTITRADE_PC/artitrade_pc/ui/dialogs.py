"""Dialogs of the phone: 강제매도 (showManualSellInfo / showManualPaperResult), 전략 운영 정지·재개 (showStrategyPauseDialog), API 키 입력."""
import threading, uuid
from PySide6 import QtCore, QtWidgets
from . import theme as T
from .. import model as M, edition

class _Bg(QtCore.QObject):
    done = QtCore.Signal(object)
def run_bg(fn, on_done):
    """Run fn off the GUI thread, deliver the result on the GUI thread."""
    b = _Bg()
    def _finish(r):
        b._keep = None; on_done(r)
    b.done.connect(_finish); b._keep = b
    def work():
        try: r = fn()
        except Exception as e: r = {"ok": False, "error": type(e).__name__, "detail": str(e)}
        b.done.emit(r)
    threading.Thread(target=work, daemon=True).start()

def manual_sell_fields(position, market, owner):
    """Extract (code, qty_str, pid_int) across every stock/coin strategy row shape (code/symbol/market, qty/quantity/holding_qty, id/position_id/source_position_id)."""
    p = position or {}
    code = ""
    for k in ("code", "symbol", "market"):
        v = str(p.get(k) or "").strip()
        if v and v not in ("stock", "coin"):
            code = v; break
    if market == "stock":
        if code.endswith("_NX"): code = code[:-3]
        if code.startswith("A") and len(code) == 7 and code[1:].isdigit(): code = code[1:]
    qty = ""
    for k in ("qty", "quantity", "holding_qty"):
        v = p.get(k)
        if v is not None and str(v).strip() != "":
            qty = str(v).strip(); break
    pid = -1
    for k in ("id", "position_id", "source_position_id"):
        v = p.get(k)
        if v is None or isinstance(v, bool) or str(v).strip() == "": continue
        try:
            n = int(str(v).strip())
            if n >= 0: pid = n; break
        except ValueError:
            pass
    return code, qty, pid

def manual_sell(parent, bridge, position, market, owner, on_finished=lambda: None):
    whole_only = owner in ("swap", "panic", "unified")
    d = QtWidgets.QDialog(parent); d.setWindowTitle(f"{M.name_of(position, market)} · {'실계좌' if edition.LIVE else '가상계좌'} 강제매도"); lay = QtWidgets.QVBoxLayout(d)
    note = QtWidgets.QLabel("실제 계좌에서 시장가로 팝니다. 장 전후에는 지정가로 팝니다." if edition.LIVE else "실제 수신 시세·호가로만 처리하며 원장에 기록합니다. 실계좌 주문은 실행하지 않습니다."); note.setWordWrap(True); lay.addWidget(note)
    opts = [("전량 (100%)", 100)] if whole_only else [("전량 (100%)", 100), ("절반 (50%)", 50), ("25%", 25)]; grp = QtWidgets.QButtonGroup(d); rbs = []
    for i, (t, pct) in enumerate(opts):
        rb = QtWidgets.QRadioButton(t); rb.setChecked(i == 0); grp.addButton(rb); lay.addWidget(rb); rbs.append((rb, pct))
    bb = QtWidgets.QDialogButtonBox(); ok = bb.addButton("매도 실행", QtWidgets.QDialogButtonBox.AcceptRole); bb.addButton("취소", QtWidgets.QDialogButtonBox.RejectRole); lay.addWidget(bb); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
    if d.exec() != QtWidgets.QDialog.Accepted: return
    pct = next(p for rb, p in rbs if rb.isChecked()); code, qty, pid = manual_sell_fields(position, market, owner)
    if not code or not qty or (owner != "gmo" and pid < 0):
        QtWidgets.QMessageBox.information(parent, "강제매도 확인 불가", "종목·보유수량·원장 ID를 확인할 수 없습니다."); return
    rid = str(uuid.uuid4()); req = {"market": market, "strategy": owner, "code": code, "position_id": pid, "expected_qty": qty, "percent": pct, "request_id": rid, "user_confirmed": True}
    def done(res):
        ok = bool(res.get("ok")); state = str(res.get("status", ""))
        awaiting, partial = ok and state.startswith("PENDING"), ok and state.startswith("PARTIAL")
        title = "강제매도 실패" if not ok else "강제매도 접수" if awaiting else "강제매도 부분체결" if partial else "강제매도 체결 확인"
        if not ok: msg = f"원인: {res.get('error', 'UNKNOWN')}\n상세: {res.get('detail', res.get('message', ''))}\n요청 ID: {rid}"
        elif awaiting: msg = f"매도 의도만 접수되었습니다. 체결 근거가 아직 기록되지 않아 실현손익에 반영하지 않습니다.\n주문 ID: {res.get('order_id', '미기록')}\n요청 ID: {rid}"
        elif partial: msg = f"가상계좌 원장에 확인된 수량만 부분매도 기록되었습니다.\n체결수량: {res.get('qty', '조회 필요')}\n체결가격: {res.get('price', '조회 필요')}\n미체결 수량은 원장과 대조 후 확인하십시오. 이 요청 ID로 자동 재주문하지 않습니다.\n요청 ID: {rid}"
        else: msg = f"가상계좌 원장에 매도 체결이 기록되었습니다.\n체결수량: {res.get('qty', '조회 필요')}\n체결가격: {res.get('price', '조회 필요')}\n요청 ID: {rid}"
        if ok and edition.LIVE: title, msg = "강제매도 접수", "실제 계좌에 매도 주문을 냅니다. 체결은 체결이력에 표시됩니다.\n지금 팔 수 없는 시간이면 다음 장이 열릴 때 팝니다."
        QtWidgets.QMessageBox.information(parent, title, msg); on_finished()
    run_bg(lambda: bridge.manual_paper_sell(req), done)

def _initial_pause_state(bridge):
    """Instant (<2ms) initial state for pause_dialog from RAM cache, last snapshot, or local strategy_pause_v0730.json."""
    st = getattr(bridge, "_last_pause_state", None)
    if isinstance(st, dict) and isinstance(st.get("markets"), dict):
        return st
    snap = getattr(bridge, "_last_good_snap", None)
    if isinstance(snap, dict):
        sp = snap.get("strategy_pause")
        if isinstance(sp, dict) and isinstance(sp.get("markets"), dict):
            return sp
    try:
        import json as _json
        from .. import paths as _paths
        p = _paths.ledger_dir() / "strategy_pause_v0730.json"
        paused = {}
        if p.is_file():
            raw = _json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("paused"), dict):
                paused = raw["paused"]
        catalog = {
            "coin": [("unified", "유니파이드 전략", ())],
            "stock": [("ma", "MA", () if edition.LIVE else ("5m", "30m", "60m", "day")), ("trend", "마켓트렌드", () if edition.LIVE else ("30m", "60m", "day")), ("gmo", "수급매매", ()), ("close", "종가베팅", ())],
        }
        markets = {}
        for m, items in catalog.items():
            rows = []
            for sid, lbl, frames in items:
                whole = f"{m}/{sid}/*" in paused
                rows.append({"id": sid, "label": lbl, "frames": list(frames), "paused": whole,
                             "paused_frames": [f for f in frames if f"{m}/{sid}/{f}" in paused]})
            markets[m] = rows
        return {"version": "STRATEGY_PAUSE_V0730", "markets": markets, "_local": True}
    except Exception:
        return None


def pause_dialog(parent, bridge):
    d = QtWidgets.QDialog(parent); d.setWindowTitle("전략 운영 (정지 · 재개)"); d.resize(520, 620); lay = QtWidgets.QVBoxLayout(d)
    note = QtWidgets.QLabel("체크 = 운영 중 · 끄면 새로 사지 않습니다."); note.setWordWrap(True); lay.addWidget(note)
    area = QtWidgets.QScrollArea(); area.setWidgetResizable(True); host = QtWidgets.QWidget(); body = QtWidgets.QVBoxLayout(host); area.setWidget(host); lay.addWidget(area, 1); boxes = {}; syncing = [False]; built = [False]; alive = [True]; status = QtWidgets.QLabel(""); lay.addWidget(status)
    d.finished.connect(lambda _=0: alive.__setitem__(0, False))
    def sync(state):
        if not alive[0]: return
        syncing[0] = True
        try:
            for market in ("coin", "stock"):
                for row in (state.get("markets") or {}).get(market, []):
                    sid, whole = row.get("id"), bool(row.get("paused")); b = boxes.get((market, sid, None))
                    if b: b.setChecked(not whole)
                    for f in row.get("frames") or []:
                        fb = boxes.get((market, sid, f))
                        if fb: fb.setChecked(not whole and f not in (row.get("paused_frames") or [])); fb.setEnabled(not whole)
        finally: syncing[0] = False
    def send(market, sid, frame, running):
        if syncing[0] or not alive[0]: return
        status.setText("적용 중…")
        def done(res):
            if not alive[0]: return
            if res.get("ok") and res.get("state"): sync(res["state"]); status.setText("적용 완료")
            else:
                err = str(res.get("error") or "")
                det = str(res.get("detail") or "")
                status.setText(f"변경 실패: {err} {det}".strip())
        run_bg(lambda: bridge.strategy_pause({"op": "set", "market": market, "strategy": sid, "frame": frame or "*", "paused": not running}), done)
    def build(state):
        if built[0] or not alive[0]: return
        built[0] = True
        for market, title in (("coin", "코인 · 업비트 현물 + 바이비트 선물"), ("stock", "주식")):
            h = QtWidgets.QLabel(title); h.setStyleSheet("font-weight:bold;font-size:13pt;padding-top:10px;color:#8fb8ff;"); body.addWidget(h)
            for row in (state.get("markets") or {}).get(market, []):
                sid = str(row.get("id") or "")
                if market == "coin" and sid in ("reference", "general", "trend", "sref", "sma"): continue
                if market == "stock" and sid in ("at", "reference"): continue
                lbl_txt = str(row.get("label") or sid)
                cb = QtWidgets.QCheckBox(lbl_txt); cb.setStyleSheet("font-weight:bold;padding:3px 0;"); cb.setChecked(not row.get("paused")); boxes[(market, sid, None)] = cb
                cb.toggled.connect(lambda on, m=market, s=sid: send(m, s, None, on)); body.addWidget(cb)
                for f in row.get("frames") or []:
                    ftxt = {"5m": "5분", "30m": "30분", "60m": "60분", "day": "일봉"}.get(f, f)
                    fb = QtWidgets.QCheckBox(f"    {lbl_txt} · {ftxt}"); fb.setChecked(not row.get("paused") and f not in (row.get("paused_frames") or [])); fb.setEnabled(not row.get("paused"))
                    boxes[(market, sid, f)] = fb; fb.toggled.connect(lambda on, m=market, s=sid, fr=f: send(m, s, fr, on)); body.addWidget(fb)
        body.addStretch(1)
    init_state = _initial_pause_state(bridge)
    if init_state:
        build(init_state)
        if init_state.get("_local"):
            status.setText("엔진 상태 동기화 중…")
    def loaded(res):
        if not alive[0]: return
        if res.get("ok") and res.get("state"):
            if built[0]: sync(res["state"])
            else: build(res["state"])
            status.setText("")
        else:
            err = str(res.get("error") or "")
            det = str(res.get("detail") or "")
            if built[0]:
                status.setText("저장된 운영 설정 표시 중 · 엔진 동기화 대기" if err == "ENGINE_NOT_READY" else f"엔진 동기화 지연 ({err})")
            else:
                msg = "\n엔진이 아직 시작 중입니다. 잠시 후 다시 열어 주세요." if err == "ENGINE_NOT_READY" else f"\n전략 운영 상태 조회 실패 ({err} {det})"
                body.addWidget(QtWidgets.QLabel(msg))
    run_bg(lambda: bridge.strategy_pause({"op": "get"}), loaded); close = QtWidgets.QPushButton("닫기"); close.clicked.connect(d.accept); lay.addWidget(close); d.exec()

def keys_dialog(parent, secrets, on_saved):
    d = QtWidgets.QDialog(parent); d.setWindowTitle("증권사 · 거래소 API 키"); d.resize(480, 0); lay = QtWidgets.QVBoxLayout(d)
    if edition.LIVE: lay.addWidget(QtWidgets.QLabel("저장하면 실제 계좌로 매매합니다. 출금 권한은 켜지 마세요."))
    form = QtWidgets.QFormLayout(); cur = secrets.get(); edits = {}
    for k, title in (("kiwoom_key", "키움 앱키"), ("kiwoom_secret", "키움 시크릿키"), ("upbit_access", "업비트 Access Key"), ("upbit_secret", "업비트 Secret Key")) + ((("bybit_key", "바이비트(선물) API Key"), ("bybit_secret", "바이비트(선물) API Secret")) if edition.LIVE else ()):
        e = QtWidgets.QLineEdit(); e.setEchoMode(QtWidgets.QLineEdit.Password); e.setPlaceholderText("저장됨 (바꾸려면 새로 입력)" if cur.get(k) else "미입력"); form.addRow(title, e); edits[k] = e
        if edition.LIVE and not edition.LIVE_STOCK and k.startswith("kiwoom"): e.setEnabled(False); e.setPlaceholderText("꺼 둠")
    lay.addLayout(form); bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel); lay.addWidget(bb); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
    if d.exec() != QtWidgets.QDialog.Accepted: return
    new = {k: e.text().strip() for k, e in edits.items() if e.text().strip()}
    if not new: return
    try: secrets.set(**new)
    except Exception as ex: QtWidgets.QMessageBox.warning(parent, "키 저장 실패", f"{type(ex).__name__}: {ex}"); return
    on_saved(new)


def trade_detail(parent, row, market, strategy_title, kind):
    """거래 상세: when, price, quantity, result and WHY (explained reason + the original code kept verbatim). kind: 'position' | 'execution' | 'pending'."""
    if str(row.get("position_uid") or "").startswith("UNIFIED:") or strategy_title.startswith("유니파이드"): strategy_title = M.unif_tag(row)
    side = {"position": "매수", "pending": "매수"}.get(kind) or M.trade_side(row); d = QtWidgets.QDialog(parent); d.setWindowTitle(f"{M.name_of(row, market)} · {strategy_title} · {side}"); d.resize(560, 560); lay = QtWidgets.QVBoxLayout(d)
    rows = [("시각", M.kst_full(next((row[k] for k in M._TS_KEYS if row.get(k) not in (None, "")), None))), ("구분", side)]
    price = M.num(row, "price", "fill_price", "avg_price", "entry_price", "buy_price")
    qty = M.num(row, "qty", "quantity", "filled_qty", "holding_qty"); pnl = M.exec_profit(row) if kind == "execution" else M.pos_pnl(row) if kind == "position" else float("nan")
    rows += [("가격", M.price_of(row, price)), ("수량", f"{qty:,.8g}" if M.finite(qty) else "—"), ("손익", M.signed_won(pnl)), ("사유", M.trade_reason(row, side)), ("원본 판단코드", M.raw_reason(row, side) or "기록 없음")]
    form = QtWidgets.QFormLayout()
    for k, v in rows:
        l = QtWidgets.QLabel(str(v)); l.setWordWrap(True); l.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); form.addRow(k, l)
    lay.addLayout(form); import json
    raw = QtWidgets.QPlainTextEdit(json.dumps(row, ensure_ascii=False, indent=1, default=str)); raw.setReadOnly(True); raw.setFont(T.app_font(8.5)); lay.addWidget(QtWidgets.QLabel("원장 원본 행")); lay.addWidget(raw, 1)
    b = QtWidgets.QPushButton("닫기"); b.clicked.connect(d.accept); lay.addWidget(b); d.exec()


class _ImportProgressSignals(QtCore.QObject):
    progress = QtCore.Signal(int, str)
    finished = QtCore.Signal(object)


def run_import_with_progress(parent=None):
    """Modal progress dialog with a real horizontal QProgressBar + elapsed timer while importer.apply_pending() restores the ledger."""
    import time as _time
    from .. import importer, paths
    d = QtWidgets.QDialog(parent)
    d.setWindowTitle("ARTITRADE · 원장 가져오기")
    d.setMinimumWidth(520)
    d.setWindowFlags(d.windowFlags() & ~QtCore.Qt.WindowCloseButtonHint)
    lay = QtWidgets.QVBoxLayout(d); lay.setContentsMargins(20, 18, 20, 16); lay.setSpacing(10)
    hdr = QtWidgets.QLabel("원장 백업을 복원하는 중입니다…"); hdr.setStyleSheet("font-weight:bold;font-size:13pt;"); lay.addWidget(hdr)
    dst_lbl = QtWidgets.QLabel(f"저장 경로: {paths.data_root()}"); dst_lbl.setStyleSheet(f"color:{T.MUTED};font-size:9.5pt;"); dst_lbl.setWordWrap(True); lay.addWidget(dst_lbl)
    bar = QtWidgets.QProgressBar(); bar.setRange(0, 100); bar.setValue(0); bar.setTextVisible(True); bar.setFixedHeight(24)
    bar.setStyleSheet(f"QProgressBar{{background:{T.SURFACE_HIGH};border:1px solid {T.LINE};border-radius:8px;text-align:center;color:{T.TEXT};font-weight:bold;}}QProgressBar::chunk{{background:{T.PROFIT};border-radius:7px;}}")
    lay.addWidget(bar)
    step_lbl = QtWidgets.QLabel("준비 중…"); step_lbl.setWordWrap(True); lay.addWidget(step_lbl)
    el_lbl = QtWidgets.QLabel("경과 시간: 00:00 · 정상 진행 중"); el_lbl.setStyleSheet(f"color:{T.MUTED};font-size:9.5pt;"); lay.addWidget(el_lbl)
    btn = QtWidgets.QPushButton("확인"); btn.setEnabled(False); btn.setVisible(False); btn.clicked.connect(d.accept); lay.addWidget(btn)
    t0 = _time.monotonic(); state = {"done": False, "res": None}
    timer = QtCore.QTimer(d)
    def _tick():
        if state["done"]: return
        sec = int(_time.monotonic() - t0)
        el_lbl.setText(f"경과 시간: {sec // 60:02d}:{sec % 60:02d} · 정상 진행 중 (창을 닫지 마세요)")
    timer.timeout.connect(_tick); timer.start(500)
    sig = _ImportProgressSignals(d)
    def _on_prog(pct, text):
        bar.setValue(max(0, min(100, int(pct)))); step_lbl.setText(str(text))
    def _on_done(res):
        state["done"] = True; state["res"] = res; timer.stop()
        sec = int(_time.monotonic() - t0)
        if isinstance(res, dict) and res.get("ok"):
            bar.setValue(100)
            hdr.setText("원장 가져오기 완료")
            step_lbl.setStyleSheet(f"color:{T.PROFIT};font-weight:bold;")
            step_lbl.setText(f"복원 완료 (DB {res.get('databases', '?')}개 · 체결 {res.get('executions', 0):,}건) — 잠시 후 메인 화면을 엽니다.")
            el_lbl.setText(f"소요 시간: {sec // 60:02d}:{sec % 60:02d}")
            btn.setVisible(True); btn.setEnabled(True)
            QtCore.QTimer.singleShot(1400, d.accept)
        else:
            hdr.setText("원장 가져오기 실패 (기존 원장은 유지됨)")
            step_lbl.setStyleSheet(f"color:{T.LOSS};font-weight:bold;")
            reason = (res or {}).get("reason", "UNKNOWN") if isinstance(res, dict) else "UNKNOWN"
            detail = (res or {}).get("detail", "") if isinstance(res, dict) else str(res)
            step_lbl.setText(f"사유: {reason}\n{detail}".strip())
            el_lbl.setText(f"소요 시간: {sec // 60:02d}:{sec % 60:02d} · 위 오류를 확인하세요.")
            btn.setText("닫기"); btn.setVisible(True); btn.setEnabled(True)
    sig.progress.connect(_on_prog); sig.finished.connect(_on_done)
    def _work():
        try: res = importer.apply_pending(on_progress=lambda p, t: sig.progress.emit(int(p), str(t)))
        except Exception as e: res = {"ok": False, "reason": "IMPORT_EXCEPTION", "detail": f"{type(e).__name__}: {e}"}
        sig.finished.emit(res)
    threading.Thread(target=_work, name="ledger-import", daemon=True).start()
    d.exec()
    return state["res"]
