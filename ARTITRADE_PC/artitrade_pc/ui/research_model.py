"""Pure (no Qt) ports of the research / score / AI-analysis / market logic of the phone:
ResearchScoreGrid, ResearchBandSelection, HistorySelection (frame/strategy tags), UnifiedVisualActivity.research()/researchBuyCell/researchSellCell/
researchGoalVerified/researchPopupValues/researchListValues/scoreListValues/timeOf/lateScore/marketTrades and the market-score-plane rule of renderMarket.
Nothing here writes a ledger or an order."""
import datetime as dt, math, re
from dataclasses import dataclass, field
from .. import model as M
from .. import analysis as A

NAN = float("nan")
KST = M.KST
finite = M.finite

# ------------------------------------------------------------------ generic row helpers (UnifiedVisualActivity)
def first_value(row, *keys):
    """firstValue: first field that exists, is not null / empty / 'null'."""
    if not isinstance(row, dict): return None
    for k in keys:
        v = row.get(k)
        if v is not None and str(v).strip() and str(v).strip().lower() != "null": return v
    return None

def bool_of(row, *keys):
    """bool(): first present key decides; 'NOT_FILLED' / 'UNFILLED' / 'NO_FILL' / 'FALSE' / 'pending' / 미체결 are negative."""
    for k in keys:
        if k in row and row[k] is not None:
            v = row[k]
            if isinstance(v, bool): return v
            raw = str(v).strip().lower()
            if raw in ("1", "true", "yes", "filled", "completed", "매수완료", "체결완료"): return True
            if raw in ("0", "false", "no", "not_filled", "unfilled", "no_fill", "pending", "미체결", "미매수"): return False
    return False

def target_of(row):
    """target(): True / False / None (unknown) from the first target-like field."""
    for k in ("target_hit", "hit_target", "target_reached", "goal_hit", "reached", "touched_target", "success", "prebuy_target_touched_at"):
        if k in row and row[k] is not None:
            v = row[k]
            if isinstance(v, bool): return v
            s = str(v).strip().lower()
            if not s: continue
            if s == "1" or any(w in s for w in ("true", "hit", "reach", "success", "도달", "성공")): return True
            if s == "0" or any(w in s for w in ("false", "fail", "실패")): return False
    return None

def outcome_of(row):
    """outcome string as the phone derives it: the stored one, else HIT / MISS / PENDING from target()."""
    o = str(row.get("outcome", "") or "")
    if o: return o
    t = target_of(row)
    return "PENDING" if t is None else "HIT" if t else "MISS"

def is_trend_row(row):
    if not isinstance(row, dict): return False
    mode = str(row.get("entry_mode", "")).upper(); status = str(row.get("status", "")).upper(); id_ = str(row.get("id", "")); reason = str(row.get("reason", "")).upper()
    return (str(row.get("strategy", "")).lower() == "trend" or "MARKET_TREND" in mode or "마켓트렌드" in mode or status.startswith("TREND_") or id_.startswith("MT43:") or id_.startswith("MT54:") or reason.startswith("MARKET_TREND_"))

def belongs(row, m, s):
    if m == "coin" or s in ("close", "ma"): return True
    t = ""
    for k in ("strategy", "strategy_name", "engine", "tf", "mode", "account", "bucket"):
        v = str(row.get(k, "")).lower()
        if v: t = v; break
    if s == "gmo": return "gmo" in t or "수급" in t
    return not any(w in t for w in ("ma", "gmo", "close", "cw", "종가", "수급"))

# ------------------------------------------------------------------ HistorySelection
def frame_norm(raw):
    x = str(raw or "").strip().lower()
    return {"5m": "5m", "5min": "5m", "5": "5m", "5분": "5m", "30m": "30m", "30min": "30m", "30": "30m", "30분": "30m", "60m": "60m", "60min": "60m", "60": "60m", "1h": "60m", "1시간": "60m",
            "day": "day", "1d": "day", "d": "day", "daily": "day", "일봉": "day"}.get(x, "")
