"""2026-12-06 (building the swapping strategy into the program, 1.3.3): makes the golden fixture of ARTITRADE_ANDROID/ui_tests/swap_golden_v133.json.
Synthetic daily candles (a market factor so that many coins fall / rise together, BTC in 50-day regimes) are run through the RESEARCH engine (capproof.World.run(C4) for the long sleeve, capproof1.eng for the short sleeve,
capwdtrade.sim mode D = 30 % of a positive month withdrawn at the month end, entry size = 1/5 of the account at the moment of the entry, for the account) and the results are stored with the candles; the program test replays the candles through swap_engine_v133 and must give the same trades and the same account.
Usage: ARTITRADE_ANALYSIS_WORK=/tmp/claude-0/ana3y python3 -I capswapgolden.py"""
import os, sys, json, random, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import numpy as np, pandas as pd
import capproof as P, capproof1 as P1, capwithdraw as WD, capcompound as C, capwdtrade as W2

COINS = ["BTC", "ETH", "XRP", "ADA", "SOL", "DOT", "LINK", "LTC"]
DAYS = 480
DAY0 = 19800                                       # a UTC day number (2024-02-27)
OUT = os.path.join(HERE, "..", "..", "..", "ARTITRADE_ANDROID", "ui_tests", "swap_golden_v133.json")


def synth(seed):
    rng = random.Random(seed)
    mk = [0.0] * DAYS; reg = 1; again = 0.0
    for d in range(DAYS):
        if d % 90 == 0 and d:
            reg = -reg
        shock = rng.gauss(0, 0.010) + 0.006 * reg
        if again:
            shock += again; again = 0.0
        elif rng.random() < 0.10:
            big = rng.choice((-1, 1)) * rng.uniform(0.05, 0.10)
            shock += big
            if rng.random() < 0.5:
                again = big * 0.8
        mk[d] = shock
    rows = {}
    for k, name in enumerate(COINS):
        p = 100.0 * (k + 1); beta = 0.7 if name == "BTC" else 1.0 + 0.1 * (k % 3); out = []
        for d in range(DAYS):
            r = beta * mk[d] + rng.gauss(0, 0.02 if name != "BTC" else 0.012)
            o = p * (1 + rng.gauss(0, 0.004)); c = max(o * (1 + r), 0.01)
            h = max(o, c) * (1 + abs(rng.gauss(0, 0.012))); l = min(o, c) * (1 - abs(rng.gauss(0, 0.012)))
            out.append([DAY0 + d, round(o, 4), round(h, 4), round(l, 4), round(c, 4)]); p = c
        rows[name] = out
    return rows


def frames(rows, funding=False):
    ad, perp = {}, {}
    for name, rr in rows.items():
        D = pd.DataFrame({"d": [r[0] for r in rr], "o": [r[1] for r in rr], "h": [r[2] for r in rr], "l": [r[3] for r in rr], "c": [r[4] for r in rr], "v": 1.0, "k": 24})
        ad["KRW-" + name] = (D.copy(), 0.40)
        perp[name] = (D.copy(), [], [])
    return ad, perp


def research(rows):
    ad, perp = frames(rows)
    k = ad["KRW-BTC"][0].set_index("d")["c"]; kma = k.rolling(50).mean()
    reg = {int(d): bool(k[d] > kma[d]) for d in k.index if not np.isnan(kma[d])}
    W = P.World(ad); W.up = reg
    for m, pc in W.coins.items():
        pc["up"] = np.array([reg.get(int(d), False) for d in pc["dd"]])
    lg = [dict(x, side="롱") for x in W.run(P.R.C4 if hasattr(P, "R") else C.R.C4)]
    Pp = P1.prepare(perp)
    for coin, pc in Pp.items():
        pc["ok"]["BTC<50d"] = np.array([(not reg[int(d)]) if int(d) in reg else False for d in pc["dd"]])
    thr, trend, bn, brd, lim, stop = P1.KEY_S1; sh = []
    for coin, pc in Pp.items():
        ent = (pc["rsi"] > thr) & ~np.isnan(pc["rsi"])
        sh += [dict(x, side="숏", m=coin) for x in P1.eng(pc, ent, pc["ok"][bn] & pc["brd"], lim, stop)]
    return lg, sh


def main():
    for seed in range(1, 200):
        rows = synth(seed)
        lg, sh = research(rows)
        if len(lg) >= 8 and len(sh) >= 8:
            break
    trades = sorted(lg + sh, key=lambda x: x["t0"])
    print("seed", seed, "long", len(lg), "short", len(sh))
    taken, log, total, pool, cash, ent, cl = W2.sim(trades, "D", first=(2024, 2), last=(2025, 3))
    gold = {"seed": seed, "day0": DAY0, "rows": rows,
            "long": [dict(m=x["m"], t0=x["t0"], t1=x["t1"], r=round(x["r"], 8)) for x in lg], "short": [dict(m=x["m"], t0=x["t0"], t1=x["t1"], r=round(x["r"], 8)) for x in sh],
            "account": {"total": round(total, 4), "pool": round(pool, 4), "cash": round(cash, 4), "taken": len(taken),
                        "months": [[k[0], k[1], round(v[0], 4), round(v[1], 4), round(v[2], 4)] for k, v in log.items()]}}
    json.dump(gold, open(OUT, "w"), separators=(",", ":"))
    print(os.path.getsize(OUT), "bytes", "total", round(total), "taken", len(taken))


if __name__ == "__main__":
    main()
