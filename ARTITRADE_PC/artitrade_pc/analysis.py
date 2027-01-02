"""Port of AnalysisV0990 (the 분석 tab): trades = all SELL rows of one position; buckets by hour / frame / weekday / market score at the BUY / BTC follow; suggestions only where the evidence is large."""
import math
from . import edition, model as M
MIN_N, GAP_PP, BIG_LOSS_PCT, STOP_PCT = 12, 12.0, -3.0, 3.0
HOURS = ["00~04시", "04~08시", "08~12시", "12~16시", "16~20시", "20~24시"]; SCORE_BANDS = ["-100~-81", "-80~-61", "-60~-41", "-40~-21", "-20~-1", "0~19", "20~39", "40~59", "60~79", "80~100"]; BTC_WORDS = ["BTC추종", "BTC무관", "BTC반대"]
class Trade:
    def __init__(self): self.key = ""; self.pnl = 0.0; self.cost = 0.0; self.entry_at = 0; self.exit_at = 0; self.frame = ""; self.buy_score = M.NAN; self.sell_score = M.NAN; self.btc = ""
    def pct(self): return self.pnl / self.cost * 100.0 if self.cost > 0 else M.NAN
    def win(self): return self.pnl > 0
class Bucket:
    def __init__(self, label): self.label = label; self.n = self.wins = self.big_losses = self.pct_n = 0; self.pct_sum = 0.0
    def win_rate(self): return self.wins * 100.0 / self.n if self.n else M.NAN
    def avg_pct(self): return self.pct_sum / self.pct_n if self.pct_n else M.NAN
    def add(self, t):
        self.n += 1; self.wins += t.win(); p = t.pct()
        if M.finite(p):
            self.pct_sum += p; self.pct_n += 1; self.big_losses += p <= BIG_LOSS_PCT
class Suggestion:
    def __init__(self, kind, bucket, n, pnl_of_those, gain, consistent, win_rate): self.kind, self.bucket, self.n, self.pnl_of_those, self.gain, self.consistent, self.win_rate = kind, bucket, n, pnl_of_those, gain, consistent, win_rate
def score_band(score):
    if not M.finite(score) or score < -100 or score > 100: return ""
    return SCORE_BANDS[min(len(SCORE_BANDS) - 1, int(math.floor((score + 100) / 20)))]
def btc_word(label):
    t = (label or "").strip()
    return next((w for w in BTC_WORDS if t.startswith(w)), "")
def trades(executions):
    by = {}
    for i, r in enumerate(executions or []):
        if not isinstance(r, dict) or not M._is_sell(r): continue
        pnl = M._first_num(r, M._D_PNL)
        if not M.finite(pnl): continue
        key = str(r.get("position_uid") or "").strip()
        if not key:
            try: pid = int(r.get("position_id") or r.get("source_position_id") or 0)
            except (TypeError, ValueError): pid = 0
            if pid > 0: key = f"p{pid}"
        if not key:
            code = str(r.get("code") or r.get("symbol") or ""); entry = str(r.get("entry_at") or r.get("entry_date") or ""); key = f"row{i}" if not code or not entry else f"c{code}|{entry}"
        t = by.setdefault(key, Trade()); t.key = key; t.pnl += pnl; cost = M.num(r, "buy_amount")
        if M.finite(cost) and cost > 0: t.cost += cost
        if t.entry_at == 0 and r.get("entry_at") not in (None, ""): t.entry_at = M.to_ms(r["entry_at"])
        at = M._first_ts(r, M._D_TS); t.exit_at = max(t.exit_at, at); fr = str(r.get("tf") or r.get("frame") or "")
        if fr and not edition.LIVE: t.frame = fr
        if not M.finite(t.buy_score) and r.get("buy_score") is not None: t.buy_score = M.num(r, "buy_score")
        if r.get("sell_score") is not None and at >= t.exit_at: t.sell_score = M.num(r, "sell_score")
        if not t.btc: t.btc = btc_word(str(r.get("btc_follow") or ""))
    return list(by.values())
class Result:
    def __init__(self):
        self.trades = self.with_entry_time = self.big_losses = self.with_buy_score = self.with_sell_score = 0; self.win_rate = self.avg_pct = self.avg_big_loss_pct = self.avg_sell_minus_buy = self.avg_hold_win = self.avg_hold_loss = M.NAN
        self.by_hour = {h: Bucket(h) for h in HOURS}; self.by_frame = {}; self.by_weekday = {w: Bucket(w) for w in M.WEEKDAYS}; self.by_buy_score = {b: Bucket(b) for b in SCORE_BANDS}; self.by_btc = {b: Bucket(b) for b in BTC_WORDS}
