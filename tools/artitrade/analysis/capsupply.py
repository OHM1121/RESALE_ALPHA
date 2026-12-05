"""2026-12-05 (owner: "think about WHY the supply-demand (수급매매) strategy wins - strict conditions, few trades, high win rate and return - and build the coin strategy on that root cause, not on foreign / institution data").
The vendor rule (projectgmo/selector.py, read from the code): on day D the stock CLOSES DOWN, individuals net-SELL >= 2.5x their own normal selling (mean of their last 20 net-sell days), BOTH foreign and institution are net BUYERS (they absorb the sellers);
entry on D+1 with a limit below / at the D close (EWY-adjusted ceiling), partial sell near +4 %, target +5 %, hold up to 16 sessions. Root cause (hypothesis): an abnormal burst of selling by the weakest holders (supply that is NOT information) is taken by strong buyers,
so the supply is exhausted without the price falling much and the price recovers once the weak hands are gone; the strict filter means that the burst happens, the price held, and a patient limit entry only fills at a good price.
Coin translation (no investor split exists): D = daily bar (Upbit day = 09:00-09:00 KST); 'abnormal selling burst' = daily value >= M x the mean of the previous 20 days while the day closes DOWN; 'absorbed' = the close sits in the upper part of the day's range (location) and the fall is small relative to the volume
(the sellers did not push the price down); entry on D+1 with a limit d % below the D close (fills only if the price dips that far in D+1, else no trade), target +T %, stop S %, hold up to 16 days, hourly path, net of the coin's own cost.
Grid is small and fixed by the stock rule's logic (not tuned on outcomes); first half vs second half; one trade per coin while open. Env ARTITRADE_ANALYSIS_WORK. Args: max_spread (default 0.20)."""
import os, sys, json, glob, itertools, statistics, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E
WORK = E.WORK


