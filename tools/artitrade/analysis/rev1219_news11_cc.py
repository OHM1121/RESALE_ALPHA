"""GEM news directives of 2026-11 (v3 file) replayed with the program's news bridge rules (news_execution_bridge / news_risk_guard):
buy 09:10 .. valid_until at the first ask, never above the directive limit or +7 % over the previous close; exits: flash drop 3 %, stop_loss_price,
50 % at entry x (1 + take_profit_pct) (the program ignores target_price), then 3 % trailing from the high since entry, time stop at 15:15 of entry day + time_stop_days
(calendar; a weekend stop sells at the next session's first price). 5-minute KRX bars from the program where they exist, else KRX daily prices (Yahoo) with both intraday orders.
argv: <program stock dir> <news11 dir with Yahoo daily> <python dir>"""
import sys, json, sqlite3, datetime as dt
sys.path.insert(0, sys.argv[3]); import news_risk_guard as G
FEE = G.FEE_RATE; TAX = G.SELL_TAX_RATE
ORD = [("11-09", "064480", "브리지텍", "20261109", 2200, 2130, 2140, 7.3, 2360, 1),
       ("11-17", "052460", "아이크래프트", "20261117", 5700, 5520, 5430, 9.6, 6250, 1),
       ("11-17", "281820", "케이씨텍", "20261117", 73300, 71100, 71200, 7.1, 78500, 1),
       ("11-23", "282720", "금양그린파워", "20261123", 9720, 9420, 9260, 9.1, 10600, 1),
       ("11-23", "348080", "큐라티스", "20261123", 4230, 4100, 4030, 8.7, 4600, 1),
       ("11-27", "351320", "넥사다이내믹스", "20261127", 4945, 4795, 4710, 11.2, 5500, 1)]
