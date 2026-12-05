"""2026-12-05: public Binance spot 1-hour klines WITH taker-buy volume (data-api.binance.vision, reachable from the sandbox) for every Upbit KRW coin of <WORK>/edge/60m that has a <COIN>USDT pair.
Writes <WORK>/binance1h/<COIN>.json = [[open_time_s, open, high, low, close, quote_vol_usdt, taker_buy_quote_usdt], ...] oldest first. Skips files already present. Env ARTITRADE_ANALYSIS_WORK. Args: days (default 160)."""
import os, sys, json, glob, time, urllib.request
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())


def get(u):
    for k in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=20).read())
        except Exception as e:
            if "400" in str(e) or "404" in str(e):
                return None
            time.sleep(1 + k)
    return None


def main(days):
    out = os.path.join(WORK, "binance1h")
    os.makedirs(out, exist_ok=True)
    end = int(time.time() * 1000)
    start = end - days * 86400000
    for f in sorted(glob.glob(os.path.join(WORK, "edge", "60m", "KRW-*.json"))):
        coin = os.path.basename(f)[4:-5]
        fn = os.path.join(out, coin + ".json")
        if os.path.exists(fn):
            continue
        rows = []
        t = start
        ok = True
        while t < end:
            d = get("https://data-api.binance.vision/api/v3/klines?symbol=%sUSDT&interval=1h&startTime=%d&limit=1000" % (coin, t))
            time.sleep(0.15)
            if d is None:
                ok = False
                break
            if not d:
                break
            for k in d:
                rows.append([k[0] // 1000, float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[7]), float(k[10])])
            t = d[-1][0] + 3600000
            if len(d) < 1000:
                break
        if rows:
            json.dump(rows, open(fn, "w"))
            print(coin, len(rows), flush=True)
        else:
            print(coin, "no pair", flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 160)
