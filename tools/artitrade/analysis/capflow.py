"""2026-12-05 (owner: build the coin strategy on the ROOT CAUSE of why 수급매매 wins). capsupply.py used volume only. Here the stock rule is translated with REAL buy / sell flow:
Binance spot 1-h klines carry the taker-buy volume, so per day we know how much was SOLD by aggressive sellers (taker sell = quote volume - taker buy) and BOUGHT by aggressive buyers. The stock rule (projectgmo/selector.py):
D closes DOWN; individuals net-SELL >= 2.5x their normal net selling (mean of the previous net-sell days, >= 5 of them); foreign AND institution are net BUYERS (they absorb it). Coin translation:
  D closes DOWN (Upbit 09:00-09:00 day); NET TAKER SELL = taker sell - taker buy > 0 and >= M x the mean of the previous 20 days' positive net taker selling (>= 5 such days) = 'the weak hands dumped abnormally';
  ABSORBED = (a) the close sits in the upper part of the day's range (loc) and / or (b) the buyers took over late: net taker flow of the LAST 6 hours of D >= 0 (aggressive buyers absorbing the last selling) -> 'strong hands on the other side'.
Entry D+1 limit d % below the D close (fills within 24 h or no trade), target +5 %, stop 8 %, hold <= 16 days, Upbit hourly path, net of cost. Env ARTITRADE_ANALYSIS_WORK."""
import os, sys, json, glob, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E
import capsupply as S
WORK = E.WORK


def build(max_spread=0.20):
    ev = []
    for f in sorted(glob.glob(os.path.join(WORK, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        coin = m[4:]
        bf = os.path.join(WORK, "binance1h", coin + ".json")
        if not os.path.exists(bf):
            continue
        cost = E.coin_cost(m, -1.0)
        if cost - 0.10 > max_spread and m != "KRW-BTC":
            continue
        rows = json.load(open(f))
        b = {r[0]: r for r in json.load(open(bf))}
        D = S.daily(rows)
        # daily binance flow keyed by UTC day
        flow = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0, 0.0, 0.0])  # sell, buy, hours, ..., last6 sell, last6 buy
        for t, r in b.items():
            d = t // 86400
            sell = r[5] - r[6]
            fl = flow[d]
            fl[0] += sell; fl[1] += r[6]; fl[2] += 1
            if (t % 86400) // 3600 >= 18:
                fl[4] += sell; fl[5] += r[6]
        for j in range(21, len(D) - 20):
            a = D[j]; p = D[j - 1]
            if a["d"] - p["d"] != 1 or a["c"] >= p["c"]:
                continue
            fa = flow.get(a["d"])
            if not fa or fa[2] < 22:
                continue
            netsell = fa[0] - fa[1]
            prev = []
            for k in range(j - 20, j):
                fk = flow.get(D[k]["d"])
                if fk and fk[2] >= 22 and fk[0] - fk[1] > 0:
                    prev.append(fk[0] - fk[1])
            if netsell <= 0 or len(prev) < 5:
                continue
            mult = netsell / (sum(prev) / len(prev))
            rng = a["h"] - a["l"]
            ev.append({"m": m, "cost": cost, "rows": rows, "t": rows[a["i1"]][0], "mult": mult, "late_net_buy": (fa[5] - fa[4]) >= 0, "late_ratio": (fa[5] - fa[4]) / max(1.0, fa[4] + fa[5]),
                       "fall": 100 * (1 - a["c"] / p["c"]), "loc": (a["c"] - a["l"]) / rng if rng > 0 else 0.5, "next": a["i1"] + 1, "dclose": a["c"], "vm": 0})
    return ev


def run(ev, pred, disc, target, stop):
    sel = [dict(e, vm=9, ) for e in ev if pred(e)]
    return S.run(sel, 0, 100, 0.0, disc, target, stop)


def show(label, tr, t_mid):
    s = S.stat(tr)
    if not s:
        print("   %-70s n 0" % label); return
    a = S.stat([x for x in tr if x[0] < t_mid]); b = S.stat([x for x in tr if x[0] >= t_mid])
    f = lambda z: ("n %2d %3.0f%% %+.2f" % (z[0], z[1], z[2])) if z else "n  0"
    print("   %-70s n %3d win %3.0f%% mean %+.2f%% worst %+.1f%% | 1st %s | 2nd %s" % (label, s[0], s[1], s[2], s[3], f(a), f(b)))


def main():
    ev = build()
    ts = sorted(e["t"] for e in ev)
    t_mid = ts[len(ts) // 2]
    coins = len({e["m"] for e in ev})
    print("down days with net taker selling and >= 5 prior net-sell days: %d D-days on %d coins; split at %s" % (len(ev), coins, dt.datetime.fromtimestamp(t_mid, dt.timezone.utc).strftime("%Y-%m-%d")))
    print("net-sell multiple distribution: " + ", ".join("%.1fx: %.1f%%" % (k, 100 * sum(1 for e in ev if e["mult"] >= k) / len(ev)) for k in (1.5, 2, 2.5, 3, 4)))
    print("late (last 6 h) net taker BUY share among these D-days: %.0f %%" % (100 * sum(1 for e in ev if e["late_net_buy"]) / len(ev)))
    for disc in (0.0, 1.0, 2.0):
        print()
        print("== entry D+1 limit %.0f %% below the D close, target +5 %%, stop 8 %%, hold <= 16 d" % disc)
        show("baseline: every down day with net taker selling", run(ev, lambda e: True, disc, 5, 8), t_mid)
        for M in (2.0, 2.5, 3.0):
            show("V1 stock-like: net-sell >= %.1fx" % M, run(ev, lambda e, M=M: e["mult"] >= M, disc, 5, 8), t_mid)
            show("V2 + price held (close in upper 40 %% of the day range)", run(ev, lambda e, M=M: e["mult"] >= M and e["loc"] >= 0.4, disc, 5, 8), t_mid)
            show("V3 + buyers took over (last 6 h net taker flow >= 0)", run(ev, lambda e, M=M: e["mult"] >= M and e["late_net_buy"], disc, 5, 8), t_mid)
            show("V4 = V2 + V3", run(ev, lambda e, M=M: e["mult"] >= M and e["loc"] >= 0.4 and e["late_net_buy"], disc, 5, 8), t_mid)
    print()
    print("== V4 (2.5x) with other exits (entry d 1 %)")
    for tgt, stp in ((3, 8), (5, 8), (8, 8), (5, 12), (5, None), (8, None)):
        show("target +%d %% stop %s" % (tgt, ("-%d%%" % stp) if stp else "none"), run(ev, lambda e: e["mult"] >= 2.5 and e["loc"] >= 0.4 and e["late_net_buy"], 1.0, tgt, stp), t_mid)


if __name__ == "__main__":
    main()
