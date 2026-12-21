"""0.3.33: 뉴스매매 > 데일리 / 주간 / 월간 hierarchy for the four screens (dashboard, holdings, buy-wait, fill history). Pure Python (no Qt), so it is unit-testable.

The engine writes every news row with `strategy: "news"`, `news_tier: DAILY|WEEKLY|MONTHLY` and `news_tag: "뉴스매매 > 데일리"` (news_execution_bridge). This module
only reads them: tier of a row, the screen filter, the Korean wait / exit texts and the per-tier summary. Rows of other strategies are never changed."""
from __future__ import annotations

import math

TIERS = (("DAILY", "데일리"), ("WEEKLY", "주간"), ("MONTHLY", "월간"))
TIER_KO = dict(TIERS)
FILTERS = (("all", "전체"), ("news", "뉴스매매 전체"), ("DAILY", "뉴스매매 > 데일리"), ("WEEKLY", "뉴스매매 > 주간"), ("MONTHLY", "뉴스매매 > 월간"))
ROOT = "뉴스매매"
SLOT_MAX = 5
SEED = 2_000_000

REASON_KO = {
    "BEFORE_0910_OPENING_NOISE": "09:10 이전 (장초반 허수 구간)", "QUOTE_STAMPED_BEFORE_0910": "09:10 이전 시세라 사용 안 함", "AFTER_1520_CLOSING_AUCTION": "15:20 이후 (종가 단일가)",
    "NO_QUOTE": "호가 수신 대기", "NO_PREVIOUS_CLOSE": "전일 종가 확인 대기", "ASK1_ABOVE_LIMIT": "매도1호가가 지정가보다 높음", "ASK1_QTY_TOO_SMALL": "매도1호가 잔량 부족",
    "STATUS_UNKNOWN": "종목 상태(거래정지·관리종목) 확인 대기", "SLOT_LIMIT_5": "5슬롯 가득 참", "SEED_LIMIT_2000000": "시드 2,000,000원 한도 초과",
    "GAP_UP_OVER_LIMIT": "전일 대비 갭상승 한도 초과 (추격 금지, 내려오면 진입)", "GAP_UP_OVER_7PCT": "전일 대비 +7% 초과 갭상승 (이전 규칙)",
    "DAILY_DIRECTIVE_NOT_TODAY": "데일리 지시서 날짜가 오늘이 아님", "SUPERSEDED_BY_NEWER_DIRECTIVE": "새 지시서로 대체됨",
    "PRIORITY_BELOW_2": "3순위 이하 (1·2순위만 매수)", "DIRECTIVE_OLDER_THAN_7_DAYS": "7일 지난 지시서",
    "TRADING_VALUE_UNKNOWN": "당일 거래대금 확인 대기", "TRADING_VALUE_TOO_LOW": "당일 거래대금 기준 미달", "TRADING_HALTED": "거래정지 종목", "ADMINISTRATIVE_ISSUE": "관리종목", "INVESTMENT_WARNING_OR_RISK": "투자경고·위험 종목",
    "MAX_LOSS_PER_STOCK": "1종목 최대 손실 한도 초과", "NO_STOP_LOSS": "손절가 없음", "CODE_ALREADY_HELD_OR_WAITING": "이미 보유·대기 중인 종목", "INVALID_CODE": "종목코드 오류",
    "VALID_UNTIL_PASSED": "유효시간 지남", "WAITING_FOR_ENTRY_CONDITIONS": "진입 조건 대기",
    "INDEX_SHOCK_BUY_HOLD": "지수 급락으로 신규 매수 보류", "INDEX_NOT_READ": "지수 확인 대기", "SAME_ORDER_ALREADY_FILLED": "이미 체결된 같은 주문", "NOT_YET_DIRECTIVE_DATE": "지시서 날짜 전 (해당일에 진입)",
}
EXIT_KO = {"FLASH_DROP": "급락 즉시매도", "STOP_LOSS": "손절", "LEADER_BREAK": "대장주 이탈 청산", "TAKE_PROFIT_50": "1차 목표 분할익절", "TRAILING_STOP": "트레일링 스톱", "TIME_STOP": "타임스톱", "ENTRY": "진입",
           "BREAKEVEN_AFTER_TP1": "1차 목표 도달 후 본절 전량매도", "GEM_FORCE_EXIT": "GEM 즉시 전량청산", "GEM_PARTIAL_EXIT": "GEM 분할청산", "ATR_TRAIL": "ATR 이탈 청산", "MA5_BREAK": "5일선 이탈 청산",
           "CLIMAX_TURNOVER": "거래대금 클라이맥스 청산", "RESISTANCE_WICK": "저항선 윗꼬리 청산", "INDEX_SHOCK": "지수 급락 이익실현", "DEAD_MOMENTUM": "3일 모멘텀 소멸 청산"}