def frame_label(f):
    return {"5m": "5분봉", "30m": "30분봉", "60m": "1시간봉", "day": "일봉"}.get(frame_norm(f), "시간봉 미분류")
def strategy_tag(strategy, tf):
    if strategy == "gmo": return "수급매매"
    if strategy == "close": return "종가베팅"
    if strategy == "trend": return "마켓트렌드 · " + frame_label(tf)
    if strategy == "unified": return "통합전략"
    if strategy == "swap": return "스와핑"
    if strategy == "panic": return "마켓패닉"
    if strategy == "sref": return "기준봉(S) · " + frame_label(tf)
    if strategy == "sma": return "MA(S) · " + frame_label(tf)
    return ("MA · " if strategy == "ma" else "기준봉 · ") + frame_label(tf)
def filter_label(f):
    return {"current": "현재 전략", "all": "전체", "gmo": "수급매매", "close": "종가베팅"}.get(f) or frame_label(f)
def history_matches(strategy, tf, flt):
    if not flt or flt == "all": return True
    if flt in ("gmo", "close"): return flt == strategy
    if strategy in ("gmo", "close"): return False
    return flt == frame_norm(tf)
def time_frame_of(row):
    return frame_norm(next((str(row[k]) for k in ("tf", "timeframe", "frame", "account_frame", "strategy_tf") if row.get(k) not in (None, "", "null")), ""))
def tf_label(tf): return {"5m": "5분", "30m": "30분", "60m": "1시간", "day": "일봉"}.get(tf, tf)

_ROW_TS = ("filled_at", "executed_at", "fill_time", "trade_time", "exit_at", "sold_at", "closed_at", "ts", "time", "at", "timestamp", "created_at", "buy_at", "entry_at", "entry_ts",
           "ref_ts", "ref_at", "reference_ts", "event_date", "gmo_event_date", "event_day")
def row_timestamp(row):
    return M.to_ms(first_value(row, *_ROW_TS))

# ------------------------------------------------------------------ TradeExplanation.kst / formatKst / researchMoment
_OUT = "%Y-%m-%d %H:%M:%S"
def trade_kst(raw, naive_utc=False):
    """TradeExplanation.kst: real KST rendering of an epoch, ISO + offset/Z or a documented naive zone."""
    if raw is None: return "체결시각 미기록"
    s = str(raw).strip()
    if not s or s.lower() == "null": return "체결시각 미기록"
    def fmt(d): return d.astimezone(KST).strftime(_OUT) + " KST"
    try:
        if re.fullmatch(r"\d{13}", s): return fmt(dt.datetime.fromtimestamp(int(s) / 1000, dt.timezone.utc))
        if re.fullmatch(r"\d{10}", s): return fmt(dt.datetime.fromtimestamp(int(s), dt.timezone.utc))
        if re.fullmatch(r"\d{8}", s): return fmt(dt.datetime.strptime(s, "%Y%m%d").replace(tzinfo=KST))
        zone = dt.timezone.utc if naive_utc else KST
        if re.fullmatch(r"\d{14}", s): return fmt(dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=zone))
        if re.fullmatch(r"\d{12}", s): return fmt(dt.datetime.strptime(s, "%Y%m%d%H%M").replace(tzinfo=zone))
    except ValueError: pass
    explicit = s.replace(" ", "T")
    if explicit.endswith("TUTC"): explicit = explicit[:-4] + "Z"
    if explicit.endswith("TKST"): explicit = explicit[:-4] + "+09:00"
    try:
        d = dt.datetime.fromisoformat(explicit.replace("Z", "+00:00"))
        if d.tzinfo is not None: return fmt(d)
    except ValueError: pass
    local = s.replace("T", " ")
    for pat in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M"):
        try: return fmt(dt.datetime.strptime(local, pat).replace(tzinfo=dt.timezone.utc if naive_utc else KST))
        except ValueError: pass
    return "시각 형식 확인 필요"

def format_kst(v):
    t = trade_kst(v, False)
    return "미기록" if t.startswith("시각 형식") or t.startswith("체결시각 미기록") else t

