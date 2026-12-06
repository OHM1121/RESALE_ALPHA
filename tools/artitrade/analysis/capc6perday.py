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
T26 = int(dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc).timestamp())
tr = sorted(pair + e6, key=lambda x: x["t0"]); tr26 = [x for x in tr if x["t0"] >= T26]; tr0 = sorted(pair, key=lambda x: x["t0"]); tr026 = [x for x in tr0 if x["t0"] >= T26]
f = lambda v: format(round(v), "+,")
days = collections.Counter(x["t0"] // 86400 for x in tr)
print("신호(진입 후보) 날짜별 최대 동시 후보 수:", max(days.values()), " 하루 3건 이상 후보인 날:", sum(1 for v in days.values() if v >= 3), "일 / 전체", len(days), "일")
for title, trades, seed, first in (("2024-01~2026-12 시드 2,000,000원", tr, 2000000, (2024, 1)), ("2026 시드 4,000,000원", tr26, 4000000, (2026, 1))):
    print("\n", title); print("| 하루 진입 한도 | 최종 총자산 | 순수익 | 진입 건수 | 후보6 진입 | 손실 난 달 | 월말 총자산 최대 하락 | 하루 최대 진입 |\n|---|---|---|---|---|---|---|---|")
    base = None
    for pd_ in (1, 2, 3, 5, 99):
        r = sim(trades, seed, first, pd_)
        if pd_ == 2: base = r["total"]
        print("| %s | %s원 | %s원 | %d건 | %d건 | %d | %.1f%% | %d건 |" % ("제한 없음" if pd_ == 99 else "%d건" % pd_, format(round(r["total"]), ","), f(r["total"] - seed), r["n"], r["n6"], r["neg"], 100 * r["mdd"], r["maxday"]))
    print("스와핑만(후보6 없이): " + " / ".join("%s %s원" % ("제한없음" if p == 99 else "%d건" % p, format(round(sim(tr0 if seed == 2000000 else tr026, seed, first, p)["total"]), ",")) for p in (1, 2, 99)))
# monthly comparison 2026 seed 4M: 2 vs unlimited
a = sim(tr26, 4000000, (2026, 1), 2); b = sim(tr26, 4000000, (2026, 1), 99)
def mon(r):
    c6 = collections.Counter(); sw = collections.Counter(); pnl = collections.defaultdict(float)
    for o in r["taken"]:
        (c6 if o.get("side") == "LB" else sw)[ym(o["t0"])] += 1; pnl[ym(o["t1"])] += o["pnl"]
    return c6, sw, pnl
ca, sa, pa = mon(a); cb, sb, pb = mon(b)
print("\n| 월 | 한도 2건: 진입 | 월 손익 | 월말 총자산 | 제한 없음: 진입 | 월 손익 | 월말 총자산 |\n|---|---|---|---|---|---|---|")
for k in a["log"]:
    print("| %d-%02d | %d건 | %s원 | %s원 | %d건 | %s원 | %s원 |" % (k[0], k[1], sa[k] + ca[k], f(a["log"][k][0]), format(round(a["log"][k][1] + a["log"][k][2]), ","), sb[k] + cb[k], f(b["log"][k][0]), format(round(b["log"][k][1] + b["log"][k][2]), ",")))
print("| 합계 | %d건 | %s원 | %s원 | %d건 | %s원 | %s원 |" % (a["n"], f(a["total"] - 4000000), format(round(a["total"]), ","), b["n"], f(b["total"] - 4000000), format(round(b["total"]), ",")))
