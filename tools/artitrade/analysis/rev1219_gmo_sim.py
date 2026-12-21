"""수급매매 (PROJECTGMO V1.1 + live overlays) account simulation with the CURRENT program rules.
Selection = projectgmo.selector.select + scoring.score_candidate (imported, unchanged). Entry D+1 KRX 09:00-15:30: 3-rung ladder 60/25/15 % at the condition price,
-0.5 %, -2 % (condition = D close x (1 + EWY US-session open->close change), tick floored); rung at/above the price fills at once (marketable), cheaper rungs rest.
Exits: resting first TP 20 % at up_tick(entry x (1+tp)); then entry+2 % floor / peak-3 % / TP2 40 % at TP x 1.03 / final trail max(TP, peak-5 %); D+16 open; no stop.
Account: seed 2,000,000 won, 3 slots, per-stock limit = (seed + realised) / 3 (compounding), fee 0.015 %, tax 0.2 %, marketable fills 0.05 % slippage, resting limits none.
mode 'min' = 5-minute KRX bars (path O-L-H-C up bar / O-H-L-C down bar), mode 'day' = daily bars with WORST (low first) and BEST (high first) ordering."""
import sqlite3, sys, json, math, collections, datetime as dt, pathlib, bisect
sys.path.insert(0, sys.argv[3])
from projectgmo.selector import DSignal, select
from projectgmo.scoring import score_candidate
from projectgmo.prices import down_tick, up_tick
STOCK = sys.argv[1]; KDAY = pathlib.Path(sys.argv[2])
FEE, TAX, SLIP = 0.00015, 0.002, 0.0005
f = sqlite3.connect("file:" + STOCK + "/PROJECTGMO_V1.0_research.sqlite3?mode=ro", uri=True, timeout=30)
flow = collections.defaultdict(dict)
for c, td, p, fo, ins in f.execute("select code, trade_date, personal, foreign_net, institution from gmo_flow"):
    flow[c][td] = (int(p or 0), int(fo or 0), int(ins or 0))
day = {}
for p in KDAY.glob("[0-9]*.json"):
    rows = [r for r in json.loads(p.read_text()) if r[1] and r[4]]
    if rows: day[p.stem] = rows                      # [date, o, h, l, c, v]
ewy = {}
for t, o, c in json.loads((KDAY / "EWY.json").read_text()):
    d = (dt.datetime.fromtimestamp(t, dt.UTC) - dt.timedelta(hours=5)).strftime("%Y%m%d"); ewy[d] = (c / o - 1) * 100
RANKCUT = 400
_rank = {}
def rank_of(c, D):
    if not _rank:
        val = collections.defaultdict(list)
        for cc, rows in day.items():
            for r in rows: val[r[0]].append((r[4] * (r[5] or 0), cc))
        for d, lst in val.items():
            for k, (v, cc) in enumerate(sorted(lst, reverse=True), 1): _rank[(cc, d)] = k
    return _rank.get((c, D), 9999)
def signals():
    out = []
    for c, rows in day.items():
        fl = flow.get(c)
        if not fl: continue
        dates = [r[0] for r in rows]; fd = sorted(fl)
        for i, r in enumerate(rows):
            D = r[0]
            if D not in fl or i < 21 or i + 1 >= len(rows) or rank_of(c, D) > RANKCUT: continue
            k = bisect.bisect_left(fd, D); prev = [fl[x][0] for x in fd[max(0, k - 20):k]]
            if len(prev) < 15: continue
            p, fo, ins = fl[D]
            sig = DSignal(c, c, f"{D[:4]}-{D[4:6]}-{D[6:]}", f"{rows[i+1][0][:4]}-{rows[i+1][0][4:6]}-{rows[i+1][0][6:]}", rows[i-1][4], r[4], rows[i-5][4], rows[i-20][4],
                          p, fo, ins, prev, "LONG", "KOSPI")
            s = select(sig)
            if not s.accepted: continue
            vr = r[5] / (sum(x[5] for x in rows[i-20:i]) / 20) if sum(x[5] for x in rows[i-20:i]) > 0 else None
            sc = score_candidate(s.personal_sell_multiple, vr, 100 * (r[4] / rows[i-1][4] - 1))
            out.append(dict(code=c, D=D, i=i, close=r[4], score=sc.total, tp=sc.first_profit_pct, mult=s.personal_sell_multiple))
    return out
mins = {}
def load_min(codes):
    a = sqlite3.connect("file:" + STOCK + "/all_venue_bars_v0440.sqlite3?mode=ro", uri=True, timeout=30)
    for c in codes:
        b = collections.defaultdict(list)
        for ts, o, h, l, cl in a.execute("select ts, open, high, low, close from bars_all where code=? and frame='5m' order by ts", (c,)):
            if "0900" <= ts[8:12] < "1530" and o and h and l and cl: b[ts[:8]].append((float(o), float(h), float(l), float(cl)))
        mins[c] = b
def path_points(c, d, mode):
    if mode == "min":
        out = []
        for o, h, l, cl in mins[c].get(d, []):
            out += [o, l, h, cl] if cl >= o else [o, h, l, cl]
        return out
    r = day[c][[x[0] for x in day[c]].index(d)]
    return [r[1], r[3], r[2], r[4]] if mode == "worst" else [r[1], r[2], r[3], r[4]]