def research_moment(v):
    """A date-only D-day is not a UTC instant and must not shift calendar day."""
    if v is None: return "미기록"
    raw = str(v).strip()
    if not raw or raw.lower() == "null": return "미기록"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw): return raw
    if re.fullmatch(r"\d{8}", raw): return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    return format_kst(v)

def time_of(row, for_strategy):
    keys = (("event_date", "gmo_event_date", "event_day", "at", "ts") if for_strategy == "gmo" else
            ("buy_at", "entry_at", "entry_ts", "buy_ts", "first_buy_at", "at", "ts") if for_strategy == "close" else
            ("ref_ts", "ref_at", "reference_ts", "reference_at", "base_candle_time", "bar_at", "selected_ref_at", "signal_at", "entry_at", "buy_at", "created_at", "at", "ts"))
    for k in keys:
        v = row.get(k)
        if v is not None and str(v) != "":
            f = format_kst(v)
            if f != "미기록": return f
    return "미기록"
def ref_label(for_strategy): return "사건일" if for_strategy == "gmo" else "매수시각" if for_strategy == "close" else "기준시각"
def btc_tag(row):
    t = str((row or {}).get("btc_follow", "") or "").strip()
    return f"  ·  {t}" if t else ""
def reason_of(row): return M.trade_reason(row, "판단")
def score_of(row): return M.num(row, "score", "gmo_score_at_signal", "original_score", "signal_score")

# ------------------------------------------------------------------ research() port + rows
def _tree(rec, m, s): return ((rec or {}).get(m) or {}).get(s) or {}
def research_node(rec, m, s):
    """research(snapshot, m, s): the research packet of a strategy (items + summaries)."""
    if s == "trend":
        local = rec or {}; tr = _tree(local, m, "trend").get("research") or {}
        legacy = ((local.get("market_trend_research") or {}).get(m)) or []; cur = tr.get("items") or []; merged = []; seen = set()
        for src in (cur, legacy):
            for r in src or []:
                if not isinstance(r, dict) or not is_trend_row(r): continue
                key = str(r.get("id") or "") or repr(sorted(r.items(), key=lambda kv: kv[0]))
                if key not in seen: seen.add(key); merged.append(r)
        out = dict(tr); out.update(items=merged, signals=len(merged), loaded_items=len(merged), source_total=len(merged), load_status="OK"); return out
    if m == "coin" and s in ("swap", "panic", "unified", "sref", "sma"): return {}
    if m == "coin": return _tree(rec, "coin", "ma" if s == "ma" else "general").get("research") or {}
    if s == "close": return _tree(rec, "stock", "cw").get("research") or {}
    at = _tree(rec, "stock", "at").get("research") or {}
    if s == "ma":
        nested = at.get("ma")
        if isinstance(nested, dict): return nested
        led = M.ledger(rec, "stock", "ma"); return {"items": led.get("research") or []}
    if s == "gmo": return at.get("gmo") if isinstance(at.get("gmo"), dict) else {}
    return at

def research_items(rec, m, s):
    """calculateStats' research filter: trend keeps its rows, others drop trend rows and rows that do not belong to the strategy."""
    rs = research_node(rec, m, s); items = rs.get("items")
    if items is None and s == "ma": items = M.ledger(rec, m, s).get("research")
    out = []
    for r in items or []:
        if isinstance(r, dict) and (s == "trend" or ((m == "coin" or s == "close" or belongs(r, m, s)) and not is_trend_row(r))): out.append(r)
    return out

@dataclass
class HistoryRow:
    row: dict; source: str; frame: str; at: int

