"""2026-12-05 (owner: find the root cause and entries that make money): public Upbit candles of the most traded KRW coins for an entry study that does not depend on our own ledger.
Writes <WORK>/edge/<frame>v/<market>.json = [[t_utc, o, h, l, c, value_krw, volume_coins], ...] (coin volume: the reference-bar rule needs it) oldest first. Skips files already present.
Env: ARTITRADE_ANALYSIS_WORK. Args: frame minutes (60 / 30 / 15) and days."""
import os, sys, json, time, urllib.request, datetime as dt
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())


def get(u):
    for i in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=20).read())
        except Exception:
            time.sleep(1.0 + i)
    return []


def fetch(market, minutes, days):
    out = {}
    to = None
    stop = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    while True:
        u = "https://api.upbit.com/v1/candles/minutes/%d?market=%s&count=200" % (minutes, market) + ("&to=" + to if to else "")
        d = get(u)
        time.sleep(0.12)
        if not d:
            break
        for c in d:
            t = int(dt.datetime.fromisoformat(c["candle_date_time_utc"] + "+00:00").timestamp())
            out[t] = [t, c["opening_price"], c["high_price"], c["low_price"], c["trade_price"], c["candle_acc_trade_price"], c["candle_acc_trade_volume"]]
        oldest = min(c["candle_date_time_utc"] for c in d)
        if dt.datetime.fromisoformat(oldest + "+00:00") <= stop or len(d) < 200:
            break
        to = oldest + "Z"
    return [out[k] for k in sorted(out)]


if __name__ == "__main__":
    minutes, days = int(sys.argv[1]), int(sys.argv[2])
    folder = os.path.join(WORK, "edge", "%dmv" % minutes)
    os.makedirs(folder, exist_ok=True)
    markets = json.load(open(os.path.join(WORK, "edge", "markets.json")))
    if os.environ.get("REVERSE") == "1":
        markets = markets[::-1]
    for m in markets:
        f = os.path.join(folder, m + ".json")
        if os.path.exists(f):
            continue
        rows = fetch(m, minutes, days)
        json.dump(rows, open(f, "w"))
        print(m, len(rows), flush=True)
