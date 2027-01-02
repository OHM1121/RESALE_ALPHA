"""Pure (Qt-free) port of the phone's history logic: HistorySelection, HistoryPager, PolicyHistoryScope, StrategyDashboardScope.history, ColumnQueryV036,
HoldSessions, MarketResearchScoreLookup, TradeExplanation.kst/side, RealizedTrend.time, and the UnifiedVisualActivity helpers behind renderList /
buildTradeGroupCard / renderExecutionEvidenceStrip / renderPolicyHistory (rows, keys, grouping, formatting). Source of every rule: the APK Java."""
import datetime as dt, json, math, re, sqlite3
from .. import edition, model as M

KST = dt.timezone(dt.timedelta(hours=9))
NAN = float("nan")
finite = M.finite

# ---------------------------------------------------------------- HistorySelection
def sel_frame(raw):
    x = (raw or "").strip().lower() if isinstance(raw, str) or raw is None else str(raw).strip().lower()
    if x in ("5m", "5min", "5", "5분"): return "5m"
    if x in ("30m", "30min", "30", "30분"): return "30m"
    if x in ("60m", "60min", "60", "1h", "1시간"): return "60m"
    if x in ("day", "1d", "d", "daily", "일봉"): return "day"
    return ""
def frame_label(frame): return {"5m": "5분봉", "30m": "30분봉", "60m": "1시간봉", "day": "일봉"}.get(sel_frame(frame), "시간봉 미분류")
_NEWS_TIER_KO = {"DAILY": "데일리", "WEEKLY": "주간", "MONTHLY": "월간"}
NEWS_FILTERS = ("news", "DAILY", "WEEKLY", "MONTHLY")
# the lists a screen offers; 실전 has no time frames to choose
FILTERS = {"stock": ["current", "all", "ma", "trend", "gmo", "close"], "coin": ["current", "all"]} if edition.LIVE else {"stock": ["current", "all", "5m", "30m", "60m", "day", "gmo", "close"], "coin": ["current", "all", "5m", "30m", "60m", "day"]}
def strategy_tag(strategy, tf):
    if edition.LIVE and strategy in ("ma", "trend"): return {"ma": "MA", "trend": "마켓트렌드"}[strategy]
    if strategy == "news": return "뉴스매매 > " + _NEWS_TIER_KO[str(tf).upper()] if str(tf).upper() in _NEWS_TIER_KO else "뉴스매매"      # 0.3.33: the "frame" of a news row is its tier
    if strategy == "gmo": return "수급매매"
    if strategy == "close": return "종가베팅"
    if strategy == "trend": return "마켓트렌드 · " + frame_label(tf)
    if strategy == "unified": return "유니파이드 전략"
    if strategy == "swap": return "스와핑"
    if strategy == "panic": return "마켓패닉"
    if strategy == "sref": return "기준봉(S) · " + frame_label(tf)
    if strategy == "sma": return "MA(S) · " + frame_label(tf)
    return ("MA · " if strategy == "ma" else "기준봉 · ") + frame_label(tf)
def tag_of(item):
    """The strategy beside a name; 유니파이드 전략 says which of its own strategies it was."""
    return M.unif_tag(item.row) if item.source == "unified" else strategy_tag(item.source, item.frame)
def filter_label(f):
    return {"ma": "MA", "trend": "마켓트렌드", "current": "현재 전략", "all": "전체", "gmo": "수급매매", "close": "종가베팅", "news": "뉴스매매 전체", "DAILY": "뉴스매매 > 데일리", "WEEKLY": "뉴스매매 > 주간", "MONTHLY": "뉴스매매 > 월간"}.get(f) or frame_label(f)
def sel_matches(strategy, tf, flt):
    if flt is None or flt == "all": return True
    if flt in ("gmo", "close", "ma", "trend"): return flt == strategy
    if strategy in ("gmo", "close"): return False
    return flt == sel_frame(tf)
def semantic(message):
    if message is None: return 0
    v = message.lower()
    if any(k in v for k in ("실패", "오류", "끊김", "연결 불가", "미수신", "차단", "불일치", "손실", "마이너스", "disconnected", "failed", "unreachable")): return -1
    if any(k in v for k in ("보류", "대기", "확인 중", "진행 중", "관측 중", "미기록", "pending", "wait", "loading")): return 1
    if any(k in v for k in ("성공", "정상", "완료", "연결됨", "live", "imported")): return 2
    return 0