def research_rows(rec, m, s, flt="current", legacy=False):
    """Rows for the 개별 연구 판단 근거 list. NOTE (deviation, see parity doc): the phone's selectedHistory('research') is never filled (prepareHistories has no research kind), so its list is always
    empty; the PC fills it from the research items of the scope, which is what the screen was written for."""
    if legacy and s == "ma":
        node = M.ledger(rec, m, "ma").get("legacy_history") or {}; items = [r for r in node.get("research") or [] if isinstance(r, dict)]
    else: items = research_items(rec, m, s)
    out = []
    scopes = [x for x, _ in M.strategy_list(m) if not M.is_short(x)] if flt == "all" else [s]
    if flt == "all":
        items = []
        for sx in scopes: items += [(sx, r) for r in research_items(rec, m, sx)]
    else: items = [(s, r) for r in items]
    for sx, r in items:
        fr = time_frame_of(r)
        if sx == "trend" and fr == "5m": continue
        if flt in ("gmo", "close") and flt != sx: continue
        if flt not in ("current", "all", "gmo", "close") and not history_matches(sx, fr, flt): continue
        out.append(HistoryRow(r, sx, fr, row_timestamp(r)))
    out.sort(key=lambda h: -h.at); return out

# ------------------------------------------------------------------ ResearchScoreGrid
NO_SCORE = "점수 없음"
BANDS = ["0~20", "21~40", "41~60", "61~80", "81~100", NO_SCORE]
def band_of(score):
    if not finite(score) or score < 0 or score > 100: return NO_SCORE
    return BANDS[0] if score <= 20 else BANDS[1] if score <= 40 else BANDS[2] if score <= 60 else BANDS[3] if score <= 80 else BANDS[4]
def scope_frame(raw):
    tf = frame_norm(raw)
    if tf: return tf
    return raw if raw in ("gmo", "close") else "미분류"

@dataclass
class Cell:
    signals: int = 0; actual_count: int = 0; actual_hit: int = 0; actual_miss: int = 0; actual_pending: int = 0
    virtual_entered: int = 0; virtual_hit: int = 0; virtual_miss: int = 0; virtual_pending: int = 0; virtual_not_entered: int = 0
    def actual_rate(self): d = self.actual_hit + self.actual_miss; return NAN if d == 0 else 100.0 * self.actual_hit / d
    def virtual_rate(self): d = self.virtual_hit + self.virtual_miss; return NAN if d == 0 else 100.0 * self.virtual_hit / d
    def actual_confirmed_share(self): return NAN if self.actual_count == 0 else 100.0 * self.actual_hit / self.actual_count
    def virtual_confirmed_share(self): return NAN if self.virtual_entered == 0 else 100.0 * self.virtual_hit / self.virtual_entered

def _accumulate(c, actual, entered, outcome):
    c.signals += 1; v = (outcome or "PENDING").strip().upper()
    if actual:
        c.actual_count += 1
        if v == "HIT": c.actual_hit += 1
        elif v == "MISS": c.actual_miss += 1
        else: c.actual_pending += 1
    elif entered:
        c.virtual_entered += 1
        if v == "HIT": c.virtual_hit += 1
        elif v == "MISS": c.virtual_miss += 1
        else: c.virtual_pending += 1
    else: c.virtual_not_entered += 1

class ResearchScoreGrid:
    """Count each research signal once by account frame and score band. Never writes trades."""
    def __init__(self): self.cells = {}; self.total = Cell()
    def add(self, frame, score, bought, entry_observed, outcome):
        tf = scope_frame(frame); key = tf + "/" + band_of(score if score is not None else NAN)
        _accumulate(self.cells.setdefault(key, Cell()), bought, entry_observed, outcome); _accumulate(self.total, bought, entry_observed, outcome)
    def cell(self, frame, band): return self.cells.get(scope_frame(frame) + "/" + band, Cell())
    def totals(self): return self.total
    def any(self, frame): p = scope_frame(frame) + "/"; return any(k.startswith(p) and v.signals > 0 for k, v in self.cells.items())
    def count_frame(self, tf): return sum(self.cell(tf, b).signals for b in BANDS)