def daily(rows):
    days = collections.OrderedDict()
    for k, r in enumerate(rows):
        days.setdefault(r[0] // 86400, []).append(k)
    out = []
    for d, ix in days.items():
        if len(ix) < 20:
            continue
        seg = [rows[k] for k in ix]
        out.append({"d": d, "i0": ix[0], "i1": ix[-1], "o": seg[0][1], "h": max(r[2] for r in seg), "l": min(r[3] for r in seg), "c": seg[-1][4], "v": sum(r[5] for r in seg)})
    return out


def sim(rows, start, entry, stop, target, hold_h):
    sp = entry * (1 - stop / 100) if stop else None
    tp = entry * (1 + target / 100)
    for k in range(start, min(start + hold_h, len(rows))):
        r = rows[k]
        if sp is not None and r[3] <= sp:
            return 100 * (min(sp, r[1]) / entry - 1), "stop", k
        if r[2] >= tp:
            return 100 * (max(tp, r[1]) / entry - 1), "target", k
    return 100 * (rows[min(start + hold_h - 1, len(rows) - 1)][4] / entry - 1), "time", min(start + hold_h - 1, len(rows) - 1)


def events(max_spread):
    ev = []
    for f in sorted(glob.glob(os.path.join(WORK, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        cost = E.coin_cost(m, -1.0)
        if cost - 0.10 > max_spread and m != "KRW-BTC":
            continue
        rows = json.load(open(f))
        if len(rows) < 1000:
            continue
        D = daily(rows)
        for j in range(21, len(D) - 20):
            a = D[j]; p = D[j - 1]
            if a["d"] - p["d"] != 1 or a["c"] >= p["c"]:
                continue
            base = [x["v"] for x in D[j - 20:j]]
            if sum(base) <= 0:
                continue
            vm = a["v"] / (sum(base) / 20)
            rng = a["h"] - a["l"]
            ev.append({"m": m, "cost": cost, "rows": rows, "t": rows[a["i1"]][0], "vm": vm, "fall": 100 * (1 - a["c"] / p["c"]), "loc": (a["c"] - a["l"]) / rng if rng > 0 else 0.5,
                       "next": a["i1"] + 1, "dclose": a["c"], "range_pct": 100 * rng / a["c"]})
    return ev


def run(ev, vm, fall_max, loc_min, disc, target, stop, hold_days=16):
    trades = []
    busy = {}
    for e in sorted(ev, key=lambda e: e["t"]):
        if e["vm"] < vm or e["fall"] > fall_max or e["loc"] < loc_min:
            continue
        if busy.get(e["m"], 0) > e["t"]:
            continue
        rows = e["rows"]; s = e["next"]
        if s + 24 >= len(rows):
            continue
        lim = e["dclose"] * (1 - disc / 100)
        fill = None
        for k in range(s, s + 24):
            if rows[k][3] <= lim:
                fill = k; break
        if fill is None:
            continue
        entry = min(lim, rows[fill][1]) if disc > 0 else rows[s][1]
        if disc == 0:
            fill = s
        r, why, kx = sim(rows, fill, entry, stop, target, hold_days * 24)
        busy[e["m"]] = rows[kx][0]
        trades.append((e["t"], e["m"], r - e["cost"], why))
    return trades


def stat(tr):
    if not tr:
        return None
    v = [x[2] for x in tr]
    return len(v), 100 * sum(1 for x in v if x > 0) / len(v), statistics.mean(v), min(v)


def main(max_spread):
    ev = events(max_spread)
    ts = sorted(e["t"] for e in ev)
    t_mid = ts[len(ts) // 2]
    print("down-days with daily value >= 1x of the 20-day mean: %d D-days (liquid coins, spread <= %.2f %%); median split %s" % (sum(1 for e in ev if e["vm"] >= 1), max_spread, dt.datetime.fromtimestamp(t_mid, dt.timezone.utc).strftime("%Y-%m-%d")))
    print("distribution of volume multiple on down days: " + ", ".join("%.1fx: %.1f%%" % (k, 100 * sum(1 for e in ev if e['vm'] >= k) / len(ev)) for k in (1.5, 2.5, 3, 4, 5)))
    print()
    print("A) stock-like preset: volume >= M, close DOWN, buy D+1 limit d %% below the D close (no fill = no trade), target +5 %%, stop 8 %%, hold 16 d")
    print("   M   loc>=  d%   | all: n win%  mean   worst | 1st half: n win% mean | 2nd half: n win% mean")
    rows_out = []
    for vm, loc, d in itertools.product((2.5, 3.0, 4.0, 6.0), (0.0, 0.4, 0.6), (0.0, 1.0, 2.0, 3.0)):
        tr = run(ev, vm, 100, loc, d, 5, 8)
        s = stat(tr)
        if not s or s[0] < 15:
            continue
        a = stat([x for x in tr if x[0] < t_mid]); b = stat([x for x in tr if x[0] >= t_mid])
        rows_out.append((vm, loc, d, s, a, b))
        f = lambda z: ("n %3d %3.0f%% %+.2f" % (z[0], z[1], z[2])) if z else "n   0"
        print("   %.1fx  %.1f   %.0f   | n %3d %3.0f%% %+.2f%% %+.1f%% | %s | %s" % (vm, loc, d, s[0], s[1], s[2], s[3], f(a), f(b)))
    print()
    print("B) the same trades with other exits (volume >= 3x, loc >= 0.4, d 1 %%): ")
    for tgt, stp in ((3, 8), (5, 8), (8, 8), (5, 12), (5, None), (8, None), (10, 12)):
        tr = run(ev, 3.0, 100, 0.4, 1.0, tgt, stp)
        s = stat(tr)
        if s:
            a = stat([x for x in tr if x[0] < t_mid]); b = stat([x for x in tr if x[0] >= t_mid])
            print("   target +%d %% stop %s | n %3d win %3.0f%% mean %+.2f%% worst %+.1f%% | halves %+.2f / %+.2f (n %d / %d)" % (tgt, ("-%d%%" % stp) if stp else "none", s[0], s[1], s[2], s[3], a[2] if a else float("nan"), b[2] if b else float("nan"), a[0] if a else 0, b[0] if b else 0))
    print()
    print("C) 'absorbed' vs 'not absorbed' among down days with volume >= 3x (buy D+1 limit 1 %% below the close, +5 %% / -8 %%): fall relative to volume")
    for lab, fm, loc in (("small fall (<= 3 %), close upper half", 3, 0.5), ("small fall (<= 3 %), close lower half", 3, -1), ("big fall (> 3 %), close upper half", 100, 0.5), ("big fall (> 3 %), close lower half", 100, -1)):
        sel = [e for e in ev if e["vm"] >= 3 and ((e["fall"] <= 3) == (fm == 3)) and ((e["loc"] >= 0.5) == (loc == 0.5))]
        tr = run(sel, 3.0, 100, 0.0, 1.0, 5, 8)
        s = stat(tr)
        print("   %-42s %s" % (lab, ("n %3d win %3.0f%% mean %+.2f%%" % (s[0], s[1], s[2])) if s else "n 0"))


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 0.20)
