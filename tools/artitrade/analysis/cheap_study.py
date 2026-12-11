"""2026-12-11 (owner: "when does the market feel EXTREMELY cheap - run my five criteria on 3 years of daily bars and verify what happened next").
Five criteria (all computed at the close of day t from the past only):
 c1 trapped holders : >= 95 % of the last 90 days' volume traded (day VWAP) above today's close
 c2 below average cost: close <= 65 % of the last-365-day volume-weighted average price (>= 35 % discount)
 c3 history extreme : close / 200-day mean <= 0.70
 c4 old trading zone : the 2 % price bin of today's close is in the top 20 % by volume of the trailing 750 days
 c5 capitulation    : today's volume >= 2.5x the previous 20 days AND daily RSI(14) <= 30
Verification: forward return from the close of day t at 1 / 3 / 7 / 14 / 30 days, hit rate, the further fall and the rebound inside 30 days, against all days and against the naive rule "30-day drop >= 40 %". Independent episodes = signals of one coin at least 10 days apart.
Usage: cheap_study.py <markets file> <out json> (downloads daily candles from the public Upbit API; evaluation window = the last 3 years)"""
import json, sys, time, math, bisect, statistics, urllib.request, datetime as dt
KST = dt.timezone(dt.timedelta(hours=9))
H = (1, 3, 7, 14, 30)


def get(url):
    for a in range(6):
        try: return json.loads(urllib.request.urlopen(url, timeout=20).read())
        except Exception: time.sleep(1 + a)
    return []


def daily(m, since="2019-01-01"):
    out, to = [], None
    while True:
        d = get("https://api.upbit.com/v1/candles/days?market=%s&count=200" % m + ("&to=" + to if to else "")); time.sleep(0.15)
        if not d: break
        out += d; to = d[-1]["candle_date_time_utc"]
        if to[:10] <= since or len(d) < 200: break
    out = sorted({x["candle_date_time_utc"]: x for x in out}.values(), key=lambda x: x["candle_date_time_utc"])
    return [(x["candle_date_time_utc"][:10], x["opening_price"], x["high_price"], x["low_price"], x["trade_price"], x["candle_acc_trade_volume"], x["candle_acc_trade_price"]) for x in out]


def rsi14(cl, i):
    if i < 15: return None
    g = l = 0.0
    for k in range(i - 13, i + 1):
        d = cl[k] - cl[k - 1]; g += max(d, 0); l += max(-d, 0)
    return 100 if l == 0 else 100 - 100 / (1 + g / l)


def analyse(rows):
    n = len(rows); C = [r[4] for r in rows]; Hh = [r[2] for r in rows]; Ll = [r[3] for r in rows]; V = [r[5] for r in rows]; VAL = [r[6] for r in rows]
    vw = [VAL[i] / V[i] if V[i] > 0 else C[i] for i in range(n)]; out = []
    start = max(400, 0)
    for i in range(start, n - 30):
        c = C[i]
        v90 = sum(V[i - 89:i + 1]); ab = sum(V[k] for k in range(i - 89, i + 1) if vw[k] > c)
        c1 = v90 > 0 and ab / v90 >= .95
        v365 = sum(V[i - 364:i + 1]); vwap = sum(VAL[i - 364:i + 1]) / v365 if v365 > 0 else c
        c2 = c <= .65 * vwap
        ma200 = sum(C[i - 199:i + 1]) / 200; c3 = c / ma200 <= .70
        prof = {}
        for k in range(i - 749 if i >= 749 else 0, i + 1):
            b = math.floor(math.log(vw[k]) / math.log(1.02)); prof[b] = prof.get(b, 0) + VAL[k]
        b0 = math.floor(math.log(c) / math.log(1.02)); rank = sorted(prof.values(), reverse=True).index(prof.get(b0, 0)) + 1 if b0 in prof else len(prof)
        c4 = rank <= max(1, int(0.2 * len(prof)))
        pv = statistics.mean(V[i - 20:i]) if i >= 20 else 0; r = rsi14(C, i)
        c5 = pv > 0 and V[i] >= 2.5 * pv and r is not None and r <= 30
        hi30 = max(Hh[i - 29:i + 1]); naive = c / hi30 - 1 <= -.40
        fw = {h: C[i + h] / c - 1 for h in H}; dn = min(Ll[i + 1:i + 31]) / c - 1; up = max(Hh[i + 1:i + 31]) / c - 1
        out.append({"date": rows[i][0], "n": c1 + c2 + c3 + c4 + c5, "c": (c1, c2, c3, c4, c5), "naive": naive, "fw": fw, "dn": dn, "up": up})
    return out


def summarise(sel, label):
    if not sel: return {"label": label, "n": 0}
    return {"label": label, "n": len(sel), "ret_mean_pct": {h: round(100 * statistics.mean(x["fw"][h] for x in sel), 2) for h in H},
            "hit_pct": {h: round(100 * sum(x["fw"][h] > 0 for x in sel) / len(sel), 1) for h in H},
            "further_fall_30d_mean_pct": round(100 * statistics.mean(x["dn"] for x in sel), 2), "rebound_30d_mean_pct": round(100 * statistics.mean(x["up"] for x in sel), 2)}


def main():
    markets = open(sys.argv[1]).read().split(); res = {"per_market_days": {}}; allx = []
    for m in markets:
        rows = daily(m)
        if len(rows) < 800: continue
        xs = analyse(rows); cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3 * 365)).strftime("%Y-%m-%d")
        xs = [x for x in xs if x["date"] >= cut]
        for x in xs: x["m"] = m
        allx += xs; res["per_market_days"][m] = len(xs)
    def episodes(sel):
        sel = sorted(sel, key=lambda x: (x["m"], x["date"])); eps = []; last = {}
        for x in sel:
            d = dt.date.fromisoformat(x["date"])
            if x["m"] not in last or (d - last[x["m"]]).days >= 10: eps.append(x)
            last[x["m"]] = d
        return eps
    res["all_days"] = summarise(allx, "all days")
    res["naive_drop40"] = summarise([x for x in allx if x["naive"]], "30-day drop >= 40 %")
    for k in (3, 4, 5):
        sel = [x for x in allx if x["n"] >= k]; res["criteria_ge_%d" % k] = summarise(sel, ">= %d of 5" % k); res["episodes_ge_%d" % k] = summarise(episodes(sel), ">= %d of 5, independent episodes" % k)
    for j, name in enumerate(("c1_trapped", "c2_below_cost", "c3_history_extreme", "c4_old_zone", "c5_capitulation")):
        res["single_" + name] = summarise([x for x in allx if x["c"][j]], name)
    btc = [x for x in allx if x["m"] == "KRW-BTC" and x["n"] >= 4]
    res["btc_days_ge_4"] = [{"date": x["date"], "n": x["n"], "c": x["c"], "ret_pct": {h: round(100 * x["fw"][h], 1) for h in H}, "further_fall_pct": round(100 * x["dn"], 1)} for x in btc]
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
    for k in ("per_market_days",): print(k, len(res[k]), "markets")
    for k in ("all_days", "naive_drop40", "criteria_ge_3", "episodes_ge_3", "criteria_ge_4", "episodes_ge_4", "criteria_ge_5", "episodes_ge_5"): print(json.dumps(res[k], ensure_ascii=False))


if __name__ == "__main__": main()
