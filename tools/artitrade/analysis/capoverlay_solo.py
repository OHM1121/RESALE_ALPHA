import sys
sys.path.insert(0, "/home/user/RESALE_ALPHA/tools/artitrade/analysis")
import capoverlay as O, capoverlay_detail as D
ad, W, Pp, reg = O.ctx()
e = [x for x in D.lb(W, thr=10, B=6, lim=8, ex="ma5") if x["t0"] >= O.START]
r = O.evaluate([], e)
print("단독 계좌(200만원, 후보6만): 최종 %s원 손실월 %d 최대하락 %.1f%% 진입 %d건 학습Δ %s 검증Δ %s" % (format(round(r["total"]),","), r["neg"], 100*r["mdd"], len(r["taken"]), format(round(r["train"]),","), format(round(r["test"]),",")))
for k,v in r["log"].items(): pass
print("거래 있는 달 수", sum(1 for k,v in r["ent"].items() if v))
