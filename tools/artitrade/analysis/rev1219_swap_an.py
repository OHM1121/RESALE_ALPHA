import pickle, json, sys, pathlib, collections, datetime as dt
DATA = pathlib.Path(sys.argv[1]); runs = pickle.load(open(DATA.parent / "swap_runs.pkl", "rb"))
def load(p): return [tuple(r) for r in json.loads(p.read_text())]
U = 400000
tr = runs["V0_current"]
print("keys", list(tr[0].keys()), tr[0])
def mon(d): return dt.datetime.fromtimestamp(d * 86400, dt.timezone.utc).strftime("%Y-%m")
by = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0.0]))
for t in tr:
    b = by[mon(t["d1"])][t["side"]]; b[0] += 1; b[1] += t["pct"] * U / 100
for m in sorted(by)[-8:]:
    print(m, {s: (v[0], round(v[1])) for s, v in by[m].items()})
# fixed-size totals per side, halves
for s in ("SHORT", "LONG", "FLUSH"):
    xs = [t for t in tr if t["side"] == s]
    h = len(xs) // 2
    f = lambda L: round(sum(t["pct"] for t in L) * U / 100)
    print(s, "n", len(xs), "fixed total", f(xs), "halves", f(xs[:h]), f(xs[h:]), "worst", round(min(t["pct"] for t in xs), 1))
# short stop overlay
for stop in (15, 20, 25, 30, 40):
    gave = avoided = 0.0; hit = 0
    for t in tr:
        if t["side"] != "SHORT": continue
        rows = load(DATA / f"bybit_{t['m'][4:]}USDT.json")
        entry = t["entry"]
        hi = [r for r in rows if t["d0"] <= r[0] <= t["d1"]]
        lvl = entry * (1 + stop / 100)
        trig = next((r for r in hi if r[2] >= lvl), None)
        if not trig: continue
        hit += 1
        new = -(max(lvl, trig[1]) / entry - 1) * 100 - 0.21 - 0.1
        d = (new - t["pct"]) * U / 100
        if d > 0: avoided += d
        else: gave += -d
    print(f"short stop {stop}%: hit {hit}, loss avoided {avoided:,.0f}, profit given up {gave:,.0f}, net {avoided-gave:,.0f} won")