# ---------------------------------------------------------------- StrategyDashboardScope / PolicyHistoryScope / HistoryPager
PAGE_SIZE = 40
def pager_start(offset, total):
    if total <= 0: return 0
    last = ((total - 1) // PAGE_SIZE) * PAGE_SIZE; requested = (max(0, offset) // PAGE_SIZE) * PAGE_SIZE
    return min(requested, last)
def pager_end(offset, total): return 0 if total <= 0 else min(total, pager_start(offset, total) + PAGE_SIZE)
def pager_next(offset, total): return pager_start(pager_start(offset, total) + PAGE_SIZE, total)
def pager_previous(offset, total): return pager_start(max(0, pager_start(offset, total) - PAGE_SIZE), total)
def history_key(market, strategy, kind, flt):
    if not flt or flt == "current": return f"{market}/{strategy}/{kind}/all"
    if flt == "all": return f"{market}/all/{kind}/all"
    if flt in ("gmo", "close", "at", "ma", "general", "unified", "swap", "panic", "trend", "sref", "sma", "news"): return f"{market}/{flt}/{kind}/all"
    if flt in NEWS_FILTERS: return f"stock/news/{kind}/{flt}"
    tf = sel_frame(flt); return f"{market}/{strategy}/{kind}/{tf if tf else 'all'}"
def show_frame_charts(strategy): return not edition.LIVE and strategy not in ("close", "gmo", "swap", "panic", "unified")
def policy_symbol(raw):
    if raw is None: return ""
    c = str(raw).strip().upper(); return "" if c in ("NULL", "NONE") else c
def policy_matches(wm, ws, wc, rm, rs, rc):
    wanted, found = policy_symbol(wc), policy_symbol(rc)
    return bool(wanted) and bool(found) and wanted == found and policy_symbol(wm) == policy_symbol(rm) and policy_symbol(ws) == policy_symbol(rs)

# ---------------------------------------------------------------- ColumnQueryV036
class ColumnQuery:
    def __init__(self, *columns):
        self.order = []; self.hidden = set(); self.filters = {}; self.sort_column = ""; self.descending = False
        for c in columns:
            if c and c not in self.order: self.order.append(c)
    def visible_columns(self): return [c for c in self.order if c not in self.hidden]
    def move(self, key, direction):
        if key not in self.order or direction == 0: return
        ix = self.order.index(key); target = max(0, min(len(self.order) - 1, ix + (-1 if direction < 0 else 1)))
        if ix != target: self.order[ix], self.order[target] = self.order[target], self.order[ix]
    def hide(self, key, hide):
        if key not in self.order: return
        if hide and len(self.visible_columns()) <= 1: return
        (self.hidden.add if hide else self.hidden.discard)(key)
    def sort(self, key):
        if key not in self.order: return
        if self.sort_column == key: self.descending = not self.descending
        else: self.sort_column = key; self.descending = False
    def set_filter(self, key, raw):
        if key not in self.order: return
        f = (raw or "").strip()
        if not f: self.filters.pop(key, None)
        else: self.filters[key] = f
    def matches(self, row):
        for key, expected in self.filters.items():
            left = cq_str(row.get(key)); exp = expected.strip()
            if exp.startswith("="):
                if left.lower() != exp[1:].strip().lower(): return False
            elif exp.lower() not in left.lower(): return False
        return True
    def apply(self, rows):
        rows[:] = [r for r in rows if self.matches(r)]
        if self.sort_column: rows.sort(key=_cmp_key(lambda r: r.get(self.sort_column)), reverse=self.descending)
    def to_json(self): return json.dumps({"order": list(self.order), "hidden": sorted(self.hidden), "filters": dict(self.filters), "sort": self.sort_column, "desc": self.descending}, ensure_ascii=False)
    @classmethod
    def from_saved(cls, columns, saved):
        q = cls(*columns)
        if not saved: return q
        try: conf = json.loads(saved)
        except ValueError: return q
        prior = conf.get("order") or []; new = []
        for k in prior:
            if k in q.order and k not in new: new.append(k)
        for k in q.order:
            if k not in new: new.append(k)
        q.order = new
        for k in conf.get("hidden") or []:
            if k in q.order: q.hide(k, True)
        for k, v in (conf.get("filters") or {}).items(): q.set_filter(k, v)
        s = conf.get("sort") or ""
        if s in q.order: q.sort_column = s; q.descending = bool(conf.get("desc"))
        return q
def cq_str(v): return "" if v is None else str(v).strip()
def _cq_number(text):
    if not text: return None
    raw = text.strip().replace(",", "").replace("₩", "").replace("원", "").replace("%p", "").replace("%", "").replace("점", "")
    return float(raw) if re.fullmatch(r"[+-]?[0-9]+(\.[0-9]+)?", raw) else None
def cq_compare(one, two):
    a, b = _cq_number(cq_str(one)), _cq_number(cq_str(two))
    if a is not None and b is not None: return (a > b) - (a < b)
    x, y = cq_str(one).lower(), cq_str(two).lower(); return (x > y) - (x < y)
def _cmp_key(get):
    import functools
    return functools.cmp_to_key(lambda a, b: cq_compare(get(a), get(b)))
def human_column_name(key):
    return {"identity": "종목명 / 전략", "name": "종목명", "strategy": "전략" if edition.LIVE else "전략·시간봉", "when": "날짜·시간", "buy": "매수가", "sell": "매도가 / 목표관측", "goal": "목표 달성 여부",
            "reason": "매수·매도 판단근거", "side": "매수·매도 여부", "price": "체결가", "current": "현재가", "qty": "수량", "pnl": "손익금액", "score": "점수", "status": "상태", "tf": "시간봉", "outcome": "목표도달 판정"}.get(key, key)

# ---------------------------------------------------------------- time (TradeExplanation.kst, RealizedTrend.time, formatKst, shortKst, holdDuration)
_ISO_Z = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$")
_LOCAL_FORMATS = ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M")
def _fmt(d): return d.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S") + " KST"
def kst_text(raw, naive_utc=False):
    """TradeExplanation.kst: 'yyyy-MM-dd HH:mm:ss KST', '체결시각 미기록' or '시각 형식 확인 필요'. Never mislabels an unknown format."""
    if raw is None: return "체결시각 미기록"
    s = str(raw).strip()
    if not s or s.lower() == "null": return "체결시각 미기록"
    zone = dt.timezone.utc if naive_utc else KST
    try:
        if re.fullmatch(r"[0-9]{13}", s): return _fmt(dt.datetime.fromtimestamp(int(s) / 1000, dt.timezone.utc))
        if re.fullmatch(r"[0-9]{10}", s): return _fmt(dt.datetime.fromtimestamp(int(s), dt.timezone.utc))
        if re.fullmatch(r"[0-9]{8}", s): return _fmt(dt.datetime.strptime(s, "%Y%m%d").replace(tzinfo=KST))
        if re.fullmatch(r"[0-9]{14}", s): return _fmt(dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=zone))
        if re.fullmatch(r"[0-9]{12}", s): return _fmt(dt.datetime.strptime(s, "%Y%m%d%H%M").replace(tzinfo=zone))
    except ValueError: pass
    explicit = s.replace(" ", "T")
    if explicit.endswith("TUTC"): explicit = explicit[:-4] + "Z"
    if explicit.endswith("TKST"): explicit = explicit[:-4] + "+09:00"
    m = _ISO_Z.match(explicit)
    if m:
        try: return _fmt(dt.datetime.fromisoformat(explicit.replace("Z", "+00:00")))
        except ValueError: pass
    local = s.replace("T", " ")
    for pattern in _LOCAL_FORMATS:
        try:
            when = dt.datetime.strptime(local, pattern)
            if "%f" in pattern and not re.search(r"\.\d{3}(\d{3})?$", local): continue
            return _fmt(when.replace(tzinfo=zone))
        except ValueError: continue
    return "시각 형식 확인 필요"
def format_kst(v):
    t = kst_text(v, False)
    return "미기록" if t.startswith("시각 형식") or t.startswith("체결시각 미기록") else t
def realized_time(raw):
    """RealizedTrend.time -> epoch ms (0 = unknown)."""
    if raw is None: return 0
    s = str(raw).strip()
    if not s or s.lower() == "null": return 0
    try:
        if re.fullmatch(r"\d{13}", s): return int(s)
        if re.fullmatch(r"\d{10}", s): return int(s) * 1000
        if re.fullmatch(r"\d{8}", s): return int(dt.datetime.strptime(s, "%Y%m%d").replace(tzinfo=KST).timestamp() * 1000)
        if re.fullmatch(r"\d{14}", s): return int(dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=KST).timestamp() * 1000)
        if re.fullmatch(r"\d{12}", s): return int(dt.datetime.strptime(s, "%Y%m%d%H%M").replace(tzinfo=KST).timestamp() * 1000)
    except ValueError: pass
    if _ISO_Z.match(s):
        try: return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
        except ValueError: pass
    local = s.replace("T", " ")
    for pattern in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M"):
        try: return int(dt.datetime.strptime(local, pattern).replace(tzinfo=KST).timestamp() * 1000)
        except ValueError: continue
    try: return int(dt.datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=KST).timestamp() * 1000)
    except ValueError: return 0
def first_value(row, *fields):
    if not isinstance(row, dict): return None
    for k in fields:
        v = row.get(k)
        if v is not None and str(v).strip() and str(v).lower() != "null": return v
    return None
