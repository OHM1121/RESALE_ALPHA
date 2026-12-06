import sys, statistics
sys.path.insert(0, "/home/user/RESALE_ALPHA/tools/artitrade/analysis")
import capoverlay as O, capc6guard as G
ad, W, Pp, reg = O.ctx()
pair = sorted([x for x in O.C.raw("U") if x["t0"] >= O.START], key=lambda x: x["t0"])
f = lambda v: format(round(v), "+,")
base = G.account(pair, G.signals(W))["total"]
for hold in (1, 2, 3, 4, 5, 6, 7, 8, 10):
    s = G.signals(W, hold=hold); a = G.account(pair, s); k = len(s); tt = sorted(x["t0"] for x in s)
    th = [statistics.mean([x["r"] for x in s if lo <= x["t0"] < hi]) for lo, hi in ((0, tt[k//3]), (tt[k//3], tt[2*k//3]), (tt[2*k//3], 10**12))]
    byd = {}
    for x in s: byd.setdefault(x["t0"] // 86400, []).append(x["r"])
    dm = [statistics.mean(v) for v in byd.values()]
    print("보유 %2d일: 단독 %d건 평균 %+.2f%% 3등분 %s 일평균 %+.2f%% | 계좌 최종 %s원 (기준 %s) 손실월 %d 최대하락 %.1f%% 2026-12 %s %s" % (hold, k, statistics.mean(x["r"] for x in s), " / ".join("%+.2f" % v for v in th), statistics.mean(dm), format(round(a["total"]), ","), f(a["total"] - base), a["neg"], 100 * a["mdd"], f(a["dec"]), {y: round(v) for y, v in sorted(a["yr"].items())}))