def is_news(row):
    if not isinstance(row, dict): return False
    return str(row.get("strategy") or "").lower() == "news" or str(row.get("news_tag") or "").startswith(ROOT)


def tier_of(row):
    if not isinstance(row, dict): return ""
    t = str(row.get("news_tier") or "").upper()
    return t if t in TIER_KO else ""


def tag_of(row):
    """`뉴스매매 > 데일리` for a news row, "" for every other row."""
    if not is_news(row): return ""
    t = tier_of(row)
    return str(row.get("news_tag") or "") or (f"{ROOT} > {TIER_KO[t]}" if t else ROOT)


def matches(row, flt):
    if flt in (None, "", "all"): return True
    if flt == "news": return is_news(row)
    return is_news(row) and tier_of(row) == flt


def filter_rows(rows, flt):
    return [r for r in rows if matches(r, flt)]


def explain_reason(text):
    """Korean text for the reason codes of the guard (comma separated) and the exit reasons; unknown text is kept as it is."""
    s = str(text or "").strip()
    if not s: return ""
    parts = [p.strip() for p in s.split(",") if p.strip()]
    return " · ".join(REASON_KO.get(p) or EXIT_KO.get(p) or p for p in parts)


def news_ledger(rec):
    l = (((rec or {}).get("stock") or {}).get("news") or {}).get("ledger")
    return l if isinstance(l, dict) else {}


def last_read_text(rec):
    """'마지막 읽기 12:05 · 새 지시서 0건' from the engine's news ledger ('' before the first read)."""
    r = ((news_ledger(rec).get("news") or {}).get("last_read")) or {}
    at = str(r.get("at") or "")
    if not at: return ""
    if r.get("folder") == "FOLDER_NOT_FOUND": return f"마지막 읽기 {at[11:16]} · 지시서 폴더를 찾지 못함"
    return f"마지막 읽기 {at[11:16]} · 새 지시서 {int(r.get('new') or 0)}건"


def news_present(rec):
    """True only when the engine delivered a readable news ledger (no news file yet -> nothing new appears on any screen)."""
    l = news_ledger(rec)
    st = str((l.get("load_diagnostic") or {}).get("stage", "")).upper()
    return bool(l) and st == "OK"


def _f(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else 0.0
    except (TypeError, ValueError):
        return 0.0


def tier_summary(rec, flt="all"):
    """Per tier (and the total) for the dashboard card: held, pending, closed, invested, realized, unrealized. flt picks one tier or all."""
    l = news_ledger(rec)
    tiers = ((l.get("news") or {}).get("tiers")) or {}
    out = []
    for key, ko in TIERS:
        t = tiers.get(key) or {}
        out.append({"tier": key, "label": ko, "held": int(_f(t.get("held"))), "pending": int(_f(t.get("pending"))), "closed": int(_f(t.get("closed"))), "invested": _f(t.get("invested")),
                    "realized": _f(t.get("realized")), "unrealized": _f(t.get("unrealized"))})
    shown = [x for x in out if flt in ("all", "news", x["tier"])]
    total = {k: sum(x[k] for x in shown) for k in ("held", "pending", "closed", "invested", "realized", "unrealized")}
    n = l.get("news") or {}
    return {"tiers": out, "shown": shown, "total": total, "slots_used": int(_f(n.get("slots_used"))), "slots_max": int(_f(n.get("slots_max")) or SLOT_MAX), "seed": _f(n.get("seed_krw")) or SEED}
