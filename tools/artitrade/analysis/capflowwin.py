"""2026-12-05 (owner: "a win = the FIRST TARGET was reached; trades that did not reach it but were sold at the buy price are a DRAW (무)").
Re-count of the daily dump + takeover rule (capflow.py events) with that definition. First target = +4 % (the supply-demand execution partial sale, projectgmo/selector.py: '+4% execution partial sale'; +5 % is only the research target; +5 % is also shown).
Per trade (Upbit hourly path, buy D+1 at the open or at a limit d % below the D close, stop 8 %, time exit on day 16):
  WIN  = the high reached the first target;  LOSS = target not reached and the exit price (stop or day-16 close) is below the buy price;  DRAW = target not reached and the exit price is at or above the buy price.
Win rate is printed both as WIN / (WIN + LOSS) (draws ignored) and WIN / all. Mean net return is printed too (after fee + spread). Env ARTITRADE_ANALYSIS_WORK."""
import os, sys, statistics
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import capflow as C


def trades(ev, pred, d, target, stop, hold_days=16):
    out = []; busy = {}
    for e in sorted(ev, key=lambda e: e["t"]):
        if not pred(e) or busy.get(e["m"], 0) > e["t"]:
            continue
        rows = e["rows"]; s = e["next"]
        if s + 24 >= len(rows):
            continue
        lim = e["dclose"] * (1 - d / 100)
        fill = None
        for k in range(s, s + 24):
            if rows[k][3] <= lim:
                fill = k; break
        if fill is None:
            continue
        entry = min(lim, rows[fill][1]) if d > 0 else rows[s][1]
        if d == 0:
            fill = s
        sp = entry * (1 - stop / 100); tp = entry * (1 + target / 100)
        res = None
        for k in range(fill, min(fill + hold_days * 24, len(rows))):
            if rows[k][3] <= sp:
                res = ("L", 100 * (min(sp, rows[k][1]) / entry - 1), k); break
            if rows[k][2] >= tp:
                res = ("W", target, k); break
        if res is None:
            k = min(fill + hold_days * 24 - 1, len(rows) - 1)
            g = 100 * (rows[k][4] / entry - 1)
            res = ("D" if g >= 0 else "L", g, k)
        busy[e["m"]] = rows[res[2]][0]
        out.append((e["t"], e["m"], res[0], res[1], res[1] - e["cost"]))
    return out


def line(tr):
    n = len(tr)
    if not n:
        return "n 0"
    w = sum(1 for x in tr if x[2] == "W"); d = sum(1 for x in tr if x[2] == "D"); l = n - w - d
    return "n %2d: win %2d draw %2d loss %2d | win/(win+loss) %3.0f%% | win/all %3.0f%% | mean net %+.2f%%" % (n, w, d, l, 100 * w / max(1, w + l), 100 * w / n, statistics.mean(x[4] for x in tr))


def main():
    ev = C.build()
    ts = sorted(e["t"] for e in ev); tm = ts[len(ts) // 2]
    for target in (4, 5):
        print("== FIRST TARGET +%d %% (stop 8 %%, day-16 exit)" % target)
        for M in (2.0, 2.5, 3.0):
            for d in (0.0, 1.0):
                tr = trades(ev, lambda e, M=M: e["mult"] >= M and e["late_net_buy"], d, target, 8)
                print("  dump >= %.1fx + takeover, buy %s: %s" % (M, "next open" if d == 0 else "limit 1 %% below close", line(tr)))
                print("        first half: %s" % line([x for x in tr if x[0] < tm]))
                print("        second half: %s" % line([x for x in tr if x[0] >= tm]))
        print()


if __name__ == "__main__":
    main()