_TS_KEYS = ("filled_at", "executed_at", "fill_time", "trade_time", "exit_at", "sold_at", "closed_at", "ts", "time", "at", "timestamp", "created_at", "buy_at", "entry_at", "entry_ts", "ref_ts", "ref_at", "reference_ts", "event_date", "gmo_event_date", "event_day")
def row_timestamp(row): return realized_time(first_value(row, *_TS_KEYS))
def time_frame_of(row):
    if edition.LIVE: return ""                                # 실전 knows strategies, no time frames (owner 2027-01-02)
    raw = first_value(row, "tf", "timeframe", "frame", "account_frame", "strategy_tf"); return sel_frame("" if raw is None else str(raw))
def short_kst(ms):
    return "시각 미기록" if ms <= 0 else dt.datetime.fromtimestamp(ms / 1000, KST).strftime("%m.%d %H:%M")
def hold_duration(frm, to):
    if frm <= 0 or to <= frm: return ""
    minutes = (to - frm) // 60000
    if minutes < 60: return f"{max(1, minutes)}분"
    hours = minutes // 60
    if hours < 48: return f"{hours}시간 {minutes % 60}분"
    return f"{hours // 24}일 {hours % 24}시간"
def research_moment(value):
    if value is None: return "미기록"
    raw = str(value).strip()
    if not raw or raw.lower() == "null": return "미기록"
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw): return raw
    if re.fullmatch(r"[0-9]{8}", raw): return raw[:4] + "-" + raw[4:6] + "-" + raw[6:8]
    return format_kst(value)
def rsi_candle_end_is_future(raw_value, now=None):
    if raw_value is None: return False
    raw = str(raw_value).strip(); now = now or dt.datetime.now(dt.timezone.utc)
    if _ISO_Z.match(raw):
        try: return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")) > now
        except ValueError: pass
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?", raw): return dt.datetime.fromisoformat(raw).replace(tzinfo=KST) > now
        if re.fullmatch(r"[0-9]{14}", raw): return dt.datetime.strptime(raw, "%Y%m%d%H%M%S").replace(tzinfo=KST) > now
        if re.fullmatch(r"[0-9]{8}", raw): return dt.datetime.strptime(raw, "%Y%m%d").replace(tzinfo=KST) > now
    except ValueError: pass
    return False

# ---------------------------------------------------------------- number formatting (number / money / pct / WonFormat / formatMaybe*)
def number(v):
    if not finite(v): return "—"
    d = 0 if abs(v) >= 100 else 2 if abs(v) >= 1 else 4
    s = f"{v:,.{d}f}"
    if d: s = s.rstrip("0").rstrip(".")
    return s
def money(v): return M.won(v)
def pct(v): return number(v) + "%" if finite(v) else "—"
def signed_pct(v): return "—" if not finite(v) else ("+" if v > 0 else "") + number(v) + "%"
def won_price(v): return M.price(v)
def useful_number(r, *fields): return M.num(r, *fields)
def fmt_number(r, *f): v = useful_number(r, *f); return number(v) if finite(v) else "미기록"
def fmt_money(r, *f): v = useful_number(r, *f); return money(v) if finite(v) else "미기록"
def fmt_price(r, *f): v = useful_number(r, *f); return M.price_of(r, v) if finite(v) else "미기록"
def evidence_value(e, key, suffix):
    return f"{e.get(key)}{suffix}" if e.get(key) is not None else "미기록"
def evidence_percent3(source, key):
    if not source or source.get(key) is None: return "미기록"
    try: v = float(str(source[key]))
    except ValueError: return "미기록"
    return f"{v:.3f}%" if math.isfinite(v) else "미기록"
COIN_NAMES = {"BTC": "비트코인", "ETH": "이더리움", "XRP": "리플", "SOL": "솔라나", "DOGE": "도지코인", "ADA": "에이다", "AVAX": "아발란체", "DOT": "폴카닷", "LINK": "체인링크", "TRX": "트론", "BCH": "비트코인캐시", "ETC": "이더리움클래식", "SUI": "수이"}
def coin_name(s): return COIN_NAMES.get(s, s)
def name_of(r, market):
    x = ""
    for k in ("name", "korean_name", "symbol", "ticker", "code", "market"):
        x = str(r.get(k) or "").strip()
        if x: break
    if not x: return "종목 미기록"
    if market == "coin" and not re.search(r"[가-힣]", x):
        return coin_name(x.replace("KRW-", "").replace("BTC-", "").replace("USDT-", "").upper())
    return x
def btc_tag(r):
    t = str((r or {}).get("btc_follow") or "").strip(); return "" if not t else "  ·  " + t
def strategy_name(m, s):
    if s == "trend": return "마켓트렌드"
    if s == "unified": return "유니파이드 전략"
    if s == "swap": return "스와핑"
    if s == "panic": return "마켓패닉"
    if s == "sref": return "기준봉(S)"
    if s == "sma": return "MA(S)"
    if m == "coin": return "MA" if s == "ma" else "기준봉"
    return {"ma": "MA", "close": "종가베팅", "gmo": "수급매매"}.get(s, "기준봉")
def ref_label(strategy): return "사건일" if strategy == "gmo" else "매수시각" if strategy == "close" else "기준시각"
def is_trend_row(row):
    if not row: return False
    mode = str(row.get("entry_mode") or "").upper(); status = str(row.get("status") or "").upper(); rid = str(row.get("id") or ""); reason = str(row.get("reason") or "").upper()
    return str(row.get("strategy") or "").lower() == "trend" or "MARKET_TREND" in mode or "마켓트렌드" in mode or status.startswith("TREND_") or rid.startswith("MT43:") or rid.startswith("MT54:") or reason.startswith("MARKET_TREND_")
def trend_word(row, text): return text.replace("기준봉", "전환봉") if text and is_trend_row(row) else text
def trade_side_of(row):
    raw = str(row.get("side") or row.get("type") or row.get("action") or "").strip().upper()
    if raw == "B" or "BUY" in raw or "매수" in raw or "ENTRY" in raw: return "매수"
    if raw == "S" or "SELL" in raw or "매도" in raw or "EXIT" in raw: return "매도"
    return "체결"
def trade_reason_of(row, action):
    from ..reasons import short_reason
    if str(row.get("strategy") or "").lower() == "news":
        if str(row.get("basis") or "").strip() and not (action == "매수" and row.get("wait_reason")):
            return str(row.get("basis"))
        from .. import news_view as NV
        t = NV.explain_reason(row.get("wait_reason") if action == "매수" and row.get("wait_reason") else row.get("reason"))
        if t: return t
    sell_keys = ("sell_reason", "exit_reason", "sell_cause", "exit_cause", "fill_reason", "execution_reason", "order_reason", "reason", "purpose", "exit_signal", "decision", "cause")
    buy_keys = ("buy_reason", "entry_reason", "buy_cause", "entry_cause", "fill_reason", "execution_reason", "order_reason", "reason", "purpose", "signal_reason", "decision", "cause")
    keys = sell_keys if action == "매도" else buy_keys if action == "매수" else ("reason", "decision", "cause", "signal_reason", "purpose")
    for k in keys:
        v = row.get(k)
        if v is None: continue
        raw = str(v).strip()
        if not raw or raw.lower() == "null": continue
        n = trend_word(row, short_reason(raw, action))
        if action == "매도" and "매수 기준 충족" in n: continue
        return n
    return short_reason("", action)
