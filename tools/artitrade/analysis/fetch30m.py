"""2026-12-06 (owner: 'backtest the existing coin strategies MA and MarketTrend, 30m, 2 years'): fetches Upbit 30-minute candles (2024-10-15 .. today, warm-up for MA120 / 200-bar lookback included) of every coin that was among the TOP 50 by previous-day KRW turnover on at least 100 days of 2024-12-01 .. 2026-12-05 (the program's universe, rank table of fetchallkrw.py) into <WORK2>/c30/<market>.json = [[t_utc, o, h, l, c, value_krw, volume], ...]. Env ARTITRADE_ANALYSIS_WORK2 (default /tmp/claude-0/ana3y)."""
import os, sys, json, glob, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pandas as pd
import fetchedgev as FU
W2 = os.environ.get("ARTITRADE_ANALYSIS_WORK2", "/tmp/claude-0/ana3y")


def universe():
    cols = {}
    for f in sorted(glob.glob(os.path.join(W2, "dayall", "KRW-*.json"))):
        rows = json.load(open(f))
        if rows:
            cols[os.path.basename(f)[:-5]] = pd.Series({int(d): float(v) for d, v in rows})
    t = pd.DataFrame(cols).sort_index()
    rk = t.rank(axis=1, ascending=False)
    a = int(dt.datetime(2024, 12, 1, tzinfo=dt.timezone.utc).timestamp()) // 86400; b = int(dt.datetime(2026, 12, 5, tzinfo=dt.timezone.utc).timestamp()) // 86400
    sub = rk.loc[a:b]
    d = (sub <= 50).sum()
    keep = sorted(c for c in sub.columns if d[c] >= 100)
    print("top-50 slot-days covered by the %d coins with >= 100 days in the top 50: %.0f %%" % (len(keep), 100.0 * d[keep].sum() / d.sum()), flush=True)
    return keep


def one(m):
    f = os.path.join(W2, "c30", m + ".json")
    if os.path.exists(f):
        return m, "have"
    out = {}; to = None; stop = dt.datetime(2024, 10, 15, tzinfo=dt.timezone.utc)
    while True:
        u = "https://api.upbit.com/v1/candles/minutes/30?market=%s&count=200" % m + ("&to=" + to if to else "")
        d = FU.get(u); time.sleep(0.12)
        if not d:
            break
        for c in d:
            t = int(dt.datetime.fromisoformat(c["candle_date_time_utc"] + "+00:00").timestamp())
            out[t] = [t, c["opening_price"], c["high_price"], c["low_price"], c["trade_price"], c["candle_acc_trade_price"], c["candle_acc_trade_volume"]]
        oldest = min(c["candle_date_time_utc"] for c in d)
        if dt.datetime.fromisoformat(oldest + "+00:00") <= stop or len(d) < 200:
            break
        to = oldest + "Z"
    os.makedirs(os.path.dirname(f), exist_ok=True)
    json.dump([out[k] for k in sorted(out)], open(f + ".tmp", "w")); os.replace(f + ".tmp", f)
    return m, "%d bars" % len(out)


def main():
    u = universe(); print("coins that were in the top 50 on at least one day:", len(u), flush=True)
    json.dump(u, open(os.path.join(W2, "c30_universe.json"), "w"))
    with ThreadPoolExecutor(5) as ex:
        for m, s in ex.map(one, u):
            print(m, s, flush=True)
    print("C30_DONE", flush=True)


if __name__ == "__main__":
    main()
