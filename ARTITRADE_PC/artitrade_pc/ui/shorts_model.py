"""Pure logic (no Qt) of the virtual-short screens: ports of ShortBoardUi (rule table / order / rows / detail), ShortControl (control file), ShadowShortSummary,
HoldSessions.elapsed/parseMillis, the MA waiting list (MaWaitBridgeV0770 JSON) and strategyStopped. Phone sources: ShortBoardUi.java, ShortControl.java,
ShadowShortSummary.java, UnifiedVisualActivity.renderShortBoard/renderShadowShort/renderMaEntryObservations/strategyStopped."""
import datetime as _dt, json, math, os, pathlib, time
from .. import edition, model as M, paths
from ..live import signals as S

KST = M.KST
# ---------------------------------------------------------------- ShortBoardUi constants
MIN_SAMPLE = 30
RULES = ["LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR"]
RULE_NAME = ["전매(롱)", "전매 기존(숏)", "전매 거울(숏)", "분할(롱)", "분할 기존(숏)", "분할 거울(숏)"]
REF = [True, False, False, True, False, False]            # the two long rules are the reference line: shown, never added to the strategy's result
FRAMES = ["5m", "30m", "60m", "day"]
FRAME_NAME = ["5분", "30분", "1시간", "일봉"]
STRATEGY_TITLE = {"sref": "기준봉(S)", "sma": "MA(S)"}      # strategyName(); the strategy keys of the phone
KIND_OF = {"sref": "reference", "sma": "ma"}               # ShortControl.kindOf
KIND_LABEL = {"reference": "기준봉(S)", "ma": "MA(S)"}      # ShortControl.label
SHADOW_LEGS = RULES                                         # ShadowShortSummary.LEGS (same order)
SHADOW_TITLES = RULE_NAME
SHADOW_SHORT_TITLES = ["전매롱", "전매기존", "전매거울", "분할롱", "분할기존", "분할거울"]

def finite(v): return M.finite(v)
def jnum(o, key, default=M.NAN):
    """ShortBoardUi.num: a missing / null key gives the default; a non-number gives NaN."""
    if not isinstance(o, dict) or o.get(key) is None: return default
    v = o[key]
    if isinstance(v, bool): return default
    try: return float(v)
    except (TypeError, ValueError): return default
def signed_n(v):
    """ShortBoardUi.signed: whole won with a + sign, no unit (the caller adds 원)."""
    r = int(math.floor(v + 0.5))                      # Java Math.round: half up, also for negatives
    return ("+" if r > 0 else "") + f"{r:,}"
def tone_key(v, known): return "muted" if not known else "profit" if v > 0 else "loss" if v < 0 else "text"
def frame_name(tf):
    return FRAME_NAME[FRAMES.index(tf)] if tf in FRAMES else tf
def price_text(v):
    """ShortBoardUi.price: USDT price, as many decimals as the size needs."""
    if not finite(v) or v <= 0: return "—"
    return (f"{v:,.2f}" if v >= 1000 else f"{v:,.4f}" if v >= 1 else f"{v:.6f}")
def usdt(v):
    """UnifiedVisualActivity.usdt (Locale.US)."""
    return "—" if not finite(v) or v <= 0 else price_text(v)
def score_text(v): return "기록 없음" if not finite(v) else f"{v:+.1f}"
def clock_text(ms):
    if ms <= 0: return "—"
    z = _dt.datetime.fromtimestamp(ms / 1000, KST); return f"{z.month:02d}-{z.day:02d} {z.hour:02d}:{z.minute:02d}"
