"""2026-12-06 (owner: 'the strategy must SWAP by BTC above / below its 50-day average'). Long sleeve = a few-trade daily long that trades only while BTC > its 50-day average (search as capfew.py, regime fixed to BTC > 50-day); short sleeve = candidate 1 (capshort2_trades.pkl, only while BTC perp < 50-day). One seed of 2,000,000 won, 500,000 won per entry, <= 2 new entries a day and <= 4 open PER sleeve, no compounding. Positions are not force-closed when the regime flips (each keeps its own exit).
Prints: best long sleeves in the BTC > 50-day regime (profit, entry fills, losing months), then the swapped month table for the chosen long config (env PICK index into the list, default 0). Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, pickle, statistics, collections, itertools, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capnew2 as N

SEED = 2000000


def month_pnl(tk):
    by = collections.defaultdict(float)
    for x in tk:
        d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc); by[(d.year, d.month)] += x["pnl"] / 200 * SEED
    return by


def main():
    ad = M.daily_all()
    bc = ad["KRW-BTC"][0].set_index("d")["c"]; ma50 = bc.rolling(50).mean()
    cnt = collections.Counter()
    for m, (D, cost) in ad.items():
        r = D["c"].pct_change().values
        for d, x in zip(D["d"].values, r):
            if x <= -0.05:
                cnt[int(d)] += 1
    prepped = {m: (M.prep(D), cost) for m, (D, cost) in ad.items()}
    up = lambda d: bool(bc.get(d, np.nan) > ma50.get(d, np.nan))
    okc = {B: {m: np.array([up(int(d)) and cnt.get(int(d), 0) >= B for d in D["d"].values]) for m, (D, c) in prepped.items()} for B in (0, 3, 6, 10)}
    rows = []
    for thr, trend, B, lim, ex in itertools.product((5, 10, 15, 20), ("none", 50, 150), (0, 3, 6, 10), (1, 2, 3, 4), ("ma5", "ma10")):
        tr = []
        for m, (D, cost) in prepped.items():
            c = D["c"]; ent = (D["rsi2"] < thr)
            if trend != "none":
                ent = ent & (c > D["ma%d" % trend])
            ent = ent.fillna(False).values
            if not ent.any():
                continue
            exf = (c > D["ma5"]).fillna(False).values if ex == "ma5" else (c > c.rolling(10).mean()).fillna(False).values
            for t in N.engine3(D, cost, ent, exf, okc[B][m], lim, 0.4):
                t["m"] = m; tr.append(t)
        if len(tr) < 50:
            continue
        allt = sorted(x["t0"] for x in tr); k = len(allt)
        th = [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [-99]) for lo, hi in ((0, allt[k // 3]), (allt[k // 3], allt[2 * k // 3]), (allt[2 * k // 3], 10 ** 12))]
        if min(th) <= 0:
            continue
        tk = N.book(tr); bm = month_pnl(tk)
        win = [(y, mo) for (y, mo) in bm if (2025, 1) <= (y, mo) <= (2026, 11)]
        lose = sum(1 for k_ in win if bm[k_] < 0)
        rows.append(dict(cfg=(thr, trend, B, lim, ex), n=len(tr), sig_win=100 * sum(1 for x in tr if x["r"] > 0) / len(tr), mean=statistics.mean(x["r"] for x in tr), entries=len(tk), pnl=sum(x["pnl"] for x in tk) / 200 * SEED, lose=lose, tk=tk, bm=bm))
    sel = [r for r in rows if r["entries"] <= 100]
    sel.sort(key=lambda r: -r["pnl"])
    print("robust long sleeves in the BTC > 50-day regime:", len(rows), " with <= 100 entries:", len(sel))
    print("| RSI(2)< | 코인 추세 | 급락코인수≥ | 지정가 아래 | 청산 | 신호 | 승률 | 평균 | 진입 체결 | 손실 난 달 | 2년 손익 |")
    for r in sel[:12]:
        c = r["cfg"]
        print("| %s | %s | %s | %s %% | %s | %d | %.0f %% | %+.2f %% | %d건 | %d개월 | %s원 |" % (c[0], c[1], c[2], c[3], c[4], r["n"], r["sig_win"], r["mean"], r["entries"], r["lose"], format(round(r["pnl"]), "+,")))
    pick = sel[int(os.environ.get("PICK", "0"))]
    print("chosen:", pick["cfg"])
    res = pickle.load(open(os.path.join(M.W, "capshort2_trades.pkl"), "rb"))
    tr = sorted(res[(95, "none", "BTC<50d", "u6", 1, None)], key=lambda x: x["t0"])
    open_ = []; perday = collections.Counter(); sh = []
    for x in tr:
        if perday[x["t0"] // 86400] >= 2:
            continue
        open_ = [o for o in open_ if o > x["t0"]]
        if len(open_) >= 4:
            continue
        open_.append(x["t1"]); perday[x["t0"] // 86400] += 1; sh.append(dict(x, pnl=50.0 * x["r"] / 100))
    shm = month_pnl(sh)
    lg = pick["tk"]; lgm = pick["bm"]
    le = collections.Counter(); lx = collections.Counter(); se = collections.Counter(); sx = collections.Counter()
    for x in lg:
        d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc); le[(d.year, d.month)] += 1
        d = dt.datetime.fromtimestamp(x["t1"], dt.timezone.utc); lx[(d.year, d.month)] += 1
    for x in sh:
        d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc); se[(d.year, d.month)] += 1
        d = dt.datetime.fromtimestamp(x["t1"], dt.timezone.utc); sx[(d.year, d.month)] += 1
    f = lambda v: format(round(v), "+,") + "원"
    print("| 월 | BTC 50일선 | 롱 진입 | 롱 청산 | 롱 손익 | 숏 진입 | 숏 청산 | 숏 손익 | 합친 손익 |")
    print("|---|---|---|---|---|---|---|---|---|")
    ts = [r for r in range(0)]
    tot = [0, 0]; tl = ts
    for y in (2025, 2026):
        yl = ys = 0
        for mo in range(1, 13):
            k = (y, mo)
            if k > (2026, 11):
                continue
            l = lgm.get(k, 0.0); s = shm.get(k, 0.0); yl += l; ys += s
            print("| %d년 %d월 | | %d건 | %d건 | %s | %d건 | %d건 | %s | **%s** |" % (y, mo, le[k], lx[k], f(l), se[k], sx[k], f(s), f(l + s)))
        print("| **%d년** | | | | %s | | | %s | **%s** |" % (y, f(yl), f(ys), f(yl + ys))); tot[0] += yl; tot[1] += ys
    print("| **전체** | | %d건 | | %s | %d건 | | %s | **%s** |" % (len(lg), f(tot[0]), len(sh), f(tot[1]), f(sum(tot))))
    # overlap: hours/days both sleeves hold
    ivl = [(x["t0"], x["t1"], 0.25) for x in lg] + [(x["t0"], x["t1"], 0.25) for x in sh]
    t0 = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp()); t1 = int(dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp())
    peak = 0.0; both = 0; days = 0
    for t in range(t0, t1, 86400):
        a = sum(w for s_, e_, w in [(x["t0"], x["t1"], 0.25) for x in lg] if s_ <= t < e_); b = sum(w for s_, e_, w in [(x["t0"], x["t1"], 0.25) for x in sh] if s_ <= t < e_)
        days += 1; peak = max(peak, a + b); both += (a > 0 and b > 0)
    print("양쪽이 동시에 포지션을 가진 날: %d일 (전체 %d일 중), 한 시점 최대 투입: 시드의 %.0f%% = %s원" % (both, days, 100 * peak, format(round(peak * SEED), ",")))


if __name__ == "__main__":
    main()