def fill_time_of(row, kind, origin=""):
    keys = (("filled_at", "executed_at", "fill_at", "fill_time", "executed_time", "trade_time", "trade_at", "time", "ts", "at", "sold_at", "sell_at", "buy_at", "entry_at", "created_at") if kind == "executions"
            else ("buy_filled_at", "entry_filled_at", "filled_at", "buy_at", "entry_at", "entry_ts", "buy_ts", "time", "ts", "created_at") if kind == "positions"
            else ("submitted_at", "ordered_at", "order_at", "created_at", "since_ts", "buy_at", "at", "ts"))
    for k in keys:
        v = row.get(k)
        if v is None or not str(v).strip(): continue
        utc = "utc" in k.lower() or str(row.get("timestamp_timezone") or "").upper() == "UTC" or str(row.get("time_zone") or "").upper() == "UTC"
        f = kst_text(v, utc)
        if not f.startswith("시각 형식") and not f.startswith("체결시각 미기록"): return f
    return "체결시각 미기록"
def time_of(row, strategy):
    keys = (("event_date", "gmo_event_date", "event_day", "at", "ts") if strategy == "gmo" else ("buy_at", "entry_at", "entry_ts", "buy_ts", "first_buy_at", "at", "ts") if strategy == "close"
            else ("ref_ts", "ref_at", "reference_ts", "reference_at", "base_candle_time", "bar_at", "selected_ref_at", "signal_at", "entry_at", "buy_at", "created_at", "at", "ts"))
    for k in keys:
        v = row.get(k)
        if v is not None and str(v):
            f = format_kst(v)
            if f != "미기록": return f
    return "미기록"
def reference_timeline_of(row, origin):
    if origin == "gmo":
        day = first_value(row, "gmo_d_day", "gmo_event_date", "event_date", "event_day"); return "수급 D일  " + ("미기록" if day is None else research_moment(day))
    if origin == "close":
        day = first_value(row, "close_buy_date", "entry_date", "source_buy_at", "buy_at", "entry_at", "entry_ts"); return "종가 매수일  " + ("미기록" if day is None else research_moment(day))
    if origin == "trend":
        bar = first_value(row, "bar_key", "signal_bar_end")
        if bar is None: return "RSI 판정 대상봉  미기록"
        end = research_moment(bar)
        if rsi_candle_end_is_future(bar):
            obs = first_value(row, "observed_at", "signal_at", "decision_at", "entry_at", "buy_at", "created_at", "ts", "at")
            return "RSI 실시간 관측  " + ("시각 미기록" if obs is None else research_moment(obs)) + "  ·  판정 대상봉 마감예정  " + end
        return "RSI 판정 대상봉 마감  " + end
    kind = str(row.get("ma_v061_kind") or "")
    if kind in ("TURNPOINT", "DOWN_BEAR"):
        pivot = first_value(row, "ma_v061_turnpoint_at", "reference_candle_at", "ref_ts", "ref_at", "reference_ts")
        return ("MA 전환점 발생  " if kind == "TURNPOINT" else "MA 하락 음봉 발생  ") + ("미기록" if pivot is None else research_moment(pivot))
    ref = first_value(row, "reference_candle_at", "ref_ts", "ref_at", "reference_ts", "reference_at", "base_candle_time", "selected_ref_at")
    return "기준봉 발생  " + ("미기록" if ref is None else research_moment(ref))

# ---------------------------------------------------------------- position / trade numbers (positionBuyPrice, positionMark, tradePnL, tradeReturnPct, ...)
def is_stock_position(r): return bool(re.fullmatch(r"A?[0-9]{6}", str(r.get("code") or r.get("symbol") or "").strip()))
def stock_quote_current(r, now_ms):
    if not r.get("stock_quote_checked_v066"): return False
    if r.get("stock_quote_status") != "FRESH": return False
    try: expiry = int(r.get("stock_quote_expires_ms") or 0)
    except (TypeError, ValueError): expiry = 0
    return expiry > 0 and now_ms <= expiry and now_ms >= expiry - 12000
def position_buy_price(r): return useful_number(r, "entry_price", "entry", "avg_buy_price", "buy_price")
def position_mark(r):
    if is_stock_position(r):
        if r.get("stock_quote_checked_v066"): return useful_number(r, "stock_quote_display_price")
        if is_trend_row(r) and r.get("valuation_source") == "ORIGINAL_MT54_SAVED_MARK_NOT_LIVE": return useful_number(r, "last_price", "mark")
        return NAN
    return useful_number(r, "last_price", "mark", "current_price", "market_price")
def trade_pnl(r, kind, now_ms=None):
    import time as _t; now_ms = now_ms or int(_t.time() * 1000)
    if kind == "positions":
        if is_stock_position(r):
            mark = position_mark(r)
            if not finite(mark) or mark <= 0: return NAN
            if str(r.get("strategy") or "").lower() == "news": return M.pos_pnl(r)
            return M.stock_net_pnl(r, mark)
        v = useful_number(r, "net_pnl", "unrealized_pnl", "paper_pnl", "pnl")
        if finite(v): return v
        return M.coin_net_pnl(r, position_mark(r))
    if kind == "executions" and trade_side_of(r) == "매도": return useful_number(r, "net_profit", "net_realized", "net_pnl", "profit")
    return NAN
def trade_return_pct(r, kind, profit):
    if kind == "positions":
        up = useful_number(r, "unrealized_pct")
        if finite(up) and (not is_stock_position(r) or str(r.get("strategy") or "").lower() == "news"): return up
        entry, mark = position_buy_price(r), position_mark(r)
        paid = M.pos_cost(r)
        if finite(profit) and finite(paid) and paid > 0: return profit / paid * 100.0
        if finite(up): return up
        return (mark / entry - 1.0) * 100.0 if finite(entry) and entry > 0 and finite(mark) and mark > 0 else NAN
    if kind == "executions" and trade_side_of(r) == "매도":
        measured = useful_number(r, "realized_pct")
        if finite(measured): return measured
        bought = useful_number(r, "buy_amount")
        if finite(bought) and bought > 0 and finite(profit): return profit / bought * 100.0
    return NAN
def stock_at_first_target_display(position, source, market):
    if position is None: return "원장 확인 중"
    if market == "stock" and (str(source).lower() == "at" or source == "기준봉"):
        t = useful_number(position, "exit_first_target")
        if not finite(t) or t <= 0: t = useful_number(position, "ref_bodytop")
        return won_price(t) if finite(t) and t > 0 else "기준봉 상단 미확인"
    v = useful_number(position, "first_target", "target", "target_price")
    return won_price(v) if finite(v) and v > 0 else "미기록"
