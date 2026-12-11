"""2026-12-11 (owner: "which dates in the last year did people judge the market extremely cheap"). The five criteria of cheap_study.py evaluated on every day of the last 365 days (no forward window needed),
for BTC and for the coins with enough history. Output: per date the number of criteria BTC met, how many coins met >= 3 / >= 4, the BTC close and the BTC return afterwards (7 / 30 days when available).
Usage: cheap_dates.py <markets file> <out json>"""
import json, sys, math, statistics, datetime as dt
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import cheap_study as cs


def crit(rows, i):
    C = [r[4] for r in rows]; V = [r[5] for r in rows]; VAL = [r[6] for r in rows]; vw = [VAL[k] / V[k] if V[k] > 0 else C[k] for k in range(len(rows))]
    c = C[i]; v90 = sum(V[i - 89:i + 1]); ab = sum(V[k] for k in range(i - 89, i + 1) if vw[k] > c)
    c1 = v90 > 0 and ab / v90 >= .95
    v365 = sum(V[i - 364:i + 1]); vwap = sum(VAL[i - 364:i + 1]) / v365 if v365 > 0 else c; c2 = c <= .65 * vwap
    c3 = c / (sum(C[i - 199:i + 1]) / 200) <= .70
    prof = {}
    for k in range(max(0, i - 749), i + 1):
        b = math.floor(math.log(vw[k]) / math.log(1.02)); prof[b] = prof.get(b, 0) + VAL[k]
    b0 = math.floor(math.log(c) / math.log(1.02)); rank = sorted(prof.values(), reverse=True).index(prof[b0]) + 1 if b0 in prof else len(prof)
    c4 = rank <= max(1, int(0.2 * len(prof)))
    pv = statistics.mean(V[i - 20:i]); r = cs.rsi14(C, i); c5 = pv > 0 and V[i] >= 2.5 * pv and r is not None and r <= 30
    return (bool(c1), bool(c2), bool(c3), bool(c4), bool(c5))


def main():
    markets = open(sys.argv[1]).read().split(); per = {}; btc = None
    for m in markets:
        rows = cs.daily(m)
        if len(rows) < 800: continue
        n = len(rows); d = {}
        for i in range(max(400, n - 365), n): d[rows[i][0]] = crit(rows, i)
        per[m] = d
        if m == "KRW-BTC": btc = rows
    dates = sorted(set(x for d in per.values() for x in d)); idx = {r[0]: k for k, r in enumerate(btc)}; out = []
    for dte in dates:
        cnt = [sum(per[m][dte]) for m in per if dte in per[m]]
        b = per["KRW-BTC"].get(dte); k = idx.get(dte)
        row = {"date": dte, "btc_n": sum(b) if b else None, "btc_c": b, "coins": len(cnt), "ge3": sum(x >= 3 for x in cnt), "ge4": sum(x >= 4 for x in cnt), "btc_close": btc[k][4] if k is not None else None}
        if k is not None:
            for h in (1, 7, 30):
                if k + h < len(btc): row["btc_ret_%d" % h] = round(100 * (btc[k + h][4] / btc[k][4] - 1), 1)
        out.append(row)
    json.dump({"markets": list(per), "days": out}, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
    top = sorted(out, key=lambda r: (-(r["ge4"]), -(r["btc_n"] or 0), -r["ge3"]))[:25]
    for r in sorted(top, key=lambda r: r["date"]): print(r["date"], "BTC", r["btc_n"], r["btc_c"], "BTC %s" % r["btc_close"], "코인 ge3 %d ge4 %d /%d" % (r["ge3"], r["ge4"], r["coins"]), {k: v for k, v in r.items() if k.startswith("btc_ret")})


if __name__ == "__main__": main()