def price_age(mark_at_ms, now_ms=None):
    """UnifiedVisualActivity.priceAge: how old the shown Bybit price is."""
    if mark_at_ms <= 0: return "대기"
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    sec = max(0, (now_ms - mark_at_ms) // 1000)
    return f"{sec}초 전" if sec < 60 else f"{sec // 60}분 전" if sec < 3600 else f"{sec // 3600}시간 전"
def parse_millis(text):
    """HoldSessions.parseMillis: ISO date-time as the ledger writes it (offset, or KST when none); 0 when unreadable."""
    if text is None: return 0
    t = str(text).strip()
    if not t or t.lower() == "null": return 0
    t = t.replace(" ", "T")
    try:
        d = _dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
        if d.tzinfo is None: d = d.replace(tzinfo=KST)
        return int(d.timestamp() * 1000)
    except ValueError: pass
    try: return int(_dt.datetime.fromisoformat(t[:19]).replace(tzinfo=KST).timestamp() * 1000)
    except ValueError: return 0
def elapsed(from_ms, to_ms):
    """HoldSessions.elapsed: "DD:HH:MM" between two instants, "" when unknown."""
    if from_ms <= 0 or to_ms < from_ms: return ""
    m = (to_ms - from_ms) // 60000
    return f"{m // 1440:02d}:{(m % 1440) // 60:02d}:{m % 60:02d}"

# ---------------------------------------------------------------- board
def order_rules(summary):
    """The row order of the board: result-bearing short rules by net desc, short rules without a closed trade in owner order, the reference rows last."""
    def entry(i): s = (summary or {}).get(RULES[i]); return s if isinstance(s, dict) else None
    def closed(i): s = entry(i); return bool(s) and int(jnum(s, "closed", 0)) > 0
    idx = list(range(len(RULES)))
    def key(i):
        s = entry(i)
        return (1 if REF[i] else 0, 0 if closed(i) else 1, -(jnum(s, "net_krw", 0.0)) if closed(i) else i)
    return sorted(idx, key=key)

def board_totals(summary):
    """Hero numbers: the four short rules only (reference rows never count)."""
    closed = wins = open_ = 0; net = 0.0; max_abs = 1.0
    for i, rule in enumerate(RULES):
        s = (summary or {}).get(rule)
        if not isinstance(s, dict): continue
        max_abs = max(max_abs, abs(jnum(s, "net_krw", 0.0)))
        if REF[i]: continue
        closed += int(jnum(s, "closed", 0)); wins += int(jnum(s, "wins", 0)); open_ += int(jnum(s, "open", 0)); net += jnum(s, "net_krw", 0.0)
    return {"closed": closed, "wins": wins, "open": open_, "net": net, "max_abs": max_abs}

def hero_sub(t):
    c, o = t["closed"], t["open"]
    if c == 0: return "아직 끝난 거래가 없습니다" + (f" · 진행 {o}건" if o > 0 else "")
    return f"숏 4가지 규칙 합계 · 청산 {c}건 · 승률 {int(math.floor(100.0 * t['wins'] / c + 0.5))}%" + (f" · 진행 {o}건" if o > 0 else "")

def link_text(paused, link):
    """State chip of the board header: (text, colour key)."""
    if paused: return "일시정지", "wait"
    if link == "OK": return "Bybit 연결 정상", "profit"
    if link == "STALE": return "응답 없음", "loss"
    return "연결 대기", "muted"

def rule_line(s):
    """ruleRow: the meta line and the 표본 부족 chip. s = rule_summary entry (or None)."""
    closed = int(jnum(s, "closed", 0)) if s else 0; open_ = int(jnum(s, "open", 0)) if s else 0
    if closed == 0: return (f"진행 {open_}건 · 아직 끝난 거래 없음" if open_ > 0 else "거래 없음"), False
    win, avg, pf = jnum(s, "win_rate"), jnum(s, "avg_pct"), jnum(s, "profit_factor")
    parts = [f"{closed}건 · 승률 " + ("—" if not finite(win) else f"{int(math.floor(win + 0.5))}%")]
    if finite(avg): parts.append(f"평균 {avg:+.2f}%")
    if finite(pf): parts.append("손익비 " + ("∞" if pf >= 99.0 else f"{pf:.2f}"))
    if open_ > 0: parts.append(f"진행 {open_}")
    return " · ".join(parts), (0 < closed < MIN_SAMPLE)

def frame_chip(ledger, rule, key):
    """The 전체 / 5분 / 30분 / 1시간 / 일봉 chip: (net, closed)."""
    if key == "all":
        s = ((ledger or {}).get("rule_summary") or {}).get(rule); return (jnum(s, "net_krw", 0.0), int(jnum(s, "closed", 0))) if isinstance(s, dict) else (0.0, 0)
    cell = (((ledger or {}).get("rule_table") or {}).get(key) or {}).get(rule)
    return (jnum(cell, "net_krw", 0.0), int(jnum(cell, "closed", 0))) if isinstance(cell, dict) else (0.0, 0)

def detail_series(ledger, rule, frame):
    root = (ledger or {}).get("rule_series" if frame == "all" else "cell_series") or {}
    s = root.get(rule if frame == "all" else f"{frame}|{rule}")
    if isinstance(s, list) and len(s) >= 2: return [float(x) if isinstance(x, (int, float)) else 0.0 for x in s]
    return None

def detail_trades(ledger, rule, frame, limit=12):
    """The latest trades under the open rule: 'all' = rule_trades filtered by rule (first 12), else cell_trades[frame|rule]."""
    if frame == "all":
        out = []
        for t in (ledger or {}).get("rule_trades") or []:
            if isinstance(t, dict) and t.get("rule") == rule:
                out.append(t)
                if len(out) >= limit: break
        return out
    lst = ((ledger or {}).get("cell_trades") or {}).get(f"{frame}|{rule}") or []
    return [t for t in lst if isinstance(t, dict)][:limit]

def trade_texts(t, now_ms=None):
    """tradeRow: (who, result, tone key, line1, line2)."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    open_ = t.get("status") == "OPEN"
    krw = jnum(t, "unrealized" if open_ else "net_krw"); pct = jnum(t, "net_pct")
    who = f"{t.get('name', '')} · {frame_name(str(t.get('tf', '')))} #{int(jnum(t, 'id', 0))}"
    result = "—" if not finite(krw) else ("보유 " if open_ else "") + signed_n(krw) + "원" + (f" ({pct:+.2f}%)" if not open_ and finite(pct) else "")
    buy_ms = parse_millis(t.get("buy_at", ""))
    line1 = f"진입 {price_text(jnum(t, 'buy_price'))} · {clock_text(buy_ms)} · 시장점수 {score_text(jnum(t, 'buy_score'))}"
    if open_: line2 = f"현재가 {price_text(jnum(t, 'mark'))} · 보유 {elapsed(buy_ms, now_ms)}"
    else:
        sell_ms = parse_millis(t.get("sell_at", "")); reason = str(t.get("sell_reason") or "")
        line2 = f"청산 {price_text(jnum(t, 'sell_price'))} · {clock_text(sell_ms)} · 시장점수 {score_text(jnum(t, 'sell_score'))}" + (f" · {reason}" if reason else "")
    return who, result, tone_key(krw, finite(krw)), line1, line2

# ---------------------------------------------------------------- ShortControl (coin/short_control_v125.json, read by the engine every cycle)
SEED_MIN, SEED_MAX = 10000, 2000000000
DEFAULT_SEED = [[2000000, 1000000, 1000000, 2000000], [1000000, 2000000, 2000000, 2000000]]
KINDS = ["reference", "ma"]
def control_file(): return paths.ledger_dir() / "coin" / "short_control_v125.json"
def control_read():
    try:
        d = json.loads(control_file().read_text(encoding="utf-8")); return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}
def control_write(all_):
    """Temp file + atomic replace (Windows: retry while the engine's reader has the file open); UTF-8."""
    f = control_file(); f.parent.mkdir(parents=True, exist_ok=True); tmp = f.with_name(f.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh: fh.write(json.dumps(all_, ensure_ascii=False)); fh.flush(); os.fsync(fh.fileno())
    for i in range(8):
        try: os.replace(tmp, f); return
        except PermissionError: time.sleep(0.05 * (i + 1))
    raise IOError("short control not saved")
def control_paused(all_, kind): return bool((all_.get(kind) or {}).get("paused", False))
def control_frame_paused(all_, kind, frame): return frame in ((all_.get(kind) or {}).get("paused_frames") or [])
def control_set_paused(kind, frame, pause):
    """frame None = the whole strategy."""
    all_ = control_read(); k = all_.setdefault(kind, {})
    if not isinstance(k, dict): k = all_[kind] = {}
    if frame is None: k["paused"] = bool(pause)
    else:
        now = [f for f in (k.get("paused_frames") or []) if f != frame]
        if pause: now.append(frame)
        k["paused_frames"] = now
    control_write(all_); return all_
def default_seed(kind, frame): return DEFAULT_SEED[1 if kind == "ma" else 0][FRAMES.index(frame) if frame in FRAMES else 0]
def control_seed(all_, kind, frame):
    s = (all_.get(kind) or {}).get("seed") or {}
    if isinstance(s, dict) and frame in s:
        try: return int(s[frame])
        except (TypeError, ValueError): pass
    return default_seed(kind, frame)
def control_set_seeds(kind, seeds):
    for v in seeds.values():
        if v < SEED_MIN or v > SEED_MAX: raise ValueError("시드는 1만원~20억원 범위")
    all_ = control_read(); k = all_.setdefault(kind, {})
    if not isinstance(k, dict): k = all_[kind] = {}
    k["seed"] = {f: int(v) for f, v in seeds.items()}; control_write(all_); return all_
def legacy_off_flag(): return paths.ledger_dir() / "coin" / "short_shadow_v108_off"
def board_paused(kind):
    """renderShortBoard: paused = the legacy whole-loop flag of 1.0.8 OR the control file."""
    return legacy_off_flag().exists() or control_paused(control_read(), kind)
def toggle_pause(kind):
    """The board's pause button: clear the legacy flag, then flip the control file's whole-strategy flag."""
    try: legacy_off_flag().unlink()
    except OSError: pass
    now = control_paused(control_read(), kind); control_set_paused(kind, None, not now); return not now

# ---------------------------------------------------------------- ShadowShortSummary
def summary_file(): return paths.ledger_dir() / "coin" / "short_shadow_v108_summary.json"
class Leg:
    def __init__(self): self.n = 0; self.win_rate = self.avg = self.sum = self.profit_factor = self.hold_min = M.NAN; self.ambiguous = 0
class Recent:
    def __init__(self): self.symbol = self.kind = self.frame = self.at = ""; self.net = [M.NAN] * 6
class ShadowSummary:
    def __init__(self, root):
        self.root = root; self.last_ok_at = self.last_error = self.updated_at = ""; self.errors = self.universe = self.signals = self.fills = self.exits = self.expired = self.pending = self.open = 0; self.recent = []
    @staticmethod
    def parse(text):
        try: o = json.loads(text)
        except (TypeError, ValueError): return None
        if not isinstance(o, dict): return None
        s = ShadowSummary(o); link = o.get("link") or {}
        s.last_ok_at = str(link.get("last_ok_at") or ""); s.last_error = str(link.get("last_error") or ""); s.errors = int(jnum(link, "errors", 0)); s.universe = int(jnum(link, "universe", 0)); s.updated_at = str(o.get("updated_at") or "")
        c = o.get("counts") or {}
        for k in ("signals", "fills", "exits", "expired", "pending", "open"): setattr(s, k, int(jnum(c, k, 0)))
        for x in o.get("recent") or []:
            if not isinstance(x, dict): continue
            r = Recent(); r.symbol, r.kind, r.frame, r.at = (str(x.get(k) or "") for k in ("symbol", "kind", "frame", "at")); net = x.get("net") or {}
            for k, leg in enumerate(SHADOW_LEGS): r.net[k] = jnum(net, leg) if isinstance(net, dict) and net.get(leg) is not None else M.NAN
            s.recent.append(r)
        return s
    @staticmethod
    def read(file=None):
        try: return ShadowSummary.parse((file or summary_file()).read_text(encoding="utf-8"))
        except OSError: return None
    @staticmethod
    def _leg(group, leg):
        l = Leg(); x = (group or {}).get(leg) if isinstance(group, dict) else None
        if not isinstance(x, dict): return l
        l.n = int(jnum(x, "n", 0))
        if l.n > 0: l.win_rate, l.avg, l.sum, l.profit_factor, l.hold_min, l.ambiguous = jnum(x, "win_rate"), jnum(x, "avg"), jnum(x, "sum"), jnum(x, "profit_factor"), jnum(x, "hold_min"), int(jnum(x, "ambiguous", 0))
        return l
    def all(self, leg): return self._leg(self.root.get("all"), leg)
    def kind(self, kind, leg): return self._leg((self.root.get("by_kind") or {}).get(kind), leg)
    def frame(self, frame, leg): return self._leg((self.root.get("by_frame") or {}).get(frame), leg)
    def ambiguous_total(self): return sum(self.all(l).ambiguous for l in SHADOW_LEGS)
    def link_state(self, now_ms=None):
        """OK = the shadow read Bybit within 3 minutes; STALE = older; NONE = never."""
        now_ms = int(time.time() * 1000) if now_ms is None else now_ms
        if not self.last_ok_at: return "NONE"
        t = parse_millis(self.last_ok_at)
        if t <= 0: return "NONE"
        return "OK" if now_ms - t <= 180000 else "STALE"
    def best_leg(self, lo=0, hi=None):
        hi = len(SHADOW_LEGS) if hi is None else hi; best, v = -1, -1e18
        for i in range(lo, min(hi, len(SHADOW_LEGS))):
            l = self.all(SHADOW_LEGS[i])
            if l.n > 0 and finite(l.avg) and l.avg > v: v, best = l.avg, i
        return best
def link_of(summary, now_ms=None): return "NONE" if summary is None else summary.link_state(now_ms)
def shadow_pct(v): return "—" if not finite(v) else f"{v:+.2f}%"
def shadow_tone(v): return "muted" if not finite(v) else "profit" if v > 0.005 else "loss" if v < -0.005 else "text"
def hold_text(minutes):
    return f"{minutes / 1440.0:.1f}일" if minutes >= 1440 else f"{minutes / 60.0:.1f}시간" if minutes >= 60 else f"{minutes:.0f}분"
def shadow_link_chip(link):
    return ("● 연결 정상", "profit") if link == "OK" else ("● 응답 없음", "loss") if link == "STALE" else ("● 대기 중", "muted")
def shadow_note(amb): return f"수수료·펀딩비·호가차 반영, 실주문 아님. 1분봉으로 판단하며 같은 1분에 두 선을 다 건드린 {amb}건은 손절이 먼저 난 것으로 계산했습니다. 하락장 구간의 결과일 수 있습니다."

# ---------------------------------------------------------------- MA waiting list / strategyStopped (shims write pc_state/ma_wait_*.json)
def _read_state(name):
    try: return json.loads((paths.state_dir() / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}
def ma_wait_rows(market, now_ms=None):
    """MaWaitBridge JSON, only when it is younger than 60 s (the engine publishes it continuously): the rows of this market."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    d = _read_state("ma_wait_v0770")
    if now_ms - int(jnum(d, "at", 0)) >= 60000: return []
    try: o = json.loads(d.get("state") or "{}")
    except (TypeError, ValueError): return []
    rows = o.get(market) if isinstance(o, dict) else None
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
def strategy_stopped(market, ui, frame, pause_result=None):
    """UnifiedVisualActivity.strategyStopped: a stopped strategy (whole) or stopped time frame is not shown in any waiting list. `ui` = the screen's strategy id."""
    r = pause_result if pause_result is not None else None
    if r is None:
        d = _read_state("ma_wait_pause")
        try: r = json.loads(d.get("result") or "{}")
        except (TypeError, ValueError): return False
    if not isinstance(r, dict) or not r.get("ok"): return False
    rows = (((r.get("state") or {}).get("markets") or {}).get(market)) or []
    sid = "reference" if ui == "general" else ui
    for row in rows:
        if not isinstance(row, dict) or row.get("id") != sid: continue
        if row.get("paused"): return True
        return bool(frame) and frame in (row.get("paused_frames") or [])
    return False
def ma_observations(market, now_ms=None, pause_result=None):
    """renderMaEntryObservations part 2: the symbols that wait for the MA entry (120 line down, >= 3 of the 4 short lines up), stopped strategies / frames left out."""
    if edition.LIVE: return [r for r in ma_wait_rows(market, now_ms) if str(r.get("tf") or "") in S.SIGNALS["ma"] and not strategy_stopped(market, "ma", "", pause_result)]
    return [r for r in ma_wait_rows(market, now_ms) if not strategy_stopped(market, "ma", str(r.get("tf") or ""), pause_result)]
def wait_status_text(records):
    """The coin MA's 'why no buy-wait / holding' line (hub coin.ma.wait_status.text, ma_wait_status_v180)."""
    ws = (((records or {}).get("coin") or {}).get("ma") or {}).get("wait_status")
    return str(ws.get("text") or "") if isinstance(ws, dict) else ""
TF_LABEL = {"5m": "5분", "30m": "30분", "60m": "1시간", "day": "일봉"}      # UnifiedVisualActivity.tfLabel
def tf_label(tf): return TF_LABEL.get(tf, tf)
def frame_of(row):
    """timeFrameOf: the first of tf / timeframe / frame / account_frame / strategy_tf."""
    for k in ("tf", "timeframe", "frame", "account_frame", "strategy_tf"):
        v = row.get(k)
        if v not in (None, ""): return str(v).lower()
    return ""
