"""Strict re-test of 수급A / 수급B. Differences from the earlier runs:
 1. open trades at the end of data are marked at the last close (before they were silently dropped, which kept winners and lost the unresolved ones);
 2. whole shares, cash limited;
 3. universe 'all' = every listed common share (ranking and candidates over the whole market), 'old' = the program's flow table only (hindsight universe).
argv: <program stock dir> <bt dir> <universe old|all> [slippage]"""
import sys, json, sqlite3, collections, bisect, pathlib, itertools, random
STOCK, B, UNI = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3]
SLIP = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0005
FEE, TAX, SEED = 0.00015, 0.002, 3000000.0
f = sqlite3.connect("file:" + STOCK + "/PROJECTGMO_V1.0_research.sqlite3?mode=ro", uri=True, timeout=30)
flow = collections.defaultdict(dict)
for c, td, p, fo, ins in f.execute("select code, trade_date, personal, foreign_net, institution from gmo_flow"):
    flow[c][td] = (int(p or 0), int(fo or 0), int(ins or 0))
old_codes = set(flow)
if UNI == "all":
    for p in (B / "nflow").glob("*.json"):
        if p.stem not in flow:
            d = json.loads(p.read_text())
            if d: flow[p.stem] = {k: tuple(v) for k, v in d.items()}
    listed = set(json.loads((B / "all_codes.json").read_text()))
day = {}
for p in (B / "yday").glob("[0-9]*.json"):
    if UNI == "old" and p.stem not in old_codes: continue
    if UNI == "all" and p.stem not in listed and p.stem not in old_codes: continue
    rows = [r for r in json.loads(p.read_text()) if r[1] and r[4] and r[2] and r[3] and r[5]]
    if rows: day[p.stem] = rows
val = collections.defaultdict(list)
for cc, rows in day.items():
    for r in rows: val[r[0]].append((r[4] * r[5], cc))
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
        if p >= 0 or r[4] >= rows[i - 1][4] or fo + ins <= 0: continue
        k = bisect.bisect_left(fd, D); prev = [fl[x][0] for x in fd[max(0, k - 20):k]]
        neg = [-x for x in prev if x < 0]
        if len(prev) < 15 or len(neg) < 5: continue
        av = sum(x[5] for x in rows[i - 20:i]) / 20
        pool.append(dict(c=c, D=D, i=i, mult=-p / (sum(neg) / len(neg)), dret=(r[4] / rows[i - 1][4] - 1) * 100,
                         p20=(r[4] / rows[i - 20][4] - 1) * 100, vr=r[5] / av if av > 0 else 0, rank=rank.get((c, D), 9999)))
def filt(mm=3.0, dm=-2, dmin=-100, ns=3, rc=400):
    a = [s for s in pool if s["mult"] >= mm and dmin <= s["dret"] <= dm and s["rank"] <= rc]
    n = collections.Counter(s["D"] for s in a)
    return [s for s in a if n[s["D"]] >= ns]
OC = {}
def outcome(s, ex):
    key = (s["c"], s["i"], ex)
    if key in OC: return OC[key]
    T, S, N = ex; rows = day[s["c"]]; j0 = s["i"] + 1; e = rows[j0][1] * (1 + SLIP); stop = e * (1 - S / 100) if S else 0; tp = e * (1 + T / 100); res = None
    for j in range(j0, min(len(rows), j0 + N + 1)):
        d, o, h, l, cl = rows[j][:5]
        if j == j0 + N: res = (o * (1 - SLIP), d, "TIME"); break
        if stop and l <= stop: res = ((min(o, stop) if j > j0 else stop) * (1 - SLIP), d, "STOP"); break
        if h >= tp: res = (max(o, tp) if j > j0 else tp, d, "TP"); break
    if res is None: res = (rows[-1][4] * (1 - SLIP), "99999999", "OPEN")
    OC[key] = (e, res[0], res[1], res[2]); return OC[key]
PRIO = {"mult": lambda s: -s["mult"], "vr": lambda s: -s["vr"], "liq": lambda s: s["rank"], "drop": lambda s: s["dret"]}
def account(sig, K, ex, prio, start="20250425", end="20261218", log=None):
    ev = []
    for s in sig:
        if start <= s["D"] <= end: ev.append((day[s["c"]][s["i"] + 1][0], PRIO[prio](s), s["c"], outcome(s, ex)))
    ev.sort(key=lambda x: (x[0], x[1], x[2])); cash = SEED; real = 0.0; pos = []; mon = collections.defaultdict(float)
    def settle(p):
        nonlocal cash, real
        v = p["q"] * p["xp"] * (1 - FEE - TAX); cash += v; pnl = v - p["cost"]; real += pnl
        m = p["xd"][:6] if p["xd"] != "99999999" else "202612"; mon[m] += pnl
        if log is not None: log.append((m, pnl, v / p["cost"] - 1, p["why"], p["c"], p["ed"]))
    for ed, _, c, (e, xp, xd, why) in ev:
        for p in [p for p in pos if p["xd"] < ed]: settle(p); pos.remove(p)
        if len(pos) >= K or any(p["c"] == c for p in pos): continue
        amt = min(cash, (SEED + real) / K); q = int(amt // (e * (1 + FEE)))
        if q <= 0: continue
        cost = q * e * (1 + FEE); cash -= cost; pos.append(dict(c=c, q=q, cost=cost, xp=xp, xd=xd, why=why, ed=ed))
    for p in sorted(pos, key=lambda p: p["xd"]): settle(p)
    return real, mon
def months(a, b):
    out = []; y, m = int(a[:4]), int(a[4:6])
    while f"{y}{m:02d}" <= b: out.append(f"{y}{m:02d}"); m += 1; y += m > 12; m = m - 12 if m > 12 else m
    return out
MS = months("202505", "202612")
CFG = {"A": dict(K=3, ex=(5, 0, 16), prio="mult"), "B": dict(K=2, ex=(8, 15, 10), prio="vr")}
def summary(tag, sig, K, ex, prio, **kw):
    log = []; real, mon = account(sig, K, ex, prio, log=log, **kw); v = [mon.get(m, 0) for m in MS]
    y25 = sum(mon.get(m, 0) for m in MS[:8]); y26 = sum(mon.get(m, 0) for m in MS[8:])
    w = sum(x[1] > 0 for x in log); op = sum(x[3] == "OPEN" for x in log)
    print(f"{tag}: total {real:,.0f} | 2025 {y25:,.0f} | 2026 {y26:,.0f} | trades {len(log)} win {w/max(1,len(log))*100:.0f}% open@end {op} | months>=100k {sum(x>=100000 for x in v)}/20 neg {sum(x<0 for x in v)} | worst trade {min((x[2] for x in log), default=0)*100:.1f}%")
    return real
if __name__ == "__main__":
    print(f"universe {UNI}: codes with flow+price {sum(1 for c in day if c in flow)}, pool {len(pool)}, signals {len(filt())}, slippage {SLIP*100:.2f}%")
    for n, c in CFG.items(): summary(f"수급{n} fixed", filt(), c["K"], c["ex"], c["prio"])