db = sqlite3.connect("file:" + sys.argv[1] + "/all_venue_bars_v0440.sqlite3?mode=ro", uri=True, timeout=30)
def b5(code, day):
    rows = db.execute("select ts, open, high, low, close from bars_all where code=? and frame='5m' and ts>=? order by ts", (code, day)).fetchall()
    return [(r[0], float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows if "0900" <= r[0][8:12] < "1530"]
def yday(code):
    r = json.load(open(f"{sys.argv[2]}/{code}_1d.json")); q = r["indicators"]["quote"][0]
    return [(dt.datetime.fromtimestamp(t, dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d"), o, h, l, c) for t, o, h, l, c in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"]) if o]
def stop_ts(day, n):
    d = dt.date(int(day[:4]), int(day[4:6]), int(day[6:])) + dt.timedelta(days=n); return d.strftime("%Y%m%d") + "1515"
def entry_px(op, h, l, lim, sl):
    """news_risk_guard: buy only when stop < price <= limit (R_NO_STOP when price <= stop)."""
    if sl < op <= lim: return op
    if op > lim and l <= lim: return lim if lim > sl else None
    if op <= sl and h > sl: return min(lim, G.round_up_to_tick(sl + 1))
    return None
def settle(lots, entry, qty):
    cost = entry * qty * (1 + FEE); proc = sum(q * p * (1 - FEE - TAX) for q, p, _ in lots); return proc - cost
def run5(o):
    _, code, name, day, lim, sl, pc, tp, tgt, tsd = o; bars = b5(code, day); end = stop_ts(day, tsd)
    e = None; lots = []
    for ts, op, h, l, c in bars:
        if e is None:
            if ts[:8] != day or ts[8:12] < "0910" or ts[8:12] >= "1450": continue
            e = entry_px(op, h, l, lim, sl)
            if e is None: continue
            qty = int(400000 // e); q = qty; pk = e; half = False; continue
        if ts[:12] >= end: lots.append((q, op, "시간청산 " + ts[4:12])); q = 0; break
        if l <= op * 0.97 and op * 0.97 > sl: lots.append((q, op * 0.97, "급락청산 " + ts[4:12])); q = 0; break
        if l <= sl: lots.append((q, min(op, sl), "손절 " + ts[4:12])); q = 0; break
        if not half and h >= e * (1 + tp / 100):
            hq = q // 2 if q > 1 else 0; lots.append((hq, max(op, e * (1 + tp / 100)), "50%익절 " + ts[4:12])); q -= hq; half = True
        pk = max(pk, h)
        if half and l <= pk * 0.97: lots.append((q, min(op, pk * 0.97), "추적청산 " + ts[4:12])); q = 0; break
    if e is None: return None
    return e, qty, lots, (q, bars[-1][4]) if q else None
def runday(o, low_first):
    _, code, name, day, lim, sl, pc, tp, tgt, tsd = o; rows = yday(code); end = stop_ts(day, tsd)[:8]
    i = next(k for k, r in enumerate(rows) if r[0] == day); d0, op, h, l, c = rows[i]; prev = rows[i - 1][4]
    e = entry_px(op, h, l, lim, sl)
    if e is None: return None, prev
    qty = int(400000 // e); q = qty; lots = []; half = False
    for d, op2, h2, l2, c2 in rows[i:]:
        if d > end: lots.append((q, op2, "시간청산 " + d[4:])); q = 0; break
        if d == day: op2 = e
        t = e * (1 + tp / 100)
        if low_first:
            if l2 <= sl: lots.append((q, min(op2, sl), "손절 " + d[4:])); q = 0; break
            if not half and h2 >= t: hq = q // 2; lots.append((hq, t, "50%익절 " + d[4:])); q -= hq; half = True
        else:
            if not half and h2 >= t:
                hq = q // 2; lots.append((hq, t, "50%익절 " + d[4:])); q -= hq; half = True
                if l2 <= h2 * 0.97: lots.append((q, h2 * 0.97, "추적청산 " + d[4:])); q = 0; break
            if l2 <= sl: lots.append((q, min(op2, sl), "손절 " + d[4:])); q = 0; break
        if d == end: lots.append((q, c2, "시간청산 " + d[4:] + " 15:15(종가 근사)")); q = 0; break
    return (e, qty, lots), prev

# CC buy prices: GEM's own pricing rule (previous close x its +3 % / +5 % uplift) applied to the REAL KRX previous close; stop kept at GEM's distance under the limit;
# take_profit_pct = GEM's.  REAL previous closes (KRX, Yahoo) of the order days.
REAL = {"064480": 2105, "052460": 5430, "281820": 71200, "282720": 7400, "348080": 4030, "351320": 4625}
NEW = []
for (date, code, name, day, lim, sl, pc, tp, tgt, tsd) in ORD:
    rp = REAL[code]; up = lim / pc; nl = G.round_down_to_tick(int(rp * up)); ns = G.round_up_to_tick(int(nl * sl / lim + 0.999))
    NEW.append((date, code, name, day, nl, ns, rp, tp, tgt, tsd))
    print(f"{date} {name}: GEM 매수가 {lim:,} 손절 {sl:,} (전일종가 {pc:,}) -> CC 매수가 {nl:,} 손절 {ns:,} (KRX 전일종가 {rp:,}, +{(up-1)*100:.1f}%), 익절률 {tp}% = {nl*(1+tp/100):,.0f}원")
ORD = NEW
tot = {"5m": 0}
for o in ORD:
    date, code, name, day, lim, sl, pc, tp, tgt, tsd = o
    if b5(code, day):
        r = run5(o)
        if r is None: print(f"{date} {name}: 5분봉, 매수 안 됨"); continue
        e, qty, lots, rest = r; pnl = settle(lots, e, qty)
        print(f"{date} {name} [5분봉] 매수 {qty}주 x {e:,.0f}원 -> " + ", ".join(f"{w} {q}주 {p:,.0f}원" for q, p, w in lots) + f" = {pnl:+,.0f}원")
    else:
        for lf in (True, False):
            r, prev = runday(o, lf)
            tag = "저가 먼저" if lf else "고가 먼저"
            if r is None: print(f"{date} {name} [일봉] 매수 안 됨 (지시서 전일종가 {pc:,} / KRX 전일종가 {prev:,.0f})"); break
            e, qty, lots = r; pnl = settle(lots, e, qty)
            print(f"{date} {name} [일봉 {tag}] 매수 {qty}주 x {e:,.0f}원 (KRX 전일종가 {prev:,.0f}) -> " + ", ".join(f"{w} {q}주 {p:,.0f}원" for q, p, w in lots) + f" = {pnl:+,.0f}원")
    for d, op, h, l, c in yday(code):
        if day <= d <= str(int(day) + 3): print(f"      {d} 시 {op:,.0f} 고 {h:,.0f} 저 {l:,.0f} 종 {c:,.0f}")
