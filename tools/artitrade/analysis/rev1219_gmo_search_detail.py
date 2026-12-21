import runpy, sys, collections
g = runpy.run_path("scripts/gmo_search_lib.py")
filt, account, cache_for, day = g["filt"], g["account"], g["cache_for"], g["day"]
FULL = ("20250425", "20261218"); MS = g["months"]("202505", "202612")
for cfg, ex in [((3.0, False, 0.5, -1, None, 400, 3), ("open", 5, 0, 10)), ((3.0, False, 0.5, -1, None, 400, 3), ("open", 5, 0, 16)),
                ((3.0, False, 0, -2, None, 400, 3), ("open", 5, 0, 16)), ((3.0, False, 0, -2, None, 400, 3), ("open", 4, 0, 16)),
                ((2.5, True, 0, 0, 15, 400, 1), ("limit", 4, 0, 16))]:
    sig = filt(cfg); cache = cache_for(sig, ex)
    real, mon, n = account(sig, 3, cache, *FULL)
    rets = sorted(cache[id(s)][0] * 100 for s in sig if cache.get(id(s)) and FULL[0] <= s["D"] <= FULL[1])
    v = [mon.get(m, 0.0) for m in MS]
    print(f"{cfg} {ex}: total {real:,.0f} won, trades {n}, months >=100k {sum(x>=100000 for x in v)}/20, negative {sum(x<0 for x in v)}, signals {len(rets)} win {sum(r>0 for r in rets)/len(rets)*100:.0f}% worst {rets[0]:.1f}%")
    print("   ", " ".join(f"{m[2:]}:{round(x/1000)}" for m, x in zip(MS, v)))