def prepare_grids(rec):
    """prepareResearchGrids: one grid per 'market/strategy' and one across a market ('market/all')."""
    grids = {}
    for m in ("stock", "coin"):
        for s, _ in M.strategy_list(m):
            own = grids.setdefault(f"{m}/{s}", ResearchScoreGrid()); across = grids.setdefault(f"{m}/all", ResearchScoreGrid())
            for r in research_items(rec, m, s):
                fr = time_frame_of(r)
                if s == "trend" and fr == "5m": continue
                if not fr: fr = s
                score = M.num(r, "score", "gmo_score_at_signal", "original_score", "signal_score")
                purchased = bool_of(r, "bought", "actually_bought", "filled"); entered = bool_of(r, "entry_observed", "virtual_entered", "shadow_entered")
                outcome = str(r.get("outcome", "") or "").upper()
                if outcome not in ("HIT", "MISS"):
                    t = target_of(r); outcome = "PENDING" if t is None else "HIT" if t else "MISS"
                own.add(fr, score, purchased, entered, outcome); across.add(fr, score, purchased, entered, outcome)
    return grids

# ------------------------------------------------------------------ ResearchBandSelection
def band_matches(candidate_frame, score, selected_frame, selected_band):
    if selected_band is None: return False
    return scope_frame(candidate_frame or "") == scope_frame(selected_frame or "") and band_of(score) == selected_band
def tap_side(x, width, density=1.0):
    """Exact heatmap column, not merely the Y-position of its score row."""
    if not all(math.isfinite(v) for v in (x, width, density)) or density <= 0 or width < 190 * density: return None
    pad = 10 * density; score_right = pad + 66 * density; gap = 9 * density; column = (width - score_right - pad - gap * 2) / 2.0
    actual_left = score_right + gap; virtual_left = actual_left + column + gap
    if actual_left <= x <= actual_left + column: return "actual"
    if virtual_left <= x <= virtual_left + column: return "virtual"
    return None
def include_in_popup(bought, entry_observed, side): return bought if side == "actual" else (side == "virtual" and (not bought) and entry_observed)
def goal_symbol(outcome, verified):
    if not verified: return "—"
    o = (outcome or "").upper(); return "O" if o == "HIT" else "X" if o == "MISS" else "—"
def band_at_y(y, view_height, density, row_count):
    """Mirror ResearchScoreMatrixView.onDraw row coordinates exactly."""
    if not all(math.isfinite(v) for v in (y, view_height, density)) or density <= 0 or row_count < 1 or row_count > len(BANDS): return None
    top = 59.0 * density; usable = view_height - 68.0 * density
    if usable <= 0 or y < top or y >= view_height - 9.0 * density: return None
    row = int((y - top) / (usable / row_count)); return BANDS[row] if 0 <= row < row_count else None
def event_type(confirmed_entry, virtual_entry): return "실제 체결" if confirmed_entry else "가상 관측" if virtual_entry else "체결 없음"
def sell_evidence(confirmed_sell, observed_target): return "매도 체결" if confirmed_sell else "목표 관측 (미체결)" if observed_target else "매도 미기록"

# ------------------------------------------------------------------ researchBuyCell / researchSellCell / goal verified / values
def research_buy_cell(item):
    row = item.row; bought = bool_of(row, "bought", "actually_bought", "filled"); observed = bool_of(row, "entry_observed", "virtual_entered", "shadow_entered")
    price = M.num(row, "buy_price"); at = first_value(row, "buy_at")
    if bought: return [f"실거래 매수  {M.price(price) if finite(price) and price > 0 else '미기록'}", research_moment(at)]
    virtual = M.num(row, "virtual_buy_price")
    if observed and finite(virtual) and virtual > 0:
        prefix = "D+1 공식시가" if item.source == "gmo" else "가상 진입가"
        return [f"{prefix}  {M.price(virtual)}", research_moment(first_value(row, "virtual_buy_at", "first_observed_limit_touch"))]
    ref = M.num(row, "limit_price", "buy_reference_price")
    if finite(ref) and ref > 0: return [f"매수 기준가  {M.price(ref)} (미체결)", "체결일 없음"]
    return ["매수가 미기록", "체결일 없음"]