def run(mode, start, end):
    sig = [s for s in signals() if start <= s["D"] <= end]
    if mode == "min":
        load_min({s["code"] for s in sig})
        sig = [s for s in sig if day[s["code"]][s["i"] + 1][0] in mins[s["code"]]]
    bydate = collections.defaultdict(list)
    for s in sig: bydate[day[s["code"]][s["i"] + 1][0]].append(s)
    alld = sorted({r[0] for rows in day.values() for r in rows if start <= r[0] <= "20261219"})
    cash = 2000000.0; realised = 0.0; pos = {}; trades = []
    for d in alld:
        # new entries of this D+1
        for s in sorted(bydate.get(d, []), key=lambda s: (-s["score"], -s["mult"])):
            if len(pos) >= 3 or s["code"] in pos: continue
            ch = ewy.get(s["D"])
            cond = down_tick(s["close"] * (1 + ch / 100)) if ch is not None else s["close"] - 1
            per = min(cash, (2000000.0 + realised) / 3)
            rungs = [(down_tick(cond * (1 - x)), fr) for x, fr in ((0, .60), (.005, .25), (.02, .15))]
            pts = path_points(s["code"], d, mode)
            if not pts: continue
            qty = 0; cost = 0.0; first = None
            for price, fr in rungs:
                q = int(per * fr // (price * (1 + FEE)))
                if q <= 0: continue
                if pts[0] <= price: px = pts[0] * (1 + SLIP); hit = 0
                else:
                    hit = next((j for j, x in enumerate(pts) if x <= price), None)
                    if hit is None: continue
                    px = price
                qty += q; cost += q * px * (1 + FEE); first = hit if first is None else min(first, hit)
            if not qty: continue
            cash -= cost; e = cost / qty / (1 + FEE)
            pos[s["code"]] = dict(code=s["code"], qty=qty, total=qty, entry=e, cost=cost, tp=s["tp"], stage="N", peak=0.0, k=0, d0=d, D=s["D"],
                                  proceeds=0.0, start=first + 1, sold2=0)
        # walk every held position through the day
        for c in list(pos):
            p = pos[c]
            if d != p["d0"]: p["k"] += 1; p["start"] = 0
            if c not in day or d not in [x[0] for x in day[c][-400:]]: continue
            pts = path_points(c, d, mode) if (mode != "min" or d in mins.get(c, {})) else path_points(c, d, "worst")
            if not pts: continue
            def sell(q, px, why):
                nonlocal cash
                q = min(q, p["qty"]); v = q * px * (1 - FEE - TAX); cash_add = v
                p["qty"] -= q; p["proceeds"] += v; cash += cash_add
                if p["qty"] == 0:
                    trades.append(dict(code=c, D=p["D"], d0=p["d0"], d1=d, pnl=p["proceeds"] - p["cost"], pct=(p["proceeds"] / p["cost"] - 1) * 100, why=why, tp=p["tp"]))
            if p["k"] + 1 >= 16:
                sell(p["qty"], pts[0] * (1 - SLIP), "D+16"); 
            else:
                tpx = up_tick(p["entry"] * (1 + p["tp"]))
                for x in pts[p["start"]:]:
                    if p["qty"] == 0: break
                    if p["stage"] == "N":
                        if x >= tpx:
                            q = min(p["qty"], max(1, math.floor(p["total"] * 0.2))); p["peak"] = max(tpx, x); sell(q, tpx, "TP1"); p["stage"] = "P"
                        continue
                    p["peak"] = max(p["peak"], x)
                    if p["stage"] == "P":
                        if x <= p["entry"] * 1.02: sell(p["qty"], x * (1 - SLIP), "FLOOR+2")
                        elif x <= p["peak"] * 0.97: sell(p["qty"], x * (1 - SLIP), "PEAK-3")
                        elif x >= tpx * 1.03:
                            q = min(p["qty"], max(1, math.floor(p["total"] * 0.4))); sell(q, x * (1 - SLIP), "TP2"); p["stage"] = "T"
                    elif p["stage"] == "T":
                        if x <= max(p["entry"] * (1 + p["tp"]), p["peak"] * 0.95): sell(p["qty"], x * (1 - SLIP), "TRAIL")
            if p["qty"] == 0:
                realised += p["proceeds"] - p["cost"]; del pos[c]
    openv = sum(p["proceeds"] + p["qty"] * day[p["code"]][-1][4] * (1 - FEE - TAX) - p["cost"] for p in pos.values())
    return trades, realised, openv, len(sig)
if __name__ == "__main__":
    for mode, s, e in (("min", "20260925", "20261218"), ("worst", "20260925", "20261218"), ("best", "20260925", "20261218"), ("worst", "20250430", "20261218"), ("best", "20250430", "20261218")):
        tr, real, ov, ns = run(mode, s, e)
        w = sum(t["pnl"] > 0 for t in tr)
        mm = collections.defaultdict(float)
        for t in tr: mm[t["d1"][:6]] += t["pnl"]
        print(f"[{mode} {s}-{e}] signals {ns} trades {len(tr)} win {w} ({w/max(1,len(tr))*100:.0f}%) realised {real:,.0f} won open {ov:,.0f} won worst {min([t['pct'] for t in tr] or [0]):.1f}% "
              f"losing months {sum(v<0 for v in mm.values())}/{len(mm)} exits {dict(collections.Counter(t['why'] for t in tr))}")
        if mode == "min" or (mode == "worst" and s < "2026"): print("   months", {k: round(v) for k, v in sorted(mm.items())})
        if mode == "min": print("   trades", [(t["code"], t["d0"][4:], t["d1"][4:], round(t["pct"], 1), t["why"]) for t in tr])
