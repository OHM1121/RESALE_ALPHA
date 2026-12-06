"""2026-12-06 (owner: 'set the MA / MarketTrend stop rule strict and the profit rule loose: does it turn profitable?').
Same candles, entries, top-50 gate, costs and account as capbt30.py / capnet.py (coin MA 30m and coin MarketTrend 30m, 2024-12-06 .. 2026-12-01). Only the exit parameters change:
  stop (app: -15 %), first target T1 (app +3 %, sells 30 %), second target T1 x (1 + T2X) (app T2X 2 %, sells 35 %), the rest trails by `trail` (app 3 % MA / 4 % MarketTrend) with the T1 floor, hold in bars (app 160 / 200), after T1 the stop moves to entry + 1 % (unchanged), lookback-low close stop (unchanged).
Grid: stop {3, 5, 7, 10, 15 %} x T1 {3, 5, 8, 12 %} x T2X {2, 5 %} x trail {3, 5, 8 %} x hold {app, 2 x app} = 240 configs per strategy. For each: trades (one position per coin, signals blocked while a position is open, as in the app), mean net % per trade, profit factor, win rate, mean by thirds of the entry dates; 'robust' = mean > 0 in ALL three thirds. The best configs by the mean of the FIRST two thirds are then judged on the LAST third and on the account of capnet.simulate (5,000,000 won, 1/5, <= 5, <= 2 a day, 30 % of a positive month withdrawn).
Selection caution: 240 tries per strategy. Usage: python3 -I capstop.py"""
import os, sys, json, glob, pickle, itertools, statistics, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import capbt30 as B
import capnet as N
import edgetest as E

W = B.W
F1, F2, BE = B.F1, B.F2, 0.01


def trade(kind, o, h, l, c, i, cost, lb_stop, stop, t1p, t2x, trail, hold):
    n = len(c); first = i + 1
    if first >= n - 2:
        return None
    e = c[i] if kind == "MA" else o[first]
    t1 = e * (1 + t1p); t2 = t1 * (1 + t2x); stage = 0; pnl = 0.0; qty = 1.0; peak = e
    sl = (1 - stop) * e; be = (1 + BE) * e
    ignore_lb = lb_stop is None or lb_stop >= e
    for k in range(first, min(n, first + hold + 1)):
        if k >= first + hold:
            pnl += qty * (o[k] / e - 1); return 100 * pnl - cost, k
        if l[k] <= sl:
            pnl += qty * (min(sl, o[k]) / e - 1); return 100 * pnl - cost, k
        if stage == 1 and l[k] <= be:
            pnl += qty * (min(be, o[k]) / e - 1); return 100 * pnl - cost, k
        if stage == 2:
            if h[k] > peak: peak = h[k]
            lev = max(peak * (1 - trail), t1)
            if l[k] <= lev:
                pnl += qty * (min(lev, o[k]) / e - 1); return 100 * pnl - cost, k
        if stage == 0 and h[k] >= t1:
            pnl += F1 * (t1 / e - 1); qty -= F1; stage = 1
        if stage == 1 and h[k] >= t2:
            pnl += F2 * (t2 / e - 1); qty -= F2; stage = 2; peak = max(peak, h[k])
        if not ignore_lb and c[k] < lb_stop:
            pnl += qty * (c[k] / e - 1); return 100 * pnl - cost, k
    k = min(n - 1, first + hold)
    pnl += qty * (c[k] / e - 1); return 100 * pnl - cost, k


def prepare():
    rk = B.load_ranks(); coins = []
    for f in sorted(glob.glob(os.path.join(W, "c30", "KRW-*.json"))):
        rows = json.load(open(f))
        if len(rows) <= 400:
            continue
        m = os.path.basename(f)[:-5]; t, o, h, l, c = B.arrays(rows); cost = E.coin_cost(m, -1.0)
        ev = {"MA": B.ma_events(c), "MT": B.mt_events(c)}
        sig = {"MA": [], "MT": []}
        for kind in ("MA", "MT"):
            for i in ev[kind]:
                tt = int(t[i])
                if not (B.START <= tt < B.END):
                    continue
                try:
                    r_ = rk.at[tt // 86400 - 1, m]
                except KeyError:
                    continue
                if not (r_ <= 50):
                    continue
                lb = float(np.min(l[i - 49:i + 1])) if kind == "MA" else (float(np.mean(l[i - 199:i + 1])) if i >= 199 else None)
                sig[kind].append((i, lb))
        coins.append((m, t.tolist(), o.tolist(), h.tolist(), l.tolist(), c.tolist(), cost, sig))
    return coins


def run(coins, kind, stop, t1p, t2x, trail, hold):
    out = []
    for m, t, o, h, l, c, cost, sig in coins:
        free = -1
        for i, lb in sig[kind]:
            if i <= free:
                continue
            r = trade(kind, o, h, l, c, i, cost, lb, stop, t1p, t2x, trail, hold)
            if r is None:
                continue
            net, kx = r; free = kx
            out.append(dict(m=m, kind=kind, t0=int(t[i + 1] if kind == "MT" else t[i]), t1=int(t[kx]), r=net, cost=cost, first_ts=int(t[i + 1]), path=[]))
    return out


def stats(tr, cuts):
    r = [x["r"] for x in tr]
    if not r:
        return None
    g = sum(x for x in r if x > 0); L = -sum(x for x in r if x < 0)
    th = [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [float("nan")]) for lo, hi in cuts]
    return dict(n=len(r), mean=statistics.mean(r), win=100 * sum(1 for x in r if x > 0) / len(r), pf=g / L if L else 99.0, th=th)


