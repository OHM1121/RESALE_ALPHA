"""2026-12-06 (owner: 'I want few trades but certain profit like Candidate 1; Candidate 3 trades too much'). Long-side search with FEW trades.
Daily signal (UTC day = 09:00 KST) on the 61 Upbit KRW coins (~2 years): RSI(2) below a threshold [+ coin above its MA] + BTC regime + >= B coins down >= 5 % that day (market sell-off) + resting buy limit L % below the signal close (filled only if the next day's low trades through it by 0.4 %) + exit when the close is above MA5 / MA10 (or day 10). Capital-limited book: <= 2 new entries a day, <= 4 open, 25 % of the seed (2,000,000 won -> 500,000 won) each, no compounding.
Robust = >= 50 signals, all three chronological thirds positive. Prints the best by capital-limited profit with few entries, then a month table in won. Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, statistics, collections, itertools, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import capmasters as M
import capnew2 as N

SEED = 2000000


def main():
    ad = M.daily_all()
    btc = ad["KRW-BTC"][0].set_index("d"); bc = btc["c"]
    ma50 = bc.rolling(50).mean(); ma200 = bc.rolling(200).mean()
    reg = {"none": lambda d: True, "BTC>50d": lambda d: bool(bc.get(d, np.nan) > ma50.get(d, np.nan)), "BTC>200d": lambda d: bool(bc.get(d, np.nan) > ma200.get(d, np.nan)), "BTC50>200": lambda d: bool(ma50.get(d, np.nan) > ma200.get(d, np.nan))}
    cnt = collections.Counter()
    for m, (D, cost) in ad.items():
        r = D["c"].pct_change().values
        for d, x in zip(D["d"].values, r):
            if x <= -0.05:
                cnt[int(d)] += 1
    prepped = {m: (M.prep(D), cost) for m, (D, cost) in ad.items()}
    days = sorted(prepped["KRW-BTC"][0]["d"].values)
    print("data days:", dt.datetime.fromtimestamp(int(days[0]) * 86400, dt.timezone.utc).date(), "..", dt.datetime.fromtimestamp(int(days[-1]) * 86400, dt.timezone.utc).date())
    okc = {}
    for rn, f in reg.items():
        for B in (0, 3, 6, 10):
            okc[(rn, B)] = {m: np.array([f(int(d)) and cnt.get(int(d), 0) >= B for d in D["d"].values]) for m, (D, c) in prepped.items()}
    rows = []
    for thr, trend, rn, B, lim, ex in itertools.product((5, 10, 15, 20), ("none", 50, 150), reg, (0, 3, 6, 10), (1, 2, 3, 4), ("ma5", "ma10")):
        if rn == "none" and B == 0:
            continue
        tr = []
        for m, (D, cost) in prepped.items():
            c = D["c"]; ent = (D["rsi2"] < thr)
            if trend != "none":
                ent = ent & (c > D["ma%d" % trend])
            ent = ent.fillna(False).values
            if not ent.any():
                continue
            exf = (c > D["ma5"]).fillna(False).values if ex == "ma5" else (c > c.rolling(10).mean()).fillna(False).values
            for t in N.engine3(D, cost, ent, exf, okc[(rn, B)][m], lim, 0.4):
                t["m"] = m; tr.append(t)
        if len(tr) < 50:
            continue
        allt = sorted(x["t0"] for x in tr); k = len(allt)
        th = [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [-99]) for lo, hi in ((0, allt[k // 3]), (allt[k // 3], allt[2 * k // 3]), (allt[2 * k // 3], 10 ** 12))]
        if min(th) <= 0:
            continue
        tk = N.book(tr); pnl = sum(x["pnl"] for x in tk)
        rows.append((pnl, len(tk), (thr, trend, rn, B, lim, ex), len(tr), 100 * sum(1 for x in tr if x["r"] > 0) / len(tr), statistics.mean(x["r"] for x in tr), th, tk))
    rows.sort(key=lambda r: -r[0])
    print("robust configs:", len(rows))
    print("| RSI(2)< | 코인 추세 | BTC 조건 | 급락코인수≥ | 지정가 아래 | 청산 | 신호 | 승률 | 평균 | 진입 | 2년 손익(원) |")
    for r in rows[:15]:
        c = r[2]
        print("| %s | %s | %s | %s | %s %% | %s | %d | %.0f %% | %+.2f %% | %d건 | %s원 |" % (c[0], c[1], c[2], c[3], c[4], c[5], r[3], r[4], r[5], r[1], format(round(r[0] / 200 * SEED), "+,")))
    # best with fewer entries first
    PICK = [(20, "none", "BTC>200d", 6, 2, "ma5"), (20, "50", "BTC>50d", 6, 3, "ma5"), (20, 50, "BTC>50d", 6, 3, "ma5")]
    sel = [("best profit", rows[0])] + [("pick %s" % (r[2],), r) for r in rows if r[2] in PICK]
    for label, pick in sel:
        c = pick[2]; tk = pick[7]
        print("\n%s: %s" % (label, c))
        by = collections.OrderedDict()
        for x in tk:
            d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc); by.setdefault((d.year, d.month), []).append(x)
        xs = collections.Counter()
        for x in tk:
            d = dt.datetime.fromtimestamp(x["t1"], dt.timezone.utc); xs[(d.year, d.month)] += 1
        print("| 월 | 진입 체결 | 청산 체결 | 수익 거래 | 손실 거래 | 손익 |")
        tot = 0
        for y in (2025, 2026):
            yp = 0
            for mo in range(1, 13):
                if (y, mo) < (2025, 1) or (y, mo) > (2026, 11):
                    continue
                v = by.get((y, mo), []); p = sum(x["pnl"] for x in v) / 200 * SEED; yp += p
                print("| %d년 %d월 | %d건 | %d건 | %d건 | %d건 | %s원 |" % (y, mo, len(v), xs[(y, mo)], sum(1 for x in v if x["r"] > 0), sum(1 for x in v if x["r"] <= 0), format(round(p), "+,")))
            print("| **%d년** | | | | | **%s원** |" % (y, format(round(yp), "+,"))); tot += yp
        print("| **전체** | %d건 | | | | **%s원** |" % (len(tk), format(round(tot), "+,")))


if __name__ == "__main__":
    main()
