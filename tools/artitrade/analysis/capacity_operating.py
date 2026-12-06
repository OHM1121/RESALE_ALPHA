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
def run(seed, pmax=None, Y=0.0, shorts_capped=False, first=(2024, 1), last=(2026, 12), wd=0.20, frac=0.2, slots=5, per_day=99):
    cash = float(seed); invested = 0.0; openp = []; taken = []; pool = 0.0; perday = collections.Counter()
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
        if len(openp) >= slots or perday[x["t0"] // 86400] >= per_day: continue
        size = min(frac * (cash + invested), cash)
        if size <= 0: continue
        r = x["r"]; V = x["V"]
        is_short = x.get("side") == "숏"
        if V and (shorts_capped or not is_short):
            if pmax is not None and size > pmax * V:
                size = pmax * V; capped += 1
            part = size / V; parts.append(part)
            r = r - Y * 5.0 * math.sqrt(part)                  # extra round-trip cost in %: 5 % daily volatility x sqrt(participation) x Y
        cash -= size; invested += size; perday[x["t0"] // 86400] += 1
        o = dict(x, size=size, pnl=size * r / 100.0); openp.append(o); taken.append(o)
    advance(month_end(*last) + 1); settle(10 ** 12)
    neg = sum(1 for v in log.values() if v[0] < 0); peak = seed; mdd = 0
    for k, v in log.items():
        w = v[1] + v[2]; peak = max(peak, w); mdd = max(mdd, (peak - w) / peak)
    return dict(total=cash + pool, n=len(taken), capped=capped, part=(np.median(parts) if parts else 0), part90=(np.percentile(parts, 90) if parts else 0), neg=neg, mdd=mdd, log=log, taken=taken)

f = lambda v: format(round(v), ",")
OPT = [("3종목 x 1/3", dict(slots=3, frac=1/3)), ("5종목 x 1/5 (지금)", dict(slots=5, frac=0.2)), ("8종목 x 1/8", dict(slots=8, frac=1/8)), ("10종목 x 1/10", dict(slots=10, frac=0.1)),
       ("5종목 x 1/8 (현금 일부 유지)", dict(slots=5, frac=1/8)), ("5종목 x 1/5 + 하루 진입 2건", dict(slots=5, frac=0.2, per_day=2))]
import datetime as dt
def yearly(r):
    y = collections.defaultdict(float)
    for k, v in r["log"].items(): y[k[0]] += v[0]
    return y
for seed in (5e6, 10e6, 50e6, 100e6):
    print("\n#### 시드 %s원" % f(seed))
    print("| 운용 방식 | 최종 총자산 | 순수익 | 배수 | 손실 난 달 | 월말 최대 하락 | 2024 손익 | 2025 손익 | 2026 손익 | 진입 | 한 건당 거래대금 비중(90%) | 순위 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    rows = []
    for name, kw in OPT:
        r = run(seed, pmax=0.01, Y=1.0, **kw); rows.append((name, r))
    order = sorted(range(len(rows)), key=lambda i: -rows[i][1]["total"])
    rank = {i: order.index(i) + 1 for i in range(len(rows))}
    for i, (name, r) in enumerate(rows):
        y = yearly(r)
        print("| %s | %s원 | %s원 | %.2f배 | %d개월 | %.1f%% | %s원 | %s원 | %s원 | %d건 | %.2f%% | %d위 |" % (name, f(r["total"]), format(round(r["total"] - seed), "+,"), r["total"] / seed, r["neg"], 100 * r["mdd"], format(round(y[2024]), "+,"), format(round(y[2025]), "+,"), format(round(y[2026]), "+,"), r["n"], 100 * r["part90"], rank[i]))