def research_sell_cell(item):
    """Only an original recorded SELL price may be displayed as a filled sale."""
    row = item.row; bought = bool_of(row, "bought", "actually_bought", "filled"); sold = M.num(row, "sell_price"); at = first_value(row, "sell_at"); evidence = str(row.get("sell_evidence", "") or "")
    minute_verified = row.get("observed_max_evidence") == "VERIFIED_MINUTE_BAR"; fetched_high = M.num(row, "observed_max_price"); fetched_peak = first_value(row, "observed_max_at")
    try: precision = int(row.get("forward_high_precision_seconds", 60))
    except (TypeError, ValueError): precision = 60
    precision_text = "1분봉" if precision == 60 else "5분봉"
    got_high = minute_verified and finite(fetched_high) and fetched_high > 0 and fetched_peak is not None
    high_line = f"후속고가  {M.price(fetched_high)}  ({precision_text})" if got_high else ""; peak_line = research_moment(fetched_peak) if got_high else ""
    if bought and evidence and finite(sold) and sold > 0 and at is not None:
        tag = "실거래 매도"
        return ([f"{tag} {M.price(sold)} · {high_line}", f"매도 {research_moment(at)} · 고점 {peak_line}"] if got_high else [f"{tag}  {M.price(sold)}", research_moment(at)])
    virtual = M.num(row, "virtual_sell_price"); virtual_at = first_value(row, "virtual_sell_at")
    if (not bought) and str(row.get("virtual_sell_evidence", "") or "") and finite(virtual) and virtual > 0 and virtual_at is not None:
        return [f"가상매도  {M.price(virtual)} (모의체결)", research_moment(virtual_at)]
    observed = M.num(row, "observed_target_price"); observed_at = first_value(row, "observed_target_at")
    if item.source != "at" and finite(observed) and observed > 0 and observed_at is not None and str(row.get("observed_target_evidence", "") or ""):
        return [f"목표 고가관측  {M.price(observed)} (매도 체결 아님)", research_moment(observed_at)]
    touched = first_value(row, "first_observed_target_after_touch"); threshold = M.num(row, "first_target", "target")
    if item.source != "at" and touched is not None and finite(threshold) and threshold > 0:
        return [f"목표가격 관측  {M.price(threshold)} (매도 체결 아님)", research_moment(touched)]
    last_exit = first_value(row, "last_exit_at", "paper_last_exit_at")
    if bought and last_exit is not None and str(row.get("sell_reason", "") or ""): return ["최종매도 시각 · 1차 목표매도 여부 별도", research_moment(last_exit)]
    if got_high: return [high_line, peak_line]
    if item.source == "at" and ("observed_max_unverified" in row or "last_observed_at" in row):
        state = str(row.get("forward_high_status", "") or "")
        if state == "SOURCE_UNAVAILABLE": return ["후속고가 시세 API 재조회 중", "최고가·분봉시각 원본 조회"]
        if state == "ENTRY_TIMESTAMP_MISSING": return ["후속고가 매수시각 확인 필요", "원본 매수 체결시각 미연결"]
        return ["후속고가 시세 API 조회 중", "매수 이후 고가·발생시각 조회"]
    quality = str(row.get("observation_status", "") or "")
    if quality == "DATA_GAP":
        try: miss = int(row.get("missing_observation_minutes", 0))
        except (TypeError, ValueError): miss = 0
        return ["1분봉 수집 누락 · 목표 판정보류", f"미관측 {miss}분"]
    if quality == "NO_OBSERVATIONS": return ["후속 관측자료 0건 · 승계/시세 수집 점검", "원본 시각 미기록"]
    out = str(row.get("outcome", "") or "").upper()
    if bought and out == "HIT": return ["1차 매도 완료 표시 · 원장 체결가격/시각 미연결", "원본 executions 확인 필요"]
    if out == "MISS": return ["목표 미달성 확정 · 1차 목표체결 없음", "최종 시각 미기록"]
    return ["후속 관측 중 · 목표판정 미확정", "매도체결/고가관측 근거 없음"]

def goal_verified(item):
    r = item.row; outcome = str(r.get("outcome", "") or "").upper()
    if outcome == "MISS": return bool_of(r, "closed") or bool_of(r, "horizon_complete") or r.get("research_5pct_status") == "NOT_TOUCHED_15_FINAL_DAYS"
    if outcome != "HIT": return False
    if bool_of(r, "bought", "actually_bought", "filled"): return bool_of(r, "target_hit", "first_target_filled") or bool(str(r.get("sell_evidence", "") or ""))
    return bool(str(r.get("virtual_sell_evidence", "") or "")) or bool(str(r.get("observed_target_evidence", "") or "")) or r.get("research_5pct_status") == "TOUCHED_HIGH_NOT_FILL"

