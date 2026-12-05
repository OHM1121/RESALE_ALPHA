"""2026-12-05 (owner: "the strategy with the +23.6 % average: what would a seed of 200 have become after 5 months?"). Daily dump (>= 2x) + takeover rule (capflow events, 18 liquid coins), buy D+1 open, stop 8 %, day-16 close; with NO target (the +23.6 % row) and with the +4 % first target (full exit at the target, for comparison).
Net of fee + spread. Capital rules (stated, because the answer depends on them): (1) ALL-IN: one position at a time with the whole equity, signals that appear while a position is open are skipped, profits compound;
(2) QUARTER: each trade takes 25 % of the START seed (no compounding), up to 4 positions open at once, further signals skipped. Equity is booked when a trade closes. Env ARTITRADE_ANALYSIS_WORK."""
import os, sys, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capflow as C


def trades(ev, target, stop=8, hold_days=16):
    out = []; busy = {}
    for e in sorted(ev, key=lambda e: e["t"]):
        if not (e["mult"] >= 2.0 and e["late_net_buy"]) or busy.get(e["m"], 0) > e["t"]:
            continue
        rows = e["rows"]; s = e["next"]
        if s + 24 >= len(rows):
            continue
        entry = rows[s][1]
        sp = entry * (1 - stop / 100); tp = entry * (1 + target / 100) if target else None
        r = None
        for k in range(s, min(s + hold_days * 24, len(rows))):
            if rows[k][3] <= sp:
                r = 100 * (min(sp, rows[k][1]) / entry - 1); kx = k; break
            if tp and rows[k][2] >= tp:
                r = 100 * (max(tp, rows[k][1]) / entry - 1); kx = k; break
        if r is None:
            kx = min(s + hold_days * 24 - 1, len(rows) - 1); r = 100 * (rows[kx][4] / entry - 1)
        busy[e["m"]] = rows[kx][0]
        out.append({"m": e["m"], "t0": rows[s][0], "t1": rows[kx][0], "r": r - e["cost"]})
    return sorted(out, key=lambda x: x["t0"])


def allin(tr, seed):
    eq = seed; peak = seed; dd = 0; free_at = 0; done = []
    for x in tr:
        if x["t0"] < free_at:
            continue
        eq *= 1 + x["r"] / 100; free_at = x["t1"]
        peak = max(peak, eq); dd = min(dd, eq / peak - 1)
        done.append((x["m"], x["t0"], x["r"], eq))
    return eq, dd, done


def quarter(tr, seed):
    eq = seed; open_ = []; peak = seed; dd = 0; n = 0
    events = []
    for x in tr:
        open_ = [o for o in open_ if o > x["t0"]]
        if len(open_) >= 4:
            continue
        open_.append(x["t1"]); n += 1
        events.append((x["t1"], seed / 4 * x["r"] / 100))
    for t, pnl in sorted(events):
        eq += pnl; peak = max(peak, eq); dd = min(dd, eq / peak - 1)
    return eq, dd, n


def main():
    ev = C.build()
    for lab, tgt in (("NO target (stop -8 %, day-16 close)", None), ("first target +4 % (stop -8 %, day-16 close)", 4)):
        tr = trades(ev, tgt)
        t0 = dt.datetime.fromtimestamp(min(x["t0"] for x in tr), dt.timezone.utc).strftime("%Y-%m-%d"); t1 = dt.datetime.fromtimestamp(max(x["t1"] for x in tr), dt.timezone.utc).strftime("%Y-%m-%d")
        print("== %s: %d signal trades, %s .. %s" % (lab, len(tr), t0, t1))
        eq, dd, done = allin(tr, 200.0)
        print("   (1) ALL-IN, one position at a time: seed 200 -> %.1f (%+.1f %%), trades taken %d of %d, worst equity drop %.1f %%" % (eq, 100 * (eq / 200 - 1), len(done), len(tr), 100 * dd))
        for m, t, r, e in done:
            print("        %s %-10s %+6.2f%%  equity %.1f" % (dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%m-%d"), m, r, e))
        eq, dd, n = quarter(tr, 200.0)
        print("   (2) QUARTER (25 %% of the 200 per trade, max 4 open): 200 -> %.1f (%+.1f %%), trades taken %d, worst equity drop %.1f %%" % (eq, 100 * (eq / 200 - 1), n, 100 * dd))
        print()


if __name__ == "__main__":
    main()
