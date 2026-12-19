"""수급매매 condition search (owner 2026-12-19): seed 3,000,000 won compounding from 2025-05, target 100,000 won every month.
Pool = every (code, D) with individual net selling, a D-day close below the previous close, 15..20 earlier flow readings with >= 5 sell days (selector.py basics).
Filters varied: sell multiple, both foreign+institution vs their sum, absorption, D-day drop, 20-day rise veto, KRX trading-value rank, same-day signal count.
Exits (daily KRX candles, the stop is checked BEFORE the target on the same day = cautious): target T %, stop S %, hold N sessions, entry at the D+1 open or a limit at the D close.
Train 2025-05..2025-12 (choose), test 2026-01..2026-12-18 (check). argv: <program stock dir> <yday dir>"""
import sys, json, sqlite3, collections, bisect, pathlib, itertools, math
STOCK, KDAY = sys.argv[1], pathlib.Path(sys.argv[2])
FEE, TAX, SLIP, SEED = 0.00015, 0.002, 0.0005, 3000000.0
f = sqlite3.connect("file:" + STOCK + "/PROJECTGMO_V1.0_research.sqlite3?mode=ro", uri=True, timeout=30)
flow = collections.defaultdict(dict)
for c, td, p, fo, ins in f.execute("select code, trade_date, personal, foreign_net, institution from gmo_flow"):
    flow[c][td] = (int(p or 0), int(fo or 0), int(ins or 0))
day = {}
for p in KDAY.glob("[0-9]*.json"):
    rows = [r for r in json.loads(p.read_text()) if r[1] and r[4] and r[2] and r[3]]
    if rows: day[p.stem] = rows
val = collections.defaultdict(list)
for cc, rows in day.items():
    for r in rows: val[r[0]].append((r[4] * (r[5] or 0), cc))
rank = {}
for d, lst in val.items():
    for k, (v, cc) in enumerate(sorted(lst, reverse=True), 1): rank[(cc, d)] = k
pool = []
for c, rows in day.items():
    fl = flow.get(c)
    if not fl: continue
    fd = sorted(fl)
    for i, r in enumerate(rows):
        D = r[0]
        if D < "20250425" or D not in fl or i < 21 or i + 1 >= len(rows): continue
        p, fo, ins = fl[D]
        if p >= 0 or r[4] >= rows[i - 1][4]: continue
        k = bisect.bisect_left(fd, D); prev = [fl[x][0] for x in fd[max(0, k - 20):k]]
        neg = [-x for x in prev if x < 0]
        if len(prev) < 15 or len(neg) < 5: continue
        pool.append(dict(c=c, D=D, i=i, mult=-p / (sum(neg) / len(neg)), both=fo > 0 and ins > 0, absorb=(fo + ins) / -p,
                         dret=(r[4] / rows[i - 1][4] - 1) * 100, p20=(r[4] / rows[i - 20][4] - 1) * 100, rank=rank.get((c, D), 9999)))
print("pool", len(pool), file=sys.stderr)
def outcome(s, entry, T, S, N):
    rows = day[s["c"]]; i = s["i"]; j0 = i + 1; o1 = rows[j0][1]
    if entry == "open": e = o1 * (1 + SLIP)
    else:
        lim = rows[i][4]
        if rows[j0][3] > lim: return None
        e = min(o1, lim) if o1 <= lim else lim
    stop = e * (1 - S / 100) if S else 0; tp = e * (1 + T / 100)
    for j in range(j0, min(len(rows), j0 + N + 1)):
        d, o, h, l, cl = rows[j][:5]
        if j == j0 + N: return (o * (1 - SLIP) * (1 - FEE - TAX)) / (e * (1 + FEE)) - 1, d
        if stop and l <= stop: return (min(o, stop) if j > j0 else stop) * (1 - SLIP) * (1 - FEE - TAX) / (e * (1 + FEE)) - 1, d
        if (j > j0 or entry == "open") and h >= tp: return (max(o, tp) if j > j0 else tp) * (1 - FEE - TAX) / (e * (1 + FEE)) - 1, d
    return None
