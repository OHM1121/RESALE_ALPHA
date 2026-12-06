"""2026-12-06 (owner: 'monthly trade counts of candidate 1 and candidate 3, 2025 and 2026'). Same rules as capcombo.py (candidate 3 long ladder: 25 coins, 5 tranches, 8 % spacing, +8 % take, BTC 50-day gate and forced exit; candidate 1 short: <= 2 new trades a day, <= 4 open), only counting.
Candidate 3 counts per month: cycles started (first tranche), buy fills (all tranches), sell events (take-profit of a whole cycle = one sell event, forced exit when BTC closes below its 50-day average = one sell event per coin). Candidate 1: one trade = one short opened (entry + exit). Env ARTITRADE_ANALYSIS_WORK = 2-year dir."""
import os, sys, pickle, collections, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capgrid as G


def long_counts(K=5, s=8, t=8):
    G.init()
    n = 18500
    ts = [r[0] for r in G.COINS["KRW-BTC"]]
    mon = [(lambda d: (d.year, d.month))(dt.datetime.fromtimestamp(int(x), dt.timezone.utc)) for x in ts]
    C = collections.defaultdict(collections.Counter)
    for m, rows in G.COINS.items():
        cost_side = G.E.coin_cost(m, -1.0) / 200.0
        cash = 1.0; a = 1.0 / K; qty = [0.0] * K; bp = [0.0] * K; held = [False] * K; lv = [0.0] * K; anchor = None; cool = -1
        gate = G.GATE["BTC>50d"]; xf = G.XFLAT["BTC<50d"]
        for i in range(n):
            o, h, l, c = rows[i][1:5]
            k = mon[i]
            bn = [False] * K
            if anchor is not None and xf[i] and any(held):
                for j in range(K):
                    if held[j]:
                        cash += qty[j] * o * (1 - cost_side); held[j] = False; qty[j] = 0.0
                C[k]["forced"] += 1
                anchor = None; cool = i + 24
            if anchor is None and i >= cool and i > 0 and gate[i]:
                anchor = o; lv = [anchor * (1 - s / 100.0) ** j for j in range(K)]; held = [False] * K; qty = [0.0] * K
                qty[0] = a * (1 - cost_side) / o; bp[0] = o; held[0] = True; cash -= a; bn[0] = True
                C[k]["start"] += 1; C[k]["buy"] += 1
            if anchor is not None:
                if any(held) and not any(bn):
                    ct = sum(qty[j] * bp[j] for j in range(K) if held[j]); avg = ct / sum(qty[j] for j in range(K) if held[j]); tgt = avg * (1 + t / 100.0)
                    if h >= tgt * (1 + G.THROUGH):
                        for j in range(K):
                            if held[j]:
                                cash += qty[j] * tgt * (1 - cost_side); held[j] = False; qty[j] = 0.0
                        C[k]["take"] += 1
                for j in range(1, K):
                    if not held[j] and not bn[j] and l <= lv[j] * (1 - G.THROUGH) and cash >= a - 1e-12:
                        px = min(lv[j], o); qty[j] = a * (1 - cost_side) / px; bp[j] = px; held[j] = True; cash -= a
                        C[k]["buy"] += 1
                if not any(held):
                    anchor = None
    return C


def main():
    C = long_counts()
    res = pickle.load(open(os.path.join(G.W, "capshort2_trades.pkl"), "rb"))
    tr = sorted(res[(95, "none", "BTC<50d", "u6", 1, None)], key=lambda x: x["t0"])
    open_ = []; perday = collections.Counter(); S = collections.Counter(); taken = []
    for x in tr:
        if perday[x["t0"] // 86400] >= 2:
            continue
        open_ = [o for o in open_ if o > x["t0"]]
        if len(open_) >= 4:
            continue
        open_.append(x["t1"]); perday[x["t0"] // 86400] += 1; taken.append(x)
        d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc); S[(d.year, d.month)] += 1
    X = collections.Counter()
    for x in taken:
        d = dt.datetime.fromtimestamp(x["t1"], dt.timezone.utc); X[(d.year, d.month)] += 1
    print("| 월 | 후보1 진입 체결 | 후보1 청산 체결 | 후보3 진입 체결 | 후보3 청산 체결(목표가) | 후보3 청산 체결(50일선 이탈) |")
    print("|---|---|---|---|---|---|")
    tot = collections.Counter()
    for y in (2025, 2026):
        yt = collections.Counter()
        for mth in range(1, 13):
            if (y, mth) > (2026, 11):
                continue
            k = (y, mth); c = C[k]
            row = (S[k], X[k], c["buy"], c["take"], c["forced"])
            print("| %d년 %d월 | %d건 | %d건 | %d건 | %d건 | %d건 |" % ((y, mth) + row))
            for nm, v in zip(("s", "x", "b", "t", "f"), row):
                yt[nm] += v; tot[nm] += v
        print("| **%d년 합계** | %d건 | %d건 | %d건 | %d건 | %d건 |" % (y, yt["s"], yt["x"], yt["b"], yt["t"], yt["f"]))
    print("| **전체** | %d건 | %d건 | %d건 | %d건 | %d건 |" % (tot["s"], tot["x"], tot["b"], tot["t"], tot["f"]))


if __name__ == "__main__":
    main()
