"""2026-12-05 (owner: "how can the same reference long earn 100k KRW in one Bybit night when Upbit never earned"): RANDOM entries with the shadow's
exits on public Upbit 1-minute candles, the Bybit night (12-04 15:00 .. 12-05 13:00 KST) against a calm day (11-26 15:00 .. 11-27 13:00), 30 top coins.
Entry every 10 minutes at the minute's open (no signal at all); exit at +target (touch) or -stop (touch, stop first inside a minute) or the window end.
If random entries win as often as the strategy, the result comes from the exit shape vs. the volatility of that night, not from the entry.
Input: <WORK>/edge/1m/<window>.json = {market: [[t, o, h, l, c], ...]}."""
import os, sys, json, statistics
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
SHAPES = ((2, 7), (2, 13), (3, 13), (2, 2))
COSTS = (("Bybit paper ~0.10 %", 0.10), ("Upbit avg coin ~0.47 %", 0.47))


def run(window):
    data = json.load(open(os.path.join(WORK, "edge", "1m", window + ".json")))
    rng = [100 * (r[2] - r[3]) / r[1] for rows in data.values() for r in rows if r[1] > 0]
    drift = [100 * (rows[-1][4] / rows[0][1] - 1) for rows in data.values() if rows]
    print("== %s  coins %d  1-minute range median %.2f %% (p90 %.2f %%)  coin move over the window median %+.1f %%" % (
        window, len(data), statistics.median(rng), sorted(rng)[int(0.9 * len(rng))], statistics.median(drift)))
    for tgt, stop in SHAPES:
        res, mins = [], []
        for rows in data.values():
            for i in range(0, len(rows) - 360, 10):
                e = rows[i][1]
                out = None
                for k in range(i, len(rows)):
                    if rows[k][3] <= e * (1 - stop / 100):
                        out = -stop; break
                    if rows[k][2] >= e * (1 + tgt / 100):
                        out = tgt; mins.append(k - i); break
                if out is None:
                    out = 100 * (rows[-1][4] / e - 1)
                res.append(out)
        line = "   target +%s %% / stop -%s %%: n %d, win %.0f %%, minutes to target median %s" % (tgt, stop, len(res), 100 * sum(1 for v in res if v > 0) / len(res), statistics.median(mins) if mins else "-")
        line += "".join("  | %s: mean %+.2f %%" % (lab, statistics.mean(res) - c) for lab, c in COSTS)
        print(line)


if __name__ == "__main__":
    for w in sys.argv[1:] or ("night", "calm"):
        run(w)
