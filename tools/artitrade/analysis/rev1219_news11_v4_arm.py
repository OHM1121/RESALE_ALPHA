"""GEM November news directives v4 (corrected closes) on the program's news rules, with and without the owner's break-even rule
(BE: once the price has been ABOVE the buy price, a fall back to the buy price sells everything). 5-minute program bars where they exist, else KRX daily prices
with both intraday orders; on the entry day only prices AFTER the buy are used (a buy on the way down cannot use the earlier high, a buy after rising over the stop
cannot use the earlier low). argv: <program stock dir> <news11 dir> <python dir>"""
import sys, json, sqlite3, datetime as dt
sys.path.insert(0, sys.argv[3]); import news_risk_guard as G
FEE, TAX = G.FEE_RATE, G.SELL_TAX_RATE
ORD = [("11-09", "064480", "브리지텍", "20261109", 2180, 2110, 2120, 7.8),
       ("11-17", "052460", "아이크래프트", "20261117", 5740, 5560, 5470, 8.9),
       ("11-17", "281820", "케이씨텍", "20261117", 73700, 71400, 71600, 6.5),
       ("11-23", "282720", "금양그린파워", "20261123", 7830, 7590, 7460, 8.6),
       ("11-23", "348080", "큐라티스", "20261123", 4190, 4060, 3995, 8.6),
       ("11-27", "351320", "넥사다이내믹스", "20261127", 4855, 4705, 4625, 11.2)]