def scenario_summary(r):
    hold = str(r.get("hold_exit_diagnostic") or "").strip()
    if hold: return "보유기간 / 매도 판단 · " + hold
    state = str(r.get("exit_scenario") or r.get("next_exit_scenario") or r.get("sell_scenario") or "").strip()
    if state and state.lower() != "null": return "가까운 매도 조건 · " + state
    now = position_mark(r) if is_stock_position(r) else useful_number(r, "last_price", "current_price", "market_price", "price")
    first = useful_number(r, "first_target", "target", "target_price", "first_exit_price"); entry = useful_number(r, "entry_price", "buy_price", "avg_buy_price")
    if finite(now) and finite(first) and first > 0:
        if now >= first: return "가까운 매도 조건 · 1차 목표가 도달 (체결 확인 필요)"
        return "가까운 매도 조건 · 1차 목표까지 " + pct((first / max(now, .000001) - 1) * 100.0)
    if finite(now) and finite(entry) and entry > 0: return "현재 손익률 " + pct((now / entry - 1.0) * 100.0) + " · 매도 조건 판정자료 부족"
    return "매도 조건 판정 대기 · 실시간 가격/목표가 확인 필요"
def cell_value(r, kind, key, strategy=""):
    """cellValue (kept for parity; the APK's list screens no longer call it)."""
    if kind == "positions":
        if key == "a": return "보유 " + number(useful_number(r, "qty", "quantity", "holding_qty"))
        if key == "b": return "매수가 " + fmt_price(r, "entry_price", "avg_buy_price", "buy_price")
        if key == "c": last = position_mark(r); return "현재가 " + M.price_of(r, last) if finite(last) else "현재가 조회 중"
        return "1차 수익목표 " + stock_at_first_target_display(r, strategy, "stock" if is_stock_position(r) else "coin")
    if kind == "pending":
        if key == "a": return "점수 " + fmt_number(r, "score", "signal_score")
        if key == "b": return "매수가 " + fmt_price(r, "limit_price", "entry_price", "price")
        if key == "c": return "목표가 " + fmt_price(r, "first_target", "target", "target_price")
        return "대기 상태 " + str(r.get("status") or r.get("state") or "확인 중")
    if key == "a": return "구분 " + trade_side_of(r)
    if key == "b": return "체결가 " + fmt_price(r, "price", "fill_price")
    if key == "c": return "체결량 " + fmt_number(r, "qty", "quantity", "fill_qty")
    return "순손익 " + fmt_money(r, "net_profit", "net_realized", "net_pnl", "profit")
def position_reason_text(r):
    """The reason block under a holding in renderList (buy fill basis + the original signal)."""
    reason = trade_reason_of(r, "매수"); recorded = str(r.get("buy_reason_source") or "")
    if not recorded and reason == "원장에 매수 사유가 기록되지 않음": reason = "매수체결 근거 미연결 · 원본 BUY 체결 확인 필요"
    elif recorded: reason = "매수체결 근거 · " + reason
    sig = str(r.get("buy_signal_reason") or "").strip()
    if sig:
        from ..reasons import short_reason
        readable = trend_word(r, short_reason(sig, "매수"))
        if readable.startswith("원본 판단코드 확인 필요"): readable = "원본 신호코드 " + (sig if len(sig) <= 90 else sig[:87] + "…")
        reason += "\n신호선정 근거 · " + readable
    return reason
def overlay_live_stock_quotes(snapshot, positions):
    """Only the 2.5 s heartbeat's quote evidence is attached (never an executable depth / fill)."""
    live = (snapshot or {}).get("stock_quote_live_v086") or {}; quotes = live.get("quotes") or {}
    if not quotes or not positions: return
    for held in positions:
        if not isinstance(held, dict) or not is_stock_position(held): continue
        code = str(held.get("code") or held.get("symbol") or "").strip()
        if code.startswith("A") and len(code) == 7: code = code[1:]
        q = quotes.get(code)
        if not isinstance(q, dict): continue
        price = M.num(q, "price")
        if not finite(price) or price <= 0: continue
        held.update(stock_quote_checked_v066=True, stock_quote_status=q.get("status") or "NOT_RECEIVED", stock_quote_source=q.get("source") or "", stock_quote_venue=q.get("venue") or "",
                    stock_quote_exchange_at=q.get("exchange_at") or "", stock_quote_received_at=q.get("received_at") or "", stock_quote_expires_ms=int(q.get("expires_ms") or 0), stock_quote_display_price=price)

# ---------------------------------------------------------------- HistoryRow / prepareHistories / selectedHistory
STRATEGIES = {"stock": ["at", "ma", "close", "gmo", "trend", "news"], "coin": ["unified", "swap", "panic", "general", "ma", "trend"]}      # 0.4.4: without the virtual shorts
class HistoryRow:
    __slots__ = ("row", "source", "frame", "at", "market")
    def __init__(self, row, source, frame, at, market=""): self.row, self.source, self.frame, self.at, self.market = row, source, frame, at, market
def stats_for(rec, snapshot, m, s):
    """calculateStats for the history lists: the model's ledger totals + the live-quote overlay of the stock holdings + the trend watch list as the trend pending rows."""
    import copy
    st = M.calc_stats(rec, m, s)
    st.positions = [dict(p) for p in st.positions]
    if m == "stock": overlay_live_stock_quotes(snapshot, st.positions)
    if s == "trend":
        watches = ((rec or {}).get("market_trend_watch") or {}).get(m) or []
        st.pending = [c for c in watches if isinstance(c, dict) and time_frame_of(c) != "5m"]
    return st
def prepare_histories(rec, snapshot=None):
    buckets = {}
    for m in ("stock", "coin"):
        for s in STRATEGIES[m]:
            st = stats_for(rec, snapshot, m, s)
            for kind, data in (("positions", st.positions), ("pending", st.pending), ("executions", st.executions)):
                for row in data:
                    if not isinstance(row, dict): continue
                    frame = str(row.get("news_tier") or "").upper() if s == "news" else time_frame_of(row)
                    if s == "trend" and frame == "5m" and kind != "positions": continue          # retired trend 5m never reappears in pending / fills
                    item = HistoryRow(row, s, frame, row_timestamp(row), m)
                    buckets.setdefault(f"{m}/{s}/{kind}/all", []).append(item)
                    if not M.is_short(s):
                        buckets.setdefault(f"{m}/all/{kind}/all", []).append(item)
                    if frame: buckets.setdefault(f"{m}/{s}/{kind}/{frame}", []).append(item)
    for g in buckets.values(): g.sort(key=lambda x: -x.at)
    return buckets
def history_column_values(item, kind, market=None):
    r = item.row; m = market or item.market
    return {"name": name_of(r, m), "strategy": tag_of(item), "side": trade_side_of(r), "when": fill_time_of(r, kind, item.source),
            "buy": _dbl(position_buy_price(r)), "current": _dbl(position_mark(r)),
            "price": _dbl(M.num(r, "price", "fill_price", "limit_price")), "qty": _dbl(useful_number(r, "qty", "quantity", "holding_qty")), "pnl": _dbl(trade_pnl(r, kind)),
            "reason": trade_reason_of(r, trade_side_of(r) if kind == "executions" else "매수"), "score": _dbl(M.num(r, "score", "signal_score", "gmo_score")), "status": str(r.get("status") or r.get("state") or "")}
