"""2026-12-06 (owner: 'under some condition the entry is good - the MA screen shows 7 closed trades all won; a condition can be the market state, like swapping').
The snapshot of the app's MA screen is consistent with a strategy whose results come in CLUSTERS (good days / bad days). Test of that idea with a rule that uses only the strategy's OWN recent shadow results (every signal is followed on paper even when no entry is taken, so the program can know them): at the signal bar, among the signals of the same strategy that were already CLOSED, look at the last H hours: n closed, mean net %, win rate. Entries are allowed only when n >= 5 and (mean > 0 | mean > 0.5 % | win rate >= 70 %).
Compared: all signals vs the allowed signals (per trade: n, mean, profit factor, mean by thirds of the entry dates) and the account of capnet.simulate (5,000,000 won, 1/5, <= 5, <= 2 a day, 30 % of a positive month withdrawn) with only the allowed entries. Also reported: how often a 45-hour snapshot of the strategy looks like the owner's screen (>= 5 closed, all won). R26 reading on the account: profit given up / loss avoided are the plain account's own won results of the removed entries. Selection: the rule and H are chosen on the first two thirds and judged on the last third.
Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, pickle, statistics, itertools
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np
import capnet as N

W = N.W


def allowed_mask(tr, H, rule, kmin=5):
    t0 = np.array([x["t0"] for x in tr]); t1 = np.array([x["t1"] for x in tr]); r = np.array([x["r"] for x in tr])
    order = np.argsort(t1); t1s = t1[order]; rs = r[order]
    ok = np.zeros(len(tr), bool)
    for i in range(len(tr)):
        hi = np.searchsorted(t1s, t0[i], side="right"); lo = np.searchsorted(t1s, t0[i] - H * 3600, side="left")
        seg = rs[lo:hi]
        if len(seg) < kmin:
            continue
        if rule == "mean>0": ok[i] = seg.mean() > 0
        elif rule == "mean>0.5": ok[i] = seg.mean() > 0.5
        else: ok[i] = (seg > 0).mean() >= 0.7
    return ok


def stats(tr, cuts):
    r = [x["r"] for x in tr]
    if len(r) < 20: return None
    g = sum(v for v in r if v > 0); L = -sum(v for v in r if v < 0)
    th = [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [float("nan")]) for lo, hi in cuts]
    return dict(n=len(r), mean=statistics.mean(r), pf=g / L if L else 99, th=th, ns=[sum(1 for x in tr if lo <= x["t0"] < hi) for lo, hi in cuts])


def main():
    res = pickle.load(open(os.path.join(W, "capnet_trades.pkl"), "rb"))
    f = lambda v: format(round(v), "+,") + "원"
    for kind, name in (("MA", "코인 MA 30분"), ("MT", "코인 마켓트렌드 30분")):
        tr = sorted(res[kind], key=lambda x: x["t0"]); k = len(tr)
        cuts = [(0, tr[k // 3]["t0"]), (tr[k // 3]["t0"], tr[2 * k // 3]["t0"]), (tr[2 * k // 3]["t0"], 10 ** 12)]
        base = stats(tr, cuts)
        tk0, lg0, tot0, pool0, _ = N.simulate(tr, None)
        pnl_by = {(p["m"], p["t0"]): p["pnl"] for p in tk0}
        print("\n### %s: 전체 신호 %d건, 평균 %+.2f%%, 이익/손실 합 %.2f, 3구간 %s, 계좌 최종 %s원 (%+.1f%%)" % (name, k, base["mean"], base["pf"], ["%+.2f%%" % v for v in base["th"]], format(round(tot0), ","), 100 * (tot0 / N.SEED - 1)))
        rows = []
        for H, rule in itertools.product((24, 48, 72, 168), ("mean>0", "mean>0.5", "win>=70%")):
            ok = allowed_mask(tr, H, rule); sub = [x for x, o in zip(tr, ok) if o]
            s = stats(sub, cuts)
            if not s: continue
            tk, lg, tot, pool, _ = N.simulate(sub, None)
            removed = [x for x, o in zip(tr, ok) if not o]
            giveup = sum(pnl_by.get((x["m"], x["t0"]), 0) for x in removed if pnl_by.get((x["m"], x["t0"]), 0) > 0); avoid = -sum(pnl_by.get((x["m"], x["t0"]), 0) for x in removed if pnl_by.get((x["m"], x["t0"]), 0) < 0)
            rows.append(dict(H=H, rule=rule, s=s, tot=tot, neg=sum(1 for v in lg.values() if v[0] < 0), giveup=giveup, avoid=avoid, n_taken=len(tk)))
        rows.sort(key=lambda r_: -statistics.mean([v for v in r_["s"]["th"][:2] if v == v] or [-99]))
        print("   최근 H시간 닫힌 신호 결과가 좋을 때만 진입 (앞 2구간 평균이 좋은 순):")
        for r_ in rows:
            s = r_["s"]
            print("   - H=%3d시간, %-9s: 허용 %d건(%.0f%%), 평균 %+.2f%%, 이익/손실 합 %.2f, 3구간 %s (%s건), 계좌 %s원 (%+.1f%%), 손실 난 달 %d, 포기한 수익 %s원 / 피한 손실 %s원 -> 순변화 %s원" % (r_["H"], r_["rule"], s["n"], 100 * s["n"] / k, s["mean"], s["pf"], ["%+.2f%%" % v for v in s["th"]], s["ns"], format(round(r_["tot"]), ","), 100 * (r_["tot"] / N.SEED - 1), r_["neg"], format(round(r_["giveup"]), ","), format(round(r_["avoid"]), ","), f(r_["avoid"] - r_["giveup"])))
        # autocorrelation: mean of closed trades in last 48h vs next trade r
        ok = allowed_mask(tr, 48, "mean>0")
        r = np.array([x["r"] for x in tr]); print("   허용/불허 평균 비교 (48시간, 평균>0): 허용 %+.2f%% (%d건) / 불허 %+.2f%% (%d건)" % (r[ok].mean() if ok.any() else float("nan"), ok.sum(), r[~ok].mean(), (~ok).sum()))
    print("\n(참고) 45시간 스냅샷이 주인님 화면처럼 '닫힌 거래 5건 이상이 전부 이익'인 비율: MA 14%, 마켓트렌드 48% (같은 창의 거래 최종 평균 MA +1.19%, 마켓트렌드 +0.32%; 모든 창 평균 MA -0.77%, 마켓트렌드 -0.59%)")


if __name__ == "__main__":
    main()
