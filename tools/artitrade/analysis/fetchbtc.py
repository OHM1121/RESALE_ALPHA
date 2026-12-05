"""2026-12-05: BTCUSDT 1-hour klines since 2017-08-17 from the public Binance data API (data-api.binance.vision) with quote volume, trade count and taker-buy quote volume.
Writes <WORK>/btc_long/BTC_1h.json = [[open_time_s, o, h, l, c, quote_vol, taker_buy_quote, trades], ...]. Env ARTITRADE_ANALYSIS_WORK."""
import os, sys, json, time, urllib.request
WORK = os.environ.get("ARTITRADE_ANALYSIS_WORK", os.getcwd())


def get(u):
    for k in range(6):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"Accept": "application/json"}), timeout=25).read())
        except Exception:
            time.sleep(1 + k)
    return None


def main():
    out = os.path.join(WORK, "btc_long"); os.makedirs(out, exist_ok=True)
    t = 1502942400000; end = int(time.time() * 1000); rows = []
    while t < end:
        d = get("https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&startTime=%d&limit=1000" % t)
        if not d:
            break
        for k in d:
            rows.append([k[0] // 1000, float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[7]), float(k[10]), int(k[8])])
        t = d[-1][0] + 3600000
        time.sleep(0.1)
        if len(d) < 1000:
            break
    json.dump(rows, open(os.path.join(out, "BTC_1h.json"), "w"))
    print("BTC_DONE", len(rows), flush=True)


if __name__ == "__main__":
    main()
