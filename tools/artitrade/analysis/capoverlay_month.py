import sys, collections
sys.path.insert(0, "/home/user/RESALE_ALPHA/tools/artitrade/analysis")
import capoverlay as O, capoverlay_detail as D
T = O.T; WD = O.WD
ad, W, Pp, reg = O.ctx()
pair = sorted([x for x in O.C.raw("U") if x["t0"] >= O.START], key=lambda x: x["t0"])
e = [x for x in D.lb(W, thr=10, B=6, lim=8, ex="ma5") if x["t0"] >= O.START]
f = lambda v: format(round(v), "+,")
def run(mode, extra):
    tr = sorted(pair + extra, key=lambda x: x["t0"])
    return T.sim(tr, mode, last=(2026, 12))
for mode in ("C", "D"):
    base = run(mode, []); ra = run(mode, e)
    print("\n##### 모드 %s: 스와핑만 최종 %s원 (계좌 %s + 인출 %s) | A(+후보6) 최종 %s원 (계좌 %s + 인출 %s)" % (mode, format(round(base[2]),","), format(round(base[4]),","), format(round(base[3]),","), format(round(ra[2]),","), format(round(ra[4]),","), format(round(ra[3]),",")))
    if mode != "C": continue
    taken, log, total, pool, cash, ent, cl = ra
    sw_cnt = collections.Counter(); c6_cnt = collections.Counter(); sw_p = collections.defaultdict(float); c6_p = collections.defaultdict(float)
    for o in taken:
        ke = T.ym(o["t0"]); kx = T.ym(o["t1"]); six = o.get("side") == "LB"
        (c6_cnt if six else sw_cnt)[ke] += 1
        (c6_p if six else sw_p)[kx] += o["pnl"]
    print("| 월 | 스와핑 진입 | 후보6 진입 | 계 | 스와핑 월 손익 | 후보6 월 손익 | 월 손익 합 | 이달 인출 | 월말 계좌 | 누적 인출 | 총자산 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    prev = 0.0; tot = [0, 0, 0.0, 0.0]
    for k, v in log.items():
        w = v[2] - prev; prev = v[2]
        print("| %d-%02d | %d건 | %d건 | %d건 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 |" % (k[0], k[1], sw_cnt[k], c6_cnt[k], sw_cnt[k] + c6_cnt[k], f(sw_p[k]), f(c6_p[k]), f(v[0]), format(round(w), ","), format(round(v[1]), ","), format(round(v[2]), ","), format(round(v[1] + v[2]), ",")))
        tot[0] += sw_cnt[k]; tot[1] += c6_cnt[k]; tot[2] += sw_p[k]; tot[3] += c6_p[k]
    print("| 합계 | %d건 | %d건 | %d건 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 |" % (tot[0], tot[1], tot[0] + tot[1], f(tot[2]), f(tot[3]), f(tot[2] + tot[3]), format(round(pool), ","), format(round(cash), ","), format(round(pool), ","), format(round(total), ",")))
    neg = sum(1 for v in log.values() if v[0] < 0); print("손실 난 달", neg, "/ 36")
    peak = O.SEED; mdd = 0
    for k, v in log.items():
        w = v[1] + v[2]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    print("월말 총자산 최대 하락 %.1f%%" % (100 * mdd))
    bl = run("C", [])[1]; nb = sum(1 for v in bl.values() if v[0] < 0); print("스와핑만(모드C) 손실 난 달", nb)
    # by year
    for y in (2024, 2025, 2026):
        print(y, "스와핑", f(sum(v for k, v in sw_p.items() if k[0] == y)), "후보6", f(sum(v for k, v in c6_p.items() if k[0] == y)))