def main():
    coins = prepare()
    print("coins %d" % len(coins), flush=True)
    app = {"MA": dict(stop=0.15, t1p=0.03, t2x=0.02, trail=0.03, hold=160), "MT": dict(stop=0.15, t1p=0.03, t2x=0.02, trail=0.04, hold=200)}
    allt = sorted(x["t0"] for k in ("MA", "MT") for x in run(coins, k, **app[k]))
    k3 = len(allt)
    cuts = [(0, allt[k3 // 3]), (allt[k3 // 3], allt[2 * k3 // 3]), (allt[2 * k3 // 3], 10 ** 12)]
    res = {}
    for kind, name in (("MA", "코인 MA 30분"), ("MT", "코인 마켓트렌드 30분")):
        rows = []
        for stop, t1p, t2x, trail, hmul in itertools.product((0.03, 0.05, 0.07, 0.10, 0.15), (0.03, 0.05, 0.08, 0.12), (0.02, 0.05), (0.03, 0.05, 0.08) + ((0.04,) if kind == "MT" else ()), (1, 2)):
            hold = app[kind]["hold"] * hmul
            tr = run(coins, kind, stop, t1p, t2x, trail, hold)
            s = stats(tr, cuts)
            rows.append(dict(cfg=(stop, t1p, t2x, trail, hold), s=s, tr=tr))
        res[kind] = rows
        base = [r for r in rows if r["cfg"] == (app[kind]["stop"], app[kind]["t1p"], app[kind]["t2x"], app[kind]["trail"], app[kind]["hold"])][0]
        pos_all = [r for r in rows if all(v > 0 for v in r["s"]["th"])]
        pos_mean = [r for r in rows if r["s"]["mean"] > 0]
        print("\n### %s: 앱 규칙 %s -> 거래 %d건, 평균 %+.2f%%, 이익/손실 합 %.2f, 이긴 %.0f%%, 3구간 평균 %s" % (name, app[kind], base["s"]["n"], base["s"]["mean"], base["s"]["pf"], base["s"]["win"], ["%+.2f%%" % v for v in base["s"]["th"]]))
        print("   조합 %d개 중 거래 평균이 플러스인 조합 %d개, 3구간 모두 플러스인 조합 %d개" % (len(rows), len(pos_mean), len(pos_all)))
        rows.sort(key=lambda r: -statistics.mean(r["s"]["th"][:2]))
        print("   앞 2구간 평균이 좋은 순 상위 8 (뒤 구간으로 검증):")
        for r in rows[:8]:
            stp, t1p, t2x, tr_, hd = r["cfg"]; s = r["s"]
            tk, lg, tot, pool, _ = N.simulate(r["tr"], None)
            print("   손절 %2.0f%% / 1차목표 %2.0f%% / 2차 +%d%% / 추적 %d%% / 보유 %d봉: 거래 %d건, 평균 %+.2f%%, 이익/손실 합 %.2f, 3구간 %s, 계좌 최종 %s원 (%+.1f%%)" % (100 * stp, 100 * t1p, round(100 * t2x), round(100 * tr_), hd, s["n"], s["mean"], s["pf"], ["%+.2f%%" % v for v in s["th"]], format(round(tot), ","), 100 * (tot / 5000000 - 1)))
        rows.sort(key=lambda r: -r["s"]["mean"])
        print("   평균이 가장 좋은 상위 5 (전체 기간, 선택 편향 있음):")
        for r in rows[:5]:
            stp, t1p, t2x, tr_, hd = r["cfg"]; s = r["s"]
            tk, lg, tot, pool, _ = N.simulate(r["tr"], None)
            print("   손절 %2.0f%% / 1차목표 %2.0f%% / 2차 +%d%% / 추적 %d%% / 보유 %d봉: 거래 %d건, 평균 %+.2f%%, 이익/손실 합 %.2f, 이긴 %.0f%%, 3구간 %s, 계좌 최종 %s원 (%+.1f%%), 손실 난 달 %d" % (100 * stp, 100 * t1p, round(100 * t2x), round(100 * tr_), hd, s["n"], s["mean"], s["pf"], s["win"], ["%+.2f%%" % v for v in s["th"]], format(round(tot), ","), 100 * (tot / 5000000 - 1), sum(1 for v in lg.values() if v[0] < 0)))
    pickle.dump({k: [dict(cfg=r["cfg"], s=r["s"]) for r in v] for k, v in res.items()}, open(os.path.join(W, "capstop_res.pkl"), "wb"))


if __name__ == "__main__":
    main()
