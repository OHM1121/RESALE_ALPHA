"""2026-12-05 (owner: 'if the entry timing cannot beat the market, use scaled buying and scaled selling so that profit is almost unavoidable; win rate does not matter, the money does').
Spot long-only ladder on the liquid coins with 2 years of hourly Upbit candles (coins that have the full history; survivorship: today's liquid list), each coin has the same capital 1.0 and splits it into K tranches of 1/K:
  ANCHOR: when flat (and the BTC gate is true) the first tranche is bought at the next open P0; the other tranches are resting buy limits at P0 x (1 - s)^i, i = 1..K-1 (filled when the low trades 0.1 % through the level).
  EXIT mode 'avg': everything held is sold when the high reaches the average cost x (1 + t) (then flat, new anchor); mode 'grid': every tranche is sold at ITS OWN buy price x (1 + t) and may be bought again at its level (a classic grid), the anchor moves only when everything is sold.
  STOP: none, or all sold when the low reaches anchor x (1 - X) (then no new anchor for 7 days). A tranche bought in a bar is never sold in the same bar. Cost per side = half of fee 0.10 % + the coin's spread (limit orders at their level).
Equity is marked to the hourly close; the portfolio is the equal-weight mean of the coins. Reported: final result (realised + still-open at the last price), maximum drawdown of the portfolio equity, the worst coin's drawdown, completed sells, share of coins ending positive, buy-and-hold of the same coins for comparison.
Env ARTITRADE_ANALYSIS_WORK = the 2-year dir."""
import os, sys, json, glob, itertools, statistics, collections, datetime as dt, pickle
from multiprocessing import Pool
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana2y")
import edgetest as E
W = E.WORK
THROUGH = 0.001
COOL = 24 * 7
XCOOL = 24


def load():
    coins = {}
    for f in sorted(glob.glob(os.path.join(W, "edge", "60m", "KRW-*.json"))):
        rows = json.load(open(f))
        m = os.path.basename(f)[:-5]
        sp = E.coin_cost(m, -1.0) - 0.10
        if len(rows) >= 18500 and (sp <= 0.30 or m == "KRW-BTC"):
            coins[m] = rows[-18500:]
    return coins


COINS = None
GATE = None
XFLAT = None


def init():
    global COINS, GATE, XFLAT
    COINS = load()
    btc = np.array([r[4] for r in COINS["KRW-BTC"]]); n = len(btc)
    ma50 = np.full(n, np.nan); ma200 = np.full(n, np.nan)
    c = np.cumsum(np.insert(btc, 0, 0.0))
    ma50[1199:] = (c[1200:] - c[:-1200]) / 1200; ma200[4799:] = (c[4800:] - c[:-4800]) / 4800
    full_btc = np.array([r[4] for r in json.load(open(os.path.join(W, "edge", "60m", "KRW-BTC.json")))])
    cf = np.cumsum(np.insert(full_btc, 0, 0.0)); m50 = np.full(len(full_btc), np.nan); m200 = np.full(len(full_btc), np.nan)
    m50[1199:] = (cf[1200:] - cf[:-1200]) / 1200; m200[4799:] = (cf[4800:] - cf[:-4800]) / 4800
    g50 = np.nan_to_num(full_btc > m50, nan=0).astype(bool)[-18500:]; g200 = np.nan_to_num(full_btc > m200, nan=0).astype(bool)[-18500:]
    GATE = {"none": np.ones(18500, bool), "BTC>200d": g200, "BTC>50d": g50}
    XFLAT = {"none": np.zeros(18500, bool), "BTC<200d": ~g200, "BTC<50d": ~g50}


def sim_coin(rows, cost_side, K, s, t, mode, gate, stop, xflat=None):
    n = len(rows)
    cash = 1.0; a = 1.0 / K
    qty = [0.0] * K; bp = [0.0] * K; held = [False] * K; lv = [0.0] * K
    anchor = None; cool_until = -1; sells = 0
    eq = np.empty(n)
    for i in range(n):
        o, h, l, c = rows[i][1], rows[i][2], rows[i][3], rows[i][4]
        bought_now = [False] * K
        if anchor is None and i >= cool_until and i > 0 and gate[i]:
            anchor = o; lv = [anchor * (1 - s / 100.0) ** j for j in range(K)]
            held = [False] * K; qty = [0.0] * K
            # first tranche at the open
            qty[0] = a * (1 - cost_side) / o; bp[0] = o; held[0] = True; cash -= a; bought_now[0] = True
        if anchor is not None and xflat is not None and xflat[i] and any(held):
            for j in range(K):
                if held[j]:
                    cash += qty[j] * o * (1 - cost_side); held[j] = False; qty[j] = 0.0
            anchor = None; cool_until = i + XCOOL
        if anchor is not None:
            anyheld = any(held)
            # stop
            if stop and anyheld and l <= anchor * (1 - stop / 100.0):
                px = min(anchor * (1 - stop / 100.0), o)
                for j in range(K):
                    if held[j]:
                        cash += qty[j] * px * (1 - cost_side); held[j] = False; qty[j] = 0.0
                anchor = None; cool_until = i + COOL
            else:
                # sells (tranches held before this bar)
                if mode == "avg":
                    tot_q = sum(qty[j] for j in range(K) if held[j] and not bought_now[j])
                    if tot_q > 0 and not any(bought_now):
                        cost_tot = sum(qty[j] * bp[j] for j in range(K) if held[j])
                        avgc = cost_tot / sum(qty[j] for j in range(K) if held[j])
                        tgt = avgc * (1 + t / 100.0)
                        if h >= tgt * (1 + THROUGH):
                            for j in range(K):
                                if held[j]:
                                    cash += qty[j] * tgt * (1 - cost_side); held[j] = False; qty[j] = 0.0
                            sells += 1
                else:
                    for j in range(K):
                        if held[j] and not bought_now[j]:
                            tgt = bp[j] * (1 + t / 100.0)
                            if h >= tgt * (1 + THROUGH):
                                cash += qty[j] * tgt * (1 - cost_side); held[j] = False; qty[j] = 0.0; sells += 1
                                bought_now[j] = True        # cannot be bought again in this bar
                # buys
                for j in range(1, K):
                    if not held[j] and not bought_now[j] and l <= lv[j] * (1 - THROUGH) and cash >= a - 1e-12:
                        px = min(lv[j], o)
                        qty[j] = a * (1 - cost_side) / px; bp[j] = px; held[j] = True; cash -= a
                if not any(held):
                    anchor = None
        eq[i] = cash + sum(qty[j] * c for j in range(K) if held[j])
    return eq, sells