def _dbl(v):
    """Java Double.toString of the sort columns, but never scientific notation: the phone compared '6.2886E7' as TEXT (a 62,886,000 price sorted wrongly); the PC sorts every number numerically."""
    if not finite(v): return "NaN"
    t = f"{float(v):.8f}".rstrip("0").rstrip("."); return t or "0"
def filter_and_sort_history(data, q, values):
    """Each row is formatted once (never inside the sort comparator)."""
    prepared = {id(x): values(x) for x in data}
    data[:] = [x for x in data if q.matches(prepared[id(x)])]
    if q.sort_column:
        data.sort(key=_cmp_key(lambda x: prepared[id(x)].get(q.sort_column)), reverse=q.descending)
    return data

# ---------------------------------------------------------------- trade groups (tradeGroupKey / groupExecutions / buildTradeGroupCard numbers)
class TradeGroup:
    def __init__(self, key): self.key = key; self.rows = []
def trade_evidence_key(item, market=None):
    r = item.row; m = market or item.market
    symbol = str(r.get("code") or r.get("market") or ""); pid = str(r.get("position_id") or r.get("source_position_id") or "")
    return f"{m}|{item.source}|{item.frame}|{symbol}|{pid}|{item.at}|{r.get('id') or ''}"
def trade_group_key(item, market=None):
    r = item.row; m = market or item.market; uid = str(r.get("position_uid") or "").strip()
    if uid: return "uid|" + uid
    pid = str(r.get("position_id") or r.get("source_position_id") or "").strip(); code = str(r.get("code") or r.get("market") or r.get("symbol") or "").strip()
    if pid and code: return f"pid|{m}|{item.source}|{item.frame}|{code}|{pid}"
    return "row|" + trade_evidence_key(item, m)
def group_executions(full, filtered, market=None):
    """A group shows ALL fills of its trade; the order follows the filtered / sorted list."""
    by = {}
    for row in full: by.setdefault(trade_group_key(row, market), TradeGroup(trade_group_key(row, market))).rows.append(row)
    ordered, seen = [], set()
    for row in filtered:
        key = trade_group_key(row, market)
        if key in seen: continue
        seen.add(key)
        if key in by: ordered.append(by[key])
    for g in ordered: g.rows.sort(key=lambda x: x.at)
    return ordered
def fill_qty(r): return useful_number(r, "fill_qty", "qty", "sell_qty", "quantity")
def fill_price(r): return useful_number(r, "price", "fill_price")
def summarize_group(g, now_ms):
    """Every figure of buildTradeGroupCard. state: 0 open, 1 partly closed, 2 closed. tone: 'wait' | 'unknown' | 'up' | 'down'."""
    lead = g.rows[0]
    inverted_short = M.is_short(lead.source) or (bool(lead.row.get("short")) and lead.source not in ("swap", "panic", "unified"))
    if inverted_short:
        buys = [r for r in g.rows if trade_side_of(r.row) == "매도"]
        sells = [r for r in g.rows if trade_side_of(r.row) != "매도"]
    else:
        buys = [r for r in g.rows if trade_side_of(r.row) != "매도"]
        sells = [r for r in g.rows if trade_side_of(r.row) == "매도"]
    buy_qty = buy_amount = 0.0; buy_known = False; amount_known = True
    for b in buys:
        q, pr, amt = fill_qty(b.row), fill_price(b.row), useful_number(b.row, "buy_amount", "size")
        if finite(q) and q > 0: buy_qty += q; buy_known = True
        if finite(amt) and amt > 0: buy_amount += amt
        elif finite(q) and q > 0 and finite(pr) and pr > 0: buy_amount += q * pr
        else: amount_known = False
    sell_qty = sell_amount = pnl = cost_of_sold = rate_sum = 0.0; pnl_known = sell_known = False; rate_count = 0; sell_ats = []
    for s in sells:
        sell_ats.append(s.at); q, pr = fill_qty(s.row), fill_price(s.row)
        if finite(q) and q > 0:
            sell_qty += q; sell_known = True
            if finite(pr) and pr > 0: sell_amount += q * pr
        pp = useful_number(s.row, "net_profit", "net_realized", "net_pnl", "profit")
        if not finite(pp): pp = trade_pnl(s.row, "executions")
        if finite(pp): pnl += pp; pnl_known = True
        bought = useful_number(s.row, "buy_amount", "size")
        if finite(bought) and bought > 0: cost_of_sold += bought
        rr = useful_number(s.row, "net_pct", "return_pct", "pnl_pct")
        if not finite(rr): rr = trade_return_pct(s.row, "executions", pp)
        if finite(rr): rate_sum += rr; rate_count += 1
    eff_cost = cost_of_sold if cost_of_sold > 0 else (buy_amount if buy_amount > 0 else 0.0)
    rate = (rate_sum / rate_count) if rate_count else (pnl / eff_cost * 100.0 if pnl_known and eff_cost > 0 else NAN)
    if pnl_known and eff_cost > 0:
        rate = pnl / eff_cost * 100.0
    state = 0 if not sells else (1 if buy_known and sell_known and sell_qty < buy_qty * 0.999 else 2)
    usdt = any(str(b.row.get("currency") or "").upper() == "USDT" for b in buys)          # paid in won, priced in USDT: the amount over the quantity is not the price
    parts = [(fill_qty(b.row), fill_price(b.row)) for b in buys] if usdt else []; parts = [(q, p) for q, p in parts if finite(q) and q > 0 and finite(p) and p > 0]
    if usdt: avg_buy = sum(q * p for q, p in parts) / sum(q for q, _ in parts) if parts else fill_price(buys[0].row)
    elif buy_known and amount_known and buy_qty > 0: avg_buy = buy_amount / buy_qty
    else: avg_buy = useful_number(sells[0].row, "buy_price", "entry_price") if not buys else fill_price(buys[0].row)
    avg_sell = sell_amount / sell_qty if sell_known and sell_amount > 0 else NAN
    buy_at = buys[0].at if buys else 0; last_sell = max(sell_ats) if sell_ats else 0
    tone = "wait" if state == 0 else "unknown" if not finite(rate) and not pnl_known else ("up" if (pnl if pnl_known else rate) >= 0 else "down")
    rr_entry = None
    for hr in g.rows:
        found = hr.row.get("entry_rr")
        if isinstance(found, dict) and finite(M.num(found, "ratio")): rr_entry = found; break
    return dict(buys=buys, sells=sells, lead=lead, buy_qty=buy_qty, buy_amount=buy_amount, buy_known=buy_known, amount_known=amount_known, sell_qty=sell_qty, sell_known=sell_known, pnl=pnl, pnl_known=pnl_known,
                rate=rate, state=state, avg_buy=avg_buy, avg_sell=avg_sell, buy_at=buy_at, last_sell=last_sell, sell_ats=sell_ats, tone=tone, entry_rr=rr_entry,
                duration=hold_duration(buy_at, now_ms) if state == 0 else hold_duration(buy_at, last_sell), shown_qty=buy_qty if state == 0 else (sell_qty if sell_known else buy_qty))
