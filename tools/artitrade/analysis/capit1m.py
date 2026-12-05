"""2026-12-05 (owner: "no paper test needed, you have the 1-minute candles"): re-test the capitulation-reversal signal of capit.py on the REAL minute path.
Events = the signals of capit.trades() (liquid coins, spread <= 0.20 %, 60-min bar: 24 h fall >= X %, close location >= L, turnover >= V x average, next open buy, 48 h cooldown/hold). For each event the public Upbit 1-minute candles of the next H hours are fetched
(cached in <WORK>/capit1m/<market>_<t>.json) and we measure: maximum adverse excursion (lowest 1-min low versus the buy price, and when), the 48 h result, and what fixed stops (-3 / -5 / -8 / -10 / -15 %) and fixed targets (+3 / +5 / +8 %) would have done on the minute path
(a stop fills at the stop price, or at the minute's open if it gapped through; a stop and a target in the same minute count as the stop). Net of the coin's own cost (edgetest.coin_cost). Args: X L V H max_spread. Env ARTITRADE_ANALYSIS_WORK."""
import os, sys, json, glob, time, statistics, collections, urllib.request, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edgetest as E

WORK = E.WORK


def events(max_spread, X, L, V, H):
    out = []
    for f in sorted(glob.glob(os.path.join(WORK, "edge", "60m", "KRW-*.json"))):
        m = os.path.basename(f)[:-5]
        cost = E.coin_cost(m, -1.0)
        if cost - 0.10 > max_spread and m != "KRW-BTC":
            continue
        rows = json.load(open(f))
        if len(rows) < 600:
            continue
        x = E.indicators(rows)
        cool = -1
        for i in range(24 * 7, len(rows) - H - 2):
            a = x[i]
            if i < cool or a["vr"] is None:
                continue
            r24 = a["c"] / rows[i - 24][4] - 1
            rng = a["h"] - a["l"]
            loc = (a["c"] - a["l"]) / rng if rng > 0 else 0.5
            if r24 > -X / 100 or loc < L or a["vr"] < V:
                continue
            cool = i + H
            out.append((rows[i + 1][0], m, rows[i + 1][1], cost))
    return out


def get(u):
    for k in range(6):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=20).read())
        except Exception:
            time.sleep(1 + k)
    return None


