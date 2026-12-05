"""2026-12-05 (owner: "reference bar: if at the reference bar's OCCURRENCE (not the buy time) the price lies in the lowest 20 % of the previous 4 hours' range -> buy on Upbit, else do not;
upper 20 % -> Bybit short test; win rate does not matter"). PART 1: the Upbit LEDGER (coin reference-bar positions): location of the reference bar's close (also its low / open) inside the
4 hours BEFORE the bar's start (5-minute candles from the public Upbit API), then the result the ledger really booked, by location group. Env: ARTITRADE_LEDGER_ROOT, ARTITRADE_ANALYSIS_WORK."""
import os, sys, json, time, sqlite3, statistics, urllib.request, datetime as dt, collections
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import load

WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())
STEP = {"5m": 300, "30m": 1800, "60m": 3600, "day": 86400}


def get(u):
    for i in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=20).read())
        except Exception:
            time.sleep(1 + i)
    return []


def five_min(market, start, end):
    folder = os.path.join(WORK, "refloc"); os.makedirs(folder, exist_ok=True)
    f = os.path.join(folder, "%s_%d.json" % (market, int(start)))
    if os.path.exists(f):
        return json.load(open(f))
    out = {}
    to = dt.datetime.fromtimestamp(end, dt.timezone.utc)
    while True:
        d = get("https://api.upbit.com/v1/candles/minutes/5?market=%s&count=200&to=%s" % (market, to.strftime("%Y-%m-%dT%H:%M:%SZ")))
        time.sleep(0.12)
        if not d:
            break
        for c in d:
            t = int(dt.datetime.fromisoformat(c["candle_date_time_utc"] + "+00:00").timestamp())
            out[t] = [t, c["opening_price"], c["high_price"], c["low_price"], c["trade_price"]]
        oldest = min(out)
        if oldest <= start or len(d) < 200:
            break
        to = dt.datetime.fromtimestamp(oldest, dt.timezone.utc)
    rows = [out[k] for k in sorted(out)]
    json.dump(rows, open(f, "w"))
    return rows


def main():
    root = os.environ["ARTITRADE_LEDGER_ROOT"].rstrip("/")
    cx = sqlite3.connect("file:%s/coin/base/upbit_paper.sqlite3?mode=ro&immutable=1" % root, uri=True); cx.row_factory = sqlite3.Row
    ref = {r["id"]: dict(r) for r in cx.execute("select id,tf,market,ref_at from positions")}
    cand = {}
    for r in cx.execute("select tf,market,ref_at,features from candidates"):
        try:
            cand[(r["tf"], r["market"], r["ref_at"])] = json.loads(r["features"] or "{}")
        except Exception:
            pass
    rows = []
    for p in load.coin_ledger("coin/base/upbit_paper.sqlite3", "coin_ref"):
        meta = ref.get(p["id"])
        if not meta:
            continue
        start = dt.datetime.fromisoformat(meta["ref_at"].replace("Z", "+00:00")).timestamp()
        if start != start:
            continue
        step = STEP[meta["tf"]]
        c5 = five_min(meta["market"], start - 4 * 3600 - 600, start + step)
        win = [b for b in c5 if start - 4 * 3600 <= b[0] < start]
        if len(win) < 40:
            continue
        hi, lo = max(b[2] for b in win), min(b[3] for b in win)
        if hi <= lo:
            continue
        f = cand.get((meta["tf"], meta["market"], meta["ref_at"]), {})
        px = {k: float(f[k]) for k in ("close", "low", "open") if k in f}
        if "close" not in px:
            bar = [b for b in c5 if start <= b[0] < start + step]
            if not bar:
                continue
            px = {"close": bar[-1][4], "low": min(b[3] for b in bar), "open": bar[0][1]}
        rows.append((p, meta["tf"], {k: (v - lo) / (hi - lo) for k, v in px.items()}, 100 * (hi / lo - 1)))
    print("coin reference-bar positions with a 4 h window: %d of %d" % (len(rows), len(ref)))
    for basis in ("close", "low", "open"):
        print("== location of the reference bar's %s inside the previous 4 h range (0 = low, 1 = high)" % basis.upper())
        groups = collections.OrderedDict((("lowest 20 %", lambda x: x <= 0.2), ("20-80 %", lambda x: 0.2 < x < 0.8), ("highest 20 %", lambda x: x >= 0.8)))
        for tfname, tfsel in (("all frames", lambda t: True), ("5m", lambda t: t == "5m"), ("30m", lambda t: t == "30m"), ("60m+day", lambda t: t in ("60m", "day"))):
            line = "  %-10s" % tfname
            for gname, fn in groups.items():
                sel = sorted([r for r in rows if tfsel(r[1]) and fn(r[2][basis])], key=lambda r: r[0]["entry_t"])
                if not sel:
                    line += " | %s: n 0" % gname; continue
                v = [r[0]["ret"] for r in sel]
                krw = sum(r[0]["net"] for r in sel)
                line += " | %s: n %d, mean %+.2f %%, %+.0f KRW" % (gname, len(v), statistics.mean(v), krw)
            print(line)
    # chronological halves for the rule 'buy only the lowest 20 %' (close basis)
    sel = sorted(rows, key=lambda r: r[0]["entry_t"]); h = len(sel) // 2
    for name, part in (("1st half", sel[:h]), ("2nd half", sel[h:])):
        low = [r[0]["ret"] for r in part if r[2]["close"] <= 0.2]; rest = [r[0]["ret"] for r in part if r[2]["close"] > 0.2]
        print("  %s: lowest 20 %% n %d mean %s | others n %d mean %+.2f %%" % (name, len(low), "%+.2f %%" % statistics.mean(low) if low else "-", len(rest), statistics.mean(rest) if rest else float("nan")))
    allr = [r[0]["ret"] for r in rows]
    print("  all reference positions: n %d mean %+.2f %% total %+.0f KRW" % (len(allr), statistics.mean(allr), sum(r[0]["net"] for r in rows)))
    low = [r for r in rows if r[2]["close"] <= 0.2]
    print("  rule 'buy only if close in the lowest 20 %%': n %d, total %+.0f KRW (instead of %+.0f)" % (len(low), sum(r[0]["net"] for r in low), sum(r[0]["net"] for r in rows)))
    locs = sorted(r[2]["close"] for r in rows)
    print("  location quantiles (close): 10 %% %.2f, 25 %% %.2f, median %.2f, 75 %% %.2f, 90 %% %.2f" % tuple(locs[int(q * len(locs))] for q in (0.1, 0.25, 0.5, 0.75, 0.9)))


if __name__ == "__main__":
    main()
