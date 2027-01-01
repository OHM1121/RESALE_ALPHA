"""1.7.4 (owner 2026-12-13): the buy / sell basis WITH NUMBERS for the 스와핑 / 마켓패닉 ledgers (every leg: 롱, 숏, 채움).

Read-only join on the position id of the row the screen opened; nothing is inferred - a number that the ledger did not keep is not written.
Returns {'verified_trade_basis': text} or {}.
"""
from __future__ import annotations
import datetime as dt
import math
import sqlite3
from contextlib import closing
from pathlib import Path

DB = {"swap": "coin/swap/swap_paper.sqlite3", "panic": "coin/panic/panic_paper.sqlite3"}
KST = dt.timezone(dt.timedelta(hours=9))
RULES = {
    "swap": {"LONG": ("롱", "후보4 · RSI(2) 10 미만, BTC 50일선 위, 같은 날 5% 이상 내린 코인 6개 이상", "지정가 신호 종가 4% 아래"),
             "FLUSH": ("롱", "후보6 · RSI(2) 10 미만, BTC 50일선 아래, 5일 수익률 -30% 이상, 같은 날 5% 이상 내린 코인 6개 이상", "지정가 신호 종가 8% 아래"),
             "SHORT": ("숏", "후보1 · RSI(2) 95 초과, BTC 50일선 아래, 같은 날 5% 이상 오른 코인 6개 이상", "지정가 신호 종가 1% 위"),
             "FILL": ("채움", "BTC 1시간 수익률 -2% 이하(급락 직전 BTC 60m RSI 65 이하)일 때 BTC보다 더 내린 코인", "시장가")},
    "panic": {"PANIC": ("롱", "패닉 · 극단적 저평가 지표 3개 이상과 5일 수익률 -30%~-20%", "지정가 다음 시가 5% 아래"),
              "REL": ("롱", "상대 저평가 · BTC 대비 z -2 이하", "다음 시가 시장가"),
              "FILL": ("채움", "BTC 1시간 수익률 -2% 이하(급락 직전 BTC 60m RSI 65 이하)일 때 BTC보다 더 내린 코인", "시장가")},
}
EXIT = {"MA5": "종가가 5일 평균 반대편", "TIME": "보유기간 종가", "NO_DATA": "시세 중단으로 마지막 종가 정리", "TP": "+3% 지정가 매도 체결",
        "TIME_24H": "24시간 경과 시장가 정리", "TIME_14D": "14일째 종가", "STOP_20": "-20% 손절", "MANUAL": "강제매도(사용자 확인, 가상계좌 시장가)", "TIME_30D": "30일째 종가", "YIELD": "다른 전략 진입에 자리를 내줌", "TARGET": "목표 도달", "TRAIL": "고점 추적 매도", "CLOSE": "보유기간 종가"}


def _f(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _p(v):
    x = _f(v)
    return "미기록" if x is None else ("%.8g" % x)


def _kst(ts):
    try:
        return dt.datetime.fromtimestamp(int(ts), KST).strftime("%m-%d %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return "미기록"


def _day(d):
    try:
        return dt.datetime.fromtimestamp(int(d) * 86400, KST).strftime("%m-%d")
    except (TypeError, ValueError, OverflowError, OSError):
        return "미기록"


def from_hub(root, strategy, pid, side):
    if strategy == "unified":
        import unified_hub_v042
        return unified_hub_v042.basis(root, pid, side)
    path = Path(root) / DB.get(strategy, "")
    if strategy not in DB or not path.is_file():
        return {}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as con:
            con.row_factory = sqlite3.Row
            cols = {r[1] for r in con.execute("PRAGMA table_info(swap_positions)")}
            row = con.execute("SELECT * FROM swap_positions WHERE id=?", (int(pid),)).fetchone()
    except (sqlite3.Error, OSError, ValueError, TypeError):
        return {}
    if row is None:
        return {}
    p = dict(row)
    kind, cond, how = RULES[strategy].get(str(p.get("side") or "").upper(), ("", "", ""))
    rsi = _f(p.get("rsi"))
    parts = []
    if str(side).upper() in ("SELL", "매도"):
        ek = str(p.get("exit_kind") or "")
        parts.append("매도 · %s(%s)" % (EXIT.get(ek, ek or "사유 미기록"), kind))
        parts.append("매수가 %s → 매도가 %s" % (_p(p.get("entry")), _p(p.get("exit_price"))))
        if _f(p.get("net_pct")) is not None:
            parts.append("실현 %+.2f%% (수수료·슬리피지 반영)" % _f(p.get("net_pct")))
        if _f(p.get("funding_pct")):
            parts.append("펀딩 %+.3f%%" % _f(p.get("funding_pct")))
        e_at, x_at = int(p.get("entry_at") or 0), int(p.get("exit_at") or 0)
        if e_at > 0 and x_at >= e_at:
            h = (x_at - e_at) / 3600.0                                  # the real hold: from the real buy to the real sell
            parts.append("보유 %.1f시간 (%s → %s)" % (h, _kst(e_at), _kst(x_at)))
        elif p.get("exit_day") and p.get("entry_day"):
            late = 1 if ek in ("TIME", "NO_DATA", "TIME_14D", "TIME_30D") else 0
            parts.append("보유 %d일 (실제 체결 시각 확인 중, 일봉 기준 %s 09:00 → %s 09:00)" % (max(0, int(p["exit_day"]) + late - int(p["entry_day"])), _day(p["entry_day"]), _day(int(p["exit_day"]) + late)))
    else:
        parts.append("매수 · %s" % cond)
        if rsi is not None and str(p.get("side")).upper() != "FILL":
            parts.append("신호일 RSI(2) %.1f" % rsi)
        elif rsi is not None:
            parts.append("BTC 1시간 대비 코인 1시간 %.1f%%" % (100 * rsi))
        parts.append("%s %s" % (how, _p(p.get("limit_price"))) if p.get("limit_price") else how)
        parts.append("체결가 %s" % _p(p.get("entry")))
        if int(p.get("entry_at") or 0) > 0:
            parts.append("체결 시각 %s (5분봉 기준)" % _kst(p["entry_at"]))
        if _f(p.get("spread")):
            parts.append("가정 스프레드 %.2f%%" % (100 * _f(p.get("spread"))))
        if p.get("signal_day"):
            parts.append("신호일 %s" % _day(p["signal_day"]))
    return {"verified_trade_basis": " · ".join(parts)}
