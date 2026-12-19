"""수급매매: same signals / ladder entry / slots / compounding as gmo_sim.py, simpler exits that daily candles CAN order: (B) hold to the D+16 open;
(C) one resting sale of everything at +T % (fills at the target), else the D+16 open. Daily KRX prices 2025-05 .. 2026-12."""
import runpy, sys, collections, math
sys.argv = ["x"] + sys.argv[1:]
g = runpy.run_path("scripts/gmo_sim.py", run_name="lib")
from projectgmo.prices import down_tick, up_tick
FEE, TAX, SLIP = 0.00015, 0.002, 0.0005
day = g["day"]; ewy = g["ewy"]
sig = [s for s in g["signals"]() if s["D"] >= "20250430"]
def run(T):
    by = collections.defaultdict(list)
    for s in sig: by[day[s["code"]][s["i"] + 1][0]].append(s)
    dates = sorted({r[0] for rows in day.values() for r in rows if r[0] >= "20250430"})
    cash = 2000000.0; real = 0.0; pos = {}; tr = []
    for d in dates:
        for c in list(pos):
            p = pos[c]; rows = day[c]; j = p["j"]; p["j"] += 1
            if j >= len(rows): continue
            r = rows[j]
            out = None
            if j - p["j0"] >= 15: out = (r[1] * (1 - SLIP), "D+16")
            elif T and j > p["j0"] and r[2] >= p["tp"]: out = (max(p["tp"], r[1]) if r[1] >= p["tp"] else p["tp"], "TP")
            elif T and j == p["j0"] and p["open_fill"] and r[2] >= p["tp"]: out = (p["tp"], "TP")
            if out:
                v = p["q"] * out[0] * (1 - FEE - TAX); cash += v; real += v - p["cost"]
                tr.append(dict(pnl=v - p["cost"], pct=(v / p["cost"] - 1) * 100, why=out[1], d=d)); del pos[c]
        for s in sorted(by.get(d, []), key=lambda s: (-s["score"], -s["mult"])):
            if len(pos) >= 3 or s["code"] in pos: continue
            ch = ewy.get(s["D"]); cond = down_tick(s["close"] * (1 + ch / 100)) if ch is not None else s["close"] - 1
            j0 = s["i"] + 1; r = day[s["code"]][j0]; per = min(cash, (2000000.0 + real) / 3)
            q = 0; cost = 0.0; of = False
            for x, fr in ((0, .60), (.005, .25), (.02, .15)):
                price = down_tick(cond * (1 - x)); n = int(per * fr // (price * (1 + FEE)))
                if n <= 0: continue
                if r[1] <= price: px = r[1] * (1 + SLIP); of = True
                elif r[3] <= price: px = price
                else: continue
                q += n; cost += n * px * (1 + FEE)
            if not q: continue
            e = cost / q / (1 + FEE); cash -= cost
            pos[s["code"]] = dict(q=q, cost=cost, j0=j0, j=j0, tp=up_tick(e * (1 + T / 100)) if T else 0, open_fill=of)
    ov = sum(p["q"] * day[c][-1][4] * (1 - FEE - TAX) - p["cost"] for c, p in pos.items())
    y = collections.defaultdict(float)
    for t in tr: y[t["d"][:4]] += t["pnl"]
    w = sum(t["pnl"] > 0 for t in tr); q4 = sum(t["pnl"] for t in tr if t["d"] >= "20261001")
    print(f"{'hold to D+16' if not T else f'all at +{T}% else D+16'}: trades {len(tr)} win {w/len(tr)*100:.0f}% realised {real:,.0f} won open {ov:,.0f} won years { {k: round(v) for k, v in y.items()} } worst {min(t["pct"] for t in tr):.1f}% Oct-Dec {q4:,.0f} won")
for T in (4,): run(T)
