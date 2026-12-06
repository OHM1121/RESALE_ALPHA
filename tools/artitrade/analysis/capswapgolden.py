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
    # 1.3.7 candidate 6 (long in a bear panic): RSI(2) < 10, regime NOT up, >= 6 coins down >= 5 %, buy limit 8 % below, exit close > MA5 or the 3rd day (capproof.engine hold = 3), no coin listed < 90 days at the signal
    fl = []
    for m, pc in W.coins.items():
        pc["dn"] = np.array([(not reg[int(d)]) if int(d) in reg else False for d in pc["dd"]])
        ent = (pc["rsi"] < 10) & ~np.isnan(pc["rsi"]) & pc["dn"] & (pc["cnt"] >= 6)
        cand = np.flatnonzero(ent)
        if len(cand):
            for t in P.engine(pc["dd"], pc["o"], pc["h"], pc["l"], pc["c"], pc["cost"], cand, pc["ex"]["ma5"], 8, hold=3):
                if t["t0"] >= (DAY0 + 91) * 86400:
                    fl.append(dict(t, m=m, side="FLUSH"))
    return lg, sh, fl


def sim_one_coin_at_a_time(trades, first, last, wd=0.20, refill=True, per_day=5):
    """capwdtrade.sim mode D with the program's rules (1.3.8): 20 % of a positive month into the savings, a net-loss month made good from the savings, and 'one position per coin' (the research sim has none)."""
    import collections
    from capwdtrade import SEED, ym, month_end
    cash = float(SEED); invested = 0.0; openp = []; perday = collections.Counter(); taken = []; pool = 0.0
    mpnl = collections.defaultdict(float); log = collections.OrderedDict(); cur = first; base = float(SEED); coin = lambda x: x["m"].replace("KRW-", "")

    def settle(upto):
        nonlocal cash, invested, openp
        keep = []
        for o in sorted(openp, key=lambda o: o["t1"]):
            if o["t1"] <= upto:
                cash += o["size"] + o["pnl"]; invested -= o["size"]; mpnl[ym(o["t1"])] += o["pnl"]
            else:
                keep.append(o)
        openp = keep

    def close_month(key):
        nonlocal cash, pool, base
        settle(month_end(*key) - 1)
        P_ = mpnl[key]
        if P_ > 0:
            out = wd * P_; cash -= out; pool += out
        elif P_ < 0 and refill:
            back = min(pool, -P_); cash += back; pool -= back
        base = cash + invested
        log[key] = (P_, base, pool)

    def advance(t):
        nonlocal cur
        while month_end(*cur) <= t and cur <= last:
            close_month(cur); y, m = cur; cur = (y + 1, 1) if m == 12 else (y, m + 1)

    for x in trades:
        advance(x["t0"]); settle(x["t0"])
        if len(openp) >= 5 or perday[x["t0"] // 86400] >= per_day or any(coin(o) == coin(x) for o in openp):
            continue
        size = min(0.2 * (cash + invested), cash)
        if size <= 0:
            continue
        cash -= size; invested += size; perday[x["t0"] // 86400] += 1
        o = dict(x, size=size, pnl=size * x["r"] / 100.0); openp.append(o); taken.append(o)
    advance(month_end(*last) + 1); settle(10 ** 12)
    return taken, log, cash + pool, pool, cash


def main():
    for seed in range(1, 200):
        rows = synth(seed)
        lg, sh, fl = research(rows)
        if len(lg) >= 8 and len(sh) >= 8 and len(fl) >= 8:
            break
    trades = sorted(lg + sh, key=lambda x: x["t0"])
    print("seed", seed, "long", len(lg), "short", len(sh), "flush", len(fl))
    sa, la, ta, pa, ca = sim_one_coin_at_a_time(sorted(lg + sh + fl, key=lambda x: x["t0"]), (2024, 2), (2025, 3))
    taken, log, total, pool, cash = sim_one_coin_at_a_time(trades, (2024, 2), (2025, 3))
    ent = cl = None
    gold = {"seed": seed, "day0": DAY0, "rows": rows,
            "long": [dict(m=x["m"], t0=x["t0"], t1=x["t1"], r=round(x["r"], 8)) for x in lg], "short": [dict(m=x["m"], t0=x["t0"], t1=x["t1"], r=round(x["r"], 8)) for x in sh],
            "flush": [dict(m=x["m"], t0=x["t0"], t1=x["t1"], r=round(x["r"], 8)) for x in fl],
            "account_a": {"total": round(ta, 4), "pool": round(pa, 4), "cash": round(ca, 4), "taken": len(sa), "taken_flush": sum(1 for o in sa if o.get("side") == "FLUSH"),
                          "months": [[k[0], k[1], round(v[0], 4), round(v[1], 4), round(v[2], 4)] for k, v in la.items()]},
            "account": {"total": round(total, 4), "pool": round(pool, 4), "cash": round(cash, 4), "taken": len(taken),
                        "months": [[k[0], k[1], round(v[0], 4), round(v[1], 4), round(v[2], 4)] for k, v in log.items()]}}
    json.dump(gold, open(OUT, "w"), separators=(",", ":"))
    print(os.path.getsize(OUT), "bytes", "total", round(total), "taken", len(taken))


if __name__ == "__main__":
    main()
