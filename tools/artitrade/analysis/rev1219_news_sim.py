"""Replay GEM's news directives (12-15 .. 12-18) on stored 5-minute KRX bars with the program's exit rules (news_execution_bridge): stop, take profit 50 %, 3 % trailing, time stop.
The directives carry limit_price 0 (INVALID in the program); two price choices are simulated: A = previous close x 1.07 (the gap-ban ceiling), B = previous close."""
import sqlite3, sys, json, datetime as dt
sys.path.insert(0, sys.argv[2]); import news_risk_guard as G
db = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True, timeout=30)
DIR = [("20261215_001", "WEEKLY", "272210", "한화시스템", "20261215", 300000, 3.0, 5.0, 3.0, 7),
       ("20261216_001", "DAILY", "267270", "HD건설기계", "20261216", 450000, 3.0, 7.0, 3.0, 1),
       ("20261218_002", "WEEKLY", "028260", "삼성물산", "20261218", 400000, 3.0, 5.0, 3.0, 7)]
FEE, TAX = 0.00015, 0.002
def bars5(code):
    rows = db.execute("select ts, open, high, low, close from bars where code=? and frame='5m' and ts>='20261210' order by ts", (code,)).fetchall()
    return [(r[0], float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows if "0900" <= r[0][8:12] < "1530"]
def prev_close(code, day):
    r = db.execute("select close from bars where code=? and frame='day' and ts<? order by ts desc limit 1", (code, day + "000000")).fetchone()
    return float(r[0])
for did, tier, code, name, day, budget, sl, tp, tr, tsd in DIR:
    pc = prev_close(code, day); b = bars5(code)
    end_day = (dt.date(int(day[:4]), int(day[4:6]), int(day[6:])) + dt.timedelta(days=tsd)).strftime("%Y%m%d")
    for label, lim in (("A 전일종가+7%", G.round_down_to_tick(pc * 1.07)), ("B 전일종가", G.round_down_to_tick(pc))):
        entry = None; out = []
        for ts, o, h, l, c in b:
            if ts[:8] < day: continue
            if entry is None:
                if ts[:8] != day or ts[8:12] < "0910" or ts[8:12] >= "1450": continue
                if o <= lim: entry = o
                elif l <= lim: entry = lim
                else: continue
                qty = int(budget // entry); stop = entry * (1 - sl / 100); peak = entry; half = False; qopen = qty; cash = 0.0; t_in = ts
                continue
            if ts[:8] > end_day or (ts[:8] == end_day and ts[8:12] >= "1515"):
                cash += qopen * o; out.append(("시간청산", ts, o)); qopen = 0; break
            if l <= stop: px = min(o, stop); cash += qopen * px; out.append(("손절", ts, px)); qopen = 0; break
            if not half and h >= entry * (1 + tp / 100):
                q2 = qopen // 2; px = entry * (1 + tp / 100); cash += q2 * px; qopen -= q2; half = True; out.append(("익절50%", ts, px)); peak = h
            if half:
                peak = max(peak, h)
                if l <= peak * (1 - tr / 100): px = min(o, peak * (1 - tr / 100)); cash += qopen * px; out.append(("추적손절", ts, px)); qopen = 0; break
        if entry is None:
            print(f"{did} {name} {label}: 매수 안 됨 (전일 종가 {pc:,.0f}원, 매수가 {lim:,}원)"); continue
        mark = None
        if qopen:
            mark = b[-1][4]; cash += qopen * mark; out.append(("미청산 평가(12-18 종가)", b[-1][0], mark))
        cost = qty * entry * (1 + FEE); proceeds = cash * (1 - FEE - TAX)
        print(f"{did} {name} {label}: {t_in[4:12]} {qty}주 x {entry:,.0f}원 (전일 종가 {pc:,.0f}원) -> {[(k, t[4:12], round(p)) for k, t, p in out]} 손익 {proceeds - cost:+,.0f}원 ({(proceeds/cost-1)*100:+.2f}%)")
