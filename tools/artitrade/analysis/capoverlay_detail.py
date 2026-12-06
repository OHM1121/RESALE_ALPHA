"""2026-12-06 R27 follow-up of capoverlay.py: the long-in-bear-panic sleeve (LB: BTC BELOW its 50-day line, RSI(2) < thr, >= B coins down >= 5 %, buy limit lim % below the signal close, exit close > MA5 / MA10 or day 10)
added to 스와핑 in the same account. Stand-alone numbers, monthly table, cost / fill stress, concentration."""
import os, sys, collections, statistics, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import capoverlay as O
import capproof as P

f = lambda v: format(round(v), "+,") + "원"


def lb(W, thr, B, lim, ex, through=0.4, extra_cost=0.0, trend="none", hold=10):
    tr = []
    for m, p in W.coins.items():
        ent = (p["rsi"] < thr) & ~np.isnan(p["rsi"]) & p["dn"] & (p["cnt"] >= B)
        if trend != "none":
            ent = ent & (p["c"] > p["ma%d" % trend]) & ~np.isnan(p["ma%d" % trend])
        cand = np.flatnonzero(ent)
        if len(cand):
            for t in P.engine(p["dd"], p["o"], p["h"], p["l"], p["c"], p["cost"], cand, p["ex"][ex], lim, through=through, hold=hold):
                tr.append(dict(t, m=m, side="LB", r=t["r"] - extra_cost))
    return tr


def stats(tr, title):
    tr = [x for x in tr if x["t0"] >= O.START]
    if not tr:
        print(title, "no trades"); return
    r = [x["r"] for x in tr]; k = len(tr); tt = sorted(x["t0"] for x in tr)
    th = [statistics.mean([x["r"] for x in tr if lo <= x["t0"] < hi] or [float("nan")]) for lo, hi in ((0, tt[k // 3]), (tt[k // 3], tt[2 * k // 3]), (tt[2 * k // 3], 10 ** 12))]
    yrs = collections.defaultdict(list)
    for x in tr: yrs[dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc).year].append(x["r"])
    days = len({x["t0"] // 86400 for x in tr})
    print("%s: 거래 %d건 / 신호일 %d일, 승률 %.0f%%, 평균 %+.2f%%, 중앙값 %+.2f%%, 최악 %+.1f%%, 최고 %+.1f%%, 3등분 평균 %s, 연도별 %s" % (title, k, days, 100 * sum(1 for v in r if v > 0) / k, statistics.mean(r), statistics.median(r), min(r), max(r),
          " / ".join("%+.2f%%" % v for v in th), " ".join("%d년 %d건 %+.2f%%" % (y, len(v), statistics.mean(v)) for y, v in sorted(yrs.items()))))


def main():
    ad, W, Pp, reg = O.ctx()
    pair = sorted([x for x in O.C.raw("U") if x["t0"] >= O.START], key=lambda x: x["t0"])
    base = O.evaluate(pair, [])
    cfgs = {"LB-a RSI<10, 하락 6종목 이상, 8% 아래 지정가, MA5 청산": dict(thr=10, B=6, lim=8, ex="ma5"), "LB-b 같음, MA10 청산": dict(thr=10, B=6, lim=8, ex="ma10"), "LB-c RSI<5, MA5 청산": dict(thr=5, B=6, lim=8, ex="ma5")}
    for name, c in cfgs.items():
        print("\n===== %s =====" % name)
        e = lb(W, **c); stats(e, "단독(계좌 한도 전)")
        r = O.evaluate(pair, e)
        print("스와핑만: 최종 %s원 손실월 %d 최대하락 %.1f%% | +LB: 최종 %s원 (%s) 손실월 %d 최대하락 %.1f%%, LB 추가진입 %d건, 학습Δ %s 검증Δ %s" % (format(round(base["total"]), ","), base["neg"], 100 * base["mdd"], format(round(r["total"]), ","), f(r["total"] - base["total"]), r["neg"], 100 * r["mdd"], r["n_extra"], f(r["train"] - base["train"]), f(r["test"] - base["test"])))
        lbt = [o for o in r["taken"] if o.get("side") == "LB"]; pt = [o for o in r["taken"] if o.get("side") != "LB"]
        print("  계좌 안에서: LB %d건 합 %s, 스와핑 거래 %d건(단독 %d건 중) 합 %s → 슬롯 경쟁으로 밀려난 스와핑 거래 %d건" % (len(lbt), f(sum(o["pnl"] for o in lbt)), len(pt), len(pair), f(sum(o["pnl"] for o in pt)), len(pair) - len(pt)))
        for ec, th in ((0.5, 0.4), (1.0, 0.4), (0.0, 1.0), (1.0, 1.0)):
            e2 = lb(W, **c, through=th, extra_cost=ec); r2 = O.evaluate(pair, e2)
            print("  스트레스 추가비용 %.1f%% · 통과폭 %.1f%%: LB %d건, 최종 %s원 (스와핑 대비 %s), 손실월 %d, 최대하락 %.1f%%, 학습Δ %s 검증Δ %s" % (ec, th, len(e2), format(round(r2["total"]), ","), f(r2["total"] - base["total"]), r2["neg"], 100 * r2["mdd"], f(r2["train"] - base["train"]), f(r2["test"] - base["test"])))
        cc = collections.Counter(); 
        for o in lbt: cc[o["m"]] += o["pnl"]
        tot = sum(o["pnl"] for o in lbt); top = sorted(cc.items(), key=lambda kv: -kv[1])[:6]
        print("  코인별 기여 상위: " + ", ".join("%s %s" % (m, f(v)) for m, v in top) + " (LB 합 %s, 코인 %d개)" % (f(tot), len(cc)))
        srt = sorted(lbt, key=lambda o: -o["pnl"]); print("  상위 5건 합 %s (LB 합의 %.0f%%), 최악 3건: %s" % (f(sum(o["pnl"] for o in srt[:5])), 100 * sum(o["pnl"] for o in srt[:5]) / tot if tot else 0, ", ".join(f(o["pnl"]) for o in srt[-3:])))
        if name.startswith("LB-a"):
            print("\n| 월 | 스와핑만 월 순수익 | +LB 월 순수익 | 차이 | +LB 진입 | 스와핑 계좌 | +LB 계좌 |\n|---|---|---|---|---|---|---|")
            for k in base["log"]:
                a, b = base["log"][k], r["log"][k]
                print("| %d년 %d월 | %s | %s | %s | %d건 | %s원 | %s원 |" % (k[0], k[1], f(a[0]), f(b[0]), f(b[0] - a[0]), r["ent"][k] if "ent" in r else 0, format(round(a[1]), ","), format(round(b[1]), ",")))


if __name__ == "__main__":
    main()
