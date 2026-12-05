"""2026-12-05 (owner: "use 4-hour bars instead of the daily bar - do the trades increase?"): capflow.py with the 'D' period = a block of BLK hours (24 = the daily test, 12, 8, 4).
Per block (UTC-aligned, Upbit 4 h bars are aligned the same way): closes DOWN versus the previous block; net taker SELL (taker sell - taker buy, Binance 1 h klines) >= M x the mean of the previous 20 blocks' positive net selling (>= 5 of them);
'takeover' = aggressive buyers dominate the LAST quarter of the block (net taker flow >= 0; last 6 h of 24, last 3 h of 12, last 2 h of 8, last 1 h of 4). Entry in the NEXT block: limit d % below the block close (fills inside the next block, else no trade),
target +5 %, stop 8 %, hold <= 16 days, Upbit hourly path, net of cost. Env ARTITRADE_ANALYSIS_WORK. Args: max_spread (default 0.20)."""
import os, sys, json, glob, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E
import capsupply as S
WORK = E.WORK


def blocks(rows, blk):
    out = collections.OrderedDict()
    for k, r in enumerate(rows):
        out.setdefault(r[0] // (blk * 3600), []).append(k)
    res = []
    for key, ix in out.items():
        if len(ix) < blk:
            continue
        seg = [rows[k] for k in ix]
        res.append({"key": key, "i0": ix[0], "i1": ix[-1], "o": seg[0][1], "h": max(r[2] for r in seg), "l": min(r[3] for r in seg), "c": seg[-1][4]})
    return res


def build(blk, max_spread):
    ev = []
    q = max(1, blk // 4)
    for f in sorted(glob.glob(os.path.join(WORK, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        bf = os.path.join(WORK, "binance1h", m[4:] + ".json")
        if not os.path.exists(bf):
            continue
        cost = E.coin_cost(m, -1.0)
        if cost - 0.10 > max_spread and m != "KRW-BTC":
            continue
        rows = json.load(open(f))
        b = {r[0]: r for r in json.load(open(bf))}
        B = blocks(rows, blk)
        flow = {}
        for key in {r[0] // (blk * 3600) for r in rows}:
            pass
        agg = collections.defaultdict(lambda: [0.0, 0.0, 0, 0.0, 0.0])
        for t, r in b.items():
            key = t // (blk * 3600)
            a = agg[key]
            sell = r[5] - r[6]
            a[0] += sell; a[1] += r[6]; a[2] += 1
            if (t // 3600) % blk >= blk - q:
                a[3] += sell; a[4] += r[6]
        for j in range(21, len(B) - 5):
            a = B[j]; p = B[j - 1]
            if a["key"] - p["key"] != 1 or a["c"] >= p["c"]:
                continue
            fa = agg.get(a["key"])
            if not fa or fa[2] < blk:
                continue
            net = fa[0] - fa[1]
            prev = []
            for k in range(j - 20, j):
                fk = agg.get(B[k]["key"])
                if fk and fk[2] >= blk and fk[0] - fk[1] > 0:
                    prev.append(fk[0] - fk[1])
            if net <= 0 or len(prev) < 5:
                continue
            ev.append({"m": m, "cost": cost, "rows": rows, "t": rows[a["i1"]][0], "mult": net / (sum(prev) / len(prev)), "late": (fa[4] - fa[3]) >= 0, "next": a["i1"] + 1, "dclose": a["c"], "blk": blk})
    return ev


def run(ev, pred, d, target, stop, blk):
    trades = []; busy = {}
    for e in sorted(ev, key=lambda e: e["t"]):
        if not pred(e) or busy.get(e["m"], 0) > e["t"]:
            continue
        rows = e["rows"]; s = e["next"]
        if s + blk + 5 >= len(rows):
            continue
        lim = e["dclose"] * (1 - d / 100)
        fill = None
        for k in range(s, s + blk):
            if rows[k][3] <= lim:
                fill = k; break
        if fill is None:
            continue
        entry = min(lim, rows[fill][1]) if d > 0 else rows[s][1]
        if d == 0:
            fill = s
        r, why, kx = S.sim(rows, fill, entry, stop, target, 16 * 24)
        busy[e["m"]] = rows[kx][0]
        trades.append((e["t"], e["m"], r - e["cost"], why))
    return trades


def main(max_spread):
    print("max spread %.2f %%; entry in the next block, limit d %% below the block close; +5 %% / -8 %% / 16 d" % max_spread)
    for blk in (24, 12, 8, 4):
        ev = build(blk, max_spread)
        if not ev:
            continue
        ts = sorted(e["t"] for e in ev); tm = ts[len(ts) // 2]
        days = (max(ts) - min(ts)) / 86400
        print()
        print("== block %d h: %d down blocks with net taker selling on %d coins, span %.0f days" % (blk, len(ev), len({e['m'] for e in ev}), days))
        for M in (2.0, 2.5, 3.0):
            for d in (0.0, 1.0):
                tr = run(ev, lambda e, M=M: e["mult"] >= M and e["late"], d, 5, 8, blk)
                s = S.stat(tr)
                if not s:
                    print("   dump >= %.1fx + takeover, d %.0f %%: n 0" % (M, d)); continue
                a = S.stat([x for x in tr if x[0] < tm]); b2 = S.stat([x for x in tr if x[0] >= tm])
                f = lambda z: ("n %2d %3.0f%% %+.2f" % (z[0], z[1], z[2])) if z else "n  0"
                print("   dump >= %.1fx + takeover, d %.0f %%: n %3d (%.1f/month) win %3.0f%% mean %+.2f%% worst %+.1f%% | 1st %s | 2nd %s" % (M, d, s[0], s[0] / days * 30, s[1], s[2], s[3], f(a), f(b2)))
        tr = run(ev, lambda e: e["late"] and e["mult"] < 1.0, 1.0, 5, 8, blk)
        s = S.stat(tr)
        print("   control (takeover, no dump), d 1 %%: %s" % (("n %d win %.0f%% mean %+.2f%%" % (s[0], s[1], s[2])) if s else "n 0"))


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 0.20)
