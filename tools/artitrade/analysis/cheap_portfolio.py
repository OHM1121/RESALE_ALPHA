"""2026-12-12 (owner free hand: build a strategy that beats every adopted one). Portfolio simulation of the cheap-market long (section 7 rule) with REAL execution order:
signal at the daily close (UTC day = 09:00 KST) -> market buy at the NEXT day's open (+slippage) -> exit +T1 touch then trail X from the peak, or D-day time stop at the close.
Account: seed S won, each trade = SIZE of the seed, at most MAXP open, at most NEWD new per day (strongest first), no leverage, fixed seed (no compounding), fee 0.05 %/side.
Usage: cheap_portfolio.py <daily_all json> <out json> [seed size maxp newd T1 X D slip liq d5 K t3]"""
import json, sys, os, numpy as np, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cheap_tune as ct

FEE = 0.0005


def run(data, F, seed=5e6, size=.25, maxp=4, newd=2, T1=.07, X=.02, D=30, slip=.005, liq=1e9, d5=-.20, K=3, t3=.70, rank="f3", lim=0.0, thru=0.0, comp=False, extra=None, lo="2021-01-01", hi="2027-01-01"):
    sig = {}
    for m, rows in data.items():
        f = F[m]
        s = (f["f1"] >= .98).astype(int) + (f["f2"] <= .65) + (f["f3"] <= t3) + (f["f4"] <= .1) + ((f["f5v"] >= 4.0) & (f["f5r"] <= 30))
        mk = (s >= K) & (f["d5"] <= d5) & (f["val"] >= liq)
        if extra is not None: mk = mk & extra(f)
        for i in np.nonzero(mk)[0]:
            if i + 1 < len(rows): sig.setdefault(rows[i + 1][0], []).append(((-float(f["val"][i]) if rank == "val" else float(f[rank][i])), m, int(i + 1)))
    idx = {m: {r[0]: k for k, r in enumerate(rows)} for m, rows in data.items()}
    dates = sorted({r[0] for rows in data.values() for r in rows if lo <= r[0] < hi})
    cash = seed; pos = {}; trades = []; eq = []
    for d in dates:
        for m in list(pos):                                    # exits first
            p = pos[m]; k = idx[m].get(d)
            if k is None: continue
            rows = data[m]; o, h, l, c = rows[k][1], rows[k][2], rows[k][3], rows[k][4]; px = None; why = None; p["days"] += 1
            if p["peak"] is not None:
                lvl = p["peak"] * (1 - X)
                if l <= lvl: px, why = min(o, lvl) * (1 - slip), "trail"
                else: p["peak"] = max(p["peak"], h)
            elif h >= p["e"] * (1 + T1): p["peak"] = h
            elif D is not None and p["days"] >= D: px, why = c * (1 - slip), "time"
            if px is not None:
                gross = p["qty"] * px; cash += gross * (1 - FEE); trades.append({"m": m, "in": p["d"], "out": d, "ret": gross * (1 - FEE) / p["cost"] - 1, "pnl": gross * (1 - FEE) - p["cost"], "why": why}); del pos[m]
        for f3, m, k in sorted(sig.get(d, []))[:newd]:         # entries at today's open
            if m in pos or len(pos) >= maxp: continue
            o_, l_ = data[m][k][1], data[m][k][3]
            if lim > 0:
                lvl = o_ * (1 - lim)
                if l_ > lvl * (1 - thru): continue                           # resting buy not filled today
                o_ = min(o_, lvl)
            e = o_ * (1 + slip); cost = (eq[-1][1] if comp and eq else seed) * size
            if cash < cost: continue
            cash -= cost; pos[m] = {"e": e, "qty": cost * (1 - FEE) / e, "cost": cost, "peak": None, "days": 0, "d": d}
        mtm = cash
        for m, p in pos.items():
            k = idx[m].get(d)
            mtm += p["qty"] * (data[m][k][4] if k is not None else p["e"])
        eq.append((d, mtm))
    for m, p in pos.items(): trades.append({"m": m, "in": p["d"], "out": "open", "ret": 0.0, "pnl": 0.0, "why": "open", "open_mtm": eq[-1][1] - cash})
    return trades, eq


def report(trades, eq, seed, lo, hi):
    mo = {}; prev = seed
    byd = dict(eq); months = sorted({d[:7] for d in byd})
    last_by_month = {}
    for d, v in eq: last_by_month[d[:7]] = v
    pm = []; p0 = seed
    for mth in months:
        pm.append(last_by_month[mth] - p0); p0 = last_by_month[mth]
    peak = seed; mdd = 0
    for d, v in eq: peak = max(peak, v); mdd = min(mdd, (v - peak) / peak)
    closed = [t for t in trades if t["why"] != "open"]
    return {"window": [lo, hi], "final_equity": round(eq[-1][1]), "net_won": round(eq[-1][1] - seed), "return_pct": round(100 * (eq[-1][1] / seed - 1), 1), "months": len(months), "losing_months": sum(x < 0 for x in pm),
            "max_drop_pct": round(100 * mdd, 1), "trades": len(closed), "win_pct": round(100 * sum(t["ret"] > 0 for t in closed) / max(1, len(closed)), 1), "worst_trade_pct": round(100 * min([t["ret"] for t in closed] or [0]), 1),
            "open_positions": sum(t["why"] == "open" for t in trades)}


def main():
    raw = json.load(open(sys.argv[1])); data = {m: r for m, r in raw.items() if len(r) >= 500}; F = {m: ct.features(r) for m, r in data.items()}
    for m, rows in data.items(): F[m]["val"] = np.array([r[6] for r in rows])
    out = {}
    for lo, hi in (("2024-01-01", "2026-12-01"), ("2021-01-01", "2024-01-01"), ("2025-01-01", "2026-01-01"), ("2026-01-01", "2026-12-01")):
        tr, eq = run(data, F, lo=lo, hi=hi); out["%s..%s" % (lo, hi)] = report(tr, eq, 5e6, lo, hi); print(lo, hi, json.dumps(out["%s..%s" % (lo, hi)], ensure_ascii=False), flush=True)
    json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__": main()
