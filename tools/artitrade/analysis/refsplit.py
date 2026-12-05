"""2026-12-05: reference-bar type trades (surge bar, resting buy limit at its low, filled on the pull-back) on public Upbit candles, split by
(a) the 24 h move BEFORE the surge bar and (b) the surge bar's range in % - is the reference bar a 'retest of a crash low' trade (works) in a crash and a
'buy the pull-back of a pump' trade (loses) otherwise? Result = close 12 bars after the fill minus the coin's cost (edgetest.coin_cost). Args: frame [max_spread]."""
import os, sys, json, glob, statistics, collections
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E

LIFE = 12


def main(frame, max_spread=None):
    per_day = {"60m": 24, "15m": 96}[frame]
    hold = {"60m": 12, "15m": 16}[frame]
    out = []
    for f in sorted(glob.glob(os.path.join(E.WORK, "edge", frame, "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        cost = E.coin_cost(m, -1.0)
        if max_spread is not None and cost - 0.10 > max_spread:
            continue
        rows = json.load(open(f))
        if len(rows) < 400:
            continue
        x = E.indicators(rows)
        cool = -1
        for i in range(150, len(rows) - hold - LIFE - 2):
            a = x[i]
            if a["atr"] is None or a["vr"] is None or i < cool:
                continue
            if not (a["c"] - a["o"] >= 2.5 * a["atr"] and a["vr"] >= 3):
                continue
            cool = i + hold
            r24 = 100 * (rows[i - 1][4] / rows[i - 1 - per_day][4] - 1)
            rng = 100 * (a["h"] - a["l"]) / a["l"]
            limit = a["l"]
            for k in range(i + 1, i + 1 + LIFE):
                if rows[k][3] <= limit:
                    e = min(limit, rows[k][1])
                    out.append((r24, rng, 100 * (rows[k + hold][4] / e - 1) - cost))
                    break
    print("== %s reference-type fills %d (cost = fee + own spread%s)" % (frame, len(out), "" if max_spread is None else ", spread <= %.2f %%" % max_spread))

    def show(title, sel):
        v = [z[2] for z in out if sel(z)]
        if len(v) >= 8:
            print("   %-44s n %4d  win %3.0f %%  mean %+.2f %%" % (title, len(v), 100 * sum(1 for q in v if q > 0) / len(v), statistics.mean(v)))
    show("all", lambda z: True)
    show("24 h before the bar <= -10 % (after a crash)", lambda z: z[0] <= -10)
    show("24 h before -10 .. -3 %", lambda z: -10 < z[0] <= -3)
    show("24 h before -3 .. +3 %", lambda z: -3 < z[0] < 3)
    show("24 h before >= +3 % (already rising)", lambda z: z[0] >= 3)
    rs = sorted(z[1] for z in out)
    q1, q2 = rs[len(rs) // 3], rs[2 * len(rs) // 3]
    show("bar range small (< %.1f %%)" % q1, lambda z: z[1] < q1)
    show("bar range middle", lambda z: q1 <= z[1] < q2)
    show("bar range large (>= %.1f %%)" % q2, lambda z: z[1] >= q2)
    show("large bar AND 24 h <= -10 %", lambda z: z[1] >= q2 and z[0] <= -10)
    show("large bar AND 24 h > -3 %", lambda z: z[1] >= q2 and z[0] > -3)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else None)
