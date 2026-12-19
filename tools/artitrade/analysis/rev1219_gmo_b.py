"""수급A / 수급B (owner 2026-12-19). Seed 3,000,000 won compounding, KRX daily prices 2025-05 .. 2026-12-18.
Pool = individual net selling, down close, 15..20 earlier flow readings with >= 5 sell days. Extra features: volume ratio, 5/20-day change, foreign / institution split.
Entry at the D+1 opening auction: market (fills at the open) or limit X % over the D close (fills at the open only when the open <= limit).
Exits daily-decidable: all at +T % (resting limit), else the D+N open; an optional stop is checked BEFORE the target on the same day (cautious).
Choice rule for 수급B: rank on BOTH halves (2025-05..12 and 2026-01..12): score = the smaller half profit; then neighbourhood and random-stock checks."""
import sys, json, sqlite3, collections, bisect, pathlib, itertools, random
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
        av = sum((x[5] or 0) for x in rows[i - 20:i]) / 20
        pool.append(dict(c=c, D=D, i=i, mult=-p / (sum(neg) / len(neg)), fo=fo, ins=ins, sumbuy=fo + ins > 0,
                         dret=(r[4] / rows[i - 1][4] - 1) * 100, p5=(r[4] / rows[i - 5][4] - 1) * 100, p20=(r[4] / rows[i - 20][4] - 1) * 100,
                         vr=(r[5] or 0) / av if av > 0 else 0, rank=rank.get((c, D), 9999)))
print("pool", len(pool), file=sys.stderr)
def filt(cfg):
    mm, dmax, dmin, ns, rc, vrm, p20m = cfg
    a = [s for s in pool if s["sumbuy"] and s["mult"] >= mm and dmin <= s["dret"] <= dmax and s["rank"] <= rc and s["vr"] >= vrm and (p20m is None or s["p20"] <= p20m)]
    cnt = collections.Counter(s["D"] for s in a)
    return [s for s in a if cnt[s["D"]] >= ns]
OC = {}
def outcome(s, ex):
    key = (s["c"], s["i"], ex)
    if key in OC: return OC[key]
    gap, T, S, N = ex; rows = day[s["c"]]; i = s["i"]; j0 = i + 1; o1 = rows[j0][1]; res = None
    if gap is None or o1 <= rows[i][4] * (1 + gap / 100):
        e = o1 * (1 + SLIP); stop = e * (1 - S / 100) if S else 0; tp = e * (1 + T / 100)
        for j in range(j0, min(len(rows), j0 + N + 1)):
            d, o, h, l, cl = rows[j][:5]
            if j == j0 + N: res = (o * (1 - SLIP) * (1 - FEE - TAX) / (e * (1 + FEE)) - 1, d, j - j0); break
            if stop and l <= stop: res = ((min(o, stop) if j > j0 else stop) * (1 - SLIP) * (1 - FEE - TAX) / (e * (1 + FEE)) - 1, d, j - j0); break
            if h >= tp: res = ((max(o, tp) if j > j0 else tp) * (1 - FEE - TAX) / (e * (1 + FEE)) - 1, d, j - j0); break
    OC[key] = res; return res
PRIO = {"mult": lambda s: -s["mult"], "drop": lambda s: s["dret"], "vr": lambda s: -s["vr"], "liq": lambda s: s["rank"]}
def account(sig, K, ex, prio="mult", start="20250425", end="20261218", log=None):
    ev = []
    for s in sig:
        if not (start <= s["D"] <= end): continue
        r = outcome(s, ex)
        if r: ev.append((day[s["c"]][s["i"] + 1][0], PRIO[prio](s), s["c"], r))
    ev.sort(); real = 0.0; pos = []; mon = collections.defaultdict(float)
    for ed, _, c, (ret, xd, hold) in ev:
        keep = []
        for p in pos:
            if p[0] < ed:
                real += p[1]; mon[p[0][:6]] += p[1]
                if log is not None: log.append((p[0], p[1], p[3], p[4]))
            else: keep.append(p)
        pos = keep
        if len(pos) >= K or any(p[2] == c for p in pos): continue
        amt = (SEED + real) / K; pos.append((xd, amt * ret, c, ret, amt))
    for p in sorted(pos):
        real += p[1]; mon[p[0][:6]] += p[1]
        if log is not None: log.append((p[0], p[1], p[3], p[4]))
    return real, mon
def months(a, b):
    out = []; y, m = int(a[:4]), int(a[4:6])
    while f"{y}{m:02d}" <= b: out.append(f"{y}{m:02d}"); m += 1; y += m > 12; m = m - 12 if m > 12 else m
    return out
MS = months("202505", "202612"); H1, H2 = MS[:8], MS[8:]
def halves(mon): return sum(mon.get(m, 0) for m in H1), sum(mon.get(m, 0) for m in H2)
if __name__ == "__main__":
    A = (3.0, -2, -100, 3, 400, 0, None); EXA = (None, 5, 0, 16)
    print("== 수급A by slots")
    for K in ():
        real, mon = account(filt(A), K, EXA); h = halves(mon); v = [mon.get(m, 0) for m in MS]
        print(f"A K{K}: {real:,.0f} won (2025 {h[0]:,.0f} / 2026 {h[1]:,.0f}), months >=100k {sum(x>=100000 for x in v)}/20, negative {sum(x<0 for x in v)}, worst month {min(v):,.0f}")
    # stage 1: selection grid, reference exit, K3, score = min(half1, half2)
    SEL = list(itertools.product((2.5, 3.0, 3.5, 4.0, 5.0), (-1, -2, -3, -4), (-100, -10, -7), (1, 2, 3, 5, 8), (200, 400, 600), (0, 1.5, 2.0), (None, 0, -10)))
    res = []
    for cfg in SEL:
        sig = filt(cfg)
        if len(sig) < 40: continue
        real, mon = account(sig, 3, EXA); h = halves(mon); res.append((min(h), real, cfg))
    res.sort(key=lambda x: (x[0], x[1]), reverse=True); print("stage1 top", [(round(a), round(b), c) for a, b, c in res[:6]], file=sys.stderr)
    top = [c for _, _, c in res[:30]]
    # stage 2: entry / exit / slots / priority
    EXS = list(itertools.product((None, 0, 2), (3, 4, 5, 6, 8), (0, 10, 15), (5, 10, 16, 20)))
    res2 = []
    for cfg in top:
        sig = filt(cfg)
        for ex in EXS:
            for K in (2, 3, 4, 5):
                for pr in ("mult", "drop", "vr", "liq"):
                    real, mon = account(sig, K, ex, pr); h = halves(mon); res2.append((min(h), real, cfg, ex, K, pr))
    res2.sort(key=lambda x: (x[0], x[1]), reverse=True)
    print("== stage2 top 10 (score = weaker half)")
    for sc, real, cfg, ex, K, pr in res2[:10]: print(f"min-half {sc:,.0f} total {real:,.0f} sel {cfg} ex {ex} K{K} prio {pr}")
    json.dump([[sc, real, list(cfg), list(ex), K, pr] for sc, real, cfg, ex, K, pr in res2[:50]], open("gmo_b_top.json", "w"))
