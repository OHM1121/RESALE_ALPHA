"""0.4.2: the account card of 통합전략 - market state, the two accounts with their share, the next transfer, the savings and the two large-seed switches. Display only; a missing number is '—', never a made-up 0."""
from PySide6 import QtCore, QtWidgets
from . import theme as T
from .pages import RatioBar, card, label
from .. import model as M

REGIME_COLOR = {"MACRO_BULL": T.PROFIT, "TRANSITION": T.WAIT, "MACRO_BEAR": T.LOSS}

def _pct(v): return f"{v * 100:.0f}%" if M.finite(v) else "—"

def _cell(title, text, color=T.TEXT):
    box = QtWidgets.QFrame(); box.setStyleSheet("QFrame{background:#0b1018;border:1px solid #1c2636;border-radius:9px;}")
    lay = QtWidgets.QVBoxLayout(box); lay.setContentsMargins(9, 5, 9, 5); lay.setSpacing(1)
    lay.addWidget(label(title, 8.4, muted=True)); v = label(text, 9.8, color=color, bold=True); v.setWordWrap(True); lay.addWidget(v)
    return box

def status_line(u):
    """(text, is problem) of the daily scan: the owner must see a strategy that stands still."""
    s = u.get("status") or {}
    if s.get("error"): return f"점검 오류: {s['error']} (자동 재시도 {int(s.get('fails') or 0)}회)", True
    if not s: return "엔진 시작 뒤 첫 점검을 기다리는 중", False
    at = M.num(s, "last_scan_at")
    return "마지막 일봉 점검 " + (M.kst_text(int(at * 1000)) if M.finite(at) else "아직 없음") + " · 매일 09:03", False

def unified_card(u):
    frame, lay = card(margins=(14, 11, 14, 12), spacing=8)
    head = QtWidgets.QHBoxLayout(); head.setSpacing(8); head.addWidget(label("통합 계좌 현황", 11.2, bold=True))
    col = REGIME_COLOR.get(u.get("regime"), T.MUTED)
    chip = label("BTC 국면 · " + str(u.get("regime_title") or "확인 중"), 9, color=col, bold=True); chip.setStyleSheet(f"color:{col};background:#121a26;border:1px solid {col};border-radius:9px;padding:2px 9px;")
    head.addWidget(chip); head.addStretch(1); lay.addLayout(head)
    text, bad = status_line(u); sl = label(text, 8.8, color=T.LOSS if bad else None, muted=not bad); sl.setWordWrap(True); lay.addWidget(sl)
    if not u.get("ready"):
        lay.addWidget(label("첫 일봉 점검 뒤 계좌 A와 B의 비중이 표시됩니다.", 9.5, muted=True)); return frame
    acc = {a.get("id"): a for a in u.get("accounts") or []}; a, b = acc.get("LONG", {}), acc.get("SHORT", {})
    bar = RatioBar(T.STOCK, T.LOSS); wa, wb = M.num(a, "weight"), M.num(b, "weight"); tgt = M.num(u, "target_long_weight")
    bar.set(f"비중 · 목표 {_pct(tgt)} / {_pct(1 - tgt) if M.finite(tgt) else '—'}", wa if M.finite(wa) else 0, wb if M.finite(wb) else 0, f"A 현물 {_pct(wa)}", f"B 선물 {_pct(wb)}", animate=False); lay.addWidget(bar)
    for x, c in ((a, T.STOCK), (b, T.LOSS)):
        lay.addWidget(label(str(x.get("title") or "계좌"), 9.4, color=c, bold=True)); row = QtWidgets.QHBoxLayout(); row.setSpacing(6)
        for t, k in (("운용액", "active"), ("현금", "cash"), ("투자 중", "invested"), ("저축금고", "vault")): row.addWidget(_cell(t, M.won(M.num(x, k)), "#f5c36c" if k == "vault" else T.TEXT), 1)
        lay.addLayout(row)
    days = M.num(u, "next_transfer_days"); transit = M.num(u, "in_transit")
    nxt = f"이체 중 {M.won(transit)} · 다음 날 도착" if M.finite(transit) and transit > 0 else ("쿨다운 D-%d" % days if M.finite(days) and days > 0 else "가능 · 비중이 15%p 이상 벌어지면")
    row = QtWidgets.QHBoxLayout(); row.setSpacing(6); row.addWidget(_cell("다음 이체", nxt), 2)
    for s in u.get("switches") or []: row.addWidget(_cell(f"{s.get('title')} (2억원 이상)", "켜짐" if s.get("on") else "꺼짐", T.PROFIT if s.get("on") else T.MUTED), 1)
    lay.addLayout(row)
    skipped = [x for x in ((u.get("last_scan") or {}).get("skipped") or []) if isinstance(x, (list, tuple)) and len(x) == 3]
    if skipped:
        w = label("최근 점검에서 사지 않은 이유: " + ", ".join(f"{str(m).replace('KRW-', '') or '전체'} {why}" for _s, m, why in skipped[:8]) + (f" 외 {len(skipped) - 8}건" if len(skipped) > 8 else ""), 8.8, muted=True); w.setWordWrap(True); lay.addWidget(w)
    return frame
