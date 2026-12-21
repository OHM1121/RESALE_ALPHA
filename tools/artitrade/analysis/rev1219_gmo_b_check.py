import runpy, sys, collections, random, itertools
g = runpy.run_path("scripts/gmo_b.py", run_name="lib")
filt, account, halves, MS, outcome, pool, day = g["filt"], g["account"], g["halves"], g["MS"], g["outcome"], g["pool"], g["day"]
SELB = (3.0, -2, -100, 3, 400, 0, None); EXB = (None, 8, 15, 10)
sig = filt(SELB)
def show(tag, sel_sig, K, ex, pr):
    real, mon = account(sel_sig, K, ex, pr); h = halves(mon); v = [mon.get(m, 0) for m in MS]
    print(f"{tag}: {real:,.0f} (2025 {h[0]:,.0f} / 2026 {h[1]:,.0f}) >=100k {sum(x>=100000 for x in v)}/20 neg {sum(x<0 for x in v)} worst {min(v):,.0f}")
    return real
show("B", sig, 2, EXB, "vr")
for pr in ("mult", "drop", "liq"): show(f"B prio {pr}", sig, 2, EXB, pr)
for K in (3, 4): show(f"B K{K}", sig, K, EXB, "vr")
# exit neighbourhood
vals = []
for T, S, N, K in itertools.product((6, 7, 8, 10), (0, 10, 12, 15, 20), (8, 10, 12, 16), (2, 3)):
    real, mon = account(sig, K, (None, T, S, N), "vr"); vals.append((real, min(halves(mon))))
vals.sort(); print(f"EXIT NEIGHBOURHOOD 160: positive {sum(v[0]>0 for v in vals)}, both halves positive {sum(v[1]>0 for v in vals)}, median {vals[80][0]:,.0f}, 10th {vals[16][0]:,.0f}, min {vals[0][0]:,.0f}")
# selection neighbourhood with the B exit
vals = []
for mm, dm, ns, rc in itertools.product((2.5, 3.0, 3.5, 4.0), (-1, -1.5, -2, -3), (2, 3, 4, 5), (300, 400, 600)):
    real, mon = account(filt((mm, dm, -100, ns, rc, 0, None)), 2, EXB, "vr"); vals.append((real, min(halves(mon))))
vals.sort(); print(f"SELECTION NEIGHBOURHOOD 192: positive {sum(v[0]>0 for v in vals)}, both halves positive {sum(v[1]>0 for v in vals)}, median {vals[96][0]:,.0f}, 10th {vals[19][0]:,.0f}, min {vals[0][0]:,.0f}")
# random null: same dates, random pool stocks (rank<=400, foreign+inst sum buying), B exits
base = [s for s in pool if s["rank"] <= 400 and s["sumbuy"]]; byd = collections.defaultdict(list)
for s in base: byd[s["D"]].append(s)
cnt = collections.Counter(s["D"] for s in sig); random.seed(11); res = []
for k in range(200):
    rs = [x for d, c in cnt.items() for x in random.sample(byd[d], min(c, len(byd[d])))]
    res.append(account(rs, 2, EXB, "vr")[0])
res.sort(); print(f"NULL same dates random stocks: median {res[100]:,.0f}, 90th {res[180]:,.0f}, max {res[-1]:,.0f}")
