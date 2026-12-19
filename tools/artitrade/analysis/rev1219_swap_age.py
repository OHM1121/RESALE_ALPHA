import pickle, json, sys, pathlib, collections
DATA = pathlib.Path(sys.argv[1]); tr = pickle.load(open(DATA.parent / "swap_runs.pkl", "rb"))["V0_current"]
first = {}
for t in tr:
    if t["m"] not in first: first[t["m"]] = json.loads((DATA / f"upbit_{t['m']}.json").read_text())[0][0]
U = 400000
for s in ("SHORT", "FLUSH", "LONG"):
    for lo, hi in ((0, 180), (180, 365), (365, 99999)):
        xs = [t for t in tr if t["side"] == s and lo <= t["d0"] - first[t["m"]] < hi]
        if not xs: continue
        h = len(xs) // 2
        f = lambda L: round(sum(t["pct"] for t in L) * U / 100)
        print(s, f"age {lo}-{hi}d", "n", len(xs), "win", sum(t["pct"] > 0 for t in xs), "fixed", f(xs), "halves", f(xs[:h]), f(xs[h:]))
