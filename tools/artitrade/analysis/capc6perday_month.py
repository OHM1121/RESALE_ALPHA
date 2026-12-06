import sys, collections, datetime as dt
sys.path.insert(0, "/home/user/RESALE_ALPHA/tools/artitrade/analysis")
import capoverlay as O, capc6guard as G
T = O.T; ym = T.ym; month_end = T.month_end
ad, W, Pp, reg = O.ctx()
pair = sorted([x for x in O.C.raw("U") if x["t0"] >= O.START], key=lambda x: x["t0"])
e6 = G.signals(W, hold=3)
def sim(trades, seed, first, per_day, last=(2026, 12), wd=0.20, slots=5, frac=0.2):
    cash = float(seed); invested = 0.0; openp = []; perday = collections.Counter(); taken = []; pool = 0.0
    mpnl = collections.defaultdict(float); log = collections.OrderedDict(); cur = first; refilled = 0.0
    def settle(upto):
        nonlocal cash, invested, openp
        keep = []
        for o in sorted(openp, key=lambda o: o["t1"]):
            if o["t1"] <= upto:
                cash += o["size"] + o["pnl"]; invested -= o["size"]; mpnl[ym(o["t1"])] += o["pnl"]
            else: keep.append(o)
        openp = keep
    def close_month(key):
        nonlocal cash, pool, refilled
        settle(month_end(*key) - 1); P_ = mpnl[key]; out = back = 0.0
        if P_ > 0: out = wd * P_; cash -= out; pool += out
        elif P_ < 0: back = min(pool, -P_); cash += back; pool -= back; refilled += back
        log[key] = (P_, cash + invested, pool)
    def advance(t):
        nonlocal cur
        while month_end(*cur) <= t and cur <= last:
            close_month(cur); y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)
    maxday = 0
    for x in trades:
        advance(x["t0"]); settle(x["t0"])
        if len(openp) >= slots or perday[x["t0"] // 86400] >= per_day: continue
        size = min(frac * (cash + invested), cash)
        if size <= 0: continue
        cash -= size; invested += size; perday[x["t0"] // 86400] += 1; maxday = max(maxday, perday[x["t0"] // 86400])
        o = dict(x, size=size, pnl=size * x["r"] / 100.0); openp.append(o); taken.append(o)
    advance(month_end(*last) + 1); settle(10 ** 12)
    neg = sum(1 for v in log.values() if v[0] < 0); peak = seed; mdd = 0
    for k, v in log.items():
        w = v[1] + v[2]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    return dict(total=cash + pool, cash=cash, pool=pool, n=len(taken), n6=sum(1 for o in taken if o.get("side") == "LB"), neg=neg, mdd=mdd, maxday=maxday, taken=taken, log=log, refilled=refilled)
tr = sorted(pair + e6, key=lambda x: x["t0"])
f = lambda v: format(round(v), "+,")
a = sim(tr, 2000000, (2024, 1), 2); b = sim(tr, 2000000, (2024, 1), 99)
def mon(r):
    n = collections.Counter(); pnl = collections.defaultdict(float)
    for o in r["taken"]:
        n[ym(o["t0"])] += 1; pnl[ym(o["t1"])] += o["pnl"]
    return n, pnl
na, pa = mon(a); nb, pb = mon(b)
print("| 월 | 한도 2건 거래 | 한도 2건 월 수익 | 한도 2건 총자산 | 한도 해제 거래 | 한도 해제 월 수익 | 한도 해제 총자산 |\n|---|---|---|---|---|---|---|")
for k in a["log"]:
    print("| %d-%02d | %d건 | %s원 | %s원 | %d건 | %s원 | %s원 |" % (k[0], k[1], na[k], f(a["log"][k][0]), format(round(a["log"][k][1] + a["log"][k][2]), ","), nb[k], f(b["log"][k][0]), format(round(b["log"][k][1] + b["log"][k][2]), ",")))
print("| **합계** | **%d건** | **%s원** | **%s원** | **%d건** | **%s원** | **%s원** |" % (a["n"], f(a["total"] - 2000000), format(round(a["total"]), ","), b["n"], f(b["total"] - 2000000), format(round(b["total"]), ",")))
