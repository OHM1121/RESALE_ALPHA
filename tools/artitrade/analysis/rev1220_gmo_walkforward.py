"""Walk-forward on the de-biased universe: choose on signals of 2025 only, then read 2026. Whole shares, open trades marked at the last close."""
import pickle, collections, itertools, sys, json, time
from multiprocessing import Pool
FEE, TAX, SLIP, SEED = 0.00015, 0.002, 0.0005, 3000000.0
P = pickle.load(open("pool_all.pkl", "rb")); pool, day = P["pool"], P["day"]
OC = {}
def outcome(c, i, ex):
    k = (c, i, ex)
    if k in OC: return OC[k]
    T, S, N = ex; rows = day[c]; j0 = i + 1; e = rows[j0][1] * (1 + SLIP); stop = e * (1 - S / 100) if S else 0; tp = e * (1 + T / 100); res = None
    for j in range(j0, min(len(rows), j0 + N + 1)):
        d, o, h, l, cl = rows[j][:5]
        if j == j0 + N: res = (o * (1 - SLIP), d); break
        if stop and l <= stop: res = ((min(o, stop) if j > j0 else stop) * (1 - SLIP), d); break
        if h >= tp: res = (max(o, tp) if j > j0 else tp, d); break
    if res is None: res = (rows[-1][4] * (1 - SLIP), "99999999")
    OC[k] = (e, res[0], res[1]); return OC[k]
def events(sel):
    mm, dm, ns, rc, vr = sel
    a = [s for s in pool if s["mult"] >= mm and s["dret"] <= dm and s["rank"] <= rc and s["vr"] >= vr]
    n = collections.Counter(s["D"] for s in a)
    return [s for s in a if n[s["D"]] >= ns]
def account(sig, K, ex, prio):
    ev = []
    for s in sig:
        ev.append((day[s["c"]][s["i"] + 1][0], -s["vr"] if prio == "vr" else -s["mult"], s["c"], s["i"]))
    ev.sort(); cash = SEED; real = 0.0; pos = []; n = w = 0
    for ed, _, c, i in ev:
        keep = []
        for p in pos:
            if p[0] < ed: v = p[1]; cash += v; real += v - p[2]; n += 1; w += v > p[2]
            else: keep.append(p)
        pos = keep
        if len(pos) >= K or any(p[3] == c for p in pos): continue
        e, xp, xd = outcome(c, i, ex); q = int(min(cash, (SEED + real) / K) // (e * (1 + FEE)))
        if q <= 0: continue
        cost = q * e * (1 + FEE); cash -= cost; pos.append((xd, q * xp * (1 - FEE - TAX), cost, c))
    for p in pos: real += p[1] - p[2]; n += 1; w += p[1] > p[2]
    return real, n, w
EXS = list(itertools.product((4, 6, 8, 12), (0, 10, 15), (5, 10, 20)))
def run(sel):
    sig = events(sel)
    s25 = [s for s in sig if "20250425" <= s["D"] <= "20251230"]; s26 = [s for s in sig if "20260101" <= s["D"] <= "20261218"]
    if len(s25) < 25 or len(s26) < 25: return []
    out = []
    for ex in EXS:
        for K in (2, 3):
            for pr in ("vr", "mult"):
                a = account(s25, K, ex, pr); b = account(s26, K, ex, pr)
                out.append((a[0], b[0], sel, ex, K, pr, a[1], a[2], b[1], b[2]))
    return out
if __name__ == "__main__":
    t = time.time()
    SEL = list(itertools.product((2.0, 3.0, 4.0, 5.0), (-1, -2, -4, -7), (1, 3, 5), (100, 200, 400), (0, 1.5)))
    with Pool(3) as p: res = [r for chunk in p.map(run, SEL, chunksize=4) for r in chunk]
    pos25 = [r for r in res if r[0] > 0]; both = [r for r in pos25 if r[1] > 0]
    print(f"configs {len(res)}, positive in 2025 {len(pos25)} ({len(pos25)/len(res)*100:.0f}%), positive in 2026 {sum(r[1]>0 for r in res)} ({sum(r[1]>0 for r in res)/len(res)*100:.0f}%), positive in both {len(both)} ({len(both)/len(res)*100:.1f}%)  [{time.time()-t:.0f}s]")
    top = sorted(res, key=lambda r: r[0], reverse=True)
    for n in (1, 10, 100):
        v = sorted(r[1] for r in top[:n]); print(f"best {n} of 2025 -> 2026 median {v[len(v)//2]:,.0f}, positive {sum(x>0 for x in v)}/{n}")
    for r in top[:6]: print(f"  2025 {r[0]:,.0f} ({r[6]} trades) -> 2026 {r[1]:,.0f} ({r[8]} trades, win {r[9]/max(1,r[8])*100:.0f}%) sel {r[2]} ex {r[3]} K{r[4]} {r[5]}")
    med = sorted(r[1] for r in res); print(f"all configs 2026 median {med[len(med)//2]:,.0f}, best {med[-1]:,.0f}")
    json.dump([[r[0], r[1], list(r[2]), list(r[3]), r[4], r[5]] for r in top[:200]], open("wf_top.json", "w"))
