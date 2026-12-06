import sys
sys.path.insert(0, "/home/user/RESALE_ALPHA/tools/artitrade/analysis")
import capoverlay as O, capc6guard as G
ad, W, Pp, reg = O.ctx()
pair = sorted([x for x in O.C.raw("U") if x["t0"] >= O.START], key=lambda x: x["t0"])
f = lambda v: format(round(v), "+,")
base = G.account(pair, G.signals(W))["total"]
sw = G.account(pair, [])["total"]
print("스와핑만(규칙C) %s원" % format(round(sw), ","))
for hold, stop in ((3, None), (3, 10), (3, 15), (3, 20), (4, None), (4, 15)):
    s = G.signals(W, hold=hold, stop=stop); a = G.account(pair, s)
    print("보유 %d일 손절 %s: 최종 %s원 (스와핑 대비 %s, 후보6 10일 대비 %s) 손실월 %d 최대하락 %.1f%% 후보6 %d건 2026-12 %s 연도 %s" % (hold, stop, format(round(a["total"]), ","), f(a["total"] - sw), f(a["total"] - base), a["neg"], 100 * a["mdd"], a["n"], f(a["dec"]), {y: round(v) for y, v in sorted(a["yr"].items())}))