def rr_texts(entry_rr):
    """The '매수시 손익비' pair of a trade card: ('1 : 2.00', '+6.0% / -3.0%', is_poor)."""
    if not entry_rr: return "기록 없음", "—", False
    ratio = M.num(entry_rr, "ratio"); levels = "—"
    gain, loss = M.num(entry_rr, "gain_pct"), M.num(entry_rr, "loss_pct")
    if finite(gain) and finite(loss): levels = f"+{gain:.1f}% / -{loss:.1f}%"
    return f"1 : {ratio:.2f}", levels, ratio <= 0.5

# ---------------------------------------------------------------- evidence (queryTradeHistoryEvidence / renderExecutionEvidenceStrip / policy columns)
POST_SALE_REFRESH_MS = 20000
EVIDENCE_CACHE_LIMIT = 1500
def build_evidence_requests(items, market, cache, fetched_at, pending, now_ms):
    """Up to 40 requests: rows with a position id + symbol; a SELL without post-sale quotes is re-asked every 20 s (genuine ticks may arrive later)."""
    requests = []; keys = []
    for item in items:
        if len(requests) >= 40: break
        row = item.row; pid = str(row.get("position_id") or row.get("source_position_id") or ""); symbol = str(row.get("code") or row.get("market") or "")
        if not pid or not symbol: continue
        key = trade_evidence_key(item, market); is_sell = trade_side_of(row) == "매도"; last = fetched_at.get(key, 0)
        if key in cache and (not is_sell or now_ms - last < POST_SALE_REFRESH_MS): continue
        if key in pending: continue
        pending.add(key)
        requests.append({"key": key, "market": market, "strategy": item.source, "frame": item.frame, "symbol": symbol, "position_id": pid, "side": "SELL" if is_sell else "BUY", "execution_id": str(row.get("id") or ""), "at": item.at}); keys.append(key)
    return requests, keys
def news_evidence(r, evidence):
    """뉴스매매 rows carry their own basis and post-sale high (the engine's news ledger), the other strategies are answered by the evidence request."""
    e = dict(evidence or {})
    if str(r.get("strategy") or "").lower() == "news":
        for k in ("verified_trade_basis", "post_sale_peak", "post_sale_peak_pct_from_buy", "post_sale_state", "post_sale_anchor_kind"):
            if r.get(k) is not None: e[k] = r[k]
    return e

def evidence_cells(item, evidence, loading, market):
    """The horizontal evidence strip of one fill: [(title, value, width_px)] plus the long text lines under it."""
    r = item.row; e = news_evidence(r, evidence); sell = trade_side_of(r) == "매도"; cells = []
    cells.append(("매매전략", tag_of(item), 150 if item.source == "unified" else 112))
    if "ma_v061_kind_label" in r: cells.append(("MA 신호유형", str(r.get("ma_v061_kind_label") or ""), 143))
    cells += [("체결시각", fill_time_of(r, "executions", item.source), 148), ("체결구분", trade_side_of(r), 78), ("체결가", fmt_price(r, "price", "fill_price"), 116), ("체결수량", fmt_number(r, "qty", "fill_qty"), 106)]
    if is_trend_row(r):
        cells.append(("마켓트렌드 원본 매수가", fmt_price(r, "entry_price", "buy_price"), 150))
        if sell:
            net = trade_pnl(r, "executions"); cells += [("원본 실현손익", fmt_money(r, "net_profit", "net_pnl"), 132), ("원본 매도수익률", signed_pct(trade_return_pct(r, "executions", net)), 125)]
    verified = str(e.get("verified_trade_basis") or "")
    cells.append(("매수·매도 근거", verified if verified else trade_reason_of(r, trade_side_of(r)), 475 if verified else 250))
    if not sell and "entry_signal_reason" in e: cells.append(("MA 실제 진입신호", str(e.get("entry_signal_reason") or ""), 310))
    if not sell and "entry_signal_ma120_delta" in e: cells.append(("매수봉 MA120 기울기", str(e.get("entry_signal_ma120_delta") or ""), 138))
    if not sell and "entry_signal_source" in e: cells.append(("후보 기록 출처", str(e.get("entry_signal_source") or ""), 245))
    cells += [("AI 연계 출처", evidence_value(e, "ai_source_count", "개"), 115), ("AI 검증 요인", evidence_value(e, "ai_factor_count", "개"), 115)]
    if not sell: post_high = "매도 전 · 해당없음"
    elif e.get("post_sale_peak") is not None: post_high = money(M.num(e, "post_sale_peak"))
    elif loading: post_high = "자료 불러오는 중"
    elif "post_sale_state" in e: post_high = "실제 후속 시세 미관측"
    else: post_high = "매도후 추적원장 연결 대기"
    cells += [("매도 이후 고가", post_high, 182), ("매수가 대비 고가", "매도 전" if not sell else evidence_percent3(e, "post_sale_peak_pct_from_buy"), 154)]
    if not sell: post_state = "아직 매도 체결 없음"
    else:
        post_state = (("부분매도 후 · " if e.get("post_sale_anchor_kind") == "PARTIAL_SELL" else "전량매도 후 · ") if "post_sale_anchor_kind" in e else "") + ("조회 중" if loading else str(e.get("post_sale_state") or "") if "post_sale_state" in e else "후속 관측 기록 미연결")
    cells += [("후속 관측상태", post_state, 196), ("원본 포지션 ID", str(r.get("position_id") or r.get("source_position_id") or "미기록"), 210)]
    lines = []
    if verified: lines.append("매매조건·체결 근거  " + verified)
    else:
        reason = trade_reason_of(r, trade_side_of(r)); line = ("매도 근거  " if sell else "매수 근거  ") + reason
        px = fmt_price(r, "price", "fill_price"); entry_px = fmt_price(r, "entry_price", "buy_price")
        if sell and entry_px != "미기록" and px != "미기록": line += f" · 매수가 {entry_px} → 매도가 {px}"
        elif not sell and px != "미기록": line += f" · 체결가 {px}"
        if r.get("realized_pct") is not None: line += " · 실현 " + signed_pct(M.num(r, "realized_pct"))
        lines.append(line)
    if not sell and "candidate_reason" in e: lines.append("원본 매수후보 판단 · " + str(e.get("candidate_reason") or ""))
    return cells, lines
POLICY_COLUMNS = ("identity", "side", "reason", "when", "price", "qty", "pnl", "position_id", "ai_sources", "ai_factors", "post_sale_peak", "post_sale_pct", "post_sale_state")
POLICY_LABELS = {"identity": "종목명", "side": "매수 / 매도", "reason": "판단 근거", "when": "체결 시점", "score": "당시 시장점수", "price": "체결가", "qty": "체결수량", "pnl": "순손익", "position_id": "포지션 ID",
                 "ai_sources": "AI 연계출처", "ai_factors": "AI 검증요인", "post_sale_peak": "매도후 고가", "post_sale_pct": "매수가 대비 고가%", "post_sale_state": "관측상태"}
