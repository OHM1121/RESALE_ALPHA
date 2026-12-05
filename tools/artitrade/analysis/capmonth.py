"""2026-12-05 (owner: "pull the last 2 years, split by year and month in a table, with totals"): the daily dump (>= 2x) + takeover rule of capflow.py on ~2 years of Upbit hourly candles + Binance taker flow (fetch2y.py),
buy D+1 open, FIRST TARGET +4 % (sold there), stop 8 %, day-16 close, net of fee + spread. Win = first target reached, loss = target missed and exit below the buy price (stop or day 16), draw = target missed but exit at / above the buy price.
Capital rule QUARTER: each trade takes 25 % of a start seed of 200 (no compounding), up to 4 open at once, further signals skipped; every figure is booked in the month of the BUY. Env ARTITRADE_ANALYSIS_WORK (the 2-year dir). Args: dump multiple (default 2.0)."""
import os, sys, collections, datetime as dt, statistics
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capflow as C


def trades(ev, M, target=4, stop=8, hold_days=16):
    out = []; busy = {}
    for e in sorted(ev, key=lambda e: e["t"]):
        if not (e["mult"] >= M and e["late_net_buy"]) or busy.get(e["m"], 0) > e["t"]:
            continue
        rows = e["rows"]; s = e["next"]
        if s + 24 >= len(rows):
            continue
        entry = rows[s][1]
        sp = entry * (1 - stop / 100); tp = entry * (1 + target / 100)
        res = None
        for k in range(s, min(s + hold_days * 24, len(rows))):
            if rows[k][3] <= sp:
                res = ("L", 100 * (min(sp, rows[k][1]) / entry - 1), k); break
            if rows[k][2] >= tp:
                res = ("W", float(target), k); break
        if res is None:
            k = min(s + hold_days * 24 - 1, len(rows) - 1)
            g = 100 * (rows[k][4] / entry - 1)
            res = ("D" if g >= 0 else "L", g, k)
        busy[e["m"]] = rows[res[2]][0]
        out.append({"m": e["m"], "t0": rows[s][0], "t1": rows[res[2]][0], "k": res[0], "r": res[1] - e["cost"]})
    return sorted(out, key=lambda x: x["t0"])


def quarter(tr, seed=200.0):
    open_ = []; taken = []
    for x in tr:
        open_ = [o for o in open_ if o > x["t0"]]
        if len(open_) >= 4:
            continue
        open_.append(x["t1"])
        taken.append(dict(x, pnl=seed / 4 * x["r"] / 100))
    return taken


def main(M):
    ev = C.build(0.20)
    cov = {}
    for m in sorted({e["m"] for e in ev}):
        ts = [e["t"] for e in ev if e["m"] == m]
        cov[m] = dt.datetime.fromtimestamp(min(ts), dt.timezone.utc).strftime("%Y-%m")
    print("coins with signals-eligible data and their first day-candidate month:", cov)
    tr = trades(ev, M)
    taken = quarter(tr)
    print("signals %d, taken under the QUARTER rule %d; dump >= %.1fx" % (len(tr), len(taken), M))
    by = collections.OrderedDict()
    for x in taken:
        d = dt.datetime.fromtimestamp(x["t0"], dt.timezone.utc)
        by.setdefault((d.year, d.month), []).append(x)
    years = sorted({y for y, _ in by} | set())
    first = min(by); last = max(by)
    print()
    print("| year-month | trades | win (+4 %) | loss | draw | sum of net returns (%) | mean per trade (%) | P&L on seed 200 (25 % per trade) |")
    print("|---|---|---|---|---|---|---|---|")
    tot = {"n": 0, "w": 0, "l": 0, "d": 0, "r": 0.0, "p": 0.0}
    for y in sorted({k[0] for k in by} | {first[0], last[0]}):
        ys = {"n": 0, "w": 0, "l": 0, "d": 0, "r": 0.0, "p": 0.0}
        for mth in range(1, 13):
            if (y, mth) < first or (y, mth) > last:
                continue
            xs = by.get((y, mth), [])
            w = sum(1 for x in xs if x["k"] == "W"); l = sum(1 for x in xs if x["k"] == "L"); dd = sum(1 for x in xs if x["k"] == "D")
            r = sum(x["r"] for x in xs); p = sum(x["pnl"] for x in xs)
            print("| %d-%02d | %d | %d | %d | %d | %+.2f | %s | %+.2f |" % (y, mth, len(xs), w, l, dd, r, ("%+.2f" % (r / len(xs))) if xs else "-", p))
            for k, v in (("n", len(xs)), ("w", w), ("l", l), ("d", dd), ("r", r), ("p", p)):
                ys[k] += v
        print("| **%d total** | %d | %d | %d | %d | %+.2f | %+.2f | %+.2f |" % (y, ys["n"], ys["w"], ys["l"], ys["d"], ys["r"], ys["r"] / max(1, ys["n"]), ys["p"]))
        for k in tot:
            tot[k] += ys[k]
    print("| **all** | %d | %d | %d | %d | %+.2f | %+.2f | %+.2f |" % (tot["n"], tot["w"], tot["l"], tot["d"], tot["r"], tot["r"] / max(1, tot["n"]), tot["p"]))
    print()
    print("win / (win + loss) = %.0f %%; P&L on seed 200 = %+.1f %% of the seed; worst single trade %+.1f %%" % (100 * tot["w"] / max(1, tot["w"] + tot["l"]), 100 * tot["p"] / 200, min(x["r"] for x in taken)))


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 2.0)
