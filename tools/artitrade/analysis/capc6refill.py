import sys, collections
sys.path.insert(0, "/home/user/RESALE_ALPHA/tools/artitrade/analysis")
import capoverlay as O, capc6guard as G
T = O.T; SEED = O.SEED; ym = T.ym; month_end = T.month_end
ad, W, Pp, reg = O.ctx()
pair = sorted([x for x in O.C.raw("U") if x["t0"] >= O.START], key=lambda x: x["t0"])
e6 = G.signals(W, hold=3)

def sim(trades, wd, refill, first=(2024, 1), last=(2026, 12), slots=5, per_day=2, frac=0.2):
    cash = float(SEED); invested = 0.0; openp = []; perday = collections.Counter(); taken = []; pool = 0.0
    mpnl = collections.defaultdict(float); log = collections.OrderedDict(); cur = first
    def settle(upto):
        nonlocal cash, invested, openp
        keep = []
        for o in sorted(openp, key=lambda o: o["t1"]):
            if o["t1"] <= upto:
                cash += o["size"] + o["pnl"]; invested -= o["size"]; mpnl[ym(o["t1"])] += o["pnl"]
            else: keep.append(o)
        openp = keep
    def close_month(key):
        nonlocal cash, pool
        settle(month_end(*key) - 1)
        P = mpnl[key]; out = back = 0.0
        if P > 0:
            out = wd * P; cash -= out; pool += out
        elif P < 0 and refill:
            back = min(pool, -P); cash += back; pool -= back
        log[key] = (P, out, back, cash + invested, pool)
    def advance(t):
        nonlocal cur
        while month_end(*cur) <= t and cur <= last:
            close_month(cur); y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)
    for x in trades:
        advance(x["t0"]); settle(x["t0"])
        if len(openp) >= slots or perday[x["t0"] // 86400] >= per_day: continue
        size = min(frac * (cash + invested), cash)
        if size <= 0: continue
        cash -= size; invested += size; perday[x["t0"] // 86400] += 1
        o = dict(x, size=size, pnl=size * x["r"] / 100.0); openp.append(o); taken.append(o)
    advance(month_end(*last) + 1); settle(10 ** 12)
    return taken, log, cash + pool, pool, cash
tr = sorted(pair + e6, key=lambda x: x["t0"]); tr0 = sorted(pair, key=lambda x: x["t0"])
def stats(r):
    taken, log, total, pool, cash = r
    neg = sum(1 for v in log.values() if v[0] < 0); peak = SEED; mdd = 0
    for k, v in log.items():
        w = v[3] + v[4]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    ma = 0; peak = SEED
    for k, v in log.items():
        peak = max(peak, v[3]); ma = max(ma, (peak - v[3]) / peak)
    return total, cash, pool, neg, mdd, ma
f = lambda v: format(round(v), "+,")
print("| 규칙 | 최종 총자산 | 계좌 | 남은 저축(인출 잔액) | 손실 난 달 | 총자산 월말 최대 하락 | 계좌만 본 월말 최대 하락 |\n|---|---|---|---|---|---|---|")
for wd in (0.20, 0.30):
    for rf in (False, True):
        t, c, p, n, m, ma = stats(sim(tr, wd, rf))
        print("| 월말 %d%% 인출%s | %s원 | %s원 | %s원 | %d | %.1f%% | %.1f%% |" % (100*wd, " + 손실월 보충" if rf else "", format(round(t),","), format(round(c),","), format(round(p),","), n, 100*m, 100*ma))
print("스와핑만: " + " / ".join("%d%% %s %s원" % (100*wd, "보충" if rf else "보충 없음", format(round(sim(tr0, wd, rf)[2]),",")) for wd in (0.20,0.30) for rf in (False, True)))
taken, log, total, pool, cash = sim(tr, 0.20, True)
sw_c = collections.Counter(); c6_c = collections.Counter(); sw_p = collections.defaultdict(float); c6_p = collections.defaultdict(float)
for o in taken:
    six = o.get("side") == "LB"; (c6_c if six else sw_c)[ym(o["t0"])] += 1; (c6_p if six else sw_p)[ym(o["t1"])] += o["pnl"]
print("\n| 월 | 스와핑 진입 | 후보6 진입 | 스와핑 월 손익 | 후보6 월 손익 | 월 손익 합 | 이달 인출 | 이달 보충 | 월말 계좌 | 저축 잔액 | 총자산 |\n|---|---|---|---|---|---|---|---|---|---|---|")
t = [0, 0, 0.0, 0.0, 0.0, 0.0]
for k, v in log.items():
    print("| %d-%02d | %d건 | %d건 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 |" % (k[0], k[1], sw_c[k], c6_c[k], f(sw_p[k]), f(c6_p[k]), f(v[0]), format(round(v[1]), ","), format(round(v[2]), ","), format(round(v[3]), ","), format(round(v[4]), ","), format(round(v[3]+v[4]), ",")))
    t[0] += sw_c[k]; t[1] += c6_c[k]; t[2] += sw_p[k]; t[3] += c6_p[k]; t[4] += v[1]; t[5] += v[2]
print("| 합계 | %d건 | %d건 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 | %s원 |" % (t[0], t[1], f(t[2]), f(t[3]), f(t[2]+t[3]), format(round(t[4]), ","), format(round(t[5]), ","), format(round(cash), ","), format(round(pool), ","), format(round(total), ",")))
