"""Overfitting checks of the 수급매매 search pick (multiple >= 3, foreign+institution sum buying, D drop >= 2 %, rank <= 400, >= 3 same-day signals; D+1 open, all at +5 %, D+16, 3 slots)."""
import runpy, sys, collections, random, itertools
g = runpy.run_path("scripts/gmo_search_lib.py")
pool, filt, account, cache_for, day, months = g["pool"], g["filt"], g["account"], g["cache_for"], g["day"], g["months"]
FULL = ("20250425", "20261218"); MS = months("202505", "202612"); TE = ("20251225", "20261218")
EX = ("open", 5, 0, 16); BEST = (3.0, False, 0, -2, None, 400, 3)
def run(sig, rng=FULL):
    real, mon, n = account(sig, 3, cache_for(sig, EX), *rng); v = [mon.get(m, 0.0) for m in MS]
    return real, sum(x >= 100000 for x in v), sum(x < 0 for x in v), n
best = filt(BEST); rb = run(best); rt = run(best, TE)
print(f"PICK: full {rb[0]:,.0f} won (>=100k {rb[1]}/20, neg {rb[2]}, n {rb[3]}), 2026 {rt[0]:,.0f}")
# 1. null models: same dates, random stocks of the pool (rank <= 400, down day, individual selling) - and same months, random dates
base = [s for s in pool if s["rank"] <= 400]
bydate = collections.defaultdict(list)
for s in base: bydate[s["D"]].append(s)
cnt = collections.Counter(s["D"] for s in best)
random.seed(7); res = []
for k in range(200):
    sig = [x for d, c in cnt.items() for x in random.sample(bydate[d], min(c, len(bydate[d])))]
    res.append(run(sig)[0])
res.sort(); print(f"NULL same dates, random stocks (200 draws): median {res[100]:,.0f}, 90th pct {res[180]:,.0f}, max {res[-1]:,.0f}; pick beats {sum(r < rb[0] for r in res)}/200")
mcnt = collections.Counter(s["D"][:6] for s in best); bym = collections.defaultdict(list)
for s in base: bym[s["D"][:6]].append(s)
res2 = []
for k in range(200):
    sig = [x for m, c in mcnt.items() for x in random.sample(bym[m], min(c, len(bym[m])))]
    res2.append(run(sig)[0])
res2.sort(); print(f"NULL same months, random dates+stocks: median {res2[100]:,.0f}, 90th pct {res2[180]:,.0f}; pick beats {sum(r < rb[0] for r in res2)}/200")
print(f"ALL pool rank<=400 (no flow filter), same exits: {run(base)[0]:,.0f}")
# 2. ablation: drop one filter at a time
names = ["multiple>=3", "sum vs both", "absorb", "D drop>=2%", "20d veto", "rank<=400", ">=3 same-day"]
loose = [1.0, False, -99, 0, None, 9999, 1]
for k, nm in enumerate(names):
    cfg = list(BEST); cfg[k] = loose[k]
    if cfg == list(BEST): continue
    r = run(filt(tuple(cfg))); r2 = run(filt(tuple(cfg)), TE); print(f"without {nm}: full {r[0]:,.0f} (n {r[3]}), 2026 {r2[0]:,.0f}")
# 3. neighbourhood
rows = []
for mm, dm, ns, rc in itertools.product((2.5, 3.0, 3.5, 4.0), (-1, -1.5, -2, -3), (2, 3, 4, 5), (300, 400, 600)):
    r = run(filt((mm, False, 0, dm, None, rc, ns))); rows.append(r[0])
rows.sort(); print(f"NEIGHBOURHOOD 192 cells: positive {sum(x > 0 for x in rows)}/192, median {rows[96]:,.0f}, 10th pct {rows[19]:,.0f}, min {rows[0]:,.0f}")
for T, N in itertools.product((3, 4, 5, 6, 7), (5, 10, 16, 20)):
    EX = ("open", T, 0, N); r = run(best); print(f"  exit +{T}% D+{N}: {r[0]:,.0f} (>=100k {r[1]}/20, neg {r[2]})")
EX = ("open", 5, 0, 16)
# 4. by quarter
real, mon, n = account(best, 3, cache_for(best, EX), *FULL)
q = collections.defaultdict(float)
for m, v in mon.items(): q[m[:4] + "Q" + str((int(m[4:]) - 1) // 3 + 1)] += v
print("QUARTERS", {k: round(v) for k, v in sorted(q.items())})