def account(sig, K, cache, start, end):
    ev = []
    for s in sig:
        if not (start <= s["D"] <= end): continue
        r = cache.get(id(s))
        if r: ev.append((day[s["c"]][s["i"] + 1][0], -s["mult"], s["c"], r[0], r[1]))
    ev.sort(); real = 0.0; pos = []; mon = collections.defaultdict(float); n = 0
    for ed, _, c, ret, xd in ev:
        keep = []
        for p in pos:
            if p[0] < ed: real += p[1]; mon[p[0][:6]] += p[1]
            else: keep.append(p)
        pos = keep
        if len(pos) >= K or any(p[2] == c for p in pos): continue
        amt = (SEED + real) / K; pos.append((xd, amt * ret, c)); n += 1
    for p in pos: real += p[1]; mon[p[0][:6]] += p[1]
    return real, mon, n
def months(a, b):
    out = []; y, m = int(a[:4]), int(a[4:6])
    while f"{y}{m:02d}" <= b: out.append(f"{y}{m:02d}"); m += 1; y += m > 12; m = m - 12 if m > 12 else m
    return out
TR, TE = ("20250425", "20251224"), ("20251225", "20261218")
MTR, MTE = months("202505", "202512"), months("202601", "202612")
def stats(mon, ms):
    v = [mon.get(m, 0.0) for m in ms]; return sum(v), sum(x >= 100000 for x in v), sum(x < 0 for x in v), min(v)
SEL = list(itertools.product((1.5, 2.0, 2.5, 3.0, 4.0), (True, False), (0, 0.5, 1.0), (0, -1, -2, -3), (None, 15, 0), (200, 400, 9999), (1, 3, 5)))
def filt(cfg):
    mm, both, ab, dmax, p20, rc, ns = cfg
    a = [s for s in pool if s["mult"] >= mm and (s["both"] or not both) and s["absorb"] >= ab and s["dret"] <= dmax and (p20 is None or s["p20"] <= p20) and s["rank"] <= rc]
    cnt = collections.Counter(s["D"] for s in a)
    return [s for s in a if cnt[s["D"]] >= ns]
EXITS = list(itertools.product(("open", "limit"), (3, 4, 5, 7, 10), (0, 5, 8, 12), (5, 10, 16)))
oc = {}
def cache_for(sig, ex):
    out = {}
    for s in sig:
        key = (s["c"], s["i"], ex)
        if key not in oc: oc[key] = outcome(s, *ex)
        out[id(s)] = oc[key]
    return out
# stage 1: selection grid with a reference exit, train only
ref = ("open", 5, 0, 16); res = []
for cfg in SEL:
    sig = filt(cfg)
    if len([s for s in sig if s["D"] <= TR[1]]) < 15: continue
    for K in (3, 5):
        real, mon, n = account(sig, K, cache_for(sig, ref), *TR)
        res.append((stats(mon, MTR), cfg, K, n))
res.sort(key=lambda x: (x[0][1], x[0][0]), reverse=True)
top = [(cfg, K) for _, cfg, K, _ in res[:25]]
print("stage1 best", res[:5], file=sys.stderr)
# stage 2: exits for the best selections, train only
res2 = []
for cfg, K in top:
    sig = filt(cfg)
    for ex in EXITS:
        real, mon, n = account(sig, K, cache_for(sig, ex), *TR)
        res2.append((stats(mon, MTR), cfg, K, ex, n))
res2.sort(key=lambda x: (x[0][1], -x[0][2], x[0][0]), reverse=True)
print("== train-chosen, then test ==")
for st, cfg, K, ex, n in res2[:12]:
    sig = filt(cfg)
    real, mon, n2 = account(sig, K, cache_for(sig, ex), *TE)
    s2 = stats(mon, MTE)
    print(f"sel {cfg} K{K} exit {ex} | train {st[0]:,.0f} won, >=100k {st[1]}/8, neg {st[2]}, min {st[3]:,.0f}, n {n} | test {s2[0]:,.0f} won, >=100k {s2[1]}/12, neg {s2[2]}, min {s2[3]:,.0f}, n {n2}")
# current selection for reference
cur = (2.5, True, 0, 0, 15, 400, 1)
sig = [s for s in filt((2.5, True, 0, 0, None, 400, 1)) if not (s["p20"] > 15)]
for ex in (("limit", 4, 0, 16), ("open", 4, 0, 16), ("limit", 5, 0, 16)):
    for rng, ms in ((TR, MTR), (TE, MTE)):
        real, mon, n = account(sig, 3, cache_for(sig, ex), *rng)
        st = stats(mon, ms); print(f"CURRENT-like sel K3 {ex} {rng[0][:6]}: {st[0]:,.0f} won, >=100k {st[1]}/{len(ms)}, neg {st[2]}, min {st[3]:,.0f}, n {n}")
