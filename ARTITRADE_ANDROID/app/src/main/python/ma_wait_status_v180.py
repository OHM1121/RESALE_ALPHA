"""1.8.0 (owner 2026-12-13: "why does the coin MA have no buy-wait and no holding?"): the answer on the screen, not in an export.

One line for the empty MA lists: the state of the two BTC gates (BTC against its 50-day average, BTC 24 h) and how many coin / time-frame checks of the last hour were turned down for which reason.
Read-only on the decision journal `execution_decisions_v074.sqlite3` and on the gate's own BTC numbers; nothing here decides anything.
"""
from __future__ import annotations
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

WHY = {
    "MA_V158_GATE_BTC_REGIME": "BTC가 50일선보다 충분히 아래가 아님",
    "MA_V158_GATE_BTC_24H": "BTC 24시간 수익률이 0% 미만",
    "MA_V158_GATE_COIN_RANGE": "코인 24시간 변동폭 부족",
    "MA_V158_GATE_STOP_DISTANCE": "손절선까지 거리가 너무 멂",
    "MA_V158_GATE_DATA_BTC_MISSING": "BTC 자료 없음",
    "MA_V158_GATE_DATA_BTC_DAY_STALE": "BTC 일봉 자료가 오래됨",
    "MA_V158_GATE_DATA_BTC_HOUR_STALE": "BTC 시간봉 자료가 오래됨",
    "OPERATIONAL_WATCH_HISTORY_MISSING": "봉 이력 부족",
}


def _why(code):
    code = str(code or "")
    if code in WHY:
        return WHY[code]
    for prefix, label in (("MA_10_TO_2_SECOND_DECISION", "신호 봉 마감 직전 10~2초 판정에서 조건 미달"), ("MA_PREWATCH_SMA_HISTORY", "봉 이력 부족(이동평균 계산 불가)"),
                          ("UP_BOOK_DEPTH_OR_TICKSIZE", "호가 잔량·호가단위 불충족"), ("MA_NO_FRESH_OBSERVED_TICK", "마감 직전 신선한 체결 없음"),
                          ("UP_RULE_", "MA 매수 신호 조건 불충족"), ("MA_V158_GATE_DATA", "게이트 자료 부족")):
        if code.startswith(prefix):
            return label
    if code.startswith("MA_V158_GATE_DATA"):
        return "게이트 자료 부족"
    return code[:40]


def summary(root, now=None, gate=None):
    """-> {'text': one Korean line, 'reasons': [[label, n], ...], 'btc': {...}} (never raises)."""
    now = float(now or time.time())
    out = {"at": int(now), "text": "", "reasons": [], "btc": {}}
    try:
        if gate is None:
            import ma_bear_gate_v158 as gate
            gate.ensure_started()
        breg, b24, why = gate.btc_context(__import__("datetime").datetime.fromtimestamp(now, __import__("datetime").timezone.utc))
        if not why:
            out["btc"] = {"vs_50d_pct": round(100 * breg, 2), "h24_pct": round(100 * b24, 2)}
        else:
            out["btc"] = {"error": why}
    except Exception as exc:
        out["btc"] = {"error": type(exc).__name__}
    counts = Counter()
    path = Path(root) / "execution_decisions_v074.sqlite3"
    try:
        if path.is_file():
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as c:
                for reason, n in c.execute("SELECT reason, COUNT(*) FROM decisions WHERE market='coin' AND strategy='ma' AND at>=? GROUP BY reason", (now - 3600,)):
                    counts[_why(reason)] += int(n)
    except sqlite3.Error:
        pass
    out["reasons"] = counts.most_common(4)
    b = out["btc"]
    if "vs_50d_pct" in b:
        head = "BTC 50일선 대비 %+.1f%% (통과 조건 -10.26%% 이하) · BTC 24시간 %+.1f%% (통과 조건 0%% 이상)" % (b["vs_50d_pct"], b["h24_pct"])
    else:
        head = "BTC 게이트 자료 확인 불가 (%s)" % b.get("error", "-")
    body = " / ".join("%s %d건" % (k, n) for k, n in out["reasons"]) or "최근 1시간 판정 기록 없음"
    out["text"] = "코인 MA 신규매수 상태 · %s · 최근 1시간 거절 사유: %s" % (head, body)
    try:
        import ma_signal_audit_v180 as _au
        line = _au.text(_au.last(root))
        if line:
            out["text"] += " · " + line
    except Exception:
        pass
    return out
