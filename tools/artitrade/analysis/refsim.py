"""2026-12-05: the reference-bar mechanics of the Bybit shadow replayed on public Upbit 1-minute candles, with two fill rules:
  TOUCH   = a buy limit fills when a minute's low reaches the limit (the shadow's rule: 'fills when a 1-minute candle trades down to the limit');
  THROUGH = it fills only when the price trades BELOW the limit by at least one tick-sized step (a resting order at the very low of a wick is usually NOT filled: queue).
Surge bar = completed 5-minute bar whose rise (close - open) >= 2.5 x ATR14(5m); limit = that bar's low, valid 60 minutes; exits checked from the minute AFTER the fill:
target +2 % (touch), stop = entry - bar range (touch, stop first), else the window end. Cost 0.10 % (Bybit-like). Windows as in randomentry.py."""
import os, sys, json, statistics
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
STEP_PCT = 0.10          # 'one tick' proxy: trade at least 0.10 % below the limit


def five(rows):
    out = []
    for i in range(0, len(rows) - 4, 5):
        b = rows[i:i + 5]
        out.append((b[0][0], b[0][1], max(r[2] for r in b), min(r[3] for r in b), b[-1][4], i + 5))   # t, o, h, l, c, index of the next minute
    return out


def run(window, rule):
    data = json.load(open(os.path.join(WORK, "edge", "1m", window + ".json")))
    res, mins, nsig = [], [], 0
    for rows in data.values():
        bars = five(rows)
        for j in range(15, len(bars)):
            tr = [max(bars[k][2] - bars[k][3], abs(bars[k][2] - bars[k - 1][4]), abs(bars[k][3] - bars[k - 1][4])) for k in range(j - 14, j)]
            atr = sum(tr) / 14
            t, o, h, l, c, nxt = bars[j]
            if atr <= 0 or c - o < 2.5 * atr:
                continue
            nsig += 1
            limit, rng = l, h - l
            fill = None
            for k in range(nxt, min(nxt + 60, len(rows))):
                low = rows[k][3]
                if (rule == "TOUCH" and low <= limit) or (rule == "THROUGH" and low <= limit * (1 - STEP_PCT / 100)):
                    fill = (k, min(limit, rows[k][1])); break
            if fill is None:
                continue
            k0, e = fill
            stop, tgt = e - rng, e * 1.02
            out = None
            for k in range(k0 + 1, len(rows)):
                if rows[k][3] <= stop:
                    out = 100 * (stop / e - 1); break
                if rows[k][2] >= tgt:
                    out = 2.0; mins.append(k - k0); break
            if out is None:
                out = 100 * (rows[-1][4] / e - 1)
            res.append(out - 0.10)
    if res:
        print("   %-7s surge bars %d, filled %d (%.0f %%), win %.0f %%, mean %+.2f %%, minutes to target median %s" % (
            rule, nsig, len(res), 100 * len(res) / max(nsig, 1), 100 * sum(1 for v in res if v > 0) / len(res), statistics.mean(res), statistics.median(mins) if mins else "-"))


if __name__ == "__main__":
    for w in sys.argv[1:] or ("night", "calm"):
        print("==", w)
        for rule in ("TOUCH", "THROUGH"):
            run(w, rule)
