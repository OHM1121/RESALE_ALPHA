"""2026-12-12 (owner: medium-term strategy, not ultra-short, not long-term; must beat the earlier cheap-market result). Daily-bar trend breakout with a BTC regime filter and an ATR chandelier exit,
capital-limited portfolio (seed 5,000,000원 fixed, size x seed per trade, max open, max new per day), signal at the daily close -> market buy at the NEXT open (+slip), fee 0.05 %/side.
Usage: mid_trend.py <daily_all json> <out json>"""
import json, sys, itertools, numpy as np, pandas as pd

FEE = 0.0005


def prep(raw, minbars=300):
    data = {}
    for m, rows in raw.items():
        if len(rows) < minbars: continue
        df = pd.DataFrame(rows, columns=["d", "o", "h", "l", "c", "v", "val"]).set_index("d"); pc = df.c.shift(1)
        tr = pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1); df["atr"] = tr.rolling(14).mean(); df["rs30"] = df.c / df.c.shift(30) - 1; df["rs10"] = df.c / df.c.shift(10) - 1
        for n in (20, 40, 60): df["hh%d" % n] = df.h.shift(1).rolling(n).max()
        df["ma50"] = df.c.rolling(50).mean(); data[m] = df
    return data


def run(data, N=40, k=3.0, size=.125, maxp=8, newd=3, rank="rs30", slip=.003, liq=1e9, D=None, seed=5e6, lo="2024-01-01", hi="2026-12-01", regime=True, upk=0.0, cond=None, ret_tr=False):
    b = data["KRW-BTC"]; breg = (b.c > b.ma50)
    sig = {}
    for m, df in data.items():
        ok = ((df.c > df["hh%d" % N]) & (df.c > df.ma50) if cond is None else cond(df)) & (df.val >= liq) & df.atr.notna()
        if regime: ok = ok & breg.reindex(df.index).fillna(False)
        key = df.val if rank == "val" else df[rank]
        nxt = df.index.to_series().shift(-1)
        for d in df.index[ok.values]:
            nd = nxt.loc[d]
            if isinstance(nd, str): sig.setdefault(nd, []).append((-float(key.loc[d]), m, float(df.atr.loc[d])))
    dates = sorted({d for df in data.values() for d in df.index if lo <= d < hi}); cash = seed; pos = {}; trades = []; eq = []
    for d in dates:
        for m in list(pos):
            p = pos[m]; df = data[m]
            if d not in df.index: continue
            r = df.loc[d]; o, h, l, c = r.o, r.h, r.l, r.c; p["days"] += 1; px = None
            if l <= p["stop"]: px, why = min(o, p["stop"]) * (1 - slip), "stop"
            elif D is not None and p["days"] >= D: px, why = c * (1 - slip), "time"
            else:
                p["hh"] = max(p["hh"], h); p["stop"] = max(p["stop"], p["hh"] - k * p["atr"])
            if px is not None:
                g = p["qty"] * px * (1 - FEE); cash += g; trades.append({"ret": g / p["cost"] - 1, "pnl": g - p["cost"], "days": p["days"], "m": m, "why": why, "in": p["d0"], "out": d}); del pos[m]
        for key, m, atr in sorted(sig.get(d, []))[:newd]:
            if m in pos or len(pos) >= maxp: continue
            df = data[m]
            if d not in df.index: continue
            cost = seed * size
            if cash < cost: continue
            e = float(df.loc[d].o) * (1 + slip); cash -= cost; pos[m] = {"qty": cost * (1 - FEE) / e, "cost": cost, "atr": atr, "hh": e, "stop": e - k * atr, "days": 0, "d0": d}
            if float(df.loc[d].l) <= pos[m]["stop"]:
                px = min(float(df.loc[d].o), pos[m]["stop"]) * (1 - slip); g = pos[m]["qty"] * px * (1 - FEE); cash += g; trades.append({"ret": g / cost - 1, "pnl": g - cost, "days": 0, "m": m, "why": "stop", "in": d, "out": d}); del pos[m]
        mtm = cash + sum(p["qty"] * (float(data[m].c.get(d, np.nan)) if d in data[m].index else p["cost"] / p["qty"]) for m, p in pos.items()); eq.append((d, mtm))
    last = {}
    for d, v in eq: last[d[:7]] = v
    p0 = seed; pm = []
    for mth in sorted(last): pm.append(last[mth] - p0); p0 = last[mth]
    peak = seed; mdd = 0
    for d, v in eq: peak = max(peak, v); mdd = min(mdd, (v - peak) / peak)
    res = {"net_won": round(eq[-1][1] - seed), "return_pct": round(100 * (eq[-1][1] / seed - 1), 1), "months": len(last), "losing_months": sum(x < 0 for x in pm), "max_drop_pct": round(100 * mdd, 1), "trades": len(trades),
            "win_pct": round(100 * sum(t["ret"] > 0 for t in trades) / max(1, len(trades)), 1), "worst_pct": round(100 * min([t["ret"] for t in trades] or [0]), 1), "avg_days": round(float(np.mean([t["days"] for t in trades] or [0])), 1), "open": len(pos)}
    return (res, trades, eq) if ret_tr else res


def main():
    data = prep(json.load(open(sys.argv[1]))); res = []
    for N, k, (size, maxp), rank, D in itertools.product((20, 40, 60), (2.0, 3.0, 4.0), ((.125, 8), (.2, 5), (.1, 10)), ("rs30", "val"), (None, 60)):
        kw = dict(N=N, k=k, size=size, maxp=maxp, rank=rank, D=D)
        a = run(data, lo="2021-01-01", hi="2024-01-01", **kw); b = run(data, **kw); res.append((kw, a, b)); print(kw, "train", a["return_pct"], a["max_drop_pct"], "| test", b["return_pct"], b["losing_months"], b["max_drop_pct"], b["trades"], b["avg_days"], flush=True)
    json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False)


if __name__ == "__main__": main()