def popup_values(item, market="coin"):
    r = item.row; bought = bool_of(r, "bought", "actually_bought", "filled"); entered = bool_of(r, "entry_observed", "virtual_entered", "shadow_entered")
    frame = item.frame or item.source; identity = f"{M.name_of(r, market)}\n{strategy_tag(item.source, frame)} · {event_type(bought, entered)}"
    day = "D일 " if item.source == "gmo" else "조건충족일 "
    signal = first_value(r, "gmo_event_date", "event_date", "at") if item.source == "gmo" else first_value(r, "at", "signal_ts", "created_at", "ref_ts")
    buy, sell = research_buy_cell(item), research_sell_cell(item)
    return {"identity": identity, "when": day + research_moment(signal), "buy": buy[0] + "\n" + buy[1], "sell": sell[0] + "\n" + sell[1], "goal": goal_symbol(str(r.get("outcome", "") or ""), goal_verified(item))}

def list_values(item, market="coin"):
    r = item.row; v = popup_values(item, market)
    v.update(name=M.name_of(r, market), strategy=strategy_tag(item.source, item.frame), score=repr(score_of(r)), outcome=str(r.get("outcome", "PENDING") or "PENDING"), reason=reason_of(r))
    return v

POPUP_COLUMNS = [("identity", "종목명 / 전략", 2.05), ("when", "조건충족일 (D일)", 1.65), ("buy", "매수가 (일자)", 2.15), ("sell", "매도가 / 목표관측 (일자)", 2.40), ("goal", "목표달성 O/X", 0.90)]

def band_popup_rows(rows, frame, band, entry_side):
    """showResearchBandPopup: rows of one frame x band x (actual | virtual)."""
    out = []
    for item in rows:
        r = item.row; cf = time_frame_of(r) or item.source
        if band_matches(cf, score_of(r), frame, band) and include_in_popup(bool_of(r, "bought", "actually_bought", "filled"), bool_of(r, "entry_observed", "virtual_entered", "shadow_entered"), entry_side): out.append(item)
    return out

# ------------------------------------------------------------------ scores page
def score_items(rec, m, s):
    rs = research_node(rec, m, s); items = rs.get("score_items")
    if items is None: items = rs.get("items")
    return [x for x in (items or []) if isinstance(x, dict)]
def score_list_values(item, market="coin"):
    x = item.row
    return {"name": M.name_of(x, market), "strategy": strategy_tag(item.source, item.frame), "score": repr(M.num(x, "score", "diverse_11_score", "gmo_score_at_signal")),
            "decision": str(x.get("decision") or x.get("status") or x.get("verdict") or ""), "reason": reason_of(x), "when": time_of(x, item.source)}
def score_counts(items):
    hi = mid = low = 0
    for x in items:
        sc = M.num(x, "score", "diverse_11_score", "gmo_score_at_signal")
        if not finite(sc): continue
        if sc >= 61: hi += 1
        elif sc >= 41: mid += 1
        else: low += 1
    return hi, mid, low

# ------------------------------------------------------------------ market page
MARKET_BANDS = ["-100~-81", "-80~-61", "-60~-41", "-40~-21", "-20~-1", "0~19", "20~39", "40~59", "60~79", "80~100"]
def score_valid(s): return finite(s) and -100 <= s <= 100
def score_position(s): return (s + 100.0) / 200.0 if score_valid(s) else NAN

def late_score(kept, age_ms, label):
    c = dict(kept); old = str(c.get("status", "") or ""); c["status"] = f"{label} 시장점수 전달 지연 · {int(age_ms // 1000)}초 전 값" + (f" · {old}" if old else ""); return c

