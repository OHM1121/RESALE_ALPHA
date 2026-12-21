import runpy, collections
g = runpy.run_path("scripts/gmo_search_lib.py")
filt, cache_for, day, months = g["filt"], g["cache_for"], g["day"], g["months"]
best = filt((3.0, False, 0, -2, None, 400, 3)); EX = ("open", 5, 0, 16); cache = cache_for(best, EX)
ev = sorted((day[s["c"]][s["i"] + 1][0], -s["mult"], s["c"], cache[id(s)][0], cache[id(s)][1]) for s in best if cache.get(id(s)) and s["D"] <= "20261218")
pos = []; buys = collections.Counter(); sells = collections.Counter(); sigm = collections.Counter(); sigdays = collections.defaultdict(set); hold = []
for ed, _, c, ret, xd in ev:
    sigm[ed[:6]] += 1; sigdays[ed[:6]].add(ed)
    pos = [p for p in pos if p[0] >= ed]
    if len(pos) >= 3 or any(p[1] == c for p in pos): continue
    pos.append((xd, c)); buys[ed[:6]] += 1; sells[xd[:6]] += 1
    i0 = [r[0] for r in day[c]].index(ed); i1 = [r[0] for r in day[c]].index(xd); hold.append(i1 - i0)
for m in months("202505", "202612"):
    print(m, f"signals {sigm[m]} on {len(sigdays[m])} days, bought {buys[m]}, sold {sells[m]}")
print("avg hold sessions", round(sum(hold) / len(hold), 1), "median", sorted(hold)[len(hold) // 2], "target hit share", round(sum(1 for e in ev if e[3] > 0) / len(ev) * 100))