db = sqlite3.connect("file:" + sys.argv[1] + "/all_venue_bars_v0440.sqlite3?mode=ro", uri=True, timeout=30)
def b5(code, day):
    rows = db.execute("select ts, open, high, low, close from bars_all where code=? and frame='5m' and ts>=? order by ts", (code, day)).fetchall()
    return [(r[0], float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows if "0900" <= r[0][8:12] < "1530"]
def yday(code):
    r = json.load(open(f"{sys.argv[2]}/{code}_1d.json")); q = r["indicators"]["quote"][0]
    return [(dt.datetime.fromtimestamp(t, dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d"), o, h, l, c) for t, o, h, l, c in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"]) if o]
def entry_px(op, h, l, lim, sl, realprev):
    cap = realprev * 1.07                      # live quote's previous close: no buy above +7 %
    if sl < op <= lim and op <= cap: return op, "open"
    if op > lim and l <= lim and lim > sl: return lim, "down"
    if op <= sl and h > sl: return min(lim, G.round_up_to_tick(sl + 1)), "up"
    return None, None
def pnl(lots, e, qty): return sum(q * p * (1 - FEE - TAX) for q, p, _ in lots) - e * qty * (1 + FEE)
def run5(o, be):
    _, code, name, day, lim, sl, pc, tp = o; realprev = REAL[code]; end = (dt.date(int(day[:4]), int(day[4:6]), int(day[6:])) + dt.timedelta(days=1)).strftime("%Y%m%d") + "1515"
    e = None; lots = []
    for ts, op, h, l, c in b5(code, day):
        if e is None:
            if ts[:8] != day or ts[8:12] < "0910" or ts[8:12] >= "1450": continue
            e, how = entry_px(op, h, l, lim, sl, realprev)
            if e is None: continue
            qty = int(400000 // e); q = qty; pk = e; half = False; armed = False; continue
        if ts[:12] >= end: lots.append((q, op, "시간청산 " + ts[4:12])); q = 0; break
        if be and armed and l <= e: lots.append((q, min(op, e), "본전청산 " + ts[4:12])); q = 0; break
        if l <= op * 0.97 and op * 0.97 > sl: lots.append((q, op * 0.97, "급락청산 " + ts[4:12])); q = 0; break
        if l <= sl: lots.append((q, min(op, sl), "손절 " + ts[4:12])); q = 0; break
        if not half and h >= e * (1 + tp / 100):
            hq = q // 2; lots.append((hq, max(op, e * (1 + tp / 100)), "50%익절 " + ts[4:12])); q -= hq; half = True
        pk = max(pk, h)
        if half and l <= pk * 0.97: lots.append((q, min(op, pk * 0.97), "추적청산 " + ts[4:12])); q = 0; break
        if h > e * (1 + ARM): armed = True
    if e is None: return None
    return e, qty, lots
def runday(o, be, low_first):
    _, code, name, day, lim, sl, pc, tp = o; rows = yday(code); realprev = REAL[code]
    end = (dt.date(int(day[:4]), int(day[4:6]), int(day[6:])) + dt.timedelta(days=1)).strftime("%Y%m%d")
    i = next(k for k, r in enumerate(rows) if r[0] == day); _, op, h, l, c = rows[i]
    e, how = entry_px(op, h, l, lim, sl, realprev)
    if e is None: return None
    qty = int(400000 // e); q = qty; lots = []; half = False; armed = False; t = e * (1 + tp / 100)
    for d, op2, h2, l2, c2 in rows[i:]:
        if d > end: lots.append((q, op2, "시간청산 " + d[4:])); q = 0; break
        if d == day:
            op2 = e
            if how == "down": h2 = max(e, c2)
            if how == "up": l2 = min(e, c2)
        def low_side():
            nonlocal q
            if be and armed and l2 <= e: lots.append((q, min(op2, e), "본전청산 " + d[4:])); q = 0; return True
            if l2 <= sl: lots.append((q, min(op2, sl), "손절 " + d[4:])); q = 0; return True
            return False
        def high_side():
            nonlocal q, half, armed
            if not half and h2 >= t: hq = q // 2; lots.append((hq, max(op2, t), "50%익절 " + d[4:])); q -= hq; half = True
            if h2 > e * (1 + ARM): armed = True
        if low_first:
            if low_side(): break
            high_side()
        else:
            high_side()
            if half and l2 <= h2 * 0.97: lots.append((q, h2 * 0.97, "추적청산 " + d[4:])); q = 0; break
            if low_side(): break
        if d == end: lots.append((q, c2, "시간청산 " + d[4:] + "(종가 근사)")); q = 0; break
    return e, qty, lots
REAL = {}
for o in ORD:
    rows = yday(o[1]); i = next(k for k, r in enumerate(rows) if r[0] == o[3]); REAL[o[1]] = rows[i - 1][4]
ARM = float(sys.argv[4]) / 100
for be in (True,):
    print("=== " + ("본전청산 규칙 넣음" if be else "지시서 v4 그대로 (프로그램 규칙)"))
    lo = hi = 0.0
    for o in ORD:
        date, code, name, day, lim, sl, pc, tp = o
        head = f"{date} {name} (지시서 전일종가 {pc:,} / 실제 {REAL[code]:,.0f}, 지정가 {lim:,}, 손절 {sl:,}, 익절 +{tp}%)"
        if b5(code, day):
            r = run5(o, be)
            if r is None: print(head, "[5분봉] 매수 안 됨"); continue
            e, qty, lots = r; v = pnl(lots, e, qty); lo += v; hi += v
            print(head, f"[5분봉] {qty}주 x {e:,.0f}원 -> " + ", ".join(f"{w} {q}주 {p:,.0f}원" for q, p, w in lots) + f" = {v:+,.0f}원")
        else:
            out = []
            for lf in (True, False):
                r = runday(o, be, lf)
                if r is None: out = None; break
                e, qty, lots = r; v = pnl(lots, e, qty); out.append(v)
                print(head, f"[일봉 {'저가 먼저' if lf else '고가 먼저'}] {qty}주 x {e:,.0f}원 -> " + ", ".join(f"{w} {q}주 {p:,.0f}원" for q, p, w in lots) + f" = {v:+,.0f}원")
            if out is None: print(head, "[일봉] 매수 안 됨"); continue
            lo += min(out); hi += max(out)
    print(f"합계 {lo:+,.0f}원 ~ {hi:+,.0f}원")