def minutes(m, t0, hours):
    cache = os.path.join(WORK, "capit1m")
    os.makedirs(cache, exist_ok=True)
    fn = os.path.join(cache, "%s_%d_%d.json" % (m, t0, hours))
    if os.path.exists(fn):
        return json.load(open(fn))
    end = t0 + hours * 3600
    got = {}
    to = end
    while to > t0:
        iso = dt.datetime.fromtimestamp(to, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        d = get("https://api.upbit.com/v1/candles/minutes/1?market=%s&count=200&to=%s" % (m, iso))
        time.sleep(0.11)
        if not d:
            break
        for c in d:
            t = int(dt.datetime.fromisoformat(c["candle_date_time_utc"]).replace(tzinfo=dt.timezone.utc).timestamp())
            if t0 <= t < end:
                got[t] = [t, c["opening_price"], c["high_price"], c["low_price"], c["trade_price"]]
        oldest = min(int(dt.datetime.fromisoformat(c["candle_date_time_utc"]).replace(tzinfo=dt.timezone.utc).timestamp()) for c in d)
        if oldest <= t0:
            break
        to = oldest
    rows = [got[k] for k in sorted(got)]
    json.dump(rows, open(fn, "w"))
    return rows


def play(rows, entry, stop, target):
    """first-passage on minute candles; returns net-of-cost-free return in %, reason."""
    sp = entry * (1 - stop / 100) if stop else None
    tp = entry * (1 + target / 100) if target else None
    for t, o, h, l, c in rows:
        if sp is not None and l <= sp:
            return 100 * (min(sp, o) / entry - 1), "stop"
        if tp is not None and h >= tp:
            return 100 * (max(tp, o) / entry - 1), "target"
    return 100 * (rows[-1][4] / entry - 1), "time"


def main(X, L, V, H, max_spread):
    ev = events(max_spread, X, L, V, H)
    print("signals: %d (fall >= %g %%, location >= %g, turnover >= %gx, hold %dh, spread <= %.2f %%)" % (len(ev), X, L, V, H, max_spread))
    data = []
    dropped = []
    for k, (t0, m, e60, cost) in enumerate(ev):
        rows = minutes(m, t0, H)
        # thin coins have minutes without a trade (no candle): keep an event when the data starts within 10 min of the buy and reaches the end of the hold (3 h tolerance); events whose hold has not finished yet are dropped
        if not rows or rows[0][0] - t0 > 600 or rows[-1][0] < t0 + H * 3600 - 3 * 3600 or t0 + H * 3600 > time.time():
            dropped.append((m, t0, len(rows)))
            continue
        entry = rows[0][1]
        data.append((t0, m, entry, cost, rows))
        if k % 20 == 0:
            print("  fetched %d / %d" % (k + 1, len(ev)), flush=True)
    print("events with usable minute data: %d, dropped %d (no data at the buy or hold not finished): %s" % (len(data), len(dropped), ", ".join("%s %s (%d min)" % (m, dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%m-%d"), n) for m, t, n in dropped[:12])))
    mae = []; mae_h = []
    for t0, m, entry, cost, rows in data:
        lows = [(r[3], r[0]) for r in rows]
        lo, tl = min(lows)
        mae.append(100 * (lo / entry - 1)); mae_h.append((tl - t0) / 3600)
    mae.sort()
    q = lambda p: mae[min(len(mae) - 1, int(p * len(mae)))]
    print()
    print("MAXIMUM ADVERSE EXCURSION inside the hold (lowest minute low vs the buy price): median %.1f %%, 25%% of trades worse than %.1f %%, 10%% worse than %.1f %%, worst %.1f %%" % (q(0.5), q(0.25), q(0.10), mae[0]))
    print("  share of trades that dipped below -3 %%: %.0f %%, -5 %%: %.0f %%, -8 %%: %.0f %%, -10 %%: %.0f %%, -15 %%: %.0f %%; median hours to the lowest point %.1f" % tuple([100 * sum(1 for x in mae if x <= -k) / len(mae) for k in (3, 5, 8, 10, 15)] + [statistics.median(mae_h)]))
    print()
    half = len(data) // 2
    ts_sorted = sorted(data, key=lambda d: d[0])
    print("RESULT NET OF COST on the minute path  (all | first half | second half | days | worst trade):")
    for stop in (None, 3, 5, 8, 10, 15):
        for target in (None, 3, 5, 8):
            res = []
            for t0, m, entry, cost, rows in ts_sorted:
                r, why = play(rows, entry, stop, target)
                res.append((t0, r - cost, why))
            vals = [r for _, r, _ in res]
            days = collections.defaultdict(list)
            for t, r, _ in res:
                days[t // 86400].append(r)
            dm = statistics.mean(statistics.mean(v) for v in days.values())
            print("  stop %-4s target %-4s | mean %+.2f %% | %+.2f / %+.2f | win %.0f %% | stops %.0f %% targets %.0f %% | per-day-avg %+.2f %% over %d days | worst %+.1f %%" % (
                ("-%g%%" % stop) if stop else "none", ("+%g%%" % target) if target else "none", statistics.mean(vals), statistics.mean(vals[:half]), statistics.mean(vals[half:]),
                100 * sum(1 for v in vals if v > 0) / len(vals), 100 * sum(1 for _, _, w in res if w == "stop") / len(res), 100 * sum(1 for _, _, w in res if w == "target") / len(res), dm, len(days), min(vals)))
    print()
    # by month to see the crash-day clustering
    bym = collections.defaultdict(list)
    for t0, m, entry, cost, rows in data:
        r, _ = play(rows, entry, None, None)
        bym[dt.datetime.fromtimestamp(t0, dt.timezone.utc).strftime("%Y-%m")].append(r - cost)
    print("no stop, no target by month (n, mean %%): %s" % ", ".join("%s n=%d %+.2f" % (k, len(v), statistics.mean(v)) for k, v in sorted(bym.items())))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(float(a[0]) if a else 8, float(a[1]) if len(a) > 1 else 0.4, float(a[2]) if len(a) > 2 else 1.0, int(a[3]) if len(a) > 3 else 48, float(a[4]) if len(a) > 4 else 0.20)
