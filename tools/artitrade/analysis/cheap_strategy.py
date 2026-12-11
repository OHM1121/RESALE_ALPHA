"""2026-12-11 (owner: "can it make money as a strategy over 3 years: buy at the close when the market is extremely cheap, sell:
from the first profit target on track the high and sell everything when price falls X % from the peak").
Daily Upbit bars, coins with >= 800 bars (top-30 by value), last 3 years. Entry = close of a day on which >= K of the 5 'cheap' criteria hold (cheap_dates.crit).
One position per coin; signals while holding are skipped. Exit: first target +T1 % touched (high) -> from then trail the peak (daily high), sell all when low <= peak*(1-X);
the target day itself is not trailed (conservative, no intraday order). Stop: none or -S % (low). Forced exit at the close after MAXH days / last bar (marked open).
Costs: 0.05 % per side + 0.1 % slippage on stop / trail exits (market type). 200,000 won per trade.
Usage: cheap_strategy.py <markets file> <out json> [cache.json]"""
import json, sys, os, random, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cheap_study as cs, cheap_dates as cd

SZ = 200000.0; FEE = 0.0005; SLIP = 0.001; MAXH = 180


def load(markets, cache):
    if cache and os.path.exists(cache): return json.load(open(cache))
    d = {m: cs.daily(m) for m in markets}
    if cache: json.dump(d, open(cache, "w"))
    return d


def trade(rows, i, T1, X, S):
    e = rows[i][4]; peak = None; n = len(rows)
    for j in range(i + 1, min(n, i + 1 + MAXH)):
        o, h, l, c = rows[j][1], rows[j][2], rows[j][3], rows[j][4]
        if S is not None and l <= e * (1 - S):
            px = min(o, e * (1 - S)); return j, px * (1 - SLIP), "stop"
        if peak is not None:
            lvl = peak * (1 - X)
            if l <= lvl:
                return j, min(o, lvl) * (1 - SLIP), "trail"
            peak = max(peak, h)
        elif h >= e * (1 + T1):
            peak = h
    j = min(n - 1, i + MAXH); return j, rows[j][4], ("open" if j == n - 1 and j < i + MAXH else "time")


def run(data, K, T1, X, S, signal=None):
    trades = []
    for m, rows in data.items():
        n = len(rows); cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3 * 365)).strftime("%Y-%m-%d"); free = 0
        for i in range(400, n - 1):
            if rows[i][0] < cut or i < free: continue
            if signal is None:
                if sum(cd.crit(rows, i)) < K: continue
            elif not signal(rows, i): continue
            j, px, why = trade(rows, i, T1, X, S); e = rows[i][4]
            ret = px / e - 1 - 2 * FEE; trades.append({"m": m, "date": rows[i][0], "exit": rows[j][0], "ret": ret, "why": why, "days": j - i}); free = j + 1
    return trades


def stats(tr):
    if not tr: return None
    won = sorted([t["ret"] * SZ for t in tr], reverse=True); tot = sum(won)
    return {"n": len(tr), "net_won": round(tot), "mean_pct": round(100 * sum(t["ret"] for t in tr) / len(tr), 2), "win_pct": round(100 * sum(t["ret"] > 0 for t in tr) / len(tr), 1),
            "minus_top1": round(tot - won[0]), "minus_top2": round(tot - won[0] - (won[1] if len(won) > 1 else 0)), "avg_days": round(sum(t["days"] for t in tr) / len(tr), 1),
            "stops": sum(t["why"] == "stop" for t in tr), "open": sum(t["why"] == "open" for t in tr), "worst_pct": round(100 * min(t["ret"] for t in tr), 1)}


def boot(tr, B=2000):
    days = {}
    for t in tr: days.setdefault(t["date"], []).append(t["ret"] * SZ)
    ks = list(days); random.seed(1); out = []
    for _ in range(B): out.append(sum(sum(days[random.choice(ks)]) for _ in ks))
    out.sort(); return round(out[int(.025 * B)]), round(out[int(.975 * B)])


def main():
    markets = open(sys.argv[1]).read().split(); cache = sys.argv[3] if len(sys.argv) > 3 else None
    data = {m: r for m, r in load(markets, cache).items() if len(r) >= 800}; res = {"markets": list(data), "grid": [], "by_year": {}}
    for K in (3, 4):
        for S in (None, 0.15):
            for T1 in (0.03, 0.05, 0.08, 0.12):
                for X in (0.03, 0.05, 0.08, 0.12):
                    tr = run(data, K, T1, X, S); st = stats(tr)
                    if st: res["grid"].append({"K": K, "stop": S, "T1": T1, "X": X, **st})
    base = {}
    for S in (None, 0.15):
        for T1, X in ((0.05, 0.05), (0.08, 0.08)):
            tr = run(data, 0, T1, X, S, signal=lambda r, i: True); base["stop%s_T%s_X%s" % (S, T1, X)] = stats(tr)
    res["baseline_every_day"] = base
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
    print("coins", len(data))
    for g in res["grid"]: print(json.dumps(g, ensure_ascii=False))
    for k, v in base.items(): print("BASE", k, json.dumps(v, ensure_ascii=False))


if __name__ == "__main__": main()