def choose_scores(plane, written_ms, now_ms, records_research):
    """renderMarket: (stock, coin) packets. The score plane wins while fresh (<= 25 s, clock skew <= 3 s); a late delivery (<= 10 min) is shown WITH its age; older = 'delayed' notice; no plane -> records.market_research."""
    rr = records_research or {}; stock, coin = rr.get("stock"), rr.get("coin")
    if isinstance(plane, dict) and plane.get("schema") == "ARTITRADE_MARKET_SCORE_PLANE_V005":
        age = now_ms - (written_ms or 0)
        if written_ms and -3000 <= age <= 25000: stock, coin = plane.get("stock"), plane.get("coin")
        elif written_ms and 25000 < age <= 600000 and isinstance(plane.get("stock"), dict) and isinstance(plane.get("coin"), dict):
            stock, coin = late_score(plane["stock"], age, "주식"), late_score(plane["coin"], age, "코인")
        else:
            stock = {"status": "주식 시장점수 전달 지연 · 상태 확인 중", "stale": True}; coin = {"status": "코인 시장점수 전달 지연 · 상태 확인 중", "stale": True}
    return stock or {}, coin or {}

def market_trades(rec, m):
    out = []
    for s, _ in M.strategy_list(m):
        if M.is_short(s): continue                       # 1.3.2: the virtual shorts are not part of the market result
        out += A.trades(M.calc_stats(rec, m, s).executions)
    return out

def market_band_rows(data, trades):
    """Per band: (band, active, avg_pct_text, color_sign, hours_text) - the average is by the score AT THE BUY of each finished trade (1.0.4)."""
    stats = A.analyse(trades); groups = [g for g in (data.get("bands") or []) if isinstance(g, dict)]; rows = []
    for band in MARKET_BANDS:
        found = next((g for g in groups if g.get("band") == band), None); active = band == data.get("active_band", "")
        tb = stats.by_buy_score.get(band); has = tb is not None and tb.pct_n > 0; delta = tb.avg_pct() if has else 0.0
        text = f"{delta:+.2f}% ({tb.n}건)" if has else "—"
        try: hours = float((found or {}).get("observed_seconds", 0) or 0) / 3600.0
        except (TypeError, ValueError): hours = 0.0
        hour_text = f"{hours:.2f}시간" if 0 < hours < 0.1 else f"{hours:.1f}시간"
        rows.append((band, active, text, (None if not has else delta >= 0), hour_text))
    return rows

# ------------------------------------------------------------------ AI analysis (renderAiAnalysis helpers)
def ai_pct(obj, key):
    if not isinstance(obj, dict) or obj.get(key) is None: return "—"
    try: return f"{float(obj[key]):+.2f}%"
    except (TypeError, ValueError): return "—"
def ai_score(obj, key):
    if not isinstance(obj, dict) or obj.get(key) is None: return "—"
    try: return f"{float(obj[key]):+.1f}"
    except (TypeError, ValueError): return "—"
def ai_flow_totals(report):
    """AiEvidenceFlowV046.setReport"""
    t = {"signals": 0, "positions": 0, "verified": 0, "open": 0, "unverified": 0, "virtual": 0, "virtual_available": False}
    for fr in (report or {}).get("frames") or []:
        if not isinstance(fr, dict): continue
        for dst, src in (("signals", "signals"), ("positions", "entries"), ("verified", "evaluated"), ("open", "open"), ("unverified", "closed_missing")):
            try: t[dst] += max(0, int(fr.get(src, 0) or 0))
            except (TypeError, ValueError): pass
    trend = (report or {}).get("market_trend_rsi20")
    if isinstance(trend, dict) and "virtual" in trend:
        try: t["virtual"] = max(0, int(trend.get("virtual", 0) or 0)); t["virtual_available"] = True
        except (TypeError, ValueError): pass
    return t
def ai_valid_scopes():
    """Scopes the analysis engine accepts (ai_strategy_analysis_v040.SCOPES + trend) minus the replaced ones: 기준봉 (stock at / coin general) and the coin 마켓트렌드 are never offered (R32/R37)."""
    return [("stock", "ma"), ("stock", "close"), ("stock", "gmo"), ("stock", "trend"), ("coin", "ma")]