def run_combo(args):
    K, s, t, mode, gname, stop, xname = args
    if COINS is None:
        init()
    tot = None; finals = []; dds = []; sells = 0
    for m, rows in COINS.items():
        cost_side = (E.coin_cost(m, -1.0)) / 200.0
        eq, sl = sim_coin(rows, cost_side, K, s, t, mode, GATE[gname], stop, XFLAT[xname])
        tot = eq if tot is None else tot + eq
        finals.append(eq[-1] - 1.0); sells += sl
        peak = np.maximum.accumulate(eq); dds.append(float(((eq - peak) / peak).min()))
    port = tot / len(COINS)
    peak = np.maximum.accumulate(port)
    return dict(args=args, per=[float(f) for f in finals], names=list(COINS), final=100 * (port[-1] - 1), maxdd=100 * float(((port - peak) / peak).min()), worst_coin_dd=100 * min(dds), pos=100 * sum(1 for x in finals if x > 0) / len(finals), sells=sells, port=port[::24].copy())


def main():
    init()
    print("coins %d with the full 2 years: %s" % (len(COINS), ", ".join(m[4:] for m in COINS)))
    bh = np.mean([rows[-1][4] / rows[0][4] - 1 for rows in COINS.values()]) * 100
    print("buy and hold of the same coins (equal weight, no costs): %+.1f %%" % bh)
    grid = list(itertools.product((3, 5, 8), (3, 5, 8), (2, 3, 5, 8), ("avg",), ("none", "BTC>200d", "BTC>50d"), (None,), ("none", "BTC<200d", "BTC<50d")))
    with Pool(max(1, (os.cpu_count() or 2))) as p:
        res = p.map(run_combo, grid, chunksize=2)
    pickle.dump(res, open(os.path.join(W, "capgrid_res.pkl"), "wb"))
    print("combinations %d" % len(res))
    print("   K spacing% take% mode gate     stop forced-exit | final%   maxDD%  worstcoinDD%  coins>0  sells")
    for r in sorted(res, key=lambda r: -r["final"])[:15]:
        K, s, t, mode, g, st, xx = r["args"]
        print("  %2d %5d %5d %-5s %-8s %-4s %-8s | %+7.1f %8.1f %10.1f %8.0f%% %6d" % (K, s, t, mode, g, st, xx, r["final"], r["maxdd"], r["worst_coin_dd"], r["pos"], r["sells"]))
    print("best by final result with portfolio max drawdown better than -20 %:")
    for r in sorted([r for r in res if r["maxdd"] > -20], key=lambda r: -r["final"])[:8]:
        K, s, t, mode, g, st, xx = r["args"]
        print("  %2d %5d %5d %-5s %-8s %-4s %-8s | %+7.1f %8.1f %10.1f %8.0f%% %6d" % (K, s, t, mode, g, st, xx, r["final"], r["maxdd"], r["worst_coin_dd"], r["pos"], r["sells"]))
    print("ingredient means over all combinations (final %):")
    for pos, nm in ((0, "tranches K"), (1, "spacing %"), (2, "take profit %"), (3, "exit mode"), (4, "BTC gate"), (5, "stop %"), (6, "forced exit")):
        agg = collections.defaultdict(list)
        for r in res:
            agg[r["args"][pos]].append(r["final"])
        print("   %-14s %s" % (nm, "  ".join("%s: %+.1f%%" % (k, statistics.mean(v)) for k, v in agg.items())))
    print("share of combinations with a positive final result: %.0f %%; with max drawdown worse than -30 %%: %.0f %%" % (100 * sum(1 for r in res if r["final"] > 0) / len(res), 100 * sum(1 for r in res if r["maxdd"] < -30) / len(res)))


if __name__ == "__main__":
    main()
