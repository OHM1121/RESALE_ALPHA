import sys, collections, math
import numpy as np
sys.argv = ["x"]
exec(open("/tmp/claude-0/ov/perday.py").read().split("T26 = int(")[0])      # ad, W, Pp, reg, pair, e6, sim ... (no output)
tr = sorted(pair + e6, key=lambda x: x["t0"])
# daily KRW turnover per market (capmasters.daily_all: v = KRW value of the UTC day)
VOL = {m: dict(zip(D["d"].astype(int).tolist(), D["v"].tolist())) for m, (D, cost) in ad.items()}
MED = {m: float(np.median(list(d.values()))) for m, d in VOL.items()}
def turnover(x):
    m = x["m"] if str(x["m"]).startswith("KRW-") else "KRW-" + str(x["m"])
    d = x["t0"] // 86400 - 1                                   # the signal day: known when the order is placed
    tab = VOL.get(m)
    if not tab: return None
    for k in range(6):
        if d - k in tab: return tab[d - k]
    return MED.get(m)
for x in tr: x["V"] = turnover(x)
print("거래 %d건 중 거래대금 확인 %d건, 거래대금 중앙값 %s원 (하위 10%% %s원)" % (len(tr), sum(1 for x in tr if x["V"]), format(round(np.median([x["V"] for x in tr if x["V"]])), ","), format(round(np.percentile([x["V"] for x in tr if x["V"]], 10)), ",")))
def run(seed, pmax=None, Y=0.0, shorts_capped=False, first=(2024, 1), last=(2026, 12), wd=0.20, frac=0.2, slots=5):
    cash = float(seed); invested = 0.0; openp = []; taken = []; pool = 0.0
    mpnl = collections.defaultdict(float); log = collections.OrderedDict(); cur = first; capped = 0; parts = []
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
        settle(month_end(*key) - 1); P_ = mpnl[key]
        if P_ > 0: out = wd * P_; cash -= out; pool += out
        elif P_ < 0: back = min(pool, -P_); cash += back; pool -= back
        log[key] = (P_, cash + invested, pool)
    def advance(t):
        nonlocal cur
        while month_end(*cur) <= t and cur <= last:
            close_month(cur); y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)
    for x in tr:
        advance(x["t0"]); settle(x["t0"])
        if len(openp) >= slots: continue
        size = min(frac * (cash + invested), cash)
        if size <= 0: continue
        r = x["r"]; V = x["V"]
        is_short = x.get("side") == "숏"
        if V and (shorts_capped or not is_short):
            if pmax is not None and size > pmax * V:
                size = pmax * V; capped += 1
            part = size / V; parts.append(part)
            r = r - Y * 5.0 * math.sqrt(part)                  # extra round-trip cost in %: 5 % daily volatility x sqrt(participation) x Y
        cash -= size; invested += size
        o = dict(x, size=size, pnl=size * r / 100.0); openp.append(o); taken.append(o)
    advance(month_end(*last) + 1); settle(10 ** 12)
    neg = sum(1 for v in log.values() if v[0] < 0); peak = seed; mdd = 0
    for k, v in log.items():
        w = v[1] + v[2]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    return dict(total=cash + pool, n=len(taken), capped=capped, part=(np.median(parts) if parts else 0), part90=(np.percentile(parts, 90) if parts else 0), neg=neg, mdd=mdd, log=log, taken=taken)
f = lambda v: format(round(v), ",")
seeds = [2e6, 10e6, 30e6, 100e6, 300e6, 1000e6]
print("\n| 시드 | 제한 없음(지금 모의): 최종 / 배수 | 호가 제한만: 최종 / 배수 | 제한 + 충격 비용(롱): 최종 / 배수 | 그때 한 건당 하루 거래대금 비중(중앙/90%) | 제한 걸린 건 |\n|---|---|---|---|---|---|")
res = {}
for s in seeds:
    a = run(s); b = run(s, pmax=0.01); c = run(s, pmax=0.01, Y=1.0)
    res[s] = (a, b, c)
    print("| %s원 | %s원 / %.2f배 | %s원 / %.2f배 | %s원 / %.2f배 | %.3f%% / %.3f%% | %d건 |" % (f(s), f(a["total"]), a["total"] / s, f(b["total"]), b["total"] / s, f(c["total"]), c["total"] / s, 100 * c["part"], 100 * c["part90"], c["capped"]))
print("\n숏도 같은 제한(최악 가정):")
for s in (10e6, 100e6, 1000e6):
    d = run(s, pmax=0.01, Y=1.0, shorts_capped=True); print("  %s원: %s원 / %.2f배, 월말 최대 하락 %.1f%%, 손실월 %d" % (f(s), f(d["total"]), d["total"] / s, 100 * d["mdd"], d["neg"]))
import pickle; pickle.dump({s: {"a": [(k, v[0], v[1], v[2]) for k, v in r[0]["log"].items()], "c": [(k, v[0], v[1], v[2]) for k, v in r[2]["log"].items()]} for s, r in res.items()}, open("/tmp/claude-0/ov/cap_logs.pkl", "wb"))
