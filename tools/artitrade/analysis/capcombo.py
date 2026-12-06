"""2026-12-06 (owner: 'alternate Candidate 3 (long ladder) and Candidate 1 (short) by BTC above / below its 50-day average - that is the answer I wanted'). Combined month-by-month profit in won.
Long sleeve = candidate 3: 25 liquid coins, K 5 tranches, spacing 8 %, take profit 8 % over the average cost, new anchors only while BTC > its 50-day average, everything sold at the next open when BTC closes below it (capgrid.py, Upbit hourly prices);
Short sleeve = candidate 1 (capshort2.py, Binance USDT-M perpetual prices + realised funding, <= 2 new trades a day, <= 4 open, 25 % of the seed per trade). Both sleeves are scaled to the SAME seed of 2,000,000 won, the long sleeve is marked to market at every month end
(change of its equity), the short sleeve is booked in the month of the entry as before. Also printed: how often both sleeves hold positions at the same time and the largest amount invested at once. Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, pickle, collections, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capgrid as G
SEED = 2000000


def long_sleeve(K=5, s=8, t=8):
    G.init()
    n = 18500
    tot = np.zeros(n); inv = np.zeros(n)
    for m, rows in G.COINS.items():
        cost_side = G.E.coin_cost(m, -1.0) / 200.0
        cash = 1.0; a = 1.0 / K; qty = [0.0] * K; bp = [0.0] * K; held = [False] * K; lv = [0.0] * K; anchor = None; cool = -1
        gate = G.GATE["BTC>50d"]; xf = G.XFLAT["BTC<50d"]
        for i in range(n):
            o, h, l, c = rows[i][1:5]
            bn = [False] * K
            if anchor is not None and xf[i] and any(held):
                for j in range(K):
                    if held[j]:
                        cash += qty[j] * o * (1 - cost_side); held[j] = False; qty[j] = 0.0
                anchor = None; cool = i + 24
            if anchor is None and i >= cool and i > 0 and gate[i]:
                anchor = o; lv = [anchor * (1 - s / 100.0) ** j for j in range(K)]; held = [False] * K; qty = [0.0] * K
                qty[0] = a * (1 - cost_side) / o; bp[0] = o; held[0] = True; cash -= a; bn[0] = True
            if anchor is not None:
                if any(held) and not any(bn):
                    ct = sum(qty[j] * bp[j] for j in range(K) if held[j]); avg = ct / sum(qty[j] for j in range(K) if held[j]); tgt = avg * (1 + t / 100.0)
                    if h >= tgt * (1 + G.THROUGH):
                        for j in range(K):
                            if held[j]:
                                cash += qty[j] * tgt * (1 - cost_side); held[j] = False; qty[j] = 0.0
                for j in range(1, K):
                    if not held[j] and not bn[j] and l <= lv[j] * (1 - G.THROUGH) and cash >= a - 1e-12:
                        px = min(lv[j], o); qty[j] = a * (1 - cost_side) / px; bp[j] = px; held[j] = True; cash -= a
                if not any(held):
                    anchor = None
            val = sum(qty[j] * c for j in range(K) if held[j])
            tot[i] += cash + val; inv[i] += val
    ts = np.array([r[0] for r in G.COINS["KRW-BTC"]])
    return ts, tot / len(G.COINS), inv / len(G.COINS)


def main():
    ts, eq, inv = long_sleeve()
    months = collections.OrderedDict()
    for i, t in enumerate(ts):
        d = dt.datetime.fromtimestamp(int(t), dt.timezone.utc)
        months[(d.year, d.month)] = i
    keys = list(months)
    long_m = {}
    for a, b in zip(keys, keys[1:]):
        long_m[b] = (eq[months[b]] - eq[months[a]]) * SEED
    res = pickle.load(open(os.path.join(G.W, "capshort2_trades.pkl"), "rb"))
    tr = sorted(res[(95, "none", "BTC<50d", "u6", 1, None)], key=lambda x: x["t0"])
    open_ = []; perday = collections.Counter(); taken = []
    for x in tr:
        if perday[x["t0"] // 86400] >= 2:
            continue
        open_ = [o for o in open_ if o > x["t0"]]
        if len(open_) >= 4:
            continue
        open_.append(x["t1"]); perday[x["t0"] // 86400] += 1; taken.append(x)
    short_m = collections.defaultdict(float); ntr = collections.Counter()
    for x in taken:
        d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc)
        short_m[(d.year, d.month)] += 0.25 * SEED * x["r"] / 100; ntr[(d.year, d.month)] += 1
    f = lambda v: "{:+,.0f}원".format(v)
    print("| 월 | 후보3(롱 사다리) | 후보1(숏) 거래 | 후보1(숏) | 합친 수익금 |")
    print("|---|---|---|---|---|")
    totL = totS = 0
    for y in (2025, 2026):
        yl = ys = 0
        for m in range(1, 13):
            if (y, m) < (2025, 1) or (y, m) > (2026, 11):
                continue
            l = long_m.get((y, m), 0.0); s = short_m.get((y, m), 0.0)
            print("| %d년 %d월 | %s | %d건 | %s | **%s** |" % (y, m, f(l), ntr[(y, m)], f(s), f(l + s)))
            yl += l; ys += s
        print("| **%d년 합계** | %s | | %s | **%s** |" % (y, f(yl), f(ys), f(yl + ys)))
        totL += yl; totS += ys
    print("| **전체** | %s | | %s | **%s** |" % (f(totL), f(totS), f(totL + totS)))
    # overlap
    t0 = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    both = 0; peak = 0.0; hrs = 0
    sh_int = [(x["t0"], x["t1"]) for x in taken]
    for i, t in enumerate(ts):
        if t < t0:
            continue
        hrs += 1
        sh = sum(0.25 for a, b in sh_int if a <= t < b)
        lg = inv[i]
        if sh > 0 and lg > 1e-6:
            both += 1
        peak = max(peak, sh + lg)
    print("양쪽이 동시에 포지션을 가진 시간: %d시간 (전체 %d시간의 %.1f%%), 한 시점에 가장 많이 투입된 금액: 시드의 %.0f%% = %s" % (both, hrs, 100.0 * both / hrs, 100 * peak, "{:,.0f}원".format(peak * SEED)))


if __name__ == "__main__":
    main()