def analyse(ts):
    out = Result(); wins = pct_n = big_n = hw_n = hl_n = drift_n = 0; pct_sum = big_sum = hold_win = hold_loss = drift_sum = 0.0
    for t in ts:
        out.trades += 1; wins += t.win(); p = t.pct()
        if M.finite(p):
            pct_sum += p; pct_n += 1
            if p <= BIG_LOSS_PCT: big_n += 1; big_sum += p
        if t.frame: out.by_frame.setdefault(t.frame, Bucket(t.frame)).add(t)
        band = score_band(t.buy_score)
        if band: out.with_buy_score += 1; out.by_buy_score[band].add(t)
        if M.finite(t.sell_score): out.with_sell_score += 1
        if M.finite(t.buy_score) and M.finite(t.sell_score): drift_sum += t.sell_score - t.buy_score; drift_n += 1
        if t.btc: out.by_btc[t.btc].add(t)
        if t.entry_at > 0:
            out.with_entry_time += 1; import datetime as dt; z = dt.datetime.fromtimestamp(t.entry_at / 1000, M.KST)
            out.by_hour[HOURS[z.hour // 4]].add(t); out.by_weekday[M.WEEKDAYS[z.weekday()]].add(t)
            if t.exit_at > t.entry_at:
                mins = (t.exit_at - t.entry_at) / 60000.0
                if t.win(): hold_win += mins; hw_n += 1
                else: hold_loss += mins; hl_n += 1
    out.big_losses = big_n
    if out.trades: out.win_rate = wins * 100.0 / out.trades
    if pct_n: out.avg_pct = pct_sum / pct_n
    if big_n: out.avg_big_loss_pct = big_sum / big_n
    if drift_n: out.avg_sell_minus_buy = drift_sum / drift_n
    if hw_n: out.avg_hold_win = hold_win / hw_n
    if hl_n: out.avg_hold_loss = hold_loss / hl_n
    return out
def _hour_bucket(ms):
    import datetime as dt; return HOURS[dt.datetime.fromtimestamp(ms / 1000, M.KST).hour // 4]
def _weekday(ms):
    import datetime as dt; return M.WEEKDAYS[dt.datetime.fromtimestamp(ms / 1000, M.KST).weekday()]
def suggestions(ts):
    out = []
    if not ts or len(ts) < MIN_N * 2: return out
    exits = sorted(t.exit_at for t in ts); median = exits[len(exits) // 2]; total_n = len(ts)
    for kind in ("FRAME", "HOUR", "WEEKDAY", "SCORE", "BTC"):
        groups = {}
        for t in ts:
            key = t.frame if kind == "FRAME" else score_band(t.buy_score) if kind == "SCORE" else t.btc if kind == "BTC" else ((_hour_bucket(t.entry_at) if kind == "HOUR" else _weekday(t.entry_at)) if t.entry_at > 0 else "")
            if key: groups.setdefault(key, []).append(t)
        for key, g in groups.items():
            if len(g) < MIN_N or len(g) >= total_n: continue
            s = first = second = 0; wins = a = b = 0
            for t in g:
                r = round(t.pnl); s += r; wins += t.win()
                if t.exit_at <= median: first += r; a += 1
                else: second += r; b += 1
            if s >= 0: continue
            out.append(Suggestion(kind, key, len(g), s, -s, a >= 3 and b >= 3 and first < 0 and second < 0, wins * 100.0 / len(g)))
    big = big_sum = gain = 0
    for t in ts:
        p = t.pct()
        if not M.finite(p) or p > -STOP_PCT or t.cost <= 0: continue
        big += 1; big_sum += round(t.pnl); gain += round(-t.cost * STOP_PCT / 100.0 - t.pnl)
    if big >= 5 and gain > 0: out.append(Suggestion("STOP", f"-{int(STOP_PCT)}%", big, big_sum, gain, False, M.NAN))
    out.sort(key=lambda s: -s.gain)
    ranked = [s for s in out if s.consistent or s.kind == "STOP"] + [s for s in out if not (s.consistent or s.kind == "STOP")]
    return ranked[:4]