def policy_label(column, strategy=""):
    if column == "reference": return "전환봉 발생 / 매수일" if strategy == "trend" else "기준봉 발생 / D일 / 매수일"
    return POLICY_LABELS.get(column, column)
def policy_column_weight(key): return {"identity": 1.5, "side": 0.85, "reason": 2.6, "when": 1.75, "score": 1.05}.get(key, 1.0)
def policy_values(item, evidence, market, score_lookup=None):
    record = item.row; side = trade_side_of(record); pnl = trade_pnl(record, "executions"); rec = score_lookup(item.at) if score_lookup else None
    evidence = news_evidence(record, evidence)
    return {"identity": name_of(record, market) + "\n" + tag_of(item), "side": side, "reason": trade_reason_of(record, side), "when": fill_time_of(record, "executions", item.source),
            "reference": reference_timeline_of(record, item.source), "score": "미기록" if rec is None else f"{rec:+.1f}", "price": fmt_money(record, "price", "fill_price"), "qty": fmt_number(record, "qty", "fill_qty"),
            "pnl": money(pnl) if finite(pnl) else "미기록", "position_id": str(record.get("position_id") or "미기록"), "ai_sources": evidence_value(evidence, "ai_source_count", "개"),
            "ai_factors": evidence_value(evidence, "ai_factor_count", "개"), "post_sale_peak": money(M.num(evidence, "post_sale_peak")) if evidence.get("post_sale_peak") is not None else "미기록",
            "post_sale_pct": evidence_percent3(evidence, "post_sale_peak_pct_from_buy"), "post_sale_state": evidence_value(evidence, "post_sale_state", "")}
def policy_entries(buckets, market, scoped, target_market, target_strategy, target_code):
    key = f"{market}/{target_strategy if scoped else 'all'}/executions/all"; out = []
    for item in buckets.get(key, []):
        row = item.row
        if not row: continue
        code = str(row.get("code") or row.get("market") or "")
        if not scoped or policy_matches(target_market, target_strategy, target_code, market, item.source, code): out.append(item)
    return out

# ---------------------------------------------------------------- MarketResearchScoreLookup / HoldSessions / symbol link / four taps
def score_timeline(ledger_root, market):
    """{ts_seconds: score} from market_research_v033.sqlite3 (read-only); {} when missing / unreadable (shown as 미기록, never a synthetic value)."""
    import pathlib
    f = pathlib.Path(ledger_root) / "market_research_v033.sqlite3"; out = {}
    if not f.is_file() or market not in ("stock", "coin"): return out
    try:
        con = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True)
        try:
            for ts, score in con.execute("SELECT ts,score FROM score_events WHERE market=? ORDER BY ts", (market,)):
                if score is not None and math.isfinite(score) and -100 <= score <= 100: out[int(ts)] = float(score)
        finally: con.close()
    except sqlite3.Error: return {}
    return out
def score_at(timeline, epoch_ms):
    """The last sample at or BEFORE the fill, at most 15 minutes old."""
    import bisect
    if not timeline or epoch_ms <= 0: return None
    keys = sorted(timeline); at = epoch_ms // 1000; i = bisect.bisect_right(keys, at) - 1
    return None if i < 0 or at - keys[i] > 900 else timeline[keys[i]]
CLOSED = ("2026-10-09", "2026-12-25", "2026-12-31"); GMO_SELL_SESSION = 16
def is_session(d): return d.weekday() < 5 and d.isoformat() not in CLOSED
def session_index(entry, today):
    if entry is None or today is None or today < entry: return 0
    n = 0; d = entry
    for _ in range(800):
        if d > today: break
        n += is_session(d); d += dt.timedelta(days=1)
    return n
def session_date(entry, n):
    if entry is None or n < 1: return None
    c = 0; d = entry
    for _ in range(2000):
        if is_session(d):
            c += 1
            if c == n: return d
        d += dt.timedelta(days=1)
    return None
def day_of(ms): return None if ms <= 0 else dt.datetime.fromtimestamp(ms / 1000, KST).date()
def elapsed(frm, to):
    if frm <= 0 or to < frm: return ""
    m = (to - frm) // 60000; return f"{m // 1440:02d}:{(m % 1440) // 60:02d}:{m % 60:02d}"
def stock_label(bought, now, gmo, limit):
    t = elapsed(bought, now)
    if not t: return ""
    n = session_index(day_of(bought), day_of(now)); sell = GMO_SELL_SESSION if gmo else limit
    return t if n < 1 else t + f" ({n}" + (f"/{sell}" if sell >= 1 else "") + ")"
def _days(d):
    r = round(d * 10.0) / 10.0; return str(int(r)) if r == int(r) else f"{r:.1f}"
def coin_label(bought, now, hold_until):
    t = elapsed(bought, now)
    if not t: return ""
    if hold_until <= bought: return t
    return t + f" ({_days((now - bought) / 86400000.0)}/{_days((hold_until - bought) / 86400000.0)})"
def parse_millis(text):
    if text is None or not str(text).strip() or str(text).strip().lower() == "null": return 0
    t = str(text).strip().replace(" ", "T")
    try:
        d = dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
        if d.tzinfo is None: d = d.replace(tzinfo=KST)
        return int(d.timestamp() * 1000)
    except ValueError: pass
    try: return int(dt.datetime.fromisoformat(t[:19]).replace(tzinfo=KST).timestamp() * 1000)
    except ValueError: return 0
def symbol_url(row, market):
    """openSymbolInBrowser: Naver Finance for 6-digit stock codes, Upbit exchange for KRW/BTC/USDT pairs; anything else opens nothing."""
    raw = str(row.get("code") or row.get("market") or "").strip().upper()
    if market == "stock":
        return "https://finance.naver.com/item/main.naver?code=" + raw if re.fullmatch(r"[0-9]{6}", raw) else None
    pair = raw[len("CRIX.UPBIT."):] if raw.startswith("CRIX.UPBIT.") else raw
    return "https://upbit.com/exchange?code=CRIX.UPBIT." + pair if re.fullmatch(r"(KRW|BTC|USDT)-[A-Z0-9]{2,20}", pair) else None
class FourTap:
    """bindSymbolFourTap: four rapid taps (<= 850 ms apart) on the same symbol; returns True on the fourth."""
    def __init__(self): self.last_key = ""; self.last_ms = 0; self.count = 0
    def tap(self, key, now_ms):
        if key == self.last_key and now_ms - self.last_ms <= 850: self.count += 1
        else: self.count = 1
        self.last_key, self.last_ms = key, now_ms
        if self.count == 4: self.count = 0; return True
        return False
def strategy_stopped(pause_result, market, ui, frame):
    """strategyStopped: the engine's pause state ({"ok":true,"state":{"markets":{...}}}); 'general' is stored as 'reference'."""
    try:
        if not pause_result.get("ok"): return False
        rows = pause_result["state"]["markets"].get(market) or []
        sid = "reference" if ui == "general" else ui
        for row in rows:
            if row.get("id") != sid: continue
            if row.get("paused"): return True
            return bool(frame) and frame in (row.get("paused_frames") or [])
    except (KeyError, TypeError, AttributeError): pass
    return False
